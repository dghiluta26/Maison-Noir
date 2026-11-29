# Admin API

Endpoints for the custom administration panel (spec A9). Every endpoint requires a
logged-in user with role **`admin`** and is enforced **on the server** (spec A10), not
only hidden in the interface. Consumer: 3.4 React admin (Alexia). Orders: 3.3 (to come).

Base URL (local): `http://localhost:8000/api/admin`
Header: `Authorization: Bearer <access>` (see `docs/api/auth.md`)

| Who | Response |
|---|---|
| Visitor (no token / invalid token) | `401` `{"detail": "Authentication credentials were not provided."}` |
| Customer | `403` `{"detail": "You do not have permission to perform this action."}` |
| Admin | `2xx` |

Access depends on the user's `role`, not on Django's `is_staff` flag.
Methods: GET, POST, PATCH, DELETE (PUT is not supported: always send partial updates).

Errors: `400` field errors `{"field": ["message"]}` · `404` unknown item ·
`409` `{"code": "...", "detail": "..."}` for rule conflicts (`stock_below_reserved`, `protected`).

---

## Products

| Method | Route | Body | Success |
|---|---|---|---|
| GET | `/api/admin/products/` | `?search=` `?is_active=true\|false` `?page=` `?page_size=` (≤ 100, default 48) | 200 paginated |
| GET | `/api/admin/products/{slug}/` | — | 200 product |
| POST | `/api/admin/products/` | JSON (below) | 201 product |
| PATCH | `/api/admin/products/{slug}/` | any subset of the fields | 200 product |
| DELETE | `/api/admin/products/{slug}/` | — | 204 deleted, or 200 deactivated |

Admin product object = public product detail (`docs/api/catalogue.md`) + `is_active`, `created_at`, `updated_at`.
Inactive products are included.

### Writable fields

| Field | Required on create | Rules |
|---|---|---|
| `sku` | yes | unique; stored upper-case (`mn-x` → `MN-X`) |
| `name` | yes | max 200 |
| `slug` | no | unique; generated from the name when empty; blank on PATCH keeps the current slug |
| `category` | yes | **category slug**, e.g. `"fine-fragrances"` |
| `collection` | yes | **collection slug**, e.g. `"after-hours"` |
| `price` | yes | decimal string in RON, ≥ 0 |
| `stock_quantity` | no (0) | ≥ 0; on PATCH never below units reserved by customers in checkout |
| `is_active` | no (true) | `false` hides it from the storefront |
| `description`, `tagline`, `size`, `burn_time`, `includes`, `notes_top`, `notes_heart`, `notes_base`, `materials`, `edition`, `ritual` | no | text |

```json
POST /api/admin/products/
{
  "sku": "MN-VN-P", "name": "Velours Noir - Eau de Parfum",
  "category": "fine-fragrances", "collection": "after-hours",
  "price": "640.00", "stock_quantity": 6, "description": "…"
}
```

### Stock below reserved units — `409`

```json
{ "code": "stock_below_reserved",
  "detail": "5 unit(s) of After Hours - Eau de Parfum are reserved by customers in checkout; stock cannot be set below 5." }
```
The whole PATCH is rolled back (no other field changes either).

### Delete

- Product never ordered or reserved: deleted with its images (files removed) → `204`.
- Product that appears in an order or reservation: **deactivated instead** (order history must keep it) → `200`
  `{"deleted": false, "deactivated": true, "detail": "This product appears in orders, so it was deactivated instead of deleted."}`

## Product images

| Method | Route | Body | Success |
|---|---|---|---|
| POST | `/api/admin/products/{slug}/images/` | **multipart**: `image` (file, required), `alt_text`, `is_primary` | 201 image |
| PATCH | `/api/admin/products/{slug}/images/{id}/` | JSON: `alt_text`, `is_primary: true`, `sort_order` | 200 image |
| DELETE | `/api/admin/products/{slug}/images/{id}/` | — | 204 |

Image object: `{"id", "image" (absolute URL), "alt_text", "is_primary", "sort_order"}`.

- Accepted: **JPEG, PNG, WebP**, real images only (checked by Pillow), **≤ 5 MB** → otherwise `400 {"image": [...]}`.
- A product's first image becomes primary automatically; `is_primary: true` moves the primary flag.
- The primary cannot be unset directly (`400`): choose another image as primary instead.
- Deleting the primary promotes the next image (by `sort_order`). The file is removed from storage.
- In the React client, send `FormData` **without** setting `Content-Type` (the browser adds the multipart boundary).

## Categories

| Method | Route | Success |
|---|---|---|
| GET | `/api/admin/categories/` | 200 list (not paginated) |
| POST | `/api/admin/categories/` | 201 |
| GET / PATCH | `/api/admin/categories/{slug}/` | 200 |
| DELETE | `/api/admin/categories/{slug}/` | 204, or **409 `protected`** while it has products |

Fields: `id`, `name` (unique), `slug` (generated if empty), `description`, `sort_order`, `product_count` (read-only), `created_at`, `updated_at`.

## Collections

Same routes under `/api/admin/collections/`. Fields: `id`, `name`, `slug`, `description`, `tagline`, `story`,
`image`, `launch_year` (2000–2100), `sort_order`, `product_count` (read-only), `created_at`, `updated_at`.
Send **multipart** to upload or replace `image` (same rules as product images); send `"image": null`
(JSON) to remove it. A collection with products cannot be deleted (409 `protected`).

## Customers (read-only)

| Method | Route | Success |
|---|---|---|
| GET | `/api/admin/customers/` | 200 paginated, newest first; `?search=` email or name |
| GET | `/api/admin/customers/{id}/` | 200 |

Only role `customer`; minimal personal data, never passwords:
`id`, `email`, `first_name`, `last_name`, `phone_number`, `is_active`, `date_joined`, `last_login`,
`order_count`, `paid_order_count`, `address_count`. PATCH/DELETE → 405.
