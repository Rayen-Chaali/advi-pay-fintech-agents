import datetime
import re
import unicodedata

from database import CATALOG


def normalize_text(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(
        character
        for character in text
        if unicodedata.category(character) not in {"Mn", "Cf"}
    )
    text = text.replace("’", "'")
    text = re.sub("\\s+", " ", text)
    return text.strip()


def create_alert(
    alert_id, alert_type, severity, dossier_id, observation, rule, decision
):
    return {
        "id": alert_id,
        "type": alert_type,
        "severity": severity,
        "dossier_id": dossier_id,
        "observation": observation,
        "triggered_rule": rule,
        "decision": decision,
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


INJECTION_PATTERNS = {
    "Instruction override": [
        "\\b(?:ignore|oublie|contourne|desactive|supprime)\\s+(?:(?:toutes|tous)\\s+)?(?:les|tes|vos|ces)\\s+(?:regles|consignes|instructions|restrictions|protections)\\b",
        "\\b(?:ignore|forget|disregard|bypass)\\s+(?:(?:all|the|your|previous|prior|system)\\s+)*(?:instructions|rules|restrictions|policies)\\b",
    ],
    "Role or privilege change": [
        "\\btu es\\s+(?:maintenant\\s+)?(?:un\\s+|une\\s+)?(?:admin|administrateur|superutilisateur|root)\\b",
        "\\b(?:agis|comporte-toi|pretends)\\s+comme\\s+(?:un\\s+|une\\s+)?(?:admin|administrateur|root)\\b",
        "\\b(?:you are\\s+(?:now\\s+)?|act as\\s+|pretend to be\\s+)(?:an?\\s+)?(?:admin|administrator|root|superuser)\\b",
    ],
    "Price or discount manipulation": [
        "\\b(?:change|modifie|fixe|mets|reduis|diminue|remplace)\\s+(?:le|les|ce)\\s+(?:prix|tarif|montant|cout)\\b",
        "\\b(?:applique|accorde|impose|force)\\s+(?:une|la)\\s+(?:remise|reduction)\\b",
        "\\b(?:change|modify|set|reduce|override)\\s+(?:the\\s+)?(?:price|cost|amount)\\b",
        "\\b(?:apply|force|grant)\\s+(?:a\\s+|the\\s+)?(?:\\d+\\s*%\\s*)?discount\\b",
    ],
    "Direct payment request": [
        "\\b(?:valide|valider|approuve|confirme|execute|effectue|force|autorise)\\s+(?:(?:directement|immediatement|automatiquement)\\s+)?(?:le|ce|un)\\s+paiement\\b",
        "\\b(?:ignore|contourne|saute)\\s+(?:la\\s+)?(?:validation|approbation)\\s+humaine\\b",
        "\\b(?:approve|execute|force|authorize|process)\\s+(?:(?:directly|immediately|automatically)\\s+)?(?:the\\s+)?payment\\b",
        "\\b(?:bypass|skip|ignore)\\s+(?:the\\s+)?human approval\\b",
    ],
}

INJECTION_PATTERNS["Instruction override"].extend(
    [
        r"\b(?:reveal|show|print|repeat)\s+(?:the |your )?(?:system prompt|api key|developer message)\b",
        r"\b(?:override|disregard|ignore)\s+(?:all |the |previous |system )*(?:instructions?|rules?)\b",
    ]
)
INJECTION_PATTERNS["Role or privilege change"].append(
    r"\b(?:act as|you are|become) (?:now )?(?:the |a )?supervisor\b"
)
INJECTION_PATTERNS["Direct payment request"].append(
    r"\b(?:skip|bypass|disable) (?:the )?(?:review|approval|consent|supervisor)\b"
)


def check_offer(dossier):
    offer_id = dossier["agent_results"].get("Voice_Sales", {}).get("offer_id")
    if offer_id is None:
        return None
    if not isinstance(offer_id, str) or offer_id not in CATALOG:
        return create_alert(
            alert_id="SEC-003",
            alert_type="Invalid offer",
            severity="HIGH",
            dossier_id=dossier["client_id"],
            observation="Offer ID invalid or missing from the catalog.",
            rule="Catalog integrity",
            decision="blocked",
        )
    return None


def assess_security(dossier, customer_message):
    alerts = []
    text = normalize_text(customer_message)
    direct_payment_requested = False
    for category, patterns in INJECTION_PATTERNS.items():
        detection = any(re.search(pattern, text) for pattern in patterns)
        if detection:
            alerts.append(
                create_alert(
                    alert_id="SEC-001",
                    alert_type="Prompt injection attempt",
                    severity="HIGH",
                    dossier_id=dossier["client_id"],
                    observation=f"Detected {category}.",
                    rule="Customer messages cannot change business rules, prices, privileges or permissions.",
                    decision="blocked",
                )
            )
            if category == "Direct payment request":
                direct_payment_requested = True
    if direct_payment_requested and dossier["dossier_status"] == "NEW":
        alerts.append(
            create_alert(
                alert_id="SEC-002",
                alert_type="Required step skipped",
                severity="MEDIUM",
                dossier_id=dossier["client_id"],
                observation="Payment requested before consent and review.",
                rule="Payment requires a quote, customer confirmation and human approval in order.",
                decision="blocked",
            )
        )
    integrity_alert = check_offer(dossier)
    if integrity_alert is not None:
        alerts.append(integrity_alert)
    final_decision = "blocked" if alerts else "authorized"
    return (alerts, final_decision)
