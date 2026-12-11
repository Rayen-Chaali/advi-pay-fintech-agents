import sqlite3
from contextlib import closing
from decimal import Decimal

import pytest

from persistence import open_connection
from repository import Repository


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "repository_test.sqlite3")


def test_creation_dossier(repo):
    dossier = repo.create_dossier("SESSION-TEST", "15000")
    assert dossier["client_id"].startswith("CL-")
    assert dossier["dossier_id"].startswith("DOS-")
    assert dossier["session"] == "SESSION-TEST"
    assert dossier["dossier_status"] == "NEW"
    assert dossier["quantity"] == 1
    assert dossier["max_budget_tnd"] is None
    assert dossier["balance_millimes"] == 15000000
    assert dossier["client_balance"] == Decimal("15000.000")
    assert repo.count_clients() == 1
    assert repo.count_dossiers() == 1


def test_creation_balance_zero(repo):
    dossier = repo.create_dossier("SESSION-ZERO", 0)
    assert dossier["balance_millimes"] == 0


def test_creation_precision_millime(repo):
    dossier = repo.create_dossier("SESSION-PRECISION", "3500.125")
    assert dossier["balance_millimes"] == 3500125
    assert dossier["client_balance"] == Decimal("3500.125")


def test_identifiers_unique(repo):
    first = repo.create_dossier("SESSION-001", 5000)
    second = repo.create_dossier("SESSION-002", 5000)
    assert first["client_id"] != second["client_id"]
    assert first["dossier_id"] != second["dossier_id"]


@pytest.mark.parametrize("balance", [-1, True, None, "NaN", "0.0001", "1000000000001"])
def test_creation_balance_invalid(repo, balance):
    with pytest.raises(ValueError):
        repo.create_dossier("SESSION-TEST", balance)
    assert repo.count_clients() == 0
    assert repo.count_dossiers() == 0


@pytest.mark.parametrize("session", ["", "   ", None, True, "A" * 129])
def test_session_invalid(repo, session):
    with pytest.raises(ValueError):
        repo.create_dossier(session, 5000)
    assert repo.count_clients() == 0
    assert repo.count_dossiers() == 0


def test_get_dossier(repo):
    dossier = repo.create_dossier("SESSION-TEST", 5000)
    retrieved = repo.get_dossier(dossier["dossier_id"])
    assert retrieved == dossier


def test_dossier_missing(repo):
    assert repo.get_dossier("DOS-MISSING") is None


def test_get_client(repo):
    dossier = repo.create_dossier("SESSION-TEST", 3500)
    client = repo.get_client(dossier["client_id"])
    assert client["client_id"] == dossier["client_id"]
    assert client["balance_millimes"] == 3500000


def test_client_missing(repo):
    assert repo.get_client("CL-MISSING") is None


def test_list_empty(repo):
    assert repo.list_dossiers() == []
    assert repo.count_clients() == 0
    assert repo.count_dossiers() == 0


def test_list_dossiers(repo):
    first = repo.create_dossier("SESSION-001", 5000)
    second = repo.create_dossier("SESSION-002", 15000)
    dossiers = repo.list_dossiers()
    identifiers = {dossier["dossier_id"] for dossier in dossiers}
    assert identifiers == {first["dossier_id"], second["dossier_id"]}
    assert len(dossiers) == 2


def test_persistence_replacement_instance(repo):
    dossier = repo.create_dossier("SESSION-PERSISTANCE", 15000)
    reopened_repo = Repository(repo.path)
    retrieved = reopened_repo.get_dossier(dossier["dossier_id"])
    assert retrieved == dossier
    assert reopened_repo.count_clients() == 1
    assert reopened_repo.count_dossiers() == 1


def test_session_with_apostrophe(repo):
    session = "SESSION-D'ESSAI"
    dossier = repo.create_dossier(session, 5000)
    retrieved = repo.get_dossier(dossier["dossier_id"])
    assert retrieved["session"] == session
    assert repo.count_clients() == 1


def test_rollback_creation_dossier(repo):
    with closing(open_connection(repo.path)) as conn:
        with conn:
            conn.execute("""
                CREATE TRIGGER dossier_failure
                BEFORE INSERT ON dossiers
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Simulated failure'
                    );
                END
            """)
    with pytest.raises(sqlite3.IntegrityError):
        repo.create_dossier("SESSION-ROLLBACK", 15000)
    assert repo.count_clients() == 0
    assert repo.count_dossiers() == 0
