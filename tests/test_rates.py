from decimal import Decimal

import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.errors import InvoiceError
from invoice_generator.rates import ServiceRate, rate_for, validate_rates

P = BillingPeriod


@pytest.mark.parametrize(
    "period, expected",
    [
        (P(2026, 4), 1800), (P(2026, 8), 1800), (P(2026, 9), 1800), (P(2026, 10), 1800),
        (P(2026, 11), 1925), (P(2026, 12), 1925), (P(2027, 6), 1925),
    ],
)
def test_default_amount_by_period(config, period, expected):
    assert rate_for(config.rates, period) == Decimal(expected)


def test_period_before_first_rate_is_rejected(config):
    with pytest.raises(InvoiceError, match="No service rate"):
        rate_for(config.rates, P(2026, 3))


def test_rates_are_sorted_regardless_of_input_order():
    rates = validate_rates(
        [ServiceRate(P(2026, 11), Decimal(1925)), ServiceRate(P(2026, 4), Decimal(1800))]
    )
    assert rate_for(rates, P(2026, 10)) == Decimal(1800)
    assert rate_for(rates, P(2026, 11)) == Decimal(1925)


def test_three_rates_each_apply_in_their_window():
    rates = validate_rates(
        [ServiceRate(P(2026, 4), Decimal(1800)), ServiceRate(P(2026, 11), Decimal(1925)),
         ServiceRate(P(2027, 7), Decimal(2800))]
    )
    assert [rate_for(rates, P(2027, m)) for m in (1, 6, 7, 12)] == [Decimal(n) for n in (1925, 1925, 2800, 2800)]


def test_empty_and_duplicate_rates_rejected():
    with pytest.raises(InvoiceError):
        validate_rates([])
    with pytest.raises(InvoiceError, match="Duplicate"):
        validate_rates([ServiceRate(P(2026, 3), Decimal(1)), ServiceRate(P(2026, 3), Decimal(2))])
