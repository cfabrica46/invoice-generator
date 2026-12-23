import asyncio
from dataclasses import replace
from datetime import date
from pathlib import Path

import pymupdf
import pytest
from textual.widgets import Button, Static

from invoice_generator.billing import BillingPeriod
from invoice_generator.cli import main as generate_invoice
from invoice_generator.config import load_config, load_preview_config
from invoice_generator.delivery import DeliveryLog, DeliveryStatus, SimulatedTransport
from invoice_generator.errors import InvoiceError
from invoice_generator.output import output_path
from invoice_generator.tui import ConfirmDelivery, InvoicePreviewApp, main

EXAMPLE_CONFIG = Path(__file__).resolve().parents[1] / "config.example.toml"


@pytest.fixture
def settings(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE_CONFIG.read_text())
    return load_preview_config(path)


def create_pdf(config, period):
    path = output_path(config, period)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as document:
        document.new_page()
        document.save(path)
    return path


def test_preview_follows_keyboard_selection(tmp_path, settings):
    config, email = settings
    november = create_pdf(config, BillingPeriod(2026, 11))
    december = output_path(config, BillingPeriod(2026, 12))
    december.write_text("PDF sintético dañado")

    async def check_preview():
        app = InvoicePreviewApp(
            config, email, BillingPeriod(2026, 10), DeliveryLog(tmp_path / "log.sqlite3")
        )
        async with app.run_test(size=(80, 24)) as pilot:
            preview = app.query_one("#preview", Static)
            assert "Factura Mes Octubre" in str(preview.render())

            await pilot.press("down")
            text = str(preview.render())
            assert "Período: 2026-11" in text
            assert "De: facturacion@example.com" in text
            assert "Para: tesoreria@example.com, contacto@example.com" in text
            assert "Asunto: Factura Mes Noviembre" in text
            assert "Adjunto la factura correspondiente al mes de noviembre." in text
            assert f"Adjunto: {november}" in text
            assert "PDF disponible." in text
            assert not app.query_one("#generate", Button).display

            await pilot.press("down")
            text = str(preview.render())
            assert f"Adjunto: {december}" in text
            assert "No se puede leer el PDF adjunto." in text
            assert "Envío no disponible" in text
            assert not app.query_one("#generate", Button).display

            await pilot.press("right")
            text = str(preview.render())
            assert "Período: 2027-12" in text
            assert f"Adjunto: {output_path(config, BillingPeriod(2027, 12))}" in text
            assert "No se encontró el PDF adjunto." in text
            assert "Envío no disponible" in text

    asyncio.run(check_preview())


@pytest.mark.parametrize("size", [(80, 24), (120, 36)])
def test_generate_missing_invoice_without_sending(tmp_path, settings, template, size):
    config, email = settings
    config = replace(config, template_path=template)
    template_before = template.read_bytes()
    period = BillingPeriod(2026, 11)
    target = output_path(config, period)
    log = DeliveryLog(tmp_path / "log.sqlite3")

    async def check_generation():
        app = InvoicePreviewApp(
            config, email, BillingPeriod(2026, 10), log, SimulatedTransport(),
            test_config=tmp_path / "config.toml",
        )
        async with app.run_test(size=size) as pilot:
            await pilot.press("down", "tab", "tab")
            assert app.focused.id == "generate"
            assert app.query_one("#record", Button).region.right <= size[0]
            await pilot.press("enter")
            assert "Noviembre (2026-11)" in app.screen.prompt
            await pilot.press("escape")
            assert not target.exists()

            await pilot.click("#generate")
            await pilot.press("tab", "enter")
            with pymupdf.open(target) as pdf:
                text = pdf[0].get_text()
            assert "TEST-25" in text
            assert f"{date.today():%d/%m/%Y}" in text
            assert "Servicios Profesionales (01-11-2026 / 30-11-2026)" in text
            assert text.count("1.925") == 2
            assert template.read_bytes() == template_before
            assert "PDF disponible." in str(app.query_one("#preview", Static).render())
            assert not app.query_one("#generate", Button).display
            assert not app.query_one("#send", Button).disabled
            assert log.status(period) is None

            await pilot.press("down")
            await pilot.click("#generate")
            december = create_pdf(config, BillingPeriod(2026, 12))
            before = december.read_bytes()
            await pilot.click("#confirm")
            assert december.read_bytes() == before
            assert not app.query_one("#generate", Button).display

    asyncio.run(check_generation())


