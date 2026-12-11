import json

from money import tnd_to_millimes
from persistence import audit


def compatible_quote(order, data):
    if data["dossier_status"] != "AWAITING_CUSTOMER_CONFIRMATION":
        return False
    conversation = json.loads(data["data_json"])
    if conversation.get("security_decision") != "authorized":
        return False
    if conversation.get("clarify_budget") or conversation.get("clarify_quantity"):
        return False
    quote = conversation.get("presented_quote")
    if quote is None:
        return False
    return (
        order["offer_id"] == quote["offer_id"]
        and order["quantity"] == quote["quantity"]
        and (order["unit_price_millimes"] == tnd_to_millimes(quote["unit_price_tnd"]))
        and (order["total_millimes"] == tnd_to_millimes(quote["total_tnd"]))
        and (order["currency"] == quote["currency"])
    )


def has_commitment(conn, order_id):
    result = conn.execute(
        """
        SELECT 1
        WHERE EXISTS (
            SELECT 1
            FROM consents
            WHERE order_id = ?
        )
        OR EXISTS (
            SELECT 1
            FROM approvals
            WHERE order_id = ?
        )
        OR EXISTS (
            SELECT 1
            FROM transactions
            WHERE order_id = ?
        )
    """,
        (order_id, order_id, order_id),
    ).fetchone()
    return result is not None


def protect_orders(conn, dossier_id, data):
    if not conn.in_transaction:
        raise RuntimeError("An active SQLite transaction is required.")
    orders = conn.execute(
        """
        SELECT *
        FROM orders
        WHERE dossier_id = ?
    """,
        (dossier_id,),
    ).fetchall()
    for order in orders:
        if order["status"] not in {"QUOTE", "CANCELLED"}:
            raise ValueError("Order already committed.")
    active_quotes = [order for order in orders if order["status"] == "QUOTE"]
    if len(active_quotes) > 1:
        raise ValueError("Multiple active quotes detected.")
    if not active_quotes:
        return
    order = active_quotes[0]
    order_id = order["order_id"]
    if has_commitment(conn, order_id):
        raise ValueError("Quote already has a commitment.")
    if compatible_quote(order, data):
        return order
    conn.execute(
        """
        UPDATE orders
        SET status = 'CANCELLED'
        WHERE order_id = ?
        AND status = 'QUOTE'
    """,
        (order_id,),
    )
    audit(conn, dossier_id, "QUOTE_CANCELLED", order_id=order_id)


def insert_quote(conn, dossier_id, data, order_id):
    """Only accept data returned by validate_conversation in the current write."""
    if not conn.in_transaction:
        raise RuntimeError("Transaction required")
    conversation = json.loads(data["data_json"])
    quote = conversation.get("presented_quote")
    if quote is None:
        return None
    if conversation.get("security_decision") != "authorized":
        raise ValueError("Missing security clearance")
    conn.execute(
        """INSERT INTO orders(order_id,dossier_id,offer_id,quantity,unit_price_millimes,total_millimes)
                    VALUES (?,?,?,?,?,?)""",
        (
            order_id,
            dossier_id,
            quote["offer_id"],
            quote["quantity"],
            tnd_to_millimes(quote["unit_price_tnd"]),
            tnd_to_millimes(quote["total_tnd"]),
        ),
    )
    audit(conn, dossier_id, "QUOTE_CREATED", order_id=order_id)
    return conn.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
