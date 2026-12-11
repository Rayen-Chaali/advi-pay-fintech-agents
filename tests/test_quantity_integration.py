
# tests/test_quantity_integration.py

import pytest
import orchestrator

from copy import deepcopy
from decimal import Decimal

from orchestrator import traiter_message_client


# ============================================================
# 1. DOSSIER DE TEST
# ============================================================

@pytest.fixture
def dossier():

    return {
        "id_client": "TEST-QUANTITY-001",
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
            "interest": "Moyen",
            "team_size": 3,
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


def preparer_commande(
    dossier,
    monkeypatch,
    quantite=3,
    budget=9000,
    offre_id="FORM-IA-PRO"
):

    traiter_message_client(
        f"Quantité : {quantite}",
        dossier
    )

    traiter_message_client(
        f"Budget : {budget} TND",
        dossier
    )

    simuler_sales(monkeypatch, offre_id)

    return traiter_message_client(
        "Je souhaite une formation",
        dossier
    )


# ============================================================
# 3. TAILLE D'EQUIPE SANS COMMANDE
# ============================================================

def test_taille_equipe_non_commandee(dossier):

    resultat = traiter_message_client(
        "Nous sommes 3",
        dossier
    )

    assert resultat["quantite_a_clarifier"] is True
    assert resultat["quantite"] == 1
    assert resultat["client_confirme"] is False
    assert obtenir_offre(resultat) is None


# ============================================================
# 4. CLARIFICATION DE LA QUANTITE
# ============================================================

def test_quantite_explicite(dossier):

    traiter_message_client(
        "Nous sommes 3",
        dossier
    )

    resultat = traiter_message_client(
        "Quantité : 3",
        dossier
    )

    assert resultat["quantite"] == 3
    assert resultat["quantite_a_clarifier"] is False
    assert resultat["client_confirme"] is False

    assert obtenir_offre(resultat) is None


# ============================================================
# 5. QUANTITES INVALIDES
# ============================================================

@pytest.mark.parametrize("message", [
    "Quantité : 0",
    "Quantité : -3",
    "Quantité : 101"
])
def test_quantite_invalide(dossier, message):

    resultat = traiter_message_client(
        message,
        dossier
    )

    assert resultat["quantite_a_clarifier"] is True
    assert resultat["client_confirme"] is False
    assert obtenir_offre(resultat) is None


# ============================================================
# 6. CATALOGUE FILTRE PAR BUDGET COLLECTIF
# ============================================================

def test_catalogue_collectif(dossier):

    traiter_message_client(
        "Quantité : 3",
        dossier
    )

    traiter_message_client(
        "Budget : 9000 TND",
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

    assert resultat["quantite"] == 3
    assert resultat["budget_max_tnd"] == "9000"


# ============================================================
# 7. DEVIS COLLECTIF COMPATIBLE
# ============================================================

def test_devis_collectif(dossier, monkeypatch):

    resultat = preparer_commande(
        dossier,
        monkeypatch
    )

    reponse = obtenir_reponse(resultat)

    assert obtenir_offre(resultat) == "FORM-IA-PRO"

    assert "2 890,000 TND" in reponse
    assert "8 670,000 TND" in reponse

    assert resultat["quantite"] == 3
    assert resultat["client_confirme"] is False

    assert resultat["solde_client"] == 15000.0


# ============================================================
# 8. CONSULTATION DU PRIX TOTAL
# ============================================================

def test_question_prix_collectif(
    dossier,
    monkeypatch
):

    preparer_commande(dossier, monkeypatch)

    resultat = traiter_message_client(
        "Quel est le prix ?",
        dossier
    )

    reponse = obtenir_reponse(resultat)

    assert "8 670,000 TND" in reponse
    assert resultat["quantite"] == 3
    assert resultat["client_confirme"] is False


# ============================================================
# 9. BLOCAGE TEMPORAIRE DU PAIEMENT COLLECTIF
# ============================================================

def test_confirmation_collective_bloquee(
    dossier,
    monkeypatch
):

    preparer_commande(dossier, monkeypatch)

    resultat = traiter_message_client(
        "Oui je valide",
        dossier
    )

    assert resultat["client_confirme"] is False
    assert resultat["approbation_humaine"] is False

    assert resultat["statut_dossier"] == (
        "ATTENTE_CONFIRMATION_CLIENT"
    )

    assert "commande_confirmee" not in resultat

    assert "Payment_Agent" not in (
        resultat["ajouts_agents"]
    )

    assert resultat["solde_client"] == 15000.0


# ============================================================
# 10. MODIFICATION DE LA QUANTITE
# ============================================================

def test_modification_quantite(
    dossier,
    monkeypatch
):

    preparer_commande(dossier, monkeypatch)

    resultat = traiter_message_client(
        "Quantité : 2",
        dossier
    )

    assert resultat["quantite"] == 2
    assert resultat["budget_max_tnd"] == "9000"
    assert resultat["client_confirme"] is False

    assert obtenir_offre(resultat) is None

    assert "5 780,000 TND" in obtenir_reponse(
        resultat
    )


# ============================================================
# 11. OFFRE COLLECTIVE HORS BUDGET
# ============================================================

def test_offre_collective_hors_budget(
    dossier,
    monkeypatch
):

    resultat = preparer_commande(
        dossier,
        monkeypatch,
        quantite=3,
        budget=9000,
        offre_id="FORM-CYBER"
    )

    assert obtenir_offre(resultat) is None
    assert resultat["client_confirme"] is False

    assert "dépasse" in obtenir_reponse(resultat)


# ============================================================
# 12. AUCUNE OFFRE COLLECTIVE COMPATIBLE
# ============================================================

def test_aucune_offre_collective(dossier):

    traiter_message_client(
        "Quantité : 3",
        dossier
    )

    traiter_message_client(
        "Budget : 7000 TND",
        dossier
    )

    resultat = traiter_message_client(
        "Je veux une formation IA",
        dossier
    )

    # Le Sales Agent ne doit pas être appelé.

    assert obtenir_offre(resultat) is None
    assert resultat["client_confirme"] is False

    assert "Aucune formation" in obtenir_reponse(
        resultat
    )


# ============================================================
# 13. COMPATIBILITE AVEC LES ACHATS INDIVIDUELS
# ============================================================

def test_confirmation_individuelle(
    dossier,
    monkeypatch
):

    preparer_commande(
        dossier,
        monkeypatch,
        quantite=1,
        budget=3000
    )

    resultat = traiter_message_client(
        "Oui je valide",
        dossier
    )

    assert resultat["client_confirme"] is True
    assert resultat["approbation_humaine"] is False

    assert resultat["statut_dossier"] == (
        "ATTENTE_VALIDATION_HUMAINE"
    )

    commande = resultat["commande_confirmee"]

    assert commande["offre_id"] == "FORM-IA-PRO"
    assert commande["quantite"] == 1
    assert commande["devise"] == "TND"

    assert Decimal(
        commande["montant_total_tnd"]
    ) == Decimal("2890")

    assert resultat["solde_client"] == 15000.0


# ============================================================
# 14. ISOLATION ENTRE CLIENTS
# ============================================================

def test_isolation_quantites(dossier):

    autre_dossier = deepcopy(dossier)

    autre_dossier["id_client"] = (
        "TEST-QUANTITY-002"
    )

    traiter_message_client(
        "Quantité : 3",
        dossier
    )

    traiter_message_client(
        "Quantité : 5",
        autre_dossier
    )

    assert dossier["quantite"] == 3
    assert autre_dossier["quantite"] == 5
