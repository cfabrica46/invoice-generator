"""Optional, single-attempt SOL login using the user's macOS Keychain."""

import asyncio
import os
import re
import sys
from urllib.parse import urlsplit

from playwright.async_api import Error as BrowserError, Page


async def _keychain_login() -> tuple[str, str] | None:
    if sys.platform != "darwin":
        return None
    # One generic password, with a non-identifying account name. Never put the
    # DNI or password in argv, environment variables, log messages or config.
    try:
        process = await asyncio.create_subprocess_exec(
            "/usr/bin/security", "find-generic-password",
            "-s", "invoice-generator.sunat-sol", "-a", "login", "-w",
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            output, _ = await process.communicate()
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        if process.returncode:
            return None
        dni, _, password = output.decode().removesuffix("\n").partition(":")
    except (OSError, UnicodeDecodeError):
        return None
    if re.fullmatch(r"[0-9]{8}", dni) and 1 <= len(password) <= 12 and password.isprintable():
        return dni, password
    return None


# Check the same document again after the user grants Keychain access. A
# navigation invalidates the form handle rather than retargeting the new page.
_LOGIN = """
(form, credentials) => {
    // SOL has a hidden input named "action" that shadows form.action.
    if (location.origin !== 'https://ww1.sunat.gob.pe' ||
        location.pathname !== '/xssecurity/SignOnVerification.htm' ||
        !form.isConnected || form.method !== 'post' ||
        form.getAttribute('action') !== 'https://ww1.sunat.gob.pe/xssecurity/signon.htm') return false;
    const mode = form.querySelector('#btnPorDni');
    const dni = form.querySelector('#txtDni[type=text]');
    const password = form.querySelector('#txtContrasena[type=password]');
    const submit = form.querySelector('#btnAceptar');
    if (!mode || !dni || !password || !submit || submit.hasAttribute('formaction') ||
        [mode, dni, password, submit].some(e => e.form !== form || e.disabled) ||
        dni.value || password.value || form.querySelector('#txtRuc')?.value ||
        form.querySelector('#txtUsuario')?.value) return false;
    if (!credentials) return true;
    if (!dni.getClientRects().length) mode.click();
    if (!dni.getClientRects().length || !password.getClientRects().length ||
        !submit.getClientRects().length || dni.readOnly || password.readOnly) return false;
    for (const [input, value] of [[dni, credentials[0]], [password, credentials[1]]]) {
        input.value = value;
        input.dispatchEvent(new Event('input', {bubbles: true}));
        input.dispatchEvent(new Event('change', {bubbles: true}));
    }
    if (dni.value !== credentials[0] || password.value !== credentials[1]) return false;
    return true;
}
"""

# SUNAT requires the user to complete its verification in Chrome. Only check
# whether the widget reports completion; never copy its response to Python.
_VERIFIED = """
() => {
    const widget = document.querySelector('iframe[src*="recaptcha"], [name="g-recaptcha-response"]');
    if (!widget && !window.grecaptcha) return true;
    try { return Boolean(window.grecaptcha?.getResponse()); }
    catch { return false; }
}
"""

_SUBMIT = """
form => {
    const submit = form.querySelector('#btnAceptar');
    if (form.isConnected && form.method === 'post' &&
        form.getAttribute('action') === 'https://ww1.sunat.gob.pe/xssecurity/signon.htm' &&
        submit?.form === form && !submit.hasAttribute('formaction') && !submit.disabled &&
        form.querySelector('#txtDni')?.value && form.querySelector('#txtContrasena')?.value) {
        submit.click();
    }
}
"""


async def try_sol_login(page: Page) -> None:
    url = urlsplit(page.url)
    if (url.scheme, url.netloc, url.path) != (
        "https", "ww1.sunat.gob.pe", "/xssecurity/SignOnVerification.htm"
    ):
        return
    if os.getenv("DEBUG") or os.getenv("PWDEBUG"):
        return
    try:
        await page.wait_for_load_state("load")
        form = await page.query_selector("form#formauth")
        if form is None or not await form.evaluate(_LOGIN, None):
            return
        credentials = await _keychain_login()
        if not credentials or not await form.evaluate(_LOGIN, credentials):
            return
        del credentials
        await page.wait_for_function(_VERIFIED, timeout=300_000)
        await form.evaluate(_SUBMIT)
    except BrowserError:
        # The user may already have navigated or completed login manually.
        # Don't propagate browser diagnostics containing form data.
        return
