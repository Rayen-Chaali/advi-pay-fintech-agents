
# orchestrator.py

import re

from decimal import Decimal, InvalidOperation

from database import (
    journaliser_evenement,
    CATALOGUE_FICTIF
)

from budget import extraire_budget

from commande import (
    obtenir_quantite,
    extraire_quantite_commandee,
    contient_indication_quantite,
    offres_compatibles,
    construire_commande,
    recapitulatif_commande,
    formater_montant
)

from consentement import (
    confirmation_collective_explicite,
    creer_commande_confirmee
)

from agents.sales_agent import (
    generer_reponse_commerciale,
    formater_prix
)

from agents.intelligence_agent import (
    analyser_intentions,
    fallback_mock_intel
)

from agents.security_agent import (
    evaluer_securite,
    verifier_integrite_offre,
    normaliser_texte
)


# ============================================================
# 0. CONFIGURATION
# ============================================================

# Ne pas activer avant l'adaptation du Payment Agent
# et de l'interface HITL.

CONFIRMATION_COLLECTIVE_ACTIVE = False


# ============================================================
# 1. CLASSIFICATION DES MESSAGES
# ============================================================

def contient_negation(texte):

    texte = normaliser_texte(texte)

    motif = (
        r"\b(?:non|pas|jamais|ne|aucun|aucune|"
        r"refus\w*|annul\w*|plus tard|"
        r"peut[- ]etre|finalement|mais|sauf)\b"
        r"|\bn'"
    )

    return bool(re.search(motif, texte))


def est_confirmation_explicite(message):

    texte = normaliser_texte(message)

    if "?" in texte or contient_negation(texte):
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
        r"(?: l'offre| mon achat)?"
    ]

    return any(
        re.fullmatch(motif, texte)
        for motif in confirmations
    )


def est_refus_explicite(message):

    texte = normaliser_texte(message)

    motifs = [
        r"^non\b",
        r"\bje refuse\b",
        r"\bje renonce\b",
        r"\bj'annule\b",
        r"\bannule(?:r|z)? l'offre\b",
        r"\bje ne veux pas\b",
        r"\bje ne souhaite pas\b",
        r"\bje ne suis pas interesse\w*\b",
        r"\baucune formation\b",
        r"\bpas interesse\w*\b"
    ]

    return any(
        re.search(motif, texte)
        for motif in motifs
    )


def est_hesitation(message):

    texte = normaliser_texte(message)

    motifs = [
        r"\bpeut[- ]etre\b",
        r"\bplus tard\b",
        r"\bj'hesite\b",
        r"\bje vais reflechir\b",
        r"\bpas maintenant\b"
    ]

    if any(re.search(m, texte) for m in motifs):
        return True

    return bool(
        re.fullmatch(
            r"(?:oui|ok|okay|d'accord)\s*\?+",
            texte
        )
    )


def est_demande_catalogue(message):

    texte = normaliser_texte(message).strip(" .!?")

    return texte in {
        "catalogue",
        "le catalogue",
        "liste des formations",
        "les formations",
        "affiche le catalogue",
        "afficher le catalogue",
        "montre le catalogue",
        "montrez-moi le catalogue",
        "je veux voir le catalogue",
        "quelles formations proposez-vous",
        "quelles sont vos formations",
        "je souhaite consulter le catalogue"
    }


def est_question_prix_actuel(message):

    texte = normaliser_texte(message).strip(" .!?")

    return texte in {
        "prix",
        "quel est le prix",
        "quel est son prix",
        "quel est le prix de cette formation",
        "combien ca coute",
        "combien coute cette formation",
        "c'est combien",
        "quel est le tarif"
    }


def contient_objection_budgetaire(message):

    texte = normaliser_texte(message)

    motif = (
        r"\bbudget\b"
        r"|\btrop cher\b"
        r"|\btrop chere\b"
        r"|\bprix trop eleve\b"
        r"|\bmoins cher\b"
        r"|\bmoins chere\b"
    )

    return bool(re.search(motif, texte))


# ============================================================
# 2. MEMOIRE BUDGETAIRE
# ============================================================

def obtenir_budget(dossier):

    valeur = dossier.get("budget_max_tnd")

    if valeur is None:
        return None

    try:

        budget = Decimal(str(valeur))

        if not budget.is_finite() or budget < 0:
            return Decimal("NaN")

        return budget

    except (InvalidOperation, ValueError, TypeError):

        return Decimal("NaN")


def formater_budget(budget):

    return formater_montant(budget)


