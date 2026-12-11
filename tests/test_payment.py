
# tests/test_payment.py

import pytest

from decimal import Decimal

import agents.payment_agent as payment_agent

from agents.payment_agent import simuler_paiement


# ============================================================
# 1. DOSSIER CLIENT FICTIF
# ============================================================

@pytest.fixture
def dossier():

    return {
        "id_client": "TEST-PAYMENT-001",
        "statut_dossier": "ATTENTE_VALIDATION_HUMAINE",
        "client_confirme": True,
        "decision_securite": "autorisée",
        "solde_client": 5000.0,
        "budget_max_tnd": "3000",
        "budget_a_clarifier": False,
        "alertes": [],
        "approbation_humaine": {
            "approuve": True,
            "offre_id": "FORM-IA-PRO",
            "prix_approuve": 2890.0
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


# Fonction commune pour vérifier que tout refus
# laisse le solde inchangé.

def verifier_refus(dossier, statut_attendu):

    solde_initial = dossier.get("solde_client")

    resultat = simuler_paiement(dossier)

    assert resultat["statut_paiement"] == statut_attendu
    assert resultat["montant_traite"] == 0.0
    assert dossier.get("solde_client") is solde_initial

    assert "Payment_Agent" not in dossier["ajouts_agents"]


# ============================================================
# 2. PAIEMENT VALIDE
# ============================================================

def test_paiement_reussi(dossier):

    resultat = simuler_paiement(dossier)

    assert resultat["statut_paiement"] == "RÉUSSI"
    assert resultat["offre_id"] == "FORM-IA-PRO"
    assert resultat["quantite"] == 1
    assert resultat["montant_traite"] == 2890.0
    assert resultat["nouveau_solde"] == 2110.0
    assert dossier["solde_client"] == 2110.0

    assert dossier["ajouts_agents"][
        "Payment_Agent"
    ] == resultat


# ============================================================
# 3. PROTECTION ANTI-DOUBLE DEBIT
# ============================================================

@pytest.mark.parametrize("statut", [
    "ATTENTE_VALIDATION_HUMAINE",
    "PAIEMENT_RÉUSSI"
])
def test_double_paiement(dossier, statut):

    premier = simuler_paiement(dossier)

    dossier["statut_dossier"] = statut

    deuxieme = simuler_paiement(dossier)

    assert premier == deuxieme

    assert dossier["solde_client"] == 2110.0


# ============================================================
# 4. APPROBATIONS INVALIDES
# ============================================================

@pytest.mark.parametrize("approbation", [
    None,
    False,
    True,
    {},
    {"approuve": False},
    {"approuve": 1}
])
def test_approbation_invalide(dossier, approbation):

    dossier["approbation_humaine"] = approbation

    verifier_refus(
        dossier,
        "REFUSÉ_NON_APPROUVÉ"
    )


# ============================================================
# 5. ETATS INVALIDES DU DOSSIER
# ============================================================

@pytest.mark.parametrize("statut", [
    "NOUVEAU",
    "ATTENTE_CONFIRMATION_CLIENT",
    "ALERTE_SECURITE_BLOQUEE"
])
def test_etat_invalide(dossier, statut):

    dossier["statut_dossier"] = statut

    verifier_refus(
        dossier,
        "REFUSÉ_ETAT_INVALIDE"
    )


# ============================================================
# 6. ABSENCE DE CONFIRMATION CLIENT
# ============================================================

@pytest.mark.parametrize("confirmation", [
    False,
    None,
    1
])
def test_client_non_confirme(dossier, confirmation):

    dossier["client_confirme"] = confirmation

    verifier_refus(
        dossier,
        "REFUSÉ_NON_CONFIRME"
    )


# ============================================================
# 7. CONTROLES DE SECURITE
# ============================================================

@pytest.mark.parametrize("decision", [
    "bloquée",
    None,
    "inconnue"
])
def test_decision_securite_invalide(dossier, decision):

    dossier["decision_securite"] = decision

    verifier_refus(
        dossier,
        "REFUSÉ_SECURITE"
    )


def test_alerte_bloquante(dossier):

    dossier["alertes"] = [
        {
            "id": "SEC-001",
            "decision": "bloquée"
        }
    ]

    verifier_refus(
        dossier,
        "REFUSÉ_SECURITE"
    )


# ============================================================
# 8. INTEGRITE DES OFFRES
# ============================================================

@pytest.mark.parametrize("offre_id", [
    "FORM-INVENTEE",
    None,
    [],
    {}
])
def test_offre_invalide(dossier, offre_id):

    dossier["ajouts_agents"][
        "Voice_Sales"
    ]["offer_id"] = offre_id

    verifier_refus(
        dossier,
        "REFUSÉ_OFFRE_INVALIDE"
    )


@pytest.mark.parametrize("offre_id", [
    "FORM-CYBER",
    None
])
def test_offre_approuvee_incoherente(dossier, offre_id):

    dossier["approbation_humaine"][
        "offre_id"
    ] = offre_id

    verifier_refus(
        dossier,
        "REFUSÉ_OFFRE_INCOHERENTE"
    )


# ============================================================
# 9. QUANTITES NON AUTORISEES
# ============================================================

@pytest.mark.parametrize(
    "quantite, quantite_approuvee",
    [
        (0, 1),
        (3, 1),
        (1, 3),
        (True, 1),
        (1, True)
    ]
)
def test_quantite_invalide(
    dossier,
    quantite,
    quantite_approuvee
):

    dossier["quantite"] = quantite

    dossier["approbation_humaine"][
        "quantite"
    ] = quantite_approuvee

    verifier_refus(
        dossier,
        "REFUSÉ_QUANTITE_INVALIDE"
    )


# ============================================================
# 10. PRIX APPROUVES INVALIDES
# ============================================================

@pytest.mark.parametrize("prix", [
    0,
    1,
    -2890,
    3000,
    None,
    Decimal("NaN"),
    Decimal("Infinity")
])
def test_prix_invalide(dossier, prix):

    dossier["approbation_humaine"][
        "prix_approuve"
    ] = prix

    verifier_refus(
        dossier,
        "REFUSÉ_MONTANT_INVALIDE"
    )


# ============================================================
# 11. BUDGET AMBIGU
# ============================================================

def test_budget_ambigu(dossier):

    dossier["budget_a_clarifier"] = True

    verifier_refus(
        dossier,
        "REFUSÉ_BUDGET_AMBIGU"
    )


# ============================================================
# 12. BUDGETS INVALIDES
# ============================================================

@pytest.mark.parametrize("budget", [
    "-3000",
    "NaN",
    "Infinity",
    "abc"
])
def test_budget_invalide(dossier, budget):

    dossier["budget_max_tnd"] = budget

    verifier_refus(
        dossier,
        "REFUSÉ_BUDGET_INVALIDE"
    )


def test_paiement_hors_budget(dossier):

    dossier["budget_max_tnd"] = "2889.999"

    verifier_refus(
        dossier,
        "REFUSÉ_HORS_BUDGET"
    )


# ============================================================
# 13. SOLDES INVALIDES
# ============================================================

@pytest.mark.parametrize("solde", [
    None,
    -5000,
    True,
    "abc",
    Decimal("NaN"),
    Decimal("Infinity")
])
def test_solde_invalide(dossier, solde):

    dossier["solde_client"] = solde

    verifier_refus(
        dossier,
        "REFUSÉ_SOLDE_INVALIDE"
    )


# ============================================================
# 14. SOLDE INSUFFISANT
# ============================================================

def test_solde_insuffisant(dossier):

    dossier["solde_client"] = 2000.0

    verifier_refus(
        dossier,
        "REFUSÉ_SOLDE_INSUFFISANT"
    )


# ============================================================
# 15. SOLDE ET BUDGET EXACTS
# ============================================================

def test_solde_et_budget_exacts(dossier):

    dossier["solde_client"] = 2890.0
    dossier["budget_max_tnd"] = "2890"

    resultat = simuler_paiement(dossier)

    assert resultat["statut_paiement"] == "RÉUSSI"
    assert resultat["montant_traite"] == 2890.0
    assert dossier["solde_client"] == 0.0
