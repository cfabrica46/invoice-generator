from datetime import date

import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.errors import InvoiceError


@pytest.mark.parametrize(
    "year, month, last_day",
    [
        (2026, 1, 31), (2026, 2, 28), (2028, 2, 29), (2100, 2, 28), (2000, 2, 29),
        (2026, 4, 30), (2026, 9, 30), (2026, 10, 31), (2026, 11, 30), (2026, 12, 31),
    ],
)
def test_period_start_and_end(year, month, last_day):
    period = BillingPeriod(year, month)
    assert period.start == date(year, month, 1)
    assert period.end == date(year, month, last_day)


def test_range_text_matches_invoice_format():
    assert BillingPeriod(2026, 11).range_text() == "01-11-2026 / 30-11-2026"
    assert BillingPeriod(2026, 2).range_text() == "01-02-2026 / 28-02-2026"


def test_known_reference_ranges_are_valid_dates():
    # The historical PDFs had typos such as "31-02-2025" and "30-08-2026" for September.
    assert BillingPeriod(2026, 9).range_text() == "01-09-2026 / 30-09-2026"
    assert BillingPeriod(2026, 3).range_text() == "01-03-2026 / 31-03-2026"


def test_month_names_in_spanish():
    assert BillingPeriod(2026, 9).month_name == "Septiembre"
    assert BillingPeriod(2026, 11).month_name == "Noviembre"
    assert BillingPeriod(2026, 1).month_name == "Enero"


def test_parse_and_str_roundtrip():
    assert BillingPeriod.parse("2026-11") == BillingPeriod(2026, 11)
    assert str(BillingPeriod(2026, 3)) == "2026-03"


@pytest.mark.parametrize("text", ["2026-13", "2026-00", "2026-1", "11-2026", "", "2026/11", None])
def test_parse_rejects_invalid(text):
    with pytest.raises(InvoiceError):
        BillingPeriod.parse(text)


def test_from_date_and_ordering():
    assert BillingPeriod.from_date(date(2026, 11, 30)) == BillingPeriod(2026, 11)
    assert BillingPeriod(2026, 12) < BillingPeriod(2027, 1)


def test_constructor_rejects_invalid_month():
    with pytest.raises(InvoiceError):
        BillingPeriod(2026, 13)
