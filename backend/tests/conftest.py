import pytest


@pytest.fixture(autouse=True)
def no_gemini(settings):
    """Tests never call Google: a key in backend/.env must not make them slow,
    flaky or use up free quota. Copilot and embeddings run in offline mode."""
    settings.GEMINI_API_KEY = ""


@pytest.fixture(autouse=True)
def no_outside_calls(monkeypatch, settings):
    """Tests never call the weather or market services, and never share a cached reply."""
    from django.core.cache import cache

    from crops import market
    from weather import services

    def offline(url):
        raise OSError("no network in tests")

    cache.clear()
    settings.MARKET_PRICES_IN_BACKGROUND = False
    monkeypatch.setattr(services, "fetch_json", offline)
    monkeypatch.setattr(market, "fetch_json", offline)


@pytest.fixture(autouse=True)
def fast_passwords(settings):
    """The real password hash is slow on purpose; the tests make hundreds of logins."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    """Hundreds of sign-ins a minute are normal here. test_billing.py checks the limit itself."""
    from config import throttles

    for t in (throttles.LoginThrottle, throttles.SignUpThrottle, throttles.AIThrottle, throttles.ReportThrottle):
        monkeypatch.setattr(t, "rate", None, raising=False)
