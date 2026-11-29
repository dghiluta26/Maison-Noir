# Order lifecycle service (task 2.2)

**Owner:** Denis · **Reviewer:** Alexia · **Requirements:** A6 (Paid only by the provider), A7 (stock), A9 (status transitions)
**Module:** `backend/apps/orders/lifecycle.py` · **Callers:** 2.5 webhook (Alexia); 2.6 cancellation/refund, 3.3 admin order API (Denis); B6 shipping job (Alexia).

The only place where `orders.status` and `orders.payment_status` change. Stock changes are
delegated to `apps.inventory.services` (see `inventory-service.md`).

```
status:          new ──► paid ──► shipped ──► delivered
                  │        │
                  └────────┴──► cancelled
payment_status:  unpaid ─► paid ─► refund_pending ─► refunded
                                     └─(refund failed)─► paid
```

## Functions

| Function | Caller | From → to | Stock | Repeated call |
|---|---|---|---|---|
| `mark_paid(order, paid_at=None)` | **webhook only** (2.5) | new → paid, payment `paid` | consumed once | `False` |
| `payment_session_expired(order)` | webhook (session expired) | stays new | reservation released | `0` |
| `mark_shipped(order)` | admin (3.3), shipping job (B6) | paid → shipped | — | `False` (no duplicate notification) |
| `mark_delivered(order)` | admin (3.3) | shipped → delivered | — | `False` |
| `cancel_order(order)` | admin (3.3), via 2.6 | new → cancelled, or paid → refund pending | see below | `"unchanged"` |
| `cancel_unpaid_order(order)` | 2.6, after the Stripe session is expired | new → cancelled | reservation released, physical stock untouched | `False` |
| `request_refund(order)` | 2.6 | payment `paid` → `refund_pending` (status stays paid; shipping blocked) | — | `False` |
| `confirm_refund(order)` | 2.6, after the provider confirms | paid → cancelled, payment `refunded` | restored once | `False` |
| `refund_failed(order)` | 2.6, after the provider fails | payment back to `paid` (shippable) | unchanged | `False` |
| `allowed_transitions(order)` | admin UI (3.3/3.4) | — | — | list of statuses; **never contains `paid`** |

All functions lock the order row and are safe to repeat (duplicate or out-of-order provider events).

## Errors

- `InvalidTransition` — the change is not allowed now. `as_dict()` gives
  `{"code": "invalid_transition", "detail", "status", "payment_status", "allowed_transitions"}`;
  suggested HTTP status **409**.
- `PaymentForCancelledOrder` (from `mark_paid`) — a payment arrived for an order already cancelled: **refund it**.
- `inventory.InsufficientStock` (from `mark_paid`) — a late payment after the reservation was released, and the
  stock is gone: the order stays New/unpaid; **refund it**.

## Webhook usage (2.5)

```python
from django.db import transaction
from apps.inventory.services import InsufficientStock
from apps.orders import lifecycle

with transaction.atomic():
    WebhookEvent.objects.create(stripe_event_id=event.id, event_type=event.type)  # duplicate -> IntegrityError, skip
    # ... verify payment_status, amount, currency, metadata, stored session id ...
    try:
        lifecycle.mark_paid(order)          # consumes stock in the same transaction
        # update the Payment row to succeeded here
    except (InsufficientStock, lifecycle.PaymentForCancelledOrder):
        ...                                  # record it; refund after the transaction (2.6)
# send the confirmation email only after commit (transaction.on_commit)
```

Session expired event: `lifecycle.payment_session_expired(order)`.

## Cancellation flow (wired in 2.6 with Alexia's Stripe adapter, 2.6a)

No database lock is ever held during a Stripe request:

- **Unpaid:** expire the open Checkout session (adapter) → `cancel_unpaid_order(order)`.
  If the session had already been paid, the webhook will call `mark_paid`, which raises
  `PaymentForCancelledOrder` → refund.
- **Paid:** `request_refund(order)` → full refund via the adapter (stable idempotency key) →
  `confirm_refund(order)` on success / `refund_failed(order)` on failure. While pending, the order
  cannot be shipped and its stock stays out.
- Shipped and delivered orders cannot be cancelled (project scope).

## Guarantees (tested)

- Every allowed and forbidden transition; Paid never offered to an administrator.
- Paid consumes stock once — also with **4 identical webhooks delivered at the same moment** on separate
  PostgreSQL connections.
- Unpaid cancellation never changes physical stock; paid cancellation restores it once, only after the
  refund is confirmed; a failed refund leaves a shippable Paid order.
