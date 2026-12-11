import json
import sqlite3
from contextlib import closing

import pytest

from order_repository import OrderRepository
from persistence import database_info, open_connection
from repository import Repository


def legacy_database(path, raw):
    with closing(open_connection(path)) as conn:
        conn.executescript("""
            CREATE TABLE clients(id_client,solde_millimes,date_creation);
            CREATE TABLE dossiers(id_dossier,id_client,session,statut_dossier,budget_max_millimes,
                                  quantite,donnees_json,date_creation,date_modification);
            CREATE TABLE commandes(id_commande,id_dossier,offre_id,quantite,prix_unitaire_millimes,
                                   montant_total_millimes,devise,statut,date_creation);
            CREATE TABLE consentements(id_commande,texte_confirmation,instantane_json,date_confirmation);
            CREATE TABLE approbations(id_commande,id_operateur,decision,instantane_json,date_approbation);
            CREATE TABLE transactions(id_transaction,id_commande,cle_idempotence,statut,
                montant_debite_millimes,solde_avant_millimes,solde_apres_millimes,devise,motif_refus,date_transaction);
            CREATE TABLE alertes(id_alerte,id_dossier,code_alerte,gravite,decision,details_json,date_creation);
            CREATE TABLE audit(id_evenement,id_dossier,type_evenement,details_json,date_evenement);
            INSERT INTO clients VALUES ('C',5000000,'today');
            INSERT INTO commandes VALUES ('O','D','FORM-LLM',1,2500000,2500000,'TND','DEVIS','today');
            PRAGMA user_version=1;
        """)
        with conn:
            conn.execute(
                """INSERT INTO dossiers VALUES
               ('D','C','demo','ATTENTE_CONFIRMATION_CLIENT',NULL,1,?,'today','today')""",
                (raw,),
            )


def test_migration_preserves_data_and_quote(tmp_path):
    path = tmp_path / "legacy.db"
    legacy_database(
        path,
        json.dumps(
            {
                "decision_securite": "autorisée",
                "message_original": "FORM-LLM",
                "ajouts_agents": {"Voice_Sales": {"offer_id": "FORM-LLM"}},
                "devis_presente": {
                    "offre_id": "FORM-LLM",
                    "quantite": 1,
                    "prix_unitaire_tnd": "2500.0",
                    "montant_total_tnd": "2500.0",
                    "devise": "TND",
                },
            }
        ),
    )
    repo = Repository(path)
    assert repo.get_dossier("D")["balance_millimes"] == 5000000
    assert OrderRepository(repo).sync_quote("D")["order_id"] == "O"
    assert Repository(path).count_clients() == 1
    assert database_info(path)["schema_version"] == 2


def test_migration_rolls_back_on_invalid_json(tmp_path):
    path = tmp_path / "invalid.db"
    legacy_database(path, "{")
    with pytest.raises(ValueError):
        Repository(path)
    assert database_info(path)["schema_version"] == 1
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT donnees_json FROM dossiers").fetchone() == ("{",)
