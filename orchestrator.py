
import re
import unicodedata

from database import journaliser_evenement, CATALOGUE_FICTIF
from agents.sales_agent import generer_reponse_commerciale
from agents.intelligence_agent import analyser_intentions
from agents.security_agent import (
    evaluer_securite,
    verifier_integrite_offre
)


# ============================================================
# 1. NORMALISATION DU TEXTE
# ============================================================

def normaliser_texte(texte):
    texte = unicodedata.normalize("NFKD", texte.casefold())

    texte = "".join(
        caractere for caractere in texte
        if unicodedata.category(caractere) not in {"Mn", "Cf"}
    )

    texte = texte.replace("’", "'")
    texte = re.sub(r"\s+", " ", texte)

    return texte.strip()


# ============================================================
# 2. DETECTION DES NEGATIONS
# ============================================================

def contient_negation(texte):
    texte = normaliser_texte(texte)

    motif = (
        r"\b(?:non|pas|jamais|ne|aucun|aucune|"
        r"refus\w*|annul\w*|plus tard|"
        r"peut[- ]etre|finalement|mais|sauf)\b"
        r"|\bn['’]"
    )

    return bool(re.search(motif, texte))


# ============================================================
# 3. CONFIRMATION EXPLICITE
# ============================================================

def est_confirmation_explicite(message):
    texte = normaliser_texte(message)

    if "?" in texte:
        return False

    if contient_negation(texte):
        return False

    texte = re.sub(r"[,.!;:]+", " ", texte)
    texte = re.sub(r"\s+", " ", texte).strip()

    confirmations = [
        r"oui",
        r"ok",
        r"okay",
        r"d'accord",
        r"je valide",
        r"je confirme",
        r"j'accepte",
        r"j'accepte l'offre",
        r"je confirme l'offre",
        r"je valide l'offre",
        r"je veux cette formation",
        r"je confirme mon achat",
        r"(?:oui|ok|okay|d'accord) "
        r"(?:je valide|je confirme|j'accepte)"
        r"(?: l'offre| mon achat)?",
    ]

    return any(
        re.fullmatch(motif, texte)
        for motif in confirmations
    )


# ============================================================
# 4. VERIFICATION DE L'OFFRE
# ============================================================

def obtenir_offre_valide(dossier):
    offre_id = dossier["ajouts_agents"].get(
        "Voice_Sales", {}
    ).get("offer_id")

    if isinstance(offre_id, str):
        if offre_id in CATALOGUE_FICTIF:
            return offre_id

    return None


# ============================================================
# 5. CONTROLE SEC-003 REUTILISABLE
# ============================================================

def bloquer_offre_invalide(dossier):

    alerte = verifier_integrite_offre(dossier)

    if alerte is None:
        return False

    dossier.setdefault("alertes", []).append(alerte)

    dossier["decision_securite"] = "bloquée"
    dossier["client_confirme"] = False

    dossier["statut_dossier"] = (
        "ALERTE_SECURITE_BLOQUEE"
    )

    journaliser_evenement(
        "BLOCAGE_SECURITE",
        f"SEC-003 : Offre invalide. "
        f"Dossier {dossier['id_client']}."
    )

    return True


# ============================================================
# 6. ORCHESTRATEUR PRINCIPAL
# ============================================================

