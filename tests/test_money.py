from decimal import Decimal

import pytest

from invoice_generator.errors import InvoiceError
from invoice_generator.money import format_amount, parse_amount


@pytest.mark.parametrize(
    "amount, text",
    [(125, "125"), (999, "999"), (1000, "1.000"), (1800, "1.800"), (1925, "1.925"), (1234567, "1.234.567")],
)
def test_format_amount_spanish(amount, text):
    assert format_amount(Decimal(amount)) == text


def test_format_rejects_cents():
    with pytest.raises(InvoiceError):
        format_amount(Decimal("10.50"))


def test_parse_accepts_int_and_digit_strings():
    assert parse_amount(1925) == Decimal(1925)
    assert parse_amount(" 125 ") == Decimal(125)


@pytest.mark.parametrize(
    "value", [0, "0", -5, "-5", "10.50", "1.925", "1,925", "abc", "", None, True, 1.5, "1e3"]
)
def test_parse_rejects_invalid(value):
    with pytest.raises(InvoiceError):
        parse_amount(value)
