"""Serialization of BSON values used by later query and presentation layers."""

from decimal import Decimal

from bson import Decimal128


def decimal_text(value: Decimal128 | Decimal) -> str:
    """Return exact decimal text, with exponent notation when applicable."""
    decimal = value.to_decimal() if isinstance(value, Decimal128) else value
    if not isinstance(decimal, Decimal) or not decimal.is_finite():
        raise ValueError("El importe debe ser un decimal finito.")
    return str(decimal)
