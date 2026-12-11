import json
import uuid
from contextlib import closing
from pathlib import Path

from consent import valid_snapshot
from money import millimes_to_tnd, tnd_to_millimes
from order_consistency import insert_quote, protect_orders
from persistence import DATABASE_PATH, audit, initialize_database, open_connection
from quantity import valid_quantity

CONVERSATION_STATUSES = {"NEW", "AWAITING_CUSTOMER_CONFIRMATION", "SECURITY_BLOCKED"}
CONVERSATION_FIELDS = {
    "agent_results",
    "alerts",
    "original_message",
    "security_decision",
    "clarify_budget",
    "clarify_quantity",
    "presented_quote",
}


def validate_id(value):
    if not isinstance(value, str):
        raise ValueError("Invalid identifier.")
    value = value.strip()
    if not value or len(value) > 128:
        raise ValueError("Invalid identifier length.")
    return value


def new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex.upper()}"


DOSSIER_QUERY = """
    SELECT
        d.dossier_id,
        d.version,
        d.client_id,
        d.session,
        d.dossier_status,
        d.max_budget_millimes,
        d.quantity,
        d.data_json,
        d.created_at,
        d.updated_at,
        c.balance_millimes
    FROM dossiers AS d
    INNER JOIN clients AS c
        ON c.client_id = d.client_id
"""


