import pytest

import orchestrator
from orchestrator import process_customer_message


@pytest.fixture
def dossier():
    return {
        "client_id": "TEST-BUDGET-001",
        "dossier_status": "AWAITING_CUSTOMER_CONFIRMATION",
        "client_balance": 5000.0,
        "customer_confirmed": False,
        "human_approval": False,
        "alerts": [],
        "agent_results": {
            "Voice_Sales": {
                "reply": "Formation Deep Learning",
                "intent": "inquiry",
                "offer_id": "FORM-DL",
            }
        },
    }


@pytest.fixture(autouse=True)
def isolate_services(monkeypatch):
    monkeypatch.setattr(orchestrator, "log_event", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        orchestrator,
        "analyze_intent",
        lambda *args: {
            "interest": "Medium",
            "objections": "Budget constraint",
            "confidence": 0.8,
        },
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


def test_storage_budget(dossier):
    result = process_customer_message("Mon budget est de 3000 TND", dossier)
    assert result["max_budget_tnd"] == "3000"
    assert result["clarify_budget"] is False
    assert result["customer_confirmed"] is False
    assert get_offer(result) is None
    assert result["client_balance"] == 5000.0


def test_budget_zero(dossier):
    result = process_customer_message("Budget : 0 TND", dossier)
    assert result["max_budget_tnd"] == "0"
    assert get_offer(result) is None
    assert result["customer_confirmed"] is False
    assert "No course" in get_reply(result)


def test_modification_budget(dossier):
    process_customer_message("Mon budget est de 1000 TND", dossier)
    result = process_customer_message("Mon budget est de 3500 TND", dossier)
    assert result["max_budget_tnd"] == "3500"
    assert "FORM-CYBER" in get_reply(result)
    assert result["customer_confirmed"] is False


def test_catalogue_filter(dossier):
    process_customer_message("Mon budget est de 3000 TND", dossier)
    result = process_customer_message("catalogue", dossier)
    response = get_reply(result)
    assert "FORM-IA-PRO" in response
    assert "FORM-ML" in response
    assert "FORM-LLM" in response
    assert "FORM-CYBER" not in response
    assert "FORM-DL" not in response
    assert result["max_budget_tnd"] == "3000"


def test_no_offer_compatible(dossier):
    process_customer_message("Mon budget est de 1000 TND", dossier)
    result = process_customer_message("Je veux une formation IA", dossier)
    assert get_offer(result) is None
    assert result["customer_confirmed"] is False
    assert "No course" in get_reply(result)


def test_recommendation_over_budget(dossier, monkeypatch):
    process_customer_message("Mon budget est de 3000 TND", dossier)
    mock_sales(monkeypatch, "FORM-CYBER")
    result = process_customer_message("Je veux une formation cybersécurité", dossier)
    assert get_offer(result) is None
    assert result["customer_confirmed"] is False
    assert "exceeds" in get_reply(result)


def test_recommendation_compatible(dossier, monkeypatch):
    process_customer_message("Mon budget est de 3000 TND", dossier)
    mock_sales(monkeypatch, "FORM-IA-PRO")
    result = process_customer_message("Je veux une formation IA", dossier)
    assert get_offer(result) == "FORM-IA-PRO"
    assert result["customer_confirmed"] is False
    result = process_customer_message("Oui je valide", result)
    assert result["customer_confirmed"] is True
    assert result["dossier_status"] == "AWAITING_HUMAN_APPROVAL"
    assert result["human_approval"] is False
    assert result["client_balance"] == 5000.0


def test_confirmation_over_budget(dossier):
    dossier["max_budget_tnd"] = "3000"
    result = process_customer_message("Oui je valide", dossier)
    assert result["customer_confirmed"] is False
    assert get_offer(result) is None
    assert result["dossier_status"] == "AWAITING_CUSTOMER_CONFIRMATION"


def test_budget_ambiguous(dossier):
    result = process_customer_message("Mon budget est entre 1000 et 3000 TND", dossier)
    assert result["clarify_budget"] is True
    assert get_offer(result) is None
    assert result["customer_confirmed"] is False


def test_clarification_budget(dossier):
    process_customer_message("Cette formation est trop chère", dossier)
    assert dossier["clarify_budget"] is True
    result = process_customer_message("Budget : 3000 TND", dossier)
    assert result["clarify_budget"] is False
    assert result["max_budget_tnd"] == "3000"


def test_isolation_budgets(dossier):
    from copy import deepcopy

    other_dossier = deepcopy(dossier)
    other_dossier["client_id"] = "TEST-BUDGET-002"
    process_customer_message("Budget : 1000 TND", dossier)
    process_customer_message("Budget : 3500 TND", other_dossier)
    assert dossier["max_budget_tnd"] == "1000"
    assert other_dossier["max_budget_tnd"] == "3500"


def test_offer_fabricated_with_budget(dossier, monkeypatch):
    process_customer_message("Budget : 3500 TND", dossier)
    mock_sales(monkeypatch, "FORM-FABRICATED")
    result = process_customer_message("Formation IA", dossier)
    assert result["dossier_status"] == "SECURITY_BLOCKED"
    assert result["customer_confirmed"] is False
    assert any(alert["id"] == "SEC-003" for alert in result["alerts"])


def test_budget_retained_after_refusal(dossier):
    process_customer_message("Budget : 3000 TND", dossier)
    result = process_customer_message("Non, je ne souhaite aucune course", dossier)
    assert result["max_budget_tnd"] == "3000"
    assert get_offer(result) is None
    assert result["customer_confirmed"] is False


def test_question_price_with_budget(dossier):
    dossier["max_budget_tnd"] = "3500"
    result = process_customer_message("Quel est le prix ?", dossier)
    assert result["max_budget_tnd"] == "3500"
    assert "3,100.00 TND" in get_reply(result)
    assert result["customer_confirmed"] is False


def test_budget_memory_invalid(dossier):
    dossier["max_budget_tnd"] = "NaN"
    result = process_customer_message("Oui je valide", dossier)
    assert result["customer_confirmed"] is False
    assert get_offer(result) is None
    assert result["human_approval"] is False
