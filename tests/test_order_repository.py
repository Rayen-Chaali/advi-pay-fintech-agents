import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal

import pytest

from order import build_order
from order_repository import OrderRepository
from persistence import open_connection
from repository import Repository


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "commandes_test.sqlite3")


@pytest.fixture
def orders(repo):
    return OrderRepository(repo)


@pytest.fixture
def dossier(repo):
    dossier = repo.create_dossier("SESSION-TEST", "15000")
    dossier.update(
        {
            "max_budget_tnd": "12000",
            "quantity": 3,
            "dossier_status": "AWAITING_CUSTOMER_CONFIRMATION",
            "security_decision": "authorized",
            "agent_results": {"Voice_Sales": {"offer_id": "FORM-IA-PRO"}},
            "presented_quote": build_order("FORM-IA-PRO", 3),
        }
    )
    return repo.save_conversation(dossier)


def run_sql(repo, sql, parameters=()):
    with closing(open_connection(repo.path)) as conn:
        with conn:
            conn.execute(sql, parameters)


def test_creation_order(repo, orders, dossier):
    order = orders.sync_quote(dossier["dossier_id"])
    assert order["order_id"].startswith("CMD-")
    assert order["dossier_id"] == dossier["dossier_id"]
    assert order["offer_id"] == "FORM-IA-PRO"
    assert order["quantity"] == 3
    assert order["unit_price_millimes"] == 2890000
    assert order["total_millimes"] == 8670000
    assert order["total_tnd"] == Decimal("8670.000")
    assert order["currency"] == "TND"
    assert order["status"] == "QUOTE"
    retrieved = repo.get_dossier(dossier["dossier_id"])
    assert retrieved["balance_millimes"] == 15000000


def test_sync_idempotent(orders, dossier):
    identifier = dossier["dossier_id"]
    first_record = orders.sync_quote(identifier)
    for _ in range(5):
        following = orders.sync_quote(identifier)
        assert following == first_record
    assert len(orders.list_orders(identifier)) == 1


@pytest.mark.parametrize(
    "offer_id, quantity, total",
    [("FORM-IA-PRO", 4, 11560000), ("FORM-CYBER", 3, 9600000)],
)
def test_replacement_quote(repo, orders, dossier, offer_id, quantity, total):
    identifier = dossier["dossier_id"]
    previous = orders.sync_quote(identifier)
    dossier["quantity"] = quantity
    dossier["agent_results"]["Voice_Sales"]["offer_id"] = offer_id
    dossier["presented_quote"] = build_order(offer_id, quantity)
    repo.save_conversation(dossier)
    replacement = orders.sync_quote(identifier)
    retrieved = orders.get_order(previous["order_id"])
    assert retrieved["status"] == "CANCELLED"
    assert replacement["status"] == "QUOTE"
    assert replacement["offer_id"] == offer_id
    assert replacement["quantity"] == quantity
    assert replacement["total_millimes"] == total
    assert replacement["order_id"] != previous["order_id"]
    history = orders.list_orders(identifier)
    assert len(history) == 2
    active = [order for order in history if order["status"] == "QUOTE"]
    assert len(active) == 1


def test_withdrawal_quote(repo, orders, dossier):
    identifier = dossier["dossier_id"]
    order = orders.sync_quote(identifier)
    dossier.pop("presented_quote")
    repo.save_conversation(dossier)
    assert orders.sync_quote(identifier) is None
    retrieved = orders.get_order(order["order_id"])
    assert retrieved["status"] == "CANCELLED"
    assert repo.get_dossier(identifier)["balance_millimes"] == 15000000


def test_dossier_without_quote(repo, orders):
    dossier = repo.create_dossier("SESSION-VIDE", 5000)
    identifier = dossier["dossier_id"]
    assert orders.sync_quote(identifier) is None
    assert orders.list_orders(identifier) == []


def test_persistence_order(repo, orders, dossier):
    order = orders.sync_quote(dossier["dossier_id"])
    reopened_repo = Repository(repo.path)
    reopened_service = OrderRepository(reopened_repo)
    retrieved = reopened_service.get_order(order["order_id"])
    assert retrieved == order


def test_identifiers_missing(orders):
    with pytest.raises(ValueError):
        orders.sync_quote("DOS-MISSING")
    assert orders.get_order("CMD-MISSING") is None
    assert orders.list_orders("DOS-MISSING") == []


def test_isolation_of_orders(repo, orders, dossier):
    order = orders.sync_quote(dossier["dossier_id"])
    other = repo.create_dossier("AUTRE-SESSION", 5000)
    assert orders.list_orders(other["dossier_id"]) == []
    assert orders.list_orders(dossier["dossier_id"]) == [order]


