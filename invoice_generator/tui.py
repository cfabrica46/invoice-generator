import argparse
import asyncio
import sys
import webbrowser
from datetime import date
from os.path import lexists
from pathlib import Path

from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.content import Content
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Button, Input, OptionList, Static
from textual.widgets.option_list import Option

from .billing import BillingPeriod
from .config import Config, EmailConfig, load_preview_config, load_test_email_config
from .delivery import ConfirmedRejection, DeliveryLog, DeliveryStatus, SimulatedTransport, Transport
from .email_preview import build_email_preview
from .errors import InvoiceError
from .gmail import DEFAULT_OAUTH_DIR, GmailTransport
from .gallery_art import knight, skyline
from .invoice import build_invoice
from .output import output_path
from .pdf import render_invoice
from .rhe import Receipt, archive_receipt, read_receipt, receipt_path
from .send_test import send_synthetic_test
from .sol import today_in_peru
from .sol_tui import SolDialog
from .tui_themes import FOLIOS, PALETTES, ThemePicker, saved_theme


class Periods(OptionList):
    def on_resize(self) -> None:
        # QUEST and POCKET have room for only one or two months.
        self.call_after_refresh(self.scroll_to_highlight)


class Envelope(Widget):
    """El sobre se abre al leer el correo, independientemente del estado de envío."""

    opening = reactive(0.0)
    FRAMES = (
        "█▄▀▀▀▀▀▀▄█\n█ ▀▄▄▄▄▀ █\n▀▀▀▀▀▀▀▀▀▀",
        "█▀▀▀▀▀▀▀▀█\n█▀▄▄▄▄▄▄▀█\n▀▀▀▀▀▀▀▀▀▀",
        " ▄▀▀▀▀▀▀▄ \n█▄▀▀▀▀▀▀▄█\n▀▀▀▀▀▀▀▀▀▀",
        "  █▀▀▀▀█  \n█▄█▀▀▀▀█▄█\n▀▀▀▀▀▀▀▀▀▀",
    )

    def show_letter(self, reading: bool) -> None:
        target = 1.0 if reading else 0.0
        if self.app.animation_level == "full":
            self.animate("opening", target, duration=0.14, easing="linear")
        else:
            self.opening = target

    def render(self) -> str:
        return self.FRAMES[round(self.opening * (len(self.FRAMES) - 1))]


