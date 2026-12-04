"""Security gate over the whole API (spec A10; P3 plan 3.6)."""
import re
from io import BytesIO

import pytest
from django.conf import settings
from django.contrib import admin as django_admin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from django.urls import get_resolver
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.catalog.models import Product
from apps.orders.models import Order
from apps.payments.models import Payment, WebhookEvent
from apps.inventory.models import StockReservation
from apps.users.models import User

pytestmark = pytest.mark.django_db

PASSWORD = "Parfum-de-nuit-26"
ALLOWED_ORIGIN = "http://localhost:5173"
EVIL_ORIGIN = "https://evil.example"


def client_for(user=None):
    # A server error must be a 500 response here, not an exception in the test.
    client = APIClient(raise_request_exception=False)
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def admin(db):
    return User.objects.create_superuser(
        email="admin@example.com", password=PASSWORD, first_name="Admin", last_name="Maison"
    )


@pytest.fixture(autouse=True)
def allowed_origin(settings):
    settings.CORS_ALLOWED_ORIGINS = [ALLOWED_ORIGIN]


# --- Every endpoint is public, customer or admin on purpose ----------------------

PUBLIC = {
    "api/health/",
    "api/categories/",
    "api/categories/{slug}/",
    "api/collections/",
    "api/collections/{slug}/",
    "api/products/",
    "api/products/{slug}/",
    "api/products/{slug}/recommendations/",
    "api/delivery-methods/",
    "api/cart/quote/",
    "api/auth/register/",
    "api/auth/login/",
    "api/auth/refresh/",
    "api/auth/logout/",
    "api/payments/webhook/",  # protected by Stripe's signature
}
# Reading is public, writing needs a customer.
PUBLIC_READ = {"api/products/{slug}/reviews/"}
CUSTOMER = {
    "api/products/{slug}/reviews/mine/",
    "api/auth/me/",
    "api/addresses/",
    "api/addresses/{pk}/",
    "api/addresses/{pk}/default/",
    "api/cart/",
    "api/cart/items/",
    "api/cart/items/{item_id}/",
    "api/cart/merge/",
    "api/orders/",
    "api/orders/quote/",
    "api/orders/{number}/",
    "api/orders/{number}/cancel/",
    "api/payments/intent/",
    "api/wishlist/",
    "api/wishlist/{item_id}/",
    "api/wishlist/{item_id}/move-to-cart/",
}
METHODS = ("get", "post", "put", "patch", "delete")


def api_routes():
    def walk(patterns, prefix=""):
        for pattern in patterns:
            path = prefix + str(pattern.pattern)
            if hasattr(pattern, "url_patterns"):
                yield from walk(pattern.url_patterns, path)
            elif path.startswith("api/"):
                path = re.sub(r"\(\?P<(\w+)>[^)]*\)", r"{\1}", path)
                path = re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", path)
                yield path.replace("^", "").replace("$", "")

    return sorted(set(walk(get_resolver().url_patterns)))


def url(route):
    return "/" + re.sub(r"\{\w+\}", "1", route)


def is_admin_route(route):
    return route.startswith("api/admin/")


def test_every_route_is_classified():
    """A new endpoint must be added to PUBLIC or CUSTOMER here, or live under /api/admin/."""
    unclassified = {route for route in api_routes() if not is_admin_route(route)} - PUBLIC - PUBLIC_READ - CUSTOMER
    assert unclassified == set()
    assert PUBLIC | PUBLIC_READ | CUSTOMER <= set(api_routes())


@pytest.mark.parametrize("route", [route for route in api_routes() if route not in PUBLIC])
def test_visitor_is_refused(route):
    for method in METHODS:
        if method == "get" and route in PUBLIC_READ:
            continue
        assert getattr(client_for(), method)(url(route)).status_code == 401, method


@pytest.mark.parametrize("route", [route for route in api_routes() if is_admin_route(route)])
def test_customer_is_refused_on_admin_routes(route, customer):
    customer.is_staff = True  # the role decides, not is_staff
    customer.save()
    for method in METHODS:
        assert getattr(client_for(customer), method)(url(route)).status_code == 403, method


def test_administrator_who_loses_the_role_is_refused_at_once(admin):
    client = client_for(admin)
    assert client.get("/api/admin/orders/").status_code == 200

    User.objects.filter(pk=admin.pk).update(role=User.Role.CUSTOMER)

    assert client.get("/api/admin/orders/").status_code == 403


def test_deactivated_account_is_refused_at_once(customer):
    client = client_for(customer)
    User.objects.filter(pk=customer.pk).update(is_active=False)

    assert client.get("/api/orders/").status_code == 401


def test_customer_cannot_use_another_customers_objects(customer, make_order):
    other = User.objects.create_user(email="ion@example.com", password=PASSWORD)
    order = make_order(user=other)
    client = client_for(customer)

    assert client.get(f"/api/orders/{order.number}/").status_code == 404
    assert client.post(f"/api/orders/{order.number}/cancel/").status_code == 404
    response = client.post("/api/payments/intent/", {"order_number": order.number}, format="json")
    assert response.status_code in (404, 503)  # 503: no Stripe key in tests
    order.refresh_from_db()
    assert order.status == Order.Status.NEW


