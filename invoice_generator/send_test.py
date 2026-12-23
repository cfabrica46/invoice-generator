"""Send a synthetic attachment through Gmail from the terminal."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from .config import EmailConfig, load_test_email_config
from .delivery import ConfirmedRejection, Transport
from .email_preview import EmailPreview
from .errors import InvoiceError
from .gmail import GmailTransport


def send_synthetic_test(email: EmailConfig, transport: Transport) -> str:
    try:
        temporary = TemporaryDirectory(ignore_cleanup_errors=True)
    except OSError as error:
        raise ConfirmedRejection("No se pudo preparar el PDF de prueba.") from error
    with temporary as directory:
        attachment = Path(directory) / "Prueba-Gmail.pdf"
        try:
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((72, 72), "PDF de prueba de Gmail. No es una factura.")
                document.save(attachment)
        except (OSError, RuntimeError) as error:
            raise ConfirmedRejection("No se pudo preparar el PDF de prueba.") from error
        preview = EmailPreview(
            subject="[PRUEBA] Envío por Gmail",
            body="Este es un correo de prueba. Se adjunta un PDF sintético.",
            attachment=attachment,
            attachment_error=None,
        )
        message_id = transport.send(email, preview)
        if not message_id:
            raise InvoiceError("Gmail no devolvió un identificador de mensaje.")
        return message_id


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Enviar un correo de prueba con un PDF sintético")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--oauth-dir", type=Path, required=True, metavar="DIRECTORIO_OAUTH")
    args = parser.parse_args(argv)

    try:
        email = load_test_email_config(args.config)
        transport = GmailTransport(args.oauth_dir)
    except InvoiceError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    print(f"De: {email.sender}\nPara: {email.recipients[0]}")
    try:
        answer = input("¿Enviar un PDF sintético por Gmail? [s/N] ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().casefold() != "s":
        print("Envío cancelado.")
        return 0

    try:
        message_id = send_synthetic_test(email, transport)
    except ConfirmedRejection as error:
        print(f"No se envió el correo de prueba: {error}", file=sys.stderr)
        return 2
    except Exception:
        print(
            "Resultado por verificar. Revisa Enviados antes de repetir la prueba.",
            file=sys.stderr,
        )
        return 1

    print(f"Gmail aceptó el correo de prueba. ID: {message_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
