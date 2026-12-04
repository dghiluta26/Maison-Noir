"""Settings used by pytest. Tests run against a temporary PostgreSQL test database."""
from .base import *  # noqa: F401,F403

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

# Fast password hashing for tests only. Never use this in other environments.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Tests use a fake Stripe and must never reach the real one, whatever .env contains.
STRIPE_SECRET_KEY = ""
STRIPE_WEBHOOK_SECRET = ""

# Emails stay in memory; nothing reaches Mailtrap.
EMAIL_HOST_USER = EMAIL_HOST_PASSWORD = ""
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
