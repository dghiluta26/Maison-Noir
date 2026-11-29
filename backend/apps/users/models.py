"""
User model.

Implements the CUSTOMERS entity of the MAISON NOIR E-R model
(customer_id, first_name, last_name, email, phone_number) as Django's
authentication user, extended with a `role` so that customers and
administrators share one login table.
"""
from django.contrib.auth.models import AbstractUser
from django.db import models

from .managers import UserManager


class User(AbstractUser):
    class Role(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        ADMIN = "admin", "Admin"

    # Email is the login identifier; Django's default username is removed.
    username = None
    email = models.EmailField("email address", unique=True)
    first_name = models.CharField("first name", max_length=150)
    last_name = models.CharField("last name", max_length=150)
    phone_number = models.CharField("phone number", max_length=20, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)

    USERNAME_FIELD = "email"
    # Asked by `createsuperuser` in addition to email and password.
    REQUIRED_FIELDS = ["first_name", "last_name"]

    objects = UserManager()

    class Meta:
        db_table = "users"
        verbose_name = "user"
        verbose_name_plural = "users"
        ordering = ["-date_joined"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=["customer", "admin"]),
                name="users_role_valid",
            ),
        ]

    def __str__(self):
        return self.email

    @property
    def is_admin(self) -> bool:
        return self.role == self.Role.ADMIN

    @property
    def is_customer(self) -> bool:
        return self.role == self.Role.CUSTOMER


class Address(models.Model):
    """
    A saved delivery address (ER: ADDRESSES). A customer can save several;
    exactly one of them is the default while any exist (spec A4).

    Orders copy the address text at checkout, so editing or deleting an address
    never changes a past order.
    """

    class Country(models.TextChoices):
        ROMANIA = "RO", "Romania"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=50, blank=True, help_text='Optional, e.g. "Home" or "Office".')
    full_name = models.CharField("recipient name", max_length=150)
    phone = models.CharField(max_length=20)
    street = models.CharField(max_length=200)
    street_line2 = models.CharField("address line 2", max_length=200, blank=True)
    city = models.CharField(max_length=100)
    county = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=6)
    country = models.CharField(max_length=2, choices=Country.choices, default=Country.ROMANIA)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "addresses"
        ordering = ["-is_default", "-created_at", "-id"]
        constraints = [
            # At most one default per customer (the service guarantees at least one).
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(is_default=True),
                name="address_one_default_per_user",
            ),
            models.CheckConstraint(
                condition=models.Q(postal_code__regex=r"^[0-9]{6}$"),
                name="address_postal_code_6_digits",
            ),
        ]

    def __str__(self):
        return f"{self.full_name}, {self.street}, {self.city}"
