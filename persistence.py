
# persistence.py

import sqlite3

from pathlib import Path
from contextlib import closing


# ============================================================
# 1. CONFIGURATION SQLITE
# ============================================================

CHEMIN_BASE = (
    Path(__file__).resolve().parent
    / "data"
    / "advi_pay.sqlite3"
)

VERSION_SCHEMA = 1


# ============================================================
# 2. SCHEMA RELATIONNEL
# ============================================================

SCHEMA_SQL = (

    # --------------------------------------------------------
    # CLIENTS
    # --------------------------------------------------------

    """
    CREATE TABLE clients (

        id_client TEXT PRIMARY KEY NOT NULL,

        solde_millimes INTEGER NOT NULL
            CHECK (
                typeof(solde_millimes) = 'integer'
                AND solde_millimes >= 0
                AND solde_millimes <= 1000000000000000
            ),

        date_creation TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP
    )
    """,

    # --------------------------------------------------------
    # DOSSIERS CLIENTS
    # --------------------------------------------------------

    """
    CREATE TABLE dossiers (

        id_dossier TEXT PRIMARY KEY NOT NULL,

        id_client TEXT NOT NULL,

        session TEXT NOT NULL,

        statut_dossier TEXT NOT NULL
            DEFAULT 'NOUVEAU',

        budget_max_millimes INTEGER
            CHECK (
                budget_max_millimes IS NULL
                OR (
                    typeof(budget_max_millimes) = 'integer'
                    AND budget_max_millimes >= 0
                )
            ),

        quantite INTEGER NOT NULL DEFAULT 1
            CHECK (
                typeof(quantite) = 'integer'
                AND quantite BETWEEN 1 AND 100
            ),

        donnees_json TEXT NOT NULL DEFAULT '{}',

        date_creation TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        date_modification TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY (id_client)
            REFERENCES clients(id_client)
            ON DELETE RESTRICT
    )
    """,

    # --------------------------------------------------------
    # COMMANDES
    # --------------------------------------------------------

    """
    CREATE TABLE commandes (

        id_commande TEXT PRIMARY KEY NOT NULL,

        id_dossier TEXT NOT NULL,

        offre_id TEXT NOT NULL,

        quantite INTEGER NOT NULL
            CHECK (
                typeof(quantite) = 'integer'
                AND quantite BETWEEN 1 AND 100
            ),

        prix_unitaire_millimes INTEGER NOT NULL
            CHECK (
                typeof(prix_unitaire_millimes) = 'integer'
                AND prix_unitaire_millimes > 0
                AND prix_unitaire_millimes <= 1000000000000000
            ),

        montant_total_millimes INTEGER NOT NULL
            CHECK (
                typeof(montant_total_millimes) = 'integer'
                AND montant_total_millimes =
                    prix_unitaire_millimes * quantite
            ),

        devise TEXT NOT NULL DEFAULT 'TND'
            CHECK (devise = 'TND'),

        statut TEXT NOT NULL DEFAULT 'DEVIS'
            CHECK (
                statut IN (
                    'DEVIS',
                    'CONFIRMEE',
                    'APPROUVEE',
                    'ANNULEE',
                    'PAYEE',
                    'REFUSEE'
                )
            ),

        date_creation TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY (id_dossier)
            REFERENCES dossiers(id_dossier)
            ON DELETE RESTRICT
    )
    """,

    # --------------------------------------------------------
    # CONSENTEMENTS CLIENTS
    # --------------------------------------------------------

    """
    CREATE TABLE consentements (

        id_commande TEXT PRIMARY KEY NOT NULL,

        texte_confirmation TEXT NOT NULL
            CHECK (length(trim(texte_confirmation)) > 0),

        instantane_json TEXT NOT NULL,

        date_confirmation TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY (id_commande)
            REFERENCES commandes(id_commande)
            ON DELETE RESTRICT
    )
    """,

    # --------------------------------------------------------
    # APPROBATIONS HUMAINES
    # --------------------------------------------------------

    """
    CREATE TABLE approbations (

        id_commande TEXT PRIMARY KEY NOT NULL,

        id_operateur TEXT NOT NULL,

        decision TEXT NOT NULL
            CHECK (
                decision IN ('APPROUVEE', 'REFUSEE')
            ),

        instantane_json TEXT NOT NULL,

        date_approbation TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY (id_commande)
            REFERENCES commandes(id_commande)
            ON DELETE RESTRICT
    )
    """,

    # --------------------------------------------------------
    # TRANSACTIONS SIMULEES
    # --------------------------------------------------------

    """
    CREATE TABLE transactions (

        id_transaction TEXT PRIMARY KEY NOT NULL,

        id_commande TEXT NOT NULL,

        cle_idempotence TEXT NOT NULL UNIQUE,

        statut TEXT NOT NULL
            CHECK (
                statut IN ('REUSSI', 'REFUSE')
            ),

        montant_debite_millimes INTEGER NOT NULL
            CHECK (
                typeof(montant_debite_millimes) = 'integer'
                AND montant_debite_millimes >= 0
            ),

        solde_avant_millimes INTEGER NOT NULL
            CHECK (
                typeof(solde_avant_millimes) = 'integer'
                AND solde_avant_millimes >= 0
            ),

        solde_apres_millimes INTEGER NOT NULL
            CHECK (
                typeof(solde_apres_millimes) = 'integer'
                AND solde_apres_millimes >= 0
            ),

        devise TEXT NOT NULL DEFAULT 'TND'
            CHECK (devise = 'TND'),

        motif_refus TEXT,

        date_transaction TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        CHECK (
            solde_apres_millimes =
                solde_avant_millimes
                - montant_debite_millimes
        ),

        CHECK (
            (
                statut = 'REUSSI'
                AND montant_debite_millimes > 0
                AND motif_refus IS NULL
            )
            OR
            (
                statut = 'REFUSE'
                AND montant_debite_millimes = 0
                AND motif_refus IS NOT NULL
            )
        ),

        FOREIGN KEY (id_commande)
            REFERENCES commandes(id_commande)
            ON DELETE RESTRICT
    )
    """,

    # --------------------------------------------------------
    # ALERTES DE SECURITE
    # --------------------------------------------------------

    """
    CREATE TABLE alertes (

        id_alerte TEXT PRIMARY KEY NOT NULL,

        id_dossier TEXT NOT NULL,

        code_alerte TEXT NOT NULL,

        gravite TEXT NOT NULL,

        decision TEXT NOT NULL,

        details_json TEXT NOT NULL,

        date_creation TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY (id_dossier)
            REFERENCES dossiers(id_dossier)
            ON DELETE RESTRICT
    )
    """,

    # --------------------------------------------------------
    # JOURNAL D'AUDIT
    # --------------------------------------------------------

    """
    CREATE TABLE audit (

        id_evenement INTEGER PRIMARY KEY,

        id_dossier TEXT,

        type_evenement TEXT NOT NULL,

        details_json TEXT NOT NULL,

        date_evenement TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY (id_dossier)
            REFERENCES dossiers(id_dossier)
            ON DELETE RESTRICT
    )
    """,

    # --------------------------------------------------------
    # INDEX ET CONTRAINTES SUPPLEMENTAIRES
    # --------------------------------------------------------

    """
    CREATE INDEX idx_dossiers_client
    ON dossiers(id_client)
    """,

    """
    CREATE INDEX idx_commandes_dossier
    ON commandes(id_dossier)
    """,

    """
    CREATE INDEX idx_transactions_commande
    ON transactions(id_commande)
    """,

    """
    CREATE INDEX idx_alertes_dossier
    ON alertes(id_dossier)
    """,

    """
    CREATE INDEX idx_audit_dossier
    ON audit(id_dossier)
    """,

    # Une commande ne peut avoir qu'une seule
    # transaction marquee comme reussie.

    """
    CREATE UNIQUE INDEX idx_transaction_reussie_unique
    ON transactions(id_commande)
    WHERE statut = 'REUSSI'
    """
)