def test_keyboard_hints_and_mode_during_review(tmp_path, settings):
    async def review():
        app = InvoicePreviewApp(
            *settings, BillingPeriod(2026, 11), DeliveryLog(tmp_path / "log.sqlite3"), SimulatedTransport()
        )
        async with app.run_test(size=(80, 24)) as pilot:
            keys = app.query_one("#keys", Static)
            assert "↑↓ Mes" in str(keys.render())
            await pilot.press("tab", "end")
            assert "Leer correo" in str(keys.render())
            assert app.query_one("#preview-pane").scroll_y > 0
            assert "SIMULACIÓN" in str(app.query_one("#mode", Static).render())
            await pilot.press("tab")
            assert "Enter Activar" in str(keys.render())
            await pilot.press("shift+tab", "shift+tab")
            assert "↑↓ Mes" in str(keys.render())

    asyncio.run(review())


def test_confirmation_and_persistent_states(tmp_path, settings, template):
    class FakeTransport:
        calls = []

        def send(self, email, preview):
            self.calls.append(preview.subject)
            if preview.subject == "Factura Mes Diciembre":
                raise TimeoutError
            return "mensaje-sintetico"

    config, email = settings
    november = BillingPeriod(2026, 11)
    december = BillingPeriod(2026, 12)
    create_pdf(config, november)
    config_path = tmp_path / "config.toml"
    config_path.write_text(config_path.read_text().replace(
        '"templates/invoice_template.pdf"', f'"{template}"'
    ))
    assert generate_invoice(["--config", str(config_path), "--period", str(december)]) == 0
    path = tmp_path / "log.sqlite3"
    transport = FakeTransport()

    async def check_confirmation():
        log = DeliveryLog(path)
        app = InvoicePreviewApp(config, email, november, log, transport)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.click("#send")
            assert isinstance(app.screen, ConfirmDelivery)
            await pilot.press("enter")  # The default is Cancelar.
            assert not transport.calls
            assert log.status(november) is None

            await pilot.click("#send")
            await pilot.press("tab", "enter")
            assert transport.calls == ["Factura Mes Noviembre"]
            assert log.status(november) is DeliveryStatus.SENT

            await pilot.press("down")
            await pilot.click("#send")
            await pilot.click("#confirm")
            assert log.status(december) is DeliveryStatus.UNVERIFIED

        app = InvoicePreviewApp(config, email, november, DeliveryLog(path), transport)
        async with app.run_test(size=(80, 24)) as pilot:
            preview = app.query_one("#preview", Static)
            assert "Estado: Enviado." in str(preview.render())
            assert app.query_one("#send", Button).disabled
            assert app.query_one("#record", Button).disabled
            assert not app.query_one("#correct", Button).display
            assert not app.query_one("#reconcile", Button).display
            await pilot.press("down")
            assert "Estado: Por verificar." in str(preview.render())
            assert app.query_one("#send", Button).disabled
            assert app.query_one("#record", Button).disabled
            assert not app.query_one("#correct", Button).display
            assert app.query_one("#reconcile", Button).display

        app = InvoicePreviewApp(config, email, december, DeliveryLog(path))
        async with app.run_test(size=(80, 24)) as pilot:
            preview = app.query_one("#preview", Static)
            await pilot.click("#reconcile")
            assert "Revisa Enviados en facturacion@example.com" in app.screen.prompt
            assert "Factura Mes Diciembre" in app.screen.prompt
            await pilot.press("enter")  # The default is Cancelar.
            assert log.status(december) is DeliveryStatus.UNVERIFIED
            await pilot.click("#reconcile")
            await pilot.click("#confirm")
            assert log.status(december) is DeliveryStatus.SENT
            assert "Estado: Enviado." in str(preview.render())
            assert not app.query_one("#correct", Button).display
            assert not app.query_one("#reconcile", Button).display
        assert transport.calls == ["Factura Mes Noviembre", "Factura Mes Diciembre"]

    asyncio.run(check_confirmation())


def test_reconciling_missing_message_enables_retry(tmp_path, settings):
    class UncertainTransport:
        def send(self, email, preview):
            raise TimeoutError

    config, email = settings
    period = BillingPeriod(2026, 11)
    create_pdf(config, period)
    log = DeliveryLog(tmp_path / "log.sqlite3")

    async def check_reconciliation():
        app = InvoicePreviewApp(config, email, period, log, UncertainTransport())
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.click("#send")
            await pilot.click("#confirm")
            await pilot.click("#reconcile")
            await pilot.click("#confirm-pending")
            assert log.status(period) is None
            assert not app.query_one("#send", Button).disabled

    asyncio.run(check_reconciliation())


