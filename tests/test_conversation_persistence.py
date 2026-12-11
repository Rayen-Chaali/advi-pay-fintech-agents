
# tests/test_conversation_persistence.py

import sqlite3
import pytest

from decimal import Decimal
from contextlib import closing

from repository import Repository
from persistence import ouvrir_connexion
from commande import construire_commande


# ============================================================
# 1. CONFIGURATION DES TESTS
# ============================================================

@pytest.fixture
def repo(tmp_path):

    return Repository(
        tmp_path / "conversation_test.sqlite3"
    )


@pytest.fixture
def dossier_initial(repo):

    return repo.creer_dossier(
        "SESSION-TEST",
        "15000"
    )


@pytest.fixture
def conversation(dossier_initial):

    dossier = dossier_initial

    dossier.update({

        "budget_max_tnd": "9000",

        "quantite": 3,

        "statut_dossier": (
            "ATTENTE_CONFIRMATION_CLIENT"
        ),

        "decision_securite": "autorisée",

        "message_original": "FORM-IA-PRO",

        "ajouts_agents": {

            "Voice_Sales": {
                "offer_id": "FORM-IA-PRO",
                "reply": "Proposition de formation IA",
                "intent": "inquiry",
                "source": "local"
            },

            "Customer_Intelligence": {
                "interest": "High",
                "team_size": 3,
                "confidence": 0.9
            }
        },

        "devis_presente": construire_commande(
            "FORM-IA-PRO",
            3
        )
    })

    return dossier


# ============================================================
# 2. PERSISTANCE CONVERSATIONNELLE
# ============================================================

def test_persistance_conversation(
    repo,
    conversation
):

    sauvegarde = repo.sauvegarder_conversation(
        conversation
    )

    nouveau_repo = Repository(repo.chemin)

    retrouve = nouveau_repo.obtenir_dossier(
        sauvegarde["id_dossier"]
    )

    assert retrouve == sauvegarde

    assert retrouve["budget_max_tnd"] == "9000.000"

    assert retrouve["budget_max_millimes"] == 9000000

    assert retrouve["quantite"] == 3

    assert retrouve["solde_client"] == Decimal(
        "15000.000"
    )

    assert retrouve["statut_dossier"] == (
        "ATTENTE_CONFIRMATION_CLIENT"
    )

    assert retrouve["devis_presente"] == (
        conversation["devis_presente"]
    )

    assert retrouve["ajouts_agents"] == (
        conversation["ajouts_agents"]
    )

    assert retrouve["message_original"] == (
        "FORM-IA-PRO"
    )


def test_effacement_ancien_devis(
    repo,
    conversation
):

    dossier = repo.sauvegarder_conversation(
        conversation
    )

    dossier.pop("devis_presente")

    dossier["quantite"] = 2

    dossier["ajouts_agents"] = {}

    dossier["message_original"] = "Quantite : 2"

    repo.sauvegarder_conversation(dossier)

    retrouve = repo.obtenir_dossier(
        dossier["id_dossier"]
    )

    assert retrouve["quantite"] == 2

    assert "devis_presente" not in retrouve

    assert retrouve["ajouts_agents"] == {}


def test_budget_zero(repo, dossier_initial):

    dossier_initial["budget_max_tnd"] = "0"

    sauvegarde = repo.sauvegarder_conversation(
        dossier_initial
    )

    assert sauvegarde["budget_max_millimes"] == 0

    assert sauvegarde["budget_max_tnd"] == "0.000"


# ============================================================
# 3. PROTECTION DES DOSSIERS BLOQUES
# ============================================================

