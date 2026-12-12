"""Advisory team training scenarios, separate from checkout quantities."""

import re

from course_guidance import named_courses
from database import CATALOG
from money import format_millimes, tnd_to_millimes
from quantity import valid_quantity

# Suggested project responsibilities, not claims about course syllabi.
ROLES = {
    "FORM-LLM": ("Language models", "prototype the assistant and test answer quality"),
    "FORM-IA-PRO": (
        "Automation",
        "connect the assistant to workflows with human checkpoints",
    ),
    "FORM-CYBER": ("Security", "review data access and protect customer information"),
    "FORM-ML": ("Data and evaluation", "measure model performance against a baseline"),
    "FORM-DL": (
        "Computer vision",
        "prototype image or document processing if the product needs it",
    ),
}
SIZE = re.compile(
    r"\b(?:team of |group of |we are |we're )?(\d{1,3})"
    r"(?:\s*(?:to|or|[-–])\s*(\d{1,3}))?"
    r"(?:\s*[- ]?\s*(?:people|persons?|members?|employees?|developers?|founders?|learners?|person team))?\b"
)


def team_size(text):
    words = (
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
    )
    text = re.sub(
        r"\b(" + "|".join(words) + r")\b", lambda m: str(words.index(m[0]) + 1), text
    )
    for match in SIZE.finditer(text):
        if match[0].isdigit() or re.match(
            r"\s*(?:tnd|dt|dinars?)\b", text[match.end() :]
        ):
            continue
        low = int(match[1])
        high = int(match[2] or match[1])
        if valid_quantity(low) and valid_quantity(high) and low <= high:
            return low, high
    return None


REVIEW_REQUESTS = {
    "review team plan",
    "i accept your offer",
    "i accept the offer",
    "i accept",
    "i accept the plan",
    "i accept your plan",
    "let's proceed",
}
AMOUNT = r"(\d{1,3}(?:[ ,]\d{3})+|\d{1,9})(?:\.(\d{1,3}))?"
TARGET = re.compile(
    r"\b(?:budget(?: of| is|:)?|can spend)\s*" + AMOUNT + r"\s*(?:dt|tnd|dinars?)\b"
)
STRETCH = re.compile(
    r"\b(?:extend|stretch|increase|raise)(?: it| our budget| the budget)? (?:up )?to "
    + AMOUNT
    + r"(?![\d.,]\d)(?:\s*(?:dt|tnd|dinars?)\b|(?=\s+(?:if|when)\b|[).,]|$))"
)


def amount_millimes(match):
    whole = match[1].replace(",", "").replace(" ", "")
    return tnd_to_millimes(whole + "." + (match[2] or "0"))


LIMIT_CHOICE = re.compile(
    r"(?:(?:let's|lets|we'll|i'll) )?(?:go all in with|go with|use|choose|take|set)(?: the| our)? "
    + AMOUNT
    + r"(?:\s*(?:dt|tnd|dinars?))?(?: limit| budget)?"
)
ONE_EACH = re.compile(
    r"(?:one|1)(?: registration| seat| place)? (?:per|for each|in each) course"
)


def selected_limit(text, plan):
    """Only an explicit choice of a previously discussed amount updates the limit."""
    if text in {
        "use the extended budget",
        "use the higher limit",
        "use the full budget",
    }:
        return plan.get("ceiling")
    match = LIMIT_CHOICE.fullmatch(text)
    if match:
        value = amount_millimes(match)
        if value in (plan.get("target"), plan.get("ceiling")):
            return value
    return None


def estimate(codes, size, target, ceiling):
    prices = [tnd_to_millimes(CATALOG[code]["price"]) for code in codes]
    lines = ["**Training estimate** · One seat per person at catalog prices"]
    for count in dict.fromkeys(size):
        costs = prices[:count] + [prices[0]] * max(0, count - len(prices))
        cost = sum(costs)
        row = f"- {count} people · **{format_millimes(cost)}**"
        if target is not None:
            gap = target - cost
            row += f" · {format_millimes(abs(gap))} " + (
                "left in your budget" if gap >= 0 else "over budget"
            )
        lines.append(row)
        if target is None or cost <= target:
            continue
        if ceiling is not None:
            margin = ceiling - cost
            lines.append(
                f"With the optional **{format_millimes(ceiling)}** limit, this is {format_millimes(abs(margin))} "
                + ("under the limit." if margin >= 0 else "over the limit.")
            )
        minimum = count * min(prices)
        if minimum > target:
            lines.append(
                f"Even {count} seats on the least expensive course would cost {format_millimes(minimum)}."
            )
        subtotal = 0
        first = []
        for index, price in enumerate(costs):
            if subtotal + price <= target:
                subtotal += price
                code = codes[index] if index < len(codes) else codes[0]
                first.append(str(CATALOG[code]["name"]))
        if first:
            lines.append(
                f"To stay within **{format_millimes(target)}**, start with {len(first)} seats for **{format_millimes(subtotal)}** · "
                + ", ".join(first)
                + ". Defer the remaining seats."
            )
    return lines


