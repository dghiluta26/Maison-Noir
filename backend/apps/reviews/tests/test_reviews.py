"""Product reviews (spec B3; task 4.4)."""
import threading

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.catalog.models import Product
from apps.orders.models import Order, OrderItem
from apps.reviews.models import Review
from apps.reviews.services import AlreadyReviewed, create_review
from apps.users.models import User

pytestmark = pytest.mark.django_db

Status = Order.Status
PaymentStatus = Order.PaymentStatus
PASSWORD = "Parfum-de-nuit-26"


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def product(catalogue):
    return Product.objects.get(sku="MN-AH-P")


@pytest.fixture
def admin(db):
    return User.objects.create_superuser(
        email="admin@example.com", password=PASSWORD, first_name="Admin", last_name="Maison"
    )


@pytest.fixture
def other(db):
    return User.objects.create_user(email="ion@example.com", password=PASSWORD, first_name="Ion", last_name="ionescu")


@pytest.fixture
def buy(make_order):
    def factory(user, product, status=Status.PAID, payment_status=PaymentStatus.PAID):
        order = make_order(user=user, status=status, payment_status=payment_status, paid_at=timezone.now())
        OrderItem.objects.create(
            order=order, product=product, product_name=product.name, sku=product.sku,
            unit_price=product.price, quantity=1, line_total=product.price,
        )
        return order

    return factory


@pytest.fixture
def buyer(customer, product, buy):
    buy(customer, product)
    return customer


def url(product):
    return f"/api/products/{product.slug}/reviews/"


def write(user, product, **body):
    return client_for(user).post(url(product), {"rating": 5, "comment": "Lovely.", **body}, format="json")


def mine(user, product):
    return client_for(user).get(f"{url(product)}mine/").json()


def catalogue_rating(product):
    detail = client_for().get(f"/api/products/{product.slug}/").json()
    rows = client_for().get("/api/products/", {"search": product.sku}).json()["results"]
    listed = next(row for row in rows if row["sku"] == product.sku)
    rating = (detail["rating_average"], detail["review_count"])
    assert (listed["rating_average"], listed["review_count"]) == rating
    return rating


# --- Writing --------------------------------------------------------------------


@pytest.mark.parametrize("status", [Status.PAID, Status.SHIPPED, Status.DELIVERED])
def test_buyer_can_review(customer, product, buy, status):
    buy(customer, product, status=status)
    assert mine(customer, product) == {"review": None, "can_review": True, "reason": None}

    response = write(customer, product, rating=4, comment="  Warm and elegant.  ")

    assert response.status_code == 201
    review = Review.objects.get()
    assert (review.user, review.product, review.rating, review.comment) == (customer, product, 4, "Warm and elegant.")
    assert response.json()["author"] == "Ana P."


def test_visitor_cannot_review(product):
    assert write(None, product).status_code == 401
    assert client_for().get(f"{url(product)}mine/").status_code == 401


@pytest.mark.parametrize(
    "status, payment_status",
    [
        (Status.NEW, PaymentStatus.UNPAID),
        (Status.CANCELLED, PaymentStatus.UNPAID),
        (Status.CANCELLED, PaymentStatus.REFUNDED),
        (Status.PAID, PaymentStatus.REFUND_PENDING),
    ],
)
def test_unpaid_cancelled_or_refunded_purchase_does_not_count(customer, product, buy, status, payment_status):
    buy(customer, product, status=status, payment_status=payment_status)

    response = write(customer, product)

    assert (response.status_code, response.json()["code"]) == (403, "not_verified_buyer")
    assert mine(customer, product) == {"review": None, "can_review": False, "reason": "not_verified_buyer"}
    assert not Review.objects.exists()


def test_refund_of_one_order_does_not_hide_another_purchase(customer, product, buy):
    buy(customer, product, status=Status.CANCELLED, payment_status=PaymentStatus.REFUNDED)
    buy(customer, product, status=Status.DELIVERED)

    assert write(customer, product).status_code == 201


def test_purchase_of_another_product_or_by_another_customer_does_not_count(buyer, product, other):
    another = Product.objects.get(sku="MN-AH-C")

    assert write(buyer, another).status_code == 403
    assert write(other, product).status_code == 403


def test_second_review_is_refused(buyer, product, buy):
    write(buyer, product)
    buy(buyer, product)

    response = write(buyer, product, rating=1)

    assert (response.status_code, response.json()["code"]) == (409, "already_reviewed")
    assert Review.objects.get().rating == 5
    own = mine(buyer, product)
    assert (own["can_review"], own["reason"], own["review"]["rating"]) == (False, "already_reviewed", 5)


def test_hiding_a_review_does_not_allow_another_one(buyer, product):
    write(buyer, product)
    Review.objects.update(is_hidden=True)

    assert write(buyer, product).status_code == 409
    assert mine(buyer, product)["review"]["is_hidden"] is True


