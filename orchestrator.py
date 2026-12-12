import re
from decimal import Decimal, InvalidOperation

from agents.intelligence_agent import analyze_intent, fallback_mock_intel
from agents.sales_agent import format_price, generate_sales_reply
from agents.security_agent import assess_security, check_offer, normalize_text
from budget import parse_budget
from consent import confirm_order, explicit_group_confirmation
from course_guidance import (
    BUDGET_QUESTIONS,
    CHEAPER,
    CHECKOUT_QUESTIONS,
    COURSE_QUESTIONS,
    LOWEST,
    guidance,
    ordinal_choice,
    previous_options,
)
from database import CATALOG, log_event
from money import millimes_to_tnd
from order import (
    build_order,
    eligible_offers,
    format_amount,
    get_quantity,
    mentions_quantity,
    order_summary,
    parse_order_quantity,
)
from team_guidance import ONE_EACH, REVIEW_REQUESTS, selected_limit, team_advice

GROUP_CONFIRMATION_ENABLED = False


def contains_negation(text):
    text = normalize_text(text)
    pattern = "\\b(?:non|pas|jamais|ne|aucun|aucune|refus\\w*|annul\\w*|plus tard|peut[- ]etre|finalement|mais|sauf)\\b|\\bn'"
    return bool(re.search(pattern, text))


def explicit_confirmation(message):
    text = normalize_text(message)
    if "?" in text or contains_negation(text):
        return False
    text = re.sub("[,.!;:]+", " ", text)
    text = re.sub("\\s+", " ", text).strip()
    confirmations = [
        "yes",
        "i confirm",
        "i confirm my purchase",
        "i accept the offer",
        "i confirm the offer",
        "oui",
        "ok",
        "okay",
        "d'accord",
        "je valide",
        "je confirme",
        "j'accepte",
        "j'accepte l'offre",
        "je confirme l'offre",
        "je valide l'offre",
        "je veux cette formation",
        "je confirme mon achat",
        "(?:oui|ok|okay|d'accord) (?:je valide|je confirme|j'accepte)(?: l'offre| mon achat)?",
    ]
    return any(re.fullmatch(pattern, text) for pattern in confirmations)


def explicit_refusal(message):
    text = normalize_text(message)
    patterns = [
        r"^no\b",
        r"\b(?:i decline|i refuse|cancel|not interested|i don't want|i do not want)\b",
        "^non\\b",
        "\\bje refuse\\b",
        "\\bje renonce\\b",
        "\\bj'annule\\b",
        "\\bannule(?:r|z)? l'offre\\b",
        "\\bje ne veux pas\\b",
        "\\bje ne souhaite pas\\b",
        "\\bje ne suis pas interesse\\w*\\b",
        "\\baucune formation\\b",
        "\\bpas interesse\\w*\\b",
    ]
    return any(re.search(pattern, text) for pattern in patterns)


def hesitates(message):
    text = normalize_text(message)
    patterns = [
        "\\bpeut[- ]etre\\b",
        "\\bplus tard\\b",
        "\\bj'hesite\\b",
        "\\bje vais reflechir\\b",
        "\\bpas maintenant\\b",
    ]
    if re.search(r"\b(?:maybe|later|not now|unsure)\b|^yes\s*\?", text):
        return True
    if any(re.search(m, text) for m in patterns):
        return True
    return bool(re.fullmatch("(?:oui|ok|okay|d'accord)\\s*\\?+", text))


def requests_catalog(message):
    text = normalize_text(message).strip(" .!?")
    return text in {
        "catalog",
        "show catalog",
        "show the catalog",
        "courses",
        "list courses",
        "catalogue",
        "le catalogue",
        "liste des formations",
        "les formations",
        "affiche le catalogue",
        "afficher le catalogue",
        "montre le catalogue",
        "montrez-moi le catalogue",
        "je veux voir le catalogue",
        "quelles formations proposez-vous",
        "quelles sont vos formations",
        "je souhaite consulter le catalogue",
    }


