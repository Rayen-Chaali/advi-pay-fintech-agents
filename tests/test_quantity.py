from decimal import Decimal

import pytest

from database import CATALOG
from quantity import (
    calculate_total,
    filter_by_total_budget,
    fits_total_budget,
    parse_quantity,
    valid_quantity,
)


@pytest.mark.parametrize("quantity", [1, 2, 3, 10, 50, 100])
def test_quantity_valid(quantity):
    assert valid_quantity(quantity) is True


@pytest.mark.parametrize(
    "quantity", [0, -1, -100, 101, 1000, 2.5, 3.0, "3", None, True, False, [], {}]
)
def test_quantity_invalid(quantity):
    assert valid_quantity(quantity) is False


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Quantity: 3", 3),
        ("Quantite : 10", 10),
        ("Pour 5 personnes", 5),
        ("3 participants", 3),
        ("4 inscriptions", 4),
        ("Je souhaite 10 inscriptions", 10),
        ("Nous sommes 4", 4),
        ("Pour une équipe de 6 personnes", 6),
        ("QUANTITÉ : 100", 100),
        ("1 personne", 1),
    ],
)
def test_extraction_quantity(message, expected):
    assert parse_quantity(message) == expected


@pytest.mark.parametrize(
    "message",
    [
        "Quantité : 0",
        "Quantité : -3",
        "Quantité : 101",
        "Quantité : 2.5",
        "Quantité : 3,5",
        "Quantité : abc",
        "Bonjour",
        "Entre 3 et 5 personnes",
        "Je ne veux pas 3 inscriptions",
        "Budget : 3000 TND",
    ],
)
def test_extraction_invalid(message):
    assert parse_quantity(message) is None


@pytest.mark.parametrize(
    "offer_id, quantity, expected",
    [
        ("FORM-IA-PRO", 1, "2890"),
        ("FORM-IA-PRO", 3, "8670"),
        ("FORM-CYBER", 2, "6400"),
        ("FORM-ML", 5, "14750"),
        ("FORM-DL", 4, "12400"),
        ("FORM-LLM", 10, "25000"),
        ("FORM-LLM", 100, "250000"),
    ],
)
def test_amount_total(offer_id, quantity, expected):
    result = calculate_total(offer_id, quantity)
    assert isinstance(result, Decimal)
    assert result == Decimal(expected)


@pytest.mark.parametrize("quantity", [0, -1, 101, 2.5, True, None, "3"])
def test_calculation_quantity_invalid(quantity):
    with pytest.raises(ValueError):
        calculate_total("FORM-IA-PRO", quantity)


@pytest.mark.parametrize("offer_id", ["FORM-FABRICATED", "", None, [], {}, 123])
def test_calculation_offer_invalid(offer_id):
    with pytest.raises(ValueError):
        calculate_total(offer_id, 3)


@pytest.mark.parametrize(
    "budget, quantity, expected_count",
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
        ("0", 1, 0),
    ],
)
def test_filtering_budget_total(budget, quantity, expected_count):
    offers = filter_by_total_budget(Decimal(budget), quantity)
    assert len(offers) == expected_count
    for offer in offers.values():
        assert offer["quantity"] == quantity
        assert offer["total_amount"] <= Decimal(budget)


@pytest.mark.parametrize(
    "budget",
    [None, "9000", 9000, Decimal("-1000"), Decimal("NaN"), Decimal("Infinity")],
)
def test_budget_invalid(budget):
    assert filter_by_total_budget(budget, 3) == {}


@pytest.mark.parametrize(
    "offer_id, quantity, budget, expected",
    [
        ("FORM-IA-PRO", 3, "9000", True),
        ("FORM-IA-PRO", 3, "8670", True),
        ("FORM-IA-PRO", 3, "8669.999", False),
        ("FORM-CYBER", 3, "9000", False),
        ("FORM-LLM", 2, "5000", True),
        ("FORM-FABRICATED", 1, "9000", False),
        ("FORM-IA-PRO", 0, "9000", False),
        (None, 3, "9000", False),
    ],
)
def test_offer_respects_budget_total(offer_id, quantity, budget, expected):
    result = fits_total_budget(offer_id, quantity, Decimal(budget))
    assert result is expected


def test_catalog_is_unchanged():
    offers = filter_by_total_budget(Decimal("10000"), 3)
    offers["FORM-IA-PRO"]["price"] = 1
    assert CATALOG["FORM-IA-PRO"]["price"] == 2890.0
    assert calculate_total("FORM-IA-PRO", 3) == Decimal("8670")
