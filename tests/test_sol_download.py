import asyncio
import json
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.async_api import Error, async_playwright

from invoice_generator import sol_tui
from invoice_generator.billing import BillingPeriod
from invoice_generator.config import load_preview_config
from invoice_generator.delivery import DeliveryLog, DeliveryStatus
from invoice_generator.errors import InvoiceError
from invoice_generator.rhe import receipt_path
from invoice_generator.sol import CONSULTATION, ISSUANCE
from invoice_generator.sol_download import Draft, SolDownload
from invoice_generator.tui import ConfirmDelivery, InvoicePreviewApp
from invoice_generator.tui_themes import THEMES


@pytest.mark.parametrize("module", [ISSUANCE, CONSULTATION])
def test_download_in_chrome(tmp_path, receipt_pdf, module):
    pdf = receipt_pdf().read_bytes()
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    profile = tmp_path / "profile"
    (profile / "Default").mkdir(parents=True)
    (profile / "Default/Preferences").write_text(json.dumps({
        "download": {"default_directory": str(downloads)}
    }))
    draft = Draft(date(2026, 12, 15), "Cliente [A] de prueba", "USD", Decimal("1000.25"))
    url = "https://ww1.sunat.gob.pe" + module

    async def intercept(route):
        if urlsplit(route.request.url).query == "pdf":
            await route.fulfill(body=pdf, content_type="application/pdf", headers={
                "Content-Disposition": 'attachment; filename="synthetic.pdf"'
            })
        else:
            await route.fulfill(content_type="text/html", body="""
                <button id="btnEmitir" onclick="this.hidden=true;detail.hidden=false">Simular</button>
                <div id="detail" hidden>Nro: E001 - 82 <a href="?pdf">Descargar en Formato PDF</a></div>
            """)

    async def check():
        async with async_playwright() as pw:
            try:
                context = await pw.chromium.launch_persistent_context(
                    str(profile), channel="chrome", headless=True
                )
            except Error as exc:
                if "not found" in str(exc):
                    pytest.skip("Chrome no está instalado")
                raise
            page = context.pages[0]
            await page.route("**/*", intercept)
            started = asyncio.Event()
            capture = SolDownload(page, started.set)
            await capture.listen()
            await page.goto(url)
            capture.module = module
            assert not started.is_set()
            if module == CONSULTATION:
                with pytest.raises(InvoiceError, match="Abre un recibo"):
                    await capture.request_pdf()
            await page.get_by_text("Simular").click()
            if module == CONSULTATION:
                await capture.request_pdf()
                assert capture.requested_number == "E001-82"
            else:
                await page.get_by_text("Descargar en Formato PDF").click()
            await asyncio.wait_for(started.wait(), 5)
            receipt = await asyncio.wait_for(capture.receipt(draft if module == ISSUANCE else None), 5)
            await context.close()
            assert receipt.content == pdf == (downloads / "synthetic.pdf").read_bytes()

    asyncio.run(check())


class TestPage:
    url = "https://ww1.sunat.gob.pe" + CONSULTATION

    def on(self, event, callback):
        pass

    def is_closed(self):
        return False

    def locator(self, selector):
        return self

    async def is_visible(self):
        return False

    async def inner_text(self):
        return "Nro: E001 - 82"


def test_capture_rejects_ambiguous_or_interrupted_downloads(receipt_pdf):
    path = receipt_pdf()

    async def check():
        page = TestPage()
        capture = SolDownload(page, lambda: None)
        capture.module = CONSULTATION
        capture.frame_id = "main"
        event = dict(frameId="main", guid="A", url=page.url, suggestedFilename="rhe.pdf")
        for change in ({"frameId": "other"}, {"url": "https://example.com/" + CONSULTATION},
                       {"suggestedFilename": "rhe.xml"}):
            capture._begin(event | change)
            assert capture.guid is None
        capture._begin(event)
        capture._progress(dict(guid="B", state="completed", filePath=str(path)))
        assert not capture.completed.done()
        capture._begin(event | {"guid": "B"})
        capture._progress(dict(guid="A", state="completed", filePath=str(path)))
        with pytest.raises(InvoiceError, match="único"):
            await capture.receipt()
        interrupted = SolDownload(page, lambda: None)
        interrupted.module = CONSULTATION
        interrupted.guid = "C"
        interrupted._progress(dict(guid="C", state="canceled"))
        with pytest.raises(InvoiceError, match="verificar"):
            await interrupted.receipt()

    asyncio.run(check())


def test_capture_rejects_another_number_or_draft(receipt_pdf):
    async def check():
        page = TestPage()
        page.url = "https://ww1.sunat.gob.pe" + ISSUANCE
        draft = Draft(date(2026, 12, 15), "Cliente [A] de prueba", "USD", Decimal("1000.25"))
        for path, expected in (
            (receipt_pdf("other.pdf", number="83"), draft),
            (receipt_pdf(), Draft(draft.issued, draft.recipient, draft.currency, Decimal("12"))),
        ):
            capture = SolDownload(page, lambda: None)
            capture.module = ISSUANCE
            capture.completed.set_result(str(path))
            with pytest.raises(InvoiceError, match="no coincide"):
                await capture.receipt(expected)

    asyncio.run(check())