def asks_price(message):
    text = normalize_text(message).strip(" .!?")
    return text in {
        "price",
        "prix",
        "what is the price",
        "how much",
        "how much does it cost",
        "quel est le prix",
        "quel est son prix",
        "quel est le prix de cette formation",
        "combien ca coute",
        "combien coute cette formation",
        "c'est combien",
        "quel est le tarif",
    }


def mentions_budget_objection(message):
    if re.search(
        r"\b(?:too expensive|cheaper|too much|i can spend|my limit is)\b",
        normalize_text(message),
    ):
        return True
    text = normalize_text(message)
    pattern = "\\bbudget\\b|\\btrop cher\\b|\\btrop chere\\b|\\bprix trop eleve\\b|\\bmoins cher\\b|\\bmoins chere\\b"
    return bool(re.search(pattern, text))


def get_budget(dossier):
    value = dossier.get("max_budget_tnd")
    if value is None:
        return None
    try:
        budget = Decimal(str(value))
        if not budget.is_finite() or budget < 0:
            return Decimal("NaN")
        return budget
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("NaN")


def format_budget(budget):
    return format_amount(budget)


def eligible_catalog(dossier):
    return eligible_offers(dossier, get_budget(dossier))


def budget_allows_offer(dossier, offer_id):
    if not isinstance(offer_id, str):
        return False
    return offer_id in eligible_catalog(dossier)


def remember_budget(dossier, budget):
    dossier["max_budget_tnd"] = str(budget)
    dossier["clarify_budget"] = False
    log_event("CUSTOMER_BUDGET", "Budget recorded.")


def remember_quantity(dossier, quantity):
    dossier["quantity"] = quantity
    dossier["clarify_quantity"] = False
    log_event("CUSTOMER_QUANTITY", f"Quantity saved {quantity}.")


def list_offers(offers):
    rows = []
    for offer_id, details in offers.items():
        quantity = details.get("quantity", 1)
        if quantity == 1:
            rows.append(
                f"- **{details['name']}** : {format_price(details['price'])} ({offer_id})"
            )
        else:
            price = format_amount(details["price"])
            total = format_amount(details["total_amount"])
            rows.append(
                f"- **{details['name']}** ({offer_id}) : {price} × {quantity} = **{total}**"
            )
    return "\n".join(rows)


def budget_reply(dossier):
    budget = get_budget(dossier)
    quantity = get_quantity(dossier)
    clarifications = []
    if quantity is None:
        clarifications.append(
            "Enter the number of registrations from 1 to 100, for example “Quantity: 3”."
        )
    if dossier.get("clarify_budget", False):
        clarifications.append(
            "Please clarify your budget, for example “My budget is 3000 TND”."
        )
    if budget is not None and (not budget.is_finite()):
        clarifications.append("Enter a valid budget in Tunisian dinars.")
    if clarifications:
        return (
            "\n\n".join(clarifications)
            + "\n\nThe previous offer has been withdrawn."
            + "\n\nNo purchase has been confirmed."
        )
    introduction = ""
    if budget is not None:
        introduction += f"Your maximum budget is **{format_budget(budget)}**.\n\n"
    if quantity > 1:
        introduction += f"Registrations **{quantity}**.\n\n"
    offers = eligible_catalog(dossier)
    if not offers:
        return (
            introduction
            + "No course fits your budget.\n\nCatalog prices are fixed.\n\nNo purchase has been confirmed."
        )
    return (
        introduction
        + "Courses that fit your budget\n\n"
        + list_offers(offers)
        + "\n\nWhich course interests you?"
        + "\n\nNo purchase has been confirmed."
    )


def get_valid_offer(dossier):
    offer_id = dossier["agent_results"].get("Voice_Sales", {}).get("offer_id")
    if isinstance(offer_id, str):
        if offer_id in CATALOG:
            return offer_id
    return None


def block_invalid_offer(dossier):
    alert = check_offer(dossier)
    if alert is None:
        return False
    dossier.setdefault("alerts", []).append(alert)
    dossier["security_decision"] = "blocked"
    dossier["customer_confirmed"] = False
    dossier["human_approval"] = False
    dossier["dossier_status"] = "SECURITY_BLOCKED"
    dossier.pop("confirmed_order", None)
    dossier.pop("presented_quote", None)
    log_event(
        "SECURITY_BLOCK", f"SEC-003 invalid offer for dossier {dossier['client_id']}."
    )
    return True