# ============================================================
# 3. CONNEXION SQLITE
# ============================================================

def ouvrir_connexion(chemin=CHEMIN_BASE):

    chemin = Path(chemin)

    chemin.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connexion = sqlite3.connect(
        str(chemin),
        timeout=5.0
    )

    try:

        connexion.row_factory = sqlite3.Row

        # SQLite exige l'activation des cles
        # etrangeres pour chaque connexion.

        connexion.execute(
            "PRAGMA foreign_keys = ON"
        )

        return connexion

    except Exception:

        connexion.close()

        raise


# ============================================================
# 4. INITIALISATION ATOMIQUE
# ============================================================

def initialiser_base(chemin=CHEMIN_BASE):

    chemin = Path(chemin)

    with closing(
        ouvrir_connexion(chemin)
    ) as connexion:

        with connexion:

            connexion.execute(
                "BEGIN IMMEDIATE"
            )

            version = connexion.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            if version == VERSION_SCHEMA:

                return chemin

            if version != 0:

                raise RuntimeError(
                    f"Version SQLite non prise en charge : "
                    f"{version}"
                )

            for instruction in SCHEMA_SQL:

                connexion.execute(
                    instruction
                )

            connexion.execute(
                "PRAGMA user_version = 1"
            )

    return chemin


# ============================================================
# 5. INFORMATIONS SUR LA BASE
# ============================================================

def informations_base(chemin=CHEMIN_BASE):

    with closing(
        ouvrir_connexion(chemin)
    ) as connexion:

        tables = connexion.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        version = connexion.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        integrite = connexion.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        cles_etrangeres = connexion.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0]

        return {

            "version_schema": version,

            "tables": [
                table["name"]
                for table in tables
            ],

            "integrite": integrite,

            "cles_etrangeres_actives": (
                cles_etrangeres == 1
            )
        }


# ============================================================
# 6. EXECUTION DIRECTE
# ============================================================

if __name__ == "__main__":

    chemin = initialiser_base()

    informations = informations_base()

    print("BASE SQLITE :", chemin)

    print(
        "VERSION DU SCHEMA :",
        informations["version_schema"]
    )

    print(
        "INTEGRITE :",
        informations["integrite"]
    )

    print(
        "CLES ETRANGERES :",
        informations["cles_etrangeres_actives"]
    )

    print("\nTABLES DISPONIBLES :")

    for table in informations["tables"]:

        print("-", table)

    print("\nINITIALISATION TERMINEE")
