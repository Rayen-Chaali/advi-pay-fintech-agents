
# agents/finance_agent.py

from collections import Counter
from decimal import Decimal, InvalidOperation

from quantity import quantite_valide


# ============================================================
# 1. VALIDATION DES MONTANTS
# ============================================================

def montant_valide(valeur):

    if type(valeur) not in (int, float, str, Decimal):
        return None

    try:

        montant = Decimal(str(valeur))

        if not montant.is_finite():
            return None

        if montant < 0:
            return None

        if montant > Decimal("1000000000000"):
            return None

        if montant != montant.quantize(
            Decimal("0.001")
        ):
            return None

        return montant

    except (InvalidOperation, ValueError, TypeError):

        return None


def calculer_taux(numerateur, denominateur):

    if denominateur == 0:
        return 0.0

    return round(
        numerateur / denominateur * 100,
        2
    )


# ============================================================
# 2. CALCUL DES INDICATEURS
# ============================================================

def calculer_metriques(liste_dossiers):

    interactions = len(liste_dossiers)

    prospects_interesses = 0

    paiements_reussis = 0
    paiements_refuses = 0
    paiements_attente = 0

    inscriptions_payees = 0
    anomalies_financieres = 0
    refus_superviseur = 0

    revenus_simules = Decimal("0")

    objections = []
    motifs_refus = Counter()

    # --------------------------------------------------------
    # A. ANALYSE DES DOSSIERS
    # --------------------------------------------------------

    for dossier in liste_dossiers:

        if not isinstance(dossier, dict):

            anomalies_financieres += 1
            continue

        agents = dossier.get("ajouts_agents", {})

        if not isinstance(agents, dict):

            anomalies_financieres += 1
            continue

        statut_dossier = dossier.get(
            "statut_dossier", ""
        )

        # ----------------------------------------------------
        # CUSTOMER INTELLIGENCE
        # ----------------------------------------------------

        intel = agents.get(
            "Customer_Intelligence", {}
        )

        if isinstance(intel, dict):

            if intel.get("interest") in [
                "High",
                "Élevé",
                "Moyen"
            ]:

                prospects_interesses += 1

            objection = intel.get("objections")

            if (
                isinstance(objection, str)
                and objection.strip()
            ):

                objections.append(objection)

        # ----------------------------------------------------
        # REFUS DU SUPERVISEUR
        # ----------------------------------------------------

        if statut_dossier == "REFUS_SUPERVISEUR":

            refus_superviseur += 1

        # ----------------------------------------------------
        # PAYMENT AGENT
        # ----------------------------------------------------

        paiement = agents.get(
            "Payment_Agent", {}
        )

        if not isinstance(paiement, dict):

            anomalies_financieres += 1
            continue

        if not paiement:

            if statut_dossier == (
                "ATTENTE_VALIDATION_HUMAINE"
            ):

                paiements_attente += 1

            continue

        statut = paiement.get(
            "statut_paiement"
        )

        # ----------------------------------------------------
        # PAIEMENT REUSSI
        # ----------------------------------------------------

        if statut == "RÉUSSI":

            paiements_reussis += 1

            montant = montant_valide(
                paiement.get("montant_traite")
            )

            devise = paiement.get(
                "devise", "TND"
            )

            if montant is None or devise != "TND":

                anomalies_financieres += 1
                continue

            revenus_simules += montant

            quantite = paiement.get(
                "quantite", 1
            )

            if quantite_valide(quantite):

                inscriptions_payees += quantite

            else:

                anomalies_financieres += 1

        # ----------------------------------------------------
        # PAIEMENT REFUSE
        # ----------------------------------------------------

        elif (
            isinstance(statut, str)
            and statut.startswith("REFUSÉ")
        ):

            paiements_refuses += 1

            motifs_refus[statut] += 1

        # ----------------------------------------------------
        # PAIEMENT EN ATTENTE
        # ----------------------------------------------------

        elif statut == "EN_ATTENTE":

            paiements_attente += 1

    # --------------------------------------------------------
    # B. INDICATEURS FINANCIERS
    # --------------------------------------------------------

    paiements_finalises = (
        paiements_reussis
        + paiements_refuses
    )

    taux_conversion = calculer_taux(
        paiements_reussis,
        interactions
    )

    taux_reussite = calculer_taux(
        paiements_reussis,
        paiements_finalises
    )

    taux_refus = calculer_taux(
        paiements_refuses,
        paiements_finalises
    )

    panier_moyen = (
        revenus_simules / paiements_reussis
        if paiements_reussis > 0
        else Decimal("0")
    )

    formule = (
        f"Taux de conversion = "
        f"({paiements_reussis} Paiements Réussis / "
        f"{interactions} Dossiers) * 100"
    )

    # --------------------------------------------------------
    # C. RESULTATS STRUCTURES
    # --------------------------------------------------------

    return {

        "interactions": interactions,

        "prospects_interesses": (
            prospects_interesses
        ),

        "taux_conversion_pourcentage": (
            taux_conversion
        ),

        "formule_conversion": formule,

        "paiements": {

            "reussis": paiements_reussis,

            "refuses": paiements_refuses,

            "en_attente": paiements_attente,

            "finalises": paiements_finalises
        },

        "revenus_simules": float(
            round(revenus_simules, 3)
        ),

        "panier_moyen": float(
            round(panier_moyen, 2)
        ),

        "taux_refus_pourcentage": (
            taux_refus
        ),

        "taux_reussite_pourcentage": (
            taux_reussite
        ),

        "motifs_refus": dict(motifs_refus),

        "objections_recueillies": objections,

        "inscriptions_payees": (
            inscriptions_payees
        ),

        "refus_superviseur": (
            refus_superviseur
        ),

        "anomalies_financieres": (
            anomalies_financieres
        ),

        "devise": "TND"
    }
