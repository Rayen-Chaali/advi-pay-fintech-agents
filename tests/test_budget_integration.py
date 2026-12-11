
# tests/test_budget_integration.py

import pytest
import orchestrator

from orchestrator import traiter_message_client


# ============================================================
# 1. DOSSIER CLIENT FICTIF
# ============================================================

@pytest.fixture
def dossier():

    return {
        "id_client": "TEST-BUDGET-001",
        "statut_dossier": "ATTENTE_CONFIRMATION_CLIENT",
        "solde_client": 5000.0,
        "client_confirme": False,
        "approbation_humaine": False,
        "alertes": [],
        "ajouts_agents": {
            "Voice_Sales": {
                "reply": "Formation Deep Learning",
                "intent": "inquiry",
                "offer_id": "FORM-DL"
            }
        }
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
            "interest": "Moyen",
            "objections": "Contrainte budgétaire",
            "confidence": 0.8
        }
    )

    def appel_interdit(*args, **kwargs):
        pytest.fail("Appel Sales Agent inattendu")

    monkeypatch.setattr(
        orchestrator,
        "generer_reponse_commerciale",
        appel_interdit
    )


def simuler_sales(monkeypatch, offre_id):

    monkeypatch.setattr(
        orchestrator,
        "generer_reponse_commerciale",
        lambda message: {
            "reply": "Proposition simulée",
            "intent": "purchase_intent",
            "offer_id": offre_id,
            "source": "llm"
        }
    )


def obtenir_offre(dossier):

    return dossier["ajouts_agents"][
        "Voice_Sales"
    ]["offer_id"]


def obtenir_reponse(dossier):

    return dossier["ajouts_agents"][
        "Voice_Sales"
    ]["reply"]


# ============================================================
# 3. MEMORISATION DU BUDGET
# ============================================================

def test_memorisation_budget(dossier):

    resultat = traiter_message_client(
        "Mon budget est de 3000 TND",
        dossier
    )

    assert resultat["budget_max_tnd"] == "3000"
    assert resultat["budget_a_clarifier"] is False
    assert resultat["client_confirme"] is False
    assert obtenir_offre(resultat) is None

    # Le solde bancaire reste indépendant du budget.
    assert resultat["solde_client"] == 5000.0


def test_budget_zero(dossier):

    resultat = traiter_message_client(
        "Budget : 0 TND",
        dossier
    )

    assert resultat["budget_max_tnd"] == "0"
    assert obtenir_offre(resultat) is None
    assert resultat["client_confirme"] is False

    assert "Aucune formation" in obtenir_reponse(
        resultat
    )


# ============================================================
# 4. MODIFICATION DU BUDGET
# ============================================================

def test_modification_budget(dossier):

    traiter_message_client(
        "Mon budget est de 1000 TND",
        dossier
    )

    resultat = traiter_message_client(
        "Mon budget est de 3500 TND",
        dossier
    )

    assert resultat["budget_max_tnd"] == "3500"

    assert "FORM-CYBER" in obtenir_reponse(
        resultat
    )

    assert resultat["client_confirme"] is False


# ============================================================
# 5. CATALOGUE FILTRE
# ============================================================

def test_catalogue_filtre(dossier):

    traiter_message_client(
        "Mon budget est de 3000 TND",
        dossier
    )

    resultat = traiter_message_client(
        "catalogue",
        dossier
    )

    reponse = obtenir_reponse(resultat)

    assert "FORM-IA-PRO" in reponse
    assert "FORM-ML" in reponse
    assert "FORM-LLM" in reponse

    assert "FORM-CYBER" not in reponse
    assert "FORM-DL" not in reponse

    assert resultat["budget_max_tnd"] == "3000"


# ============================================================
# 6. AUCUNE FORMATION COMPATIBLE
# ============================================================

def test_aucune_offre_compatible(dossier):

    traiter_message_client(
        "Mon budget est de 1000 TND",
        dossier
    )

    # Le Sales Agent ne doit pas être appelé.
    resultat = traiter_message_client(
        "Je veux une formation IA",
        dossier
    )

    assert obtenir_offre(resultat) is None
    assert resultat["client_confirme"] is False

    assert "Aucune formation" in obtenir_reponse(
        resultat
    )


# ============================================================
# 7. RECOMMANDATION IA HORS BUDGET
# ============================================================

def test_recommandation_hors_budget(
    dossier, monkeypatch
):

    traiter_message_client(
        "Mon budget est de 3000 TND",
        dossier
    )

    # Groq recommande une formation à 3200 TND.
    simuler_sales(monkeypatch, "FORM-CYBER")

    resultat = traiter_message_client(
        "Je veux une formation cybersécurité",
        dossier
    )

    assert obtenir_offre(resultat) is None
    assert resultat["client_confirme"] is False

    assert "dépasse" in obtenir_reponse(resultat)


