"""Admin catalogue API: create, edit, delete, images, customers (task 3.2; spec A9/A10)."""
from decimal import Decimal
from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.catalog.models import Category, Collection, Product, ProductImage
from apps.inventory import services as inventory
from apps.orders.models import OrderItem

User = get_user_model()

pytestmark = pytest.mark.django_db

PRODUCTS = "/api/admin/products/"


@pytest.fixture(autouse=True)
def _catalogue(catalogue):
    """Seeded catalogue: MN-AH-P has stock 8."""


@pytest.fixture
def admin():
    return User.objects.create_superuser(email="admin@example.com", password="Parfum-de-nuit-26", first_name="Admin", last_name="Maison")


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def api(admin):
    return client_for(admin)


def image_file(name="photo.jpg", fmt="JPEG", size=(40, 40)):
    buffer = BytesIO()
    Image.new("RGB", size, (100, 30, 50)).save(buffer, fmt)
    content_type = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif"}[fmt]
    return SimpleUploadedFile(name, buffer.getvalue(), content_type)


def new_product_payload(**overrides):
    data = {
        "sku": "mn-test-p",
        "name": "Test Parfum",
        "category": "fine-fragrances",
        "collection": "after-hours",
        "price": "499.00",
        "stock_quantity": 5,
        "description": "A test fragrance.",
    }
    data.update(overrides)
    return data


# --- Access -------------------------------------------------------------------


@pytest.mark.parametrize(
    "method, url",
    [
        ("post", PRODUCTS),
        ("patch", f"{PRODUCTS}after-hours-eau-de-parfum/"),
        ("delete", f"{PRODUCTS}after-hours-eau-de-parfum/"),
        ("post", f"{PRODUCTS}after-hours-eau-de-parfum/images/"),
        ("get", "/api/admin/categories/"),
        ("post", "/api/admin/collections/"),
        ("get", "/api/admin/customers/"),
    ],
)
def test_visitors_get_401_and_customers_403(customer, method, url):
    assert getattr(client_for(), method)(url, {}, format="json").status_code == 401
    assert getattr(client_for(customer), method)(url, {}, format="json").status_code == 403


# --- Products -----------------------------------------------------------------


def test_create_product(api):
    response = api.post(PRODUCTS, new_product_payload(), format="json")

    assert response.status_code == 201
    body = response.json()
    assert body["sku"] == "MN-TEST-P"  # normalised
    assert body["slug"] == "test-parfum"  # generated from the name
    assert body["category"]["slug"] == "fine-fragrances"
    assert body["price"] == "499.00"
    assert body["is_active"] is True


def test_new_product_appears_in_the_storefront(api):
    api.post(PRODUCTS, new_product_payload(), format="json")

    assert client_for().get("/api/products/test-parfum/").status_code == 200


@pytest.mark.parametrize(
    "field, value",
    [("price", "-1.00"), ("stock_quantity", -1), ("category", "no-such-category"), ("sku", "MN-AH-P"), ("slug", "after-hours-eau-de-parfum")],
)
def test_invalid_product_is_rejected(api, field, value):
    response = api.post(PRODUCTS, new_product_payload(**{field: value}), format="json")

    assert response.status_code == 400
    assert field in response.json()


def test_edit_product_fields(api):
    response = api.patch(f"{PRODUCTS}after-hours-eau-de-parfum/", {"price": "620.00", "tagline": "New tagline"}, format="json")

    assert response.status_code == 200
    product = Product.objects.get(sku="MN-AH-P")
    assert product.price == Decimal("620.00")
    assert product.tagline == "New tagline"
    assert product.stock_quantity == 8  # untouched


def test_storefront_reflects_admin_edits(api):
    api.patch(f"{PRODUCTS}after-hours-eau-de-parfum/", {"is_active": False}, format="json")

    assert client_for().get("/api/products/after-hours-eau-de-parfum/").status_code == 404