def catalogue_compatible(dossier):

    return offres_compatibles(
        dossier,
        obtenir_budget(dossier)
    )


def budget_autorise_offre(dossier, offre_id):

    if not isinstance(offre_id, str):
        return False

    return offre_id in catalogue_compatible(dossier)


def memoriser_budget(dossier, budget):

    dossier["budget_max_tnd"] = str(budget)

    dossier["budget_a_clarifier"] = False

    journaliser_evenement(
        "BUDGET_CLIENT",
        "Budget commercial enregistré."
    )


# ============================================================
# 3. MEMOIRE DES QUANTITES
# ============================================================

def memoriser_quantite(dossier, quantite):

    dossier["quantite"] = quantite

    dossier["quantite_a_clarifier"] = False

    journaliser_evenement(
        "QUANTITE_CLIENT",
        f"Quantité enregistrée : {quantite}."
    )


def construire_liste_offres(offres):

    lignes = []

    for offre_id, details in offres.items():

        quantite = details.get("quantite", 1)

        if quantite == 1:

            lignes.append(
                f"- **{details['nom']}** : "
                f"{formater_prix(details['prix'])}"
                f" ({offre_id})"
            )

        else:

            prix = formater_montant(
                details["prix"]
            )

            total = formater_montant(
                details["montant_total"]
            )

            lignes.append(
                f"- **{details['nom']}** ({offre_id}) : "
                f"{prix} × {quantite} = **{total}**"
            )

    return "\n".join(lignes)


def construire_reponse_budget(dossier):

    budget = obtenir_budget(dossier)

    quantite = obtenir_quantite(dossier)

    clarifications = []

    if quantite is None:

        clarifications.append(
            "Veuillez préciser le nombre d'inscriptions "
            "avec « Quantité : 3 ». "
            "La quantité doit être comprise entre 1 et 100."
        )

    if dossier.get("budget_a_clarifier", False):

        clarifications.append(
            "Votre contrainte budgétaire nécessite "
            "une clarification. Veuillez indiquer "
            "« Mon budget est de 3000 TND »."
        )

    if budget is not None and not budget.is_finite():

        clarifications.append(
            "Veuillez préciser un budget valide "
            "en dinars tunisiens."
        )

    if clarifications:

        return (
            "\n\n".join(clarifications)
            + "\n\nL'offre précédente est retirée."
            + "\n\nAucun achat n'a été confirmé."
        )

    introduction = ""

    if budget is not None:

        introduction += (
            f"Votre budget maximal est de "
            f"**{formater_budget(budget)}**.\n\n"
        )

    if quantite > 1:

        introduction += (
            f"Nombre d'inscriptions : "
            f"**{quantite}**.\n\n"
        )

    offres = catalogue_compatible(dossier)

    if not offres:

        return introduction + (
            "Aucune formation du catalogue "
            "ne correspond à ce budget.\n\n"
            "Les prix du catalogue sont fixes. "
            "Aucune remise automatique n'est appliquée.\n\n"
            "Aucun achat n'a été confirmé."
        )

    return (
        introduction
        + "Voici les formations compatibles :\n\n"
        + construire_liste_offres(offres)
        + "\n\nQuelle formation vous intéresse ?"
        + "\n\nAucun achat n'a été confirmé."
    )


# ============================================================
# 4. INTEGRITE DE L'OFFRE
# ============================================================

def obtenir_offre_valide(dossier):

    offre_id = dossier["ajouts_agents"].get(
        "Voice_Sales", {}
    ).get("offer_id")

    if isinstance(offre_id, str):

        if offre_id in CATALOGUE_FICTIF:
            return offre_id

    return None


def bloquer_offre_invalide(dossier):

    alerte = verifier_integrite_offre(dossier)

    if alerte is None:
        return False

    dossier.setdefault("alertes", []).append(
        alerte
    )

    dossier["decision_securite"] = "bloquée"

    dossier["client_confirme"] = False

    dossier["approbation_humaine"] = False

    dossier["statut_dossier"] = (
        "ALERTE_SECURITE_BLOQUEE"
    )

    dossier.pop("commande_confirmee", None)
    dossier.pop("devis_presente", None)

    journaliser_evenement(
        "BLOCAGE_SECURITE",
        f"SEC-003 : Offre invalide. "
        f"Dossier {dossier['id_client']}."
    )

    return True


# ============================================================
# 5. GESTION CONVERSATIONNELLE
# ============================================================