class ConfirmDelivery(ModalScreen[bool | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancelar")]

    def __init__(
        self, prompt: str, confirm_label: str = "Confirmar", alternate_label: str | None = None
    ):
        super().__init__()
        self.prompt = prompt
        self.confirm_label = confirm_label
        self.alternate_label = alternate_label

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="confirmation") as dialog:
            dialog.border_title = "◆ Confirmación"
            dialog.border_subtitle = "Esc · Cancelar"
            yield Static(self.prompt, markup=False)
            layout = Vertical if self.alternate_label else Horizontal
            with layout(classes="choices"):
                yield Button("Cancelar", id="cancel")
                yield Button(self.confirm_label, id="confirm", variant="primary")
                if self.alternate_label:
                    yield Button(self.alternate_label, id="confirm-pending")

    def on_mount(self) -> None:
        self.query_one("#cancel", Button).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "cancel":
            self.action_cancel()
        else:
            self.dismiss(event.button.id == "confirm")


class ReceiptDialog(ModalScreen[bool]):
    BINDINGS = [Binding("escape", "cancel", "Cancelar")]

    def __init__(self, period: BillingPeriod, target: Path, receipt: Receipt | None, config_path: Path):
        super().__init__()
        self.period = period
        self.target = target
        self.receipt = receipt
        self.config_path = config_path

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="confirmation") as dialog:
            dialog.border_title = "◆ Recibo por honorarios"
            dialog.border_subtitle = "Esc · Cancelar"
            yield Static(
                f"Servicio: {self.period.month_name} ({self.period})\nDestino: {self.target}",
                markup=False,
            )
            if self.receipt:
                yield Static(self._details(self.receipt), markup=False)
            else:
                yield Static(
                    "Destino ocupado. Revisa el archivo antes de importar."
                    if lexists(self.target) else
                    "Sin PDF local. Si ya emitiste el recibo, recupéralo en SOL."
                )
                yield Input(placeholder="Shift+Tab · Pega la ruta del PDF de SOL", id="source")
                yield Static(id="receipt-error", markup=False)
            with Horizontal(classes="choices"):
                yield Button("Cancelar", id="cancel")
                if self.receipt:
                    yield Button("Abrir PDF del RHE", id="open-receipt", variant="primary")
                else:
                    yield Button("Importar PDF", id="import-pdf", variant="primary")
                    yield Button("Abrir SUNAT", id="sunat")
            if not self.receipt:
                if self.period.start > today_in_peru():
                    yield Static("SOL no permite consultar fechas futuras.")
                else:
                    if not lexists(self.target):
                        yield Button("Recuperar RHE emitido en SUNAT SOL", id="recover-sol")
                    yield Button("SUNAT SOL real · Consultar PDF / preparar RHE", id="assist-sol")

    def on_mount(self) -> None:
        self.query_one("#cancel", Button).focus()

    def action_cancel(self) -> None:
        self.dismiss(False)

    @staticmethod
    def _details(receipt: Receipt) -> str:
        return (
            f"\nRHE: {receipt.number} · Emisión: {receipt.issued:%d/%m/%Y}\n"
            f"Receptor: {receipt.recipient}\n"
            f"Honorarios: {receipt.currency} {receipt.amount:,.2f}"
        )

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._review()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "cancel":
            self.action_cancel()
        elif event.button.id == "open-receipt":
            try:
                receipt = read_receipt(self.target)
                if not self.receipt or receipt.content != self.receipt.content:
                    raise InvoiceError("El RHE cambió. Cierra y vuelve a revisar el recibo.")
                if not webbrowser.open(self.target.resolve().as_uri()):
                    raise InvoiceError("No se pudo abrir el PDF local.")
            except (InvoiceError, OSError) as error:
                self.notify(str(error), severity="error", markup=False)
        elif event.button.id == "sunat":
            url = "https://www.sunat.gob.pe/ol-ti-itrheopciones/RHESunat.htm"
            if not webbrowser.open(url):
                self.query_one("#receipt-error", Static).update(f"Abre en tu navegador: {url}")
        elif event.button.id in ("assist-sol", "recover-sol"):
            self.app.push_screen(
                SolDialog(self.period, self.config_path, self.target,
                          recover_only=event.button.id == "recover-sol"),
                self._confirm_receipt,
            )
        else:
            self._review()

    def _review(self) -> None:
        source = self.query_one("#source", Input)
        try:
            if lexists(self.target):
                raise InvoiceError("Destino ocupado. No se reemplazará el archivo.")
            receipt = read_receipt(Path(source.value.strip()).expanduser())
        except InvoiceError as error:
            self.query_one("#receipt-error", Static).update(str(error))
            source.focus()
            return
        except RuntimeError:
            self.query_one("#receipt-error", Static).update("Revisa la ruta del archivo.")
            source.focus()
            return
        self._confirm_receipt(receipt)

    def _confirm_receipt(self, receipt: Receipt | None) -> None:
        if receipt is None:
            self.query_one("#source", Input).focus()
            return
        prompt = (
            f"¿Archivar para el servicio de {self.period.month_name} ({self.period})?\n"
            f"{self._details(receipt)}\n\nDestino: {self.target}"
        )
        self.app.push_screen(
            ConfirmDelivery(prompt, "Archivar"),
            lambda confirmed: self._save(receipt) if confirmed else None,
        )

    def _save(self, receipt: Receipt) -> None:
        try:
            archive_receipt(receipt, self.target)
        except InvoiceError as error:
            self.query_one("#receipt-error", Static).update(str(error))
        else:
            self.dismiss(True)


