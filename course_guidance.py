"""Conversational guidance using the current dossier's eligible catalog."""

import re

from agents.sales_agent import KEYWORDS
from database import CATALOG
from order import format_amount

GOALS = {
    "FORM-IA-PRO": "building AI agents and automating tasks",
    "FORM-LLM": "working with language models and chatbots",
    "FORM-ML": "building predictive models from data",
    "FORM-DL": "exploring neural networks and computer vision",
    "FORM-CYBER": "learning cybersecurity and defense",
}

ORDINALS = ("first", "second", "third", "fourth", "fifth")


def previous_options(dossier, offers):
    """Keep positions stable. Discard stale or malformed lists as a whole."""
    options = dossier["agent_results"].get("Voice_Sales", {}).get("options")
    if not isinstance(options, list) or len(options) > len(offers):
        return []
    if not all(isinstance(code, str) and code in offers for code in options):
        return []
    return options if len(set(options)) == len(options) else []


def named_courses(text):
    text = text.replace("generative ai", "language models")
    matches = []
    for pattern, code in KEYWORDS:
        match = re.search(pattern, text)
        if match and code in CATALOG:
            matches.append((match.start(), code))
    return list(dict.fromkeys(code for _, code in sorted(matches)))


def compare_options(offers, options, heading):
    lines = [heading]
    for index, code in enumerate(options, 1):
        course = offers[code]
        total = format_amount(course["total_amount"])
        lines.append(
            f"{index}. **{course['name']}** · {total} for {GOALS.get(code, 'this course')}."
        )
    if len(options) == 2:
        first, second = sorted(options, key=lambda code: offers[code]["total_amount"])
        difference = offers[second]["total_amount"] - offers[first]["total_amount"]
        if difference:
            lines.append(
                f"**{offers[first]['name']}** costs {format_amount(difference)} less."
            )
    lines.append("Pick a course for a quote, or say “the first one”.")
    return "\n\n".join(lines), options


def ordinal_choice(text):
    match = re.fullmatch(
        r"(?:(?:show me|i want|i choose|i prefer|what about|quote) )?(?:the )?"
        r"(first|second|third|fourth|fifth)(?: one| course| option)?",
        text,
    )
    return ORDINALS.index(match[1]) if match else None


CHECKOUT_QUESTIONS = {"what happens next", "how does checkout work", "how do i pay"}
COURSE_QUESTIONS = {
    "tell me more",
    "what is it about",
    "why this course",
    "is it right for me",
}
BUDGET_QUESTIONS = {"what fits my budget", "what can i afford"}
CHEAPER = {
    "anything cheaper",
    "is there anything cheaper",
    "something cheaper",
    "too expensive",
    "that's too expensive",
    "that is too expensive",
    "it's too expensive",
    "i can't afford it",
    "show cheaper options",
}
LOWEST = {
    "which one is cheaper",
    "which is cheaper",
    "which is cheapest",
    "which one is the cheapest",
    "cheapest",
    "the cheapest one",
    "what's the cheapest",
    "cheapest course",
}


def guidance(text, offers, previous, current):
    """Return a reply and its displayed course IDs. Suggestions never authorize an order."""
    if text in {
        "hi",
        "hello",
        "hey",
        "help",
        "help me choose",
        "which course should i choose",
        "what do you recommend",
    }:
        return (
            "What would you like to do? I can match a goal like **building a chatbot**, "
            "**predicting trends** or **working with images** to a course. "
            "You can also tell me a total budget, such as “I can spend 3000 TND”.",
            [],
        )
    if text in CHECKOUT_QUESTIONS:
        return (
            "Review a course quote and confirm it if you're ready. A supervisor then reviews the order "
            "and separately runs the payment simulation. Group quotes are previews only.",
            previous,
        )
    if text in COURSE_QUESTIONS:
        if current:
            return (
                f"**{offers[current]['name']}** is the closest match for {GOALS.get(current, 'that topic')}. "
                "Tell me what you want to build, or ask for a price comparison.",
                [],
            )
        return (
            "Which course do you mean? Pick one below or tell me the subject.",
            previous,
        )
    if re.search(
        r"\b(?:prerequisites?|certificate|certification|schedule|duration|how long|start date|syllabus)\b",
        text,
    ):
        return (
            "The catalog lists course names and prices. I don't have verified dates, prerequisites, "
            "certification or syllabus details. Please check with the training provider before confirming.",
            previous,
        )
    by_cost = sorted(offers, key=lambda code: offers[code]["total_amount"])
    quantity = offers[by_cost[0]]["quantity"]
    scope = (
        "one registration" if quantity == 1 else f"{quantity} registrations in total"
    )
    if text in CHEAPER:
        if current:
            by_cost = [
                code
                for code in by_cost
                if offers[code]["total_amount"] < offers[current]["total_amount"]
            ]
            if not by_cost:
                return (
                    "That was the lowest eligible price. Tell me your total limit and I'll check the catalog again.",
                    [],
                )
        return compare_options(
            offers,
            by_cost,
            f"Lower-priced choices for {scope}, starting with the lowest total.",
        )
    if text in LOWEST:
        best = min(previous or by_cost, key=lambda code: offers[code]["total_amount"])
        return compare_options(
            offers,
            previous or [best],
            f"**{offers[best]['name']}** has the lowest price for {scope}.",
        )
    named = named_courses(text)
    if (
        len(named) >= 2
        or text in BUDGET_QUESTIONS
        or text
        in {
            "compare prices",
            "compare courses",
            "compare them",
            "compare alternatives",
            "help me compare",
        }
    ):
        options = by_cost
        if len(named) >= 2:
            options = [code for code in named if code in offers]
            if len(options) < len(named):
                if not options:
                    return (
                        "Those courses exceed your total budget. Ask “What fits my budget?” to see eligible courses.",
                        [],
                    )
                return compare_options(
                    offers,
                    options,
                    f"Only these requested courses fit your budget for {scope}.",
                )
        elif text == "compare them" and previous:
            options = previous
        return compare_options(offers, options, f"Here are the totals for {scope}.")
    return None
