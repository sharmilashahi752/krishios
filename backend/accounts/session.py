"""Staying signed in on the website.

The access key (15 minutes) goes to the page, which keeps it in memory only. The refresh key
(7 days) goes in a cookie that scripts on the page cannot read, so a script that gets into a
page cannot take the sign-in away with it. Signing out cancels the refresh key here; an access
key already handed out still works for the rest of its 15 minutes.
"""
import re
from urllib.parse import urlsplit

from django.conf import settings
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

COOKIE = "krishios_refresh"
PATH = "/api/auth/"


def check_origin(request):
    """Refuse a sign-in, refresh or sign-out sent by another website's page. Without this it could
    sign a visitor in to its own account. Programs that are not browsers send no Origin."""
    origin = request.headers.get("Origin")
    if origin is None or urlsplit(origin).netloc == request.get_host():
        return
    if origin in settings.CORS_ALLOWED_ORIGINS or any(re.match(p, origin) for p in getattr(settings, "CORS_ALLOWED_ORIGIN_REGEXES", [])):
        return
    raise PermissionDenied("This request came from another website.")


def set_cookie(response, refresh):
    response.set_cookie(COOKIE, str(refresh), max_age=settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"], path=PATH,
                        httponly=True, secure=not settings.DEBUG, samesite="Strict")
    return response


def signed_in(user, status=200, /, **data):
    refresh = RefreshToken.for_user(user)
    return set_cookie(Response({**data, "access": str(refresh.access_token)}, status=status), refresh)


def end(request, response):
    """Cancel this browser's refresh key and remove its cookie."""
    try:
        RefreshToken(request.COOKIES.get(COOKIE, "")).blacklist()
    except TokenError:
        pass  # none, too old or already cancelled
    response.delete_cookie(COOKIE, path=PATH, samesite="Strict")
    return response
