import json
import sqlite3
from contextlib import closing
from pathlib import Path

from migration_v1 import migrate

DATABASE_PATH = Path(__file__).resolve().parent / "data" / "advi_pay.sqlite3"
SCHEMA_VERSION = 2
SCHEMA_SQL = (
    """
        CREATE TABLE clients (
            client_id TEXT PRIMARY KEY NOT NULL,
            balance_millimes INTEGER NOT NULL
                CHECK (
                    typeof(balance_millimes) = 'integer'
                    AND balance_millimes >= 0
                    AND balance_millimes <= 1000000000000000
                ),
            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP
        )
    """,
    """
        CREATE TABLE dossiers (
            dossier_id TEXT PRIMARY KEY NOT NULL,
            client_id TEXT NOT NULL,
            session TEXT NOT NULL,
            dossier_status TEXT NOT NULL
                DEFAULT 'NEW' CHECK (dossier_status IN (
                    'NEW','AWAITING_CUSTOMER_CONFIRMATION','SECURITY_BLOCKED','AWAITING_HUMAN_APPROVAL',
                    'APPROVED','PAYMENT_SUCCEEDED','PAYMENT_DECLINED','SUPERVISOR_DECLINED','LEGACY_LOCKED')),
            version INTEGER NOT NULL DEFAULT 0 CHECK(typeof(version)='integer' AND version>=0),
            owner_digest TEXT UNIQUE CHECK(owner_digest IS NULL OR length(owner_digest)=64),
            max_budget_millimes INTEGER
                CHECK (
                    max_budget_millimes IS NULL
                    OR (
                        typeof(max_budget_millimes) = 'integer'
                        AND max_budget_millimes BETWEEN 0 AND 1000000000000000
                    )
                ),
            quantity INTEGER NOT NULL DEFAULT 1
                CHECK (
                    typeof(quantity) = 'integer'
                    AND quantity BETWEEN 1 AND 100
                ),
            data_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(data_json)),
            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (client_id)
                REFERENCES clients(client_id)
                ON DELETE RESTRICT
        )
    """,
    """
        CREATE TABLE orders (
            order_id TEXT PRIMARY KEY NOT NULL,
            dossier_id TEXT NOT NULL,
            offer_id TEXT NOT NULL,
            quantity INTEGER NOT NULL
                CHECK (
                    typeof(quantity) = 'integer'
                    AND quantity BETWEEN 1 AND 100
                ),
            unit_price_millimes INTEGER NOT NULL
                CHECK (
                    typeof(unit_price_millimes) = 'integer'
                    AND unit_price_millimes > 0
                    AND unit_price_millimes <= 1000000000000000
                ),
            total_millimes INTEGER NOT NULL
                CHECK (
                    typeof(total_millimes) = 'integer'
                    AND total_millimes =
                        unit_price_millimes * quantity
                ),
            currency TEXT NOT NULL DEFAULT 'TND'
                CHECK (currency = 'TND'),
            status TEXT NOT NULL DEFAULT 'QUOTE'
                CHECK (
                    status IN (
                        'QUOTE',
                        'CONFIRMED',
                        'APPROVED',
                        'CANCELLED',
                        'PAID',
                        'DECLINED'
                    )
                ),
            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (dossier_id)
                REFERENCES dossiers(dossier_id)
                ON DELETE RESTRICT
        )
    """,
    """
        CREATE TABLE consents (
            order_id TEXT PRIMARY KEY NOT NULL,
            confirmation_text TEXT NOT NULL
                CHECK (length(trim(confirmation_text)) > 0),
            snapshot_json TEXT NOT NULL CHECK(json_valid(snapshot_json)),
            confirmed_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (order_id)
                REFERENCES orders(order_id)
                ON DELETE RESTRICT
        )
    """,
    """
        CREATE TABLE approvals (
            order_id TEXT PRIMARY KEY NOT NULL,
            operator_id TEXT NOT NULL CHECK(length(trim(operator_id))>0),
            decision TEXT NOT NULL
                CHECK (
                    decision IN ('APPROVED', 'DECLINED')
                ),
            snapshot_json TEXT NOT NULL CHECK(json_valid(snapshot_json)),
            reviewed_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (order_id)
                REFERENCES orders(order_id)
                ON DELETE RESTRICT
        )
    """,
    """
        CREATE TABLE transactions (
            transaction_id TEXT PRIMARY KEY NOT NULL,
            order_id TEXT NOT NULL,
            idempotency_key TEXT NOT NULL UNIQUE CHECK(length(trim(idempotency_key)) BETWEEN 1 AND 128),
            status TEXT NOT NULL
                CHECK (
                    status IN ('SUCCESS', 'DECLINED')
                ),
            debit_millimes INTEGER NOT NULL
                CHECK (
                    typeof(debit_millimes) = 'integer'
                    AND debit_millimes >= 0
                ),
            balance_before_millimes INTEGER NOT NULL
                CHECK (
                    typeof(balance_before_millimes) = 'integer'
                    AND balance_before_millimes >= 0
                ),
            balance_after_millimes INTEGER NOT NULL
                CHECK (
                    typeof(balance_after_millimes) = 'integer'
                    AND balance_after_millimes >= 0
                ),
            currency TEXT NOT NULL DEFAULT 'TND'
                CHECK (currency = 'TND'),
            decline_reason TEXT,
            processed_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            CHECK (
                balance_after_millimes =
                    balance_before_millimes
                    - debit_millimes
            ),
            CHECK (
                (
                    status = 'SUCCESS'
                    AND debit_millimes > 0
                    AND decline_reason IS NULL
                )
                OR
                (
                    status = 'DECLINED'
                    AND debit_millimes = 0
                    AND decline_reason IS NOT NULL
                )
            ),
            FOREIGN KEY (order_id)
                REFERENCES orders(order_id)
                ON DELETE RESTRICT
        )
    """,
    """
        CREATE TABLE alerts (
            alert_id TEXT PRIMARY KEY NOT NULL,
            dossier_id TEXT NOT NULL,
            alert_code TEXT NOT NULL,
            severity TEXT NOT NULL,
            decision TEXT NOT NULL,
            details_json TEXT NOT NULL,
            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (dossier_id)
                REFERENCES dossiers(dossier_id)
                ON DELETE RESTRICT
        )
    """,
    """
        CREATE TABLE audit (
            event_id INTEGER PRIMARY KEY,
            dossier_id TEXT,
            event_type TEXT NOT NULL,
            details_json TEXT NOT NULL,
            occurred_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (dossier_id)
                REFERENCES dossiers(dossier_id)
                ON DELETE RESTRICT
        )
    """,
    """
        CREATE INDEX idx_v2_dossiers_client
        ON dossiers(client_id)
    """,
    """
        CREATE INDEX idx_orders_dossier
        ON orders(dossier_id)
    """,
    """
        CREATE INDEX idx_transactions_order
        ON transactions(order_id)
    """,
    """
        CREATE INDEX idx_alerts_dossier
        ON alerts(dossier_id)
    """,
    """
        CREATE INDEX idx_v2_audit_dossier
        ON audit(dossier_id)
    """,
    """
        CREATE UNIQUE INDEX unique_successful_payment
        ON transactions(order_id)
        WHERE status = 'SUCCESS'
    """,
    """CREATE TABLE messages (
        dossier_id TEXT NOT NULL REFERENCES dossiers(dossier_id),
        version INTEGER NOT NULL,
        customer_text TEXT NOT NULL,
        reply TEXT NOT NULL,
        PRIMARY KEY(dossier_id,version)
    )""",
    "CREATE UNIQUE INDEX single_open_order ON orders(dossier_id) WHERE status = 'QUOTE'",
    """CREATE TRIGGER immutable_order BEFORE UPDATE OF
       order_id,dossier_id,offer_id,quantity,unit_price_millimes,total_millimes,currency
       ON orders BEGIN SELECT RAISE(ABORT,'Order terms are immutable'); END""",
    """CREATE TRIGGER checked_debit BEFORE UPDATE OF balance_millimes ON clients
       WHEN NOT EXISTS (
           SELECT 1 FROM transactions t JOIN orders o USING(order_id)
           JOIN dossiers d USING(dossier_id)
           JOIN approvals a USING(order_id)
           JOIN consents c USING(order_id)
           WHERE d.client_id=OLD.client_id AND d.dossier_status='APPROVED'
             AND o.status='APPROVED' AND a.decision='APPROVED'
             AND c.snapshot_json=a.snapshot_json AND t.status='SUCCESS'
             AND t.debit_millimes=o.total_millimes AND t.balance_before_millimes=OLD.balance_millimes
             AND t.balance_after_millimes=NEW.balance_millimes
       ) BEGIN SELECT RAISE(ABORT,'Unauthorized balance change'); END""",
)


