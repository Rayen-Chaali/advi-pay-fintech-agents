from decimal import Decimal

import pytest

import agents.payment_agent as payment_agent
from agents.payment_agent import simulate_payment


@pytest.fixture
def dossier():
    return {
        "client_id": "TEST-PAYMENT-001",
        "dossier_status": "AWAITING_HUMAN_APPROVAL",
        "customer_confirmed": True,
        "security_decision": "authorized",
        "client_balance": 5000.0,
        "max_budget_tnd": "3000",
        "clarify_budget": False,
        "alerts": [],
        "human_approval": {
            "approved": True,
            "offer_id": "FORM-IA-PRO",
            "approved_price": 2890.0,
        },
        "agent_results": {"Voice_Sales": {"offer_id": "FORM-IA-PRO"}},
    }


@pytest.fixture(autouse=True)
def isolate_logging(monkeypatch):
    monkeypatch.setattr(payment_agent, "log_event", lambda *args, **kwargs: None)


def assert_declined(dossier, expected_status):
    opening_balance = dossier.get("client_balance")
    result = simulate_payment(dossier)
    assert result["payment_status"] == expected_status
    assert result["processed_amount"] == 0.0
    assert dossier.get("client_balance") is opening_balance
    assert "Payment_Agent" not in dossier["agent_results"]


def test_payment_successful(dossier):
    result = simulate_payment(dossier)
    assert result["payment_status"] == "SUCCESS"
    assert result["offer_id"] == "FORM-IA-PRO"
    assert result["quantity"] == 1
    assert result["processed_amount"] == 2890.0
    assert result["new_balance"] == 2110.0
    assert dossier["client_balance"] == 2110.0
    assert dossier["agent_results"]["Payment_Agent"] == result


@pytest.mark.parametrize("status", ["AWAITING_HUMAN_APPROVAL", "PAYMENT_SUCCEEDED"])
def test_double_payment(dossier, status):
    first = simulate_payment(dossier)
    dossier["dossier_status"] = status
    second_record = simulate_payment(dossier)
    assert first == second_record
    assert dossier["client_balance"] == 2110.0


@pytest.mark.parametrize(
    "approval", [None, False, True, {}, {"approved": False}, {"approved": 1}]
)
def test_approval_invalid(dossier, approval):
    dossier["human_approval"] = approval
    assert_declined(dossier, "DECLINED_NOT_APPROVED")


@pytest.mark.parametrize(
    "status", ["NEW", "AWAITING_CUSTOMER_CONFIRMATION", "SECURITY_BLOCKED"]
)
def test_state_invalid(dossier, status):
    dossier["dossier_status"] = status
    assert_declined(dossier, "DECLINED_INVALID_STATE")


@pytest.mark.parametrize("confirmation", [False, None, 1])
def test_client_not_confirmed(dossier, confirmation):
    dossier["customer_confirmed"] = confirmation
    assert_declined(dossier, "DECLINED_NOT_CONFIRMED")


@pytest.mark.parametrize("decision", ["blocked", None, "unknown"])
def test_decision_security_invalid(dossier, decision):
    dossier["security_decision"] = decision
    assert_declined(dossier, "DECLINED_SECURITY")


def test_alert_blocking(dossier):
    dossier["alerts"] = [{"id": "SEC-001", "decision": "blocked"}]
    assert_declined(dossier, "DECLINED_SECURITY")


@pytest.mark.parametrize("offer_id", ["FORM-FABRICATED", None, [], {}])
def test_offer_invalid(dossier, offer_id):
    dossier["agent_results"]["Voice_Sales"]["offer_id"] = offer_id
    assert_declined(dossier, "DECLINED_INVALID_OFFER")


@pytest.mark.parametrize("offer_id", ["FORM-CYBER", None])
def test_offer_approved_inconsistent(dossier, offer_id):
    dossier["human_approval"]["offer_id"] = offer_id
    assert_declined(dossier, "DECLINED_OFFER_MISMATCH")


@pytest.mark.parametrize(
    "quantity, approved_quantity", [(0, 1), (3, 1), (1, 3), (True, 1), (1, True)]
)
def test_quantity_invalid(dossier, quantity, approved_quantity):
    dossier["quantity"] = quantity
    dossier["human_approval"]["quantity"] = approved_quantity
    assert_declined(dossier, "DECLINED_INVALID_QUANTITY")


@pytest.mark.parametrize(
    "price", [0, 1, -2890, 3000, None, Decimal("NaN"), Decimal("Infinity")]
)
def test_price_invalid(dossier, price):
    dossier["human_approval"]["approved_price"] = price
    assert_declined(dossier, "DECLINED_INVALID_AMOUNT")


def test_budget_ambiguous(dossier):
    dossier["clarify_budget"] = True
    assert_declined(dossier, "DECLINED_AMBIGUOUS_BUDGET")


@pytest.mark.parametrize("budget", ["-3000", "NaN", "Infinity", "abc"])
def test_budget_invalid(dossier, budget):
    dossier["max_budget_tnd"] = budget
    assert_declined(dossier, "DECLINED_INVALID_BUDGET")


def test_payment_over_budget(dossier):
    dossier["max_budget_tnd"] = "2889.999"
    assert_declined(dossier, "DECLINED_OVER_BUDGET")


@pytest.mark.parametrize(
    "balance", [None, -5000, True, "abc", Decimal("NaN"), Decimal("Infinity")]
)
def test_balance_invalid(dossier, balance):
    dossier["client_balance"] = balance
    assert_declined(dossier, "DECLINED_INVALID_BALANCE")


def test_balance_insuffisant(dossier):
    dossier["client_balance"] = 2000.0
    assert_declined(dossier, "DECLINED_INSUFFICIENT_FUNDS")


def test_balance_and_budget_exact(dossier):
    dossier["client_balance"] = 2890.0
    dossier["max_budget_tnd"] = "2890"
    result = simulate_payment(dossier)
    assert result["payment_status"] == "SUCCESS"
    assert result["processed_amount"] == 2890.0
    assert dossier["client_balance"] == 0.0
