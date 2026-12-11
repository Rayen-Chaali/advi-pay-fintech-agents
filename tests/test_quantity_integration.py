from copy import deepcopy
from decimal import Decimal

import pytest

import orchestrator
from orchestrator import process_customer_message


@pytest.fixture
def dossier():
    return {
        "client_id": "TEST-QUANTITY-001",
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
        lambda *args: {"interest": "Medium", "team_size": 3, "confidence": 0.8},
    )

    def forbidden_call(*args, **kwargs):
        pytest.fail("Unexpected sales agent call")

    monkeypatch.setattr(orchestrator, "generate_sales_reply", forbidden_call)


def mock_sales(monkeypatch, offer_id):
    monkeypatch.setattr(
        orchestrator,
        "generate_sales_reply",
        lambda message: {
            "reply": "Simulated offer",
            "intent": "purchase_intent",
            "offer_id": offer_id,
            "source": "llm",
        },
    )


def get_offer(dossier):
    return dossier["agent_results"]["Voice_Sales"]["offer_id"]


def get_reply(dossier):
    return dossier["agent_results"]["Voice_Sales"]["reply"]


def prepare_order(
    dossier, monkeypatch, quantity=3, budget=9000, offer_id="FORM-IA-PRO"
):
    process_customer_message(f"Quantité : {quantity}", dossier)
    process_customer_message(f"Budget : {budget} TND", dossier)
    mock_sales(monkeypatch, offer_id)
    return process_customer_message("Je souhaite une formation", dossier)


def test_size_team_not_ordered(dossier):
    result = process_customer_message("Nous sommes 3", dossier)
    assert result["clarify_quantity"] is True
    assert result["quantity"] == 1
    assert result["customer_confirmed"] is False
    assert get_offer(result) is None


def test_quantity_explicit(dossier):
    process_customer_message("Nous sommes 3", dossier)
    result = process_customer_message("Quantity: 3", dossier)
    assert result["quantity"] == 3
    assert result["clarify_quantity"] is False
    assert result["customer_confirmed"] is False
    assert get_offer(result) is None


@pytest.mark.parametrize("message", ["Quantité : 0", "Quantité : -3", "Quantité : 101"])
def test_quantity_invalid(dossier, message):
    result = process_customer_message(message, dossier)
    assert result["clarify_quantity"] is True
    assert result["customer_confirmed"] is False
    assert get_offer(result) is None


def test_catalogue_group(dossier):
    process_customer_message("Quantity: 3", dossier)
    process_customer_message("Budget : 9000 TND", dossier)
    result = process_customer_message("catalogue", dossier)
    response = get_reply(result)
    assert "FORM-IA-PRO" in response
    assert "FORM-ML" in response
    assert "FORM-LLM" in response
    assert "FORM-CYBER" not in response
    assert "FORM-DL" not in response
    assert result["quantity"] == 3
    assert result["max_budget_tnd"] == "9000"


def test_quote_group(dossier, monkeypatch):
    result = prepare_order(dossier, monkeypatch)
    response = get_reply(result)
    assert get_offer(result) == "FORM-IA-PRO"
    assert "2,890.000 TND" in response
    assert "8,670.000 TND" in response
    assert result["quantity"] == 3
    assert result["customer_confirmed"] is False
    assert result["client_balance"] == 15000.0


def test_question_price_group(dossier, monkeypatch):
    prepare_order(dossier, monkeypatch)
    result = process_customer_message("Quel est le prix ?", dossier)
    response = get_reply(result)
    assert "8,670.000 TND" in response
    assert result["quantity"] == 3
    assert result["customer_confirmed"] is False


def test_confirmation_group_blocked(dossier, monkeypatch):
    prepare_order(dossier, monkeypatch)
    result = process_customer_message("Oui je valide", dossier)
    assert result["customer_confirmed"] is False
    assert result["human_approval"] is False
    assert result["dossier_status"] == "AWAITING_CUSTOMER_CONFIRMATION"
    assert "confirmed_order" not in result
    assert "Payment_Agent" not in result["agent_results"]
    assert result["client_balance"] == 15000.0


def test_modification_quantity(dossier, monkeypatch):
    prepare_order(dossier, monkeypatch)
    result = process_customer_message("Quantité : 2", dossier)
    assert result["quantity"] == 2
    assert result["max_budget_tnd"] == "9000"
    assert result["customer_confirmed"] is False
    assert get_offer(result) is None
    assert "5,780.000 TND" in get_reply(result)


def test_offer_group_over_budget(dossier, monkeypatch):
    result = prepare_order(
        dossier, monkeypatch, quantity=3, budget=9000, offer_id="FORM-CYBER"
    )
    assert get_offer(result) is None
    assert result["customer_confirmed"] is False
    assert "exceeds" in get_reply(result)


def test_no_offer_group(dossier):
    process_customer_message("Quantity: 3", dossier)
    process_customer_message("Budget : 7000 TND", dossier)
    result = process_customer_message("Je veux une formation IA", dossier)
    assert get_offer(result) is None
    assert result["customer_confirmed"] is False
    assert "No course" in get_reply(result)


def test_confirmation_individual(dossier, monkeypatch):
    prepare_order(dossier, monkeypatch, quantity=1, budget=3000)
    result = process_customer_message("Oui je valide", dossier)
    assert result["customer_confirmed"] is True
    assert result["human_approval"] is False
    assert result["dossier_status"] == "AWAITING_HUMAN_APPROVAL"
    order = result["confirmed_order"]
    assert order["offer_id"] == "FORM-IA-PRO"
    assert order["quantity"] == 1
    assert order["currency"] == "TND"
    assert Decimal(order["total_tnd"]) == Decimal("2890")
    assert result["client_balance"] == 15000.0


def test_isolation_quantities(dossier):
    other_dossier = deepcopy(dossier)
    other_dossier["client_id"] = "TEST-QUANTITY-002"
    process_customer_message("Quantity: 3", dossier)
    process_customer_message("Quantité : 5", other_dossier)
    assert dossier["quantity"] == 3
    assert other_dossier["quantity"] == 5
