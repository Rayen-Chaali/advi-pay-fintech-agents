from decimal import Decimal, InvalidOperation

from consent import matches_approval, valid_snapshot
from database import CATALOG, log_event
from quantity import calculate_total, valid_quantity

MAX_AMOUNT = Decimal("1000000000000")


def parse_amount(value):
    if type(value) not in (int, float, str, Decimal):
        return None
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            return None
        if amount < 0 or amount > MAX_AMOUNT:
            return None
        if amount != amount.quantize(Decimal("0.001")):
            return None
        return amount
    except (InvalidOperation, ValueError, TypeError):
        return None


def decline_payment(status, reason):
    log_event("PAYMENT_FAILURE", status)
    return {"payment_status": status, "processed_amount": 0.0, "reason": reason}


def simulate_payment(dossier):
    agents = dossier.setdefault("agent_results", {})
    if not isinstance(agents, dict):
        return decline_payment("DECLINED_INVALID_STATE", "Invalid dossier structure.")
    dossier_status = dossier.get("dossier_status")
    previous_payment = agents.get("Payment_Agent")
    if (
        isinstance(previous_payment, dict)
        and previous_payment.get("payment_status") == "SUCCESS"
    ):
        log_event("PAYMENT_ALREADY_PROCESSED", "Payment already processed.")
        return previous_payment.copy()
    approval = dossier.get("human_approval")
    if not isinstance(approval, dict) or approval.get("approved") is not True:
        return decline_payment("DECLINED_NOT_APPROVED", "Human approval required.")
    if dossier_status != "AWAITING_HUMAN_APPROVAL":
        return decline_payment(
            "DECLINED_INVALID_STATE", "Payment unavailable for this dossier."
        )
    if dossier.get("customer_confirmed") is not True:
        return decline_payment(
            "DECLINED_NOT_CONFIRMED", "Missing customer confirmation."
        )
    if dossier.get("security_decision") != "authorized":
        return decline_payment("DECLINED_SECURITY", "Payment blocked by security.")
    alerts = dossier.get("alerts", [])
    if not isinstance(alerts, list) or any(
        not isinstance(alert, dict) or alert.get("decision") == "blocked"
        for alert in alerts
    ):
        return decline_payment("DECLINED_SECURITY", "Security alert detected.")
    sales = agents.get("Voice_Sales", {})
    if not isinstance(sales, dict):
        return decline_payment("DECLINED_INVALID_OFFER", "Invalid offer structure.")
    offer_id = sales.get("offer_id")
    if not isinstance(offer_id, str) or offer_id not in CATALOG:
        return decline_payment("DECLINED_INVALID_OFFER", "Invalid selected offer.")
    if "offer_id" in approval and approval["offer_id"] != offer_id:
        return decline_payment("DECLINED_OFFER_MISMATCH", "Approved offer mismatch.")
    quantity = dossier.get("quantity", 1)
    approved_order = approval.get("order")
    if isinstance(approved_order, dict):
        approved_quantity = approved_order.get("quantity")
    else:
        approved_quantity = approval.get("quantity", 1)
    if (
        dossier.get("clarify_quantity", False)
        or not valid_quantity(quantity)
        or (not valid_quantity(approved_quantity))
        or (quantity != approved_quantity)
    ):
        return decline_payment(
            "DECLINED_INVALID_QUANTITY", "Invalid or inconsistent quantity."
        )
    if "quantity" in approval:
        if not valid_quantity(approval["quantity"]) or approval["quantity"] != quantity:
            return decline_payment(
                "DECLINED_INVALID_QUANTITY", "Approved quantities differ."
            )
    unit_price = parse_amount(CATALOG[offer_id]["price"])
    if unit_price is None or unit_price <= 0:
        return decline_payment("DECLINED_INVALID_AMOUNT", "Invalid list price.")
    total_amount = calculate_total(offer_id, quantity)
    confirmed_order = dossier.get("confirmed_order")
    if quantity > 1 or "confirmed_order" in dossier or "order" in approval:
        if not valid_snapshot(confirmed_order, offer_id, quantity):
            return decline_payment(
                "DECLINED_INVALID_CONSENT", "Invalid confirmed order."
            )
    if quantity > 1:
        quote = dossier.get("presented_quote")
        if not valid_snapshot(quote, offer_id, quantity) or quote != confirmed_order:
            return decline_payment(
                "DECLINED_INVALID_CONSENT", "Consent and quote differ."
            )
    if quantity > 1 or "order" in approval:
        if not matches_approval(approval, confirmed_order, offer_id, quantity):
            return decline_payment(
                "DECLINED_APPROVAL_MISMATCH", "Approved and confirmed orders differ."
            )
        if "approved_price" in approval:
            approved_price = parse_amount(approval["approved_price"])
            if approved_price != total_amount:
                return decline_payment(
                    "DECLINED_INVALID_AMOUNT", "Inconsistent approved amount."
                )
    else:
        if approval.get("offer_id") != offer_id:
            return decline_payment(
                "DECLINED_OFFER_MISMATCH", "Inconsistent approved offer."
            )
        approved_price = parse_amount(approval.get("approved_price"))
        if approved_price != total_amount:
            return decline_payment(
                "DECLINED_INVALID_AMOUNT", "Approved amount differs from catalog."
            )
    if dossier.get("clarify_budget", False):
        return decline_payment(
            "DECLINED_AMBIGUOUS_BUDGET", "Please clarify the budget."
        )
    stored_budget = dossier.get("max_budget_tnd")
    if stored_budget is not None:
        budget = parse_amount(stored_budget)
        if budget is None:
            return decline_payment("DECLINED_INVALID_BUDGET", "Invalid stored budget.")
        if total_amount > budget:
            return decline_payment("DECLINED_OVER_BUDGET", "Order exceeds budget.")
    balance = parse_amount(dossier.get("client_balance"))
    if balance is None:
        return decline_payment("DECLINED_INVALID_BALANCE", "Invalid stored balance.")
    log_event(
        "PAYMENT_ATTEMPT",
        f"Offer {offer_id} | Quantity {quantity} | Total {total_amount} TND",
    )
    if balance < total_amount:
        return decline_payment(
            "DECLINED_INSUFFICIENT_FUNDS", "Insufficient funds for the entire order."
        )
    new_balance = balance - total_amount
    result = {
        "payment_status": "SUCCESS",
        "offer_id": offer_id,
        "quantity": quantity,
        "unit_price": float(unit_price),
        "processed_amount": float(total_amount),
        "new_balance": float(new_balance),
        "currency": "TND",
    }
    dossier["client_balance"] = float(new_balance)
    agents["Payment_Agent"] = result.copy()
    log_event(
        "PAYMENT_SUCCEEDED",
        f"Offer {offer_id} | Quantity {quantity} | Processed amount {total_amount} TND | New balance {new_balance} TND",
    )
    return result
