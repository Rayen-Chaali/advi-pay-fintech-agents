from collections import Counter
from decimal import Decimal, InvalidOperation

from quantity import valid_quantity


def valid_amount(value):
    if type(value) not in (int, float, str, Decimal):
        return None
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            return None
        if amount < 0:
            return None
        if amount > Decimal("1000000000000"):
            return None
        if amount != amount.quantize(Decimal("0.001")):
            return None
        return amount
    except (InvalidOperation, ValueError, TypeError):
        return None


def calculate_rate(numerator, denominator):
    if denominator == 0:
        return 0.0
    return round(numerator / denominator * 100, 2)


def calculate_metrics(records):
    interactions = len(records)
    interested_prospects = 0
    successful_payments = 0
    declined_payments = 0
    pending_payments = 0
    paid_registrations = 0
    financial_anomalies = 0
    supervisor_declines = 0
    simulated_revenue = Decimal("0")
    objections = []
    decline_reasons = Counter()
    for dossier in records:
        if not isinstance(dossier, dict):
            financial_anomalies += 1
            continue
        agents = dossier.get("agent_results", {})
        if not isinstance(agents, dict):
            financial_anomalies += 1
            continue
        dossier_status = dossier.get("dossier_status", "")
        intel = agents.get("Customer_Intelligence", {})
        if isinstance(intel, dict):
            if intel.get("interest") in ["High", "Élevé", "Medium"]:
                interested_prospects += 1
            objection = intel.get("objections")
            if isinstance(objection, str) and objection.strip():
                objections.append(objection)
        if dossier_status == "SUPERVISOR_DECLINED":
            supervisor_declines += 1
        payment = agents.get("Payment_Agent", {})
        if not isinstance(payment, dict):
            financial_anomalies += 1
            continue
        if not payment:
            if dossier_status in {"AWAITING_HUMAN_APPROVAL", "APPROVED"}:
                pending_payments += 1
            continue
        status = payment.get("payment_status")
        if status == "SUCCESS":
            successful_payments += 1
            amount = valid_amount(payment.get("processed_amount"))
            currency = payment.get("currency", "TND")
            if amount is None or currency != "TND":
                financial_anomalies += 1
                continue
            simulated_revenue += amount
            quantity = payment.get("quantity", 1)
            if valid_quantity(quantity):
                paid_registrations += quantity
            else:
                financial_anomalies += 1
        elif isinstance(status, str) and status.startswith("DECLINED"):
            declined_payments += 1
            decline_reasons[status] += 1
        elif status == "PENDING":
            pending_payments += 1
    finalized_payments = successful_payments + declined_payments
    conversion_rate = calculate_rate(successful_payments, interactions)
    success_rate = calculate_rate(successful_payments, finalized_payments)
    decline_rate = calculate_rate(declined_payments, finalized_payments)
    average_order_value = (
        simulated_revenue / successful_payments
        if successful_payments > 0
        else Decimal("0")
    )
    formula = f"Conversion rate = ({successful_payments} successful payments / {interactions} Dossiers) * 100"
    return {
        "interactions": interactions,
        "interested_prospects": interested_prospects,
        "conversion_percent": conversion_rate,
        "conversion_formula": formula,
        "payments": {
            "successful": successful_payments,
            "declined": declined_payments,
            "pending": pending_payments,
            "finalized": finalized_payments,
        },
        "simulated_revenue": float(round(simulated_revenue, 3)),
        "average_order_value": float(round(average_order_value, 2)),
        "decline_percent": decline_rate,
        "success_percent": success_rate,
        "decline_reasons": dict(decline_reasons),
        "collected_objections": objections,
        "paid_registrations": paid_registrations,
        "supervisor_declines": supervisor_declines,
        "financial_anomalies": financial_anomalies,
        "currency": "TND",
    }
