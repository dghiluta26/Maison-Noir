"""
CSRF protection of the endpoints that set or read the refresh cookie (spec A10).

SameSite=Lax alone is not enough: every site on the same host, also on another port,
counts as the same site. Browsers say where a POST comes from, and only the store's
own origins are accepted. A request without this information does not come from a
browser, so there is no victim whose cookie it could use.
"""
from urllib.parse import urlsplit

from django.conf import settings
from rest_framework.exceptions import PermissionDenied


def check_origin(request):
    """Raises PermissionDenied when the request was sent by another website."""
    origin = request.headers.get("Origin")
    if origin is None:
        referer = request.headers.get("Referer")
        if referer:
            parts = urlsplit(referer)
            origin = f"{parts.scheme}://{parts.netloc}"
    if origin is None:
        allowed = request.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin")
    else:
        allowed = origin in settings.CORS_ALLOWED_ORIGINS or origin == f"{request.scheme}://{request.get_host()}"
    if not allowed:
        raise PermissionDenied("This request does not come from the store's website.", code="origin_not_allowed")