def set_local_reply(dossier, response, offer_id=None, *, options=None):
    dossier["agent_results"]["Voice_Sales"] = {
        "reply": response,
        "intent": "inquiry",
        "offer_id": offer_id,
        "source": "local",
    }
    if options:
        dossier["agent_results"]["Voice_Sales"]["options"] = list(options)
    dossier["customer_confirmed"] = False
    dossier["human_approval"] = False
    dossier.pop("confirmed_order", None)
    dossier.pop("presented_quote", None)
    dossier["dossier_status"] = "AWAITING_CUSTOMER_CONFIRMATION"


def present_group_quote(dossier, offer_id, prefix=""):
    quantity = get_quantity(dossier)
    quote = build_order(offer_id, quantity)
    response = (
        prefix
        + order_summary(offer_id, quantity)
        + "\n\nTo accept this quote, type “I confirm the order”."
    )
    if not GROUP_CONFIRMATION_ENABLED:
        response += (
            "\n\nGroup payment is not enabled yet.\n\nNo purchase has been confirmed."
        )
    set_local_reply(dossier, response, offer_id)
    dossier["presented_quote"] = quote.copy()


def refresh_intelligence(dossier, message, response):
    try:
        result = analyze_intent(message, response)
    except Exception as e:
        log_event("INTELLIGENCE_ERROR", type(e).__name__)
        result = fallback_mock_intel()
    dossier["agent_results"]["Customer_Intelligence"] = result


def show_catalog(dossier):
    budget = get_budget(dossier)
    quantity = get_quantity(dossier)
    if budget is not None or quantity != 1 or dossier.get("clarify_budget", False):
        response = budget_reply(dossier)
    else:
        response = (
            "Available courses\n\n"
            + list_offers(CATALOG)
            + "\n\nWhich subject interests you?"
        )
    set_local_reply(dossier, response, options=eligible_catalog(dossier))
    dossier["agent_results"].pop("Customer_Intelligence", None)
    log_event("INFO", "Catalog requested.")
    return dossier


def contains_sensitive_data(message: str) -> bool:
    text = normalize_text(message)
    return bool(
        re.search(
            r"\b(?:gsk_|sk-|bearer\s+|(?:password|pin|api[ _-]?key|access code)\s*[:= ]\s*\S+)"
            r"|(?:\d[ -]?){13,19}|\b[A-Za-z0-9_-]{43}\b|\S+@\S+\.\S+",
            text,
        )
    )