def audit(
    conn: sqlite3.Connection,
    dossier_id: str,
    event: str,
    *,
    order_id: str | None = None,
    transaction_id: str | None = None,
) -> None:
    if not conn.in_transaction:
        raise RuntimeError("Audit requires an active transaction")
    details = {
        k: v
        for k, v in {"order_id": order_id, "transaction_id": transaction_id}.items()
        if v
    }
    conn.execute(
        "INSERT INTO audit(dossier_id,event_type,details_json) VALUES (?,?,?)",
        (dossier_id, event, json.dumps(details)),
    )


def open_connection(path=DATABASE_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=5.0)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection
    except Exception:
        connection.close()
        raise


def initialize_database(path=DATABASE_PATH):
    path = Path(path)
    with closing(open_connection(path)) as connection:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version == SCHEMA_VERSION:
                return path
            if version == 0:
                for instruction in SCHEMA_SQL:
                    connection.execute(instruction)
            elif version == 1:
                migrate(connection, SCHEMA_SQL)
            else:
                raise RuntimeError(f"Unsupported SQLite schema version {version}")
            connection.execute("PRAGMA user_version = 2")
    return path


def database_info(path=DATABASE_PATH):
    with closing(open_connection(path)) as connection:
        tables = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        return {
            "schema_version": version,
            "tables": [table["name"] for table in tables],
            "integrity": integrity,
            "foreign_keys_enabled": foreign_keys == 1,
        }


if __name__ == "__main__":
    path = initialize_database()
    info = database_info()
    print("SQLite database", path)
    print("Schema version", info["schema_version"])
    print("Integrity", info["integrity"])
    print("Foreign keys", info["foreign_keys_enabled"])
    print("\nAvailable tables")
    for table in info["tables"]:
        print("-", table)
    print("\nInitialization complete")
