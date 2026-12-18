import pytest


@pytest.fixture(autouse=True)
def no_gemini(settings):
    """Tests never call Google: a key in backend/.env must not make them slow,
    flaky or use up free quota. Copilot and embeddings run in offline mode."""
    settings.GEMINI_API_KEY = ""
