"""Server-side application boundary for the simulated checkout."""

import hashlib
import json
import os
import secrets
import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass

import orchestrator
from agents.finance_agent import calculate_metrics
from agents.payment_agent import simulate_payment
from agents.security_agent import assess_security
from consent import explicit_group_confirmation, valid_snapshot
from money import millimes_to_tnd, tnd_to_millimes
from order import build_order
from order_consistency import has_commitment
from persistence import audit, open_connection
from repository import DOSSIER_QUERY, Repository, new_id, validate_id

TEST_BALANCES = (15000, 5000, 3500, 2000, 0)
OPEN = {"NEW", "AWAITING_CUSTOMER_CONFIRMATION"}
STAGES = {
    "QUOTE": "AWAITING_CUSTOMER_CONFIRMATION",
    "CONFIRMED": "AWAITING_HUMAN_APPROVAL",
    "APPROVED": "APPROVED",
    "PAID": "PAYMENT_SUCCEEDED",
    "DECLINED": "PAYMENT_DECLINED",
}


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True, repr=False)
class Supervisor:
    """Server-side session issued after PIN and arithmetic verification."""

    credential: str


class Challenge:
    def __init__(self):
        self.left = 1 + secrets.randbelow(9)
        self.right = 1 + secrets.randbelow(9)
        self.used = False

    def authenticate(self, pin: str, answer: int) -> Supervisor:
        if self.used:
            raise PermissionError("Expired challenge")
        self.used = True
        expected = os.getenv("ADVIPAY_SUPERVISOR_PIN")
        if (
            not expected
            or type(answer) is not int
            or answer != self.left + self.right
            or not isinstance(pin, str)
            or not secrets.compare_digest(_digest(pin), _digest(expected))
        ):
            raise PermissionError("Supervisor verification failed")
        return Supervisor(_digest(expected))


def _supervisor(actor: Supervisor) -> None:
    expected = os.getenv("ADVIPAY_SUPERVISOR_PIN")
    if (
        not isinstance(actor, Supervisor)
        or not expected
        or not secrets.compare_digest(actor.credential, _digest(expected))
    ):
        raise PermissionError("Supervisor access required")


def _check_version(dossier: dict, version: int) -> None:
    if type(version) is not int or version != dossier["version"]:
        raise ValueError("Stale dossier. Refresh and try again.")


def _explicit(message: str, quantity: int) -> bool:
    if quantity > 1:
        return orchestrator.GROUP_CONFIRMATION_ENABLED and explicit_group_confirmation(
            message
        )
    return orchestrator.explicit_confirmation(message) or explicit_group_confirmation(
        message
    )


def _transition(
    conn: sqlite3.Connection,
    order: sqlite3.Row,
    status: str,
    event: str,
    transaction_id: str | None = None,
) -> None:
    order_id = order["order_id"]
    dossier_id = order["dossier_id"]
    changed = conn.execute(
        "UPDATE orders SET status=? WHERE order_id=? AND status=?",
        (status, order_id, order["status"]),
    )
    next_status = (
        "SUPERVISOR_DECLINED" if event == "SUPERVISOR_DECLINED" else STAGES[status]
    )
    dossier = conn.execute(
        """UPDATE dossiers SET dossier_status=?, version=version+1,
                               updated_at=CURRENT_TIMESTAMP WHERE dossier_id=? AND dossier_status=?""",
        (next_status, dossier_id, STAGES[order["status"]]),
    )
    if changed.rowcount != 1 or dossier.rowcount != 1:
        raise ValueError("Concurrent status change")
    audit(conn, dossier_id, event, order_id=order_id, transaction_id=transaction_id)


