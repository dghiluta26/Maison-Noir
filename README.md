# MAISON NOIR

**Parisian Fragrance & Living**

MAISON NOIR is a premium e-commerce project developed for the **E-Commerce Semester Project, Academic Year 2026-2027**.

The application represents a curated fragrance and lifestyle store inspired by Parisian luxury. The catalogue contains **32 products** across personal fragrances, scented candles, reed diffusers, design objects and limited gift sets.

The platform supports the complete online shopping flow: product browsing, search, shopping cart, user accounts, checkout, sandbox payments, stock management, order history and a custom administration panel.

---

## Team

### Alexia Dinca — Frontend & Full-Stack Developer

Primary responsibilities:
- React + TypeScript frontend
- UI/UX implementation
- product catalogue and product pages
- shopping cart
- checkout flow
- Stripe payment integration
- payment webhook handling
- order history
- responsive design
- selected Django REST API endpoints


### Denis Ghiluta — Backend & Database Developer

Primary responsibilities:
- Django + Django REST Framework backend
- PostgreSQL database
- authentication and authorization
- product search backend
- stock management
- database transactions
- custom administration backend
- application security
- automated testing


---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React + TypeScript |
| Build Tool | Vite |
| Styling | Tailwind CSS |
| Backend | Python + Django + Django REST Framework |
| Database | PostgreSQL |
| ORM | Django ORM |
| Payments | Stripe Test Mode |
| Email Testing | Mailtrap (test inbox) |
| Backend Testing | pytest + pytest-django |
| Frontend Checks | TypeScript + oxlint |
| Frontend and End-to-End Testing | Vitest, React Testing Library and Playwright |
| Local Environment | Docker Compose |
| Version Control | GitHub |

The administration panel is custom built in React (`/admin`) and connected to secured Django REST API endpoints.

---

## Project Scope

The store includes:

- product catalogue with category pages, filters and sorting
- a page with all the collections, and collection pages with story and ritual
- product detail pages
- text search
- shopping cart
- user registration and authentication
- saved delivery addresses
- checkout with multiple delivery methods
- discount codes at checkout
- Stripe sandbox payment flow
- webhook-based payment confirmation
- stock management
- customer order history
- favourites that can be moved to the shopping bag
- recommendations of similar products
- ratings and reviews from customers who bought the product
- order emails, with automatic shipping of paid orders
- custom administration panel with a sales dashboard
- responsive design
- automated tests

The product catalogue contains **32 SKUs** organised into fragrance and home-lifestyle collections such as:

- After Hours
- Golden Hour
- Café Crème
- Paris After Dark
- Soft Linen
- Ambre Parisien

Main product categories:

- Fine Fragrances
- Scented Candles
- Reed Diffusers / Home Fragrance
- Design Objects
- Limited Gift Sets

---

## Brand Identity

**Style:** Parisian Luxury / Quiet Luxury

**Color palette:**

| Color | HEX |
|---|---|
| Ivory | `#F7F4EF` |
| Espresso | `#2A211E` |
| Burgundy | `#641F32` |
| Champagne | `#C5A77B` |
| Warm Taupe | `#B8A99A` |

**Typography:**
- Cormorant Garamond — headings
- Manrope — body text and interface

---

## Repository Structure

```text
maison-noir/
├── backend/             # Django + Django REST Framework API
├── frontend/            # React + TypeScript storefront (Vite)
├── docker-compose.yml   # Database, API, workers and store
├── .env.example         # Template for local environment variables
└── README.md
```

---

## Architecture

### Components

```mermaid
flowchart LR
    Browser["Browser<br/>React store and /admin"]
    API["Django REST API"]
    DB[("PostgreSQL")]
    PW["payments worker<br/>overdue payments"]
    OW["orders worker<br/>emails, automatic shipping"]
    Stripe["Stripe test mode"]
    Mail["Mailtrap test inbox"]

    Browser -->|"JSON, access token"| API
    Browser -->|"card details, Stripe form"| Stripe
    API --> DB
    API -->|"payments, refunds"| Stripe
    Stripe -->|"signed webhook"| API
    PW --> DB
    PW --> Stripe
    OW --> DB
    OW -->|"SMTP"| Mail
```

