
# tests/test_payment_collectif.py

import pytest

from commande import construire_commande
from agents import payment_agent

from agents.payment_agent import simuler_paiement


@pytest.fixture
def dossier():

    commande = construire_commande(
        "FORM-IA-PRO", 3
    )

    return {
        "id_client": "TEST-COLLECTIF",
        "statut_dossier": "ATTENTE_VALIDATION_HUMAINE",
        "client_confirme": True,
        "decision_securite": "autorisée",
        "solde_client": 15000.0,
        "budget_max_tnd": "9000",
        "quantite": 3,
        "alertes": [],
        "devis_presente": commande.copy(),
        "commande_confirmee": commande.copy(),
        "approbation_humaine": {
            "approuve": True,
            "commande": commande.copy()
        },
        "ajouts_agents": {
            "Voice_Sales": {
                "offer_id": "FORM-IA-PRO"
            }
        }
    }


@pytest.fixture(autouse=True)
def isoler_journal(monkeypatch):

    monkeypatch.setattr(
        payment_agent,
        "journaliser_evenement",
        lambda *args, **kwargs: None
    )


def verifier_refus(dossier, statut):

    solde_initial = dossier["solde_client"]

    resultat = simuler_paiement(dossier)

    assert resultat["statut_paiement"] == statut

    assert resultat["montant_traite"] == 0.0

    assert dossier["solde_client"] == solde_initial

    assert "Payment_Agent" not in dossier["ajouts_agents"]


# ============================================================
# 1. PAIEMENT COLLECTIF REUSSI
# ============================================================

def test_paiement_collectif(dossier):

    resultat = simuler_paiement(dossier)

    assert resultat["statut_paiement"] == "RÉUSSI"

    assert resultat["quantite"] == 3
    assert resultat["prix_unitaire"] == 2890.0
    assert resultat["montant_traite"] == 8670.0

    assert dossier["solde_client"] == 6330.0


# ============================================================
# 2. PROTECTION ANTI-DOUBLE DEBIT
# ============================================================

def test_double_paiement_collectif(dossier):

    premier = simuler_paiement(dossier)

    deuxieme = simuler_paiement(dossier)

    assert premier == deuxieme

    assert dossier["solde_client"] == 6330.0


# ============================================================
# 3. REFUS FINANCIERS ET DE SECURITE
# ============================================================

@pytest.mark.parametrize(
    "champ, valeur, statut",
    [
        (
            "solde_client",
            3500.0,
            "REFUSÉ_SOLDE_INSUFFISANT"
        ),
        (
            "budget_max_tnd",
            "8669.999",
            "REFUSÉ_HORS_BUDGET"
        ),
        (
            "commande_confirmee",
            None,
            "REFUSÉ_CONSENTEMENT_INVALIDE"
        ),
        (
            "devis_presente",
            None,
            "REFUSÉ_CONSENTEMENT_INVALIDE"
        ),
        (
            "client_confirme",
            False,
            "REFUSÉ_NON_CONFIRME"
        ),
        (
            "decision_securite",
            "bloquée",
            "REFUSÉ_SECURITE"
        ),
        (
            "quantite_a_clarifier",
            True,
            "REFUSÉ_QUANTITE_INVALIDE"
        )
    ]
)
def test_refus_collectif(
    dossier,
    champ,
    valeur,
    statut
):

    dossier[champ] = valeur

    verifier_refus(dossier, statut)


# ============================================================
# 4. MODIFICATIONS DE LA COMMANDE APPROUVEE
# ============================================================

@pytest.mark.parametrize(
    "champ, valeur, statut",
    [
        (
            "montant_total_tnd",
            "1",
            "REFUSÉ_APPROBATION_INCOHERENTE"
        ),
        (
            "quantite",
            4,
            "REFUSÉ_QUANTITE_INVALIDE"
        ),
        (
            "offre_id",
            "FORM-CYBER",
            "REFUSÉ_APPROBATION_INCOHERENTE"
        ),
        (
            "prix_unitaire_tnd",
            "1",
            "REFUSÉ_APPROBATION_INCOHERENTE"
        )
    ]
)
def test_approbation_modifiee(
    dossier,
    champ,
    valeur,
    statut
):

    dossier["approbation_humaine"][
        "commande"
    ][champ] = valeur

    verifier_refus(dossier, statut)


# ============================================================
# 5. INTERDICTION DE L'ANCIEN HITL POUR LE COLLECTIF
# ============================================================

def test_ancienne_approbation_refusee(dossier):

    dossier["approbation_humaine"] = {
        "approuve": True,
        "offre_id": "FORM-IA-PRO",
        "quantite": 3,
        "prix_approuve": 8670.0
    }

    verifier_refus(
        dossier,
        "REFUSÉ_APPROBATION_INCOHERENTE"
    )
