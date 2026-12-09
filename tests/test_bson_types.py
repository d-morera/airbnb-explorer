from decimal import Decimal

import pytest
from bson import Decimal128

from app.bson_types import decimal_text


@pytest.mark.parametrize(("value", "expected"), [
    (Decimal128("9.00"), "9.00"),
    (Decimal128("123456789012345678901234.567890"), "123456789012345678901234.567890"),
    (Decimal("1E-6176"), "1E-6176"),
])
def test_decimal_text_preserves_precision(value, expected):
    assert decimal_text(value) == expected
    assert Decimal(expected) == (value.to_decimal() if isinstance(value, Decimal128) else value)


@pytest.mark.parametrize("invalid", [9.5, None, Decimal("Infinity"), Decimal128("NaN")])
def test_decimal_text_rejects_non_decimal_or_non_finite(invalid):
    with pytest.raises(ValueError):
        decimal_text(invalid)
