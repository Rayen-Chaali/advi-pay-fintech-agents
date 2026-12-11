import pytest

from agents import finance_agent, sales_agent, strategy_agent


def payment_dossier(amount, quantity=1, currency="TND", status="SUCCESS"):
    return {
        "agent_results": {
            "Payment_Agent": {
                "payment_status": status,
                "processed_amount": amount,
                "quantity": quantity,
                "currency": currency,
            }
        }
    }


def test_revenue_groups():
    dossiers = [payment_dossier(2890, 1), payment_dossier(9600, 3)]
    result = finance_agent.calculate_metrics(dossiers)
    assert result["simulated_revenue"] == 12490
    assert result["paid_registrations"] == 4
    assert result["average_order_value"] == 6245
    assert result["payments"]["successful"] == 2


def test_precision_monetary():
    dossiers = [payment_dossier("0.001"), payment_dossier("0.002")]
    result = finance_agent.calculate_metrics(dossiers)
    assert result["simulated_revenue"] == 0.003


@pytest.mark.parametrize(
    "amount",
    [
        None,
        True,
        -100,
        float("nan"),
        float("inf"),
        "invalid",
        "100.0001",
        "1000000000001",
    ],
)
def test_amount_financial_invalid(amount):
    dossiers = [payment_dossier(amount)]
    result = finance_agent.calculate_metrics(dossiers)
    assert result["simulated_revenue"] == 0
    assert result["financial_anomalies"] == 1


def test_currency_invalid():
    dossiers = [payment_dossier(3000, currency="EUR")]
    result = finance_agent.calculate_metrics(dossiers)
    assert result["simulated_revenue"] == 0
    assert result["financial_anomalies"] == 1
    assert result["currency"] == "TND"


@pytest.mark.parametrize("quantity", [0, -1, 101, True, 3.0])
def test_quantity_financial_invalid(quantity):
    dossiers = [payment_dossier(2890, quantity)]
    result = finance_agent.calculate_metrics(dossiers)
    assert result["paid_registrations"] == 0
    assert result["financial_anomalies"] == 1


def test_pending_validation_human():
    dossiers = [{"dossier_status": "AWAITING_HUMAN_APPROVAL", "agent_results": {}}]
    result = finance_agent.calculate_metrics(dossiers)
    assert result["payments"]["pending"] == 1
    assert result["simulated_revenue"] == 0


def test_refusal_supervisor():
    dossiers = [{"dossier_status": "SUPERVISOR_DECLINED", "agent_results": {}}]
    result = finance_agent.calculate_metrics(dossiers)
    assert result["supervisor_declines"] == 1
    assert result["payments"]["declined"] == 0


def test_pattern_refusal_financial():
    dossiers = [payment_dossier(0, status="DECLINED_INSUFFICIENT_FUNDS")]
    result = finance_agent.calculate_metrics(dossiers)
    assert result["payments"]["declined"] == 1
    assert result["decline_reasons"] == {"DECLINED_INSUFFICIENT_FUNDS": 1}


@pytest.fixture
def metrics():
    return {
        "interactions": 3,
        "payments": {"successful": 2, "declined": 1, "pending": 0},
        "paid_registrations": 4,
        "financial_anomalies": 0,
        "decline_reasons": {"DECLINED_INSUFFICIENT_FUNDS": 1},
        "currency": "TND",
    }


def test_selection_strategic_valid(monkeypatch, metrics):
    monkeypatch.setattr(
        strategy_agent,
        "call_llm_json",
        lambda *args: {
            "selection": ["PERFORMANCE", "REGISTRATIONS", "INSUFFICIENT_FUNDS"]
        },
    )
    result = strategy_agent.generate_recommendations(metrics)
    recommendations = result["recommendations"]
    assert len(recommendations) == 3
    assert "2 payments" in recommendations[0]["observation"]
    assert "4 paid registrations" in recommendations[1]["observation"]


@pytest.mark.parametrize(
    "response",
    [
        None,
        [],
        {},
        {"selection": []},
        {"selection": ["PERFORMANCE"]},
        {"selection": ["PERFORMANCE", "PERFORMANCE", "PERFORMANCE"]},
        {"selection": ["PERFORMANCE", "UNKNOWN", "SECURITY"]},
        {"selection": [True, "PERFORMANCE", "SECURITY"]},
        {
            "recommendations": [
                {
                    "observation": "Fabricated revenue",
                    "suggested_action": "Invalid action",
                }
            ]
        },
    ],
)
def test_selection_strategic_invalid(monkeypatch, metrics, response):
    monkeypatch.setattr(strategy_agent, "call_llm_json", lambda *args: response)
    candidates = strategy_agent.build_recommendations(metrics)
    result = strategy_agent.generate_recommendations(metrics)
    expected = list(candidates.values())[:3]
    assert result["recommendations"] == expected


def test_failure_groq_strategy(monkeypatch, metrics):

    def failure(*args):
        raise RuntimeError("Service unavailable")

    monkeypatch.setattr(strategy_agent, "call_llm_json", failure)
    result = strategy_agent.generate_recommendations(metrics)
    assert len(result["recommendations"]) == 3


def test_strategy_without_data(monkeypatch):
    monkeypatch.setattr(strategy_agent, "call_llm_json", lambda *args: None)
    result = strategy_agent.generate_recommendations({})
    assert len(result["recommendations"]) == 3


def test_strategy_quality_data(monkeypatch, metrics):
    metrics["financial_anomalies"] = 2
    monkeypatch.setattr(strategy_agent, "call_llm_json", lambda *args: None)
    result = strategy_agent.generate_recommendations(metrics)
    assert "2 financial anomaly reports" in result["recommendations"][0]["observation"]


@pytest.mark.parametrize(
    "message, reference",
    [
        ("FORM-IA-PRO", "FORM-IA-PRO"),
        ("form-cyber", "FORM-CYBER"),
        (" FORM-ML ", "FORM-ML"),
        ("form-dl", "FORM-DL"),
        ("Form-LLM", "FORM-LLM"),
    ],
)
def test_reference_catalogue_local(monkeypatch, message, reference):

    def forbidden_call(*args):
        pytest.fail("Exact catalog references must work offline.")

    monkeypatch.setattr(sales_agent, "call_llm_json", forbidden_call)
    result = sales_agent.generate_sales_reply(message)
    assert result["offer_id"] == reference
    assert result["source"] == "local"
    assert result["intent"] == "inquiry"


@pytest.mark.parametrize(
    "message",
    ["FORM-FAUSSE", "FORM-IA-PRO FORM-CYBER", "Je refuse FORM-CYBER", "", None, True],
)
def test_reference_invalid(message):
    assert sales_agent.identify_reference(message) is None


def test_message_commercial_refreshed():
    response = sales_agent.build_reply("FORM-IA-PRO")
    assert "2,890.00 TND" in response
    assert "Quantity: 3" in response
    assert "No group amount is calculated" not in response


def test_failure_groq_sales(monkeypatch):

    def failure(*args):
        raise RuntimeError("Groq unavailable")

    monkeypatch.setattr(sales_agent, "call_llm_json", failure)
    result = sales_agent.generate_sales_reply(
        "Je souhaite une formation en cybersécurité"
    )
    assert result["offer_id"] == "FORM-CYBER"
    assert result["source"] == "fallback"
