from contextlib import closing

from money import millimes_to_tnd
from order_consistency import insert_quote, protect_orders
from persistence import open_connection
from repository import (
    DOSSIER_QUERY,
    Repository,
    new_id,
    validate_conversation,
    validate_id,
)


def to_order(row):
    if row is None:
        return None
    return {
        "order_id": row["order_id"],
        "dossier_id": row["dossier_id"],
        "offer_id": row["offer_id"],
        "quantity": row["quantity"],
        "unit_price_millimes": row["unit_price_millimes"],
        "total_millimes": row["total_millimes"],
        "unit_price_tnd": millimes_to_tnd(row["unit_price_millimes"]),
        "total_tnd": millimes_to_tnd(row["total_millimes"]),
        "currency": row["currency"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


class OrderRepository:
    def __init__(self, repository):
        if not isinstance(repository, Repository):
            raise TypeError("Invalid repository.")
        self.repository = repository
        self.path = repository.path

    def sync_quote(self, dossier_id):
        dossier_id = validate_id(dossier_id)
        with closing(open_connection(self.path)) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    DOSSIER_QUERY + " WHERE d.dossier_id = ?", (dossier_id,)
                ).fetchone()
                if row is None:
                    raise ValueError("Dossier does not exist.")
                dossier = self.repository._to_dossier(row)
                if dossier["dossier_status"] not in {
                    "NEW",
                    "AWAITING_CUSTOMER_CONFIRMATION",
                }:
                    raise ValueError("Dossier unavailable.")
                data = validate_conversation(dossier)
                active_quote = protect_orders(conn, dossier_id, data)
                if active_quote is None:
                    active_quote = insert_quote(conn, dossier_id, data, new_id("CMD"))
                return to_order(active_quote)

    def get_order(self, order_id):
        order_id = validate_id(order_id)
        with closing(open_connection(self.path)) as conn:
            row = conn.execute(
                """
                SELECT *
                FROM orders
                WHERE order_id = ?
            """,
                (order_id,),
            ).fetchone()
        return to_order(row)

    def list_orders(self, dossier_id):
        dossier_id = validate_id(dossier_id)
        with closing(open_connection(self.path)) as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM orders
                WHERE dossier_id = ?
                ORDER BY
                    created_at DESC,
                    order_id ASC
            """,
                (dossier_id,),
            ).fetchall()
        return [to_order(row) for row in rows]
