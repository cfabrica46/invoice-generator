import asyncio
import base64
import sqlite3
import stat
from datetime import UTC, datetime, timedelta
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import Mock

import pymupdf
import pytest
import requests
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import WSGITimeoutError

from invoice_generator.billing import BillingPeriod
from invoice_generator.config import load_preview_config
from invoice_generator.delivery import DeliveryLog, DeliveryStatus
from invoice_generator.email_preview import build_email_preview
from invoice_generator.errors import InvoiceError
from invoice_generator.gmail import GMAIL_SEND, GmailTransport
from invoice_generator.output import output_path
from invoice_generator.tui import InvoicePreviewApp, main

PERIOD = BillingPeriod(2026, 11)
EXAMPLE_CONFIG = Path(__file__).resolve().parents[1] / "config.example.toml"


@pytest.fixture
def gmail_setup(tmp_path):
    config_path = tmp_path / "config.toml"
    config_path.write_text(EXAMPLE_CONFIG.read_text())
    config, email = load_preview_config(config_path)
    pdf = output_path(config, PERIOD)
    pdf.parent.mkdir(parents=True)
    with pymupdf.open() as document:
        document.new_page().insert_text((50, 50), "Factura sintetica")
        document.save(pdf)
    oauth_dir = tmp_path / "oauth"
    oauth_dir.mkdir()
    (oauth_dir / "client.json").write_text("{}")
    return config_path, config, email, oauth_dir


@pytest.fixture
def oauth(monkeypatch):
    def block_network(*args, **kwargs):
        pytest.fail("Gmail tests must not make network requests")

    monkeypatch.setattr(requests.Session, "request", block_network)
    credentials = Credentials(
        "access-token-synthetic",
        refresh_token="refresh-token-synthetic",
        client_id="test-client",
        client_secret="test-secret",
        scopes=[GMAIL_SEND],
        expiry=datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1),
    )
    flow = Mock(client_type="installed")
    flow.run_local_server.return_value = credentials
    factory = Mock(return_value=flow)
    monkeypatch.setattr(
        "invoice_generator.gmail.InstalledAppFlow.from_client_secrets_file", factory
    )
    return factory, flow


def test_gmail_tui_confirms_delivers_mime_and_persists_id(gmail_setup, oauth, monkeypatch):
    config_path, config, email, oauth_dir = gmail_setup
    factory, flow = oauth
    post = Mock(return_value=Mock(status_code=200, **{"json.return_value": {"id": "gmail-test-id"}}))
    monkeypatch.setattr("invoice_generator.gmail.requests.post", post)

    async def check(app):
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.click("#send")
            assert email.sender in app.screen.prompt
            await pilot.press("escape")
            factory.assert_not_called()
            post.assert_not_called()
            assert app.delivery_log.status(PERIOD) is None

            await pilot.click("#send")
            await pilot.click("#confirm")
            await app.workers.wait_for_complete()
            assert app.delivery_log.status(PERIOD) is DeliveryStatus.SENT

    monkeypatch.setattr(InvoicePreviewApp, "run", lambda app: asyncio.run(check(app)))
    assert main(["--config", str(config_path), "--period", str(PERIOD), "--gmail", str(oauth_dir)]) == 0
    factory.assert_called_once_with(
        oauth_dir / "client.json", scopes=[GMAIL_SEND], autogenerate_code_verifier=True
    )
    flow.run_local_server.assert_called_once()
    assert flow.run_local_server.call_args.kwargs["host"] == "127.0.0.1"
    token_path = oauth_dir / "token.json"
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    assert GmailTransport(oauth_dir)._credentials().token == "access-token-synthetic"
    flow.run_local_server.assert_called_once()  # Restart uses the saved authorization.

    post.assert_called_once()
    url, = post.call_args.args
    assert url.endswith("/users/facturacion%40example.com/messages/send")
    assert post.call_args.kwargs["allow_redirects"] is False
    raw = base64.urlsafe_b64decode(post.call_args.kwargs["json"]["raw"])
    message = BytesParser(policy=policy.default).parsebytes(raw)
    preview = build_email_preview(config, PERIOD)
    assert message["From"] == email.sender
    assert str(message["To"]) == ", ".join(email.recipients)
    assert message["Subject"] == "Factura Mes Noviembre"
    assert message.get_body().get_content().rstrip("\r\n").replace("\r\n", "\n") == preview.body
    attachment, = message.iter_attachments()
    assert attachment.get_content_type() == "application/pdf"
    assert attachment.get_filename() == preview.attachment.name
    assert attachment.get_payload(decode=True) == preview.attachment.read_bytes()

    with sqlite3.connect(config_path.with_name("invoice-delivery.sqlite3")) as connection:
        assert connection.execute("SELECT status, message_id FROM deliveries").fetchall() == [
            ("Enviado", "gmail-test-id")
        ]


@pytest.mark.parametrize("code", [400, 401, 403, 404, 413, 429, 408, 500, 502, 200, None])
def test_gmail_retries_only_after_confirmed_rejection(gmail_setup, oauth, monkeypatch, code):
    config_path, config, email, oauth_dir = gmail_setup
    path = config_path.with_name("test.sqlite3")
    log = DeliveryLog(path)

    def fake_post(*args, **kwargs):
        assert DeliveryLog(path).status(PERIOD) is DeliveryStatus.UNVERIFIED
        if code is None:
            raise requests.Timeout
        return Mock(status_code=code, **{"json.return_value": {}})

    post = Mock(side_effect=fake_post)
    monkeypatch.setattr("invoice_generator.gmail.requests.post", post)
    preview = build_email_preview(config, PERIOD)
    transport = GmailTransport(oauth_dir)
    if code in {400, 401, 403, 404, 413, 429}:
        with pytest.raises(InvoiceError, match="volver a intentarlo"):
            log.send(PERIOD, email, preview, transport)
        assert DeliveryLog(path).status(PERIOD) is None
    else:
        assert log.send(PERIOD, email, preview, transport) is DeliveryStatus.UNVERIFIED
        with pytest.raises(InvoiceError, match="ya figura"):
            DeliveryLog(path).send(PERIOD, email, preview, transport)
    post.assert_called_once()


def test_browser_timeout_leaves_period_pending(gmail_setup, oauth, monkeypatch):
    config_path, config, email, oauth_dir = gmail_setup
    _, flow = oauth
    flow.run_local_server.side_effect = WSGITimeoutError()
    post = Mock()
    monkeypatch.setattr("invoice_generator.gmail.requests.post", post)
    log = DeliveryLog(config_path.with_name("test.sqlite3"))
    with pytest.raises(InvoiceError, match="autorización.*a tiempo"):
        log.send(PERIOD, email, build_email_preview(config, PERIOD), GmailTransport(oauth_dir))
    assert log.status(PERIOD) is None
    post.assert_not_called()


def test_gmail_refreshes_and_saves_expired_credentials(gmail_setup, oauth, monkeypatch):
    _, _, _, oauth_dir = gmail_setup
    _, flow = oauth
    cached = flow.run_local_server.return_value
    cached.expiry -= timedelta(days=1)
    token_path = oauth_dir / "token.json"
    token_path.write_text(cached.to_json())

    def refresh(credentials, request):
        credentials.token = "renewed-token-synthetic"
        credentials.expiry = datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1)

    monkeypatch.setattr(Credentials, "refresh", refresh)
    assert GmailTransport(oauth_dir)._credentials().token == "renewed-token-synthetic"
    assert Credentials.from_authorized_user_file(token_path).token == "renewed-token-synthetic"
    flow.run_local_server.assert_not_called()