def test_manual_registration_does_not_require_pdf(tmp_path, settings):
    config, email = settings
    period = BillingPeriod(2026, 11)
    log = DeliveryLog(tmp_path / "log.sqlite3")

    async def check_registration():
        app = InvoicePreviewApp(config, email, period, log)
        async with app.run_test(size=(80, 24)) as pilot:
            assert app.query_one("#send", Button).disabled
            await pilot.click("#record")
            await pilot.press("escape")
            assert log.status(period) is None
            await pilot.click("#record")
            await pilot.click("#confirm")
            assert log.status(period) is DeliveryStatus.SENT
            assert app.query_one("#record", Button).disabled

            await pilot.click("#correct")
            assert "Revisa Enviados en facturacion@example.com" in app.screen.prompt
            await pilot.press("enter")  # The default is Cancelar.
            assert log.status(period) is DeliveryStatus.SENT

            await pilot.click("#correct")
            await pilot.press("tab", "enter")
            assert log.status(period) is None
            assert "Estado: Pendiente." in str(app.query_one("#preview", Static).render())
            assert not app.query_one("#record", Button).disabled
            assert not app.query_one("#correct", Button).display

    asyncio.run(check_registration())


def test_attachment_disappearing_during_confirmation_blocks_send(tmp_path, settings):
    class UnexpectedTransport:
        def send(self, email, preview):
            pytest.fail("The transport was called without the attachment")

    config, email = settings
    period = BillingPeriod(2026, 11)
    pdf = create_pdf(config, period)
    log = DeliveryLog(tmp_path / "log.sqlite3")

    async def check_attachment():
        app = InvoicePreviewApp(config, email, period, log, UnexpectedTransport())
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.click("#send")
            pdf.unlink()
            await pilot.click("#confirm")
            assert log.status(period) is None
            assert app.query_one("#send", Button).disabled

    asyncio.run(check_attachment())


def test_main_keeps_simulation_and_manual_registration_separate(tmp_path, monkeypatch, settings):
    period = BillingPeriod(2026, 11)
    monkeypatch.setattr("invoice_generator.tui.DEFAULT_OAUTH_DIR", tmp_path / "missing-oauth")

    def fake_run(app):
        if app.transport is None:
            assert app.delivery_log.status(period) is None
            app.delivery_log.record_manual(period)
        else:
            assert app.delivery_log.status(period) is None

    monkeypatch.setattr(InvoicePreviewApp, "run", fake_run)
    args = ["--config", str(tmp_path / "config.toml"), "--period", str(period)]
    assert main(args) == 0
    assert main([*args, "--simulate"]) == 0


def test_no_arguments_offer_test_email_and_invoice(tmp_path, monkeypatch, settings):
    oauth_dir = tmp_path / "oauth"
    (oauth_dir / "client.json").parent.mkdir()
    (oauth_dir / "client.json").touch()
    calls = []

    def fake_send(self, email, preview):
        assert self.client_path == oauth_dir / "client.json"
        with pymupdf.open(preview.attachment) as pdf:
            calls.append((email.recipients, preview.subject, pdf[0].get_text()))
        return "mensaje-sintetico"

    async def check(app):
        period = app.initial_period
        async with app.run_test(size=(80, 24)) as pilot:
            assert app.query_one("#send", Button).disabled  # No invoice PDF yet.
            await pilot.click("#send-test")
            assert "Para: prueba@example.com" in app.screen.prompt
            assert "tesoreria@example.com" not in app.screen.prompt
            await pilot.press("enter")  # Cancelar.
            assert not calls

            await pilot.click("#send-test")
            await pilot.click("#confirm")
            await app.workers.wait_for_complete()
            assert calls == [
                (("prueba@example.com",), "[PRUEBA] Envío por Gmail",
                 "PDF de prueba de Gmail. No es una factura.\n")
            ]
            assert app.delivery_log.status(period) is None

            create_pdf(app.config, period)
            await pilot.press("right", "left")
            assert not app.query_one("#send", Button).disabled
            await pilot.click("#send")
            assert "Para: tesoreria@example.com, contacto@example.com" in app.screen.prompt
            await pilot.click("#confirm")
            await app.workers.wait_for_complete()
            assert calls[1] == (("tesoreria@example.com", "contacto@example.com"),
                                f"Factura Mes {period.month_name}", "")
            assert app.delivery_log.status(period) is DeliveryStatus.SENT
            assert not app.query_one("#send-test", Button).disabled

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("invoice_generator.tui.DEFAULT_OAUTH_DIR", oauth_dir)
    monkeypatch.setattr("invoice_generator.tui.GmailTransport.send", fake_send)
    monkeypatch.setattr(InvoicePreviewApp, "run", lambda app: asyncio.run(check(app)))
    assert main([]) == 0


def test_email_settings_are_only_required_for_the_preview(tmp_path, capsys):
    config_path = tmp_path / "config.toml"
    config_path.write_text(EXAMPLE_CONFIG.read_text().split("[email]")[0])

    assert load_config(config_path).output_label == "TestPerson"
    assert main(["--config", str(config_path)]) == 2
    assert "[email]" in capsys.readouterr().err

    with config_path.open("a") as handle:
        handle.write('[email]\nsender = " "\nrecipients = ["contacto@example.com"]\n')
    with pytest.raises(InvoiceError, match="email.sender"):
        load_preview_config(config_path)
