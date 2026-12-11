import re
from decimal import Decimal

from agents.security_agent import normalize_text
from database import CATALOG
from quantity import (
    calculate_total,
    filter_by_total_budget,
    parse_quantity,
    valid_quantity,
)


def get_quantity(dossier):
    quantity = dossier.get("quantity", 1)
    if dossier.get("clarify_quantity", False):
        return None
    if not valid_quantity(quantity):
        return None
    return quantity


def parse_order_quantity(message):
    text = normalize_text(message).strip(" .!")
    pattern = (
        "(?:quantite\\s*:?\\s*\\d{1,3}|(?:je souhaite\\s+)?\\d{1,3}\\s+inscriptions?)"
    )
    if re.fullmatch(
        r"quantity\s*:?\s*\d{1,3}|(?:i want\s+)?\d{1,3}\s+(?:registrations?|seats?)",
        text,
    ):
        return parse_quantity(message)
    if not re.fullmatch(pattern, text):
        return None
    return parse_quantity(message)


def mentions_quantity(message):
    text = normalize_text(message)
    pattern = "\\bquantite\\b|\\binscriptions?\\b|\\b\\d+\\s*(?:personnes?|participants?)\\b|\\bnous sommes\\s+\\d+|\\bequipe de\\s+\\d+"
    return bool(
        re.search(pattern, text)
        or re.search(
            r"\b(?:quantity|registrations?|seats?|team of \d+|\d+ people)\b", text
        )
    )


def eligible_offers(dossier, budget):
    quantity = get_quantity(dossier)
    if quantity is None:
        return {}
    if dossier.get("clarify_budget", False):
        return {}
    if budget is not None:
        return filter_by_total_budget(budget, quantity)
    return {
        offer_id: {
            **details,
            "quantity": quantity,
            "total_amount": calculate_total(offer_id, quantity),
        }
        for offer_id, details in CATALOG.items()
    }


def format_amount(amount):
    value = Decimal(str(amount))
    return f"{value:,.3f}" + " TND"


def build_order(offer_id, quantity):
    total = calculate_total(offer_id, quantity)
    unit_price = Decimal(str(CATALOG[offer_id]["price"]))
    return {
        "offer_id": offer_id,
        "quantity": quantity,
        "unit_price_tnd": str(unit_price),
        "total_tnd": str(total),
        "currency": "TND",
    }


def order_summary(offer_id, quantity):
    order = build_order(offer_id, quantity)
    name = CATALOG[offer_id]["name"]
    price = format_amount(order["unit_price_tnd"])
    total = format_amount(order["total_tnd"])
    return f"**Course** {name}\n\n**Reference** {offer_id}\n\n**Unit price** {price}\n\n**Registrations** {quantity}\n\n**Total** {total}"