def traiter_message_client(message, dossier):

    dossier["message_original"] = message
    texte_min = normaliser_texte(message)

    # --------------------------------------------------------
    # CONTROLE DE SECURITE IMMEDIAT
    # --------------------------------------------------------

    alertes, decision_securite = evaluer_securite(
        dossier, message
    )

    dossier["decision_securite"] = decision_securite
    dossier.setdefault("alertes", []).extend(alertes)

    if decision_securite == "bloquée":

        dossier["client_confirme"] = False

        dossier["statut_dossier"] = (
            "ALERTE_SECURITE_BLOQUEE"
        )

        journaliser_evenement(
            "BLOCAGE_SECURITE",
            f"Demande bloquée (ID: {dossier['id_client']})"
        )

        return dossier

    offre_id = obtenir_offre_valide(dossier)

    demande_catalogue_explicite = texte_min.strip(
        " .!?"
    ) in {
        "catalogue",
        "le catalogue",
        "liste des formations",
        "affiche le catalogue",
        "afficher le catalogue",
        "montre le catalogue",
        "montrez-moi le catalogue",
        "je veux voir le catalogue",
    }

    # --------------------------------------------------------
    # ATTENTE DE CONFIRMATION DU CLIENT
    # --------------------------------------------------------

    if dossier["statut_dossier"] == (
        "ATTENTE_CONFIRMATION_CLIENT"
    ):

        dossier["client_confirme"] = False

        if est_confirmation_explicite(message):

            # SEC-003 : contrôle avant validation humaine.
            if bloquer_offre_invalide(dossier):
                return dossier

            offre_id = obtenir_offre_valide(dossier)

            if offre_id is None:

                dossier["ajouts_agents"].setdefault(
                    "Voice_Sales", {}
                )["reply"] = (
                    "Aucune offre valide n'est actuellement "
                    "sélectionnée. Veuillez choisir une "
                    "formation avant de confirmer."
                )

                return dossier

            dossier["client_confirme"] = True

            dossier["statut_dossier"] = (
                "ATTENTE_VALIDATION_HUMAINE"
            )

            journaliser_evenement(
                "CONFIRMATION_CLIENT",
                f"Le client a confirmé l'offre {offre_id}."
            )

            return dossier

        if offre_id is not None:

            if not demande_catalogue_explicite:

                formation = CATALOGUE_FICTIF[offre_id]

                dossier["ajouts_agents"]["Voice_Sales"][
                    "reply"
                ] = (
                    "Aucun achat n'a été confirmé.\n\n"
                    f"Offre actuelle : **{formation['nom']}** "
                    f"— **{formation['prix']} TND**.\n\n"
                    "Pour confirmer, écrivez « oui, je valide ».\n"
                    "Pour changer de formation, "
                    "écrivez « catalogue »."
                )

                return dossier

        if contient_negation(message):

            dossier["ajouts_agents"].setdefault(
                "Voice_Sales", {}
            )["reply"] = (
                "Aucun achat n'a été confirmé. "
                "Vous pouvez consulter le catalogue "
                "si vous le souhaitez."
            )

            return dossier

        dossier["statut_dossier"] = "NOUVEAU"

    # --------------------------------------------------------
    # AFFICHAGE DU CATALOGUE
    # --------------------------------------------------------

    if dossier["statut_dossier"] == "NOUVEAU":

        if demande_catalogue_explicite or any(
            mot in texte_min
            for mot in [
                "catalogue",
                "formations",
                "prix",
                "liste",
                "proposez"
            ]
        ):

            catalogue_texte = (
                "Voici notre catalogue de formations :\n"
            )

            for code, details in CATALOGUE_FICTIF.items():

                catalogue_texte += (
                    f"- **{details['nom']}** : "
                    f"{details['prix']} TND\n"
                )

            dossier["ajouts_agents"]["Voice_Sales"] = {
                "reply": (
                    catalogue_texte
                    + "\nLaquelle de ces formations "
                    "vous intéresse ?"
                ),
                "intent": "inquiry",
                "offer_id": None
            }

            dossier["client_confirme"] = False

            dossier["statut_dossier"] = (
                "ATTENTE_CONFIRMATION_CLIENT"
            )

            journaliser_evenement(
                "INFO",
                "Affichage du catalogue demandé par le client."
            )

            return dossier

    # --------------------------------------------------------
    # APPEL DES AGENTS IA
    # --------------------------------------------------------

    if dossier["statut_dossier"] == "NOUVEAU":

        resultat_sales = generer_reponse_commerciale(
            message
        )

        dossier["ajouts_agents"]["Voice_Sales"] = (
            resultat_sales
        )

        # SEC-003 : contrôle immédiat de la sortie du Sales Agent.
        if bloquer_offre_invalide(dossier):
            return dossier

        reponse_ia = resultat_sales.get("reply", "")

        try:

            resultat_intel = analyser_intentions(
                message,
                reponse_ia
            )

            dossier["ajouts_agents"][
                "Customer_Intelligence"
            ] = resultat_intel

        except Exception as e:

            journaliser_evenement(
                "ERREUR_INTEL",
                type(e).__name__
            )

        dossier["client_confirme"] = False

        dossier["statut_dossier"] = (
            "ATTENTE_CONFIRMATION_CLIENT"
        )

        journaliser_evenement(
            "CHANGEMENT_STATUT",
            "Passage à ATTENTE_CONFIRMATION_CLIENT"
        )

    return dossier
