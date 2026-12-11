
# tests/test_quantity.py

import pytest

from decimal import Decimal
from database import CATALOGUE_FICTIF

from quantity import (
    quantite_valide,
    extraire_quantite,
    calculer_montant_total,
    filtrer_offres_par_budget_total,
    offre_respecte_budget_total
)


# ============================================================
# 1. QUANTITES VALIDES
# ============================================================

@pytest.mark.parametrize("quantite", [
    1, 2, 3, 10, 50, 100
])
def test_quantite_valide(quantite):

    assert quantite_valide(quantite) is True


# ============================================================
# 2. QUANTITES INVALIDES
# ============================================================

@pytest.mark.parametrize("quantite", [
    0,
    -1,
    -100,
    101,
    1000,
    2.5,
    3.0,
    "3",
    None,
    True,
    False,
    [],
    {}
])
def test_quantite_invalide(quantite):

    assert quantite_valide(quantite) is False


# ============================================================
# 3. EXTRACTION DES QUANTITES
# ============================================================

@pytest.mark.parametrize("message, attendu", [
    ("Quantité : 3", 3),
    ("Quantite : 10", 10),
    ("Pour 5 personnes", 5),
    ("3 participants", 3),
    ("4 inscriptions", 4),
    ("Je souhaite 10 inscriptions", 10),
    ("Nous sommes 4", 4),
    ("Pour une équipe de 6 personnes", 6),
    ("QUANTITÉ : 100", 100),
    ("1 personne", 1)
])
def test_extraction_quantite(message, attendu):

    assert extraire_quantite(message) == attendu


# ============================================================
# 4. REJET DES FORMULATIONS INVALIDES
# ============================================================

@pytest.mark.parametrize("message", [
    "Quantité : 0",
    "Quantité : -3",
    "Quantité : 101",
    "Quantité : 2.5",
    "Quantité : 3,5",
    "Quantité : abc",
    "Bonjour",
    "Entre 3 et 5 personnes",
    "Je ne veux pas 3 inscriptions",
    "Budget : 3000 TND"
])
def test_extraction_invalide(message):

    assert extraire_quantite(message) is None


# ============================================================
# 5. CALCUL DES MONTANTS TOTAUX
# ============================================================

@pytest.mark.parametrize(
    "offre_id, quantite, attendu",
    [
        ("FORM-IA-PRO", 1, "2890"),
        ("FORM-IA-PRO", 3, "8670"),
        ("FORM-CYBER", 2, "6400"),
        ("FORM-ML", 5, "14750"),
        ("FORM-DL", 4, "12400"),
        ("FORM-LLM", 10, "25000"),
        ("FORM-LLM", 100, "250000")
    ]
)
def test_montant_total(
    offre_id, quantite, attendu
):

    resultat = calculer_montant_total(
        offre_id,
        quantite
    )

    assert isinstance(resultat, Decimal)
    assert resultat == Decimal(attendu)


# ============================================================
# 6. CALCUL AVEC UNE QUANTITE INVALIDE
# ============================================================

@pytest.mark.parametrize("quantite", [
    0, -1, 101, 2.5, True, None, "3"
])
def test_calcul_quantite_invalide(quantite):

    with pytest.raises(ValueError):

        calculer_montant_total(
            "FORM-IA-PRO",
            quantite
        )


# ============================================================
# 7. CALCUL AVEC UNE OFFRE INVALIDE
# ============================================================

@pytest.mark.parametrize("offre_id", [
    "FORM-INVENTEE",
    "",
    None,
    [],
    {},
    123
])
def test_calcul_offre_invalide(offre_id):

    with pytest.raises(ValueError):

        calculer_montant_total(offre_id, 3)


# ============================================================
# 8. FILTRAGE SELON LE BUDGET TOTAL
# ============================================================

@pytest.mark.parametrize(
    "budget, quantite, nombre_attendu",
    [
        ("1000", 1, 0),
        ("3000", 1, 3),
        ("3500", 1, 5),
        ("5000", 2, 1),
        ("7499.999", 3, 0),
        ("7500", 3, 1),
        ("8670", 3, 2),
        ("9000", 3, 3),
        ("9600", 3, 5),
        ("0", 1, 0)
    ]
)
def test_filtrage_budget_total(
    budget,
    quantite,
    nombre_attendu
):

    offres = filtrer_offres_par_budget_total(
        Decimal(budget),
        quantite
    )

    assert len(offres) == nombre_attendu

    for offre in offres.values():

        assert offre["quantite"] == quantite

        assert offre["montant_total"] <= Decimal(
            budget
        )


# ============================================================
# 9. BUDGETS MALFORMES
# ============================================================

@pytest.mark.parametrize("budget", [
    None,
    "9000",
    9000,
    Decimal("-1000"),
    Decimal("NaN"),
    Decimal("Infinity")
])
def test_budget_invalide(budget):

    assert filtrer_offres_par_budget_total(
        budget,
        3
    ) == {}


# ============================================================
# 10. VERIFICATION DU BUDGET D'UNE COMMANDE
# ============================================================

@pytest.mark.parametrize(
    "offre_id, quantite, budget, attendu",
    [
        ("FORM-IA-PRO", 3, "9000", True),
        ("FORM-IA-PRO", 3, "8670", True),
        ("FORM-IA-PRO", 3, "8669.999", False),
        ("FORM-CYBER", 3, "9000", False),
        ("FORM-LLM", 2, "5000", True),
        ("FORM-INVENTEE", 1, "9000", False),
        ("FORM-IA-PRO", 0, "9000", False),
        (None, 3, "9000", False)
    ]
)
def test_offre_respecte_budget_total(
    offre_id,
    quantite,
    budget,
    attendu
):

    resultat = offre_respecte_budget_total(
        offre_id,
        quantite,
        Decimal(budget)
    )

    assert resultat is attendu


# ============================================================
# 11. INTEGRITE DU CATALOGUE
# ============================================================

def test_catalogue_non_modifie():

    offres = filtrer_offres_par_budget_total(
        Decimal("10000"),
        3
    )

    offres["FORM-IA-PRO"]["prix"] = 1

    assert CATALOGUE_FICTIF[
        "FORM-IA-PRO"
    ]["prix"] == 2890.0

    assert calculer_montant_total(
        "FORM-IA-PRO",
        3
    ) == Decimal("8670")
