import asyncio
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import urlsplit

import pytest
from playwright.async_api import Error, async_playwright

from invoice_generator.billing import BillingPeriod
from invoice_generator.config import RheConfig, load_rhe_config
from invoice_generator.errors import InvoiceError
from invoice_generator import sol


def test_search_includes_late_issuance_and_never_future_dates():
    today = date(2027, 1, 2)
    assert list(sol.search_ranges(BillingPeriod(2026, 11), today)) == [
        (date(2026, 11, 1), today)
    ]
    ranges = list(sol.search_ranges(BillingPeriod(2024, 2), today))
    assert ranges[0][0] == date(2024, 2, 1)
    assert ranges[-1][1] == today
    assert all(a[1] + timedelta(days=1) == b[0] for a, b in zip(ranges, ranges[1:]))
    with pytest.raises(InvoiceError, match="futuros"):
        list(sol.search_ranges(BillingPeriod(2027, 2), today))


def test_rhe_settings_and_amount(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[rhe]\nrecipient="Cliente"\ndescription="Servicio"\npayment_method="Giro"')
    assert load_rhe_config(path) == RheConfig("Cliente", "Servicio", "", "USD", "A", "Giro")
    path.write_text(path.read_text() + '\ncurrency="EUR"')
    with pytest.raises(InvoiceError, match="currency"):
        load_rhe_config(path)
    assert sol.parse_honorarios("1200.53") == Decimal("1200.53")
    for invalid in ("", "-10", "0.00", "1,250", "1.001", "NaN", "1e2"):
        with pytest.raises(InvoiceError):
            sol.parse_honorarios(invalid)


SEARCH = """
<button id="btnAvanzado">Avanzada</button><a>Por rango de fechas</a>
<input type="checkbox" id="chkRecibo">
<select id="selCod_estado"><option>EMITIDO</option></select>
<input readonly id="txtFec_desde"><input readonly id="txtFec_hasta">
<button class="datepicker-modal desde" onclick="openPicker(txtFec_desde)">Desde</button>
<button class="datepicker-modal hasta" onclick="openPicker(txtFec_hasta)">Hasta</button>
<table class="datepicker-days" id="picker" hidden>
<tr><th class="prev" onclick="changeMonth()">prev</th>
<th class="datepicker-switch" id="month"></th></tr>
<tr><td class="old day">1</td><td class="day" onclick="pick('01')">1</td>
<td class="day" onclick="pick('24')">24</td></tr></table>
<button id="enviar_avanzado" onclick="search()">Buscar</button><div id="results"></div>
<script>
let field;
function openPicker(f){
 if(document.body.classList.contains('modal-open'))return;
 document.body.classList.add('modal-open');
 field=f;month.textContent='Diciembre 2026';picker.hidden=false
}
function changeMonth(){month.textContent='Noviembre 2026'}
function pick(d){
 field.value=d+(month.textContent.startsWith('N')?'/11':'/12')+'/2026';picker.hidden=true;
 setTimeout(()=>document.body.classList.remove('modal-open'),250)
}
function search(){
 if(chkRecibo.checked && txtFec_desde.value==='01/11/2026' && txtFec_hasta.value==='24/12/2026')
 results.innerHTML='<table><tbody><tr><td><input type=submit value="E001-12"></td></tr></tbody></table>';
}
</script>"""

DRAFT = """
<input id="formaPago1" type="radio">
<select id="selTipodocide" onclick="window.initialized=true">
<option>Seleccione</option><option>SIN DOCUMENTO</option></select>
<input id="txtNombrecliente">
<button id="enviar" onclick="if(window.initialized) service.hidden=false">Continuar</button>
<div id="service" hidden>
<input type="radio" id="rbtnIndgratuito_no"><textarea id="txtMotivo"></textarea>
<textarea id="txtObservacion"></textarea><input type="radio" id="rbtnIndrenta_A">
<select id="selMediopago"><option>Depósito en Cuenta</option></select>
<select id="selMoneda"><option>SOL</option><option>DÓLAR DE NORTE AMERICA</option></select>
<input id="txtFechaEmision" readonly value="24/12/2026">
<input type="radio" checked id="rbtnIndpago_si">
<input type="radio" checked name="rbtnIndretencion" id="rbtnIndretencion_no">
<input id="txtRetencion" readonly value="0.00"><input id="txtTotal" readonly>
<input id="txtCantidad" onblur="txtTotal.value=this.value">
<button id="btnContinuarRHE" onclick="alert('Si el monto supera el límite de retención');
 btnEmitir.hidden=false">Continuar</button></div>
<button id="btnEmitir" hidden onclick="window.issued=true">Emitir recibo</button>
"""


def test_chrome_stops_at_preview_and_blocks_changed_total(monkeypatch):
    today = date(2026, 12, 24)
    monkeypatch.setattr(sol, "today_in_peru", lambda: today)
    settings = RheConfig("Cliente de prueba", "Software", "", "USD", "A", "Depósito en Cuenta")

    async def check():
        async with async_playwright() as playwright:
            try:
                browser = await playwright.chromium.launch(channel="chrome", headless=True)
            except Error as exc:
                if "not found" in str(exc):
                    pytest.skip("Chrome no está instalado")
                raise
            page = await browser.new_page()
            page.set_default_timeout(3000)
            forms = {sol.CONSULTATION: SEARCH, sol.ISSUANCE: DRAFT}

            async def intercept(route):
                body = forms.get(urlsplit(route.request.url).path, "")
                await route.fulfill(content_type="text/html; charset=utf-8", body=body)

            await page.route("**/*", intercept)
            with pytest.raises(InvoiceError, match="futuras"):
                await sol.search_receipts(page, today, today + timedelta(days=1))
            assert page.url == "about:blank"
            await sol.search_receipts(page, date(2026, 11, 1), today)
            forms[sol.CONSULTATION] = SEARCH.replace(
                '<table><tbody><tr><td><input type=submit value="E001-12"></td></tr></tbody></table>',
                "No se encontraron recibos para el período.",
            )
            await sol.search_receipts(page, date(2026, 11, 1), today)
            assert await page.get_by_text("No se encontraron recibos", exact=False).is_visible()
            await sol.prepare_draft(page, settings, Decimal("1100.25"), today)
            assert await page.locator("#txtNombrecliente").input_value() == settings.recipient
            assert await page.locator("#txtMotivo").input_value() == settings.description
            assert await page.locator("#btnEmitir").is_visible()
            assert not await page.evaluate("window.issued")
            forms[sol.ISSUANCE] = DRAFT.replace("txtTotal.value=this.value", "txtTotal.value='1.00'")
            with pytest.raises(InvoiceError, match="neto"):
                await sol.prepare_draft(page, settings, Decimal("1100.25"), today)
            assert not await page.locator("#btnEmitir").is_visible()
            await browser.close()

    asyncio.run(check())
