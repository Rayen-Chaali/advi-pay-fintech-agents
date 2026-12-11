import json

import pytest

from agents import intelligence_agent as intel


@pytest.fixture
def valid_response():
    return {
        "need_summary": "The customer wants AI training.",
        "team_size": 2,
        "objections": "Price too high",
        "interest": "High",
        "missing_information": None,
        "confidence": 0.85,
    }


@pytest.fixture(autouse=True)
def isolate_services(monkeypatch):
    monkeypatch.setattr(intel, "OFFLINE_MODE", False)
    monkeypatch.setattr(intel, "log_event", lambda *args, **kwargs: None)

    def forbidden_call(*args, **kwargs):
        pytest.fail("Live Groq calls are disabled in tests")

    monkeypatch.setattr(intel, "call_llm_json", forbidden_call)


def test_response_valid(valid_response):
    valid, reason = intel.validate_intelligence(valid_response)
    assert valid is True


@pytest.mark.parametrize(
    "key",
    [
        "need_summary",
        "team_size",
        "objections",
        "interest",
        "missing_information",
        "confidence",
    ],
)
def test_key_missing(valid_response, key):
    del valid_response[key]
    valid, reason = intel.validate_intelligence(valid_response)
    assert valid is False


@pytest.mark.parametrize(
    "key, value",
    [
        ("need_summary", None),
        ("need_summary", ""),
        ("need_summary", "x" * 1001),
        ("team_size", 0),
        ("team_size", -1),
        ("team_size", True),
        ("team_size", 2.5),
        ("objections", ["Prix"]),
        ("objections", "x" * 1001),
        ("missing_information", {}),
        ("interest", "Excellent"),
        ("interest", None),
        ("confidence", -0.1),
        ("confidence", 1.1),
        ("confidence", True),
        ("confidence", "0.9"),
        ("confidence", float("nan")),
        ("confidence", float("inf")),
    ],
)
def test_value_invalid(valid_response, key, value):
    valid_response[key] = value
    valid, reason = intel.validate_intelligence(valid_response)
    assert valid is False


@pytest.mark.parametrize(
    "interest, expected",
    [
        ("High", "High"),
        ("Medium", "Medium"),
        ("Low", "Low"),
        ("Unknown", "Unknown"),
        ("Élevé", "High"),
    ],
)
def test_normalization_interest(valid_response, monkeypatch, interest, expected):
    valid_response["interest"] = interest
    valid_response["customer_confirmed"] = True
    monkeypatch.setattr(intel, "call_llm_json", lambda *args: valid_response)
    result = intel.analyze_intent(
        "Je cherche une formation IA", "Voici notre proposition"
    )
    assert result["interest"] == expected
    assert result["source"] == "groq"
    assert result["confidence"] == 0.85
    assert "customer_confirmed" not in result


@pytest.mark.parametrize("response", [None, {}, [], {"interest": "High"}])
def test_fallback(response, monkeypatch):
    monkeypatch.setattr(intel, "call_llm_json", lambda *args: response)
    result = intel.analyze_intent("Bonjour", "Comment puis-je vous aider ?")
    assert result["source"] == "fallback"
    assert result["interest"] == "Unknown"
    assert result["confidence"] == 0.0
    assert result["team_size"] is None
    assert result["objections"] is None


def test_mode_without_llm(monkeypatch):
    monkeypatch.setattr(intel, "OFFLINE_MODE", True)
    result = intel.analyze_intent("Bonjour", "Bienvenue chez Advi-Pay")
    assert result["source"] == "fallback"
    assert result["interest"] == "Unknown"
    assert result["confidence"] == 0.0


def test_separation_data(valid_response, monkeypatch):

    def fake_llm(prompt, payload, agent_name):
        data = json.loads(payload)
        assert prompt == intel.PROMPT_CUSTOMER_INTELLIGENCE
        assert agent_name == "Customer_Intelligence"
        assert data["customer_message"] == "Formation IA"
        assert data["sales_reply"] == "Voici notre proposition"
        return valid_response

    monkeypatch.setattr(intel, "call_llm_json", fake_llm)
    result = intel.analyze_intent("Formation IA", "Voici notre proposition")
    assert result["source"] == "groq"
