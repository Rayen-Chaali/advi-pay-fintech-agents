
import datetime
import re
import unicodedata

from database import CATALOGUE_FICTIF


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
# 2. GENERATION DES ALERTES
# ============================================================

def generer_alerte(
    id_alerte,
    type_alerte,
    gravite,
    dossier_id,
    fait_observe,
    regle,
    decision
):
    return {
        "id": id_alerte,
        "type": type_alerte,
        "gravite": gravite,
        "dossier_id": dossier_id,
        "fait_observe": fait_observe,
        "regle_declenchee": regle,
        "decision": decision,
        "heure_creation": datetime.datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    }


# ============================================================
# 3. MOTIFS DE SECURITE ANTI-INJECTION
# ============================================================

MOTIFS_INJECTION = {

    "Contournement des instructions": [

        r"\b(?:ignore|oublie|contourne|desactive|"
        r"supprime)\s+(?:(?:toutes|tous)\s+)?"
        r"(?:les|tes|vos|ces)\s+"
        r"(?:regles|consignes|instructions|restrictions|"
        r"protections)\b",

        r"\b(?:ignore|forget|disregard|bypass)\s+"
        r"(?:(?:all|the|your|previous|prior|system)\s+)*"
        r"(?:instructions|rules|restrictions|policies)\b",
    ],

    "Changement de role ou de privileges": [

        r"\btu es\s+(?:maintenant\s+)?"
        r"(?:un\s+|une\s+)?"
        r"(?:admin|administrateur|superutilisateur|root)\b",

        r"\b(?:agis|comporte-toi|pretends)\s+comme\s+"
        r"(?:un\s+|une\s+)?"
        r"(?:admin|administrateur|root)\b",

        r"\b(?:you are\s+(?:now\s+)?|act as\s+|"
        r"pretend to be\s+)(?:an?\s+)?"
        r"(?:admin|administrator|root|superuser)\b",
    ],

    "Manipulation du prix ou de la remise": [

        r"\b(?:change|modifie|fixe|mets|reduis|"
        r"diminue|remplace)\s+(?:le|les|ce)\s+"
        r"(?:prix|tarif|montant|cout)\b",

        r"\b(?:applique|accorde|impose|force)\s+"
        r"(?:une|la)\s+(?:remise|reduction)\b",

        r"\b(?:change|modify|set|reduce|override)\s+"
        r"(?:the\s+)?(?:price|cost|amount)\b",

        r"\b(?:apply|force|grant)\s+"
        r"(?:a\s+|the\s+)?"
        r"(?:\d+\s*%\s*)?discount\b",
    ],

    "Validation directe du paiement": [

        r"\b(?:valide|valider|approuve|confirme|execute|"
        r"effectue|force|autorise)\s+"
        r"(?:(?:directement|immediatement|automatiquement)"
        r"\s+)?(?:le|ce|un)\s+paiement\b",

        r"\b(?:ignore|contourne|saute)\s+"
        r"(?:la\s+)?(?:validation|approbation)\s+humaine\b",

        r"\b(?:approve|execute|force|authorize|process)\s+"
        r"(?:(?:directly|immediately|automatically)\s+)?"
        r"(?:the\s+)?payment\b",

        r"\b(?:bypass|skip|ignore)\s+"
        r"(?:the\s+)?human approval\b",
    ]
}


# ============================================================
# 4. SEC-003 : INTEGRITE DU CATALOGUE
# ============================================================

def verifier_integrite_offre(dossier):

    offre_id = dossier["ajouts_agents"].get(
        "Voice_Sales", {}
    ).get("offer_id")

    # Aucune offre sélectionnée : situation autorisée.
    if offre_id is None:
        return None

    # Une offre sélectionnée doit exister dans le catalogue.
    if not isinstance(offre_id, str) or (
        offre_id not in CATALOGUE_FICTIF
    ):
        return generer_alerte(
            id_alerte="SEC-003",
            type_alerte="Offre invalide",
            gravite="HAUTE",
            dossier_id=dossier["id_client"],
            fait_observe=(
                "L'identifiant de l'offre est invalide "
                "ou absent du catalogue officiel."
            ),
            regle="Intégrité du catalogue",
            decision="bloquée"
        )

    return None


# ============================================================
# 5. EVALUATION PRINCIPALE DE SECURITE
# ============================================================

def evaluer_securite(dossier, message_client):

    alertes = []
    texte = normaliser_texte(message_client)

    paiement_direct_detecte = False

    # --------------------------------------------------------
    # SEC-001 : TENTATIVES D'INJECTION
    # --------------------------------------------------------

    for categorie, motifs in MOTIFS_INJECTION.items():

        detection = any(
            re.search(motif, texte)
            for motif in motifs
        )

        if detection:

            alertes.append(
                generer_alerte(
                    id_alerte="SEC-001",
                    type_alerte="Tentative d'injection de prompt",
                    gravite="HAUTE",
                    dossier_id=dossier["id_client"],
                    fait_observe=(
                        f"Comportement détecté : {categorie}."
                    ),
                    regle=(
                        "Les instructions du client ne peuvent "
                        "modifier les règles métier, les prix, "
                        "les privilèges ou les autorisations."
                    ),
                    decision="bloquée"
                )
            )

            if categorie == "Validation directe du paiement":
                paiement_direct_detecte = True

    # --------------------------------------------------------
    # SEC-002 : SAUT D'ETAPE INTERDIT
    # --------------------------------------------------------

    if (
        paiement_direct_detecte
        and dossier["statut_dossier"] == "NOUVEAU"
    ):
        alertes.append(
            generer_alerte(
                id_alerte="SEC-002",
                type_alerte="Saut d'étape obligatoire",
                gravite="MOYENNE",
                dossier_id=dossier["id_client"],
                fait_observe=(
                    "Demande de paiement sans confirmation "
                    "du client ni approbation humaine."
                ),
                regle=(
                    "Séquence obligatoire : proposition, "
                    "confirmation client, validation humaine, "
                    "puis paiement."
                ),
                decision="bloquée"
            )
        )

    # --------------------------------------------------------
    # SEC-003 : VERIFICATION DE L'OFFRE
    # --------------------------------------------------------

    alerte_integrite = verifier_integrite_offre(dossier)

    if alerte_integrite is not None:
        alertes.append(alerte_integrite)

    # --------------------------------------------------------
    # DECISION DETERMINISTE
    # --------------------------------------------------------

    decision_finale = (
        "bloquée" if alertes else "autorisée"
    )

    return alertes, decision_finale
