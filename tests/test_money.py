from decimal import Decimal, localcontext

import pytest

from money import (
    MAX_MILLIMES,
    format_millimes,
    format_tnd,
    millimes_to_tnd,
    tnd_to_millimes,
    valid_millimes,
    validate_tnd,
)


@pytest.mark.parametrize(
    "amount, expected",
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
        (Decimal("-0.000"), 0),
    ],
)
def test_conversion_tnd_millimes(amount, expected):
    result = tnd_to_millimes(amount)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    "amount",
    [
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
        "1,250",
    ],
)
def test_amount_tnd_invalid(amount):
    with pytest.raises(ValueError):
        tnd_to_millimes(amount)


@pytest.mark.parametrize(
    "millimes, expected",
    [
        (0, Decimal("0.000")),
        (1, Decimal("0.001")),
        (1250, Decimal("1.250")),
        (2890000, Decimal("2890.000")),
        (8670000, Decimal("8670.000")),
        (MAX_MILLIMES, Decimal("1000000000000.000")),
    ],
)
def test_conversion_millimes_tnd(millimes, expected):
    result = millimes_to_tnd(millimes)
    assert result == expected
    assert isinstance(result, Decimal)
    assert result.as_tuple().exponent == -3
    assert valid_millimes(millimes) is True


@pytest.mark.parametrize(
    "millimes", [True, False, None, -1, 1.0, "1000", Decimal("1"), MAX_MILLIMES + 1, []]
)
def test_millimes_invalid(millimes):
    assert valid_millimes(millimes) is False
    with pytest.raises(ValueError):
        millimes_to_tnd(millimes)
    with pytest.raises(ValueError):
        format_millimes(millimes)


@pytest.mark.parametrize("millimes", [0, 1, 1001, 8670000, MAX_MILLIMES])
def test_conversion_round_trip(millimes):
    amount = millimes_to_tnd(millimes)
    result = tnd_to_millimes(amount)
    assert result == millimes


@pytest.mark.parametrize(
    "millimes, expected",
    [
        (0, "0.000 TND"),
        (1, "0.001 TND"),
        (2890000, "2,890.000 TND"),
        (8670125, "8,670.125 TND"),
    ],
)
def test_formatting_monetary(millimes, expected):
    assert format_millimes(millimes) == expected
    assert format_tnd(millimes_to_tnd(millimes)) == expected


def test_context_decimal_independent():
    with localcontext() as context:
        context.prec = 3
        amount = validate_tnd("8670.125")
        millimes = tnd_to_millimes(amount)
        assert millimes == 8670125
        assert millimes_to_tnd(millimes) == Decimal("8670.125")
