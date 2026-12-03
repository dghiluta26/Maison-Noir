"""Request checks that apply to the whole API (spec A10)."""
from urllib.parse import unquote_to_bytes

from django.http import JsonResponse


class RejectNullBytesMiddleware:
    """
    PostgreSQL text cannot contain a NUL byte, so such an address or query can match
    nothing: it is answered here instead of failing inside a database query.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if "\x00" in request.path_info:
            return JsonResponse({"detail": "Not found."}, status=404)
        if b"\x00" in unquote_to_bytes(request.META.get("QUERY_STRING", "")):
            return JsonResponse({"detail": "Null characters are not allowed."}, status=400)
        return self.get_response(request)