# --- CSRF: the cookie endpoints accept only the store's own origin ----------------

AUTH_ENDPOINTS = ["register", "login", "refresh", "logout"]


def login(client, user, **headers):
    return client.post("/api/auth/login/", {"email": user.email, "password": PASSWORD}, format="json", **headers)


@pytest.mark.parametrize("endpoint", AUTH_ENDPOINTS)
@pytest.mark.parametrize(
    "headers",
    [
        {"HTTP_ORIGIN": EVIL_ORIGIN},
        {"HTTP_ORIGIN": "null"},
        {"HTTP_ORIGIN": ALLOWED_ORIGIN + ".evil.example"},
        {"HTTP_ORIGIN": "http://localhost:9999"},
        {"HTTP_REFERER": EVIL_ORIGIN + "/page"},
        {"HTTP_ORIGIN": EVIL_ORIGIN, "HTTP_REFERER": ALLOWED_ORIGIN + "/"},
        {"HTTP_SEC_FETCH_SITE": "cross-site"},
    ],
)
def test_other_origins_are_refused(customer, endpoint, headers):
    client = client_for()
    cookie = login(client, customer).cookies["mn_refresh"].value

    response = client.post(f"/api/auth/{endpoint}/", {"email": customer.email, "password": PASSWORD}, format="json", **headers)

    assert response.status_code == 403
    assert "mn_refresh" not in response.cookies  # the session is neither replaced nor deleted
    client.cookies["mn_refresh"] = cookie
    assert client.post("/api/auth/refresh/").status_code == 200  # and not blacklisted


@pytest.mark.parametrize(
    "headers",
    [
        {"HTTP_ORIGIN": ALLOWED_ORIGIN, "HTTP_SEC_FETCH_SITE": "same-site"},
        {"HTTP_ORIGIN": "http://testserver", "HTTP_SEC_FETCH_SITE": "same-origin"},
        {"HTTP_REFERER": ALLOWED_ORIGIN + "/login"},
        {},  # not a browser: there is no victim's cookie to abuse
    ],
)
def test_own_origin_keeps_working(customer, headers):
    client = client_for()

    assert login(client, customer, **headers).status_code == 200
    assert client.post("/api/auth/refresh/", **headers).status_code == 200
    assert client.post("/api/auth/logout/", **headers).status_code == 204


def test_html_forms_cannot_log_in(customer):
    data = {"email": customer.email, "password": PASSWORD}

    assert client_for().post("/api/auth/login/", data, format="multipart").status_code == 415
    body = "email=a%40b.ro&password=x"
    response = client_for().post("/api/auth/login/", body, content_type="application/x-www-form-urlencoded")
    assert response.status_code == 415


def test_refresh_cookie_is_protected(customer):
    cookie = login(client_for(), customer).cookies["mn_refresh"]

    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Lax"
    assert cookie["path"] == "/api/auth/"


def test_the_cookie_alone_opens_nothing(customer):
    client = client_for()
    login(client, customer)

    assert client.get("/api/auth/me/").status_code == 401
    assert client.post("/api/orders/", {}, format="json").status_code == 401


def test_cors_allows_only_the_store(customer):
    response = client_for().get("/api/products/", HTTP_ORIGIN=EVIL_ORIGIN)
    assert "Access-Control-Allow-Origin" not in response

    response = client_for().get("/api/products/", HTTP_ORIGIN=ALLOWED_ORIGIN)
    assert response["Access-Control-Allow-Origin"] == ALLOWED_ORIGIN
    assert not getattr(settings, "CORS_ALLOW_ALL_ORIGINS", False)


# --- Validation: bad input is a 4xx answer, never a server error --------------------

HUGE = "9" * 40


@pytest.mark.parametrize("value", ["%00", "a%00b", HUGE, "%27%20OR%201=1--", "%3Cscript%3E", "%F0%9F%98%80"])
def test_hostile_values_in_the_address(value, customer, admin):
    for route in api_routes():
        if "{" not in route:
            continue
        path = "/" + re.sub(r"\{\w+\}", value, route)
        user = admin if is_admin_route(route) else customer
        for method in ("get", "patch", "delete"):
            status = getattr(client_for(user), method)(path, {}, format="json").status_code
            assert 400 <= status < 500, (method, path, status)


@pytest.mark.parametrize("value", ["%00", HUGE, "-1", "%27%20OR%201=1--", "%F0%9F%98%80"])
@pytest.mark.parametrize("name", ["search", "category", "collection", "page", "page_size", "status", "payment_status", "is_active", "is_hidden", "rating", "product"])
def test_hostile_values_in_the_query(name, value, customer, admin, catalogue):
    for path in ("/api/products/", "/api/admin/products/", "/api/admin/orders/", "/api/admin/customers/", "/api/admin/reviews/"):
        status = client_for(admin).get(f"{path}?{name}={value}").status_code
        assert status < 500, (path, status)


