# Addresses and delivery methods API

**Task:** P3 1.3 (Denis) · **Requirements:** A4 (saved delivery address), A5 (two delivery methods with different costs)
**Consumers:** 1.6 account address UI and 2.3 checkout (Alexia).

Base URL (local): `http://localhost:8000/api`. Errors follow DRF: `400` field errors
`{"field": ["message"]}` (or `{"detail": "..."}`), `401` not logged in, `404` not found
(also for another customer's address — its existence is never revealed).

---

## Delivery methods

### GET `/api/delivery-methods/` — public

Active methods, in display order. Costs come from the database (editable in the admin);
the frontend only displays them. Totals are always recalculated on the server at checkout.

```json
[
  {
    "id": 1,
    "code": "standard",
    "name": "Standard delivery",
    "cost": "25.00",
    "estimated_days_min": 3,
    "estimated_days_max": 5,
    "free_shipping_threshold": "750.00"
  },
  {
    "id": 2,
    "code": "express",
    "name": "Express delivery",
    "cost": "45.00",
    "estimated_days_min": 1,
    "estimated_days_max": 2,
    "free_shipping_threshold": null
  }
]
```

- Money values are decimal **strings** in RON.
- `free_shipping_threshold`: the method is free when the **merchandise subtotal after
  discount** is at least this amount; `null` = never free. Standard is free from
  750.00 RON (749.99 still pays 25.00); Express always costs 45.00.
- Server helper for checkout (2.3): `DeliveryMethod.cost_for(net_subtotal)`.
- Examples: 800.00 − 60.00 discount + 25.00 = 765.00 RON · 750.00 net + free Standard = 750.00 RON.

---

## Saved addresses — logged-in customer only

Header: `Authorization: Bearer <access>` (see `docs/api/auth.md`). A customer only
ever sees and changes their own addresses.

### Address object

```json
{
  "id": 7,
  "label": "Home",
  "full_name": "Ana Pop",
  "phone": "+40 712 345 678",
  "street": "Str. Unirii 10",
  "street_line2": "Bl. A, ap. 3",
  "city": "Craiova",
  "county": "Dolj",
  "postal_code": "200585",
  "country": "RO",
  "is_default": true,
  "created_at": "2026-11-29T18:20:00+02:00",
  "updated_at": "2026-11-29T18:20:00+02:00"
}
```

| Field | Required | Rules |
|---|---|---|
| `label` | no | max 50, e.g. "Home", "Office" |
| `full_name` | yes | recipient, max 150 |
| `phone` | yes | digits and spaces, optional leading `+`, 9–19 characters |
| `street` | yes | max 200 |
| `street_line2` | no | block, apartment…, max 200 |
| `city` | yes | max 100 |
| `county` | yes | Romanian county (județ), max 100 |
| `postal_code` | yes | exactly 6 digits |
| `country` | read-only | always `"RO"` (Romania only) |
| `is_default` | read-only | changed only by the rules below |
| `make_default` | no, write-only | `true` on create or PATCH makes this address the default |

Text fields are trimmed; a field that is blank after trimming is rejected.
`user`, `country` and `is_default` sent by the client are ignored.

### Default rules

- The **first** saved address becomes the default automatically.
- While a customer has addresses, **exactly one** is the default (also enforced by a
  database constraint).
- Deleting the default makes the **newest remaining** address the default.
- At most **10** addresses per customer (`400 {"detail": "You can save at most 10 addresses."}`).
- Orders will copy the address text at checkout, so editing or deleting an address
  never changes a past order.

### Endpoints

| Method | Route | Success | Notes |
|---|---|---|---|
| GET | `/api/addresses/` | 200 list | Default first, then newest. Not paginated |
| POST | `/api/addresses/` | 201 address | `make_default: true` to switch the default |
| GET | `/api/addresses/{id}/` | 200 address | 404 if not yours |
| PATCH | `/api/addresses/{id}/` | 200 address | Partial update; PUT is not allowed (405) |
| DELETE | `/api/addresses/{id}/` | 204 | Default is reassigned automatically |
| POST | `/api/addresses/{id}/default/` | 200 address | Makes it the default; no body |

Checkout (2.3) should preselect the address with `is_default: true`.

---

## ERD delta (for the final diagram update in 5.4)

- **ADDRESSES**: adds `label`, `phone`, `street_line2`, `county`, `created_at`, `updated_at`;
  `country` stored as ISO code `RO`. Constraints: one default per customer; 6-digit postal code.
- **DELIVERY_METHODS**: `estimated_days` split into `estimated_days_min` / `estimated_days_max`;
  adds `code` (unique), `free_shipping_threshold`, `sort_order`.
