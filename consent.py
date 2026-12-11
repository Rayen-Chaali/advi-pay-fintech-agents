from agents.security_agent import normalize_text
from order import build_order
from quantity import valid_quantity

ORDER_FIELDS = {"offer_id", "quantity", "unit_price_tnd", "total_tnd", "currency"}


def valid_snapshot(snapshot, offer_id, quantity):
    if not isinstance(snapshot, dict):
        return False
    if set(snapshot) != ORDER_FIELDS:
        return False
    if not valid_quantity(quantity):
        return False
    if not valid_quantity(snapshot["quantity"]):
        return False
    for field in ORDER_FIELDS - {"quantity"}:
        if type(snapshot[field]) is not str:
            return False
    try:
        expected_order = build_order(offer_id, quantity)
    except (ValueError, TypeError, KeyError):
        return False
    return snapshot == expected_order


def explicit_group_confirmation(message):
    if not isinstance(message, str):
        return False
    text = normalize_text(message)
    text = text.strip(" .!")
    confirmations = {
        "i confirm the order",
        "i confirm this order",
        "i accept this order",
        "i confirm my purchase",
        "je confirme mon achat",
        "je confirme la commande",
        "je confirme cette commande",
        "je valide la commande",
        "j'accepte cette commande",
    }
    return text in confirmations


def confirm_order(quote, offer_id, quantity, message):
    if not explicit_group_confirmation(message):
        return None
    if not valid_snapshot(quote, offer_id, quantity):
        return None
    return quote.copy()


def matches_approval(approval, confirmed_order, offer_id, quantity):
    if not isinstance(approval, dict):
        return False
    if approval.get("approved") is not True:
        return False
    if not valid_snapshot(confirmed_order, offer_id, quantity):
        return False
    approved_order = approval.get("order")
    if not valid_snapshot(approved_order, offer_id, quantity):
        return False
    return approved_order == confirmed_order