@pytest.mark.parametrize("body", [[], "text", 1, None, {"items": "x"}, {"items": [None]}, {"product_id": 10**40, "quantity": 1},
                                  {"order_number": ["x"]}, {"order_number": "a\x00b"}, {"address_id": 10**40, "delivery_method_id": 10**40},
                                  {"email": {"a": 1}, "password": ["x"]}, {"email": "a\x00@b.ro", "password": "a\x00b"}, {"status": {"a": 1}}])
def test_hostile_bodies(body, customer, admin):
    for route in api_routes():
        if route == "api/payments/webhook/":
            continue
        user = admin if is_admin_route(route) else customer
        status = client_for(user).post(url(route), body, format="json").status_code
        assert status < 500 or status == 503, (route, status)


def test_malformed_json_is_400(customer):
    for path in ("/api/auth/login/", "/api/cart/quote/", "/api/orders/"):
        response = client_for(customer).post(path, "{not json", content_type="application/json")
        assert response.status_code == 400, path


def test_search_text_is_never_run_as_sql(catalogue):
    before = Product.objects.count()

    response = client_for().get("/api/products/", {"search": "'; DROP TABLE products; --"})

    assert (response.status_code, response.json()["count"]) == (200, 0)
    assert Product.objects.count() == before


def test_server_errors_show_no_details(customer, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("internal text")

    monkeypatch.setattr("apps.orders.views._own_orders", broken)

    response = client_for(customer).get("/api/orders/")

    assert response.status_code == 500
    assert b"internal text" not in response.content


# --- Uploads ----------------------------------------------------------------------


def picture(image_format="PNG"):
    buffer = BytesIO()
    Image.new("RGB", (2, 2)).save(buffer, image_format)
    return buffer.getvalue()


@pytest.mark.parametrize(
    "name, content",
    [
        ("page.html", b"<script>alert(1)</script>"),
        ("logo.svg", b"<svg xmlns='http://www.w3.org/2000/svg' onload='alert(1)'/>"),
        ("photo.png", b"<script>alert(1)</script>"),
        ("photo.gif", picture("GIF")),
        ("photo.png", picture("BMP")),
        ("photo.html", picture()),
        ("photo.pdf", picture()),  # a real picture with another kind of name
        ("photo.png", picture() + b"0" * (5 * 1024 * 1024)),
    ],
)
def test_only_real_pictures_are_accepted(admin, catalogue, name, content):
    product = Product.objects.get(sku="MN-AH-P")
    before = product.images.count()

    response = client_for(admin).post(
        f"/api/admin/products/{product.slug}/images/",
        {"image": SimpleUploadedFile(name, content, content_type="image/png"), "alt_text": "x"},
        format="multipart",
    )

    assert response.status_code == 400
    assert product.images.count() == before


@pytest.mark.parametrize("name, image_format", [("a.png", "PNG"), ("a.JPG", "JPEG"), ("a.jpeg", "JPEG"), ("a.webp", "WEBP")])
def test_pictures_are_accepted(admin, catalogue, name, image_format):
    product = Product.objects.get(sku="MN-AH-P")

    response = client_for(admin).post(
        f"/api/admin/products/{product.slug}/images/",
        {"image": SimpleUploadedFile(name, picture(image_format), content_type="image/png"), "alt_text": "x"},
        format="multipart",
    )

    assert response.status_code == 201


# --- The Django admin cannot bypass the order, payment and stock rules ---------------


def admin_request(user):
    request = RequestFactory().get("/admin/")
    request.user = user
    return request


@pytest.mark.parametrize("model", [Order, Payment, WebhookEvent, StockReservation])
def test_records_are_read_only_in_the_django_admin(admin, model):
    model_admin = django_admin.site._registry[model]
    request = admin_request(admin)

    assert model_admin.has_view_permission(request)
    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_change_permission(request)
    assert not model_admin.has_delete_permission(request)


def test_django_admin_does_not_change_stock(admin, catalogue):
    model_admin = django_admin.site._registry[Product]
    product = Product.objects.get(sku="MN-AH-P")

    assert "stock_quantity" in model_admin.get_readonly_fields(admin_request(admin), product)
    assert "stock_quantity" not in model_admin.list_editable


def test_django_admin_does_not_overwrite_stock_sold_meanwhile(admin, catalogue):
    model_admin = django_admin.site._registry[Product]
    product = Product.objects.get(sku="MN-AH-P")
    Product.objects.filter(pk=product.pk).update(stock_quantity=1)  # a payment after the form was opened

    product.name = "New name"
    form = type("Form", (), {"changed_data": ["name"]})()
    model_admin.save_model(admin_request(admin), product, form, change=True)

    product.refresh_from_db()
    assert (product.name, product.stock_quantity) == ("New name", 1)


def test_customer_cannot_open_the_django_admin(client, customer):
    client.force_login(customer)
    assert client.get("/admin/orders/order/").status_code == 302  # to the sign-in page
