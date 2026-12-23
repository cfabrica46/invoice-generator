import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.errors import InvoiceError
from invoice_generator.numbering import NumberReference, format_invoice_id, invoice_number

REFERENCE = NumberReference(BillingPeriod(2026, 9), 23)


@pytest.mark.parametrize(
    "period, expected",
    [
        (BillingPeriod(2026, 3), 17),
        (BillingPeriod(2026, 8), 22),
        (BillingPeriod(2026, 9), 23),
        (BillingPeriod(2026, 10), 24),
        (BillingPeriod(2026, 11), 25),
        (BillingPeriod(2026, 12), 26),
        (BillingPeriod(2027, 1), 27),
        (BillingPeriod(2027, 12), 38),
    ],
)
def test_number_from_reference(period, expected):
    assert invoice_number(REFERENCE, period) == expected


def test_number_goes_past_99_without_padding():
    assert invoice_number(REFERENCE, BillingPeriod(2033, 2)) == 100
    assert format_invoice_id("TEST", 100) == "TEST-100"
    assert format_invoice_id("TEST", 7) == "TEST-7"


def test_number_below_one_is_rejected():
    with pytest.raises(InvoiceError, match="--invoice-number"):
        invoice_number(REFERENCE, BillingPeriod(2023, 1))
