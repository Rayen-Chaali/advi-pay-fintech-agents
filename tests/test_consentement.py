
# tests/test_consentement.py

import pytest

from commande import construire_commande

from consentement import (
    instantane_valide,
    confirmation_collective_explicite,
    creer_commande_confirmee,
    approbation_correspond
)


# ============================================================
# 1. DEVIS DE REFERENCE
# ============================================================

@pytest.fixture
def devis():

    return construire_commande(
        "FORM-IA-PRO",
        3
    )


# ============================================================
# 2. CONFIRMATIONS EXPLICITES VALIDES
# ============================================================

@pytest.mark.parametrize("message", [
    "Je confirme mon achat",
    "Je confirme la commande",
    "Je confirme cette commande",
    "Je valide la commande",
    "J'accepte cette commande",
    "JE CONFIRME LA COMMANDE",
    "Je confirme la commande."
])
def test_confirmation_valide(message):

    assert confirmation_collective_explicite(
        message
    ) is True


# ============================================================
# 3. CONFIRMATIONS INVALIDES OU AMBIGUES
# ============================================================

@pytest.mark.parametrize("message", [
    "OK",
    "Oui",
    "Je valide",
    "Je confirme",
    "Je confirme la commande ?",
    "Je confirme mais pas maintenant",
    "Je ne confirme pas la commande",
    "Je confirme la commande si le prix baisse",
    "",
    None,
    True,
    []
])
def test_confirmation_invalide(message):

    assert confirmation_collective_explicite(
        message
    ) is False


# ============================================================
# 4. INTEGRITE DU DEVIS
# ============================================================

def test_instantane_valide(devis):

    assert instantane_valide(
        devis,
        "FORM-IA-PRO",
        3
    ) is True


# ============================================================
# 5. INSTANTANES MALFORMES OU MODIFIES
# ============================================================

@pytest.mark.parametrize("modification", [
    None,
    [],
    {},
    {"quantite": True},
    {"quantite": 3.0},
    {"quantite": 4},
    {"offre_id": "FORM-CYBER"},
    {"prix_unitaire_tnd": "1"},
    {"montant_total_tnd": "1"},
    {"devise": "EUR"},
    {"champ_supplementaire": True}
])
def test_instantane_invalide(
    devis,
    modification
):

    if isinstance(modification, dict) and modification:

        instantane = {
            **devis,
            **modification
        }

    else:

        instantane = modification

    assert instantane_valide(
        instantane,
        "FORM-IA-PRO",
        3
    ) is False


def test_champ_manquant(devis):

    del devis["montant_total_tnd"]

    assert instantane_valide(
        devis,
        "FORM-IA-PRO",
        3
    ) is False


# ============================================================
# 6. COMMANDE ACTUELLE INCOHERENTE
# ============================================================

@pytest.mark.parametrize(
    "offre_id, quantite",
    [
        ("FORM-CYBER", 3),
        ("FORM-IA-PRO", 4),
        ("FORM-IA-PRO", True)
    ]
)
def test_commande_incoherente(
    devis,
    offre_id,
    quantite
):

    assert instantane_valide(
        devis,
        offre_id,
        quantite
    ) is False


# ============================================================
# 7. CREATION DU CONSENTEMENT
# ============================================================

def test_creation_consentement(devis):

    commande = creer_commande_confirmee(
        devis,
        "FORM-IA-PRO",
        3,
        "Je confirme la commande"
    )

    assert commande is not None
    assert commande == devis

    # Les deux objets doivent être indépendants.

    assert commande is not devis

    devis["montant_total_tnd"] = "1"

    assert commande["montant_total_tnd"] == "8670.0"


# ============================================================
# 8. CONSENTEMENTS REFUSES
# ============================================================

@pytest.mark.parametrize("message, modifier_devis", [
    ("OK", False),
    ("Je confirme la commande", True)
])
def test_creation_consentement_refusee(
    devis,
    message,
    modifier_devis
):

    if modifier_devis:

        devis["montant_total_tnd"] = "1"

    resultat = creer_commande_confirmee(
        devis,
        "FORM-IA-PRO",
        3,
        message
    )

    assert resultat is None


# ============================================================
# 9. APPROBATION HUMAINE CONFORME
# ============================================================

def test_approbation_conforme(devis):

    approbation = {
        "approuve": True,
        "commande": devis.copy()
    }

    assert approbation_correspond(
        approbation,
        devis,
        "FORM-IA-PRO",
        3
    ) is True


# ============================================================
# 10. APPROBATIONS HUMAINES INVALIDES
# ============================================================

@pytest.mark.parametrize("cas", [
    "absente",
    "booleen",
    "vide",
    "refusee",
    "entier",
    "sans_commande",
    "montant_modifie",
    "quantite_modifiee"
])
def test_approbation_invalide(devis, cas):

    approbation = {
        "approuve": True,
        "commande": devis.copy()
    }

    if cas == "absente":

        approbation = None

    elif cas == "booleen":

        approbation = True

    elif cas == "vide":

        approbation = {}

    elif cas == "refusee":

        approbation["approuve"] = False

    elif cas == "entier":

        approbation["approuve"] = 1

    elif cas == "sans_commande":

        del approbation["commande"]

    elif cas == "montant_modifie":

        approbation["commande"][
            "montant_total_tnd"
        ] = "1"

    elif cas == "quantite_modifiee":

        approbation["commande"][
            "quantite"
        ] = 4

    assert approbation_correspond(
        approbation,
        devis,
        "FORM-IA-PRO",
        3
    ) is False


# ============================================================
# 11. PROTECTION CONTRE UNE DOUBLE MODIFICATION
# ============================================================

def test_deux_instantanes_modifies(devis):

    commande_confirmee = devis.copy()

    commande_confirmee[
        "montant_total_tnd"
    ] = "1"

    approbation = {
        "approuve": True,
        "commande": commande_confirmee.copy()
    }

    # Les deux instantanés sont identiques,
    # mais incompatibles avec le catalogue officiel.

    assert approbation_correspond(
        approbation,
        commande_confirmee,
        "FORM-IA-PRO",
        3
    ) is False
