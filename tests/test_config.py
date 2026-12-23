from decimal import Decimal
from pathlib import Path

import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.config import load_config, parse_config
from invoice_generator.errors import InvoiceError
from invoice_generator.rates import rate_for

EXAMPLE = Path(__file__).parent.parent / "config.example.toml"


def valid_data():
    return {
        "issuer": {"name": "Test", "address": "Calle 1"},
        "invoice": {"prefix": "TEST", "reference": {"period": "2026-09", "number": 23}},
        "rates": [{"effective_from": "2026-04", "amount": 1800}],
        "paths": {"template": "t.pdf", "output_dir": "output", "output_label": "Test"},
    }


def test_example_config_loads_with_expected_rates():
    config = load_config(EXAMPLE)
    assert config.invoice_prefix == "TEST"
    assert config.number_reference.number == 23
    assert rate_for(config.rates, BillingPeriod(2026, 10)) == Decimal(1800)
    assert rate_for(config.rates, BillingPeriod(2026, 11)) == Decimal(1925)
    assert config.output_dir == EXAMPLE.parent / "output"


def test_output_dir_placeholder_is_rejected():
    data = valid_data()
    data["paths"]["output_dir"] = "output/{year}"
    with pytest.raises(InvoiceError, match="plain directory"):
        parse_config(data)


def test_missing_file_is_a_clear_error(tmp_path):
    with pytest.raises(InvoiceError, match="not found"):
        load_config(tmp_path / "nope.toml")


def test_invalid_toml_is_a_clear_error(tmp_path):
    bad = tmp_path / "config.toml"
    bad.write_text("not = [valid")
    with pytest.raises(InvoiceError, match="Invalid configuration"):
        load_config(bad)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("issuer"),
        lambda d: d["invoice"].pop("prefix"),
        lambda d: d["invoice"]["reference"].update(number=0),
        lambda d: d["invoice"]["reference"].update(period="2026-13"),
        lambda d: d.pop("rates"),
        lambda d: d.update(rates=[]),
        lambda d: d["rates"].append({"effective_from": "2026-04", "amount": 1}),
        lambda d: d["rates"][0].update(amount=-1),
        lambda d: d["rates"][0].update(amount="25.5"),
        lambda d: d["paths"].pop("output_label"),
    ],
)
def test_invalid_config_rejected(mutate):
    data = valid_data()
    mutate(data)
    with pytest.raises(InvoiceError):
        parse_config(data)


def test_valid_data_parses():
    assert parse_config(valid_data()).rates[0].amount == Decimal(1800)
