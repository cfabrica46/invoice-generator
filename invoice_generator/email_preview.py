import stat
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from .billing import BillingPeriod
from .config import Config
from .errors import InvoiceError
from .output import output_path

BODY = """\
Estimados,

Adjunto la factura correspondiente al mes de {month}.

Agradezco su atención y quedo a su disposición para cualquier
consulta adicional.

Saludos cordiales."""


@dataclass(frozen=True)
class EmailPreview:
    subject: str
    body: str
    attachment: Path
    attachment_error: str | None


def build_email_preview(config: Config, period: BillingPeriod) -> EmailPreview:
    attachment = output_path(config, period)
    return EmailPreview(
        subject=f"Factura Mes {period.month_name}",
        body=BODY.format(month=period.month_name.lower()),
        attachment=attachment,
        attachment_error=_attachment_error(attachment),
    )


def _attachment_error(path: Path) -> str | None:
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return "La ruta del adjunto no es un archivo."
        with pymupdf.open(path) as document:
            if not _readable_pdf(document):
                return "No se puede leer el PDF adjunto."
    except (FileNotFoundError, pymupdf.FileNotFoundError):
        return "No se encontró el PDF adjunto."
    except (OSError, pymupdf.FileDataError):
        return "No se puede leer el PDF adjunto."
    return None


def read_pdf_attachment(path: Path) -> bytes:
    try:
        if stat.S_ISREG(path.stat().st_mode):
            content = path.read_bytes()
            with pymupdf.open(stream=content) as document:
                if _readable_pdf(document):
                    return content
    except (OSError, pymupdf.FileDataError):
        pass
    raise InvoiceError(f"No se puede leer el PDF adjunto. Ruta: {path}")


def _readable_pdf(document: pymupdf.Document) -> bool:
    return document.is_pdf and not document.needs_pass and document.page_count > 0
