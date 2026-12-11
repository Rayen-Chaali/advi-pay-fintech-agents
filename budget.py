
# budget.py

import re

from decimal import Decimal

from database import CATALOGUE_FICTIF
from agents.security_agent import normaliser_texte


# ============================================================
# 1. EXTRACTION DETERMINISTE DU BUDGET
# ============================================================

def extraire_budget(message):

    texte = normaliser_texte(message)

    motif = (
        r"(?:mon )?budget"
        r"(?: maximum|maximal)?"
        r"(?: est)?"
        r"(?: limite a| de| a)?"
        r"\s*:?\s*"
        r"(\d{1,9}|\d{1,3}(?: \d{3}){1,2})"
        r"(,\d{1,3})?"
        r"\s*(?:tnd|dt|dinars?)"
        r"[.!]?"
    )

    resultat = re.fullmatch(motif, texte)

    if resultat is None:
        return None

    partie_entiere = resultat.group(1).replace(" ", "")
    partie_decimale = resultat.group(2) or ""

    montant = (
        partie_entiere + partie_decimale
    ).replace(",", ".")

    return Decimal(montant)


# ============================================================
# 2. FILTRAGE DU CATALOGUE
# ============================================================

def filtrer_offres_par_budget(budget):

    if not isinstance(budget, Decimal):
        return {}

    if not budget.is_finite() or budget < 0:
        return {}

    offres_compatibles = {}

    for offre_id, details in CATALOGUE_FICTIF.items():

        prix = Decimal(str(details["prix"]))

        if prix <= budget:

            offres_compatibles[offre_id] = details.copy()

    return offres_compatibles


# ============================================================
# 3. VERIFICATION D'UNE OFFRE
# ============================================================

def offre_respecte_budget(offre_id, budget):

    if not isinstance(offre_id, str):
        return False

    if offre_id not in CATALOGUE_FICTIF:
        return False

    offres = filtrer_offres_par_budget(budget)

    return offre_id in offres
