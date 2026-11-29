"""Saved addresses API (spec A4) — contract: docs/api/addresses-delivery.md."""
import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.users.addresses import MAX_ADDRESSES_PER_USER
from apps.users.models import Address

User = get_user_model()

pytestmark = pytest.mark.django_db

URL = "/api/addresses/"


def address_payload(**overrides):
    data = {
        "label": "Home",
        "full_name": "Ana Pop",
        "phone": "+40 712 345 678",
        "street": "Str. Unirii 10",
        "street_line2": "Bl. A, ap. 3",
        "city": "Craiova",
        "county": "Dolj",
        "postal_code": "200585",
    }
    data.update(overrides)
    return data


@pytest.fixture
def ana():
    return User.objects.create_user(email="ana@example.com", password="Parfum-de-nuit-26", first_name="Ana", last_name="Pop")


@pytest.fixture
def radu():
    return User.objects.create_user(email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M")


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


def create(client, **overrides):
    response = client.post(URL, address_payload(**overrides), format="json")
    assert response.status_code == 201, response.json()
    return response.json()


# --- Access ---------------------------------------------------------------


def test_visitor_gets_401():
    assert client_for().get(URL).status_code == 401
    assert client_for().post(URL, address_payload(), format="json").status_code == 401


def test_customer_sees_only_own_addresses(ana, radu):
    create(client_for(ana))
    create(client_for(radu), full_name="Radu M")

    body = client_for(ana).get(URL).json()

    assert [a["full_name"] for a in body] == ["Ana Pop"]


@pytest.mark.parametrize("method, suffix", [("get", ""), ("patch", ""), ("delete", ""), ("post", "default/")])
def test_other_customers_address_returns_404(ana, radu, method, suffix):
    address_id = create(client_for(radu))["id"]

    response = getattr(client_for(ana), method)(f"{URL}{address_id}/{suffix}", {}, format="json")

    assert response.status_code == 404
    assert Address.objects.filter(pk=address_id, user=radu).exists()


def test_user_and_default_cannot_be_set_by_the_client(ana, radu):
    body = client_for(ana).post(
        URL, address_payload(user=radu.pk, is_default=False, country="FR"), format="json"
    ).json()

    address = Address.objects.get(pk=body["id"])
    assert address.user == ana
    assert address.is_default is True  # first address, whatever the client sent
    assert address.country == "RO"


# --- Default rules --------------------------------------------------------


def test_first_address_becomes_default_and_later_ones_do_not(ana):
    client = client_for(ana)
    first = create(client)
    second = create(client, label="Office")

    assert first["is_default"] is True
    assert second["is_default"] is False


def test_make_default_on_create_switches_the_default(ana):
    client = client_for(ana)
    first = create(client)
    second = create(client, label="Office", make_default=True)

    assert second["is_default"] is True
    assert Address.objects.get(pk=first["id"]).is_default is False


def test_default_action_switches_the_default(ana):
    client = client_for(ana)
    first = create(client)
    second = create(client, label="Office")

    response = client.post(f"{URL}{second['id']}/default/")

    assert response.status_code == 200
    assert response.json()["is_default"] is True
    assert Address.objects.get(pk=first["id"]).is_default is False
    assert Address.objects.filter(user=ana, is_default=True).count() == 1


def test_list_shows_the_default_first(ana):
    client = client_for(ana)
    create(client)
    second = create(client, label="Office")
    client.post(f"{URL}{second['id']}/default/")

    assert client.get(URL).json()[0]["id"] == second["id"]


def test_deleting_the_default_promotes_the_newest_remaining(ana):
    client = client_for(ana)
    first = create(client)
    create(client, label="Office")
    third = create(client, label="Parents")

    assert client.delete(f"{URL}{first['id']}/").status_code == 204

    assert Address.objects.get(pk=third["id"]).is_default is True
    assert Address.objects.filter(user=ana, is_default=True).count() == 1


def test_deleting_the_last_address_leaves_none(ana):
    client = client_for(ana)
    only = create(client)

    client.delete(f"{URL}{only['id']}/")

    assert not Address.objects.filter(user=ana).exists()


def test_deleting_a_non_default_keeps_the_default(ana):
    client = client_for(ana)
    first = create(client)
    second = create(client, label="Office")

    client.delete(f"{URL}{second['id']}/")

    assert Address.objects.get(pk=first["id"]).is_default is True


def test_database_allows_only_one_default_per_customer(ana):
    Address.objects.create(user=ana, is_default=True, **address_payload())

    with pytest.raises(IntegrityError):
        Address.objects.create(user=ana, is_default=True, **address_payload(label="Office"))


# --- Editing and validation -----------------------------------------------


def test_patch_updates_fields_but_not_default_flag(ana):
    client = client_for(ana)
    address = create(client)

    response = client.patch(f"{URL}{address['id']}/", {"city": "Cluj-Napoca", "is_default": False}, format="json")

    assert response.status_code == 200
    assert response.json()["city"] == "Cluj-Napoca"
    assert response.json()["is_default"] is True


def test_put_is_not_allowed(ana):
    address = create(client_for(ana))

    assert client_for(ana).put(f"{URL}{address['id']}/", address_payload(), format="json").status_code == 405


def test_required_fields(ana):
    response = client_for(ana).post(URL, {}, format="json")

    assert response.status_code == 400
    assert {"full_name", "phone", "street", "city", "county", "postal_code"} <= set(response.json())


@pytest.mark.parametrize("postal_code", ["20058", "2005851", "20a585"])
def test_postal_code_must_have_six_digits(ana, postal_code):
    response = client_for(ana).post(URL, address_payload(postal_code=postal_code), format="json")

    assert response.status_code == 400
    assert "postal_code" in response.json()


def test_invalid_phone_is_rejected(ana):
    response = client_for(ana).post(URL, address_payload(phone="call me"), format="json")

    assert response.status_code == 400
    assert "phone" in response.json()


def test_blank_after_trimming_is_rejected(ana):
    response = client_for(ana).post(URL, address_payload(city="   "), format="json")

    assert response.status_code == 400
    assert "city" in response.json()


def test_address_limit(ana):
    client = client_for(ana)
    for i in range(MAX_ADDRESSES_PER_USER):
        create(client, label=f"Address {i}")

    response = client.post(URL, address_payload(), format="json")

    assert response.status_code == 400
    assert Address.objects.filter(user=ana).count() == MAX_ADDRESSES_PER_USER
