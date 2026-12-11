
# tests/test_budget.py

import pytest

from decimal import Decimal

from budget import (
    extraire_budget,
    filtrer_offres_par_budget,
    offre_respecte_budget
)


# ============================================================
# 1. EXTRACTION DES BUDGETS VALIDES
# ============================================================

@pytest.mark.parametrize("message, attendu", [
    ("Mon budget est limité à 1000 TND", "1000"),
    ("Mon budget est de 3 000 TND", "3000"),
    ("Budget maximum : 3500 TND", "3500"),
    ("Mon budget est de 2500,500 TND", "2500.500"),
    ("Budget : 0 TND", "0"),
    ("Budget : 3000 DT", "3000"),
    ("Budget : 3000 dinars", "3000"),
    ("BUDGET : 5000 TND", "5000"),
    ("Budget : 2 500 000 TND", "2500000"),
])
def test_extraction_budget(message, attendu):

    resultat = extraire_budget(message)

    assert isinstance(resultat, Decimal)
    assert resultat == Decimal(attendu)


# ============================================================
# 2. REJET DES BUDGETS INVALIDES OU AMBIGUS
# ============================================================

@pytest.mark.parametrize("message", [
    "Bonjour",
    "Budget : -1000 TND",
    "Budget : 1000 EUR",
    "Budget : 3000 USD",
    "Budget : 3000",
    "Mon budget est entre 1000 et 3000 TND",
    "Budget : abc TND",
    "Budget : 2500,1234 TND",
    "Budget : 1000000000 TND",
    "Mon budget n'est pas de 3000 TND",
])
def test_budget_invalide(message):

    assert extraire_budget(message) is None


# ============================================================
# 3. FILTRAGE DU CATALOGUE
# ============================================================

@pytest.mark.parametrize("budget, nombre_attendu", [
    ("0", 0),
    ("1000", 0),
    ("2499.999", 0),
    ("2500", 1),
    ("2500.500", 1),
    ("2890", 2),
    ("2950", 3),
    ("3000", 3),
    ("3100", 4),
    ("3200", 5),
    ("3500", 5),
])
def test_filtrage_budget(budget, nombre_attendu):

    offres = filtrer_offres_par_budget(
        Decimal(budget)
    )

    assert len(offres) == nombre_attendu

    # Chaque offre doit respecter le plafond.

    for offre in offres.values():

        prix = Decimal(str(offre["prix"]))

        assert prix <= Decimal(budget)


# ============================================================
# 4. PROTECTION CONTRE LES VALEURS MALFORMEES
# ============================================================

@pytest.mark.parametrize("budget", [
    None,
    "3000",
    3000,
    3000.0,
    Decimal("-1000"),
    Decimal("NaN"),
    Decimal("Infinity"),
])
def test_filtrage_budget_invalide(budget):

    assert filtrer_offres_par_budget(budget) == {}


# ============================================================
# 5. VERIFICATION D'UNE OFFRE PRECISE
# ============================================================

@pytest.mark.parametrize(
    "offre_id, budget, attendu",
    [
        ("FORM-IA-PRO", "3000", True),
        ("FORM-IA-PRO", "2890", True),
        ("FORM-IA-PRO", "2889.999", False),
        ("FORM-CYBER", "3000", False),
        ("FORM-CYBER", "3200", True),
        ("FORM-LLM", "2500", True),
        ("FORM-INVENTEE", "5000", False),
        (None, "5000", False),
        ([], "5000", False),
        ({}, "5000", False),
    ]
)
def test_offre_respecte_budget(
    offre_id, budget, attendu
):

    resultat = offre_respecte_budget(
        offre_id,
        Decimal(budget)
    )

    assert resultat is attendu


# ============================================================
# 6. PROTECTION DU CATALOGUE ORIGINAL
# ============================================================

def test_catalogue_non_modifie():

    offres = filtrer_offres_par_budget(
        Decimal("3500")
    )

    # Modification volontaire du résultat local.

    offres["FORM-IA-PRO"]["prix"] = 1

    nouvelles_offres = filtrer_offres_par_budget(
        Decimal("3500")
    )

    # Le catalogue original doit rester intact.

    assert nouvelles_offres[
        "FORM-IA-PRO"
    ]["prix"] == 2890.0
