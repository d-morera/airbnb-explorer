"""Number formatting for the Spanish interface."""

from decimal import Decimal, ROUND_HALF_UP, localcontext

from bson import Decimal128

from app.bson_types import decimal_text


def number_es(value, digits=2, missing="Sin dato"):
    """Format to at most the given fraction digits without changing the source value."""
    if isinstance(value, Decimal128):
        value = value.to_decimal()
    elif type(value) in (int, float):
        value = Decimal(str(value))
    if not isinstance(value, Decimal) or not value.is_finite():
        return missing
    with localcontext(rounding=ROUND_HALF_UP):
        whole, _, fraction = format(value, f",.{digits}f").partition(".")
    fraction = fraction.rstrip("0")
    whole = whole.replace(",", ".")
    if whole == "-0" and not fraction:
        return "0"
    return whole + ("," + fraction if fraction else "")


def exact_amount(value):
    """Expose the exact finite BSON text on demand."""
    try:
        return decimal_text(value)
    except ValueError:
        return None