def test_dossier_blocked(repo, orders, dossier):
    dossier.pop("presented_quote")
    dossier["dossier_status"] = "SECURITY_BLOCKED"
    dossier["security_decision"] = "blocked"
    repo.save_conversation(dossier)
    with pytest.raises(ValueError):
        orders.sync_quote(dossier["dossier_id"])
    assert orders.list_orders(dossier["dossier_id"]) == []


def test_authorization_security_missing(repo, orders, dossier):
    dossier["security_decision"] = None
    repo.save_conversation(dossier)
    with pytest.raises(ValueError):
        orders.sync_quote(dossier["dossier_id"])
    assert orders.list_orders(dossier["dossier_id"]) == []


@pytest.mark.parametrize(
    "status",
    [
        "AWAITING_HUMAN_APPROVAL",
        "PAYMENT_SUCCEEDED",
        "SUPERVISOR_DECLINED",
        "SECURITY_BLOCKED",
    ],
)
def test_status_dossier_forbidden(repo, orders, dossier, status):
    run_sql(
        repo,
        """
        UPDATE dossiers
        SET dossier_status = ?
        WHERE dossier_id = ?
    """,
        (status, dossier["dossier_id"]),
    )
    with pytest.raises(ValueError):
        orders.sync_quote(dossier["dossier_id"])
    assert orders.list_orders(dossier["dossier_id"]) == []


@pytest.mark.parametrize("status", ["CONFIRMED", "APPROVED", "PAID", "DECLINED"])
def test_order_committed_not_editable(repo, orders, dossier, status):
    order = orders.sync_quote(dossier["dossier_id"])
    run_sql(
        repo,
        """
        UPDATE orders
        SET status = ?
        WHERE order_id = ?
    """,
        (status, order["order_id"]),
    )
    with pytest.raises(ValueError):
        orders.sync_quote(dossier["dossier_id"])
    retrieved = orders.get_order(order["order_id"])
    assert retrieved["status"] == status
    assert len(orders.list_orders(dossier["dossier_id"])) == 1


