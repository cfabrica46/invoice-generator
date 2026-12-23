import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from .config import Config
from .errors import InvoiceError
from .invoice import Invoice
from .money import format_amount
from .output import ensure_writable

FIELD_INVOICE_ID = "ID de Factura"
FIELD_DATE = "Fecha"
FIELD_SERVICE = "UX design"
FIELD_SERVICE_AMOUNT = "Monto.Monto"
FIELD_NAME = "Nombre Completo"
FIELD_ADDRESS = "Dirección"
FIELD_TOTAL = "Monto a Pagar"
REQUIRED_FIELDS = (
    FIELD_INVOICE_ID, FIELD_DATE, FIELD_SERVICE, FIELD_SERVICE_AMOUNT,
    FIELD_NAME, FIELD_ADDRESS, FIELD_TOTAL,
)

TOTAL_LABEL = "Monto a Pagar"
ITEM_PITCH = 22
# Baseline of the first item row, measured from the top of the page (points).
FIRST_ITEM_BASELINE = 297
ITEM_TEXT_X = 115.7
ITEM_AMOUNT_X = 495.6
ITEM_TEXT_MAX_WIDTH = 365
ITEM_DESCRIPTION_SIZE = 10
ITEM_AMOUNT_SIZE = 12


def render_invoice(
    invoice: Invoice, config: Config, template: Path, target: Path, force: bool = False
) -> None:
    """Fill the template with `invoice` and save it flattened at `target`.

    The template is only read. The output is written to a temporary file first,
    so a failure never leaves a partial or replaced file behind.
    """
    ensure_writable(target, force)
    try:
        doc = pymupdf.open(template)
    except Exception:
        raise InvoiceError(f"Cannot open PDF template: {template}") from None
    try:
        if not doc.is_pdf or doc.needs_pass or doc.page_count == 0:
            raise InvoiceError(f"Cannot open PDF template: {template}")
        _fill(doc, invoice, config)
        doc.bake()
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as staging:
            partial = Path(staging) / target.name
            doc.save(partial)
            if force:
                os.replace(partial, target)
            else:
                # Publish the complete PDF atomically without replacing a concurrent writer.
                os.link(partial, target)
    except FileExistsError:
        raise InvoiceError(f"Cannot write PDF because the path already exists: {target}") from None
    except (OSError, RuntimeError) as error:
        raise InvoiceError(f"Cannot generate PDF at {target}: {error}") from error
    finally:
        doc.close()


def _fill(doc, invoice: Invoice, config: Config) -> None:
    page = doc[0]
    widgets = {w.field_name: w for w in page.widgets()}
    missing = [name for name in REQUIRED_FIELDS if name not in widgets]
    if missing:
        raise InvoiceError(f"Template is missing form fields: {', '.join(missing)}")

    values = {
        FIELD_INVOICE_ID: invoice.invoice_id,
        FIELD_DATE: f"{invoice.issue_date:%d/%m/%Y}",
        FIELD_SERVICE: invoice.service_description,
        FIELD_SERVICE_AMOUNT: format_amount(invoice.service_amount),
        FIELD_NAME: config.issuer_name,
        FIELD_ADDRESS: config.issuer_address,
        FIELD_TOTAL: format_amount(invoice.total),
    }
    for name in (FIELD_NAME, FIELD_SERVICE):
        _check_fits(widgets[name], values[name])

    shift = ITEM_PITCH * len(invoice.items)
    for name, widget in widgets.items():
        widget.field_value = values[name]
        if name == FIELD_TOTAL:
            widget.rect = widget.rect + (0, shift, 0, shift)
        widget.update()

    if invoice.items:
        _move_total_label(page, shift)
    for index, item in enumerate(invoice.items):
        if pymupdf.get_text_length(item.description, "helv", ITEM_DESCRIPTION_SIZE) > ITEM_TEXT_MAX_WIDTH:
            raise InvoiceError(f"Item description is too long to fit the invoice: {item.description!r}")
        y = FIRST_ITEM_BASELINE + ITEM_PITCH * index
        page.insert_text((ITEM_TEXT_X, y), item.description, fontname="helv", fontsize=ITEM_DESCRIPTION_SIZE)
        page.insert_text((ITEM_AMOUNT_X, y), format_amount(item.amount), fontname="helv", fontsize=ITEM_AMOUNT_SIZE)


def _check_fits(widget, text: str) -> None:
    width = pymupdf.get_text_length(text, "hebo" if "Bold" in (widget.text_font or "") else "helv", widget.text_fontsize or 10)
    if width > widget.rect.width - 4:
        raise InvoiceError(f"Text does not fit in field {widget.field_name!r}: {text!r}")


def _move_total_label(page, shift: float) -> None:
    found = page.search_for(TOTAL_LABEL)
    if not found:
        raise InvoiceError(f"Template does not contain the label {TOTAL_LABEL!r}")
    label = found[0]
    page.add_redact_annot(label)
    page.apply_redactions(images=0, graphics=0)
    page.insert_text((label.x0, label.y1 - 2 + shift), TOTAL_LABEL, fontname="hebo", fontsize=10)
