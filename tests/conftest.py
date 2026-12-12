import pytest


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("ADVIPAY_SUPERVISOR_PIN", raising=False)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("ADVIPAY_MODE_TEST", "true")
    monkeypatch.setenv("ADVIPAY_VERIFICATION", "offline")
