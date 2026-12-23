import base64
import webbrowser
from email import policy
from email.headerregistry import Address
from email.message import EmailMessage
from functools import partial
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

import requests
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow, WSGITimeoutError
from oauthlib.oauth2 import OAuth2Error

from .config import EmailConfig
from .delivery import ConfirmedRejection
from .email_preview import EmailPreview, read_pdf_attachment
from .errors import InvoiceError

GMAIL_SEND = "https://www.googleapis.com/auth/gmail.send"
DEFAULT_OAUTH_DIR = Path("~/.config/invoice-generator/gmail")


class GmailTransport:
    def __init__(self, oauth_dir: Path):
        directory = oauth_dir.expanduser().resolve()
        self.client_path = directory / "client.json"
        self.token_path = directory / "token.json"
        project_dir = Path(__file__).resolve().parents[1]
        if any(
            path.resolve().is_relative_to(project_dir)
            for path in (directory, self.client_path, self.token_path)
        ):
            raise InvoiceError("El directorio OAuth y sus credenciales deben estar fuera del proyecto.")
        if not self.client_path.is_file():
            raise InvoiceError(f"No se encontró el archivo del cliente OAuth: {self.client_path}.")

    def _credentials(self) -> Credentials:
        if self.token_path.exists():
            credentials = Credentials.from_authorized_user_file(self.token_path, scopes=[GMAIL_SEND])
            if credentials.valid:
                return credentials
            with requests.Session() as session:
                credentials.refresh(partial(Request(session), timeout=20))
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                self.client_path, scopes=[GMAIL_SEND], autogenerate_code_verifier=True
            )
            if flow.client_type != "installed":
                raise ValueError("El cliente OAuth debe ser de aplicación de escritorio.")
            credentials = flow.run_local_server(
                host="127.0.0.1",
                port=0,
                authorization_prompt_message=None,
                success_message="Autorización recibida. Vuelve a la terminal.",
                timeout_seconds=120,
                prompt="consent",
            )
        # Replace atomically; NamedTemporaryFile creates the file with mode 0600.
        handle = NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.token_path.parent, delete=False
        )
        temporary_path = Path(handle.name)
        try:
            with handle:
                handle.write(credentials.to_json())
            temporary_path.replace(self.token_path)
        finally:
            temporary_path.unlink(missing_ok=True)
        return credentials

    def send(self, email: EmailConfig, preview: EmailPreview) -> str:
        try:
            message = EmailMessage(policy=policy.SMTP)
            message["From"] = Address(addr_spec=email.sender)
            message["To"] = tuple(Address(addr_spec=recipient) for recipient in email.recipients)
            message["Subject"] = preview.subject
            message.set_content(preview.body)
            message.add_attachment(
                read_pdf_attachment(preview.attachment),
                maintype="application",
                subtype="pdf",
                filename=preview.attachment.name,
            )
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        except InvoiceError as error:
            raise ConfirmedRejection(str(error)) from None
        except ValueError:
            raise ConfirmedRejection("No se pudo preparar el correo o leer el PDF adjunto.") from None

        try:
            credentials = self._credentials()
        except WSGITimeoutError:
            raise ConfirmedRejection("No se completó la autorización en el navegador a tiempo.") from None
        except (GoogleAuthError, OAuth2Error, OSError, ValueError, KeyError, TypeError,
                Warning, webbrowser.Error):
            raise ConfirmedRejection(
                "Falló la autorización de Gmail. Revisa el cliente, la cuenta y el permiso gmail.send."
            ) from None

        # Specify the configured mailbox explicitly; "me" would use whichever
        # account was selected in the browser.
        mailbox = quote(email.sender, safe="")
        headers = {}
        credentials.apply(headers)
        response = requests.post(
            f"https://gmail.googleapis.com/gmail/v1/users/{mailbox}/messages/send",
            headers=headers,
            json={"raw": raw},
            timeout=(10, 60),
            allow_redirects=False,
        )
        if response.status_code in {400, 401, 403, 404, 413, 429}:
            raise ConfirmedRejection(f"Gmail rechazó el correo (HTTP {response.status_code}).")
        if response.status_code != 200:
            raise InvoiceError("Gmail no confirmó el resultado del envío.")
        message_id = response.json().get("id")
        if not isinstance(message_id, str) or not message_id.strip():
            raise InvoiceError("Gmail no devolvió un identificador de mensaje.")
        return message_id