def test_author_product_and_hidden_flag_cannot_be_chosen(buyer, product, other):
    another = Product.objects.get(sku="MN-AH-C")

    body = {"rating": 5, "user": other.pk, "product": another.pk, "is_hidden": True, "created_at": "2020-01-01"}
    client_for(buyer).post(url(product), body, format="json")

    review = Review.objects.get()
    assert (review.user, review.product, review.is_hidden) == (buyer, product, False)
    assert review.created_at.year >= 2026


@pytest.mark.parametrize("rating", [0, 6, -1, 4.5, "x", None, "", 10**30])
def test_rating_must_be_1_to_5(buyer, product, rating):
    response = write(buyer, product, rating=rating)

    assert response.status_code == 400
    assert "rating" in response.json()
    assert not Review.objects.exists()


def test_comment_is_optional_and_limited(buyer, product):
    assert write(buyer, product, comment="x" * 2001).status_code == 400
    response = client_for(buyer).post(url(product), {"rating": 3}, format="json")
    assert (response.status_code, response.json()["comment"]) == (201, "")


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_customers_cannot_change_reviews(buyer, product, method):
    write(buyer, product)

    assert getattr(client_for(buyer), method)(url(product), {"rating": 1}, format="json").status_code == 405
    assert Review.objects.get().rating == 5


def test_inactive_or_unknown_product_is_404(buyer, product):
    Product.objects.filter(pk=product.pk).update(is_active=False)

    for path in (url(product), f"{url(product)}mine/", "/api/products/unknown/reviews/"):
        assert client_for(buyer).get(path).status_code == 404
    assert write(buyer, product).status_code == 404


def test_review_stays_after_a_later_refund(customer, product, buy):
    order = buy(customer, product)
    write(customer, product)
    Order.objects.filter(pk=order.pk).update(status=Status.CANCELLED, payment_status=PaymentStatus.REFUNDED)

    assert client_for().get(url(product)).json()["count"] == 1


# --- Reading --------------------------------------------------------------------


def test_public_list_is_newest_first_and_private(buyer, product, other, buy):
    buy(other, product)
    write(buyer, product, rating=5)
    write(other, product, rating=2, comment="<script>alert(1)</script>")

    response = client_for().get(url(product))
    data = response.json()

    assert (data["count"], [review["rating"] for review in data["results"]]) == (2, [2, 5])
    assert set(data["results"][0]) == {"id", "author", "rating", "comment", "created_at"}
    assert [review["author"] for review in data["results"]] == ["Ion I.", "Ana P."]
    assert data["results"][0]["comment"] == "<script>alert(1)</script>"  # plain text; React escapes it
    body = response.content.decode()
    assert buyer.email not in body and "Pop" not in body


def test_list_ignores_an_invalid_token(buyer, product):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer expired")

    assert client.get(url(product)).status_code == 200


def test_list_is_paginated_without_extra_queries(product, django_assert_max_num_queries):
    for number in range(12):
        user = User.objects.create_user(email=f"u{number}@example.com", password=None, first_name="U", last_name="V")
        Review.objects.create(user=user, product=product, rating=4)

    with django_assert_max_num_queries(3):
        data = client_for().get(url(product)).json()

    assert (data["count"], len(data["results"])) == (12, 10)
    assert len(client_for().get(url(product), {"page": 2}).json()["results"]) == 2


def test_average_and_count_are_in_the_catalogue(buyer, product, other, buy):
    assert catalogue_rating(product) == (None, 0)

    buy(other, product)
    write(buyer, product, rating=5)
    write(other, product, rating=4)
    assert catalogue_rating(product) == (4.5, 2)

    third = User.objects.create_user(email="c@example.com", password=None)
    Review.objects.create(user=third, product=product, rating=4)
    assert catalogue_rating(product) == (4.3, 3)
    assert catalogue_rating(Product.objects.get(sku="MN-AH-C")) == (None, 0)


def test_ratings_do_not_disturb_filters(buyer, product):
    write(buyer, product)

    data = client_for().get("/api/products/", {"availability": "in_stock", "ordering": "price"}).json()

    skus = [row["sku"] for row in data["results"]]
    assert len(skus) == len(set(skus))
    assert client_for().get("/api/products/").json()["count"] == 32


# --- Moderation -----------------------------------------------------------------