def validate_conversation(dossier):
    if not isinstance(dossier, dict):
        raise ValueError("Invalid dossier.")
    status = dossier.get("dossier_status")
    if not isinstance(status, str) or status not in CONVERSATION_STATUSES:
        raise ValueError("Invalid conversation status.")
    if dossier.get("customer_confirmed", False) is not False:
        raise ValueError("Consent requires a separate operation.")
    if dossier.get("human_approval", False) is not False:
        raise ValueError("Approval requires a separate operation.")
    if dossier.get("confirmed_order") is not None:
        raise ValueError("Cannot save a confirmed order here.")
    budget = dossier.get("max_budget_tnd")
    budget_millimes = tnd_to_millimes(budget) if budget is not None else None
    quantity = dossier.get("quantity")
    if not valid_quantity(quantity):
        raise ValueError("Invalid quantity.")
    clarify_budget = dossier.get("clarify_budget", False)
    clarify_quantity = dossier.get("clarify_quantity", False)
    if type(clarify_budget) is not bool or type(clarify_quantity) is not bool:
        raise ValueError("Invalid clarification flag.")
    agents = dossier.get("agent_results", {})
    if not isinstance(agents, dict):
        raise ValueError("Invalid agents.")
    allowed_agents = {"Voice_Sales", "Customer_Intelligence"}
    if not set(agents).issubset(allowed_agents):
        raise ValueError("Unauthorized agent.")
    if not all(isinstance(value, dict) for value in agents.values()):
        raise ValueError("Invalid agent result.")
    alerts = dossier.get("alerts", [])
    if not isinstance(alerts, list) or not all(
        isinstance(alert, dict) for alert in alerts
    ):
        raise ValueError("Invalid alerts.")
    message = dossier.get("original_message")
    if message is not None and (not isinstance(message, str)):
        raise ValueError("Invalid message.")
    decision = dossier.get("security_decision")
    if decision not in (None, "authorized", "blocked"):
        raise ValueError("Invalid security decision.")
    blocking_alert = any(alert.get("decision") == "blocked" for alert in alerts)
    if status == "SECURITY_BLOCKED":
        if decision != "blocked":
            raise ValueError("Inconsistent security state.")
    elif decision == "blocked" or blocking_alert:
        raise ValueError("Blocked dossiers cannot remain active.")
    quote = dossier.get("presented_quote")
    if quote is not None:
        if (
            clarify_budget
            or clarify_quantity
            or status != "AWAITING_CUSTOMER_CONFIRMATION"
        ):
            raise ValueError("Quote incompatible with dossier.")
        offer_id = agents.get("Voice_Sales", {}).get("offer_id")
        if not valid_snapshot(quote, offer_id, quantity):
            raise ValueError("Invalid provisional quote.")
        total = tnd_to_millimes(quote["total_tnd"])
        if budget_millimes is not None and total > budget_millimes:
            raise ValueError("Quote exceeds budget.")
    data = {
        "agent_results": agents,
        "alerts": alerts,
        "original_message": message,
        "security_decision": decision,
        "clarify_budget": clarify_budget,
        "clarify_quantity": clarify_quantity,
    }
    if quote is not None:
        data["presented_quote"] = quote
    try:
        data_json = json.dumps(data, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("Invalid conversation data.") from error
    return {
        "dossier_status": status,
        "max_budget_millimes": budget_millimes,
        "quantity": quantity,
        "data_json": data_json,
    }


class Repository:
    def __init__(self, path=DATABASE_PATH):
        self.path = Path(path)
        initialize_database(self.path)

    @staticmethod
    def _to_dossier(row):
        if row is None:
            return None
        budget = row["max_budget_millimes"]
        data = json.loads(row["data_json"])
        if not isinstance(data, dict):
            raise ValueError("Invalid stored data.")
        result = {
            "version": row["version"],
            "dossier_id": row["dossier_id"],
            "client_id": row["client_id"],
            "session": row["session"],
            "dossier_status": row["dossier_status"],
            "balance_millimes": row["balance_millimes"],
            "client_balance": millimes_to_tnd(row["balance_millimes"]),
            "max_budget_millimes": budget,
            "max_budget_tnd": str(millimes_to_tnd(budget))
            if budget is not None
            else None,
            "quantity": row["quantity"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "agent_results": {},
            "alerts": [],
            "clarify_budget": False,
            "clarify_quantity": False,
        }
        for field in CONVERSATION_FIELDS:
            if field in data:
                result[field] = data[field]
        return result

    def create_dossier(self, session_id, opening_balance, *, owner_digest=None):
        session_id = validate_id(session_id)
        balance_millimes = tnd_to_millimes(opening_balance)
        client_id = new_id("CL")
        dossier_id = new_id("DOS")
        with closing(open_connection(self.path)) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO clients (
                        client_id,
                        balance_millimes
                    )
                    VALUES (?, ?)
                """,
                    (client_id, balance_millimes),
                )
                conn.execute(
                    """
                    INSERT INTO dossiers (
                        dossier_id,
                        client_id,
                        session,
                        dossier_status,
                        quantity,owner_digest
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """,
                    (dossier_id, client_id, session_id, "NEW", 1, owner_digest),
                )
                audit(conn, dossier_id, "DOSSIER_CREATED")
                row = conn.execute(
                    DOSSIER_QUERY + " WHERE d.dossier_id = ?", (dossier_id,)
                ).fetchone()
                result = self._to_dossier(row)
        return result

    def get_dossier(self, dossier_id):
        dossier_id = validate_id(dossier_id)
        with closing(open_connection(self.path)) as conn:
            row = conn.execute(
                DOSSIER_QUERY + " WHERE d.dossier_id = ?", (dossier_id,)
            ).fetchone()
        return self._to_dossier(row)

    def get_client(self, client_id):
        client_id = validate_id(client_id)
        with closing(open_connection(self.path)) as conn:
            row = conn.execute(
                """
                SELECT *
                FROM clients
                WHERE client_id = ?
            """,
                (client_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "client_id": row["client_id"],
            "balance_millimes": row["balance_millimes"],
            "client_balance": millimes_to_tnd(row["balance_millimes"]),
            "created_at": row["created_at"],
        }

    def save_conversation(self, dossier, *, sync_quote=False):
        data = validate_conversation(dossier)
        dossier_id = validate_id(dossier.get("dossier_id"))
        with closing(open_connection(self.path)) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    DOSSIER_QUERY + " WHERE d.dossier_id = ?", (dossier_id,)
                ).fetchone()
                if row is None:
                    raise ValueError("Dossier does not exist.")
                if (
                    dossier.get("client_id") != row["client_id"]
                    or dossier.get("session") != row["session"]
                ):
                    raise ValueError("Dossier identity mismatch.")
                if "client_balance" in dossier:
                    submitted_balance = tnd_to_millimes(dossier["client_balance"])
                    if submitted_balance != row["balance_millimes"]:
                        raise ValueError("Balance changes are prohibited.")
                if "balance_millimes" in dossier:
                    submitted_balance = dossier["balance_millimes"]
                    if (
                        type(submitted_balance) is not int
                        or submitted_balance != row["balance_millimes"]
                    ):
                        raise ValueError("Balance changes are prohibited.")
                previous_status = row["dossier_status"]
                if previous_status not in {"NEW", "AWAITING_CUSTOMER_CONFIRMATION"}:
                    raise ValueError("Dossier locked.")
                if (
                    previous_status == "AWAITING_CUSTOMER_CONFIRMATION"
                    and data["dossier_status"] == "NEW"
                ):
                    raise ValueError("Invalid status transition.")
                if (
                    type(dossier.get("version")) is not int
                    or dossier["version"] != row["version"]
                ):
                    raise ValueError("Stale conversation. Reload the dossier.")
                active_quote = protect_orders(conn, dossier_id, data)
                if sync_quote and active_quote is None:
                    insert_quote(conn, dossier_id, data, new_id("CMD"))
                conn.execute(
                    """
                    UPDATE dossiers
                    SET dossier_status = ?,version=version+1,
                        max_budget_millimes = ?,
                        quantity = ?,
                        data_json = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE dossier_id = ?
                """,
                    (
                        data["dossier_status"],
                        data["max_budget_millimes"],
                        data["quantity"],
                        data["data_json"],
                        dossier_id,
                    ),
                )
                if sync_quote and data["dossier_status"] != "SECURITY_BLOCKED":
                    turn = json.loads(data["data_json"])
                    conn.execute(
                        "INSERT INTO messages VALUES (?,?,?,?)",
                        (
                            dossier_id,
                            row["version"] + 1,
                            turn["original_message"],
                            turn["agent_results"]["Voice_Sales"]["reply"],
                        ),
                    )
                audit(conn, dossier_id, "CONVERSATION_SAVED")
                if data["dossier_status"] == "SECURITY_BLOCKED":
                    audit(conn, dossier_id, "SECURITY_BLOCKED")
                    for alert in dossier.get("alerts", []):
                        conn.execute(
                            "INSERT INTO alerts(alert_id,dossier_id,alert_code,severity,decision,details_json) VALUES (?,?,?,?,?,?)",
                            (
                                new_id("AL"),
                                dossier_id,
                                alert.get("id", "SECURITY"),
                                "HIGH",
                                "blocked",
                                "{}",
                            ),
                        )
                row = conn.execute(
                    DOSSIER_QUERY + " WHERE d.dossier_id = ?", (dossier_id,)
                ).fetchone()
                result = self._to_dossier(row)
        return result

    def list_dossiers(self):
        with closing(open_connection(self.path)) as conn:
            rows = conn.execute(
                DOSSIER_QUERY
                + """
                ORDER BY
                    d.created_at DESC,
                    d.dossier_id ASC
            """
            ).fetchall()
        return [self._to_dossier(row) for row in rows]

    def count_clients(self):
        with closing(open_connection(self.path)) as conn:
            result = conn.execute("SELECT COUNT(*) FROM clients").fetchone()
        return result[0]

    def count_dossiers(self):
        with closing(open_connection(self.path)) as conn:
            result = conn.execute("SELECT COUNT(*) FROM dossiers").fetchone()
        return result[0]