def test_blank_slug_on_edit_keeps_the_current_slug(api):
    api.patch(f"{PRODUCTS}after-hours-eau-de-parfum/", {"slug": ""}, format="json")

    assert Product.objects.get(sku="MN-AH-P").slug == "after-hours-eau-de-parfum"


def test_stock_edit_cannot_go_below_reserved_units(api, make_order):
    product = Product.objects.get(sku="MN-AH-P")
    order = make_order(subtotal=Decimal("2950.00"), delivery_cost=Decimal("0.00"), total=Decimal("2950.00"))
    OrderItem.objects.create(order=order, product=product, product_name=product.name, sku=product.sku,
                             unit_price=product.price, quantity=5, line_total=product.price * 5)
    inventory.reserve_for_order(order)

    response = api.patch(f"{PRODUCTS}after-hours-eau-de-parfum/", {"stock_quantity": 4, "price": "1.00"}, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "stock_below_reserved"
    product.refresh_from_db()
    assert product.stock_quantity == 8
    assert product.price == Decimal("590.00")  # the whole edit was rolled back

    assert api.patch(f"{PRODUCTS}after-hours-eau-de-parfum/", {"stock_quantity": 5}, format="json").status_code == 200


def test_unordered_product_is_deleted_with_its_images(api, temporary_media):
    api.post(PRODUCTS, new_product_payload(), format="json")
    api.post(f"{PRODUCTS}test-parfum/images/", {"image": image_file()}, format="multipart")
    stored = temporary_media / ProductImage.objects.get(product__sku="MN-TEST-P").image.name

    response = api.delete(f"{PRODUCTS}test-parfum/")

    assert response.status_code == 204
    assert not Product.objects.filter(sku="MN-TEST-P").exists()
    assert not stored.exists()


def test_ordered_product_is_deactivated_instead_of_deleted(api, make_order):
    product = Product.objects.get(sku="MN-AH-P")
    OrderItem.objects.create(order=make_order(), product=product, product_name=product.name, sku=product.sku,
                             unit_price=product.price, quantity=1, line_total=product.price)

    response = api.delete(f"{PRODUCTS}after-hours-eau-de-parfum/")

    assert response.status_code == 200
    assert response.json()["deactivated"] is True
    product.refresh_from_db()
    assert product.is_active is False


def test_put_is_not_allowed(api):
    assert api.put(f"{PRODUCTS}after-hours-eau-de-parfum/", new_product_payload(), format="json").status_code == 405


# --- Product images -------------------------------------------------------------


def test_upload_image_and_choose_primary(api):
    url = f"{PRODUCTS}after-hours-eau-de-parfum/images/"

    response = api.post(url, {"image": image_file("bottle.png", "PNG"), "alt_text": "Bottle", "is_primary": True}, format="multipart")

    assert response.status_code == 201
    assert response.json()["is_primary"] is True
    assert response.json()["image"].startswith("http://testserver/media/products/")
    product = Product.objects.get(sku="MN-AH-P")
    assert product.images.filter(is_primary=True).count() == 1
    assert product.primary_image.alt_text == "Bottle"


def test_first_image_of_a_product_becomes_primary(api):
    api.post(PRODUCTS, new_product_payload(), format="json")

    body = api.post(f"{PRODUCTS}test-parfum/images/", {"image": image_file()}, format="multipart").json()

    assert body["is_primary"] is True


@pytest.mark.parametrize(
    "upload",
    [
        lambda: image_file("anim.gif", "GIF"),
        lambda: SimpleUploadedFile("fake.jpg", b"not an image at all", "image/jpeg"),
    ],
)
def test_only_real_jpeg_png_or_webp_images_are_accepted(api, upload):
    response = api.post(f"{PRODUCTS}after-hours-eau-de-parfum/images/", {"image": upload()}, format="multipart")

    assert response.status_code == 400
    assert "image" in response.json()


def test_images_over_5_mb_are_rejected(api, monkeypatch):
    monkeypatch.setattr("apps.catalog.admin_serializers.MAX_IMAGE_BYTES", 100)

    response = api.post(f"{PRODUCTS}after-hours-eau-de-parfum/images/", {"image": image_file()}, format="multipart")

    assert response.status_code == 400


def test_switch_primary_and_delete_images(api):
    url = f"{PRODUCTS}after-hours-eau-de-parfum/images/"
    product = Product.objects.get(sku="MN-AH-P")
    old_primary = product.primary_image
    new = api.post(url, {"image": image_file()}, format="multipart").json()

    assert api.patch(f"{url}{new['id']}/", {"is_primary": True, "alt_text": "New"}, format="json").status_code == 200
    assert product.primary_image.pk == new["id"]

    # The primary cannot simply be unset; another image must be chosen instead.
    assert api.patch(f"{url}{new['id']}/", {"is_primary": False}, format="json").status_code == 400

    assert api.delete(f"{url}{new['id']}/").status_code == 204
    assert product.primary_image.pk == old_primary.pk  # promoted again


def test_image_of_another_product_is_not_found(api):
    other_image = Product.objects.get(sku="MN-GH-P").primary_image

    assert api.delete(f"{PRODUCTS}after-hours-eau-de-parfum/images/{other_image.pk}/").status_code == 404


# --- Categories and collections ---------------------------------------------------


def test_category_crud(api):
    created = api.post("/api/admin/categories/", {"name": "Bath Rituals", "description": "Soaps and oils"}, format="json")
    assert created.status_code == 201
    assert created.json()["slug"] == "bath-rituals"

    assert api.patch("/api/admin/categories/bath-rituals/", {"sort_order": 9}, format="json").json()["sort_order"] == 9
    assert api.delete("/api/admin/categories/bath-rituals/").status_code == 204
    assert not Category.objects.filter(slug="bath-rituals").exists()


def test_category_list_shows_product_counts(api):
    counts = {c["slug"]: c["product_count"] for c in api.get("/api/admin/categories/").json()}

    assert counts["limited-gift-sets"] == 2


def test_category_with_products_cannot_be_deleted(api):
    response = api.delete("/api/admin/categories/fine-fragrances/")

    assert response.status_code == 409
    assert response.json()["code"] == "protected"


def test_collection_crud_with_image(api):
    created = api.post(
        "/api/admin/collections/",
        {"name": "Velours Noir", "tagline": "Le soir", "launch_year": 2027, "image": image_file()},
        format="multipart",
    )
    assert created.status_code == 201
    assert created.json()["image"].startswith("http://testserver/media/collections/")

    assert api.patch("/api/admin/collections/velours-noir/", {"launch_year": 1999}, format="json").status_code == 400
    assert api.delete("/api/admin/collections/velours-noir/").status_code == 204
    assert not Collection.objects.filter(slug="velours-noir").exists()


def test_collection_with_products_cannot_be_deleted(api):
    assert api.delete("/api/admin/collections/after-hours/").status_code == 409


# --- Customers -----------------------------------------------------------------------


def test_customer_list_shows_minimal_data(api, customer, make_order):
    make_order()

    body = api.get("/api/admin/customers/").json()

    assert body["count"] == 1  # admins are not listed
    row = body["results"][0]
    assert row["email"] == customer.email
    assert row["order_count"] == 1
    assert "password" not in row
    assert set(row) == {
        "id", "email", "first_name", "last_name", "phone_number", "is_active",
        "date_joined", "last_login", "order_count", "paid_order_count", "address_count",
    }


def test_customers_are_read_only(api, customer):
    url = f"/api/admin/customers/{customer.pk}/"

    assert api.get(url).status_code == 200
    assert api.patch(url, {"email": "x@example.com"}, format="json").status_code == 405
    assert api.delete(url).status_code == 405
