
# tests/test_persistence.py

import sqlite3
import pytest

from contextlib import closing

from persistence import (
    initialiser_base,
    ouvrir_connexion,
    informations_base
)


# ============================================================
# 1. BASE TEMPORAIRE DE TEST
# ============================================================

@pytest.fixture
def chemin_base(tmp_path):

    chemin = tmp_path / "test_advi_pay.sqlite3"

    initialiser_base(chemin)

    return chemin


@pytest.fixture
def connexion(chemin_base):

    with closing(
        ouvrir_connexion(chemin_base)
    ) as conn:

        yield conn


# ============================================================
# 2. FONCTIONS UTILITAIRES
# ============================================================

def ajouter_client(
    conn,
    id_client="CL-TEST",
    solde=15000000
):

    conn.execute(
        """
        INSERT INTO clients (
            id_client,
            solde_millimes
        )
        VALUES (?, ?)
        """,
        (id_client, solde)
    )


def ajouter_dossier(
    conn,
    id_dossier="DOS-TEST",
    id_client="CL-TEST",
    quantite=3
):

    conn.execute(
        """
        INSERT INTO dossiers (
            id_dossier,
            id_client,
            session,
            quantite
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            id_dossier,
            id_client,
            "SESSION-TEST",
            quantite
        )
    )


def ajouter_commande(
    conn,
    id_commande="CMD-TEST",
    id_dossier="DOS-TEST",
    quantite=3,
    prix=2890000,
    total=8670000,
    devise="TND",
    statut="DEVIS"
):

    conn.execute(
        """
        INSERT INTO commandes (
            id_commande,
            id_dossier,
            offre_id,
            quantite,
            prix_unitaire_millimes,
            montant_total_millimes,
            devise,
            statut
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            id_commande,
            id_dossier,
            "FORM-IA-PRO",
            quantite,
            prix,
            total,
            devise,
            statut
        )
    )


def ajouter_transaction(conn, **modifications):

    donnees = {
        "id_transaction": "TX-TEST",
        "id_commande": "CMD-TEST",
        "cle_idempotence": "CLE-TEST",
        "statut": "REUSSI",
        "montant_debite_millimes": 8670000,
        "solde_avant_millimes": 15000000,
        "solde_apres_millimes": 6330000,
        "devise": "TND",
        "motif_refus": None
    }

    donnees.update(modifications)

    conn.execute(
        """
        INSERT INTO transactions (
            id_transaction,
            id_commande,
            cle_idempotence,
            statut,
            montant_debite_millimes,
            solde_avant_millimes,
            solde_apres_millimes,
            devise,
            motif_refus
        )
        VALUES (
            :id_transaction,
            :id_commande,
            :cle_idempotence,
            :statut,
            :montant_debite_millimes,
            :solde_avant_millimes,
            :solde_apres_millimes,
            :devise,
            :motif_refus
        )
        """,
        donnees
    )


@pytest.fixture
def commande_preparee(connexion):

    ajouter_client(connexion)

    ajouter_dossier(connexion)

    ajouter_commande(connexion)

    connexion.commit()

    return connexion


# ============================================================
# 3. INITIALISATION ET VERSION DU SCHEMA
# ============================================================

def test_initialisation_base(chemin_base):

    assert chemin_base.exists()

    infos = informations_base(chemin_base)

    assert infos["version_schema"] == 1

    assert infos["integrite"] == "ok"

    assert infos["cles_etrangeres_actives"] is True

    assert set(infos["tables"]) == {
        "clients",
        "dossiers",
        "commandes",
        "consentements",
        "approbations",
        "transactions",
        "alertes",
        "audit"
    }


def test_initialisation_repetee(chemin_base):

    initialiser_base(chemin_base)
    initialiser_base(chemin_base)

    infos = informations_base(chemin_base)

    assert len(infos["tables"]) == 8

    assert infos["version_schema"] == 1


def test_version_non_prise_en_charge(
    chemin_base,
    connexion
):

    connexion.execute(
        "PRAGMA user_version = 99"
    )

    connexion.commit()

    with pytest.raises(RuntimeError):

        initialiser_base(chemin_base)


