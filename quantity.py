import re
from decimal import Decimal

from agents.security_agent import normalize_text
from database import CATALOG

MIN_QUANTITY = 1
MAX_QUANTITY = 100


def valid_quantity(quantity):
    return type(quantity) is int and MIN_QUANTITY <= quantity <= MAX_QUANTITY


def parse_quantity(message):
    text = normalize_text(message).strip(" .!")
    patterns = [
        r"quantity\s*:?\s*(\d{1,3})",
        r"(?:i want\s+)?(\d{1,3})\s+(?:registrations?|seats?|people)",
        r"for (?:a team of )?(\d{1,3}) (?:people|participants?)",
        "quantite\\s*:?\\s*(\\d{1,3})",
        "(\\d{1,3})\\s+(?:participants?|personnes?|inscriptions?)",
        "pour\\s+(\\d{1,3})\\s+(?:participants?|personnes?)",
        "je souhaite\\s+(\\d{1,3})\\s+inscriptions?",
        "nous sommes\\s+(\\d{1,3})",
        "pour une equipe de\\s+(\\d{1,3})\\s+personnes?",
    ]
    for pattern in patterns:
        result = re.fullmatch(pattern, text)
        if result:
            quantity = int(result.group(1))
            if valid_quantity(quantity):
                return quantity
            return None
    return None


def calculate_total(offer_id, quantity):
    if not valid_quantity(quantity):
        raise ValueError("Invalid quantity.")
    if not isinstance(offer_id, str):
        raise ValueError("Invalid offer identifier.")
    if offer_id not in CATALOG:
        raise ValueError("Offer missing from catalog.")
    unit_price = Decimal(str(CATALOG[offer_id]["price"]))
    total_amount = unit_price * quantity
    return total_amount


def filter_by_total_budget(budget, quantity):
    if not valid_quantity(quantity):
        return {}
    if not isinstance(budget, Decimal):
        return {}
    if not budget.is_finite() or budget < 0:
        return {}
    eligible_offers = {}
    for offer_id, details in CATALOG.items():
        total = calculate_total(offer_id, quantity)
        if total <= budget:
            eligible_offers[offer_id] = {
                **details,
                "quantity": quantity,
                "total_amount": total,
            }
    return eligible_offers


def fits_total_budget(offer_id, quantity, budget):
    if not isinstance(offer_id, str):
        return False
    offers = filter_by_total_budget(budget, quantity)
    return offer_id in offers
