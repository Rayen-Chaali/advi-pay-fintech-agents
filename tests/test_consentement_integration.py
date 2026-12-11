
# tests/test_consentement_integration.py

import pytest
import orchestrator

from decimal import Decimal

from orchestrator import traiter_message_client

# ============================================================
# 1. DOSSIER CLIENT FICTIF
# ============================================================

@pytest.fixture
def dossier():

    return {
        "id_client": "TEST-CONSENTEMENT-001",
        "statut_dossier": "NOUVEAU",
        "solde_client": 15000.0,
        "client_confirme": False,
        "approbation_humaine": False,
        "alertes": [],
        "ajouts_agents": {}
    }

# ============================================================
# 2. ISOLATION DES SERVICES EXTERNES
# ============================================================

@pytest.fixture(autouse=True)
def isoler_services(monkeypatch):

    monkeypatch.setattr(
        orchestrator,
        "journaliser_evenement",
        lambda *args, **kwargs: None
    )

    monkeypatch.setattr(
        orchestrator,
        "analyser_intentions",
        lambda *args: {
            "interest": "High",
            "team_size": 3,
            "confidence": 0.9
        }
    )

    monkeypatch.setattr(
        orchestrator,
        "generer_reponse_commerciale",
        lambda message: {
            "reply": "Proposition simulée",
            "intent": "purchase_intent",
            "offer_id": "FORM-IA-PRO",
            "source": "llm"
        }
    )

    # Activation temporaire pendant les tests.

    monkeypatch.setattr(
        orchestrator,
        "CONFIRMATION_COLLECTIVE_ACTIVE",
        True
    )

# ============================================================
# 3. PREPARATION D'UN DEVIS
# ============================================================

def preparer_devis(dossier):

    traiter_message_client(
        "Quantité : 3",
        dossier
    )

    traiter_message_client(
        "Budget : 9000 TND",
        dossier
    )

    traiter_message_client(
        "Je souhaite une formation IA",
        dossier
    )

    assert dossier["quantite"] == 3
    assert dossier["client_confirme"] is False

    assert "devis_presente" in dossier

    return dossier

def verifier_absence_paiement(dossier):

    assert dossier["solde_client"] == 15000.0

    assert "Payment_Agent" not in (
        dossier["ajouts_agents"]
    )

    assert dossier["approbation_humaine"] is False

def verifier_absence_confirmation(dossier):

    assert dossier["client_confirme"] is False

    assert dossier["statut_dossier"] == (
        "ATTENTE_CONFIRMATION_CLIENT"
    )

    assert "commande_confirmee" not in dossier

    verifier_absence_paiement(dossier)

# ============================================================
# 4. CONFIRMATIONS COLLECTIVES EXPLICITES
# ============================================================

@pytest.mark.parametrize("message", [
    "Je confirme la commande",
    "Je confirme cette commande",
    "Je confirme mon achat",
    "Je valide la commande",
    "J'accepte cette commande"
])
def test_confirmation_collective(dossier, message):

    preparer_devis(dossier)

    devis_initial = dossier[
        "devis_presente"
    ].copy()

    resultat = traiter_message_client(
        message,
        dossier
    )

    assert resultat["client_confirme"] is True

    assert resultat["statut_dossier"] == (
        "ATTENTE_VALIDATION_HUMAINE"
    )

    commande = resultat["commande_confirmee"]

    assert commande == devis_initial

    assert commande is not resultat[
        "devis_presente"
    ]

    assert commande["offre_id"] == "FORM-IA-PRO"
    assert commande["quantite"] == 3
    assert commande["devise"] == "TND"

    assert Decimal(
        commande["prix_unitaire_tnd"]
    ) == Decimal("2890")

    assert Decimal(
        commande["montant_total_tnd"]
    ) == Decimal("8670")

    verifier_absence_paiement(resultat)

# ============================================================
# 5. CONFIRMATIONS AMBIGUES
# ============================================================

