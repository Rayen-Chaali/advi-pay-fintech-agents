
# quantity.py

import re

from decimal import Decimal

from database import CATALOGUE_FICTIF
from agents.security_agent import normaliser_texte


# ============================================================
# 1. CONFIGURATION
# ============================================================

QUANTITE_MIN = 1
QUANTITE_MAX = 100


# ============================================================
# 2. VALIDATION DE LA QUANTITE
# ============================================================

def quantite_valide(quantite):

    return (
        type(quantite) is int
        and QUANTITE_MIN <= quantite <= QUANTITE_MAX
    )


# ============================================================
# 3. EXTRACTION DETERMINISTE
# ============================================================

def extraire_quantite(message):

    texte = normaliser_texte(message).strip(" .!")

    motifs = [
        r"quantite\s*:?\s*(\d{1,3})",

        r"(\d{1,3})\s+"
        r"(?:participants?|personnes?|inscriptions?)",

        r"pour\s+(\d{1,3})\s+"
        r"(?:participants?|personnes?)",

        r"je souhaite\s+(\d{1,3})\s+inscriptions?",

        r"nous sommes\s+(\d{1,3})",

        r"pour une equipe de\s+(\d{1,3})\s+personnes?"
    ]

    for motif in motifs:

        resultat = re.fullmatch(motif, texte)

        if resultat:

            quantite = int(resultat.group(1))

            if quantite_valide(quantite):
                return quantite

            return None

    return None


# ============================================================
# 4. CALCUL DU MONTANT TOTAL
# ============================================================

def calculer_montant_total(offre_id, quantite):

    if not quantite_valide(quantite):
        raise ValueError("Quantité invalide.")

    if not isinstance(offre_id, str):
        raise ValueError("Identifiant d'offre invalide.")

    if offre_id not in CATALOGUE_FICTIF:
        raise ValueError("Offre absente du catalogue.")

    prix_unitaire = Decimal(
        str(CATALOGUE_FICTIF[offre_id]["prix"])
    )

    montant_total = prix_unitaire * quantite

    return montant_total


# ============================================================
# 5. FILTRAGE DU CATALOGUE PAR BUDGET TOTAL
# ============================================================

def filtrer_offres_par_budget_total(budget, quantite):

    if not quantite_valide(quantite):
        return {}

    if not isinstance(budget, Decimal):
        return {}

    if not budget.is_finite() or budget < 0:
        return {}

    offres_compatibles = {}

    for offre_id, details in CATALOGUE_FICTIF.items():

        total = calculer_montant_total(
            offre_id,
            quantite
        )

        if total <= budget:

            offres_compatibles[offre_id] = {
                **details,
                "quantite": quantite,
                "montant_total": total
            }

    return offres_compatibles


# ============================================================
# 6. VERIFICATION DU BUDGET TOTAL
# ============================================================

def offre_respecte_budget_total(
    offre_id,
    quantite,
    budget
):

    if not isinstance(offre_id, str):
        return False

    offres = filtrer_offres_par_budget_total(
        budget,
        quantite
    )

    return offre_id in offres