### Database

```mermaid
erDiagram
    users ||--o{ addresses : saves
    users ||--o| carts : has
    users ||--o{ orders : places
    users ||--o{ reviews : writes
    users ||--o{ wishlist_items : keeps
    categories ||--o{ products : groups
    collections ||--o{ products : groups
    products ||--o{ product_images : shows
    products ||--o{ cart_items : "is in"
    products ||--o{ wishlist_items : "is in"
    products ||--o{ reviews : receives
    products ||--o{ order_items : "is sold as"
    products ||--o{ stock_reservations : "is reserved by"
    carts ||--o{ cart_items : contains
    delivery_methods ||--o{ orders : delivers
    discount_codes |o--o{ orders : lowers
    discount_codes ||--o{ discount_uses : counts
    orders ||--o| discount_uses : holds
    orders ||--|{ order_items : contains
    orders ||--o{ payments : "is paid by"
    orders ||--o{ stock_reservations : reserves
    orders ||--o{ notifications : sends
    webhook_events {
        string stripe_event_id UK
        string event_type
        datetime processed_at
    }
```

`webhook_events` remembers the Stripe events already processed. Orders keep copies of names, prices and the address, so later changes in the catalogue do not affect them.

### Payment

```mermaid
sequenceDiagram
    actor C as Customer
    participant S as Store (React)
    participant A as API (Django)
    participant D as PostgreSQL
    participant P as Stripe

    C->>S: Continue to payment
    S->>A: POST /api/orders/ (address, delivery, code)
    A->>D: Check stock and code, save order (New, Unpaid)
    A-->>S: Order number and totals
    S->>A: POST /api/payments/intent/
    A->>D: Reserve stock
    A->>P: Create PaymentIntent (order total)
    A-->>S: Client secret
    C->>P: Card details, in Stripe's form
    alt Card declined
        P-->>S: Error, the order stays Unpaid
    else Card accepted
        P-->>S: Accepted, the store waits for the server
        P->>A: Signed webhook payment_intent.succeeded
        A->>D: Once only: order Paid, stock decreased
        S->>A: GET /api/orders/{number}/
        A-->>S: Paid
    end
```

### API endpoints

All paths start with `/api`. Errors are JSON. The refresh token is an httpOnly cookie; the access token is sent as `Authorization: Bearer`.

| Access | Endpoint | Methods |
|---|---|---|
| Public | `/health/` | GET |
| Public | `/categories/`, `/categories/{slug}/`, `/collections/`, `/collections/{slug}/` | GET |
| Public | `/products/`, `/products/{slug}/`, `/products/{slug}/recommendations/` | GET |
| Public | `/products/{slug}/reviews/` | GET (POST: buyers) |
| Public | `/delivery-methods/` | GET |
| Public | `/cart/quote/` | POST |
| Public | `/auth/register/`, `/auth/login/`, `/auth/refresh/`, `/auth/logout/` | POST |
| Stripe signature | `/payments/webhook/` | POST |
| Customer | `/auth/me/` | GET |
| Customer | `/addresses/`, `/addresses/{id}/` | GET, POST; GET, PUT, PATCH, DELETE |
| Customer | `/addresses/{id}/default/` | POST |
| Customer | `/cart/` | GET |
| Customer | `/cart/items/`, `/cart/items/{id}/` | POST; PATCH, DELETE |
| Customer | `/cart/merge/` | POST |
| Customer | `/orders/`, `/orders/{number}/` | GET, POST; GET |
| Customer | `/orders/quote/`, `/orders/{number}/cancel/` | POST |
| Customer | `/payments/intent/` | POST |
| Customer | `/products/{slug}/reviews/mine/` | GET |
| Customer | `/wishlist/`, `/wishlist/{id}/`, `/wishlist/{id}/move-to-cart/` | GET, POST; DELETE; POST |
| Administrator | `/admin/dashboard/` | GET |
| Administrator | `/admin/orders/`, `/admin/orders/{number}/`, `/admin/orders/{number}/status/` | GET; GET; POST |
| Administrator | `/admin/products/`, `/admin/categories/`, `/admin/collections/`, `/admin/discount-codes/` (and one item) | GET, POST; GET, PUT, PATCH, DELETE |
| Administrator | `/admin/products/{slug}/images/`, `/admin/products/{slug}/images/{id}/` | POST; PATCH, DELETE |
| Administrator | `/admin/reviews/`, `/admin/reviews/{id}/` | GET; GET, PATCH |
| Administrator | `/admin/customers/`, `/admin/customers/{id}/` | GET |

