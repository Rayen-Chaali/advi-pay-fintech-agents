"""Import the original French v1 schema, retaining original records for recovery."""

import json
import sqlite3

TABLES = (
    "clients",
    "dossiers",
    "commandes",
    "consentements",
    "approbations",
    "transactions",
    "alertes",
    "audit",
)
STATUS = {
    "NOUVEAU": "NEW",
    "ATTENTE_CONFIRMATION_CLIENT": "AWAITING_CUSTOMER_CONFIRMATION",
    "ATTENTE_VALIDATION_HUMAINE": "AWAITING_HUMAN_APPROVAL",
    "ALERTE_SECURITE_BLOQUEE": "SECURITY_BLOCKED",
    "REFUS_SUPERVISEUR": "SUPERVISOR_DECLINED",
    "PAIEMENT_RÉUSSI": "PAYMENT_SUCCEEDED",
    "PAIEMENT_REUSSI": "PAYMENT_SUCCEEDED",
    "DEVIS": "QUOTE",
    "CONFIRMEE": "CONFIRMED",
    "APPROUVEE": "APPROVED",
    "REFUSEE": "DECLINED",
    "ANNULEE": "CANCELLED",
    "PAYEE": "PAID",
    "REUSSI": "SUCCESS",
    "REFUSE": "DECLINED",
}
FIELDS = {
    "ajouts_agents": "agent_results",
    "alertes": "alerts",
    "message_original": "original_message",
    "decision_securite": "security_decision",
    "budget_a_clarifier": "clarify_budget",
    "quantite_a_clarifier": "clarify_quantity",
    "devis_presente": "presented_quote",
    "offre_id": "offer_id",
    "quantite": "quantity",
    "prix_unitaire_tnd": "unit_price_tnd",
    "montant_total_tnd": "total_tnd",
    "devise": "currency",
    "gravite": "severity",
    "fait_observe": "observation",
    "regle_declenchee": "triggered_rule",
    "heure_creation": "created_at",
}


def _translate(record):
    if isinstance(record, list):
        return [_translate(item) for item in record]
    if not isinstance(record, dict):
        return record
    translated = {}
    for key, value in record.items():
        field = FIELDS.get(key, key)
        if field in translated:
            raise ValueError("Ambiguous legacy field")
        if field in {"decision", "security_decision"}:
            value = {"autorisée": "authorized", "bloquée": "blocked"}.get(value, value)
        translated[field] = _translate(value)
    return translated


def _new_json(raw: str) -> str:
    return json.dumps(_translate(json.loads(raw)), allow_nan=False)


def migrate(conn: sqlite3.Connection, schema: tuple[str, ...]) -> None:
    # Only constant identifiers are interpolated. Values use bound parameters.
    for table in TABLES:
        conn.execute(f"ALTER TABLE {table} RENAME TO legacy_{table}")
    for statement in schema:
        conn.execute(statement)
    conn.execute(
        "INSERT INTO clients SELECT id_client,solde_millimes,date_creation FROM legacy_clients"
    )
    for row in conn.execute("SELECT * FROM legacy_dossiers"):
        conn.execute(
            """
            INSERT INTO dossiers (dossier_id,client_id,session,dossier_status,max_budget_millimes,
                                  quantity,data_json,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?)
        """,
            (
                row["id_dossier"],
                row["id_client"],
                row["session"],
                STATUS.get(row["statut_dossier"], "LEGACY_LOCKED"),
                row["budget_max_millimes"],
                row["quantite"],
                _new_json(row["donnees_json"]),
                row["date_creation"],
                row["date_modification"],
            ),
        )
    for row in conn.execute("SELECT * FROM legacy_commandes"):
        conn.execute(
            "INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?)",
            (
                row["id_commande"],
                row["id_dossier"],
                row["offre_id"],
                row["quantite"],
                row["prix_unitaire_millimes"],
                row["montant_total_millimes"],
                row["devise"],
                STATUS[row["statut"]],
                row["date_creation"],
            ),
        )
    for row in conn.execute("SELECT * FROM legacy_consentements"):
        conn.execute(
            "INSERT INTO consents VALUES (?,?,?,?)",
            (
                row["id_commande"],
                row["texte_confirmation"],
                _new_json(row["instantane_json"]),
                row["date_confirmation"],
            ),
        )
    for row in conn.execute("SELECT * FROM legacy_approbations"):
        conn.execute(
            "INSERT INTO approvals VALUES (?,?,?,?,?)",
            (
                row["id_commande"],
                row["id_operateur"],
                STATUS[row["decision"]],
                _new_json(row["instantane_json"]),
                row["date_approbation"],
            ),
        )
    for row in conn.execute("SELECT * FROM legacy_transactions"):
        conn.execute(
            "INSERT INTO transactions VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                row["id_transaction"],
                row["id_commande"],
                row["cle_idempotence"],
                STATUS[row["statut"]],
                row["montant_debite_millimes"],
                row["solde_avant_millimes"],
                row["solde_apres_millimes"],
                row["devise"],
                row["motif_refus"],
                row["date_transaction"],
            ),
        )
    conn.execute("""INSERT INTO alerts SELECT id_alerte,id_dossier,code_alerte,gravite,
                 decision,details_json,date_creation FROM legacy_alertes""")
    conn.execute("""INSERT INTO audit SELECT id_evenement,id_dossier,type_evenement,
                 details_json,date_evenement FROM legacy_audit""")
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Legacy referential integrity failure")