def test_hidden_review_disappears_and_leaves_the_average(buyer, product, other, buy, admin):
    buy(other, product)
    write(buyer, product, rating=5)
    write(other, product, rating=1)
    bad = Review.objects.get(rating=1)

    response = client_for(admin).patch(f"/api/admin/reviews/{bad.pk}/", {"is_hidden": True}, format="json")

    assert (response.status_code, response.json()["is_hidden"]) == (200, True)
    assert [review["rating"] for review in client_for().get(url(product)).json()["results"]] == [5]
    assert catalogue_rating(product) == (5.0, 1)

    client_for(admin).patch(f"/api/admin/reviews/{bad.pk}/", {"is_hidden": False}, format="json")
    assert catalogue_rating(product) == (3.0, 2)


def test_only_hidden_reviews_give_no_average(buyer, product):
    write(buyer, product)
    Review.objects.update(is_hidden=True)

    assert catalogue_rating(product) == (None, 0)


def test_moderation_changes_nothing_else(buyer, product, admin):
    write(buyer, product)
    review = Review.objects.get()

    client_for(admin).patch(
        f"/api/admin/reviews/{review.pk}/", {"is_hidden": True, "rating": 1, "comment": "changed"}, format="json"
    )

    review.refresh_from_db()
    assert (review.rating, review.comment, review.is_hidden) == (5, "Lovely.", True)


@pytest.mark.parametrize("body", [{}, {"is_hidden": "maybe"}, {"is_hidden": None}])
def test_invalid_moderation_is_400(buyer, product, admin, body):
    write(buyer, product)

    response = client_for(admin).patch(f"/api/admin/reviews/{Review.objects.get().pk}/", body, format="json")

    assert (response.status_code, list(response.json())) == (400, ["is_hidden"])


@pytest.mark.parametrize("role, expected", [("visitor", 401), ("author", 403)])
def test_moderation_is_for_administrators(buyer, product, role, expected):
    write(buyer, product)
    path = f"/api/admin/reviews/{Review.objects.get().pk}/"
    client = client_for(buyer if role == "author" else None)

    assert client.get("/api/admin/reviews/").status_code == expected
    assert client.patch(path, {"is_hidden": True}, format="json").status_code == expected
    assert Review.objects.get().is_hidden is False


def test_administrators_cannot_write_or_delete_reviews(buyer, product, admin):
    write(buyer, product)

    assert client_for(admin).post("/api/admin/reviews/", {}).status_code == 405
    assert client_for(admin).delete(f"/api/admin/reviews/{Review.objects.get().pk}/").status_code == 405


def test_admin_list_is_filtered_and_searched(buyer, product, other, buy, admin):
    buy(other, product)
    write(buyer, product, rating=5)
    write(other, product, rating=1, comment="Too strong")
    Review.objects.filter(rating=1).update(is_hidden=True)

    def ratings(**params):
        response = client_for(admin).get("/api/admin/reviews/", params)
        assert response.status_code == 200
        return [review["rating"] for review in response.json()["results"]]

    assert ratings() == [1, 5]
    assert ratings(is_hidden="true") == [1]
    assert ratings(is_hidden="false") == [5]
    assert ratings(rating=5) == [5]
    assert ratings(product=product.slug) == [1, 5]
    assert ratings(product="unknown") == []
    assert ratings(search="strong") == ratings(search=other.email) == [1]
    row = client_for(admin).get("/api/admin/reviews/").json()["results"][0]
    assert (row["customer"]["email"], row["product"]["slug"]) == (other.email, product.slug)


@pytest.mark.parametrize("params", [{"is_hidden": "maybe"}, {"rating": "9"}, {"rating": "x"}])
def test_invalid_admin_filter_is_400(admin, params):
    response = client_for(admin).get("/api/admin/reviews/", params)

    assert (response.status_code, list(response.json())) == (400, list(params))


# --- Database -------------------------------------------------------------------


@pytest.mark.parametrize("rating", [0, 6])
def test_database_refuses_other_ratings(buyer, product, rating):
    with pytest.raises(IntegrityError), transaction.atomic():
        Review.objects.create(user=buyer, product=product, rating=rating)


def test_database_refuses_a_second_review(buyer, product):
    Review.objects.create(user=buyer, product=product, rating=5)

    with pytest.raises(IntegrityError), transaction.atomic():
        Review.objects.create(user=buyer, product=product, rating=4)


def test_reviewed_product_cannot_be_deleted(other, product):
    Review.objects.create(user=other, product=product, rating=5)

    with pytest.raises(ProtectedError):
        product.delete()


# The fixtures create every row this test needs, so the migration data is not restored.
@pytest.mark.django_db(transaction=True)
def test_simultaneous_reviews_keep_only_one(buyer, product):
    barrier = threading.Barrier(4)
    results = []

    def send():
        try:
            barrier.wait()
            create_review(buyer, product, 5)
            results.append("created")
        except AlreadyReviewed:
            results.append("refused")
        finally:
            connection.close()

    threads = [threading.Thread(target=send) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["created", "refused", "refused", "refused"]
    assert Review.objects.count() == 1
