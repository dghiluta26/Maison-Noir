"""
Settings of the server used by the Playwright tests (backend/e2e/server.py). It runs on its
own temporary database, never on the real one, and reaches neither Stripe nor Mailtrap.
"""
import tempfile

from .base import *  # noqa: F401,F403
from .base import DATABASES

DEBUG = True  # serves product images
ALLOWED_HOSTS = ["localhost"]
CORS_ALLOWED_ORIGINS = ["http://localhost:5174"]
DATABASES["default"]["TEST"] = {"NAME": "test_maison_noir_e2e"}
MEDIA_ROOT = tempfile.mkdtemp(prefix="maison_noir_e2e_")

# Fast password hashing for tests only. Never use this in other environments.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Invented values: the server uses a fake Stripe, but really checks the signature of its events.
STRIPE_SECRET_KEY = "sk_test_e2e"
STRIPE_WEBHOOK_SECRET = "whsec_e2e"

EMAIL_HOST_USER = EMAIL_HOST_PASSWORD = ""
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