def test_initialisation_atomique(tmp_path):

    chemin = tmp_path / "schema_incomplet.sqlite3"

    # Creation volontaire d'une table incompatible.

    with closing(
        ouvrir_connexion(chemin)
    ) as conn:

        conn.execute(
            "CREATE TABLE commandes (id TEXT)"
        )

        conn.commit()

    # L'initialisation doit echouer sans laisser
    # les nouvelles tables partiellement creees.

    with pytest.raises(sqlite3.OperationalError):

        initialiser_base(chemin)

    infos = informations_base(chemin)

    assert infos["version_schema"] == 0

    assert infos["tables"] == ["commandes"]


def test_cles_etrangeres_nouvelle_connexion(
    chemin_base
):

    with closing(
        ouvrir_connexion(chemin_base)
    ) as conn:

        valeur = conn.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0]

        assert valeur == 1


# ============================================================
# 4. PERSISTANCE APRES FERMETURE
# ============================================================

def test_persistance_client(chemin_base):

    with closing(
        ouvrir_connexion(chemin_base)
    ) as conn:

        ajouter_client(conn)

        conn.commit()

    # Nouvelle connexion a la meme base.

    with closing(
        ouvrir_connexion(chemin_base)
    ) as conn:

        client = conn.execute(
            """
            SELECT *
            FROM clients
            WHERE id_client = ?
            """,
            ("CL-TEST",)
        ).fetchone()

        assert client is not None

        assert (
            client["solde_millimes"] == 15000000
        )


# ============================================================
# 5. VALIDATION DES SOLDES
# ============================================================

@pytest.mark.parametrize("solde", [
    -1,
    1000.5,
    None,
    1000000000000001
])
def test_solde_invalide(connexion, solde):

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_client(
            connexion,
            solde=solde
        )


def test_solde_nul(connexion):

    ajouter_client(
        connexion,
        solde=0
    )

    client = connexion.execute(
        "SELECT solde_millimes FROM clients"
    ).fetchone()

    assert client["solde_millimes"] == 0


# ============================================================
# 6. VALIDATION DES QUANTITES
# ============================================================

@pytest.mark.parametrize("quantite", [
    0,
    -1,
    101,
    2.5,
    None
])
def test_quantite_dossier_invalide(
    connexion,
    quantite
):

    ajouter_client(connexion)

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_dossier(
            connexion,
            quantite=quantite
        )


@pytest.mark.parametrize("quantite", [
    0,
    -1,
    101,
    2.5,
    None
])
def test_quantite_commande_invalide(
    connexion,
    quantite
):

    ajouter_client(connexion)

    ajouter_dossier(connexion)

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_commande(
            connexion,
            quantite=quantite
        )


# ============================================================
# 7. INTEGRITE DES COMMANDES
# ============================================================

@pytest.mark.parametrize("modification", [
    {"total": 1},
    {"prix": 0, "total": 0},
    {"devise": "EUR"},
    {"statut": "INCONNU"}
])
def test_commande_invalide(
    connexion,
    modification
):

    ajouter_client(connexion)

    ajouter_dossier(connexion)

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_commande(
            connexion,
            **modification
        )


def test_commande_valide(commande_preparee):

    commande = commande_preparee.execute(
        "SELECT * FROM commandes"
    ).fetchone()

    assert commande["quantite"] == 3

    assert commande["devise"] == "TND"

    assert (
        commande["montant_total_millimes"]
        == 8670000
    )


# ============================================================
# 8. INTEGRITE REFERENTIELLE
# ============================================================

def test_dossier_client_inexistant(connexion):

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_dossier(
            connexion,
            id_client="CLIENT-INEXISTANT"
        )


def test_commande_dossier_inexistant(connexion):

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_commande(
            connexion,
            id_dossier="DOSSIER-INEXISTANT"
        )


def test_transaction_commande_inexistante(
    connexion
):

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_transaction(
            connexion,
            id_commande="COMMANDE-INEXISTANTE"
        )