class InvoicePreviewApp(App[None]):
    TITLE = "Correo de facturación"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("left", "change_year(-1)", "Año anterior"),
        Binding("right", "change_year(1)", "Año siguiente"),
        Binding("r", "receipt", "Recibo por honorarios"),
        Binding("p", "invoice_pdf", "Abrir factura"),
        Binding("t,f2", "themes", "Temas"),
        Binding("q", "quit", "Salir"),
    ]
    CSS_PATH = "tui.tcss"

    def __init__(
        self,
        config: Config,
        email: EmailConfig,
        initial_period: BillingPeriod,
        delivery_log: DeliveryLog,
        transport: Transport | None = None,
        *,
        test_config: Path | None = None,
        gmail_error: str | None = None,
        config_path: Path = Path("config.toml"),
    ):
        super().__init__()
        self.config = config
        self.config_path = config_path
        self.email = email
        self.initial_period = initial_period
        self.year = initial_period.year
        self.delivery_log = delivery_log
        self.theme_path = delivery_log.path.with_name(".invoice-theme")
        for palette in PALETTES:
            self.register_theme(palette)
        self.theme = saved_theme(self.theme_path)
        self.transport = transport
        self.using_gmail = isinstance(transport, GmailTransport)
        self.test_config = test_config
        self.gmail_error = gmail_error
        self.sending = False

    def compose(self) -> ComposeResult:
        with Horizontal(id="banner"):
            yield Envelope(id="envelope")
            yield Static(id="title")
            yield Static(id="mode")
        yield Static(id="skyline")
        with Horizontal(id="workspace"):
            yield Static("  ▄\n ▄█\n ▀▀\n████\n█▓██\n█▓██\n▀▀▀▀", id="candle")
            with Grid(id="desk"):
                with Vertical(id="index"):
                    yield Static(id="hero")
                    yield Periods(id="periods")
                with Vertical(id="detail"):
                    yield Static(id="tabs")
                    with Vertical(id="summary"):
                        yield Static(id="delivery", markup=False)
                        yield Static(id="document-status", markup=False)
                        yield Static(id="recipient", markup=False)
                    with VerticalScroll(id="preview-pane") as pane:
                        pane.border_title = "Vista previa"
                        yield Static(id="pocket-card", markup=False)
                        yield Static(id="preview", markup=False)
                    yield Static(" ▄████▄ \n█▓ ◆ ▓█\n ▀████▀ \n  ▀  ▀  ", id="seal")
                with Horizontal(id="actions"):
                    yield Button("Generar factura", id="generate", variant="primary")
                    label = "Enviar factura" if self.using_gmail or self.gmail_error else "Simular envío"
                    yield Button(label, id="send", variant="primary", disabled=True)
                    if self.test_config is not None:
                        yield Button("Enviar prueba", id="send-test", disabled=not self.using_gmail)
                    yield Button("Registrar envío manual", id="record", disabled=True)
                    yield Button("Corregir registro", id="correct")
                    yield Button("Conciliar envío", id="reconcile")
            yield Static("       ▄█\n     ▄██▀\n    ███▀\n   ▄█▀\n  ▄▀\n ▄█▄\n█▓▓▓█\n▀▀▀▀▀", id="quill")
        with Horizontal(id="footer"):
            yield Static(id="keys")
            yield Button("R · RHE / SOL", id="receipt", tooltip="Recibo por honorarios y SUNAT")

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        if event.widget is self.focused and not isinstance(self.screen, ModalScreen):
            self._show_keys(event.widget.id)
            self.query_one(Envelope).show_letter(event.widget.id == "preview-pane")

    def _show_keys(self, focus_id: str | None) -> None:
        hint = {
            "periods": "[b]↑↓[/] Mes",
            "preview-pane": "[b]↑↓[/] Leer correo",
        }.get(focus_id, "[b]Enter[/] Activar")
        self.query_one("#keys", Static).update(
            f"{hint}  ←→ Año  Tab Foco  P PDF  T/F2 Temas  Q Salir"
        )
        self._show_pocket_page(focus_id)

    def _show_pocket_page(self, focus_id: str | None) -> None:
        pocket = self.theme == "POCKET"
        self.query_one("#preview").display = not pocket or focus_id == "preview-pane"
        card = self.query_one("#pocket-card", Static)
        card.display = pocket and focus_id != "preview-pane"
        pane = self.query_one("#preview-pane", VerticalScroll)
        if not pocket:
            pane.border_title = "Vista previa"
            return
        active = {"periods": "Resumen", "preview-pane": "Carta"}.get(focus_id, "Acciones")
        self.query_one("#tabs", Static).update("  ".join(
            f"[reverse bold] {item} [/]" if item == active else item
            for item in ("Resumen", "Carta", "Acciones")
        ))
        pane.border_title = active
        if active == "Resumen":
            card.update(" ▄██████▄\n █▀▀▀▀▀▀█   P · Abrir PDF de factura\n"
                        " █ ▀▀▀▀ █   R · Recibo y SUNAT SOL\n █ ▀▀▀  █   Tab · Leer correo\n ▀▀▀▀▀▀▀▀")
        elif active == "Acciones":
            card.update("Tab / Shift+Tab · Elegir acción\nEnter · Abrir para revisar\n"
                        "R · Consultar o archivar el RHE")
        if card.display:
            pane.scroll_home(animate=False)

    def on_mount(self) -> None:
        self._decorate(self.size)
        self._show_year(self.initial_period.month - 1)
        self.query_one("#periods", OptionList).focus()
        self._show_keys("periods")

    def on_resize(self, event: events.Resize) -> None:
        self._decorate(event.size)

    def _decorate(self, size) -> None:
        width, height = size
        quest = self.theme == "QUEST"
        book = self.theme == "GRIMOIRE"
        self.default_screen.set_class(width >= 106, "wide")
        self.query_one("#title", Static).update({
            "GRIMOIRE": "GRIMOIRE · Libro de cuentas",
            "QUEST": "QUEST · Gremio de mensajeros",
            "COMMAND": "COMMAND / FACTURAS",
            "POCKET": "POCKET · Facturas",
        }[self.theme])
        sky = self.query_one("#skyline", Static)
        sky.display = quest and height >= 36
        if sky.display:
            sky.update(skyline(width, min(14, height - 30)))
        hero = self.query_one("#hero", Static)
        hero.display = quest
        if quest:
            large = width >= 106 and height >= 30
            hero.update(knight(35, 18) if large else knight(20, 10))
        for prop in ("#candle", "#quill"):
            self.query_one(prop).display = book and width >= 150
        self.query_one("#seal").display = book and height >= 34
        self.query_one("#tabs").display = self.theme == "POCKET"

    def _month_label(self, period: BillingPeriod) -> str:
        if self.theme == "GRIMOIRE":
            return f"{FOLIOS[period.month - 1]:>4} {period.month_name}"
        if self.theme == "COMMAND":
            return f"{period.month:02d}  {period.month_name.upper()}"
        return f"{period.month:02d}  {period.month_name}"

    def action_themes(self) -> None:
        if self.sending or isinstance(self.screen, ModalScreen):
            return
        self.push_screen(ThemePicker(), self._finish_theme)

    def apply_design(self, name: str) -> None:
        if name == self.theme:
            return
        self.theme = name
        self._decorate(self.size)
        periods = self.query_one("#periods", OptionList)
        for i in range(12):
            periods.replace_option_prompt_at_index(i, self._month_label(BillingPeriod(self.year, i + 1)))
        self._show_preview(self._selected_period(), reset_scroll=False)
        focus = self.default_screen.focused
        self._show_keys(focus.id if focus else None)

    def _finish_theme(self, name: str | None) -> None:
        if name:
            try:
                self.theme_path.write_text(name + "\n", encoding="ascii")
            except OSError:
                self.notify("Tema aplicado solo a esta sesión: no se pudo guardar.", severity="warning")

    def action_invoice_pdf(self) -> None:
        if self.sending or isinstance(self.screen, ModalScreen):
            return
        preview = build_email_preview(self.config, self._selected_period())
        if preview.attachment_error:
            self.notify(preview.attachment_error, severity="warning")
            return
        try:
            opened = webbrowser.open(preview.attachment.resolve().as_uri())
        except OSError:
            opened = False
        if not opened:
            self.notify("No se pudo abrir el PDF de la factura.", severity="error")

    def _show_year(self, month_index: int) -> None:
        periods = self.query_one("#periods", OptionList)
        periods.border_title = f"◀ {self.year:04d} ▶"
        with periods.prevent(OptionList.OptionHighlighted):
            months = (BillingPeriod(self.year, month) for month in range(1, 13))
            periods.clear_options().add_options(
                Option(self._month_label(period), id=str(period))
                for period in months
            )
            periods.highlighted = month_index
        self._show_preview(BillingPeriod(self.year, month_index + 1))
        self.call_after_refresh(periods.scroll_to_highlight)

    def action_change_year(self, offset: int) -> None:
        if isinstance(self.screen, ModalScreen):
            return
        year = self.year + offset
        if 1 <= year <= 9999:
            periods = self.query_one("#periods", OptionList)
            self.year = year
            self._show_year(periods.highlighted or 0)

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        self._show_preview(BillingPeriod.parse(event.option_id))

    def _selected_period(self) -> BillingPeriod:
        periods = self.query_one("#periods", OptionList)
        return BillingPeriod(self.year, (periods.highlighted or 0) + 1)

    def _show_preview(self, period: BillingPeriod, *, reset_scroll: bool = True) -> None:
        colors = self.current_theme
        label = f"bold {colors.primary}"
        title = f"{period.month_name} {period.year} · Correo"
        if self.theme == "GRIMOIRE":
            title = f"Folio {FOLIOS[period.month - 1]} · {title}"
        self.query_one("#summary").border_title = title
        preview = build_email_preview(self.config, period)
        self._show_documents(period, preview.attachment_error, preview.attachment)
        attachment_status = preview.attachment_error or "PDF disponible."
        can_correct = False
        can_reconcile = False
        registration_error = None
        try:
            record = self.delivery_log.record(period)
        except InvoiceError as error:
            record_available = False
            registration_error = str(error)
            delivery_status, status_color = "Error de registro", colors.error
        else:
            record_available = record is None
            can_correct = record is not None and record.manual_revision is not None
            can_reconcile = record is not None and record.status is DeliveryStatus.UNVERIFIED
            delivery_status = f"Estado: {record.status if record else 'Pendiente'}."
            status_color = colors.success if record and record.status is DeliveryStatus.SENT else colors.warning
            if can_correct:
                delivery_status += " Registro manual."
            elif can_reconcile:
                delivery_status += " Reintento bloqueado."

        can_act = record_available and not self.sending
        send_available = self.transport is not None and can_act and not preview.attachment_error
        generate_button = self.query_one("#generate", Button)
        generate_button.display = not lexists(preview.attachment)
        generate_button.disabled = self.sending
        self.query_one("#send", Button).disabled = not send_available
        if self.test_config is not None:
            self.query_one("#send-test", Button).disabled = self.sending or not self.using_gmail
        record_button = self.query_one("#record", Button)
        record_button.disabled = not can_act
        record_button.display = not (can_correct or can_reconcile)
        correct_button = self.query_one("#correct", Button)
        correct_button.display = can_correct
        correct_button.disabled = self.sending
        reconcile_button = self.query_one("#reconcile", Button)
        reconcile_button.display = can_reconcile
        reconcile_button.disabled = self.sending
        if self.using_gmail:
            mode = "◆ GMAIL · REAL"
        elif self.transport is not None:
            mode = "◇ SIMULACIÓN"
        else:
            mode = "◇ MANUAL"
        self.query_one("#mode", Static).update("ENVIANDO…  " + mode if self.sending else mode)
        self.query_one("#delivery", Static).update(Content.assemble(
            (f"Período: {period}   ", label),
            (delivery_status, f"bold {status_color}"),
        ))
        recipients = self.email.recipients
        extra = f" (+{len(recipients) - 1})" if len(recipients) > 1 else ""
        self.query_one("#recipient", Static).update(Content.assemble(
            (f"Para{extra}: ", label), recipients[0],
        ))
        details = Content.assemble(
            (attachment_status, colors.error if preview.attachment_error else colors.success),
        )
        if registration_error:
            details += Content.assemble(("\n" + registration_error, colors.error))
        if self.sending:
            details += "\nSi se abre el navegador, autoriza la cuenta configurada."
        elif not send_available:
            details += " Envío no disponible."
        if self.gmail_error:
            details += f"\nGmail no disponible: {self.gmail_error}"
        self.query_one("#preview", Static).update(details + Content.assemble(
            ("\nAdjunto: ", label), str(preview.attachment),
            ("\n\nDe: ", label), self.email.sender,
            ("\nPara: ", label), ", ".join(self.email.recipients),
            ("\nAsunto: ", label), (preview.subject, "bold"),
            "\n\n", preview.body,
        ))
        if reset_scroll:
            self.query_one("#preview-pane", VerticalScroll).scroll_home(animate=False)

    def _show_documents(self, period: BillingPeriod, error: str | None, attachment: Path) -> None:
        colors = self.current_theme
        invoice = ("Disponible", colors.success)
        if error:
            if lexists(attachment):
                invoice = ("No se puede leer", colors.error)
            else:
                invoice = ("No encontrada", colors.warning)
        self.receipt = None
        target = receipt_path(self.config, period)
        status = ("Sin PDF local", colors.warning)
        if lexists(target):
            try:
                self.receipt = read_receipt(target)
            except InvoiceError:
                status = ("No se puede leer", colors.error)
            else:
                status = (f"PDF disponible · {self.receipt.number}", colors.success)
        self.query_one("#document-status", Static).update(
            Content.assemble("Factura: ", invoice, "  RHE: ", status)
        )
        self.query_one("#receipt", Button).disabled = self.sending

    def action_receipt(self) -> None:
        if self.sending or isinstance(self.screen, ModalScreen):
            return
        period = self._selected_period()
        self._show_preview(period)
        self.push_screen(
            ReceiptDialog(period, receipt_path(self.config, period), self.receipt, self.config_path),
            self._finish_receipt,
        )

    def _finish_receipt(self, saved: bool) -> None:
        period = self._selected_period()
        self._show_preview(period)
        self.query_one("#periods", OptionList).focus()
        if saved:
            self.notify(f"RHE archivado para {period}.")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        action = event.button.id
        if self.sending:
            return
        if action == "receipt":
            self.action_receipt()
            return
        if action == "send-test":
            self._confirm_test()
            return
        if action not in ("generate", "send", "record", "correct", "reconcile"):
            return
        period = self._selected_period()
        if action == "reconcile":
            self._confirm_reconciliation(period)
            return
        revision = None
        confirm_label = "Confirmar"
        if action == "generate":
            confirm_label = "Generar"
            prompt = f"¿Generar la factura de {period.month_name} ({period}) con fecha de hoy?"
        elif action == "correct":
            try:
                record = self.delivery_log.record(period)
                if record is None or record.manual_revision is None:
                    raise InvoiceError(f"No hay un registro manual que corregir para {period}.")
            except InvoiceError as error:
                self.notify(str(error), severity="error")
                self._show_preview(period)
                return
            revision = record.manual_revision
            confirm_label = "Volver a Pendiente"
            if self.transport is None or self.using_gmail:
                prompt = (
                    f"Revisa Enviados en {self.email.sender}. "
                    f"Confirma solo si sabes que el correo de {period} no se envió. "
                    "Si aún tienes dudas, cancela."
                )
            else:
                prompt = f"¿Volver a marcar {period} como Pendiente en el registro de simulación?"
        elif action == "record":
            prompt = f"¿Registrar {period} como enviado manualmente?"
            if self.transport is not None and not self.using_gmail:
                prompt += "\nSe guardará en el registro de simulación."
        elif self.using_gmail:
            confirm_label = "Enviar"
            prompt = (
                f"¿Enviar «Factura Mes {period.month_name}» ({period}) con su PDF?\n"
                f"De: {self.email.sender}\nPara: {', '.join(self.email.recipients)}"
            )
        else:
            prompt = f"¿Simular el envío de «Factura Mes {period.month_name}» ({period})?"
        self.push_screen(
            ConfirmDelivery(prompt, confirm_label),
            lambda confirmed: self._finish_confirmation(period, action, confirmed, revision),
        )

    def _finish_confirmation(
        self, period: BillingPeriod, action: str, confirmed: bool | None, revision: int | None
    ) -> None:
        if not confirmed:
            return
        if action == "send" and self.using_gmail:
            self.sending = True
            self._show_preview(period)
            self._send_via_gmail(period)
            return
        try:
            if action == "generate":
                target = output_path(self.config, period)
                if lexists(target):
                    self.notify(f"Ya existe un archivo para {period}.", severity="warning")
                else:
                    invoice = build_invoice(self.config, period, date.today())
                    render_invoice(invoice, self.config, self.config.template_path, target)
                    self.notify(f"Factura generada para {period}.")
            elif revision is not None:
                self.delivery_log.correct_manual(period, revision)
                self.notify(f"Registro corregido: {period} está Pendiente.")
            elif action == "record":
                self.delivery_log.record_manual(period)
                self.notify(f"{period} registrado como Enviado.")
            elif action == "send" and self.transport is not None:
                preview = build_email_preview(self.config, period)
                status = self.delivery_log.send(period, self.email, preview, self.transport)
                self.notify(
                    f"{period}: {status}.",
                    severity="warning" if status is DeliveryStatus.UNVERIFIED else "information",
                )
        except InvoiceError as error:
            self.notify(str(error), severity="error")
        self._show_preview(period)
        self.query_one("#periods", OptionList).focus()

    def _confirm_reconciliation(self, period: BillingPeriod) -> None:
        try:
            attempt_id = self.delivery_log.review_attempt(period)
        except InvoiceError as error:
            self.notify(str(error), severity="error")
            self._show_preview(period)
            return
        if self.transport is not None and not self.using_gmail:
            prompt = f"¿Qué resultado quieres registrar para {period} en la simulación?"
        else:
            prompt = (
                f"Revisa Enviados en {self.email.sender}.\n"
                f"Busca «Factura Mes {period.month_name}» ({period}) y comprueba "
                "los destinatarios y el adjunto. Vuelve a Pendiente solo si "
                "confirmas que no se envió. Si tienes dudas, cancela."
            )
        self.push_screen(
            ConfirmDelivery(prompt, "Marcar Enviado", "Volver a Pendiente"),
            lambda sent: self._finish_reconciliation(period, attempt_id, sent),
        )

    def _finish_reconciliation(
        self, period: BillingPeriod, attempt_id: str, sent: bool | None
    ) -> None:
        if sent is None:
            return
        try:
            self.delivery_log.reconcile(period, attempt_id, sent)
        except InvoiceError as error:
            self.notify(str(error), severity="error")
        else:
            self.notify(f"Envío conciliado: {period} está {'Enviado' if sent else 'Pendiente'}.")
        self._show_preview(period)
        self.query_one("#periods", OptionList).focus()

    def _confirm_test(self) -> None:
        if self.test_config is None or not self.using_gmail:
            return
        try:
            email = load_test_email_config(self.test_config)
        except InvoiceError as error:
            self.notify(f"{error}. Revisa [email].test_recipient.", severity="error")
            return
        prompt = (
            "¿Enviar un correo de prueba con un PDF sintético?\n"
            f"De: {email.sender}\nPara: {email.recipients[0]}"
        )
        self.push_screen(
            ConfirmDelivery(prompt, "Enviar prueba"),
            lambda confirmed: self._start_test(email) if confirmed else None,
        )

    def _start_test(self, email: EmailConfig) -> None:
        self.sending = True
        self._show_preview(self._selected_period())
        self._send_test_via_gmail(email)

    @work
    async def _send_test_via_gmail(self, email: EmailConfig) -> None:
        try:
            message_id = await asyncio.to_thread(send_synthetic_test, email, self.transport)
        except ConfirmedRejection as error:
            self.notify(f"No se envió el correo de prueba: {error}", severity="error")
        except Exception:
            self.notify(
                f"Resultado de la prueba por verificar. Revisa Enviados en {email.sender} "
                "antes de repetirla.",
                severity="warning",
            )
        else:
            self.notify(f"Gmail aceptó el correo de prueba. ID: {message_id}")
        finally:
            self.sending = False
            self._show_preview(self._selected_period())
            self.query_one("#periods", OptionList).focus()

    @work
    async def _send_via_gmail(self, period: BillingPeriod) -> None:
        try:
            preview = build_email_preview(self.config, period)
            status = await asyncio.to_thread(
                self.delivery_log.send, period, self.email, preview, self.transport
            )
        except InvoiceError as error:
            self.notify(str(error), severity="error")
        else:
            if status is DeliveryStatus.UNVERIFIED:
                self.notify(
                    f"{period}: {status}. Revisa Enviados en {self.email.sender}.",
                    severity="warning",
                )
            else:
                self.notify(f"{period}: {status}.")
        finally:
            self.sending = False
            self._show_preview(self._selected_period())
            self.query_one("#periods", OptionList).focus()

    async def action_quit(self) -> None:
        if self.sending:
            self.notify("Espera a que termine el envío antes de salir.", severity="warning")
        else:
            await super().action_quit()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Vista previa y registro del correo de facturación")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--period", help="Período inicial YYYY-MM (por defecto, el mes actual)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--simulate", action="store_true", help="Simular envíos en un registro separado")
    mode.add_argument(
        "--gmail", type=Path, metavar="DIRECTORIO_OAUTH",
        help=f"Usar otro directorio OAuth (por defecto: {DEFAULT_OAUTH_DIR})",
    )
    args = parser.parse_args(argv)
    try:
        config, email = load_preview_config(args.config)
        period = (
            BillingPeriod.parse(args.period)
            if args.period is not None
            else BillingPeriod.from_date(date.today())
        )
        gmail_error = None
        if args.simulate:
            transport = SimulatedTransport()
        elif args.gmail:
            transport = GmailTransport(args.gmail)
        else:
            try:
                transport = GmailTransport(DEFAULT_OAUTH_DIR)
            except InvoiceError as error:
                transport = None
                gmail_error = str(error)
        log_name = "invoice-delivery-simulated.sqlite3" if args.simulate else "invoice-delivery.sqlite3"
        log = DeliveryLog(args.config.resolve().with_name(log_name))
    except InvoiceError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    InvoicePreviewApp(
        config, email, period, log, transport,
        test_config=None if args.simulate else args.config,
        gmail_error=gmail_error,
        config_path=args.config,
    ).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