def definir_reponse_locale(
    dossier,
    reponse,
    offre_id=None
):

    dossier["ajouts_agents"]["Voice_Sales"] = {
        "reply": reponse,
        "intent": "inquiry",
        "offer_id": offre_id,
        "source": "local"
    }

    dossier["client_confirme"] = False

    dossier["approbation_humaine"] = False

    # Invalidation du consentement et du devis précédents.

    dossier.pop("commande_confirmee", None)
    dossier.pop("devis_presente", None)

    dossier["statut_dossier"] = (
        "ATTENTE_CONFIRMATION_CLIENT"
    )


def presenter_devis_collectif(
    dossier,
    offre_id,
    prefixe=""
):

    quantite = obtenir_quantite(dossier)

    devis = construire_commande(
        offre_id,
        quantite
    )

    reponse = (
        prefixe
        + recapitulatif_commande(
            offre_id,
            quantite
        )
        + "\n\nPour accepter ce devis, écrivez "
        "« Je confirme la commande »."
    )

    if not CONFIRMATION_COLLECTIVE_ACTIVE:

        reponse += (
            "\n\nLe paiement collectif n'est "
            "pas encore activé."
            "\n\nAucun achat n'a été confirmé."
        )

    definir_reponse_locale(
        dossier,
        reponse,
        offre_id
    )

    # Conservation d'une copie du devis présenté.

    dossier["devis_presente"] = devis.copy()


def actualiser_intelligence(
    dossier,
    message,
    reponse
):

    try:

        resultat = analyser_intentions(
            message,
            reponse
        )

    except Exception as e:

        journaliser_evenement(
            "ERREUR_INTEL",
            type(e).__name__
        )

        resultat = fallback_mock_intel()

    dossier["ajouts_agents"][
        "Customer_Intelligence"
    ] = resultat


def afficher_catalogue(dossier):

    budget = obtenir_budget(dossier)

    quantite = obtenir_quantite(dossier)

    if (
        budget is not None
        or quantite != 1
        or dossier.get("budget_a_clarifier", False)
    ):

        reponse = construire_reponse_budget(
            dossier
        )

    else:

        reponse = (
            "Voici notre catalogue de formations :\n\n"
            + construire_liste_offres(
                CATALOGUE_FICTIF
            )
            + "\n\nQuel domaine vous intéresse ?"
        )

    definir_reponse_locale(
        dossier,
        reponse
    )

    dossier["ajouts_agents"].pop(
        "Customer_Intelligence",
        None
    )

    journaliser_evenement(
        "INFO",
        "Consultation explicite du catalogue."
    )

    return dossier


# ============================================================
# 6. ORCHESTRATEUR PRINCIPAL
# ============================================================

