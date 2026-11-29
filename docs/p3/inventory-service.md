# Inventory service: stock reservations (task 2.1)

**Owner:** Denis · **Reviewer:** Alexia · **Requirement:** A7 (stock decreases on confirmed payment, restored on cancellation; two customers cannot buy the last unit)
**Module:** `backend/apps/inventory/services.py` · **Callers:** 2.3/2.4 checkout, 2.5 webhook (Alexia); 2.2/2.6 cancellation and refund, 3.2 admin stock (Denis).

```
available stock = products.stock_quantity − SUM(active stock_reservations.quantity)
```

Adding to the cart reserves nothing. Physical stock only changes in `consume_for_order`
(payment confirmed) and `restore_for_order` (refund confirmed).

## Functions

| Function | When to call | Effect | Returns | Repeated call |
|---|---|---|---|---|
| `reserve_for_order(order, minutes=None)` | Checkout, **before** creating the Stripe session | Reserves every order line (all or nothing) | list of active reservations | Extends expiry, never double-reserves |
| `consume_for_order(order)` | Verified `checkout.session.completed` (paid) | Physical stock −quantity, reservations → `consumed` | `True` if stock changed | Returns `False`, no change |
| `release_for_order(order)` | Verified session expiry / unpaid order cancelled | Reservations → `released`; physical stock unchanged | number released | Returns `0` |
| `restore_for_order(order)` | Refund **confirmed** for a paid order | Physical stock +quantity, reservations → `restored` | `True` if stock changed | Returns `False`, no change |
| `available_quantities(ids)` / `available_quantity(product)` | Cart, checkout, B1 availability filter | Read only | `{product_id: units}` / `int` | — |
| `set_stock(product, qty)` | Admin stock edit (3.2) | Sets physical stock | product | Raises `StockUpdateBelowReserved` below reserved units |

Reservation lifetime: `minutes` argument, else the setting `STOCK_RESERVATION_MINUTES`
(default **60**). Keep it at least as long as the Stripe Checkout session can be paid
(Stripe's minimum session lifetime is 30 minutes), so stock is never released while
the customer can still pay.

## Errors

`InsufficientStock` — raised by `reserve_for_order` (and by `consume_for_order` for a late
payment that can no longer be fulfilled). Nothing is changed when it is raised.

```python
from apps.inventory import services

try:
    services.reserve_for_order(order)
except services.InsufficientStock as error:
    # suggested API response: 409 {"code": "insufficient_stock", "detail": str(error),
    #                              "items": [s.as_dict() for s in error.shortages]}
    ...
```

Each shortage: `{"product_id", "sku", "name", "requested", "available"}` — enough for the UI to
tell the customer which product to reduce.

## Rules for callers

1. **Order of operations at checkout (2.3/2.4):** create the order and its items → `reserve_for_order`
   → create the Stripe session. If session creation fails for certain, call `release_for_order`.
2. **Never call these inside a network request.** They lock product rows until the database
   transaction ends; call Stripe before or after, not in between.
3. **Webhook (2.5):** in the same transaction that stores the `WebhookEvent`, call `consume_for_order`
   and mark the order paid. If it raises `InsufficientStock` (payment arrived after the reservation was
   released and the stock was sold), do **not** mark the order fulfilled: refund it (2.6/2.6a).
4. **Release only on verified provider signals** (session expired, unpaid cancellation), not on the
   browser returning from Stripe or a single declined card — the customer may retry.
5. `restore_for_order` only after the refund is **confirmed**; a pending or failed refund keeps the stock out.

## Guarantees (tested)

- Two to five customers racing for the last unit on separate PostgreSQL connections: exactly one
  reservation succeeds (`test_only_one_customer_can_reserve_the_last_unit`).
- Concurrent late payments for the last unit: exactly one is fulfilled, stock ends at 0, never negative.
- Consume, release and restore are idempotent; release never changes physical stock; a paid order
  cannot be reserved again.
- Product rows are locked in ascending id order, so two checkouts cannot deadlock.