@pytest.mark.parametrize("commitment", ["consent", "approval", "transaction"])
def test_commitment_existing(repo, orders, dossier, commitment):
    order = orders.sync_quote(dossier["dossier_id"])
    identifier = order["order_id"]
    if commitment == "consent":
        run_sql(
            repo,
            """
            INSERT INTO consents (
                order_id,
                confirmation_text,
                snapshot_json
            )
            VALUES (?, ?, ?)
        """,
            (identifier, "Je confirme la commande", "{}"),
        )
    elif commitment == "approval":
        run_sql(
            repo,
            """
            INSERT INTO approvals (
                order_id,
                operator_id,
                decision,
                snapshot_json
            )
            VALUES (?, ?, ?, ?)
        """,
            (identifier, "TEST-OPERATOR", "APPROVED", "{}"),
        )
    else:
        run_sql(
            repo,
            """
            INSERT INTO transactions (
                transaction_id,
                order_id,
                idempotency_key,
                status,
                debit_millimes,
                balance_before_millimes,
                balance_after_millimes,
                decline_reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                "TX-TEST",
                identifier,
                "TEST-KEY",
                "DECLINED",
                0,
                15000000,
                15000000,
                "REFUS-TEST",
            ),
        )
    with pytest.raises(ValueError):
        orders.sync_quote(dossier["dossier_id"])
    assert orders.get_order(identifier)["status"] == "QUOTE"


def test_multiple_quote_active(repo, orders, dossier):
    order = orders.sync_quote(dossier["dossier_id"])
    duplicate = """
        INSERT INTO orders (
            order_id,
            dossier_id,
            offer_id,
            quantity,
            unit_price_millimes,
            total_millimes,
            currency,
            status
        )
        SELECT
            ?,
            dossier_id,
            offer_id,
            quantity,
            unit_price_millimes,
            total_millimes,
            currency,
            status
        FROM orders
        WHERE order_id = ?
    """
    args = ("DUPLICATE", order["order_id"])
    with pytest.raises(sqlite3.IntegrityError):
        run_sql(repo, duplicate, args)
    # Simulate a damaged legacy database in this temporary fixture.
    run_sql(repo, "DROP INDEX single_open_order")
    run_sql(repo, duplicate, args)
    with pytest.raises(ValueError):
        orders.sync_quote(dossier["dossier_id"])


def test_rollback_replacement(repo, orders, dossier):
    identifier = dossier["dossier_id"]
    previous = orders.sync_quote(identifier)
    dossier["quantity"] = 4
    dossier["presented_quote"] = build_order("FORM-IA-PRO", 4)
    repo.save_conversation(dossier)
    run_sql(
        repo,
        """
        CREATE TRIGGER order_failure
        BEFORE INSERT ON orders
        BEGIN
            SELECT RAISE(
                ABORT,
                'Simulated failure'
            );
        END
    """,
    )
    with pytest.raises(sqlite3.IntegrityError):
        orders.sync_quote(identifier)
    retrieved = orders.get_order(previous["order_id"])
    assert retrieved == {**previous, "status": "CANCELLED"}
    assert repo.get_dossier(identifier)["quantity"] == 4
    assert len(orders.list_orders(identifier)) == 1
    assert repo.get_dossier(identifier)["balance_millimes"] == 15000000


@pytest.mark.parametrize(
    "inconsistency", ["tampered_price", "insufficient_budget", "inconsistent_quantity"]
)
def test_data_stored_invalid(repo, orders, dossier, inconsistency):
    identifier = dossier["dossier_id"]
    if inconsistency == "tampered_price":
        with closing(open_connection(repo.path)) as conn:
            with conn:
                row = conn.execute(
                    """
                    SELECT data_json
                    FROM dossiers
                    WHERE dossier_id = ?
                """,
                    (identifier,),
                ).fetchone()
                data = json.loads(row["data_json"])
                data["presented_quote"]["unit_price_tnd"] = "1"
                conn.execute(
                    """
                    UPDATE dossiers
                    SET data_json = ?
                    WHERE dossier_id = ?
                """,
                    (json.dumps(data), identifier),
                )
    elif inconsistency == "insufficient_budget":
        run_sql(
            repo,
            """
            UPDATE dossiers
            SET max_budget_millimes = ?
            WHERE dossier_id = ?
        """,
            (1000000, identifier),
        )
    else:
        run_sql(
            repo,
            """
            UPDATE dossiers
            SET quantity = ?
            WHERE dossier_id = ?
        """,
            (5, identifier),
        )
    with pytest.raises(ValueError):
        orders.sync_quote(identifier)
    assert orders.list_orders(identifier) == []
    assert repo.get_dossier(identifier)["balance_millimes"] == 15000000


def test_syncs_concurrent(orders, dossier):
    identifier = dossier["dossier_id"]

    def sync(_):
        return orders.sync_quote(identifier)

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(sync, range(8)))
    identifiers = {order["order_id"] for order in results}
    assert len(identifiers) == 1
    assert len(orders.list_orders(identifier)) == 1


@pytest.mark.parametrize(
    "change", ["remove", "replace", "block", "lose_clearance", "same"]
)
def test_quote_invalidation_at_save(repo, orders, dossier, change):
    quote = orders.sync_quote(dossier["dossier_id"])
    if change == "replace":
        dossier["quantity"] = 2
        dossier["presented_quote"] = build_order("FORM-IA-PRO", 2)
    elif change == "lose_clearance":
        dossier["security_decision"] = None
    elif change == "same":
        dossier["original_message"] = "What is the price?"
    else:
        dossier.pop("presented_quote")
        if change == "block":
            dossier.update(
                dossier_status="SECURITY_BLOCKED", security_decision="blocked"
            )
    repo.save_conversation(dossier)
    expected = "QUOTE" if change == "same" else "CANCELLED"
    assert orders.get_order(quote["order_id"])["status"] == expected


def test_failed_dossier_update_restores_quote(repo, orders, dossier):
    quote = orders.sync_quote(dossier["dossier_id"])
    run_sql(
        repo,
        """CREATE TRIGGER simulated_failure BEFORE UPDATE ON dossiers
                    BEGIN SELECT RAISE(ABORT,'simulated failure'); END""",
    )
    modified = dossier.copy()
    modified.pop("presented_quote")
    with pytest.raises(sqlite3.IntegrityError):
        repo.save_conversation(modified)
    assert orders.get_order(quote["order_id"]) == quote
    assert repo.get_dossier(dossier["dossier_id"]) == dossier


def test_stale_writer_cannot_cancel_current_quote(repo, orders, dossier):
    quote = orders.sync_quote(dossier["dossier_id"])
    current = repo.save_conversation(dossier)
    dossier.pop("presented_quote")
    with pytest.raises(ValueError, match="Stale conversation"):
        repo.save_conversation(dossier)
    assert repo.get_dossier(current["dossier_id"]) == current
    assert orders.get_order(quote["order_id"]) == quote
