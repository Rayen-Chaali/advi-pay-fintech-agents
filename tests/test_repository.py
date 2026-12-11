
# tests/test_repository.py

import sqlite3

import pytest

from decimal import Decimal
from contextlib import closing

from repository import Repository

from persistence import ouvrir_connexion


# ============================================================
# 1. BASE TEMPORAIRE
# ============================================================

@pytest.fixture
def repo(tmp_path):

    return Repository(
        tmp_path / "repository_test.sqlite3"
    )


# ============================================================
# 2. CREATION DES DOSSIERS
# ============================================================

def test_creation_dossier(repo):

    dossier = repo.creer_dossier(
        "SESSION-TEST",
        "15000"
    )

    assert dossier["id_client"].startswith("CL-")

    assert dossier["id_dossier"].startswith("DOS-")

    assert dossier["session"] == "SESSION-TEST"

    assert dossier["statut_dossier"] == "NOUVEAU"

    assert dossier["quantite"] == 1

    assert dossier["budget_max_tnd"] is None

    assert dossier["solde_millimes"] == 15000000

    assert dossier["solde_client"] == Decimal(
        "15000.000"
    )

    assert repo.compter_clients() == 1
    assert repo.compter_dossiers() == 1


def test_creation_solde_nul(repo):

    dossier = repo.creer_dossier(
        "SESSION-ZERO",
        0
    )

    assert dossier["solde_millimes"] == 0


def test_creation_precision_millime(repo):

    dossier = repo.creer_dossier(
        "SESSION-PRECISION",
        "3500.125"
    )

    assert dossier["solde_millimes"] == 3500125

    assert dossier["solde_client"] == Decimal(
        "3500.125"
    )


def test_identifiants_uniques(repo):

    premier = repo.creer_dossier(
        "SESSION-001",
        5000
    )

    second = repo.creer_dossier(
        "SESSION-002",
        5000
    )

    assert (
        premier["id_client"]
        != second["id_client"]
    )

    assert (
        premier["id_dossier"]
        != second["id_dossier"]
    )


# ============================================================
# 3. VALIDATION DES SOLDES
# ============================================================

@pytest.mark.parametrize("solde", [
    -1,
    True,
    None,
    "NaN",
    "0.0001",
    "1000000000001"
])
def test_creation_solde_invalide(repo, solde):

    with pytest.raises(ValueError):

        repo.creer_dossier(
            "SESSION-TEST",
            solde
        )

    assert repo.compter_clients() == 0
    assert repo.compter_dossiers() == 0


# ============================================================
# 4. VALIDATION DES SESSIONS
# ============================================================

@pytest.mark.parametrize("session", [
    "",
    "   ",
    None,
    True,
    "A" * 129
])
def test_session_invalide(repo, session):

    with pytest.raises(ValueError):

        repo.creer_dossier(
            session,
            5000
        )

    assert repo.compter_clients() == 0
    assert repo.compter_dossiers() == 0


# ============================================================
# 5. RECUPERATION DES DOSSIERS
# ============================================================

def test_obtenir_dossier(repo):

    dossier = repo.creer_dossier(
        "SESSION-TEST",
        5000
    )

    retrouve = repo.obtenir_dossier(
        dossier["id_dossier"]
    )

    assert retrouve == dossier


def test_dossier_inexistant(repo):

    assert repo.obtenir_dossier(
        "DOS-INEXISTANT"
    ) is None


def test_obtenir_client(repo):

    dossier = repo.creer_dossier(
        "SESSION-TEST",
        3500
    )

    client = repo.obtenir_client(
        dossier["id_client"]
    )

    assert client["id_client"] == dossier["id_client"]

    assert client["solde_millimes"] == 3500000


def test_client_inexistant(repo):

    assert repo.obtenir_client(
        "CL-INEXISTANT"
    ) is None


# ============================================================
# 6. LISTE DES DOSSIERS
# ============================================================

def test_liste_vide(repo):

    assert repo.lister_dossiers() == []

    assert repo.compter_clients() == 0
    assert repo.compter_dossiers() == 0


def test_lister_dossiers(repo):

    premier = repo.creer_dossier(
        "SESSION-001",
        5000
    )

    second = repo.creer_dossier(
        "SESSION-002",
        15000
    )

    dossiers = repo.lister_dossiers()

    identifiants = {

        dossier["id_dossier"]

        for dossier in dossiers
    }

    assert identifiants == {

        premier["id_dossier"],

        second["id_dossier"]
    }

    assert len(dossiers) == 2


# ============================================================
# 7. PERSISTANCE
# ============================================================

def test_persistance_nouvelle_instance(repo):

    dossier = repo.creer_dossier(
        "SESSION-PERSISTANCE",
        15000
    )

    nouveau_repo = Repository(repo.chemin)

    retrouve = nouveau_repo.obtenir_dossier(
        dossier["id_dossier"]
    )

    assert retrouve == dossier

    assert nouveau_repo.compter_clients() == 1

    assert nouveau_repo.compter_dossiers() == 1


# ============================================================
# 8. REQUETES PARAMETREES
# ============================================================

def test_session_avec_apostrophe(repo):

    session = "SESSION-D'ESSAI"

    dossier = repo.creer_dossier(
        session,
        5000
    )

    retrouve = repo.obtenir_dossier(
        dossier["id_dossier"]
    )

    assert retrouve["session"] == session

    assert repo.compter_clients() == 1


# ============================================================
# 9. ATOMICITE DE LA CREATION
# ============================================================

def test_rollback_creation_dossier(repo):

    # Simulation d'une panne pendant
    # l'insertion du dossier.

    with closing(
        ouvrir_connexion(repo.chemin)
    ) as conn:

        with conn:

            conn.execute(
                """
                CREATE TRIGGER panne_dossier
                BEFORE INSERT ON dossiers
                BEGIN

                    SELECT RAISE(
                        ABORT,
                        'Panne simulee'
                    );

                END
                """
            )

    with pytest.raises(sqlite3.IntegrityError):

        repo.creer_dossier(
            "SESSION-ROLLBACK",
            15000
        )

    # Aucun client orphelin ne doit rester.

    assert repo.compter_clients() == 0

    assert repo.compter_dossiers() == 0
