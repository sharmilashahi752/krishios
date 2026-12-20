import pytest


@pytest.fixture(autouse=True)
def no_gemini(settings):
    """Tests never call Google: a key in backend/.env must not make them slow,
    flaky or use up free quota. Copilot and embeddings run in offline mode."""
    settings.GEMINI_API_KEY = ""


@pytest.fixture(autouse=True)
def no_outside_calls(monkeypatch):
    """Tests never call the weather or market services, and never share a cached reply."""
    from django.core.cache import cache

    from crops import market
    from weather import services

    def offline(url):
        raise OSError("no network in tests")

    cache.clear()
    monkeypatch.setattr(services, "fetch_json", offline)
    monkeypatch.setattr(market, "fetch_json", offline)
