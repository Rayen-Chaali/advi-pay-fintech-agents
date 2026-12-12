import re
from decimal import Decimal

from agents.security_agent import normalize_text
from database import CATALOG


def parse_budget(message):
    text = normalize_text(message)
    pattern = "(?:mon )?budget(?: maximum|maximal)?(?: est)?(?: limite a| de| a)?\\s*:?\\s*(\\d{1,9}|\\d{1,3}(?: \\d{3}){1,2})(,\\d{1,3})?\\s*(?:tnd|dt|dinars?)[.!]?"
    english = re.fullmatch(
        r"(?:(?:my )?(?:maximum )?budget(?: is)?|i can spend(?: up to)?|my limit is)\s*:?\s*(\d{1,9}(?:\.\d{1,3})?)\s*(?:tnd|dt|dinars?)[.!]?",
        text,
    )
    if english:
        return Decimal(english[1])
    result = re.fullmatch(pattern, text)
    if result is None:
        return None
    integer_part = result.group(1).replace(" ", "")
    fraction = result.group(2) or ""
    amount = (integer_part + fraction).replace(",", ".")
    return Decimal(amount)


def filter_by_budget(budget):
    if not isinstance(budget, Decimal):
        return {}
    if not budget.is_finite() or budget < 0:
        return {}
    eligible_offers = {}
    for offer_id, details in CATALOG.items():
        price = Decimal(str(details["price"]))
        if price <= budget:
            eligible_offers[offer_id] = details.copy()
    return eligible_offers


def fits_budget(offer_id, budget):
    if not isinstance(offer_id, str):
        return False
    if offer_id not in CATALOG:
        return False
    offers = filter_by_budget(budget)
    return offer_id in offers
