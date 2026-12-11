from decimal import Decimal

import pytest
from bson import Decimal128

from app.presentation import exact_amount, number_es


@pytest.mark.parametrize(("value", "digits", "expected"), [
    (Decimal128("100.9477848101265822784810126582278"), 2, "100,95"),
    (Decimal128("1234.125"), 2, "1.234,13"),
    (Decimal128("48842.00"), 2, "48.842"),
    (Decimal128("0"), 2, "0"),
    (Decimal("-0.001"), 2, "0"),
    (5555, 0, "5.555"),
    (90.915, 2, "90,92"),
    (None, 2, "Sin dato"),
])
def test_spanish_number_presentation(value, digits, expected):
    assert number_es(value, digits) == expected
    if isinstance(value, Decimal128):
        assert exact_amount(value) == str(value.to_decimal())
