"""Limits on how fast one person or address may call the costly or guessable parts of the API.
The rates are in settings.REST_FRAMEWORK."""
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class LoginThrottle(AnonRateThrottle):
    scope = "login"


class SignUpThrottle(AnonRateThrottle):
    scope = "signup"


class ReportThrottle(UserRateThrottle):
    scope = "report"


class PublicThrottle(AnonRateThrottle):
    scope = "public"


class SensorThrottle(AnonRateThrottle):
    scope = "sensor"


class AIThrottle(UserRateThrottle):
    scope = "ai"

    def allow_request(self, request, view):  # reading what was written before costs nothing
        return request.method == "GET" or super().allow_request(request, view)
