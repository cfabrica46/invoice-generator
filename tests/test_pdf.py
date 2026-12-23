import hashlib
import os
from datetime import date
from decimal import Decimal

import pymupdf
import pytest

from invoice_generator.billing import BillingPeriod
from invoice_generator.errors import InvoiceError
from invoice_generator.invoice import build_invoice, make_item
from invoice_generator.pdf import render_invoice

TODAY = date(2026, 11, 30)
NOV = BillingPeriod(2026, 11)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render(config, template, tmp_path, items=(), name="out.pdf", **kwargs):
    invoice = build_invoice(config, NOV, TODAY, items=items, **kwargs)
    target = tmp_path / name
    render_invoice(invoice, config, template, target)
    return invoice, target


def words(path):
    return pymupdf.open(path)[0].get_text("words")


def test_standard_invoice_contains_expected_data(config, template, tmp_path):
    _, target = render(config, template, tmp_path)
    doc = pymupdf.open(target)
    text = doc[0].get_text()
    for expected in [
        "TEST-25", "30/11/2026", "Servicios Profesionales (01-11-2026 / 30-11-2026)",
        "Test Person", "Calle Falsa 123", "Monto a Pagar",
    ]:
        assert expected in text
    assert text.count("1.925") == 2  # service amount and total
    assert list(doc[0].widgets()) == []


def test_historical_rate_is_rendered(config, template, tmp_path):
    invoice = build_invoice(config, BillingPeriod(2026, 10), date(2026, 10, 28))
    target = tmp_path / "oct.pdf"
    render_invoice(invoice, config, template, target)
    text = pymupdf.open(target)[0].get_text()
    assert "TEST-24" in text and "01-10-2026 / 31-10-2026" in text
    assert text.count("1.800") == 2


def test_items_and_total_are_rendered(config, template, tmp_path):
    items = (make_item("Bono Vacaciones", 125), make_item("Bono Desempeño", 1000))
    invoice, target = render(config, template, tmp_path, items)
    text = pymupdf.open(target)[0].get_text()
    for expected in ["Bono Vacaciones", "125", "Bono Desempeño", "1.000", "3.050"]:
        assert expected in text
    assert invoice.total == Decimal(3050)


def test_five_items_do_not_overlap(config, template, tmp_path):
    items = tuple(make_item(f"Concepto adicional {i}", 100 + i) for i in range(5))
    invoice, target = render(config, template, tmp_path, items)
    page = pymupdf.open(target)[0]
    assert str(invoice.total) == "2435"
    assert "2.435" in page.get_text()
    # Every word must be separated from every other word (no overlapping text).
    boxes = [pymupdf.Rect(w[:4]) for w in page.get_text("words")]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            overlap = a & b
            assert overlap.is_empty or overlap.get_area() < 1, (a, b)
    # The total label is below the last item, and the old label position is empty.
    label = page.search_for("Monto a Pagar")
    assert len(label) == 1
    last_item = page.search_for("Concepto adicional 4")[0]
    assert label[0].y0 > last_item.y1


def test_template_is_not_modified_and_output_is_new_file(config, template, tmp_path):
    before = sha(template)
    _, target = render(config, template, tmp_path, (make_item("Bono", 10),))
    assert sha(template) == before
    assert target != template and target.exists()
    assert not (tmp_path / "out.pdf.tmp").exists()


def test_existing_output_is_not_overwritten_without_force(config, template, tmp_path):
    _, target = render(config, template, tmp_path)
    original = sha(target)
    invoice = build_invoice(config, NOV, TODAY, service_amount=3000)
    with pytest.raises(InvoiceError, match="--force"):
        render_invoice(invoice, config, template, target)
    assert sha(target) == original
    render_invoice(invoice, config, template, target, force=True)
    assert "3.000" in pymupdf.open(target)[0].get_text()


def test_output_created_during_render_is_preserved(config, template, tmp_path, monkeypatch):
    target = tmp_path / "out.pdf"
    publish = os.link

    def publish_after_another_writer(partial, destination):
        target.write_bytes(b"PDF from another writer")
        publish(partial, destination)

    monkeypatch.setattr("invoice_generator.pdf.os.link", publish_after_another_writer)
    with pytest.raises(InvoiceError, match="already exists"):
        render(config, template, tmp_path)
    assert target.read_bytes() == b"PDF from another writer"
    assert set(tmp_path.iterdir()) == {template, target}


def test_output_directory_is_created(config, template, tmp_path):
    invoice = build_invoice(config, NOV, TODAY)
    target = tmp_path / "new" / "dir" / "x.pdf"
    render_invoice(invoice, config, template, target)
    assert target.exists()


def test_missing_or_invalid_template_is_a_clear_error(config, tmp_path):
    invoice = build_invoice(config, NOV, TODAY)
    with pytest.raises(InvoiceError, match="Cannot open"):
        render_invoice(invoice, config, tmp_path / "missing.pdf", tmp_path / "x.pdf")
    blank = tmp_path / "blank.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(blank)
    with pytest.raises(InvoiceError, match="missing form fields"):
        render_invoice(invoice, config, blank, tmp_path / "x.pdf")
    assert not (tmp_path / "x.pdf").exists()


def test_overlong_texts_are_rejected(config, template, tmp_path):
    long_item = (make_item("W" * 60, 10),)
    with pytest.raises(InvoiceError, match="too long"):
        render(config, template, tmp_path, long_item)
    from dataclasses import replace

    long_name = replace(config, issuer_name="N" * 60)
    invoice = build_invoice(long_name, NOV, TODAY)
    with pytest.raises(InvoiceError, match="does not fit"):
        render_invoice(invoice, long_name, template, tmp_path / "y.pdf")
