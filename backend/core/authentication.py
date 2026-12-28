import hashlib

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .models import Session


class MobileAuth(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if not header:
            return None
        if len(header) == 2 and header[0] == b"Bearer":
            session = (
                Session.objects.select_related("user")
                .filter(
                    digest=hashlib.sha256(header[1]).hexdigest(),
                    expires__gt=timezone.now(),
                    user__is_active=True,
                    user__is_staff=False,
                    user__is_superuser=False,
                )
                .first()
            )
            if session:
                return session.user, session
        raise AuthenticationFailed("نشست معتبر نیست")