def team_advice(text, sales, budget, *, budget_updated=False):
    """Recognize planning questions and follow-ups after security and refusal checks."""
    previous = sales.get("team_plan")
    if not isinstance(previous, dict):
        previous = {}
    one_each = bool(ONE_EACH.fullmatch(text))
    reviewing = (
        one_each or bool(previous) and (text in REVIEW_REQUESTS or budget_updated)
    )
    target_match = TARGET.search(text)
    stretch_match = STRETCH.search(text)
    size = team_size(text)
    learning = re.search(
        r"\b(?:learn\w*|skills?|courses?|training|study|recommend\w*|speciali[sz]e)\b",
        text,
    )
    group = size or re.search(
        r"\b(?:team|startup|company|employees|cofounders|staff)\b", text
    )
    new_topics = named_courses(text)
    video = bool(
        re.search(
            r"\b(?:video generation|generate videos?|text.to.video|generative video)\b",
            text,
        )
    )
    custom = bool(
        re.search(r"\b(?:custom|independent|adapt|fine.tun\w*)\b", text)
        and "model" in text
    )
    refining = bool(
        previous
        and (
            video
            or custom
            or (
                new_topics
                and re.search(
                    r"\b(?:building|build|our product|focus on|working on|need|interested in)\b",
                    text,
                )
            )
        )
    )
    followup = previous and (
        budget_updated
        or reviewing
        or target_match
        or stretch_match
        or refining
        or text
        in {
            "how much",
            "how much does it cost",
            "how much would that cost",
            "what's the total",
            "what would it cost",
            "show team costs",
            "price",
            "total cost",
            "cost",
            "show team plan",
            "what should we learn first",
            "what should we prioritize",
        }
        or re.fullmatch(
            r"(?:what about |what if |for )?(?:we are |we're )?\d{1,3}(?: people| members)?",
            text,
        )
    )
    if not (one_each or group and learning or followup or previous and size):
        return None
    if not one_each and re.search(
        r"\b(?:seats?|registrations?|quantity|enroll|buy|order(?!\s+to\b))\b", text
    ):
        return None
    if previous and size and not new_topics:
        followup = True
    if followup and not size:
        number = re.fullmatch(r"(?:what about |what if |for )?(\d{1,3})", text)
        if number and not budget_updated:
            size = (int(number[1]), int(number[1]))
        else:
            size = previous.get("size")
    plan = dict(previous) if followup else {}
    if one_each:
        count = len(previous.get("review") or CATALOG)
        size = (count, count)
    if budget_updated or "target" not in plan:
        plan["target"] = (
            tnd_to_millimes(budget)
            if budget is not None and budget.is_finite()
            else None
        )
    if target_match:
        plan["target"] = amount_millimes(target_match)
    if budget_updated or target_match:
        plan.pop("ceiling", None)
    if stretch_match:
        plan["ceiling"] = amount_millimes(stretch_match)
    plan["video"] = video or bool(plan.get("video"))
    plan["custom"] = custom or bool(plan.get("custom"))
    previous_topics = plan.get("topics", [])
    if not isinstance(previous_topics, list):
        previous_topics = []
    topics = [
        code for code in previous_topics if isinstance(code, str) and code in ROLES
    ]
    if plan["custom"]:
        new_topics = ["FORM-ML", *new_topics]
    if plan["video"]:
        new_topics.append("FORM-DL")
    plan["topics"] = list(dict.fromkeys([*new_topics, *topics]))
    if (
        not isinstance(size, (list, tuple))
        or len(size) != 2
        or not all(valid_quantity(n) for n in size)
        or size[0] > size[1]
    ):
        return (
            "How many people are on the team? A range like 5 to 6 people is fine.",
            plan,
        )
    plan["size"] = list(size)
    codes = [
        code for code in dict.fromkeys([*plan["topics"], *ROLES]) if code in CATALOG
    ]
    if plan["custom"] and "FORM-IA-PRO" in codes:
        codes.remove("FORM-IA-PRO")
        codes.append("FORM-IA-PRO")
    low, high = size
    label = str(low) if low == high else f"{low}–{high}"
    lines = []
    costs_only = followup and (
        budget_updated or re.search(r"\b(?:costs?|total|price|much)\b", text)
    )
    if reviewing:
        if one_each:
            lines.append(
                f"**One registration per course** · {high} separate course seats."
            )
        if budget_updated and plan["target"] is not None:
            lines.append(
                f"Your active budget is **{format_millimes(plan['target'])}**."
            )
        lines.append(
            "**Team plan review** · You’re reviewing the training mix. No order has been placed."
        )
        for code in codes[:high]:
            lines.append(
                f"- {CATALOG[code]['name']} · {format_millimes(tnd_to_millimes(CATALOG[code]['price']))} per seat"
            )
    elif not costs_only:
        if plan["custom"]:
            lines.append(
                "For client-specific models, start with a baseline and an evaluation set for each client. Pair the vision and chatbot specialists with the person measuring quality. Keep client data isolated. Automation can come later."
            )
        else:
            lines.append(
                f"For **{label} people**, split the work by responsibility and test one shared prototype."
            )
        for i, code in enumerate(codes[:high], 1):
            role, task = ROLES[code]
            lines.append(f"{i}. **{role}** · {CATALOG[code]['name']} — {task}.")
        if plan["video"]:
            lines.append(
                "**Video generation** needs additional training. Deep Learning & Vision is relevant to image recognition, but the catalog lists no dedicated video generation course."
            )
    if high > len(codes):
        lines.append(
            f"For {high} people, add {high - len(codes)} more to {CATALOG[codes[0]]['name']} for independent testing."
        )
    lines.extend(estimate(codes, size, plan.get("target"), plan.get("ceiling")))
    if reviewing:
        plan["review"] = codes[:high]
        lines.append(
            "Team checkout is preview-only. Choose a course to review its separate quote. Each purchase requires explicit confirmation and supervisor approval."
        )
    else:
        plan.pop("review", None)
        if refining or plan["custom"] or plan["video"]:
            lines.append(
                "Would you like to review the team plan or compare individual course prices?"
            )
        elif costs_only:
            lines.append("Say “Show team plan” to review the assignments.")
        else:
            lines.append("What is your team building first?")
    return "\n\n".join(lines), plan
