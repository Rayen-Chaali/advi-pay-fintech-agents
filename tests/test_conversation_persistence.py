import sqlite3
from contextlib import closing
from decimal import Decimal

import pytest

from order import build_order
from persistence import open_connection
from repository import Repository


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "conversation_test.sqlite3")


@pytest.fixture
def initial_dossier(repo):
    return repo.create_dossier("SESSION-TEST", "15000")


@pytest.fixture
def conversation(initial_dossier):
    dossier = initial_dossier
    dossier.update(
        {
            "max_budget_tnd": "9000",
            "quantity": 3,
            "dossier_status": "AWAITING_CUSTOMER_CONFIRMATION",
            "security_decision": "authorized",
            "original_message": "FORM-IA-PRO",
            "agent_results": {
                "Voice_Sales": {
                    "offer_id": "FORM-IA-PRO",
                    "reply": "AI course proposal",
                    "intent": "inquiry",
                    "source": "local",
                },
                "Customer_Intelligence": {
                    "interest": "High",
                    "team_size": 3,
                    "confidence": 0.9,
                },
            },
            "presented_quote": build_order("FORM-IA-PRO", 3),
        }
    )
    return dossier


def test_persistence_conversation(repo, conversation):
    saved = repo.save_conversation(conversation)
    reopened_repo = Repository(repo.path)
    retrieved = reopened_repo.get_dossier(saved["dossier_id"])
    assert retrieved == saved
    assert retrieved["max_budget_tnd"] == "9000.000"
    assert retrieved["max_budget_millimes"] == 9000000
    assert retrieved["quantity"] == 3
    assert retrieved["client_balance"] == Decimal("15000.000")
    assert retrieved["dossier_status"] == "AWAITING_CUSTOMER_CONFIRMATION"
    assert retrieved["presented_quote"] == conversation["presented_quote"]
    assert retrieved["agent_results"] == conversation["agent_results"]
    assert retrieved["original_message"] == "FORM-IA-PRO"


def test_removal_old_quote(repo, conversation):
    dossier = repo.save_conversation(conversation)
    dossier.pop("presented_quote")
    dossier["quantity"] = 2
    dossier["agent_results"] = {}
    dossier["original_message"] = "Quantite : 2"
    repo.save_conversation(dossier)
    retrieved = repo.get_dossier(dossier["dossier_id"])
    assert retrieved["quantity"] == 2
    assert "presented_quote" not in retrieved
    assert retrieved["agent_results"] == {}


def test_budget_zero(repo, initial_dossier):
    initial_dossier["max_budget_tnd"] = "0"
    saved = repo.save_conversation(initial_dossier)
    assert saved["max_budget_millimes"] == 0
    assert saved["max_budget_tnd"] == "0.000"


def test_blocking_irreversible_by_conversation(repo, conversation):
    conversation.pop("presented_quote")
    conversation["dossier_status"] = "SECURITY_BLOCKED"
    conversation["security_decision"] = "blocked"
    conversation["alerts"] = [
        {"id": "ALERTE-TEST", "decision": "blocked", "severity": "CRITICAL"}
    ]
    blocked = repo.save_conversation(conversation)
    assert blocked["dossier_status"] == "SECURITY_BLOCKED"
    blocked["dossier_status"] = "AWAITING_CUSTOMER_CONFIRMATION"
    blocked["security_decision"] = "authorized"
    blocked["alerts"] = []
    with pytest.raises(ValueError):
        repo.save_conversation(blocked)
    retrieved = repo.get_dossier(blocked["dossier_id"])
    assert retrieved["dossier_status"] == "SECURITY_BLOCKED"
    assert retrieved["security_decision"] == "blocked"
    assert len(retrieved["alerts"]) == 1


def test_dossier_missing(repo, initial_dossier):
    initial_dossier["dossier_id"] = "DOS-MISSING"
    with pytest.raises(ValueError):
        repo.save_conversation(initial_dossier)


@pytest.mark.parametrize(
    "status",
    [
        "AWAITING_HUMAN_APPROVAL",
        "PAYMENT_SUCCEEDED",
        "SUPERVISOR_DECLINED",
        "SECURITY_BLOCKED",
    ],
)
def test_status_protected(repo, conversation, status):
    with closing(open_connection(repo.path)) as conn:
        with conn:
            conn.execute(
                """
                UPDATE dossiers
                SET dossier_status = ?
                WHERE dossier_id = ?
            """,
                (status, conversation["dossier_id"]),
            )
    with pytest.raises(ValueError):
        repo.save_conversation(conversation)
    retrieved = repo.get_dossier(conversation["dossier_id"])
    assert retrieved["dossier_status"] == status


