
# consentement.py

from commande import construire_commande
from quantity import quantite_valide
from agents.security_agent import normaliser_texte

# ============================================================
# 1. STRUCTURE OBLIGATOIRE D'UNE COMMANDE
# ============================================================

CHAMPS_COMMANDE = {
    "offre_id",
    "quantite",
    "prix_unitaire_tnd",
    "montant_total_tnd",
    "devise"
}

# ============================================================
# 2. VERIFICATION DE L'INSTANTANE
# ============================================================

def instantane_valide(
    instantane,
    offre_id,
    quantite
):

    if not isinstance(instantane, dict):
        return False

    if set(instantane) != CHAMPS_COMMANDE:
        return False

    if not quantite_valide(quantite):
        return False

    if not quantite_valide(
        instantane["quantite"]
    ):
        return False

    for champ in CHAMPS_COMMANDE - {"quantite"}:

        if type(instantane[champ]) is not str:
            return False

    try:

        commande_attendue = construire_commande(
            offre_id,
            quantite
        )

    except (ValueError, TypeError, KeyError):

        return False

    return instantane == commande_attendue

# ============================================================
# 3. CONFIRMATION EXPLICITE D'UNE COMMANDE
# ============================================================

def confirmation_collective_explicite(message):

    if not isinstance(message, str):
        return False

    texte = normaliser_texte(message)
    texte = texte.strip(" .!")

    confirmations = {
        "je confirme mon achat",
        "je confirme la commande",
        "je confirme cette commande",
        "je valide la commande",
        "j'accepte cette commande"
    }

    return texte in confirmations

# ============================================================
# 4. CREATION DU CONSENTEMENT
# ============================================================

def creer_commande_confirmee(
    devis,
    offre_id,
    quantite,
    message
):

    if not confirmation_collective_explicite(
        message
    ):
        return None

    if not instantane_valide(
        devis,
        offre_id,
        quantite
    ):
        return None

    # Copie indépendante du devis initial.

    return devis.copy()

# ============================================================
# 5. VERIFICATION DE L'APPROBATION HUMAINE
# ============================================================

def approbation_correspond(
    approbation,
    commande_confirmee,
    offre_id,
    quantite
):

    if not isinstance(approbation, dict):
        return False

    if approbation.get("approuve") is not True:
        return False

    if not instantane_valide(
        commande_confirmee,
        offre_id,
        quantite
    ):
        return False

    commande_approuvee = approbation.get(
        "commande"
    )

    if not instantane_valide(
        commande_approuvee,
        offre_id,
        quantite
    ):
        return False

    return (
        commande_approuvee
        == commande_confirmee
    )