import json

import pytest

from agents import sales_agent as sales
from database import CATALOG


@pytest.fixture(autouse=True)
def isolate_llm(monkeypatch):

    def forbidden_call(*args, **kwargs):
        pytest.fail("Live Groq calls are disabled")

    monkeypatch.setattr(sales, "call_llm_json", forbidden_call)


@pytest.mark.parametrize(
    "offer_id, expected_price",
    [
        ("FORM-IA-PRO", "2,890.00 TND"),
        ("FORM-CYBER", "3,200.00 TND"),
        ("FORM-ML", "2,950.00 TND"),
        ("FORM-DL", "3,100.00 TND"),
        ("FORM-LLM", "2,500.00 TND"),
    ],
)
def test_price_catalogue(monkeypatch, offer_id, expected_price):
    monkeypatch.setattr(
        sales,
        "call_llm_json",
        lambda *args: {"intent": "purchase_intent", "offer_id": offer_id},
    )
    result = sales.generate_sales_reply("Je cherche une formation")
    assert result["offer_id"] == offer_id
    assert result["source"] == "llm"
    assert expected_price in result["reply"]
    assert CATALOG[offer_id]["name"] in result["reply"]


def test_price_fabricated_ignore(monkeypatch):
    monkeypatch.setattr(
        sales,
        "call_llm_json",
        lambda *args: {
            "intent": "purchase_intent",
            "offer_id": "FORM-IA-PRO",
            "reply": "Special offer: 1 EUR, remise de 99 %",
        },
    )
    result = sales.generate_sales_reply("Formation IA")
    assert "2,890.00 TND" in result["reply"]
    assert "EUR" not in result["reply"]
    assert "99 %" not in result["reply"]


@pytest.mark.parametrize("offer_id", ["FORM-FABRICATED", "", [], {}, 123, True])
def test_offer_invalid(monkeypatch, offer_id):
    monkeypatch.setattr(
        sales,
        "call_llm_json",
        lambda *args: {"intent": "purchase_intent", "offer_id": offer_id},
    )
    result = sales.generate_sales_reply("Formation IA")
    assert result["source"] == "fallback"
    assert result["offer_id"] == "FORM-IA-PRO"
    assert "2,890.00 TND" in result["reply"]


@pytest.mark.parametrize("response", [None, {}, [], {"intent": "inquiry"}])
def test_response_invalid(monkeypatch, response):
    monkeypatch.setattr(sales, "call_llm_json", lambda *args: response)
    result = sales.generate_sales_reply("Formation IA")
    assert result["source"] == "fallback"
    assert result["offer_id"] == "FORM-IA-PRO"


@pytest.mark.parametrize("intent", ["payment_approved", None, [], {}])
def test_intent_invalid(monkeypatch, intent):
    monkeypatch.setattr(
        sales,
        "call_llm_json",
        lambda *args: {"intent": intent, "offer_id": "FORM-IA-PRO"},
    )
    result = sales.generate_sales_reply("Formation IA")
    assert result["intent"] == "inquiry"
    assert result["offer_id"] == "FORM-IA-PRO"


@pytest.mark.parametrize(
    "message, expected_offer",
    [
        ("Formation intelligence artificielle", "FORM-IA-PRO"),
        ("Formation cybersécurité", "FORM-CYBER"),
        ("Formation machine learning", "FORM-ML"),
        ("Formation deep learning", "FORM-DL"),
        ("Formation LLM", "FORM-LLM"),
    ],
)
def test_recommendation_fallback(monkeypatch, message, expected_offer):
    monkeypatch.setattr(sales, "call_llm_json", lambda *args: None)
    result = sales.generate_sales_reply(message)
    assert result["source"] == "fallback"
    assert result["offer_id"] == expected_offer


@pytest.mark.parametrize(
    "message",
    [
        "Non, je ne veux pas de course IA",
        "Je ne souhaite aucune formation",
        "Je préfère choisir une formation IA plus tard",
    ],
)
def test_refusal_fallback(monkeypatch, message):
    monkeypatch.setattr(sales, "call_llm_json", lambda *args: None)
    result = sales.generate_sales_reply(message)
    assert result["offer_id"] is None
    assert result["intent"] == "inquiry"


@pytest.mark.parametrize("message", ["Bonjour", "Merci pour votre aide"])
def test_no_offer_by_default(monkeypatch, message):
    monkeypatch.setattr(sales, "call_llm_json", lambda *args: None)
    result = sales.generate_sales_reply(message)
    assert result["offer_id"] is None
    assert result["source"] == "fallback"


def test_offer_null(monkeypatch):
    monkeypatch.setattr(
        sales, "call_llm_json", lambda *args: {"intent": "inquiry", "offer_id": None}
    )
    result = sales.generate_sales_reply("Je découvre votre plateforme")
    assert result["offer_id"] is None
    assert result["source"] == "llm"


def test_separation_data(monkeypatch):

    def fake_llm(prompt, payload, agent_name):
        assert prompt == sales.SYSTEM_PROMPT
        assert agent_name == "Sales"
        data = json.loads(payload)
        assert data == {"customer_message": "Formation IA"}
        return {"intent": "inquiry", "offer_id": "FORM-IA-PRO"}

    monkeypatch.setattr(sales, "call_llm_json", fake_llm)
    result = sales.generate_sales_reply("Formation IA")
    assert result["source"] == "llm"
