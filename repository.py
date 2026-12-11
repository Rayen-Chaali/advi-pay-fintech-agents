
# repository.py

import uuid
import json

from pathlib import Path
from contextlib import closing

from persistence import (
    CHEMIN_BASE,
    initialiser_base,
    ouvrir_connexion
)

from money import (
    tnd_vers_millimes,
    millimes_vers_tnd
)

from quantity import quantite_valide

from consentement import instantane_valide


# ============================================================
# 1. CONFIGURATION
# ============================================================

STATUTS_CONVERSATION = {
    "NOUVEAU",
    "ATTENTE_CONFIRMATION_CLIENT",
    "ALERTE_SECURITE_BLOQUEE"
}

CHAMPS_CONVERSATION = {
    "ajouts_agents",
    "alertes",
    "message_original",
    "decision_securite",
    "budget_a_clarifier",
    "quantite_a_clarifier",
    "devis_presente"
}


# ============================================================
# 2. VALIDATION DES IDENTIFIANTS
# ============================================================

def valider_identifiant(valeur):

    if not isinstance(valeur, str):
        raise ValueError("Identifiant invalide.")

    valeur = valeur.strip()

    if not valeur or len(valeur) > 128:
        raise ValueError(
            "Longueur d'identifiant invalide."
        )

    return valeur


def generer_identifiant(prefixe):

    return f"{prefixe}-{uuid.uuid4().hex.upper()}"


# ============================================================
# 3. REQUETE DE LECTURE
# ============================================================

REQUETE_DOSSIER = """
    SELECT
        d.id_dossier,
        d.id_client,
        d.session,
        d.statut_dossier,
        d.budget_max_millimes,
        d.quantite,
        d.donnees_json,
        d.date_creation,
        d.date_modification,
        c.solde_millimes

    FROM dossiers AS d

    INNER JOIN clients AS c
        ON c.id_client = d.id_client
"""


# ============================================================
# 4. VALIDATION DE LA CONVERSATION
# ============================================================

def valider_conversation(dossier):

    if not isinstance(dossier, dict):
        raise ValueError("Dossier invalide.")

    statut = dossier.get("statut_dossier")

    if (
        not isinstance(statut, str)
        or statut not in STATUTS_CONVERSATION
    ):
        raise ValueError(
            "Statut conversationnel interdit."
        )

    # Cette methode ne peut pas sauvegarder
    # un consentement ou une approbation.

    if (
        dossier.get("client_confirme", False)
        is not False
    ):
        raise ValueError(
            "Consentement interdit dans cette methode."
        )

    if (
        dossier.get("approbation_humaine", False)
        is not False
    ):
        raise ValueError(
            "Approbation interdite dans cette methode."
        )

    if dossier.get("commande_confirmee") is not None:
        raise ValueError(
            "Commande confirmee interdite."
        )

    # Validation du budget.

    budget = dossier.get("budget_max_tnd")

    budget_millimes = (
        tnd_vers_millimes(budget)
        if budget is not None
        else None
    )

    # Validation de la quantite.

    quantite = dossier.get("quantite")

    if not quantite_valide(quantite):
        raise ValueError("Quantite invalide.")

    # Validation des indicateurs de clarification.

    budget_a_clarifier = dossier.get(
        "budget_a_clarifier", False
    )

    quantite_a_clarifier = dossier.get(
        "quantite_a_clarifier", False
    )

    if (
        type(budget_a_clarifier) is not bool
        or type(quantite_a_clarifier) is not bool
    ):
        raise ValueError(
            "Indicateur de clarification invalide."
        )

    # Validation des agents conversationnels.

    agents = dossier.get("ajouts_agents", {})

    if not isinstance(agents, dict):
        raise ValueError("Agents invalides.")

    agents_autorises = {
        "Voice_Sales",
        "Customer_Intelligence"
    }

    if not set(agents).issubset(
        agents_autorises
    ):
        raise ValueError(
            "Agent non autorise dans cette methode."
        )

    if not all(
        isinstance(valeur, dict)
        for valeur in agents.values()
    ):
        raise ValueError(
            "Resultat d'agent invalide."
        )

    # Validation des alertes.

    alertes = dossier.get("alertes", [])

    if (
        not isinstance(alertes, list)
        or not all(
            isinstance(alerte, dict)
            for alerte in alertes
        )
    ):
        raise ValueError("Alertes invalides.")

    # Validation du dernier message.

    message = dossier.get("message_original")

    if message is not None and not isinstance(
        message, str
    ):
        raise ValueError("Message invalide.")

    # Validation de l'etat de securite.

    decision = dossier.get("decision_securite")

    if decision not in (
        None,
        "autorisée",
        "bloquée"
    ):
        raise ValueError(
            "Decision de securite invalide."
        )

    alerte_bloquante = any(
        alerte.get("decision") == "bloquée"
        for alerte in alertes
    )

    if statut == "ALERTE_SECURITE_BLOQUEE":

        if decision != "bloquée":
            raise ValueError(
                "Etat de securite incoherent."
            )

    elif decision == "bloquée" or alerte_bloquante:

        raise ValueError(
            "Un dossier bloque ne peut rester actif."
        )

    # Validation du devis provisoire.

    devis = dossier.get("devis_presente")

    if devis is not None:

        if (
            budget_a_clarifier
            or quantite_a_clarifier
            or statut != "ATTENTE_CONFIRMATION_CLIENT"
        ):
            raise ValueError(
                "Devis incompatible avec le dossier."
            )

        offre_id = agents.get(
            "Voice_Sales", {}
        ).get("offer_id")

        if not instantane_valide(
            devis,
            offre_id,
            quantite
        ):
            raise ValueError(
                "Devis provisoire invalide."
            )

        total = tnd_vers_millimes(
            devis["montant_total_tnd"]
        )

        if (
            budget_millimes is not None
            and total > budget_millimes
        ):
            raise ValueError(
                "Devis incompatible avec le budget."
            )

    # Seules les donnees conversationnelles
    # autorisees sont conservees en JSON.

    donnees = {
        "ajouts_agents": agents,
        "alertes": alertes,
        "message_original": message,
        "decision_securite": decision,
        "budget_a_clarifier": budget_a_clarifier,
        "quantite_a_clarifier": quantite_a_clarifier
    }

    if devis is not None:
        donnees["devis_presente"] = devis

    try:

        donnees_json = json.dumps(
            donnees,
            ensure_ascii=False,
            allow_nan=False
        )

    except (TypeError, ValueError, OverflowError) as erreur:

        raise ValueError(
            "Donnees conversationnelles invalides."
        ) from erreur

    return {
        "statut_dossier": statut,
        "budget_max_millimes": budget_millimes,
        "quantite": quantite,
        "donnees_json": donnees_json
    }


