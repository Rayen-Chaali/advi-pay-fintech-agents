import pytest

from consent import (
    confirm_order,
    explicit_group_confirmation,
    matches_approval,
    valid_snapshot,
)
from order import build_order


@pytest.fixture
def quote():
    return build_order("FORM-IA-PRO", 3)


@pytest.mark.parametrize(
    "message",
    [
        "Je confirme mon achat",
        "Je confirme la commande",
        "Je confirme cette commande",
        "Je valide la commande",
        "J'accepte cette commande",
        "JE CONFIRME LA COMMANDE",
        "Je confirme la commande.",
    ],
)
def test_confirmation_valid(message):
    assert explicit_group_confirmation(message) is True


@pytest.mark.parametrize(
    "message",
    [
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
        [],
    ],
)
def test_confirmation_invalid(message):
    assert explicit_group_confirmation(message) is False


def test_snapshot_valid(quote):
    assert valid_snapshot(quote, "FORM-IA-PRO", 3) is True


@pytest.mark.parametrize(
    "modification",
    [
        None,
        [],
        {},
        {"quantity": True},
        {"quantity": 3.0},
        {"quantity": 4},
        {"offer_id": "FORM-CYBER"},
        {"unit_price_tnd": "1"},
        {"total_tnd": "1"},
        {"currency": "EUR"},
        {"extra_field": True},
    ],
)
def test_snapshot_invalid(quote, modification):
    if isinstance(modification, dict) and modification:
        snapshot = {**quote, **modification}
    else:
        snapshot = modification
    assert valid_snapshot(snapshot, "FORM-IA-PRO", 3) is False


def test_field_missing(quote):
    del quote["total_tnd"]
    assert valid_snapshot(quote, "FORM-IA-PRO", 3) is False


@pytest.mark.parametrize(
    "offer_id, quantity", [("FORM-CYBER", 3), ("FORM-IA-PRO", 4), ("FORM-IA-PRO", True)]
)
def test_order_inconsistent(quote, offer_id, quantity):
    assert valid_snapshot(quote, offer_id, quantity) is False


def test_creation_consent(quote):
    order = confirm_order(quote, "FORM-IA-PRO", 3, "Je confirme la commande")
    assert order is not None
    assert order == quote
    assert order is not quote
    quote["total_tnd"] = "1"
    assert order["total_tnd"] == "8670.0"


@pytest.mark.parametrize(
    "message, change_quote", [("OK", False), ("Je confirme la commande", True)]
)
def test_creation_consent_declined(quote, message, change_quote):
    if change_quote:
        quote["total_tnd"] = "1"
    result = confirm_order(quote, "FORM-IA-PRO", 3, message)
    assert result is None


def test_approval_compliant(quote):
    approval = {"approved": True, "order": quote.copy()}
    assert matches_approval(approval, quote, "FORM-IA-PRO", 3) is True


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "boolean",
        "empty",
        "declined",
        "integer",
        "without_order",
        "modified_amount",
        "modified_quantity",
    ],
)
def test_approval_invalid(quote, case):
    approval = {"approved": True, "order": quote.copy()}
    if case == "missing":
        approval = None
    elif case == "boolean":
        approval = True
    elif case == "empty":
        approval = {}
    elif case == "declined":
        approval["approved"] = False
    elif case == "integer":
        approval["approved"] = 1
    elif case == "without_order":
        del approval["order"]
    elif case == "modified_amount":
        approval["order"]["total_tnd"] = "1"
    elif case == "modified_quantity":
        approval["order"]["quantity"] = 4
    assert matches_approval(approval, quote, "FORM-IA-PRO", 3) is False


def test_two_instantanes_modified(quote):
    confirmed_order = quote.copy()
    confirmed_order["total_tnd"] = "1"
    approval = {"approved": True, "order": confirmed_order.copy()}
    assert matches_approval(approval, confirmed_order, "FORM-IA-PRO", 3) is False