def test_suppression_client_reference(
    commande_preparee
):

    with pytest.raises(sqlite3.IntegrityError):

        commande_preparee.execute(
            """
            DELETE FROM clients
            WHERE id_client = ?
            """,
            ("CL-TEST",)
        )


# ============================================================
# 9. CONSENTEMENTS ET APPROBATIONS
# ============================================================

def test_consentement_vide(commande_preparee):

    with pytest.raises(sqlite3.IntegrityError):

        commande_preparee.execute(
            """
            INSERT INTO consentements (
                id_commande,
                texte_confirmation,
                instantane_json
            )
            VALUES (?, ?, ?)
            """,
            ("CMD-TEST", "   ", "{}")
        )


def test_approbation_invalide(commande_preparee):

    with pytest.raises(sqlite3.IntegrityError):

        commande_preparee.execute(
            """
            INSERT INTO approbations (
                id_commande,
                id_operateur,
                decision,
                instantane_json
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "CMD-TEST",
                "OPERATEUR-TEST",
                "INCONNUE",
                "{}"
            )
        )


# ============================================================
# 10. VALIDATION DES TRANSACTIONS
# ============================================================

def test_transaction_valide(commande_preparee):

    ajouter_transaction(commande_preparee)

    transaction = commande_preparee.execute(
        "SELECT * FROM transactions"
    ).fetchone()

    assert transaction["statut"] == "REUSSI"

    assert (
        transaction["montant_debite_millimes"]
        == 8670000
    )

    assert (
        transaction["solde_apres_millimes"]
        == 6330000
    )


@pytest.mark.parametrize("modification", [
    {"montant_debite_millimes": -1},
    {"solde_avant_millimes": -1},
    {"solde_apres_millimes": -1},
    {"solde_apres_millimes": 100},
    {"devise": "USD"},
    {"statut": "INCONNU"},
    {"motif_refus": "INCOHERENT"},
    {
        "montant_debite_millimes": 0,
        "solde_apres_millimes": 15000000
    },
    {
        "statut": "REFUSE",
        "motif_refus": "SOLDE_INSUFFISANT"
    },
    {
        "statut": "REFUSE",
        "montant_debite_millimes": 0,
        "solde_apres_millimes": 15000000,
        "motif_refus": None
    }
])
def test_transaction_invalide(
    commande_preparee,
    modification
):

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_transaction(
            commande_preparee,
            **modification
        )


# ============================================================
# 11. PROTECTION CONTRE LES DUPLICATIONS
# ============================================================

def test_cle_idempotence_unique(
    commande_preparee
):

    conn = commande_preparee

    ajouter_transaction(conn)

    ajouter_commande(
        conn,
        id_commande="CMD-TEST-2"
    )

    # Nouvelle commande mais meme cle d'idempotence.

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_transaction(
            conn,
            id_transaction="TX-TEST-2",
            id_commande="CMD-TEST-2",
            cle_idempotence="CLE-TEST"
        )


def test_double_transaction_reussie(
    commande_preparee
):

    conn = commande_preparee

    ajouter_transaction(conn)

    # Nouvelle cle d'idempotence,
    # mais meme commande deja payee.

    with pytest.raises(sqlite3.IntegrityError):

        ajouter_transaction(
            conn,
            id_transaction="TX-TEST-2",
            cle_idempotence="CLE-TEST-2"
        )


def test_transaction_refusee_sans_debit(
    commande_preparee
):

    conn = commande_preparee

    ajouter_transaction(
        conn,
        statut="REFUSE",
        montant_debite_millimes=0,
        solde_apres_millimes=15000000,
        motif_refus="SOLDE_INSUFFISANT"
    )

    transaction = conn.execute(
        "SELECT * FROM transactions"
    ).fetchone()

    assert transaction["statut"] == "REFUSE"

    assert (
        transaction["montant_debite_millimes"]
        == 0
    )

    assert (
        transaction["solde_avant_millimes"]
        == transaction["solde_apres_millimes"]
    )