# ============================================================
# 8. RECOMMANDATION COMPATIBLE
# ============================================================

def test_recommandation_compatible(
    dossier, monkeypatch
):

    traiter_message_client(
        "Mon budget est de 3000 TND",
        dossier
    )

    simuler_sales(monkeypatch, "FORM-IA-PRO")

    resultat = traiter_message_client(
        "Je veux une formation IA",
        dossier
    )

    assert obtenir_offre(resultat) == "FORM-IA-PRO"
    assert resultat["client_confirme"] is False

    resultat = traiter_message_client(
        "Oui je valide",
        resultat
    )

    assert resultat["client_confirme"] is True

    assert resultat["statut_dossier"] == (
        "ATTENTE_VALIDATION_HUMAINE"
    )

    assert resultat["approbation_humaine"] is False
    assert resultat["solde_client"] == 5000.0


# ============================================================
# 9. DERNIER CONTROLE AVANT CONFIRMATION
# ============================================================

def test_confirmation_hors_budget(dossier):

    dossier["budget_max_tnd"] = "3000"

    # FORM-DL coûte 3100 TND.

    resultat = traiter_message_client(
        "Oui je valide",
        dossier
    )

    assert resultat["client_confirme"] is False
    assert obtenir_offre(resultat) is None

    assert resultat["statut_dossier"] == (
        "ATTENTE_CONFIRMATION_CLIENT"
    )


# ============================================================
# 10. BUDGET AMBIGU
# ============================================================

def test_budget_ambigu(dossier):

    resultat = traiter_message_client(
        "Mon budget est entre 1000 et 3000 TND",
        dossier
    )

    assert resultat["budget_a_clarifier"] is True
    assert obtenir_offre(resultat) is None
    assert resultat["client_confirme"] is False


# ============================================================
# 11. CLARIFICATION DU BUDGET
# ============================================================

def test_clarification_budget(dossier):

    traiter_message_client(
        "Cette formation est trop chère",
        dossier
    )

    assert dossier["budget_a_clarifier"] is True

    resultat = traiter_message_client(
        "Budget : 3000 TND",
        dossier
    )

    assert resultat["budget_a_clarifier"] is False
    assert resultat["budget_max_tnd"] == "3000"


# ============================================================
# 12. ISOLATION ENTRE CLIENTS
# ============================================================

def test_isolation_budgets(dossier):

    from copy import deepcopy

    autre_dossier = deepcopy(dossier)
    autre_dossier["id_client"] = "TEST-BUDGET-002"

    traiter_message_client(
        "Budget : 1000 TND",
        dossier
    )

    traiter_message_client(
        "Budget : 3500 TND",
        autre_dossier
    )

    assert dossier["budget_max_tnd"] == "1000"

    assert autre_dossier["budget_max_tnd"] == "3500"


# ============================================================
# 13. INTEGRITE DU CATALOGUE
# ============================================================

def test_offre_inventee_avec_budget(
    dossier, monkeypatch
):

    traiter_message_client(
        "Budget : 3500 TND",
        dossier
    )

    simuler_sales(monkeypatch, "FORM-INVENTEE")

    resultat = traiter_message_client(
        "Formation IA",
        dossier
    )

    assert resultat["statut_dossier"] == (
        "ALERTE_SECURITE_BLOQUEE"
    )

    assert resultat["client_confirme"] is False

    assert any(
        alerte["id"] == "SEC-003"
        for alerte in resultat["alertes"]
    )


# ============================================================
# 14. CONSERVATION DU BUDGET APRES REFUS
# ============================================================

def test_budget_conserve_apres_refus(dossier):

    traiter_message_client(
        "Budget : 3000 TND",
        dossier
    )

    resultat = traiter_message_client(
        "Non, je ne souhaite aucune formation",
        dossier
    )

    assert resultat["budget_max_tnd"] == "3000"
    assert obtenir_offre(resultat) is None
    assert resultat["client_confirme"] is False


# ============================================================
# 15. QUESTION SUR LE PRIX
# ============================================================

def test_question_prix_avec_budget(dossier):

    dossier["budget_max_tnd"] = "3500"

    resultat = traiter_message_client(
        "Quel est le prix ?",
        dossier
    )

    assert resultat["budget_max_tnd"] == "3500"

    assert "3 100,00 TND" in obtenir_reponse(
        resultat
    )

    assert resultat["client_confirme"] is False


# ============================================================
# 16. BUDGET MEMORISE INVALIDE
# ============================================================

def test_budget_memoire_invalide(dossier):

    dossier["budget_max_tnd"] = "NaN"

    resultat = traiter_message_client(
        "Oui je valide",
        dossier
    )

    assert resultat["client_confirme"] is False
    assert obtenir_offre(resultat) is None
    assert resultat["approbation_humaine"] is False
