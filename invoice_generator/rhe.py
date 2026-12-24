import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

import pymupdf

from .billing import MONTH_NAMES, BillingPeriod
from .config import Config
from .errors import InvoiceError


@dataclass(frozen=True)
class Receipt:
    number: str
    issued: date
    recipient: str
    currency: str
    amount: Decimal
    content: bytes = field(repr=False)


def receipt_path(config: Config, period: BillingPeriod) -> Path:
    return config.output_dir / str(period.year) / f"RH-ACID-{period.month_name}.pdf"


def _page_text(page: pymupdf.Page) -> str:
    # SOL draws labels and values separately, with slightly different baselines.
    words = sorted(page.get_text("words"), key=lambda word: word[1])
    lines = []
    row = []
    top = 0.0
    for x, y, _, _, text, *_ in words:
        if row and y - top > 4:
            lines.append(" ".join(word for _, word in sorted(row)))
            row = []
        if not row:
            top = y
        row.append((x, text))
    lines.append(" ".join(word for _, word in sorted(row)))
    return "\n".join(lines)


def _issue_date(text: str) -> date:
    match = re.search(
        r"fecha de emisi[oó]n\s*:?\s*(\d{1,2})(?:/| de )(\w+)(?:/| del? )(\d{4})\b",
        text, re.I,
    )
    if match:
        day, month, year = match.groups()
        try:
            number = int(month) if month.isdigit() else MONTH_NAMES.index(month.capitalize()) + 1
            return date(int(year), number, int(day))
        except ValueError:
            pass
    raise InvoiceError("No se reconoce la fecha de emisión del RHE.")


def read_receipt(path: Path) -> Receipt:
    try:
        if not path.is_file():
            raise InvoiceError("Selecciona un archivo PDF del RHE.")
        content = path.read_bytes()
        with pymupdf.open(stream=content) as pdf:
            if not pdf.is_pdf or pdf.needs_pass or pdf.is_repaired or pdf.page_count != 1:
                raise InvoiceError("Se requiere un PDF de RHE legible de una página.")
            text = _page_text(pdf[0])
    except InvoiceError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        raise InvoiceError("No se puede leer el PDF del RHE.") from error

    if re.search(r"\b(?:borrador|preliminar|vista previa|provisional)\b", text, re.I):
        raise InvoiceError("El PDF es un borrador. Descarga el recibo emitido en SOL.")
    title = re.search(r"recibo por honorarios\s+electr[oó]nico\b", text, re.I)
    number = re.search(r"\b(E\d{3})\s*-\s*(\d{1,10})\b", text)
    recipient = re.search(r"recib[ií] de\s*:\s*(\S.*?)\s+identificado con\b", text, re.I | re.S)
    total = re.search(
        r"total por honorarios\s*:?\s*(?:US\$|S/\.?|\$)?\s*"
        r"(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})\b", text, re.I,
    )
    currency = re.search(
        r"(?:la suma de|total neto recibido)\s*:?[^\n]*?"
        r"\b(d[oó]lares de norte\s*am[eé]rica|USD|(?:nuevos )?soles|PEN)\b", text, re.I,
    )
    if not (title and number and recipient and total and currency) or not int(number[2]):
        raise InvoiceError("No se reconocen los datos de un RHE emitido por SUNAT.")
    amount = Decimal(total[1].replace(",", "") + "." + total[2])
    if amount <= 0:
        raise InvoiceError("El importe de honorarios debe ser positivo.")
    return Receipt(
        f"{number[1]}-{number[2]}", _issue_date(text), " ".join(recipient[1].split()),
        "USD" if currency[1].upper().startswith(("D", "USD")) else "PEN", amount, content,
    )


def archive_receipt(receipt: Receipt, target: Path) -> None:
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(receipt.content)
    except FileExistsError as error:
        raise InvoiceError("El destino ya está ocupado. No se reemplazó el archivo.") from error
    except OSError as error:
        raise InvoiceError("No se pudo guardar el RHE. Revisa la ruta de destino.") from error
