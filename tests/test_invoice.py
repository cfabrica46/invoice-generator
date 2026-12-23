from datetime import date
from decimal import Decimal

import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.errors import InvoiceError
from invoice_generator.invoice import MAX_ITEMS, build_invoice, make_item

TODAY = date(2026, 11, 30)
NOV = BillingPeriod(2026, 11)
OCT = BillingPeriod(2026, 10)


def test_november_invoice_uses_new_rate(config):
    invoice = build_invoice(config, NOV, TODAY)
    assert invoice.invoice_id == "TEST-25"
    assert invoice.service_amount == Decimal(1925)
    assert invoice.total == Decimal(1925)
    assert invoice.service_description == "Servicios Profesionales (01-11-2026 / 30-11-2026)"
    assert invoice.issue_date == TODAY
    assert invoice.items == ()


def test_historical_october_invoice_keeps_old_rate(config):
    invoice = build_invoice(config, OCT, date(2026, 10, 28))
    assert invoice.invoice_id == "TEST-24"
    assert invoice.service_amount == Decimal(1800)
    assert invoice.total == Decimal(1800)
    assert invoice.service_description == "Servicios Profesionales (01-10-2026 / 31-10-2026)"


def test_amount_override_does_not_change_configured_rates(config):
    rates_before = config.rates
    invoice = build_invoice(config, NOV, TODAY, service_amount="3000")
    assert invoice.service_amount == Decimal(3000)
    assert invoice.total == Decimal(3000)
    assert config.rates == rates_before
    assert build_invoice(config, NOV, TODAY).service_amount == Decimal(1925)


def test_amount_override_allows_period_without_rate(config):
    invoice = build_invoice(config, BillingPeriod(2026, 1), TODAY, service_amount=2000)
    assert invoice.service_amount == Decimal(2000)


@pytest.mark.parametrize("bad", ["0", "-1", "10.5", "abc", ""])
def test_invalid_amount_override_rejected(config, bad):
    with pytest.raises(InvoiceError):
        build_invoice(config, NOV, TODAY, service_amount=bad)


def test_invoice_number_override(config):
    assert build_invoice(config, NOV, TODAY, invoice_number_override=50).invoice_id == "TEST-50"
    assert build_invoice(config, NOV, TODAY, invoice_number_override=100).invoice_id == "TEST-100"


@pytest.mark.parametrize("bad", [0, -3, True])
def test_invalid_invoice_number_override_rejected(config, bad):
    with pytest.raises(InvoiceError):
        build_invoice(config, NOV, TODAY, invoice_number_override=bad)


def test_total_includes_additional_items(config):
    items = (make_item("Bono Vacaciones", 125), make_item("Bono Desempeño", "1000"))
    invoice = build_invoice(config, NOV, TODAY, items=items)
    assert invoice.total == Decimal(1925 + 125 + 1000)


def test_override_and_items_combine(config):
    invoice = build_invoice(config, OCT, TODAY, service_amount=2000, items=(make_item("Bono", 125),))
    assert invoice.total == Decimal(2125)


def test_five_items_allowed_six_rejected(config):
    five = tuple(make_item(f"Item {i}", 10) for i in range(MAX_ITEMS))
    assert build_invoice(config, NOV, TODAY, items=five).total == Decimal(1925 + 50)
    with pytest.raises(InvoiceError, match="At most 5"):
        build_invoice(config, NOV, TODAY, items=five + (make_item("Item 6", 10),))


@pytest.mark.parametrize(
    "description, amount",
    [("", 10), ("   ", 10), ("x" * 61, 10), ("Bono", 0), ("Bono", -5), ("Bono", "1.5")],
)
def test_invalid_items_rejected(description, amount):
    with pytest.raises(InvoiceError):
        make_item(description, amount)


def test_invoice_is_calculated_with_decimal_exactly(config):
    invoice = build_invoice(config, NOV, TODAY, items=(make_item("A", 1),) * 3)
    assert isinstance(invoice.total, Decimal)
    assert invoice.total == Decimal(1928)
