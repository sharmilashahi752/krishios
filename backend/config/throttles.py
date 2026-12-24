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


class AIThrottle(UserRateThrottle):
    scope = "ai"
