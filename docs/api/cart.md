# Cart API

**Task:** P3 1.5 (Alexia) · **Reviewer:** Denis · **Requirement:** A3 (guest cart, persistent customer cart, server totals, stock checks)
**Code:** `backend/apps/cart/` (service: `services.py`) · **Consumers:** storefront cart (1.5), checkout (2.3).

Base URL (local): `http://localhost:8000/api`. Money values are decimal **strings** in RON.

## Rules

- The browser sends only **product ids and quantities**. Every price, line total, subtotal and
  availability value is calculated on the server; any price sent by the client is ignored.
- **Guest cart:** kept in the browser (`localStorage`, ids and quantities only) and priced with
  `POST /cart/quote/`. No guest cart is stored on the server.
- **Customer cart:** stored in `carts` / `cart_items`, so it survives logout and login.
- **Available stock** = physical stock − active checkout reservations (`apps.inventory`).
  Adding to the cart **reserves nothing**; stock is reserved at checkout (2.3/2.4).
- Limits: 1–99 units per line, at most 50 lines per request.
- Delivery, discount and the final total are **not** part of the cart; they are calculated at checkout.

## Cart object

Returned by every endpoint below (the quote adds `unavailable_product_ids`, the merge adds `merge`).

```json
{
  "items": [
    {
      "id": 12,
      "product": { "id": 1, "sku": "MN-AH-P", "name": "After Hours Eau de Parfum", "slug": "after-hours-eau-de-parfum",
                   "price": "590.00", "category": {"id": 1, "name": "Fine Fragrances", "slug": "fine-fragrances"},
                   "collection": {"id": 1, "name": "After Hours", "slug": "after-hours"},
                   "primary_image": { "id": 1, "image": "http://localhost:8000/media/...", "alt_text": "...", "is_primary": true },
                   "in_stock": true, "stock_quantity": 8 },
      "quantity": 2,
      "unit_price": "590.00",
      "line_total": "1180.00",
      "available": 8,
      "status": "ok"
    }
  ],
  "item_count": 2,
  "subtotal": "1180.00",
  "currency": "RON",
  "can_checkout": true
}
```

| Field | Meaning |
|---|---|
| `items[].id` | Cart line id, used by `PATCH`/`DELETE /cart/items/{id}/`. `null` in a guest quote |
| `items[].product` | Same shape as a product in `GET /api/products/` |
| `items[].available` | Units that can be bought now (stock minus reservations) |
| `items[].status` | `ok` · `insufficient_stock` (quantity above `available`) · `unavailable` (product no longer sold) |
| `item_count`, `subtotal` | Units and merchandise total of the lines that are still sold (`unavailable` lines are left out) |
| `can_checkout` | `true` only when the cart has lines and every line is `ok` |

## Endpoints

| Method | Route | Access | Success |
|---|---|---|---|
| POST | `/cart/quote/` | Public, max 60 requests/minute per visitor | 200 cart + `unavailable_product_ids` |
| GET | `/cart/` | Customer | 200 cart (empty for a new customer) |
| POST | `/cart/items/` | Customer | 201 cart |
| PATCH | `/cart/items/{id}/` | Customer, own line | 200 cart |
| DELETE | `/cart/items/{id}/` | Customer, own line | 200 cart |
| POST | `/cart/merge/` | Customer | 200 cart + `merge` |

Customer routes need `Authorization: Bearer <access>` (see `auth.md`); visitors get **401**.
Another customer's line id returns **404**.

### POST `/cart/quote/` — price a guest cart

```json
{ "items": [ { "product_id": 1, "quantity": 2 }, { "product_id": 5, "quantity": 1 } ] }
```

- Repeated `product_id`s are added together.
- Unknown or inactive products are left out of `items` and listed in `unavailable_product_ids`
  (the browser should drop them from its guest cart).
- A quantity above the stock is **kept** and flagged `insufficient_stock`, so the customer can choose
  what to reduce; `can_checkout` is then `false`.

### POST `/cart/items/` — add a product

```json
{ "product_id": 1, "quantity": 1 }
```

The quantity is **added** to the line if the product is already in the cart. The new line quantity
must not exceed the available stock.

### PATCH `/cart/items/{id}/` — set a line's quantity

```json
{ "quantity": 3 }
```

### POST `/cart/merge/` — merge the guest cart after login or registration

```json
{ "merge_id": "6f1c2b9e-3f4a-4c2d-9a51-0d7f2e8b1c47", "items": [ { "product_id": 1, "quantity": 2 } ] }
```

- Runs in one transaction. Guest quantities are **added** to the saved lines, but never above the
  available stock or 99 per line.
- `merge_id` is a UUID created by the browser and stored with the guest cart. Retrying with the same
  id (e.g. after a network error) changes nothing and returns `"already_merged": true`. The browser
  clears its guest cart only after a successful response.
- Response `merge` part:

```json
"merge": {
  "already_merged": false,
  "adjustments": [
    { "product_id": 1, "name": "After Hours Eau de Parfum", "code": "insufficient_stock", "requested": 4, "added": 1, "available": 3 },
    { "product_id": 999, "name": null, "code": "product_unavailable", "requested": 1, "added": 0, "available": 0 }
  ]
}
```

Each adjustment is a guest line that could not be merged in full; the UI shows it to the customer.

## Errors

| Status | Body | When |
|---|---|---|
| 400 | `{"field": ["message"]}` | Invalid ids or quantities (0, negative, above 99), more than 50 lines, missing `merge_id` |
| 400 | `{"quantity": ["You can add at most 99 of one product."]}` | Adding would take a line above 99 |
| 401 | `{"detail": "..."}` | Customer route without a valid access token |
| 404 | `{"detail": "Cart item not found."}` | Line id that is not in your cart |
| 409 | `{"code": "insufficient_stock", "detail": "...", "items": [{"product_id", "sku", "name", "requested", "available"}]}` | Add or update above the available stock; the cart is unchanged |
| 409 | `{"code": "product_unavailable", "detail": "This product is not available."}` | Adding an unknown or inactive product, or changing the quantity of an inactive one |
| 429 | `{"detail": "Request was throttled. ..."}` | More than 60 quotes per minute from one visitor |

## Schema change (for Denis's review and the ERD in 5.4)

`carts.last_merge_id` (UUID, nullable): the last guest cart merged into this cart. Migration
`cart/0002_cart_last_merge_id` only adds this column.
