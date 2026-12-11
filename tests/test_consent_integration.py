from decimal import Decimal

import pytest

import orchestrator
from orchestrator import process_customer_message


@pytest.fixture
def dossier():
    return {
        "client_id": "TEST-CONSENTEMENT-001",
        "dossier_status": "NEW",
        "client_balance": 15000.0,
        "customer_confirmed": False,
        "human_approval": False,
        "alerts": [],
        "agent_results": {},
    }


@pytest.fixture(autouse=True)
def isolate_services(monkeypatch):
    monkeypatch.setattr(orchestrator, "log_event", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        orchestrator,
        "analyze_intent",
        lambda *args: {"interest": "High", "team_size": 3, "confidence": 0.9},
    )
    monkeypatch.setattr(
        orchestrator,
        "generate_sales_reply",
        lambda message: {
            "reply": "Simulated offer",
            "intent": "purchase_intent",
            "offer_id": "FORM-IA-PRO",
            "source": "llm",
        },
    )
    monkeypatch.setattr(orchestrator, "GROUP_CONFIRMATION_ENABLED", True)


def prepare_quote(dossier):
    process_customer_message("Quantity: 3", dossier)
    process_customer_message("Budget : 9000 TND", dossier)
    process_customer_message("Je souhaite une formation IA", dossier)
    assert dossier["quantity"] == 3
    assert dossier["customer_confirmed"] is False
    assert "presented_quote" in dossier
    return dossier


def assert_no_payment(dossier):
    assert dossier["client_balance"] == 15000.0
    assert "Payment_Agent" not in dossier["agent_results"]
    assert dossier["human_approval"] is False


def assert_no_confirmation(dossier):
    assert dossier["customer_confirmed"] is False
    assert dossier["dossier_status"] == "AWAITING_CUSTOMER_CONFIRMATION"
    assert "confirmed_order" not in dossier
    assert_no_payment(dossier)


@pytest.mark.parametrize(
    "message",
    [
        "Je confirme la commande",
        "Je confirme cette commande",
        "Je confirme mon achat",
        "Je valide la commande",
        "J'accepte cette commande",
    ],
)
def test_confirmation_group(dossier, message):
    prepare_quote(dossier)
    initial_quote = dossier["presented_quote"].copy()
    result = process_customer_message(message, dossier)
    assert result["customer_confirmed"] is True
    assert result["dossier_status"] == "AWAITING_HUMAN_APPROVAL"
    order = result["confirmed_order"]
    assert order == initial_quote
    assert order is not result["presented_quote"]
    assert order["offer_id"] == "FORM-IA-PRO"
    assert order["quantity"] == 3
    assert order["currency"] == "TND"
    assert Decimal(order["unit_price_tnd"]) == Decimal("2890")
    assert Decimal(order["total_tnd"]) == Decimal("8670")
    assert_no_payment(result)


@pytest.mark.parametrize("message", ["OK", "Oui", "Je valide", "Je confirme"])
def test_confirmation_ambiguous(dossier, message):
    prepare_quote(dossier)
    result = process_customer_message(message, dossier)
    assert_no_confirmation(result)
    response = result["agent_results"]["Voice_Sales"]["reply"]
    assert "explicit confirmation" in response


@pytest.mark.parametrize(
    "field, value", [("total_tnd", "1"), ("quantity", 4), ("offer_id", "FORM-CYBER")]
)
def test_quote_modified(dossier, field, value):
    prepare_quote(dossier)
    dossier["presented_quote"][field] = value
    result = process_customer_message("Je confirme la commande", dossier)
    assert_no_confirmation(result)
    quote = result["presented_quote"]
    assert quote["quantity"] == 3
    assert quote["offer_id"] == "FORM-IA-PRO"
    assert Decimal(quote["total_tnd"]) == Decimal("8670")


@pytest.mark.parametrize(
    "message",
    [
        "Quantité : 2",
        "Budget : 8000 TND",
        "catalogue",
        "Non, je ne souhaite aucune course",
    ],
)
def test_invalidation_quote(dossier, message):
    prepare_quote(dossier)
    result = process_customer_message(message, dossier)
    assert "presented_quote" not in result
    assert_no_confirmation(result)
    result = process_customer_message("Je confirme la commande", result)
    assert_no_confirmation(result)


def test_confirmation_disabled(dossier, monkeypatch):
    monkeypatch.setattr(orchestrator, "GROUP_CONFIRMATION_ENABLED", False)
    prepare_quote(dossier)
    result = process_customer_message("Je confirme la commande", dossier)
    assert_no_confirmation(result)
    response = result["agent_results"]["Voice_Sales"]["reply"]
    assert "not enabled yet" in response


def test_display_of_price(dossier):
    prepare_quote(dossier)
    result = process_customer_message("Quel est le prix ?", dossier)
    assert "presented_quote" in result
    assert Decimal(result["presented_quote"]["total_tnd"]) == Decimal("8670")
    assert_no_confirmation(result)
    result = process_customer_message("Je confirme la commande", result)
    assert result["customer_confirmed"] is True
    assert result["dossier_status"] == "AWAITING_HUMAN_APPROVAL"
    assert_no_payment(result)


def test_quote_absent(dossier):
    prepare_quote(dossier)
    del dossier["presented_quote"]
    result = process_customer_message("Je confirme la commande", dossier)
    assert_no_confirmation(result)
    assert "presented_quote" in result


def test_budget_insuffisant_before_confirmation(dossier):
    prepare_quote(dossier)
    dossier["max_budget_tnd"] = "8000"
    result = process_customer_message("Je confirme la commande", dossier)
    assert_no_confirmation(result)
    assert "presented_quote" not in result
    assert result["agent_results"]["Voice_Sales"]["offer_id"] is None
