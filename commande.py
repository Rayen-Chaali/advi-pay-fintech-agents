
# commande.py

import re
from decimal import Decimal

from database import CATALOGUE_FICTIF
from agents.security_agent import normaliser_texte
from quantity import (
    quantite_valide,
    extraire_quantite,
    calculer_montant_total,
    filtrer_offres_par_budget_total
)


def obtenir_quantite(dossier):

    quantite = dossier.get("quantite", 1)

    if dossier.get("quantite_a_clarifier", False):
        return None

    if not quantite_valide(quantite):
        return None

    return quantite


def extraire_quantite_commandee(message):

    texte = normaliser_texte(message).strip(" .!")

    # Une taille d'équipe ne constitue pas une commande.
    motif = (
        r"(?:quantite\s*:?\s*\d{1,3}"
        r"|(?:je souhaite\s+)?\d{1,3}\s+inscriptions?)"
    )

    if not re.fullmatch(motif, texte):
        return None

    return extraire_quantite(message)


def contient_indication_quantite(message):

    texte = normaliser_texte(message)

    motif = (
        r"\bquantite\b"
        r"|\binscriptions?\b"
        r"|\b\d+\s*(?:personnes?|participants?)\b"
        r"|\bnous sommes\s+\d+"
        r"|\bequipe de\s+\d+"
    )

    return bool(re.search(motif, texte))


def offres_compatibles(dossier, budget):

    quantite = obtenir_quantite(dossier)

    if quantite is None:
        return {}

    if dossier.get("budget_a_clarifier", False):
        return {}

    if budget is not None:

        return filtrer_offres_par_budget_total(
            budget,
            quantite
        )

    return {
        offre_id: {
            **details,
            "quantite": quantite,
            "montant_total": calculer_montant_total(
                offre_id, quantite
            )
        }
        for offre_id, details in CATALOGUE_FICTIF.items()
    }


def formater_montant(montant):

    valeur = Decimal(str(montant))

    return (
        f"{valeur:,.3f}"
        .replace(",", " ")
        .replace(".", ",")
        + " TND"
    )


def construire_commande(offre_id, quantite):

    total = calculer_montant_total(
        offre_id,
        quantite
    )

    prix_unitaire = Decimal(
        str(CATALOGUE_FICTIF[offre_id]["prix"])
    )

    return {
        "offre_id": offre_id,
        "quantite": quantite,
        "prix_unitaire_tnd": str(prix_unitaire),
        "montant_total_tnd": str(total),
        "devise": "TND"
    }


def recapitulatif_commande(offre_id, quantite):

    commande = construire_commande(
        offre_id, quantite
    )

    nom = CATALOGUE_FICTIF[offre_id]["nom"]

    prix = formater_montant(
        commande["prix_unitaire_tnd"]
    )

    total = formater_montant(
        commande["montant_total_tnd"]
    )

    return (
        f"**Formation :** {nom}\n\n"
        f"**Référence :** {offre_id}\n\n"
        f"**Prix unitaire :** {prix}\n\n"
        f"**Nombre d'inscriptions :** {quantite}\n\n"
        f"**Montant total :** {total}"
    )
