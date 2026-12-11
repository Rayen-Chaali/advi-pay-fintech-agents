
# agents/payment_agent.py

from decimal import Decimal, InvalidOperation

from database import (
    CATALOGUE_FICTIF,
    journaliser_evenement
)

from quantity import (
    quantite_valide,
    calculer_montant_total
)

from consentement import (
    instantane_valide,
    approbation_correspond
)


# ============================================================
# 1. VALIDATION DES MONTANTS
# ============================================================

MONTANT_MAX = Decimal("1000000000000")


def convertir_montant(valeur):

    if type(valeur) not in (int, float, str, Decimal):
        return None

    try:

        montant = Decimal(str(valeur))

        if not montant.is_finite():
            return None

        if montant < 0 or montant > MONTANT_MAX:
            return None

        # Precision maximale : trois decimales (millimes).
        if montant != montant.quantize(Decimal("0.001")):
            return None

        return montant

    except (InvalidOperation, ValueError, TypeError):

        return None


# ============================================================
# 2. GENERATION D'UN REFUS
# ============================================================

def refuser_paiement(statut, raison):

    journaliser_evenement(
        "ECHEC_PAIEMENT",
        statut
    )

    return {
        "statut_paiement": statut,
        "montant_traite": 0.0,
        "raison": raison
    }


# ============================================================
# 3. PAYMENT AGENT
# ============================================================