def test_blocage_irreversible_par_conversation(
    repo,
    conversation
):

    conversation.pop("devis_presente")

    conversation["statut_dossier"] = (
        "ALERTE_SECURITE_BLOQUEE"
    )

    conversation["decision_securite"] = "bloquée"

    conversation["alertes"] = [
        {
            "id": "ALERTE-TEST",
            "decision": "bloquée",
            "gravite": "CRITIQUE"
        }
    ]

    bloque = repo.sauvegarder_conversation(
        conversation
    )

    assert bloque["statut_dossier"] == (
        "ALERTE_SECURITE_BLOQUEE"
    )

    bloque["statut_dossier"] = (
        "ATTENTE_CONFIRMATION_CLIENT"
    )

    bloque["decision_securite"] = "autorisée"

    bloque["alertes"] = []

    with pytest.raises(ValueError):

        repo.sauvegarder_conversation(bloque)

    retrouve = repo.obtenir_dossier(
        bloque["id_dossier"]
    )

    assert retrouve["statut_dossier"] == (
        "ALERTE_SECURITE_BLOQUEE"
    )

    assert retrouve["decision_securite"] == "bloquée"

    assert len(retrouve["alertes"]) == 1


def test_dossier_inexistant(
    repo,
    dossier_initial
):

    dossier_initial["id_dossier"] = (
        "DOS-INEXISTANT"
    )

    with pytest.raises(ValueError):

        repo.sauvegarder_conversation(
            dossier_initial
        )


@pytest.mark.parametrize("statut", [
    "ATTENTE_VALIDATION_HUMAINE",
    "PAIEMENT_RÉUSSI",
    "REFUS_SUPERVISEUR",
    "ALERTE_SECURITE_BLOQUEE"
])
def test_statut_protege(
    repo,
    conversation,
    statut
):

    # Preparation directe d'un etat protege
    # pour tester la barriere du repository.

    with closing(
        ouvrir_connexion(repo.chemin)
    ) as conn:

        with conn:

            conn.execute(
                """
                UPDATE dossiers
                SET statut_dossier = ?
                WHERE id_dossier = ?
                """,
                (
                    statut,
                    conversation["id_dossier"]
                )
            )

    with pytest.raises(ValueError):

        repo.sauvegarder_conversation(
            conversation
        )

    retrouve = repo.obtenir_dossier(
        conversation["id_dossier"]
    )

    assert retrouve["statut_dossier"] == statut


def test_retour_nouveau_interdit(
    repo,
    conversation
):

    dossier = repo.sauvegarder_conversation(
        conversation
    )

    dossier.pop("devis_presente")

    dossier["statut_dossier"] = "NOUVEAU"

    with pytest.raises(ValueError):

        repo.sauvegarder_conversation(dossier)

    assert repo.obtenir_dossier(
        dossier["id_dossier"]
    )["statut_dossier"] == (
        "ATTENTE_CONFIRMATION_CLIENT"
    )


# ============================================================
# 4. PROTECTION DES CHAMPS SENSIBLES
# ============================================================

@pytest.mark.parametrize("modification", [
    {"id_client": "CL-FALSIFIE"},
    {"session": "SESSION-FALSIFIEE"},
    {"solde_client": 999999},
    {"solde_millimes": 999999999},
    {"client_confirme": True},
    {"approbation_humaine": {"approuve": True}},
    {"commande_confirmee": {"offre_id": "FORM-IA-PRO"}},
    {"statut_dossier": "ATTENTE_VALIDATION_HUMAINE"},
    {"statut_dossier": "PAIEMENT_RÉUSSI"}
])
def test_champ_sensible_interdit(
    repo,
    conversation,
    modification
):

    sauvegarde = repo.sauvegarder_conversation(
        conversation
    )

    dossier_modifie = sauvegarde.copy()

    dossier_modifie.update(modification)

    with pytest.raises(ValueError):

        repo.sauvegarder_conversation(
            dossier_modifie
        )

    retrouve = repo.obtenir_dossier(
        sauvegarde["id_dossier"]
    )

    assert retrouve == sauvegarde

    assert retrouve["solde_millimes"] == 15000000


# ============================================================
# 5. DONNEES CONVERSATIONNELLES INVALIDES
# ============================================================