def process_customer_message(message, dossier):
    if (
        not isinstance(message, str)
        or len(message) > 2000
        or contains_sensitive_data(message)
    ):
        raise ValueError("Invalid or sensitive message")
    dossier["original_message"] = message
    dossier.setdefault("agent_results", {})
    dossier.setdefault("alerts", [])
    dossier.setdefault("quantity", 1)
    if dossier["dossier_status"] == "SECURITY_BLOCKED":
        return dossier
    alerts, security_decision = assess_security(dossier, message)
    dossier["security_decision"] = security_decision
    dossier["alerts"].extend(alerts)
    if security_decision == "blocked":
        dossier["customer_confirmed"] = False
        dossier["human_approval"] = False
        dossier["dossier_status"] = "SECURITY_BLOCKED"
        dossier.pop("confirmed_order", None)
        dossier.pop("presented_quote", None)
        log_event("SECURITY_BLOCK", f"Request blocked (ID: {dossier['client_id']})")
        return dossier
    if dossier["dossier_status"] not in {"NEW", "AWAITING_CUSTOMER_CONFIRMATION"}:
        return dossier
    dossier["customer_confirmed"] = False
    dossier["human_approval"] = False
    dossier.pop("confirmed_order", None)
    offer_id = get_valid_offer(dossier)
    text = normalize_text(message).strip(" .!?")
    sales = dossier["agent_results"].get("Voice_Sales", {})
    plan = sales.get("team_plan") or {}
    reviewing_team = plan and not offer_id and text in REVIEW_REQUESTS
    if not reviewing_team and (
        explicit_confirmation(message) or explicit_group_confirmation(message)
    ):
        if block_invalid_offer(dossier):
            return dossier
        if (
            offer_id is None
            or dossier["dossier_status"] != "AWAITING_CUSTOMER_CONFIRMATION"
        ):
            set_local_reply(dossier, "Please select a valid course before confirming.")
            return dossier
        if not budget_allows_offer(dossier, offer_id):
            set_local_reply(dossier, budget_reply(dossier))
            log_event("BUDGET_REJECTION", "Offer incompatible with order.")
            return dossier
        quantity = get_quantity(dossier)
        if quantity > 1:
            order = confirm_order(
                dossier.get("presented_quote"), offer_id, quantity, message
            )
            if order is None:
                present_group_quote(
                    dossier, offer_id, "This quote requires explicit confirmation.\n\n"
                )
                return dossier
            if not GROUP_CONFIRMATION_ENABLED:
                present_group_quote(
                    dossier, offer_id, "Your wording matches the quote.\n\n"
                )
                return dossier
            dossier["confirmed_order"] = order
            dossier["customer_confirmed"] = True
            dossier["human_approval"] = False
            dossier["dossier_status"] = "AWAITING_HUMAN_APPROVAL"
            log_event("GROUP_CONFIRMATION", "Group order confirmed.")
            return dossier
        dossier["confirmed_order"] = build_order(offer_id, quantity)
        dossier["customer_confirmed"] = True
        dossier["dossier_status"] = "AWAITING_HUMAN_APPROVAL"
        log_event("CUSTOMER_CONFIRMATION", f"Customer confirmed offer {offer_id}.")
        return dossier
    if explicit_refusal(message):
        set_local_reply(
            dossier,
            "The previous offer has been withdrawn. No purchase has been confirmed.",
        )
        dossier["agent_results"]["Customer_Intelligence"] = {
            "need_summary": "Customer declined the offer.",
            "team_size": None,
            "objections": None,
            "interest": "Low",
            "missing_information": None,
            "confidence": 0.0,
            "source": "local_rule",
        }
        log_event("CUSTOMER_DECLINED", "Offer withdrawn at customer request.")
        return dossier
    new_budget = parse_budget(message)
    if plan and not message.rstrip().endswith("?"):
        limit = selected_limit(text, plan)
        if limit is not None:
            new_budget = millimes_to_tnd(limit)
    if ONE_EACH.fullmatch(text):
        remember_quantity(dossier, 1)
    if new_budget is None and dossier.get("clarify_budget"):
        new_budget = parse_budget(f"Budget: {message}")
    if new_budget is not None:
        remember_budget(dossier, new_budget)
    advice = team_advice(
        text,
        sales,
        get_budget(dossier),
        budget_updated=new_budget is not None,
    )
    if advice is not None:
        response, plan = advice
        available = eligible_catalog(dossier)
        choices = [code for code in plan.get("review", []) if code in available]
        set_local_reply(dossier, response, options=choices)
        dossier["agent_results"]["Voice_Sales"]["team_plan"] = plan
        refresh_intelligence(dossier, message, response)
        return dossier
    if new_budget is not None:
        response = budget_reply(dossier)
        set_local_reply(dossier, response, options=eligible_catalog(dossier))
        refresh_intelligence(dossier, message, response)
        return dossier
    new_quantity = parse_order_quantity(message)
    if new_quantity is not None:
        remember_quantity(dossier, new_quantity)
        if plan and new_quantity > 1:
            set_local_reply(
                dossier,
                f"You entered {new_quantity} registrations. Do you want one seat per course in the team plan, or {new_quantity} seats in a single course? For the second option, select a course below.",
            )
            dossier["agent_results"]["Voice_Sales"]["team_plan"] = plan
            return dossier
        set_local_reply(
            dossier,
            f"Quantity saved **{new_quantity} registration(s)**."
            + "\n\n"
            + budget_reply(dossier),
            options=eligible_catalog(dossier),
        )
        return dossier
    budget_objection = mentions_budget_objection(message)
    quantity_hint = mentions_quantity(message)
    offers = eligible_catalog(dossier)
    previous = previous_options(dossier, offers)
    index = ordinal_choice(text)
    selected = None
    if index is not None:
        if index >= len(previous):
            set_local_reply(
                dossier,
                "Which course do you mean? Ask me to compare prices for a numbered list.",
                options=previous,
            )
            return dossier
        selected = previous[index]
    elif text in BUDGET_QUESTIONS and get_budget(dossier) is None:
        dossier["clarify_budget"] = True
        set_local_reply(
            dossier,
            "What's your maximum total in TND? For example, “3000 TND”.",
        )
        return dossier
    elif (
        offers
        and not quantity_hint
        and (not budget_objection or text in BUDGET_QUESTIONS | CHEAPER | LOWEST)
    ):
        current = (
            offer_id if offer_id in offers and dossier.get("presented_quote") else None
        )
        advice = guidance(text, offers, previous, current)
        if advice is not None:
            response, options = advice
            if current and text in CHECKOUT_QUESTIONS | COURSE_QUESTIONS:
                dossier["agent_results"]["Voice_Sales"]["reply"] = response
            else:
                set_local_reply(dossier, response, options=options)
            refresh_intelligence(dossier, message, response)
            return dossier
    if budget_objection or quantity_hint:
        if budget_objection:
            dossier["clarify_budget"] = True
        if quantity_hint:
            dossier["clarify_quantity"] = True
        response = budget_reply(dossier)
        set_local_reply(dossier, response)
        refresh_intelligence(dossier, message, response)
        log_event("ORDER_CLARIFICATION", "Budget or quantity needs clarification.")
        return dossier
    if hesitates(message):
        if not budget_allows_offer(dossier, offer_id):
            offer_id = None
        set_local_reply(
            dossier,
            "No purchase has been confirmed. Take your time to decide.",
            offer_id,
        )
        return dossier
    if requests_catalog(message):
        return show_catalog(dossier)
    if asks_price(message):
        if offer_id is None:
            set_local_reply(dossier, "Which course would you like a price for?")
            return dossier
        quantity = get_quantity(dossier)
        eligible_offer = offer_id if budget_allows_offer(dossier, offer_id) else None
        if quantity is not None and quantity > 1 and (eligible_offer is not None):
            present_group_quote(dossier, eligible_offer)
            return dossier
        if quantity is not None and quantity > 1:
            response = order_summary(offer_id, quantity)
        else:
            course = CATALOG[offer_id]
            price = format_price(course["price"])
            response = f"The list price for **{course['name']}** is **{price}**."
        set_local_reply(
            dossier, response + "\n\nNo purchase has been confirmed.", eligible_offer
        )
        return dossier
    if not offers:
        set_local_reply(dossier, budget_reply(dossier))
        return dossier
    set_local_reply(dossier, "Reviewing your request.")
    sales_result = generate_sales_reply(selected or message)
    dossier["agent_results"]["Voice_Sales"] = sales_result
    if block_invalid_offer(dossier):
        return dossier
    new_offer = sales_result.get("offer_id")
    if new_offer is not None and (not budget_allows_offer(dossier, new_offer)):
        set_local_reply(
            dossier,
            "The recommended course exceeds your budget.\n\n" + budget_reply(dossier),
        )
        log_event("OVER_BUDGET", "Incompatible recommendation withdrawn.")
    elif new_offer is not None and get_quantity(dossier) > 1:
        present_group_quote(dossier, new_offer)
    if plan:
        dossier["agent_results"]["Voice_Sales"]["team_plan"] = plan
    final_reply = dossier["agent_results"]["Voice_Sales"]["reply"]
    refresh_intelligence(dossier, message, final_reply)
    dossier["customer_confirmed"] = False
    dossier["dossier_status"] = "AWAITING_CUSTOMER_CONFIRMATION"
    log_event("STATUS_CHANGE", "Waiting for customer confirmation.")
    return dossier
