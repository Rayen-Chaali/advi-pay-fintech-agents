"""Advisory language regression cases; no provider or database calls."""

import pytest

from agents import sales_agent
from database import CATALOG


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(sales_agent, "call_llm_json", lambda *args: None)


@pytest.mark.parametrize(
    "message, expected",
    [
        ("I need a system that can recognize objects in photographs.", "FORM-DL"),
        ("We want to detect defects in photos.", "FORM-DL"),
        ("Can I classify pictures automatically?", "FORM-DL"),
        ("I'd like to identify objects in images.", "FORM-DL"),
        ("I want to learn machne learnng.", "FORM-ML"),
        ("I want to study mahcine learning.", "FORM-ML"),
        ("Could you teach me computer vison?", "FORM-DL"),
        ("I want to learn deep learnig.", "FORM-DL"),
        ("I want to build a chatbot.", "FORM-LLM"),
        ("machine learning", "FORM-ML"),
    ],
)
def test_offline_advice(message, expected):
    result = sales_agent.generate_sales_reply(message)
    assert result["offer_id"] == expected
    assert result["intent"] == "inquiry"
    assert result["source"] == "fallback"
    assert CATALOG[expected]["name"] in result["reply"]
    assert set(result) == {"offer_id", "intent", "source", "reply"}


@pytest.mark.parametrize(
    "message",
    [
        "I do not want machne learnng.",
        "No, I do not want to detect defects in photos.",
        "I want a dedicated video generation course.",
        "I need machine cleaning.",
        "Please cancel.",
        "I need to classify photos and learn machne learnng.",
        "I need to identify an invoice.",
    ],
)
def test_offline_abstention(message):
    result = sales_agent.generate_sales_reply(message)
    assert result["offer_id"] is None
    assert result["intent"] == "inquiry"


def test_exact_reference_still_local(monkeypatch):
    def unexpected_call(*args):
        pytest.fail("Exact catalog lookup should not call the provider")

    monkeypatch.setattr(sales_agent, "call_llm_json", unexpected_call)
    result = sales_agent.generate_sales_reply("FORM-LLM")
    assert result["offer_id"] == "FORM-LLM"
    assert result["source"] == "local"


def test_valid_llm_result_still_takes_precedence(monkeypatch):
    monkeypatch.setattr(
        sales_agent,
        "call_llm_json",
        lambda *args: {"intent": "inquiry", "offer_id": "FORM-ML"},
    )
    result = sales_agent.generate_sales_reply("I need to classify photographs.")
    assert result["offer_id"] == "FORM-ML"
    assert result["source"] == "llm"