@pytest.mark.parametrize("modification", [
    {"budget_max_tnd": "-1"},
    {"budget_max_tnd": "NaN"},
    {"budget_max_tnd": "0.0001"},

    {"quantite": 0},
    {"quantite": 101},
    {"quantite": True},
    {"quantite": 2.5},

    {"budget_a_clarifier": "oui"},
    {"quantite_a_clarifier": 1},

    {"ajouts_agents": []},

    {
        "ajouts_agents": {
            "Payment_Agent": {
                "statut_paiement": "RÉUSSI"
            }
        }
    },

    {
        "ajouts_agents": {
            "Voice_Sales": "resultat invalide"
        }
    },

    {"alertes": {}},

    {"alertes": [None]},

    {"message_original": 123},

    {"decision_securite": "INCONNUE"},

    {
        "ajouts_agents": {
            "Customer_Intelligence": {
                "confidence": float("nan")
            }
        }
    },

    {
        "alertes": [
            {"decision": "bloquée"}
        ]
    }
])
def test_donnees_invalides(
    repo,
    dossier_initial,
    modification
):

    avant = repo.obtenir_dossier(
        dossier_initial["id_dossier"]
    )

    dossier_initial.update(modification)

    with pytest.raises(ValueError):

        repo.sauvegarder_conversation(
            dossier_initial
        )

    apres = repo.obtenir_dossier(
        dossier_initial["id_dossier"]
    )

    assert apres == avant


# ============================================================
# 6. PROTECTION DES DEVIS PROVISOIRES
# ============================================================

@pytest.mark.parametrize("modification", [
    {"prix_unitaire_tnd": "1"},
    {"montant_total_tnd": "3"},
    {"devise": "EUR"},
    {"quantite": 1},
    {"offre_id": "FORM-CYBER"},
    {"remise": 99},
    {"montant_total_tnd": None}
])
def test_devis_falsifie(
    repo,
    conversation,
    modification
):

    sauvegarde = repo.sauvegarder_conversation(
        conversation
    )

    conversation["devis_presente"].update(
        modification
    )

    with pytest.raises(ValueError):

        repo.sauvegarder_conversation(
            conversation
        )

    retrouve = repo.obtenir_dossier(
        conversation["id_dossier"]
    )

    assert retrouve == sauvegarde


@pytest.mark.parametrize("modification", [
    {"budget_max_tnd": "8000"},

    {"budget_a_clarifier": True},

    {"quantite_a_clarifier": True},

    {"statut_dossier": "NOUVEAU"},

    {
        "ajouts_agents": {
            "Voice_Sales": {
                "offer_id": "FORM-CYBER"
            }
        }
    }
])
def test_devis_contexte_incompatible(
    repo,
    conversation,
    modification
):

    avant = repo.obtenir_dossier(
        conversation["id_dossier"]
    )

    conversation.update(modification)

    with pytest.raises(ValueError):

        repo.sauvegarder_conversation(
            conversation
        )

    apres = repo.obtenir_dossier(
        conversation["id_dossier"]
    )

    assert apres == avant


# ============================================================
# 7. ATOMICITE DE LA SAUVEGARDE
# ============================================================

def test_rollback_sauvegarde(
    repo,
    conversation
):

    sauvegarde = repo.sauvegarder_conversation(
        conversation
    )

    with closing(
        ouvrir_connexion(repo.chemin)
    ) as conn:

        with conn:

            conn.execute(
                """
                CREATE TRIGGER panne_sauvegarde
                BEFORE UPDATE ON dossiers
                BEGIN

                    SELECT RAISE(
                        ABORT,
                        'Panne simulee'
                    );

                END
                """
            )

    conversation["message_original"] = (
        "Nouveau message"
    )

    conversation["budget_max_tnd"] = "12000"

    with pytest.raises(sqlite3.IntegrityError):

        repo.sauvegarder_conversation(
            conversation
        )

    retrouve = repo.obtenir_dossier(
        conversation["id_dossier"]
    )

    assert retrouve == sauvegarde

    assert retrouve["budget_max_millimes"] == 9000000

    assert retrouve["solde_millimes"] == 15000000
