import pytest

from agents import payment_agent
from agents.payment_agent import simulate_payment
from order import build_order


@pytest.fixture
def dossier():
    order = build_order("FORM-IA-PRO", 3)
    return {
        "client_id": "TEST-COLLECTIF",
        "dossier_status": "AWAITING_HUMAN_APPROVAL",
        "customer_confirmed": True,
        "security_decision": "authorized",
        "client_balance": 15000.0,
        "max_budget_tnd": "9000",
        "quantity": 3,
        "alerts": [],
        "presented_quote": order.copy(),
        "confirmed_order": order.copy(),
        "human_approval": {"approved": True, "order": order.copy()},
        "agent_results": {"Voice_Sales": {"offer_id": "FORM-IA-PRO"}},
    }


@pytest.fixture(autouse=True)
def isolate_logging(monkeypatch):
    monkeypatch.setattr(payment_agent, "log_event", lambda *args, **kwargs: None)


def assert_declined(dossier, status):
    opening_balance = dossier["client_balance"]
    result = simulate_payment(dossier)
    assert result["payment_status"] == status
    assert result["processed_amount"] == 0.0
    assert dossier["client_balance"] == opening_balance
    assert "Payment_Agent" not in dossier["agent_results"]


def test_payment_group(dossier):
    result = simulate_payment(dossier)
    assert result["payment_status"] == "SUCCESS"
    assert result["quantity"] == 3
    assert result["unit_price"] == 2890.0
    assert result["processed_amount"] == 8670.0
    assert dossier["client_balance"] == 6330.0


def test_double_payment_group(dossier):
    first = simulate_payment(dossier)
    second_record = simulate_payment(dossier)
    assert first == second_record
    assert dossier["client_balance"] == 6330.0


@pytest.mark.parametrize(
    "field, value, status",
    [
        ("client_balance", 3500.0, "DECLINED_INSUFFICIENT_FUNDS"),
        ("max_budget_tnd", "8669.999", "DECLINED_OVER_BUDGET"),
        ("confirmed_order", None, "DECLINED_INVALID_CONSENT"),
        ("presented_quote", None, "DECLINED_INVALID_CONSENT"),
        ("customer_confirmed", False, "DECLINED_NOT_CONFIRMED"),
        ("security_decision", "blocked", "DECLINED_SECURITY"),
        ("clarify_quantity", True, "DECLINED_INVALID_QUANTITY"),
    ],
)
def test_refusal_group(dossier, field, value, status):
    dossier[field] = value
    assert_declined(dossier, status)


@pytest.mark.parametrize(
    "field, value, status",
    [
        ("total_tnd", "1", "DECLINED_APPROVAL_MISMATCH"),
        ("quantity", 4, "DECLINED_INVALID_QUANTITY"),
        ("offer_id", "FORM-CYBER", "DECLINED_APPROVAL_MISMATCH"),
        ("unit_price_tnd", "1", "DECLINED_APPROVAL_MISMATCH"),
    ],
)
def test_approval_modified(dossier, field, value, status):
    dossier["human_approval"]["order"][field] = value
    assert_declined(dossier, status)


def test_previous_approval_declined(dossier):
    dossier["human_approval"] = {
        "approved": True,
        "offer_id": "FORM-IA-PRO",
        "quantity": 3,
        "approved_price": 8670.0,
    }
    assert_declined(dossier, "DECLINED_APPROVAL_MISMATCH")
