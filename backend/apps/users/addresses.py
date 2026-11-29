"""
Address domain service: every change that affects the default address goes
through here, inside a transaction that locks the customer's row, so two
parallel requests can never leave a customer with zero or two defaults.

Rules (spec A4, P3 plan 1.3):
- the first saved address becomes the default;
- while a customer has addresses, exactly one is the default;
- deleting the default promotes the most recently created remaining address;
- a customer can save at most MAX_ADDRESSES_PER_USER addresses.
"""
from django.db import transaction
from rest_framework.exceptions import ValidationError

from .models import Address, User

MAX_ADDRESSES_PER_USER = 10


def _lock_user(user):
    """Serialise address changes of one customer."""
    return User.objects.select_for_update().get(pk=user.pk)


@transaction.atomic
def create_address(user, data, make_default=False):
    _lock_user(user)
    existing = Address.objects.filter(user=user)
    if existing.count() >= MAX_ADDRESSES_PER_USER:
        raise ValidationError(
            {"detail": f"You can save at most {MAX_ADDRESSES_PER_USER} addresses."},
            code="address_limit",
        )
    is_first = not existing.exists()
    if make_default and not is_first:
        existing.filter(is_default=True).update(is_default=False)
    return Address.objects.create(user=user, is_default=is_first or make_default, **data)


@transaction.atomic
def set_default(address):
    _lock_user(address.user)
    Address.objects.filter(user=address.user, is_default=True).exclude(pk=address.pk).update(is_default=False)
    if not address.is_default:
        address.is_default = True
        address.save(update_fields=["is_default", "updated_at"])
    return address


@transaction.atomic
def delete_address(address):
    user = address.user
    _lock_user(user)
    was_default = Address.objects.filter(pk=address.pk, is_default=True).exists()
    address.delete()
    if was_default:
        replacement = Address.objects.filter(user=user).order_by("-created_at", "-id").first()
        if replacement:
            replacement.is_default = True
            replacement.save(update_fields=["is_default", "updated_at"])
