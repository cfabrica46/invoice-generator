import asyncio
from os.path import lexists
from pathlib import Path

from playwright.async_api import Error as BrowserError
from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static

from .billing import BillingPeriod
from .config import load_rhe_config
from .errors import InvoiceError
from .rhe import Receipt
from .sol import (
    CONSULTATION, ISSUANCE, open_sol, parse_honorarios, prepare_draft,
    search_ranges, search_receipts, today_in_peru,
)
from .sol_download import Draft, SolDownload


class SolDialog(ModalScreen[Receipt | None]):
    BINDINGS = [Binding("escape", "cancel", "Cerrar Chrome")]

    def __init__(self, period: BillingPeriod, config_path: Path, target: Path, *,
                 recover_only: bool = False):
        super().__init__()
        self.period = period
        self.config_path = config_path
        self.target = target
        self.recover_only = recover_only
        self.request_pdf = False
        self.advance = asyncio.Event()

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="confirmation") as dialog:
            dialog.border_title = "◆ SUNAT SOL · Portal real"
            dialog.border_subtitle = "Esc · Cerrar Chrome de SOL"
            yield Static(f"Servicio: {self.period.month_name} ({self.period})")
            yield Static("Abriendo Chrome…", id="sol-status", markup=False)
            yield Input(id="amount", placeholder="Honorarios · Ej. 1234.50")
            yield Static(id="sol-error", markup=False)
            yield Button("Cancelar y cerrar Chrome", id="cancel")
            yield Button("Descargar PDF del detalle", id="download")
            yield Button("Revisé: ninguno corresponde", id="reviewed", variant="primary")
            yield Button("Preparar hasta Preliminar", id="draft", variant="primary")
            yield Button("Ya descargué el PDF · Cerrar Chrome e importar", id="manual")

    def on_mount(self) -> None:
        for selector in ("#amount", "#reviewed", "#draft", "#manual", "#download"):
            self.query_one(selector).display = False
        self.query_one("#cancel").focus()
        self._assist()

    def action_cancel(self) -> None:
        self.dismiss()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id in ("cancel", "manual"):
            self.action_cancel()
            return
        if event.button.id == "draft":
            try:
                self.amount = parse_honorarios(self.query_one("#amount", Input).value.strip())
            except InvoiceError as error:
                self.query_one("#sol-error", Static).update(str(error))
                self.query_one("#amount").focus()
                return
        self.request_pdf = event.button.id == "download"
        event.button.display = False
        self.query_one("#cancel").focus()
        self.advance.set()

    async def _wait_for(self, selector: str) -> None:
        self.advance.clear()
        self.query_one(selector).display = True
        await self.advance.wait()

    async def _capture(self, download: SolDownload, draft: Draft | None = None) -> None:
        self.query_one("#reviewed").display = False
        self.query_one("#download").display = False
        self.query_one("#manual").display = False
        self.query_one("#sol-status", Static).update(
            "Verificando el PDF de SOL… Si falla, importa la descarga manualmente "
            "o recupera el recibo en Consulta de emisores. No vuelvas a emitir."
        )
        receipt = await download.receipt(draft)
        self.dismiss(receipt)

    async def _review_results(self, download: SolDownload) -> None:
        error = self.query_one("#sol-error", Static)
        while not download.guid and not download.page.is_closed():
            self.query_one("#download").display = self.recover_only
            await self._wait_for("#reviewed")
            self.query_one("#download").display = False
            self.query_one("#reviewed").display = False
            error.update("")
            if download.guid or download.page.is_closed() or not self.request_pdf:
                return
            try:
                await download.request_pdf()
            except InvoiceError as exc:
                error.update(str(exc))
                continue
            self.advance.clear()
            if not download.guid and not download.page.is_closed():
                try:
                    await asyncio.wait_for(self.advance.wait(), timeout=15)
                except TimeoutError:
                    raise InvoiceError(
                        "No se detectó la descarga. Si Chrome guardó el PDF, impórtalo manualmente."
                    ) from None
            return

    @work
    async def _assist(self) -> None:
        status = self.query_one("#sol-status", Static)
        error = self.query_one("#sol-error", Static)
        today = today_in_peru()
        try:
            async with open_sol() as page:
                try:
                    page.on("close", lambda _: self.advance.set())
                    download = SolDownload(page, self.advance.set)
                    await download.listen()
                    for start, end in search_ranges(self.period, today):
                        dates = f"Emisión: {start:%d/%m/%Y} – {end:%d/%m/%Y}"
                        status.update(
                            f"{dates}\nAutoriza el Llavero y marca la casilla de verificación "
                            "en Chrome. Si no se rellenan los datos, inicia sesión manualmente."
                        )
                        await search_receipts(page, start, end)
                        if self.recover_only:
                            status.update(
                                f"{dates}\nRevisa los resultados en Chrome. Abre el número del "
                                "recibo y vuelve aquí para descargar su PDF. Si no corresponde "
                                "ninguno, revisa todas las páginas antes de continuar."
                            )
                        else:
                            status.update(
                                f"{dates}\nRevisa todas las páginas de resultados en Chrome. "
                                "La fecha de emisión no determina el mes del servicio.\n\n"
                                "Si ya existe, abre el número y descarga el PDF. "
                                "Espera la confirmación en la TUI. "
                                "Si tienes dudas, cancela."
                            )
                        download.module = CONSULTATION
                        await self._review_results(download)
                        if download.guid:
                            await self._capture(download)
                            return
                        download.module = ""
                        if page.is_closed():
                            raise InvoiceError("Se cerró Chrome. Vuelve a consultar en SOL.")

                    if self.recover_only:
                        status.update("Consulta terminada sin seleccionar un RHE. No se archivó ningún PDF.")
                        self.query_one("#cancel", Button).label = "Volver"
                        return
                    try:
                        settings = load_rhe_config(self.config_path)
                    except InvoiceError as exc:
                        raise InvoiceError(
                            f"{exc}\nPara preparar el borrador, configura [rhe] en "
                            f"{self.config_path} según config.example.toml."
                        ) from exc
                    status.update(
                        f"Receptor: {settings.recipient}\nSin documento · Al contado · Pago total\n"
                        f"Servicio: {settings.description}\nObservación: {settings.observation or '—'}\n"
                        f"Inciso {settings.clause} · No gratuito · {settings.currency}\n"
                        f"Fecha: {today:%d/%m/%Y} · {settings.payment_method}\n"
                        "Verifica la retención y el neto en SOL. Solo tú puedes confirmar la emisión."
                    )
                    field = self.query_one("#amount", Input)
                    field.display = True
                    field.focus()
                    await self._wait_for("#draft")
                    field.display = False
                    error.update("")
                    if page.is_closed():
                        raise InvoiceError("Se cerró Chrome. Vuelve a consultar en SOL.")
                    if lexists(self.target) or today != today_in_peru():
                        raise InvoiceError("Cambió la fecha o el archivo local. Revisa el período.")
                    status.update(
                        "Preparando el borrador. Si SOL pide acceso, autoriza el Llavero "
                        "y completa la verificación en Chrome."
                    )
                    await prepare_draft(page, settings, self.amount, today)
                    status.update(
                        "Preliminar abierta en Chrome. Revisa los datos. Si emites, descarga el PDF en esa pestaña. "
                        "Si Chrome terminó la descarga y sigues viendo este mensaje, "
                        "pulsa «Ya descargué el PDF» y pega la ruta. No vuelvas a emitir."
                    )
                    self.query_one("#cancel", Button).label = "Cerrar Chrome y volver"
                    download.module = ISSUANCE
                    await self._wait_for("#manual")
                    if download.guid:
                        draft = Draft(today, settings.recipient, settings.currency, self.amount)
                        await self._capture(download, draft)
                        return
                except InvoiceError as exc:
                    error.update(str(exc))
                except BrowserError:
                    error.update("No se pudo verificar la pantalla de SOL. Revisa Chrome y el acceso.")
                if not page.is_closed():
                    await page.wait_for_event("close", timeout=0)
                for selector in ("#reviewed", "#amount", "#draft"):
                    self.query_one(selector).display = False
                status.update(
                    "Chrome cerrado. Importa el PDF o recupera el recibo desde la consulta "
                    "sin volver a emitir."
                )
        except BrowserError:
            error.update("No se pudo iniciar o mantener Chrome. Comprueba su instalación.")
