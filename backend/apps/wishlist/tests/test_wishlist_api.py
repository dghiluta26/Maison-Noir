"""Wishlist API (spec B7)."""
import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.catalog.models import Product
from apps.inventory.services import reserve_for_order
from apps.orders.models import OrderItem
from apps.users.models import User
from apps.wishlist.models import WishlistItem

pytestmark = pytest.mark.django_db

WISHLIST = "/api/wishlist/"


@pytest.fixture
def radu(db):
    return User.objects.create_user(email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M")


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


def product(sku, **changes):
    if changes:
        Product.objects.filter(sku=sku).update(**changes)
    return Product.objects.get(sku=sku)


def add(user, prod):
    return client_for(user).post(WISHLIST, {"product_id": prod.pk}, format="json")


def saved_skus(user):
    return [item["product"]["sku"] for item in client_for(user).get(WISHLIST).json()]


def test_visitor_is_refused():
    assert client_for().get(WISHLIST).status_code == 401
    assert client_for().post(WISHLIST, {"product_id": 1}, format="json").status_code == 401
    assert client_for().delete(f"{WISHLIST}1/").status_code == 401


def test_new_customer_has_no_favourites(customer):
    response = client_for(customer).get(WISHLIST)

    assert response.status_code == 200
    assert response.json() == []


def test_product_is_saved(customer, catalogue):
    perfume = product("MN-AH-P")

    response = add(customer, perfume)

    assert response.status_code == 201
    body = response.json()
    assert body["product"]["id"] == perfume.pk
    assert body["product"]["price"] == f"{perfume.price:.2f}"
    assert body["product"]["primary_image"]["image"].startswith("http://testserver/media/")
    assert body["is_active"] is True
    assert client_for(customer).get(WISHLIST).json() == [body]


def test_favourites_are_kept_after_signing_in_again(customer, catalogue):
    add(customer, product("MN-AH-P"))

    assert saved_skus(User.objects.get(pk=customer.pk)) == ["MN-AH-P"]


def test_newest_favourite_is_first(customer, catalogue):
    for sku in ("MN-AH-P", "MN-AH-C", "MN-GH-P"):
        add(customer, product(sku))

    assert saved_skus(customer) == ["MN-GH-P", "MN-AH-C", "MN-AH-P"]


def test_product_is_saved_only_once(customer, catalogue):
    perfume = product("MN-AH-P")
    first = add(customer, perfume)

    again = add(customer, perfume)

    assert again.status_code == 200
    assert again.json() == first.json()
    assert WishlistItem.objects.count() == 1


def test_database_refuses_a_second_copy(customer, catalogue):
    perfume = product("MN-AH-P")
    WishlistItem.objects.create(user=customer, product=perfume)

    with pytest.raises(IntegrityError), transaction.atomic():
        WishlistItem.objects.create(user=customer, product=perfume)


@pytest.mark.parametrize("body", [{}, {"product_id": "x"}, {"product_id": 0}, {"product_id": None}, []])
def test_invalid_body_is_400(customer, body):
    assert client_for(customer).post(WISHLIST, body, format="json").status_code == 400


@pytest.mark.parametrize("product_id", [999_999, 10**30])
def test_unknown_product_is_409(customer, catalogue, product_id):
    response = client_for(customer).post(WISHLIST, {"product_id": product_id}, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "product_unavailable"


def test_inactive_product_cannot_be_added(customer, catalogue):
    assert add(customer, product("MN-AH-P", is_active=False)).status_code == 409
    assert not WishlistItem.objects.exists()


def test_product_no_longer_sold_stays_saved(customer, catalogue):
    add(customer, product("MN-AH-P"))
    product("MN-AH-P", is_active=False)

    [item] = client_for(customer).get(WISHLIST).json()

    assert item["is_active"] is False
    assert item["product"]["sku"] == "MN-AH-P"


def test_sold_out_product_can_be_saved(customer, catalogue):
    response = add(customer, product("MN-AH-P", stock_quantity=0))

    assert response.status_code == 201
    assert response.json()["product"]["in_stock"] is False


def test_reserved_units_are_not_available(customer, radu, catalogue, make_order):
    perfume = product("MN-AH-P", stock_quantity=1)
    order = make_order(user=radu)
    OrderItem.objects.create(
        order=order, product=perfume, product_name=perfume.name, sku=perfume.sku,
        quantity=1, unit_price=perfume.price, line_total=perfume.price,
    )
    reserve_for_order(order)

    assert add(customer, perfume).json()["product"]["in_stock"] is False


def test_favourites_are_private(customer, radu, catalogue):
    perfume = product("MN-AH-P")
    item_id = add(customer, perfume).json()["id"]

    assert saved_skus(radu) == []
    assert client_for(radu).delete(f"{WISHLIST}{item_id}/").status_code == 404
    assert saved_skus(customer) == ["MN-AH-P"]


def test_two_customers_can_save_the_same_product(customer, radu, catalogue):
    perfume = product("MN-AH-P")

    assert add(customer, perfume).status_code == 201
    assert add(radu, perfume).status_code == 201


def test_favourite_is_removed(customer, catalogue):
    item_id = add(customer, product("MN-AH-P")).json()["id"]
    add(customer, product("MN-AH-C"))

    assert client_for(customer).delete(f"{WISHLIST}{item_id}/").status_code == 204
    assert saved_skus(customer) == ["MN-AH-C"]
    assert client_for(customer).delete(f"{WISHLIST}{item_id}/").status_code == 404


def test_number_of_queries_does_not_grow(customer, catalogue, django_assert_num_queries):
    client = client_for(customer)
    WishlistItem.objects.bulk_create(WishlistItem(user=customer, product=p) for p in Product.objects.all()[:10])

    with django_assert_num_queries(4):  # user, favourites, products, images
        client.get(WISHLIST)