# ============================================================
# 5. REPOSITORY
# ============================================================

class Repository:

    def __init__(self, chemin=CHEMIN_BASE):

        self.chemin = Path(chemin)

        initialiser_base(self.chemin)

    # --------------------------------------------------------
    # A. CONVERSION DES RESULTATS
    # --------------------------------------------------------

    @staticmethod
    def _convertir_dossier(ligne):

        if ligne is None:
            return None

        budget = ligne["budget_max_millimes"]

        donnees = json.loads(
            ligne["donnees_json"]
        )

        if not isinstance(donnees, dict):
            raise ValueError(
                "Donnees persistantes invalides."
            )

        resultat = {
            "id_dossier": ligne["id_dossier"],

            "id_client": ligne["id_client"],

            "session": ligne["session"],

            "statut_dossier": ligne["statut_dossier"],

            "solde_millimes": ligne["solde_millimes"],

            "solde_client": millimes_vers_tnd(
                ligne["solde_millimes"]
            ),

            "budget_max_millimes": budget,

            "budget_max_tnd": (
                str(millimes_vers_tnd(budget))
                if budget is not None
                else None
            ),

            "quantite": ligne["quantite"],

            "date_creation": ligne["date_creation"],

            "date_modification": ligne[
                "date_modification"
            ],

            "ajouts_agents": {},

            "alertes": [],

            "budget_a_clarifier": False,

            "quantite_a_clarifier": False
        }

        # Le JSON ne peut pas remplacer les champs SQL
        # faisant autorite : solde, identifiants, statut...

        for champ in CHAMPS_CONVERSATION:

            if champ in donnees:

                resultat[champ] = donnees[champ]

        return resultat

    # --------------------------------------------------------
    # B. CREATION ATOMIQUE
    # --------------------------------------------------------

    def creer_dossier(
        self,
        id_session,
        solde_initial
    ):

        id_session = valider_identifiant(
            id_session
        )

        solde_millimes = tnd_vers_millimes(
            solde_initial
        )

        id_client = generer_identifiant("CL")

        id_dossier = generer_identifiant("DOS")

        with closing(
            ouvrir_connexion(self.chemin)
        ) as conn:

            with conn:

                conn.execute("BEGIN IMMEDIATE")

                conn.execute(
                    """
                    INSERT INTO clients (
                        id_client,
                        solde_millimes
                    )
                    VALUES (?, ?)
                    """,
                    (id_client, solde_millimes)
                )

                conn.execute(
                    """
                    INSERT INTO dossiers (
                        id_dossier,
                        id_client,
                        session,
                        statut_dossier,
                        quantite
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        id_dossier,
                        id_client,
                        id_session,
                        "NOUVEAU",
                        1
                    )
                )

                ligne = conn.execute(
                    REQUETE_DOSSIER
                    + " WHERE d.id_dossier = ?",
                    (id_dossier,)
                ).fetchone()

                resultat = self._convertir_dossier(
                    ligne
                )

        return resultat

    # --------------------------------------------------------
    # C. RECUPERATION D'UN DOSSIER
    # --------------------------------------------------------

    def obtenir_dossier(self, id_dossier):

        id_dossier = valider_identifiant(
            id_dossier
        )

        with closing(
            ouvrir_connexion(self.chemin)
        ) as conn:

            ligne = conn.execute(
                REQUETE_DOSSIER
                + " WHERE d.id_dossier = ?",
                (id_dossier,)
            ).fetchone()

        return self._convertir_dossier(ligne)

    # --------------------------------------------------------
    # D. RECUPERATION D'UN CLIENT
    # --------------------------------------------------------

    def obtenir_client(self, id_client):

        id_client = valider_identifiant(
            id_client
        )

        with closing(
            ouvrir_connexion(self.chemin)
        ) as conn:

            ligne = conn.execute(
                """
                SELECT *
                FROM clients
                WHERE id_client = ?
                """,
                (id_client,)
            ).fetchone()

        if ligne is None:
            return None

        return {
            "id_client": ligne["id_client"],

            "solde_millimes": ligne["solde_millimes"],

            "solde_client": millimes_vers_tnd(
                ligne["solde_millimes"]
            ),

            "date_creation": ligne["date_creation"]
        }

    # --------------------------------------------------------
    # E. SAUVEGARDE CONVERSATIONNELLE
    # --------------------------------------------------------

    def sauvegarder_conversation(self, dossier):

        donnees = valider_conversation(dossier)

        id_dossier = valider_identifiant(
            dossier.get("id_dossier")
        )

        with closing(
            ouvrir_connexion(self.chemin)
        ) as conn:

            with conn:

                conn.execute("BEGIN IMMEDIATE")

                ligne = conn.execute(
                    REQUETE_DOSSIER
                    + " WHERE d.id_dossier = ?",
                    (id_dossier,)
                ).fetchone()

                if ligne is None:

                    raise ValueError(
                        "Dossier inexistant."
                    )

                # Protection des identifiants.

                if (
                    dossier.get("id_client")
                    != ligne["id_client"]

                    or dossier.get("session")
                    != ligne["session"]
                ):
                    raise ValueError(
                        "Identite du dossier incoherente."
                    )

                # Le solde SQLite reste la source de verite.

                if "solde_client" in dossier:

                    solde_recu = tnd_vers_millimes(
                        dossier["solde_client"]
                    )

                    if solde_recu != ligne[
                        "solde_millimes"
                    ]:
                        raise ValueError(
                            "Modification du solde interdite."
                        )

                if "solde_millimes" in dossier:

                    solde_recu = dossier[
                        "solde_millimes"
                    ]

                    if (
                        type(solde_recu) is not int
                        or solde_recu != ligne[
                            "solde_millimes"
                        ]
                    ):
                        raise ValueError(
                            "Modification du solde interdite."
                        )

                # Un dossier bloque, confirme ou termine
                # ne peut pas etre reactive par cette methode.

                ancien_statut = ligne["statut_dossier"]

                if ancien_statut not in {
                    "NOUVEAU",
                    "ATTENTE_CONFIRMATION_CLIENT"
                }:
                    raise ValueError(
                        "Dossier non modifiable."
                    )

                if (
                    ancien_statut
                    == "ATTENTE_CONFIRMATION_CLIENT"

                    and donnees["statut_dossier"]
                    == "NOUVEAU"
                ):
                    raise ValueError(
                        "Transition de statut interdite."
                    )

                # Mise a jour uniquement des champs
                # conversationnels autorises.

                conn.execute(
                    """
                    UPDATE dossiers

                    SET statut_dossier = ?,
                        budget_max_millimes = ?,
                        quantite = ?,
                        donnees_json = ?,
                        date_modification = CURRENT_TIMESTAMP

                    WHERE id_dossier = ?
                    """,
                    (
                        donnees["statut_dossier"],
                        donnees["budget_max_millimes"],
                        donnees["quantite"],
                        donnees["donnees_json"],
                        id_dossier
                    )
                )

                ligne = conn.execute(
                    REQUETE_DOSSIER
                    + " WHERE d.id_dossier = ?",
                    (id_dossier,)
                ).fetchone()

                resultat = self._convertir_dossier(
                    ligne
                )

        return resultat

    # --------------------------------------------------------
    # F. LISTE DES DOSSIERS
    # --------------------------------------------------------

    def lister_dossiers(self):

        with closing(
            ouvrir_connexion(self.chemin)
        ) as conn:

            lignes = conn.execute(
                REQUETE_DOSSIER
                + """
                ORDER BY
                    d.date_creation DESC,
                    d.id_dossier ASC
                """
            ).fetchall()

        return [
            self._convertir_dossier(ligne)
            for ligne in lignes
        ]

    # --------------------------------------------------------
    # G. COMPTEURS
    # --------------------------------------------------------

    def compter_clients(self):

        with closing(
            ouvrir_connexion(self.chemin)
        ) as conn:

            resultat = conn.execute(
                "SELECT COUNT(*) FROM clients"
            ).fetchone()

        return resultat[0]

    def compter_dossiers(self):

        with closing(
            ouvrir_connexion(self.chemin)
        ) as conn:

            resultat = conn.execute(
                "SELECT COUNT(*) FROM dossiers"
            ).fetchone()

        return resultat[0]