def _validate_terms(dossier: dict, order: sqlite3.Row) -> dict:
    offer_id = order["offer_id"]
    quantity = order["quantity"]
    quote = dossier.get("presented_quote")
    agents = dossier["agent_results"]
    if (
        dossier["dossier_status"] != STAGES[order["status"]]
        or dossier.get("security_decision") != "authorized"
        or dossier.get("clarify_quantity")
        or dossier.get("clarify_budget")
        or dossier["quantity"] != quantity
        or order["currency"] != "TND"
        or not isinstance(agents, dict)
        or set(agents) - {"Voice_Sales", "Customer_Intelligence"}
        or not isinstance(agents.get("Voice_Sales"), dict)
        or agents["Voice_Sales"].get("offer_id") != offer_id
        or not isinstance(dossier["alerts"], list)
        or any(
            not isinstance(a, dict) or a.get("decision") == "blocked"
            for a in dossier["alerts"]
        )
        or not isinstance(quote, dict)
        or not valid_snapshot(quote, offer_id, quantity)
    ):
        raise ValueError("Order no longer matches the dossier")
    total = order["total_millimes"]
    budget = dossier["max_budget_millimes"]
    if (
        tnd_to_millimes(quote["unit_price_tnd"]) != order["unit_price_millimes"]
        or tnd_to_millimes(quote["total_tnd"]) != total
        or (budget is not None and total > budget)
    ):
        raise ValueError("Invalid order total")
    return quote


def _check_consent(conn, order, quote):
    consent = conn.execute(
        "SELECT * FROM consents WHERE order_id=?", (order["order_id"],)
    ).fetchone()
    if (
        not consent
        or not _explicit(consent["confirmation_text"], order["quantity"])
        or not valid_snapshot(
            json.loads(consent["snapshot_json"]), order["offer_id"], order["quantity"]
        )
        or json.loads(consent["snapshot_json"]) != quote
    ):
        raise ValueError("Missing or mismatched customer consent")