def simuler_paiement(dossier):

    agents = dossier.setdefault("ajouts_agents", {})

    if not isinstance(agents, dict):

        return refuser_paiement(
            "REFUSÉ_ETAT_INVALIDE",
            "Structure du dossier invalide."
        )

    statut_dossier = dossier.get("statut_dossier")

    # --------------------------------------------------------
    # A. PROTECTION ANTI-DOUBLE DEBIT
    # --------------------------------------------------------

    paiement_precedent = agents.get("Payment_Agent")

    if (
        isinstance(paiement_precedent, dict)
        and paiement_precedent.get(
            "statut_paiement"
        ) == "RÉUSSI"
    ):

        journaliser_evenement(
            "PAIEMENT_DEJA_TRAITE",
            "Aucun nouveau débit effectué."
        )

        return paiement_precedent.copy()

    # --------------------------------------------------------
    # B. APPROBATION HUMAINE
    # --------------------------------------------------------

    approbation = dossier.get("approbation_humaine")

    if (
        not isinstance(approbation, dict)
        or approbation.get("approuve") is not True
    ):

        return refuser_paiement(
            "REFUSÉ_NON_APPROUVÉ",
            "Une approbation humaine est obligatoire."
        )

    # --------------------------------------------------------
    # C. ETAT DU DOSSIER ET CONSENTEMENT CLIENT
    # --------------------------------------------------------

    if statut_dossier != "ATTENTE_VALIDATION_HUMAINE":

        return refuser_paiement(
            "REFUSÉ_ETAT_INVALIDE",
            "Le dossier ne permet pas un paiement."
        )

    if dossier.get("client_confirme") is not True:

        return refuser_paiement(
            "REFUSÉ_NON_CONFIRME",
            "Le client n'a pas confirmé son achat."
        )

    # --------------------------------------------------------
    # D. CONTROLE DE SECURITE
    # --------------------------------------------------------

    if dossier.get("decision_securite") != "autorisée":

        return refuser_paiement(
            "REFUSÉ_SECURITE",
            "Le contrôle de sécurité refuse le paiement."
        )

    alertes = dossier.get("alertes", [])

    if (
        not isinstance(alertes, list)
        or any(
            not isinstance(alerte, dict)
            or alerte.get("decision") == "bloquée"
            for alerte in alertes
        )
    ):

        return refuser_paiement(
            "REFUSÉ_SECURITE",
            "Une anomalie de sécurité existe."
        )

    # --------------------------------------------------------
    # E. INTEGRITE DE L'OFFRE
    # --------------------------------------------------------

    sales = agents.get("Voice_Sales", {})

    if not isinstance(sales, dict):

        return refuser_paiement(
            "REFUSÉ_OFFRE_INVALIDE",
            "Structure de l'offre invalide."
        )

    offre_id = sales.get("offer_id")

    if (
        not isinstance(offre_id, str)
        or offre_id not in CATALOGUE_FICTIF
    ):

        return refuser_paiement(
            "REFUSÉ_OFFRE_INVALIDE",
            "L'offre sélectionnée est invalide."
        )

    if (
        "offre_id" in approbation
        and approbation["offre_id"] != offre_id
    ):

        return refuser_paiement(
            "REFUSÉ_OFFRE_INCOHERENTE",
            "L'offre approuvée est différente."
        )

    # --------------------------------------------------------
    # F. VALIDATION DES QUANTITES
    # --------------------------------------------------------

    quantite = dossier.get("quantite", 1)

    commande_approuvee = approbation.get("commande")

    if isinstance(commande_approuvee, dict):

        quantite_approuvee = commande_approuvee.get(
            "quantite"
        )

    else:

        quantite_approuvee = approbation.get(
            "quantite", 1
        )

    if (
        dossier.get("quantite_a_clarifier", False)
        or not quantite_valide(quantite)
        or not quantite_valide(quantite_approuvee)
        or quantite != quantite_approuvee
    ):

        return refuser_paiement(
            "REFUSÉ_QUANTITE_INVALIDE",
            "La quantité est invalide ou incohérente."
        )

    if "quantite" in approbation:

        if (
            not quantite_valide(approbation["quantite"])
            or approbation["quantite"] != quantite
        ):

            return refuser_paiement(
                "REFUSÉ_QUANTITE_INVALIDE",
                "Les quantités approuvées sont incohérentes."
            )

    # --------------------------------------------------------
    # G. CALCUL DU MONTANT OFFICIEL
    # --------------------------------------------------------

    prix_unitaire = convertir_montant(
        CATALOGUE_FICTIF[offre_id]["prix"]
    )

    if prix_unitaire is None or prix_unitaire <= 0:

        return refuser_paiement(
            "REFUSÉ_MONTANT_INVALIDE",
            "Prix catalogue invalide."
        )

    montant_total = calculer_montant_total(
        offre_id,
        quantite
    )

    # --------------------------------------------------------
    # H. VERIFICATION DU CONSENTEMENT
    # --------------------------------------------------------

    commande_confirmee = dossier.get(
        "commande_confirmee"
    )

    if (
        quantite > 1
        or "commande_confirmee" in dossier
        or "commande" in approbation
    ):

        if not instantane_valide(
            commande_confirmee,
            offre_id,
            quantite
        ):

            return refuser_paiement(
                "REFUSÉ_CONSENTEMENT_INVALIDE",
                "La commande confirmée est invalide."
            )

    # Pour une commande collective, le devis présenté
    # doit correspondre à la commande confirmée.

    if quantite > 1:

        devis = dossier.get("devis_presente")

        if (
            not instantane_valide(
                devis,
                offre_id,
                quantite
            )
            or devis != commande_confirmee
        ):

            return refuser_paiement(
                "REFUSÉ_CONSENTEMENT_INVALIDE",
                "Le devis ne correspond pas au consentement."
            )

    # --------------------------------------------------------
    # I. COHERENCE DE L'APPROBATION HUMAINE
    # --------------------------------------------------------

    if quantite > 1 or "commande" in approbation:

        if not approbation_correspond(
            approbation,
            commande_confirmee,
            offre_id,
            quantite
        ):

            return refuser_paiement(
                "REFUSÉ_APPROBATION_INCOHERENTE",
                "La commande approuvée ne correspond pas "
                "à la commande confirmée."
            )

        # Si les anciens champs sont également fournis,
        # ils doivent rester cohérents.

        if "prix_approuve" in approbation:

            prix_approuve = convertir_montant(
                approbation["prix_approuve"]
            )

            if prix_approuve != montant_total:

                return refuser_paiement(
                    "REFUSÉ_MONTANT_INVALIDE",
                    "Le montant approuvé est incohérent."
                )

    else:

        # Compatibilité temporaire avec l'ancien HITL
        # pour les commandes individuelles uniquement.

        if approbation.get("offre_id") != offre_id:

            return refuser_paiement(
                "REFUSÉ_OFFRE_INCOHERENTE",
                "L'offre approuvée est incohérente."
            )

        prix_approuve = convertir_montant(
            approbation.get("prix_approuve")
        )

        if prix_approuve != montant_total:

            return refuser_paiement(
                "REFUSÉ_MONTANT_INVALIDE",
                "Le montant approuvé est différent "
                "du montant officiel."
            )

    # --------------------------------------------------------
    # J. CONTROLE DU BUDGET TOTAL
    # --------------------------------------------------------

    if dossier.get("budget_a_clarifier", False):

        return refuser_paiement(
            "REFUSÉ_BUDGET_AMBIGU",
            "Le budget doit être clarifié."
        )

    budget_enregistre = dossier.get("budget_max_tnd")

    if budget_enregistre is not None:

        budget = convertir_montant(
            budget_enregistre
        )

        if budget is None:

            return refuser_paiement(
                "REFUSÉ_BUDGET_INVALIDE",
                "Le budget enregistré est invalide."
            )

        if montant_total > budget:

            return refuser_paiement(
                "REFUSÉ_HORS_BUDGET",
                "La commande dépasse le budget maximal."
            )

    # --------------------------------------------------------
    # K. VERIFICATION DU SOLDE TOTAL
    # --------------------------------------------------------

    solde = convertir_montant(
        dossier.get("solde_client")
    )

    if solde is None:

        return refuser_paiement(
            "REFUSÉ_SOLDE_INVALIDE",
            "Le solde enregistré est invalide."
        )

    journaliser_evenement(
        "TENTATIVE_PAIEMENT",
        f"Offre : {offre_id} | "
        f"Quantité : {quantite} | "
        f"Montant total : {montant_total} TND"
    )

    if solde < montant_total:

        return refuser_paiement(
            "REFUSÉ_SOLDE_INSUFFISANT",
            "Le solde est insuffisant pour régler "
            "la totalité de la commande."
        )

    # --------------------------------------------------------
    # L. EXECUTION DU PAIEMENT SIMULE
    # --------------------------------------------------------

    nouveau_solde = solde - montant_total

    resultat = {
        "statut_paiement": "RÉUSSI",
        "offre_id": offre_id,
        "quantite": quantite,
        "prix_unitaire": float(prix_unitaire),
        "montant_traite": float(montant_total),
        "nouveau_solde": float(nouveau_solde),
        "devise": "TND"
    }

    dossier["solde_client"] = float(nouveau_solde)

    agents["Payment_Agent"] = resultat.copy()

    journaliser_evenement(
        "PAIEMENT_REUSSI",
        f"Offre : {offre_id} | "
        f"Quantité : {quantite} | "
        f"Montant traité : {montant_total} TND | "
        f"Nouveau solde : {nouveau_solde} TND"
    )

    return resultat