def test_trip_new_forbidden(repo, conversation):
    dossier = repo.save_conversation(conversation)
    dossier.pop("presented_quote")
    dossier["dossier_status"] = "NEW"
    with pytest.raises(ValueError):
        repo.save_conversation(dossier)
    assert (
        repo.get_dossier(dossier["dossier_id"])["dossier_status"]
        == "AWAITING_CUSTOMER_CONFIRMATION"
    )


@pytest.mark.parametrize(
    "modification",
    [
        {"client_id": "CL-TAMPERED"},
        {"session": "SESSION-TAMPERED"},
        {"client_balance": 999999},
        {"balance_millimes": 999999999},
        {"customer_confirmed": True},
        {"human_approval": {"approved": True}},
        {"confirmed_order": {"offer_id": "FORM-IA-PRO"}},
        {"dossier_status": "AWAITING_HUMAN_APPROVAL"},
        {"dossier_status": "PAYMENT_SUCCEEDED"},
    ],
)
def test_field_sensitive_forbidden(repo, conversation, modification):
    saved = repo.save_conversation(conversation)
    modified_dossier = saved.copy()
    modified_dossier.update(modification)
    with pytest.raises(ValueError):
        repo.save_conversation(modified_dossier)
    retrieved = repo.get_dossier(saved["dossier_id"])
    assert retrieved == saved
    assert retrieved["balance_millimes"] == 15000000


@pytest.mark.parametrize(
    "modification",
    [
        {"max_budget_tnd": "-1"},
        {"max_budget_tnd": "NaN"},
        {"max_budget_tnd": "0.0001"},
        {"quantity": 0},
        {"quantity": 101},
        {"quantity": True},
        {"quantity": 2.5},
        {"clarify_budget": "oui"},
        {"clarify_quantity": 1},
        {"agent_results": []},
        {"agent_results": {"Payment_Agent": {"payment_status": "SUCCESS"}}},
        {"agent_results": {"Voice_Sales": "invalid result"}},
        {"alerts": {}},
        {"alerts": [None]},
        {"original_message": 123},
        {"security_decision": "UNKNOWN"},
        {"agent_results": {"Customer_Intelligence": {"confidence": float("nan")}}},
        {"alerts": [{"decision": "blocked"}]},
    ],
)
def test_data_invalid(repo, initial_dossier, modification):
    before = repo.get_dossier(initial_dossier["dossier_id"])
    initial_dossier.update(modification)
    with pytest.raises(ValueError):
        repo.save_conversation(initial_dossier)
    after = repo.get_dossier(initial_dossier["dossier_id"])
    assert after == before


@pytest.mark.parametrize(
    "modification",
    [
        {"unit_price_tnd": "1"},
        {"total_tnd": "3"},
        {"currency": "EUR"},
        {"quantity": 1},
        {"offer_id": "FORM-CYBER"},
        {"discount": 99},
        {"total_tnd": None},
    ],
)
def test_quote_forged(repo, conversation, modification):
    saved = repo.save_conversation(conversation)
    conversation["presented_quote"].update(modification)
    with pytest.raises(ValueError):
        repo.save_conversation(conversation)
    retrieved = repo.get_dossier(conversation["dossier_id"])
    assert retrieved == saved


@pytest.mark.parametrize(
    "modification",
    [
        {"max_budget_tnd": "8000"},
        {"clarify_budget": True},
        {"clarify_quantity": True},
        {"dossier_status": "NEW"},
        {"agent_results": {"Voice_Sales": {"offer_id": "FORM-CYBER"}}},
    ],
)
def test_quote_context_incompatible(repo, conversation, modification):
    before = repo.get_dossier(conversation["dossier_id"])
    conversation.update(modification)
    with pytest.raises(ValueError):
        repo.save_conversation(conversation)
    after = repo.get_dossier(conversation["dossier_id"])
    assert after == before


def test_rollback_saved(repo, conversation):
    saved = repo.save_conversation(conversation)
    with closing(open_connection(repo.path)) as conn:
        with conn:
            conn.execute("""
                CREATE TRIGGER save_failure
                BEFORE UPDATE ON dossiers
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Simulated failure'
                    );
                END
            """)
    conversation = saved.copy()
    conversation["original_message"] = "New message"
    conversation["max_budget_tnd"] = "12000"
    with pytest.raises(sqlite3.IntegrityError):
        repo.save_conversation(conversation)
    retrieved = repo.get_dossier(conversation["dossier_id"])
    assert retrieved == saved
    assert retrieved["max_budget_millimes"] == 9000000
    assert retrieved["balance_millimes"] == 15000000
