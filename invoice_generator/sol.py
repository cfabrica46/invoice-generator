"""Assisted navigation of the official SOL forms. Issuance stays in Chrome."""

import re
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from playwright.async_api import Dialog, Page, async_playwright

from .billing import MONTH_NAMES, BillingPeriod
from .config import RheConfig
from .errors import InvoiceError
from .sol_login import try_sol_login

CONSULTATION = "/ol-ti-itrheconsemisor/consemisor.do"
ISSUANCE = "/ol-ti-itrheemision/emisionrhe.do"
NO_RESULTS = re.compile(
    r"no (?:se (?:ha[n]? )?encontr(?:aron|ó|ado)|existen?|hay) "
    r"(?:ning[uú]n[ao]? )?(?:registros?|comprobantes?|resultados?|recibos?|informaci[oó]n|datos)",
    re.I,
)


def today_in_peru() -> date:
    return datetime.now(ZoneInfo("America/Lima")).date()


def search_ranges(period: BillingPeriod, today: date):
    """Bound each search and cover late issuance, including across years."""
    start = period.start
    if start > today:
        raise InvoiceError("No se pueden consultar períodos futuros en SOL.")
    while start <= today:
        end = start + timedelta(days=min(89, (today - start).days))
        yield start, end
        if end == today:
            break
        start = end + timedelta(days=1)


def parse_honorarios(value: str) -> Decimal:
    if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,2})?", value) or Decimal(value) <= 0:
        raise InvoiceError("Ingresa un importe positivo, sin separador de miles. Ej.: 1234.50")
    return Decimal(value)


@asynccontextmanager
async def open_sol():
    async with async_playwright() as playwright:
        # Empty user_data_dir creates a temporary, isolated profile. Leave manual
        # downloads to Chrome instead of Playwright's temporary artifact store.
        context = await playwright.chromium.launch_persistent_context(
            "", channel="chrome", headless=False, no_viewport=True,
            args=["--window-size=1366,900"],
        )
        try:
            page = context.pages[0]
            page.set_default_timeout(12_000)
            yield page
        finally:
            await context.close()


async def _open_module(page: Page, path: str, ready: str) -> None:
    await page.bring_to_front()
    await page.goto("https://www.sunat.gob.pe" + path, wait_until="domcontentloaded")
    await try_sol_login(page)
    await page.locator(ready).wait_for(timeout=300_000)
    await page.wait_for_load_state("load")
    url = urlsplit(page.url)
    if url.scheme != "https" or not (url.hostname or "").endswith(".sunat.gob.pe") or url.path != path:
        raise InvoiceError("No se reconoció la pantalla oficial de SOL.")


async def _select_date(page: Page, field: str, day: date) -> None:
    trigger = page.locator(f".datepicker-modal.{field}")
    await trigger.click()
    calendar = page.locator(".datepicker-days:visible")
    title = calendar.locator(".datepicker-switch")
    # SOL reuses a Bootstrap modal for both dates. Its calendar can disappear
    # before the closing animation finishes and the second click is accepted.
    await calendar.wait_for()
    await page.locator(".modal.fade:visible:not(.in):not(.show)").first.wait_for(state="hidden")
    month, _, year = (await title.inner_text()).strip().partition(" ")
    if month.capitalize() not in MONTH_NAMES or not year.isdigit():
        raise InvoiceError("No se reconoce el calendario de SOL.")
    current = BillingPeriod(int(year), MONTH_NAMES.index(month.capitalize()) + 1)
    offset = current.months_since_year_zero - BillingPeriod.from_date(day).months_since_year_zero
    for _ in range(abs(offset)):
        await calendar.locator(".prev" if offset > 0 else ".next").click()
    if (await title.inner_text()).lower() != f"{MONTH_NAMES[day.month - 1]} {day.year}".lower():
        raise InvoiceError("El mes de SOL no coincide con la consulta.")
    await calendar.locator("td.day:not(.old):not(.new)").filter(
        has_text=re.compile(rf"^{day.day}$")
    ).click()
    await calendar.wait_for(state="hidden")
    await page.locator(".modal:visible, .modal-backdrop:visible, body.modal-open").first.wait_for(
        state="hidden"
    )


async def search_receipts(page: Page, start: date, end: date) -> None:
    if not start <= end <= today_in_peru():
        raise InvoiceError("Rango no válido. No se consultan fechas futuras.")
    await _open_module(page, CONSULTATION, "#btnAvanzado")
    await page.locator("#btnAvanzado").click()
    await page.get_by_text("Por rango de fechas", exact=True).click()
    await page.locator("#chkRecibo").check()
    await page.locator("#selCod_estado").select_option(label="EMITIDO")
    await _select_date(page, "desde", start)
    await _select_date(page, "hasta", end)
    for selector, value in (("#txtFec_desde", start), ("#txtFec_hasta", end)):
        if await page.locator(selector).input_value() != value.strftime("%d/%m/%Y"):
            raise InvoiceError("SOL no aceptó el rango de fechas.")
    await page.locator("#enviar_avanzado").click()
    # Neither login nor a failed search is evidence of an empty result.
    rows = page.locator("tbody input[type=submit]:visible")
    await rows.or_(page.get_by_text(NO_RESULTS)).first.wait_for()


async def prepare_draft(page: Page, settings: RheConfig, amount: Decimal, issued: date) -> None:
    await _open_module(page, ISSUANCE, "#formaPago1")
    await page.locator("#formaPago1").click()
    document = page.locator("#selTipodocide")
    await document.click()  # SOL initializes location fields on click, not change.
    await document.select_option(label="SIN DOCUMENTO")
    await page.locator("#txtNombrecliente").fill(settings.recipient)
    await page.locator("#enviar").filter(has_text=re.compile(r"^\s*Continuar\s*$")).click()
    await page.locator("#rbtnIndgratuito_no").check()
    await page.locator("#txtMotivo").fill(settings.description)
    await page.locator("#txtObservacion").fill(settings.observation)
    await page.locator(f"#rbtnIndrenta_{settings.clause}").check()
    await page.locator("#selMediopago").select_option(label=settings.payment_method)
    currency = "DÓLAR DE NORTE AMERICA" if settings.currency == "USD" else "SOL"
    await page.locator("#selMoneda").select_option(label=currency)
    field = page.locator("#txtCantidad")
    await field.fill(f"{amount:.2f}")
    await field.blur()
    if (
        issued != today_in_peru()
        or await page.locator("#txtFechaEmision").input_value() != issued.strftime("%d/%m/%Y")
        or not await page.locator("#rbtnIndpago_si").is_checked()
        or await page.locator("input[name=rbtnIndretencion]:visible").count() != 1
        or not await page.locator("#rbtnIndretencion_no").is_checked()
        or (await field.input_value()).replace(",", "") != f"{amount:.2f}"
        or (await page.locator("#txtTotal").input_value()).replace(",", "") != f"{amount:.2f}"
        or await page.locator("#txtRetencion").input_value() != "0.00"
    ):
        raise InvoiceError("Revisa fecha, pago, importe, retención y neto en SOL. No se avanzó.")

    async def notice(dialog: Dialog) -> None:
        if dialog.type == "alert" and re.match("Si el monto", dialog.message, re.I) and re.search(
            "retenci[oó]n", dialog.message, re.I
        ):
            await dialog.accept()
        else:
            await dialog.dismiss()

    page.on("dialog", notice)
    try:
        await page.locator("#btnContinuarRHE").filter(has_text=re.compile(r"^\s*Continuar\s*$")).click()
        await page.locator("#btnEmitir").wait_for()
    finally:
        page.remove_listener("dialog", notice)
