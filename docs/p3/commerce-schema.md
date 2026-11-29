# Commerce schema: cart, orders, payments, reservations (task 1.4)

**Owner:** Denis · **Reviewer:** Alexia · **Consumers:** 1.5 cart, 2.3 checkout, 2.4/2.5 Stripe (Alexia); 2.1 stock, 2.2 order lifecycle (Denis).

Tables and database rules only. Business logic is added by the tasks listed in each
section. All migrations are additive: existing users, catalogue and addresses are untouched.
Money is `Decimal` RON with 2 decimals; amounts are never trusted from the client.

| App | Tables | Logic owner |
|---|---|---|
| `apps.cart` | `carts`, `cart_items` | Alexia (1.5) |
| `apps.orders` | `orders`, `order_items` | Alexia (2.3 creation), Denis (2.2 transitions) |
| `apps.payments` | `payments`, `webhook_events` | Alexia (2.4, 2.5, 2.6a) |
| `apps.inventory` | `stock_reservations` | Denis (2.1) |

After pulling: `python manage.py migrate`.

---

## carts / cart_items

| Field | Notes |
|---|---|
| `Cart.user` | one-to-one with the customer (one cart per customer); deleted with the customer |
| `CartItem.cart`, `CartItem.product` | one line per product per cart (unique) |
| `CartItem.quantity` | ≥ 1 |

No prices are stored: the cart total is always recalculated from current product prices.
Adding to the cart reserves no stock. Guest carts live in the browser (identifiers and
quantities only) and are merged into this table at login (1.5).

## orders

| Group | Fields |
|---|---|
| Identity | `number` (unique, generated, e.g. `MN-261129-4F2A9C`), `user` (PROTECT) |
| State | `status`: `new` → `paid` → `shipped` → `delivered`; `new`/`paid` → `cancelled` · `payment_status`: `unpaid`, `paid`, `refund_pending`, `refunded` |
| Snapshot | `customer_email`, `delivery_method` (FK, PROTECT) + `delivery_method_name`, `shipping_full_name`, `shipping_phone`, `shipping_street`, `shipping_street_line2`, `shipping_city`, `shipping_county`, `shipping_postal_code`, `shipping_country` |
| Money | `currency` (always `RON`), `subtotal`, `discount_total` (0 until B5), `delivery_cost`, `total` |
| Timestamps | `created_at`, `updated_at`, `paid_at`, `shipped_at`, `delivered_at`, `cancelled_at` |

Database rules:
- `total = subtotal − discount_total + delivery_cost`; all amounts ≥ 0; discount ≤ subtotal; currency `RON`.
- A `new` order can never have a paid/refund payment status.
- The address and delivery fields are **copies**: editing or deleting a saved address never changes an order.
- A customer with orders cannot be deleted (PROTECT).

Only the verified Stripe webhook may move an order to `paid` (2.5, through the 2.1/2.2 services).
Other transitions go through the order service (2.2); the Django admin shows orders read-only.

## order_items

`order`, `product` (PROTECT), snapshot `product_name`, `sku`, `unit_price`, `quantity` (≥ 1), `line_total`.
Rules: one line per product per order; `line_total = unit_price × quantity`; unit price ≥ 0.
A product that was ever ordered can be deactivated but not deleted.

## payments

One row per Stripe Checkout attempt.

| Field | Notes |
|---|---|
| `order` | PROTECT: an order with payments cannot be deleted |
| `stripe_checkout_session_id`, `stripe_payment_intent_id`, `stripe_refund_id` | each unique when set |
| `amount` | > 0; must equal the order total when the session is created |
| `status` | `pending` (session open), `succeeded`, `failed`, `expired`, `cancelled` |
| `refund_status` | `none`, `pending`, `succeeded`, `failed` — only on a `succeeded` payment |
| `paid_at`, `refunded_at` | set by the webhook / refund flow |

Rule: **at most one `pending` payment per order** (a new attempt is allowed after a failed or expired one).

## webhook_events

`stripe_event_id` (unique), `event_type`, `received_at`, `processed_at`. Insert the event id in the
same transaction that applies its effect; a duplicate delivery then fails the unique check and is ignored.

## stock_reservations

`order`, `product` (PROTECT), `quantity` (≥ 1), `status` (`active`, `consumed`, `released`), `expires_at`.
One reservation per order and product. Index on `(product, status)`.

```
available stock = products.stock_quantity − SUM(active reservations of the product)
```

- created **active** when checkout starts (before the Stripe session; 2.1/2.4);
- **consumed** when payment is confirmed: physical stock decreases exactly once (2.1/2.5);
- **released** when the session expires or the unpaid order is cancelled; physical stock unchanged (2.1/2.2).

## ERD delta (for the final diagram in 5.4)

New compared with the P2 logical model: `orders.number` format, separate `payment_status`,
snapshot columns on `orders` (instead of a single `delivery_address`), `order_items` snapshot
(`product_name`, `sku`, `line_total`), payment/refund states on `payments`, and the new
`stock_reservations` table. `discount_code` on `orders` is added with B5 (4.6).