@pytest.mark.parametrize("message", [
    "OK",
    "Oui",
    "Je valide",
    "Je confirme"
])
def test_confirmation_ambigue(dossier, message):

    preparer_devis(dossier)

    resultat = traiter_message_client(
        message,
        dossier
    )

    verifier_absence_confirmation(resultat)

    reponse = resultat["ajouts_agents"][
        "Voice_Sales"
    ]["reply"]

    assert "confirmation explicite" in reponse

# ============================================================
# 6. DEVIS MODIFIES
# ============================================================

@pytest.mark.parametrize("champ, valeur", [
    ("montant_total_tnd", "1"),
    ("quantite", 4),
    ("offre_id", "FORM-CYBER")
])
def test_devis_modifie(dossier, champ, valeur):

    preparer_devis(dossier)

    dossier["devis_presente"][champ] = valeur

    resultat = traiter_message_client(
        "Je confirme la commande",
        dossier
    )

    verifier_absence_confirmation(resultat)

    # Un nouveau devis officiel doit être présenté.

    devis = resultat["devis_presente"]

    assert devis["quantite"] == 3
    assert devis["offre_id"] == "FORM-IA-PRO"

    assert Decimal(
        devis["montant_total_tnd"]
    ) == Decimal("8670")

# ============================================================
# 7. INVALIDATION DU DEVIS PRECEDENT
# ============================================================

@pytest.mark.parametrize("message", [
    "Quantité : 2",
    "Budget : 8000 TND",
    "catalogue",
    "Non, je ne souhaite aucune formation"
])
def test_invalidation_devis(dossier, message):

    preparer_devis(dossier)

    resultat = traiter_message_client(
        message,
        dossier
    )

    assert "devis_presente" not in resultat

    verifier_absence_confirmation(resultat)

    # Une ancienne confirmation ne doit plus
    # permettre de valider la commande.

    resultat = traiter_message_client(
        "Je confirme la commande",
        resultat
    )

    verifier_absence_confirmation(resultat)

# ============================================================
# 8. FEATURE FLAG DESACTIVE
# ============================================================

def test_confirmation_desactivee(
    dossier,
    monkeypatch
):

    monkeypatch.setattr(
        orchestrator,
        "CONFIRMATION_COLLECTIVE_ACTIVE",
        False
    )

    preparer_devis(dossier)

    resultat = traiter_message_client(
        "Je confirme la commande",
        dossier
    )

    verifier_absence_confirmation(resultat)

    reponse = resultat["ajouts_agents"][
        "Voice_Sales"
    ]["reply"]

    assert "pas encore activé" in reponse

# ============================================================
# 9. NOUVELLE PRESENTATION DU DEVIS
# ============================================================

def test_consultation_du_prix(dossier):

    preparer_devis(dossier)

    resultat = traiter_message_client(
        "Quel est le prix ?",
        dossier
    )

    assert "devis_presente" in resultat

    assert Decimal(
        resultat["devis_presente"][
            "montant_total_tnd"
        ]
    ) == Decimal("8670")

    verifier_absence_confirmation(resultat)

    resultat = traiter_message_client(
        "Je confirme la commande",
        resultat
    )

    assert resultat["client_confirme"] is True

    assert resultat["statut_dossier"] == (
        "ATTENTE_VALIDATION_HUMAINE"
    )

    verifier_absence_paiement(resultat)

# ============================================================
# 10. ABSENCE DE DEVIS PRESENTE
# ============================================================

def test_devis_absent(dossier):

    preparer_devis(dossier)

    del dossier["devis_presente"]

    resultat = traiter_message_client(
        "Je confirme la commande",
        dossier
    )

    verifier_absence_confirmation(resultat)

    # Un devis doit être présenté avant
    # toute nouvelle confirmation.

    assert "devis_presente" in resultat

# ============================================================
# 11. DERNIER CONTROLE DU BUDGET
# ============================================================

def test_budget_insuffisant_avant_confirmation(
    dossier
):

    preparer_devis(dossier)

    dossier["budget_max_tnd"] = "8000"

    resultat = traiter_message_client(
        "Je confirme la commande",
        dossier
    )

    verifier_absence_confirmation(resultat)

    assert "devis_presente" not in resultat

    assert resultat["ajouts_agents"][
        "Voice_Sales"
    ]["offer_id"] is None