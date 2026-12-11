import pytest

from agents.finance_agent import calculate_metrics


def create_dossier(status=None, amount=0.0, interest=None, objection=None):
    return {
        "agent_results": {
            "Payment_Agent": {"payment_status": status, "processed_amount": amount},
            "Customer_Intelligence": {"interest": interest, "objections": objection},
        }
    }


def test_no_dossier():
    result = calculate_metrics([])
    assert result["interactions"] == 0
    assert result["simulated_revenue"] == 0.0
    assert result["average_order_value"] == 0.0
    assert result["conversion_percent"] == 0.0
    assert result["decline_percent"] == 0.0
    assert result["success_percent"] == 0.0


def test_payment_successful():
    dossiers = [create_dossier("SUCCESS", 3100.0)]
    result = calculate_metrics(dossiers)
    assert result["payments"]["successful"] == 1
    assert result["simulated_revenue"] == 3100.0
    assert result["average_order_value"] == 3100.0
    assert result["conversion_percent"] == 100.0


@pytest.mark.parametrize(
    "status", ["DECLINED", "DECLINED_INSUFFICIENT_FUNDS", "DECLINED_NOT_APPROVED"]
)
def test_payment_rejects(status):
    dossiers = [create_dossier(status)]
    result = calculate_metrics(dossiers)
    assert result["payments"]["declined"] == 1
    assert result["payments"]["successful"] == 0
    assert result["simulated_revenue"] == 0.0
    assert result["decline_percent"] == 100.0
    assert result["decline_reasons"][status] == 1


def test_payment_in_pending():
    result = calculate_metrics([create_dossier("PENDING")])
    assert result["payments"]["pending"] == 1
    assert result["payments"]["finalized"] == 0
    assert result["success_percent"] == 0.0
    assert result["decline_percent"] == 0.0


def test_metrics_global():
    dossiers = [create_dossier("SUCCESS", 3000.0) for _ in range(6)]
    dossiers.extend(
        [
            create_dossier("DECLINED_INSUFFICIENT_FUNDS"),
            create_dossier("DECLINED_NOT_APPROVED"),
            create_dossier("PENDING"),
            create_dossier("PENDING"),
        ]
    )
    result = calculate_metrics(dossiers)
    assert result["interactions"] == 10
    assert result["payments"]["successful"] == 6
    assert result["payments"]["declined"] == 2
    assert result["payments"]["pending"] == 2
    assert result["payments"]["finalized"] == 8
    assert result["simulated_revenue"] == 18000.0
    assert result["average_order_value"] == 3000.0
    assert result["conversion_percent"] == 60.0
    assert result["success_percent"] == 75.0
    assert result["decline_percent"] == 25.0


@pytest.mark.parametrize(
    "interest, expected",
    [("High", 1), ("Élevé", 1), ("Medium", 1), ("Low", 0), (None, 0)],
)
def test_prospects_interested(interest, expected):
    result = calculate_metrics([create_dossier(interest=interest)])
    assert result["interested_prospects"] == expected


def test_objections():
    dossiers = [
        create_dossier(objection="Price too high"),
        create_dossier(objection="Lack of time"),
        create_dossier(objection=None),
    ]
    result = calculate_metrics(dossiers)
    assert result["collected_objections"] == ["Price too high", "Lack of time"]


def test_patterns_refusal():
    dossiers = [
        create_dossier("DECLINED_INSUFFICIENT_FUNDS"),
        create_dossier("DECLINED_INSUFFICIENT_FUNDS"),
        create_dossier("DECLINED_NOT_APPROVED"),
    ]
    result = calculate_metrics(dossiers)
    assert result["decline_reasons"] == {
        "DECLINED_INSUFFICIENT_FUNDS": 2,
        "DECLINED_NOT_APPROVED": 1,
    }


def test_dossier_empty():
    result = calculate_metrics([{}])
    assert result["interactions"] == 1
    assert result["payments"]["successful"] == 0
    assert result["payments"]["declined"] == 0
    assert result["simulated_revenue"] == 0.0


def test_revenue_only_payments_successful():
    dossiers = [
        create_dossier("SUCCESS", 3100.0),
        create_dossier("DECLINED", 2500.0),
        create_dossier("PENDING", 2950.0),
    ]
    result = calculate_metrics(dossiers)
    assert result["simulated_revenue"] == 3100.0
    assert result["average_order_value"] == 3100.0


def test_rounding_metrics():
    dossiers = [
        create_dossier("SUCCESS", 2890.0),
        create_dossier("DECLINED"),
        create_dossier("DECLINED"),
    ]
    result = calculate_metrics(dossiers)
    assert result["conversion_percent"] == 33.33
    assert result["decline_percent"] == 66.67
    assert result["success_percent"] == 33.33
