from ipaddress import ip_address

from django.conf import settings
from django.http import HttpResponseForbidden


class LocalBoundary:
    """Restrict the entire demo, including OTP and courier HTML, to local clients."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.LOCAL:
            try:
                local = ip_address(request.META.get("REMOTE_ADDR", "")).is_loopback
            except ValueError:
                local = False
            if not local or any(
                key == "HTTP_FORWARDED" or key.startswith("HTTP_X_FORWARDED_")
                for key in request.META
            ):
                return HttpResponseForbidden()
        response = self.get_response(request)
        if request.path.startswith(("/api/", "/courier/")):
            response["Cache-Control"] = "private, no-store"
        return response