def test_recover_only_without_draft_or_local_pdf(tmp_path, receipt_pdf, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text((Path(__file__).parents[1] / "config.example.toml").read_text())
    config, email = load_preview_config(path)
    period = BillingPeriod(2026, 11)
    target = receipt_path(config, period)
    source = receipt_pdf()
    today = date(2026, 12, 15)

    @asynccontextmanager
    async def open_sol():
        yield TestPage()

    async def search(page, start, end):
        assert (start, end) == (period.start, today)

    async def listen(self):
        self.frame_id = "main"

    async def request_pdf(self):
        self._begin(dict(frameId="main", guid="A", url=self.page.url, suggestedFilename="rhe.pdf"))
        self._progress(dict(guid="A", state="completed", filePath=str(source)))

    monkeypatch.setattr(sol_tui, "open_sol", open_sol)
    monkeypatch.setattr(sol_tui, "search_receipts", search)
    monkeypatch.setattr(SolDownload, "listen", listen)
    monkeypatch.setattr(SolDownload, "request_pdf", request_pdf)
    monkeypatch.setattr(sol_tui, "today_in_peru", lambda: today)
    monkeypatch.setattr("invoice_generator.tui.today_in_peru", lambda: today)

    async def check():
        app = InvoicePreviewApp(config, email, period, DeliveryLog(tmp_path / "log.sqlite3"), config_path=path)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("r")
            await pilot.click("#recover-sol")
            await pilot.click("#reviewed")
            assert "Consulta terminada" in str(app.screen.query_one("#sol-status").render())
            assert not app.screen.query_one("#amount").display
            await pilot.press("escape")
            await pilot.click("#recover-sol")
            await pilot.click("#download")
            assert isinstance(app.screen, ConfirmDelivery)
            assert not target.exists()
            await pilot.press("tab", "enter")
            assert target.read_bytes() == source.read_bytes()
            await pilot.press("r")
            assert not app.screen.query("#recover-sol")

    asyncio.run(check())


@pytest.mark.parametrize("size", [(80, 24), (120, 36)])
@pytest.mark.parametrize("after_draft", [False, True])
@pytest.mark.parametrize("theme", THEMES)
def test_capture_requires_confirmation_in_tui(tmp_path, receipt_pdf, monkeypatch, size, after_draft, theme):
    (tmp_path / ".invoice-theme").write_text(theme)
    path = tmp_path / "config.toml"
    path.write_text(
        (Path(__file__).parents[1] / "config.example.toml").read_text()
        + '\n[rhe]\nrecipient="CLIENTE [A] DE PRUEBA"\ndescription="Servicio"\npayment_method="Giro"'
    )
    config, email = load_preview_config(path)
    period = BillingPeriod(2026, 11)
    target = receipt_path(config, period)
    source = receipt_pdf()
    original = source.read_bytes()
    captures = []

    @asynccontextmanager
    async def open_sol():
        yield TestPage()

    async def listen(self):
        self.frame_id = "main"
        captures.append(self)

    async def search(page, start, end):
        pass

    async def prepare(page, settings, amount, today):
        page.url = "https://ww1.sunat.gob.pe" + ISSUANCE

    monkeypatch.setattr(sol_tui, "open_sol", open_sol)
    monkeypatch.setattr(sol_tui.SolDownload, "listen", listen)
    monkeypatch.setattr(sol_tui, "search_receipts", search)
    monkeypatch.setattr(sol_tui, "prepare_draft", prepare)
    monkeypatch.setattr(sol_tui, "today_in_peru", lambda: date(2026, 12, 15))
    monkeypatch.setattr("invoice_generator.tui.today_in_peru", sol_tui.today_in_peru)

    async def check():
        log = DeliveryLog(tmp_path / "log.sqlite3")
        log.record_manual(period)
        app = InvoicePreviewApp(config, email, period, log, config_path=path)
        async with app.run_test(size=size) as pilot:
            assert app.theme == theme
            await pilot.press("r")
            if after_draft:
                await pilot.click("#assist-sol")
                await pilot.click("#reviewed")
                app.screen.query_one("#amount").value = "1000.25"
                await pilot.click("#draft")
                assert captures[-1].guid is None
                await pilot.click("#manual")
                assert app.focused.id == "source"
                app.focused.value = str(source)
                await pilot.press("enter")
                assert isinstance(app.screen, ConfirmDelivery)
                assert not target.exists()
                await pilot.press("escape")
            for cancel in (True, False):
                await pilot.click("#assist-sol")
                capture = captures[-1]
                if after_draft:
                    await pilot.click("#reviewed")
                    app.screen.query_one("#amount").value = "1000.25"
                    await pilot.click("#draft")
                    assert capture.module == ISSUANCE
                capture._begin(dict(frameId="main", guid="A", url=capture.page.url,
                                    suggestedFilename="rhe.pdf"))
                capture._progress(dict(guid="A", state="completed", filePath=str(source)))
                await pilot.pause()
                assert isinstance(app.screen, ConfirmDelivery)
                assert "E001-82" in app.screen.prompt and "Noviembre (2026-11)" in app.screen.prompt
                assert app.focused.id == "cancel"
                assert not target.exists()
                if cancel:
                    await pilot.press("escape")
                else:
                    await pilot.press("tab", "enter")
            assert target.read_bytes() == source.read_bytes() == original
            assert log.status(period) is DeliveryStatus.SENT
            assert "Estado: Enviado." in str(app.query_one("#delivery").render())
            assert "E001-82" in str(app.query_one("#document-status").render())
            assert app.query_one("#send").disabled
            assert app.query_one("#correct").display

    asyncio.run(check())