class Checkout:
    def __init__(self, repo: Repository):
        self.repo = repo

    @contextmanager
    def _write(self) -> Generator[sqlite3.Connection, None, None]:
        with closing(open_connection(self.repo.path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            yield conn

    def start(self, test_balance: int | None = None) -> str:
        token = secrets.token_urlsafe(32)
        balance = secrets.choice([2000, 3500, 5000])
        if os.getenv("ADVIPAY_MODE_TEST", "false").lower() == "true":
            balance = 15000 if test_balance is None else test_balance
            if type(balance) is not int or balance not in TEST_BALANCES:
                raise ValueError("Unsupported test balance")
        self.repo.create_dossier(
            new_id("SESSION"), balance, owner_digest=_digest(token)
        )
        return token

    def _owned(self, conn, token):
        if not isinstance(token, str) or len(token) != 43:
            raise PermissionError("Invalid access code")
        row = conn.execute(
            DOSSIER_QUERY + " WHERE d.owner_digest=?", (_digest(token),)
        ).fetchone()
        if row is None:
            raise PermissionError("Invalid access code")
        return self.repo._to_dossier(row)

    def customer(self, token: str) -> dict:
        with closing(open_connection(self.repo.path)) as conn:
            conn.execute("BEGIN")
            dossier = self._owned(conn, token)
            dossier["messages"] = [
                dict(row)
                for row in conn.execute(
                    "SELECT customer_text,reply FROM messages WHERE dossier_id=? ORDER BY version",
                    (dossier["dossier_id"],),
                )
            ]
            return dossier

    def message(self, token: str, version: int, message: str) -> dict:
        dossier = self.customer(token)
        _check_version(dossier, version)
        if dossier["dossier_status"] not in OPEN:
            raise ValueError("Conversation closed")
        if not isinstance(message, str) or not message.strip() or len(message) > 2000:
            raise ValueError("Invalid message")
        if token in message or orchestrator.contains_sensitive_data(message):
            raise ValueError("Remove credentials before sending")
        # Model calls happen outside the write lock. Save rechecks the version.
        result = orchestrator.process_customer_message(message, dossier)
        if result.get("customer_confirmed") is True:
            return self.confirm(token, version, message)
        offer = orchestrator.get_valid_offer(result)
        if (
            offer
            and result["dossier_status"] == "AWAITING_CUSTOMER_CONFIRMATION"
            and result["quantity"] == 1
        ):
            result["presented_quote"] = build_order(offer, 1)
        if result["dossier_status"] == "SECURITY_BLOCKED":
            result.pop("original_message", None)
            result["agent_results"] = {}
        return self.repo.save_conversation(result, sync_quote=True)

    def confirm(self, token: str, version: int, message: str) -> dict:
        if not isinstance(message, str) or len(message) > 100:
            raise ValueError("Invalid confirmation")
        with self._write() as conn:
            dossier = self._owned(conn, token)
            _check_version(dossier, version)
            order = conn.execute(
                "SELECT * FROM orders WHERE dossier_id=? AND status='QUOTE'",
                (dossier["dossier_id"],),
            ).fetchone()
            if (
                not order
                or not _explicit(message, order["quantity"])
                or has_commitment(conn, order["order_id"])
                or assess_security(dossier, message)[1] != "authorized"
            ):
                raise ValueError("Explicit confirmation of a current quote required")
            quote = _validate_terms(dossier, order)
            conn.execute(
                "INSERT INTO consents(order_id,confirmation_text,snapshot_json) VALUES (?,?,?)",
                (order["order_id"], message, json.dumps(quote, sort_keys=True)),
            )
            conn.execute(
                "INSERT INTO messages VALUES (?,?,?,?)",
                (
                    dossier["dossier_id"],
                    version + 1,
                    message,
                    "Your order is ready for supervisor review.",
                ),
            )
            _transition(conn, order, "CONFIRMED", "CUSTOMER_CONFIRMED")
        return self.customer(token)

    def _review_state(self, conn, order_id, stage):
        order = conn.execute(
            "SELECT * FROM orders WHERE order_id=? AND status=?",
            (validate_id(order_id), stage),
        ).fetchone()
        if order is None:
            raise ValueError("Order unavailable at this stage")
        row = conn.execute(
            DOSSIER_QUERY + " WHERE d.dossier_id=?", (order["dossier_id"],)
        ).fetchone()
        dossier = self.repo._to_dossier(row)
        quote = _validate_terms(dossier, order)
        _check_consent(conn, order, quote)
        return order, dossier, quote

    def review(
        self, actor: Supervisor, order_id: str, version: int, approve: bool
    ) -> None:
        _supervisor(actor)
        if type(approve) is not bool:
            raise ValueError("Explicit review required")
        with self._write() as conn:
            order, dossier, quote = self._review_state(conn, order_id, "CONFIRMED")
            _check_version(dossier, version)
            decision = "APPROVED" if approve else "DECLINED"
            conn.execute(
                """INSERT INTO approvals(order_id,operator_id,decision,snapshot_json)
                            VALUES (?,?,?,?)""",
                (
                    order["order_id"],
                    "demo-supervisor",
                    decision,
                    json.dumps(quote, sort_keys=True),
                ),
            )
            _transition(conn, order, decision, "SUPERVISOR_" + decision)

    def pay(self, actor: Supervisor, order_id: str, key: str) -> dict:
        _supervisor(actor)
        key = validate_id(key)
        order_id = validate_id(order_id)
        with self._write() as conn:
            prior = conn.execute(
                "SELECT * FROM transactions WHERE idempotency_key=?", (key,)
            ).fetchone()
            if prior:
                if prior["order_id"] != order_id:
                    raise ValueError("Idempotency key belongs to another order")
                return dict(prior)
            if conn.execute(
                "SELECT 1 FROM transactions WHERE order_id=?", (order_id,)
            ).fetchone():
                raise ValueError("Order already processed")
            order, dossier, quote = self._review_state(conn, order_id, "APPROVED")
            approval = conn.execute(
                "SELECT * FROM approvals WHERE order_id=?", (order_id,)
            ).fetchone()
            if (
                not approval
                or approval["decision"] != "APPROVED"
                or approval["operator_id"] != "demo-supervisor"
            ):
                raise ValueError("Human approval required")
            approved = json.loads(approval["snapshot_json"])
            if (
                not valid_snapshot(approved, order["offer_id"], order["quantity"])
                or approved != quote
            ):
                raise ValueError("Approval mismatch")
            # Existing deterministic agent runs on a disposable copy. SQL uses millimes only.
            before = dossier["balance_millimes"]
            simulation = simulate_payment(
                {
                    **dossier,
                    "dossier_status": "AWAITING_HUMAN_APPROVAL",
                    "customer_confirmed": True,
                    "confirmed_order": quote,
                    "human_approval": {"approved": True, "order": approved},
                }
            )
            success = before >= order["total_millimes"]
            expected = "SUCCESS" if success else "DECLINED_INSUFFICIENT_FUNDS"
            if simulation["payment_status"] != expected:
                raise ValueError("Payment checks failed")
            debit = order["total_millimes"] if success else 0
            transaction_id = new_id("TX")
            conn.execute(
                """INSERT INTO transactions(
                transaction_id,order_id,idempotency_key,status,debit_millimes,
                balance_before_millimes,balance_after_millimes,decline_reason)
                VALUES (?,?,?,?,?,?,?,?)""",
                (
                    transaction_id,
                    order_id,
                    key,
                    "SUCCESS" if success else "DECLINED",
                    debit,
                    before,
                    before - debit,
                    None if success else "INSUFFICIENT_FUNDS",
                ),
            )
            if success:
                changed = conn.execute(
                    """UPDATE clients SET balance_millimes=balance_millimes-?
                    WHERE client_id=? AND balance_millimes=? AND balance_millimes>=?""",
                    (debit, dossier["client_id"], before, debit),
                )
                if changed.rowcount != 1:
                    raise ValueError("Balance changed")
            status = "PAID" if success else "DECLINED"
            _transition(conn, order, status, STAGES[status], transaction_id)
            return dict(
                conn.execute(
                    "SELECT * FROM transactions WHERE transaction_id=?",
                    (transaction_id,),
                ).fetchone()
            )

    def dashboard(self, actor: Supervisor) -> dict:
        _supervisor(actor)
        with closing(open_connection(self.repo.path)) as conn:
            conn.execute("BEGIN")
            records = []
            for row in conn.execute(
                DOSSIER_QUERY + " ORDER BY d.created_at DESC, d.rowid DESC"
            ):
                dossier = self.repo._to_dossier(row)
                dossier["agent_results"].pop("Payment_Agent", None)
                records.append(dossier)
            transactions = [
                dict(row)
                for row in conn.execute("""
                SELECT t.transaction_id,t.processed_at,t.order_id,o.dossier_id,o.quantity,
                       t.status,t.debit_millimes,t.decline_reason
                FROM transactions t JOIN orders o USING(order_id) ORDER BY t.rowid DESC""")
            ]
            by_id = {d["dossier_id"]: d for d in records}
            for tx in transactions:
                agents = by_id[tx["dossier_id"]]["agent_results"]
                agents.setdefault(
                    "Payment_Agent",
                    {
                        "payment_status": "SUCCESS"
                        if tx["status"] == "SUCCESS"
                        else "DECLINED_INSUFFICIENT_FUNDS",
                        "processed_amount": millimes_to_tnd(tx["debit_millimes"]),
                        "quantity": tx["quantity"],
                        "currency": "TND",
                    },
                )
            orders = [
                dict(row)
                for row in conn.execute("""SELECT o.*,d.version,d.client_id,c.balance_millimes,
                       d.max_budget_millimes FROM orders o JOIN dossiers d USING(dossier_id)
                       JOIN clients c USING(client_id) ORDER BY o.rowid DESC""")
            ]
            alerts = [
                dict(row)
                for row in conn.execute("""
                SELECT created_at,dossier_id,alert_code,severity,decision FROM alerts ORDER BY rowid DESC""")
            ]
            events = [
                dict(row)
                for row in conn.execute("""
                SELECT event_id,occurred_at,dossier_id,event_type FROM audit ORDER BY event_id DESC""")
            ]
        customers = [
            {
                k: d[k]
                for k in ("client_id", "dossier_id", "dossier_status", "created_at")
            }
            for d in records
        ]
        return {
            "customers": customers,
            "alerts": alerts,
            "metrics": calculate_metrics(records),
            "orders": orders,
            "transactions": transactions,
            "events": events,
        }
