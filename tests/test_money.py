
# tests/test_money.py

import pytest

from decimal import Decimal, localcontext

from money import (
    MAX_MILLIMES,
    valider_montant_tnd,
    tnd_vers_millimes,
    millimes_vers_tnd,
    millimes_valides,
    formater_millimes,
    formater_tnd
)


# ============================================================
# 1. CONVERSIONS TND VERS MILLIMES
# ============================================================

@pytest.mark.parametrize(
    "montant, attendu",
    [
        (0, 0),
        (1, 1000),
        (2890, 2890000),
        (0.001, 1),
        (1.25, 1250),
        ("0.002", 2),
        ("8670.000", 8670000),
        (" 15000.000 ", 15000000),
        (Decimal("2.345"), 2345),
        (Decimal("1.0000"), 1000),
        ("1000000000000", MAX_MILLIMES),
        (Decimal("-0.000"), 0)
    ]
)
def test_conversion_tnd_millimes(
    montant,
    attendu
):

    resultat = tnd_vers_millimes(montant)

    assert resultat == attendu
    assert type(resultat) is int


# ============================================================
# 2. MONTANTS TND INVALIDES
# ============================================================

@pytest.mark.parametrize("montant", [
    None,
    True,
    False,
    [],
    {},
    -1,
    "-0.001",
    "abc",
    "",
    "NaN",
    float("inf"),
    Decimal("-Infinity"),
    "0.0001",
    "1000000000000.001",
    0.1 + 0.2,
    "1,250"
])
def test_montant_tnd_invalide(montant):

    with pytest.raises(ValueError):

        tnd_vers_millimes(montant)


# ============================================================
# 3. CONVERSIONS MILLIMES VERS TND
# ============================================================

@pytest.mark.parametrize(
    "millimes, attendu",
    [
        (0, Decimal("0.000")),
        (1, Decimal("0.001")),
        (1250, Decimal("1.250")),
        (2890000, Decimal("2890.000")),
        (8670000, Decimal("8670.000")),
        (
            MAX_MILLIMES,
            Decimal("1000000000000.000")
        )
    ]
)
def test_conversion_millimes_tnd(
    millimes,
    attendu
):

    resultat = millimes_vers_tnd(millimes)

    assert resultat == attendu

    assert isinstance(
        resultat,
        Decimal
    )

    assert resultat.as_tuple().exponent == -3

    assert millimes_valides(millimes) is True


# ============================================================
# 4. MILLIMES INVALIDES
# ============================================================

@pytest.mark.parametrize("millimes", [
    True,
    False,
    None,
    -1,
    1.0,
    "1000",
    Decimal("1"),
    MAX_MILLIMES + 1,
    []
])
def test_millimes_invalides(millimes):

    assert millimes_valides(millimes) is False

    with pytest.raises(ValueError):

        millimes_vers_tnd(millimes)

    with pytest.raises(ValueError):

        formater_millimes(millimes)


# ============================================================
# 5. CONVERSIONS ALLER-RETOUR
# ============================================================

@pytest.mark.parametrize("millimes", [
    0,
    1,
    1001,
    8670000,
    MAX_MILLIMES
])
def test_conversion_aller_retour(millimes):

    montant = millimes_vers_tnd(
        millimes
    )

    resultat = tnd_vers_millimes(
        montant
    )

    assert resultat == millimes


# ============================================================
# 6. FORMATAGE MONETAIRE
# ============================================================

@pytest.mark.parametrize(
    "millimes, attendu",
    [
        (0, "0,000 TND"),
        (1, "0,001 TND"),
        (2890000, "2 890,000 TND"),
        (8670125, "8 670,125 TND")
    ]
)
def test_formatage_monetaire(
    millimes,
    attendu
):

    assert (
        formater_millimes(millimes)
        == attendu
    )

    assert (
        formater_tnd(
            millimes_vers_tnd(millimes)
        )
        == attendu
    )


# ============================================================
# 7. INDEPENDANCE DU CONTEXTE DECIMAL
# ============================================================

def test_contexte_decimal_independant():

    with localcontext() as contexte:

        contexte.prec = 3

        montant = valider_montant_tnd(
            "8670.125"
        )

        millimes = tnd_vers_millimes(
            montant
        )

        assert millimes == 8670125

        assert millimes_vers_tnd(
            millimes
        ) == Decimal("8670.125")
