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


@pytest.fixture
def receipt_pdf(tmp_path):
    import pymupdf

    def create(name="recibo.pdf", number="82", extra=""):
        path = tmp_path / name
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_text((300, 40), "RECIBO POR HONORARIOS ELECTRONICO")
            page.insert_text((400, 62), "-")
            page.insert_text((355, 61), "E001")
            page.insert_text((415, 61), number)
            page.insert_text((40, 100), "Recibí de:")
            page.insert_text((40, 130), "Identificado con SIN DOCUMENTO")
            page.insert_text((40, 160), "La suma de: MIL Y 25/100 DOLARES DE NORTE AMERICA")
            page.insert_text((40, 190), "Fecha de emisión 15 de Diciembre del 2026")
            page.insert_text((40, 220), "Total por Honorarios:")
            page.insert_text((180, 221), "1,000.25")
            page.insert_text((110, 102), "CLIENTE [A] DE PRUEBA")
            page.insert_text((40, 250), extra)
            pdf.save(path)
        return path

    return create
