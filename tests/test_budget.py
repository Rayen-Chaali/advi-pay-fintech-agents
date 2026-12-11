from decimal import Decimal

import pytest

from budget import filter_by_budget, fits_budget, parse_budget


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Mon budget est limité à 1000 TND", "1000"),
        ("Mon budget est de 3 000 TND", "3000"),
        ("Budget maximum : 3500 TND", "3500"),
        ("Mon budget est de 2500,500 TND", "2500.500"),
        ("Budget : 0 TND", "0"),
        ("Budget : 3000 DT", "3000"),
        ("Budget : 3000 dinars", "3000"),
        ("BUDGET : 5000 TND", "5000"),
        ("Budget : 2 500 000 TND", "2500000"),
    ],
)
def test_extraction_budget(message, expected):
    result = parse_budget(message)
    assert isinstance(result, Decimal)
    assert result == Decimal(expected)


@pytest.mark.parametrize(
    "message",
    [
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
    ],
)
def test_budget_invalid(message):
    assert parse_budget(message) is None


@pytest.mark.parametrize(
    "budget, expected_count",
    [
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
    ],
)
def test_filtering_budget(budget, expected_count):
    offers = filter_by_budget(Decimal(budget))
    assert len(offers) == expected_count
    for offer in offers.values():
        price = Decimal(str(offer["price"]))
        assert price <= Decimal(budget)


@pytest.mark.parametrize(
    "budget",
    [None, "3000", 3000, 3000.0, Decimal("-1000"), Decimal("NaN"), Decimal("Infinity")],
)
def test_filtering_budget_invalid(budget):
    assert filter_by_budget(budget) == {}


@pytest.mark.parametrize(
    "offer_id, budget, expected",
    [
        ("FORM-IA-PRO", "3000", True),
        ("FORM-IA-PRO", "2890", True),
        ("FORM-IA-PRO", "2889.999", False),
        ("FORM-CYBER", "3000", False),
        ("FORM-CYBER", "3200", True),
        ("FORM-LLM", "2500", True),
        ("FORM-FABRICATED", "5000", False),
        (None, "5000", False),
        ([], "5000", False),
        ({}, "5000", False),
    ],
)
def test_offer_respects_budget(offer_id, budget, expected):
    result = fits_budget(offer_id, Decimal(budget))
    assert result is expected


def test_catalog_is_unchanged():
    offers = filter_by_budget(Decimal("3500"))
    offers["FORM-IA-PRO"]["price"] = 1
    new_offers = filter_by_budget(Decimal("3500"))
    assert new_offers["FORM-IA-PRO"]["price"] == 2890.0
