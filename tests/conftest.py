from decimal import Decimal
from pathlib import Path

import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.config import Config
from invoice_generator.numbering import NumberReference
from invoice_generator.rates import ServiceRate


@pytest.fixture
def config() -> Config:
    return Config(
        issuer_name="Test Person",
        issuer_address="Calle Falsa 123",
        invoice_prefix="TEST",
        number_reference=NumberReference(BillingPeriod(2026, 9), 23),
        rates=(
            ServiceRate(BillingPeriod(2026, 4), Decimal(1800)),
            ServiceRate(BillingPeriod(2026, 11), Decimal(1925)),
        ),
        template_path=Path("templates/invoice_template.pdf"),
        output_dir=Path("output"),
        output_label="TestPerson",
    )


@pytest.fixture
def template(tmp_path) -> Path:
    from synthetic_template import build_template

    return build_template(tmp_path / "template.pdf")