---

## Run Everything with Docker

Only Git and Docker Desktop are needed:

```bash
git clone <repository-url>
cd Maison-Noir
cp .env.example .env
docker compose up --build -d --wait
docker compose exec backend python manage.py createsuperuser
```

Before the fourth command, set at least `POSTGRES_PASSWORD` and `DJANGO_SECRET_KEY` in `.env`. The Stripe and Mailtrap values are optional: without them the store works, but payments are unavailable and emails are only printed in the log of `orders-worker`. The last command creates the administrator.

| Service | What it does |
|---|---|
| `db` | PostgreSQL; its data is kept in a Docker volume |
| `setup` | Runs once at every start: creates missing tables and catalogue rows, never resets data |
| `backend` | API on http://localhost:8000 |
| `frontend` | Store on http://localhost:5173 |
| `payments-worker` | Closes overdue payments every 5 minutes |
| `orders-worker` | Ships paid orders and sends emails every 15 seconds |

To receive payments, also keep `stripe listen` running on your computer ([Stripe test payments](#6-stripe-test-payments)).

```bash
docker compose ps                    # state of every service
docker compose logs -f backend       # follow a log
docker compose up --build -d --wait  # after changing the code
docker compose down                  # stop; the data is kept
```

After changing only `.env`, add `--force-recreate`. Ports 5173, 8000 and 5432 must be free, so stop the development servers below first. `docker compose down -v` deletes the database.

---

## Quick Start

For development without containers, when the project is already installed (first time: follow [Local Setup](#local-setup)). Keep commands 2 to 6 running, each in its own terminal, from the project folder:

```powershell
docker compose up -d --wait db
backend\.venv\Scripts\python backend\manage.py runserver
npm --prefix frontend run dev
stripe listen --events payment_intent.succeeded,payment_intent.payment_failed,refund.updated,refund.failed --forward-to localhost:8000/api/payments/webhook/
backend\.venv\Scripts\python backend\manage.py close_overdue_payments --every 5
backend\.venv\Scripts\python backend\manage.py process_orders --every 15
```

On macOS / Linux, use `backend/.venv/bin/python backend/manage.py` instead. Commands 4 and 5 are only needed for payments, command 6 for emails and automatic shipping.

| Address | What it is |
|---|---|
| http://localhost:5173 | Store |
| http://localhost:5173/admin | Administration panel (role `admin`) |
| http://localhost:8000/api/health/ | API health check |

---

## Local Setup

### Prerequisites

- Git
- Docker Desktop (with Docker Compose v2)
- Python 3.12+
- Node.js 20+ (for the frontend)

### 1. Clone the repository

```bash
git clone <repository-url>
cd Maison-Noir
```

### 2. Create your local environment file

```bash
cp .env.example .env
```

Edit `.env` and set your own local values (at minimum `POSTGRES_PASSWORD` and `DJANGO_SECRET_KEY`). The `.env` file is ignored by Git and must never be committed.

### 3. Start PostgreSQL

```bash
docker compose up -d db
docker compose ps        # STATUS should show "healthy"
```

Useful commands:

```bash
docker compose logs -f db      # follow database logs
docker compose down            # stop the database (data is kept)
docker compose down -v         # stop and DELETE all local database data
```

### 4. Backend (Django + DRF)

Create a virtual environment and install the dependencies:

```powershell
# Windows (PowerShell)
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

```bash
# macOS / Linux
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

With PostgreSQL running (step 3), create the database tables:

```bash
python manage.py migrate
```

Load the catalogue (5 categories, 13 collections, 32 products):

```bash
python manage.py seed_catalogue
```

The command is safe to run repeatedly: it only creates what is missing (matched by slug / SKU) and fills empty fields, and it never overwrites prices, stock, the active flag, texts or images changed by an administrator. The seed data lives in `backend/apps/catalog/seed_data.py`.

To restore the original seed values on a **disposable demo database only**, run `python manage.py seed_catalogue --reset` (it asks you to type `reset` to confirm; add `--no-input` to skip the question).

For a demo database, set `DEMO_ADMIN_PASSWORD` in your local `.env` and run `python manage.py seed_catalogue --demo`. This also creates the demo admin, two discount codes and sample reviews. Existing accounts, discounts and reviews are preserved on reruns.

Optionally, create an admin account for the administration panel and for the Django admin at http://localhost:8000/admin/ (you will be asked for email, first name, last name and password):

```bash
python manage.py createsuperuser
```

Users log in with their **email address**. Every account has a role: `customer` (default for new accounts) or `admin` (given automatically to superusers).

The authentication API (`/api/auth/register/`, `login/`, `refresh/`, `logout/`, `me/`) uses JWT: a short-lived access token in the response body and the refresh token in an httpOnly cookie. The code is in `backend/apps/users/`.

Start the API:

```bash
python manage.py runserver
```

Check that it works by opening http://localhost:8000/api/health/. Expected response:

```json
{"status": "ok", "database": "ok"}
```

If PostgreSQL is not reachable, the endpoint returns HTTP `503` with `{"status": "error", "database": "unavailable"}`.

Run the backend tests (from `backend/`, with the virtual environment active and PostgreSQL running):

```bash
pytest
```

> After pulling changes that include new migrations, run `python manage.py migrate` again.

### 5. Frontend (React + TypeScript + Vite)

The frontend reads `VITE_API_BASE_URL` from the same root `.env` file created in step 2. Only variables prefixed with `VITE_` are exposed to the browser.

Install the dependencies and start the development server:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The port is fixed to `5173` because it must match `CORS_ALLOWED_ORIGINS` in `.env`.

Other commands (run from `frontend/`):

```bash
npm run build     # type-check (tsc) and build the production bundle into frontend/dist
npm run preview   # serve the production build locally
npm run lint      # lint the source code with oxlint
npm test          # component tests (Vitest and React Testing Library)
npm run test:e2e  # end-to-end tests in a real browser (Playwright)
```

The component tests need no server. The end-to-end tests need the Python dependencies of step 4, PostgreSQL running, and the test browser, installed once with `npx playwright install chromium`. They start their own API (port 8001) and store (port 5174), with the temporary database `test_maison_noir_e2e`, so they can run beside the store and never touch its data.

Stripe is replaced by a stand-in during the end-to-end tests: the card form is simulated and the test sends the signed payment event itself. Real Stripe test payments are checked by hand.

Frontend structure:

```text
frontend/src/
├── components/   # layout (Header, Footer), catalog (ProductCard, grid), reviews (ratings, list and form), auth (AuthCard, RequireAuth), account (orders, refunds, addresses, favourites), admin (administration panel) and ui building blocks
├── context/      # state for the whole app: AuthProvider (useAuth), CartProvider (useCart), FavouritesProvider (useFavourites)
├── pages/        # one component per route
├── services/     # the only layer that talks to the API (catalogue, auth, account, administration, API errors)
├── hooks/        # reusable React hooks (e.g. useAsync for loading/error states)
├── types/        # TypeScript interfaces mirroring the REST API responses
├── styles/       # Tailwind CSS entry point and MAISON NOIR design tokens
├── utils/        # formatting helpers (prices), form validation and order helpers
├── router.tsx    # route definitions
└── main.tsx      # application entry point
```

> Catalogue data is loaded from the Django REST API at `VITE_API_BASE_URL` (root `.env`) through `src/services/catalogService.ts`, which uses the shared request helper in `src/services/apiClient.ts`. Pages never call `fetch` directly. The routes of the API are in `backend/config/urls.py`.

> Authentication (sign in, register, sign out, `/account`) uses the live auth API through `src/services/authService.ts`. The access token is kept in memory only and the refresh token in an httpOnly cookie, so the session survives a page reload. Requests that need a logged-in user go through `authRequest()`, which refreshes the access token once on `401` and retries. Pages that need a logged-in user are wrapped in `<RequireAuth>` (see `src/router.tsx`).
>
> Open the app at **http://localhost:5173**, not `127.0.0.1`: the refresh cookie only works when the frontend and the API are both on `localhost`. To test the admin role, create an account with `python manage.py createsuperuser` and sign in on the same page: the administration panel is at http://localhost:5173/admin.

---

### 6. Stripe test payments

Payments run in Stripe **test mode** only: live keys are refused. Put the test keys of your Stripe sandbox in `.env` (`STRIPE_SECRET_KEY` and `VITE_STRIPE_PUBLISHABLE_KEY`).

Install the [Stripe CLI](https://docs.stripe.com/stripe-cli), sign in once with `stripe login`, then keep this command running in its own terminal. It forwards Stripe's payment and refund events to the local API:

```bash
stripe listen --events payment_intent.succeeded,payment_intent.payment_failed,refund.updated,refund.failed --forward-to localhost:8000/api/payments/webhook/
```

It prints a signing secret (`whsec_...`). Save it in `.env` as `STRIPE_WEBHOOK_SECRET` and restart the API. An order becomes Paid only through this signed event, so without the listener it stays New.

Test cards (any future date, any CVC):

| Card number | Result |
|---|---|
| `4242 4242 4242 4242` | Payment succeeds |
| `4000 0000 0000 0002` | Card declined; the order stays unpaid and can be paid again |
| `4000 0025 0000 3155` | The bank asks for confirmation (3D Secure) |

Unpaid orders keep their stock reserved for a limited time. To release overdue reservations every 5 minutes, run `python manage.py close_overdue_payments --every 5`.

### 7. Order emails and automatic shipping

Emails go only to the test inbox of [Mailtrap](https://mailtrap.io), never to a real address. Copy the SMTP username and password of your inbox to `.env` (`MAILTRAP_USERNAME` and `MAILTRAP_PASSWORD`); without them the emails are printed in the terminal of the worker.

Keep the worker running in its own terminal:

```bash
python manage.py process_orders --every 15
```

Every 15 seconds it ships the orders paid more than 5 minutes ago and sends the waiting confirmation, shipped, delivered and refund emails. A failed email is tried 5 times; `python manage.py process_orders --retry-failed` starts again. Delivered is set only in the administration panel.

---

## Task Plan and Status

The tasks follow the requirement codes of the course's Project Specification (section 2.2 for A1–A12, section 2.3 for B1–B7). Owners are those agreed in the P1 presentation (6 mandatory requirements each).

Status values:

- **Done**: fully implemented and merged into `main`
- **In progress**: partly implemented; the status says what is still missing
- **Planned**: not started yet, scheduled for P3

### Mandatory requirements (A1–A12)

| No. | Task | Assigned to | Status |
|---:|---|---|---|
| A1 | Product catalogue: paginated product list (at most 24 products per page), a page for each category, and a product page with name, description, price, images and availability | Alexia | Done: shop page with 24 products per page, category pages linked from the shop and the footer, product pages |
| A2 | Basic search: text search on product names with correct results and a clear message when nothing is found | Denis | Done: search box in the shop, backend search (`?search=`) and a "no products found" message |
| A3 | Shopping cart: add, update and remove products; total recalculated on the server; quantities above stock rejected; an authenticated user's cart persists after logout | Alexia | Done: guest bag and saved cart, totals and stock limits checked on the server |
| A4 | User accounts: registration, login and logout, passwords stored with bcrypt or Argon2, at least one saved delivery address | Denis | Done: registration, login, logout, Argon2 passwords and saved delivery addresses |
| A5 | Checkout: address, delivery method (at least two, with different costs), order summary and payment; confirmation page with the order number | Alexia | Done: address, two delivery methods, order summary, payment and confirmation page |
| A6 | Sandbox payment: an order becomes Paid only on the payment processor's confirmation (Stripe webhook), not the browser redirect; a failed payment leaves it Unpaid | Alexia | Done: Stripe test payments confirmed by a signed webhook; declined cards, late payments and refunds handled |
| A7 | Stock management: stock decreases when payment is confirmed and is restored when an order is cancelled; two customers cannot buy the last unit at the same time | Denis | Done: stock is reserved at checkout, decreases when the payment is confirmed and is restored on cancellation; tested with simultaneous purchases |
| A8 | Order history: customers see their orders with date, products, total and status | Alexia | Done: order list, order details with a status timeline, refunds page; customers can cancel an order until it is shipped |
| A9 | Administration panel: separate admin role; product and category CRUD with image upload; order list filterable by status with transitions New → Paid → Shipped → Delivered, or Cancelled | Denis | Done: React admin panel for orders (filters, status changes, refunds), products, categories and collections (with image upload) and customers (read-only) |
| A10 | Basic security: server-side validation, CSRF protection, ORM or parameterised queries; admin pages and API endpoints blocked on the server for regular users | Denis | Done: server-side validation, ORM, CSRF middleware, origin check and SameSite refresh cookie; admin API returns 401 to visitors and 403 to customers; every API route is covered by a security test |
| A11 | Responsive design: all customer-facing pages usable on a 360 px wide screen | Alexia | Done: customer pages checked from 320 px to 1280 px |
| A12 | Automated tests: at least 10 tests, run with a single command, covering at least the cart, total calculation and payment confirmation | Denis | Done: 1041 backend tests run with `pytest`, including cart, totals, payment confirmation, simultaneous actions and whole customer and administrator scenarios; also 73 component tests (`npm test`) and 16 end-to-end runs in a real browser (`npm run test:e2e`) |

### Bonus features (B1–B7)

| No. | Task | Points | Assigned to | Status |
|---:|---|---|---|---|
| B1 | Filtered search: combinable filters by category, price range and availability, sorting by price and date added, filters kept in the URL | 5 | Denis (API), Alexia (interface) | Done: search, category, price range, availability and sorting combined in the shop and kept in the URL |
| B2 | Recommendations: "Similar products" or "Frequently bought together", computed from data (category, attributes or orders) | 4 | Alexia | Done: similar products on every product page, computed from collection, category, price and stock |
| B3 | Reviews and ratings: only buyers can review; average rating in the catalogue; administrators can hide a review | 4 | Denis (API), Alexia (interface) | Done: buyers review products on the product page, average rating in the catalogue, administrators hide reviews or show them again |
| B4 | Sales dashboard: daily sales chart, top 5 products and average order value for a selected time interval | 3 | Denis (API), Alexia (dashboard) | Done: dashboard with daily sales, top 5 products and average order value for the last 7, 30 or 90 days or any dates, calculated by the server |
| B5 | Discount codes: percentage or fixed amount, with expiry date and maximum number of uses, validated on the server | 3 | Denis (backend), Alexia (checkout and admin pages) | Done: percentage and fixed codes applied at checkout, with expiry and maximum uses checked by the server, managed in the administration panel |
| B6 | Transactional email: order confirmation email sent through Mailtrap | 5 | Denis | Done: confirmation, shipped, delivered and refund emails in the Mailtrap inbox, sent once with retries; paid orders ship automatically after 5 minutes |
| B7 | Wishlist: favourites list for authenticated users, with the option to move items to the cart | 2 | Alexia | Done: favourites saved in the account, hearts on product cards and pages, moved to the bag within the stock limits |

Bonus points count only once A1–A12 work, up to a maximum of 20. Order of work agreed at P2: B1, B6, B2, B3, then B4, B5, B7.

---

## AI Tools Used

As the course rules require, the team declares the AI tools used in this project. Every team member reviewed the AI-assisted work and can explain the resulting code.

| Tool | Used for |
|---|---|
| **Claude** (Anthropic, through Claude Code) | Help with code and implementation: writing and reviewing code, debugging, setting up the local environment, and drafting documentation |
| **ChatGPT** (OpenAI) | Generating the product and collection images for the catalogue |

---

## Authors

**Alexia Dinca**  
Frontend & Full-Stack Developer

**Denis Ghiluta**  
Backend & Database Developer
