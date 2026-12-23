from unittest.mock import Mock

import pymupdf
import pytest

from invoice_generator.delivery import ConfirmedRejection
from invoice_generator.send_test import main


@pytest.fixture
def command(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(
        '[email]\n'
        'sender = "facturacion@example.com"\n'
        'recipients = ["tesoreria@example.com"]\n'
        'test_recipient = "prueba@example.com"\n'
    )
    return ["--config", str(config), "--oauth-dir", str(tmp_path / "oauth")]


def test_confirmed_send_uses_only_test_recipient_and_synthetic_pdf(command, monkeypatch, capsys):
    attachments = []

    def send(email, preview):
        assert email.sender == "facturacion@example.com"
        assert email.recipients == ("prueba@example.com",)
        assert preview.subject.startswith("[PRUEBA]")
        with pymupdf.open(preview.attachment) as pdf:
            assert "No es una factura." in pdf[0].get_text()
        attachments.append(preview.attachment)
        return "mensaje-sintetico"

    monkeypatch.setattr("invoice_generator.send_test.GmailTransport", Mock(return_value=Mock(send=send)))
    monkeypatch.setattr("builtins.input", lambda prompt: "s")

    assert main(command) == 0
    assert "mensaje-sintetico" in capsys.readouterr().out
    attachment, = attachments
    assert not attachment.exists()


@pytest.mark.parametrize(
    ("answer", "error", "exit_code", "message"),
    [
        ("", None, 0, "cancelado"),
        ("s", ConfirmedRejection("Rechazado"), 2, "No se envió"),
        ("s", TimeoutError(), 1, "por verificar"),
    ],
)
def test_cancel_rejection_and_uncertainty(command, monkeypatch, capsys, answer, error, exit_code, message):
    transport = Mock()
    transport.send.side_effect = error
    monkeypatch.setattr("invoice_generator.send_test.GmailTransport", Mock(return_value=transport))
    monkeypatch.setattr("builtins.input", lambda prompt: answer)

    assert main(command) == exit_code
    assert transport.send.call_count == (1 if answer else 0)
    output = capsys.readouterr()
    assert message in output.out + output.err