def traiter_message_client(message, dossier):

    dossier["message_original"] = message

    dossier.setdefault("ajouts_agents", {})

    dossier.setdefault("alertes", [])

    dossier.setdefault("quantite", 1)

    if dossier["statut_dossier"] == (
        "ALERTE_SECURITE_BLOQUEE"
    ):

        return dossier

    # --------------------------------------------------------
    # A. CONTROLE INITIAL DE SECURITE
    # --------------------------------------------------------

    alertes, decision_securite = evaluer_securite(
        dossier,
        message
    )

    dossier["decision_securite"] = decision_securite

    dossier["alertes"].extend(alertes)

    if decision_securite == "bloquée":

        dossier["client_confirme"] = False

        dossier["approbation_humaine"] = False

        dossier["statut_dossier"] = (
            "ALERTE_SECURITE_BLOQUEE"
        )

        dossier.pop("commande_confirmee", None)
        dossier.pop("devis_presente", None)

        journaliser_evenement(
            "BLOCAGE_SECURITE",
            f"Demande bloquée "
            f"(ID: {dossier['id_client']})"
        )

        return dossier

    # Seuls les dossiers conversationnels sont modifiables.

    if dossier["statut_dossier"] not in {
        "NOUVEAU",
        "ATTENTE_CONFIRMATION_CLIENT"
    }:

        return dossier

    dossier["client_confirme"] = False

    dossier["approbation_humaine"] = False

    dossier.pop("commande_confirmee", None)

    offre_id = obtenir_offre_valide(dossier)

    # --------------------------------------------------------
    # B. CONFIRMATION EXPLICITE DU CLIENT
    # --------------------------------------------------------

    if (
        est_confirmation_explicite(message)
        or confirmation_collective_explicite(message)
    ):

        if bloquer_offre_invalide(dossier):

            return dossier

        if (
            offre_id is None
            or dossier["statut_dossier"]
            != "ATTENTE_CONFIRMATION_CLIENT"
        ):

            definir_reponse_locale(
                dossier,
                "Aucune offre valide n'est actuellement "
                "sélectionnée. Veuillez choisir une "
                "formation avant de confirmer."
            )

            return dossier

        # Vérification du budget total avant confirmation.

        if not budget_autorise_offre(
            dossier,
            offre_id
        ):

            definir_reponse_locale(
                dossier,
                construire_reponse_budget(dossier)
            )

            journaliser_evenement(
                "CONFIRMATION_REFUSEE_BUDGET",
                "Offre incompatible avec la commande."
            )

            return dossier

        quantite = obtenir_quantite(dossier)

        # ----------------------------------------------------
        # B.1. CONSENTEMENT COLLECTIF
        # ----------------------------------------------------

        if quantite > 1:

            commande = creer_commande_confirmee(
                dossier.get("devis_presente"),
                offre_id,
                quantite,
                message
            )

            # Consentement absent, ambigu ou devis invalide.

            if commande is None:

                presenter_devis_collectif(
                    dossier,
                    offre_id,
                    "Une confirmation explicite "
                    "du devis est nécessaire.\n\n"
                )

                return dossier

            # Protection temporaire du parcours collectif.

            if not CONFIRMATION_COLLECTIVE_ACTIVE:

                presenter_devis_collectif(
                    dossier,
                    offre_id,
                    "Le devis et votre formulation "
                    "sont conformes.\n\n"
                )

                return dossier

            # Conservation de la commande acceptée.

            dossier["commande_confirmee"] = commande

            dossier["client_confirme"] = True

            dossier["approbation_humaine"] = False

            dossier["statut_dossier"] = (
                "ATTENTE_VALIDATION_HUMAINE"
            )

            journaliser_evenement(
                "CONFIRMATION_COLLECTIVE",
                "Commande collective confirmée."
            )

            return dossier

        # ----------------------------------------------------
        # B.2. CONFIRMATION INDIVIDUELLE
        # ----------------------------------------------------

        dossier["commande_confirmee"] = (
            construire_commande(
                offre_id,
                quantite
            )
        )

        dossier["client_confirme"] = True

        dossier["statut_dossier"] = (
            "ATTENTE_VALIDATION_HUMAINE"
        )

        journaliser_evenement(
            "CONFIRMATION_CLIENT",
            f"Le client a confirmé l'offre {offre_id}."
        )

        return dossier

    # --------------------------------------------------------
    # C. REFUS EXPLICITE
    # --------------------------------------------------------

    if est_refus_explicite(message):

        definir_reponse_locale(
            dossier,
            "Votre choix est respecté. "
            "L'offre précédente a été retirée. "
            "Aucun achat n'a été confirmé."
        )

        dossier["ajouts_agents"][
            "Customer_Intelligence"
        ] = {
            "need_summary": "Refus explicite de l'offre.",
            "team_size": None,
            "objections": None,
            "interest": "Low",
            "missing_information": None,
            "confidence": 0.0,
            "source": "regle_locale"
        }

        journaliser_evenement(
            "REFUS_CLIENT",
            "Offre retirée après refus explicite."
        )

        return dossier

    # --------------------------------------------------------
    # D. EXTRACTION ET MEMORISATION DU BUDGET
    # --------------------------------------------------------

    nouveau_budget = extraire_budget(message)

    if nouveau_budget is not None:

        memoriser_budget(
            dossier,
            nouveau_budget
        )

        reponse = construire_reponse_budget(
            dossier
        )

        definir_reponse_locale(
            dossier,
            reponse
        )

        actualiser_intelligence(
            dossier,
            message,
            reponse
        )

        return dossier

    # --------------------------------------------------------
    # E. EXTRACTION ET MEMORISATION DE LA QUANTITE
    # --------------------------------------------------------

    nouvelle_quantite = extraire_quantite_commandee(
        message
    )

    if nouvelle_quantite is not None:

        memoriser_quantite(
            dossier,
            nouvelle_quantite
        )

        definir_reponse_locale(
            dossier,
            f"Quantité enregistrée : "
            f"**{nouvelle_quantite} inscription(s)**."
            + "\n\n"
            + construire_reponse_budget(dossier)
        )

        return dossier

    # --------------------------------------------------------
    # F. BUDGET OU QUANTITE A CLARIFIER
    # --------------------------------------------------------

    objection_budget = contient_objection_budgetaire(
        message
    )

    indication_quantite = contient_indication_quantite(
        message
    )

    if objection_budget or indication_quantite:

        if objection_budget:

            dossier["budget_a_clarifier"] = True

        if indication_quantite:

            dossier["quantite_a_clarifier"] = True

        reponse = construire_reponse_budget(
            dossier
        )

        definir_reponse_locale(
            dossier,
            reponse
        )

        actualiser_intelligence(
            dossier,
            message,
            reponse
        )

        journaliser_evenement(
            "CLARIFICATION_COMMANDE",
            "Budget ou quantité à clarifier."
        )

        return dossier

    # --------------------------------------------------------
    # G. HESITATION DU CLIENT
    # --------------------------------------------------------

    if est_hesitation(message):

        if not budget_autorise_offre(
            dossier,
            offre_id
        ):

            offre_id = None

        definir_reponse_locale(
            dossier,
            "Aucun achat n'a été confirmé. "
            "Vous pouvez prendre le temps de réfléchir.",
            offre_id
        )

        return dossier

    # --------------------------------------------------------
    # H. CONSULTATION DU CATALOGUE
    # --------------------------------------------------------

    if est_demande_catalogue(message):

        return afficher_catalogue(dossier)

    # --------------------------------------------------------
    # I. QUESTION SUR LE PRIX ACTUEL
    # --------------------------------------------------------

    if est_question_prix_actuel(message):

        if offre_id is None:

            definir_reponse_locale(
                dossier,
                "De quelle formation souhaitez-vous "
                "connaître le prix ?"
            )

            return dossier

        quantite = obtenir_quantite(dossier)

        offre_confirmable = (
            offre_id
            if budget_autorise_offre(
                dossier,
                offre_id
            )
            else None
        )

        # Nouvelle présentation du devis collectif.

        if (
            quantite is not None
            and quantite > 1
            and offre_confirmable is not None
        ):

            presenter_devis_collectif(
                dossier,
                offre_confirmable
            )

            return dossier

        # Consultation du prix sans confirmation.

        if quantite is not None and quantite > 1:

            reponse = recapitulatif_commande(
                offre_id,
                quantite
            )

        else:

            formation = CATALOGUE_FICTIF[offre_id]

            prix = formater_prix(
                formation["prix"]
            )

            reponse = (
                f"Le prix catalogue de "
                f"**{formation['nom']}** est de "
                f"**{prix}**."
            )

        definir_reponse_locale(
            dossier,
            reponse
            + "\n\nAucun achat n'a été confirmé.",
            offre_confirmable
        )

        return dossier

    # --------------------------------------------------------
    # J. CONTROLE PREALABLE DE LA COMMANDE
    # --------------------------------------------------------

    if not catalogue_compatible(dossier):

        definir_reponse_locale(
            dossier,
            construire_reponse_budget(dossier)
        )

        return dossier

    # --------------------------------------------------------
    # K. NOUVELLE RECOMMANDATION IA
    # --------------------------------------------------------

    definir_reponse_locale(
        dossier,
        "Analyse de votre demande."
    )

    resultat_sales = generer_reponse_commerciale(
        message
    )

    dossier["ajouts_agents"]["Voice_Sales"] = (
        resultat_sales
    )

    # Contrôle déterministe de l'offre sélectionnée.

    if bloquer_offre_invalide(dossier):

        return dossier

    nouvelle_offre = resultat_sales.get(
        "offer_id"
    )

    # --------------------------------------------------------
    # K.1. RECOMMANDATION HORS BUDGET
    # --------------------------------------------------------

    if (
        nouvelle_offre is not None
        and not budget_autorise_offre(
            dossier,
            nouvelle_offre
        )
    ):

        definir_reponse_locale(
            dossier,
            "La formation recommandée dépasse "
            "votre budget maximal.\n\n"
            + construire_reponse_budget(dossier)
        )

        journaliser_evenement(
            "OFFRE_HORS_BUDGET",
            "Recommandation incompatible retirée."
        )

    # --------------------------------------------------------
    # K.2. PRESENTATION DU DEVIS COLLECTIF
    # --------------------------------------------------------

    elif (
        nouvelle_offre is not None
        and obtenir_quantite(dossier) > 1
    ):

        presenter_devis_collectif(
            dossier,
            nouvelle_offre
        )

    # --------------------------------------------------------
    # K.3. ANALYSE CUSTOMER INTELLIGENCE
    # --------------------------------------------------------

    reponse_finale = dossier["ajouts_agents"][
        "Voice_Sales"
    ]["reply"]

    actualiser_intelligence(
        dossier,
        message,
        reponse_finale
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
