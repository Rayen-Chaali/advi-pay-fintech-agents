import sqlite3
from contextlib import closing

import pytest

from persistence import database_info, initialize_database, open_connection


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "test_advi_pay.sqlite3"
    initialize_database(path)
    return path


@pytest.fixture
def connection(db_path):
    with closing(open_connection(db_path)) as conn:
        yield conn


def add_client(conn, client_id="CL-TEST", balance=15000000):
    conn.execute(
        """
        INSERT INTO clients (
            client_id,
            balance_millimes
        )
        VALUES (?, ?)
    """,
        (client_id, balance),
    )


def add_dossier(conn, dossier_id="DOS-TEST", client_id="CL-TEST", quantity=3):
    conn.execute(
        """
        INSERT INTO dossiers (
            dossier_id,
            client_id,
            session,
            quantity
        )
        VALUES (?, ?, ?, ?)
    """,
        (dossier_id, client_id, "SESSION-TEST", quantity),
    )


def add_order(
    conn,
    order_id="CMD-TEST",
    dossier_id="DOS-TEST",
    quantity=3,
    price=2890000,
    total=8670000,
    currency="TND",
    status="QUOTE",
):
    conn.execute(
        """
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
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (order_id, dossier_id, "FORM-IA-PRO", quantity, price, total, currency, status),
    )


def add_transaction(conn, **modifications):
    data = {
        "transaction_id": "TX-TEST",
        "order_id": "CMD-TEST",
        "idempotency_key": "TEST-KEY",
        "status": "SUCCESS",
        "debit_millimes": 8670000,
        "balance_before_millimes": 15000000,
        "balance_after_millimes": 6330000,
        "currency": "TND",
        "decline_reason": None,
    }
    data.update(modifications)
    conn.execute(
        """
        INSERT INTO transactions (
            transaction_id,
            order_id,
            idempotency_key,
            status,
            debit_millimes,
            balance_before_millimes,
            balance_after_millimes,
            currency,
            decline_reason
        )
        VALUES (
            :transaction_id,
            :order_id,
            :idempotency_key,
            :status,
            :debit_millimes,
            :balance_before_millimes,
            :balance_after_millimes,
            :currency,
            :decline_reason
        )
    """,
        data,
    )


@pytest.fixture
def prepared_order(connection):
    add_client(connection)
    add_dossier(connection)
    add_order(connection)
    connection.commit()
    return connection


def test_initialization_database(db_path):
    assert db_path.exists()
    infos = database_info(db_path)
    assert infos["schema_version"] == 2
    assert infos["integrity"] == "ok"
    assert infos["foreign_keys_enabled"] is True
    assert set(infos["tables"]) == {
        "clients",
        "dossiers",
        "orders",
        "consents",
        "approvals",
        "transactions",
        "alerts",
        "audit",
        "messages",
    }


def test_initialization_repeated(db_path):
    initialize_database(db_path)
    initialize_database(db_path)
    infos = database_info(db_path)
    assert len(infos["tables"]) == 9
    assert infos["schema_version"] == 2


def test_unsupported_schema_version(db_path, connection):
    connection.execute("PRAGMA user_version = 99")
    connection.commit()
    with pytest.raises(RuntimeError):
        initialize_database(db_path)


def test_initialization_atomic(tmp_path):
    path = tmp_path / "incomplete_schema.sqlite3"
    with closing(open_connection(path)) as conn:
        conn.execute("CREATE TABLE orders (id TEXT)")
        conn.commit()
    with pytest.raises(sqlite3.OperationalError):
        initialize_database(path)
    infos = database_info(path)
    assert infos["schema_version"] == 0
    assert infos["tables"] == ["orders"]


def test_foreign_keys_enabled_on_new_connections(db_path):
    with closing(open_connection(db_path)) as conn:
        value = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert value == 1


def test_persistence_client(db_path):
    with closing(open_connection(db_path)) as conn:
        add_client(conn)
        conn.commit()
    with closing(open_connection(db_path)) as conn:
        client = conn.execute(
            """
            SELECT *
            FROM clients
            WHERE client_id = ?
        """,
            ("CL-TEST",),
        ).fetchone()
        assert client is not None
        assert client["balance_millimes"] == 15000000


@pytest.mark.parametrize("balance", [-1, 1000.5, None, 1000000000000001])
def test_balance_invalid(connection, balance):
    with pytest.raises(sqlite3.IntegrityError):
        add_client(connection, balance=balance)


def test_balance_zero(connection):
    add_client(connection, balance=0)
    client = connection.execute("SELECT balance_millimes FROM clients").fetchone()
    assert client["balance_millimes"] == 0


@pytest.mark.parametrize("quantity", [0, -1, 101, 2.5, None])
def test_quantity_dossier_invalid(connection, quantity):
    add_client(connection)
    with pytest.raises(sqlite3.IntegrityError):
        add_dossier(connection, quantity=quantity)


@pytest.mark.parametrize("quantity", [0, -1, 101, 2.5, None])
def test_quantity_order_invalid(connection, quantity):
    add_client(connection)
    add_dossier(connection)
    with pytest.raises(sqlite3.IntegrityError):
        add_order(connection, quantity=quantity)


@pytest.mark.parametrize(
    "modification",
    [
        {"total": 1},
        {"price": 0, "total": 0},
        {"currency": "EUR"},
        {"status": "UNKNOWN"},
    ],
)
def test_order_invalid(connection, modification):
    add_client(connection)
    add_dossier(connection)
    with pytest.raises(sqlite3.IntegrityError):
        add_order(connection, **modification)


def test_order_valid(prepared_order):
    order = prepared_order.execute("SELECT * FROM orders").fetchone()
    assert order["quantity"] == 3
    assert order["currency"] == "TND"
    assert order["total_millimes"] == 8670000


def test_dossier_client_missing(connection):
    with pytest.raises(sqlite3.IntegrityError):
        add_dossier(connection, client_id="CLIENT-MISSING")


def test_order_dossier_missing(connection):
    with pytest.raises(sqlite3.IntegrityError):
        add_order(connection, dossier_id="DOSSIER-MISSING")


def test_transaction_order_missing(connection):
    with pytest.raises(sqlite3.IntegrityError):
        add_transaction(connection, order_id="COMMANDE-MISSING")


def test_deletion_client_reference(prepared_order):
    with pytest.raises(sqlite3.IntegrityError):
        prepared_order.execute(
            """
            DELETE FROM clients
            WHERE client_id = ?
        """,
            ("CL-TEST",),
        )


def test_consent_empty(prepared_order):
    with pytest.raises(sqlite3.IntegrityError):
        prepared_order.execute(
            """
            INSERT INTO consents (
                order_id,
                confirmation_text,
                snapshot_json
            )
            VALUES (?, ?, ?)
        """,
            ("CMD-TEST", "   ", "{}"),
        )


def test_approval_invalid(prepared_order):
    with pytest.raises(sqlite3.IntegrityError):
        prepared_order.execute(
            """
            INSERT INTO approvals (
                order_id,
                operator_id,
                decision,
                snapshot_json
            )
            VALUES (?, ?, ?, ?)
        """,
            ("CMD-TEST", "TEST-OPERATOR", "UNKNOWN", "{}"),
        )


def test_transaction_valid(prepared_order):
    add_transaction(prepared_order)
    transaction = prepared_order.execute("SELECT * FROM transactions").fetchone()
    assert transaction["status"] == "SUCCESS"
    assert transaction["debit_millimes"] == 8670000
    assert transaction["balance_after_millimes"] == 6330000


@pytest.mark.parametrize(
    "modification",
    [
        {"debit_millimes": -1},
        {"balance_before_millimes": -1},
        {"balance_after_millimes": -1},
        {"balance_after_millimes": 100},
        {"currency": "USD"},
        {"status": "UNKNOWN"},
        {"decline_reason": "INCONSISTENT"},
        {"debit_millimes": 0, "balance_after_millimes": 15000000},
        {"status": "DECLINED", "decline_reason": "INSUFFICIENT_FUNDS"},
        {
            "status": "DECLINED",
            "debit_millimes": 0,
            "balance_after_millimes": 15000000,
            "decline_reason": None,
        },
    ],
)
def test_transaction_invalid(prepared_order, modification):
    with pytest.raises(sqlite3.IntegrityError):
        add_transaction(prepared_order, **modification)


def test_key_idempotence_unique(prepared_order):
    conn = prepared_order
    add_transaction(conn)
    add_order(conn, order_id="CMD-TEST-2", status="CONFIRMED")
    with pytest.raises(sqlite3.IntegrityError):
        add_transaction(
            conn,
            transaction_id="TX-TEST-2",
            order_id="CMD-TEST-2",
            idempotency_key="TEST-KEY",
        )


def test_double_transaction_successful(prepared_order):
    conn = prepared_order
    add_transaction(conn)
    with pytest.raises(sqlite3.IntegrityError):
        add_transaction(conn, transaction_id="TX-TEST-2", idempotency_key="TEST-KEY-2")


def test_transaction_declined_without_debit(prepared_order):
    conn = prepared_order
    add_transaction(
        conn,
        status="DECLINED",
        debit_millimes=0,
        balance_after_millimes=15000000,
        decline_reason="INSUFFICIENT_FUNDS",
    )
    transaction = conn.execute("SELECT * FROM transactions").fetchone()
    assert transaction["status"] == "DECLINED"
    assert transaction["debit_millimes"] == 0
    assert (
        transaction["balance_before_millimes"] == transaction["balance_after_millimes"]
    )
