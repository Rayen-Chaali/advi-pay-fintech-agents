from decimal import Context, Decimal, InvalidOperation, localcontext

CURRENCY = "TND"
MILLIMES_PER_TND = 1000
MONEY_PRECISION = Decimal("0.001")
MAX_MILLIMES = 10**15
MAX_TND = Decimal("1000000000000")


def validate_tnd(value):
    if type(value) not in (int, float, str, Decimal):
        raise ValueError("Invalid amount type.")
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValueError("Amount must be finite.")
        if amount < 0:
            raise ValueError("Amount cannot be negative.")
        if amount > MAX_TND:
            raise ValueError("Amount exceeds the limit.")
        with localcontext(Context(prec=32)):
            quantized = amount.quantize(MONEY_PRECISION)
        if quantized != amount:
            raise ValueError("Amount must be exact to the millime.")
        return quantized
    except (InvalidOperation, TypeError) as error:
        raise ValueError("Invalid amount.") from error


def tnd_to_millimes(value):
    amount = validate_tnd(value)
    with localcontext(Context(prec=32)):
        millimes = int(amount * MILLIMES_PER_TND)
    return millimes


def valid_millimes(value):
    return type(value) is int and 0 <= value <= MAX_MILLIMES


def millimes_to_tnd(millimes):
    if not valid_millimes(millimes):
        raise ValueError("Invalid millime count.")
    integer_part = millimes // MILLIMES_PER_TND
    fraction = millimes % MILLIMES_PER_TND
    return Decimal(f"{integer_part}.{fraction:03d}")


def format_millimes(millimes):
    if not valid_millimes(millimes):
        raise ValueError("Invalid millime count.")
    integer_part = millimes // MILLIMES_PER_TND
    fraction = millimes % MILLIMES_PER_TND
    formatted_integer = f"{integer_part:,}"
    return f"{formatted_integer}.{fraction:03d} TND"


def format_tnd(value):
    return format_millimes(tnd_to_millimes(value))
