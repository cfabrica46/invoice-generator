import asyncio

import pytest
from playwright.async_api import Error, async_playwright

from invoice_generator import sol_login


def test_keychain_only_uses_fixed_identifiers(monkeypatch):
    class Process:
        returncode = 0
        output = b"00000000:test:only\n"

        async def communicate(self):
            return self.output, None

    process = Process()

    async def run(*args, **kwargs):
        assert args == (
            "/usr/bin/security", "find-generic-password",
            "-s", "invoice-generator.sunat-sol", "-a", "login", "-w",
        )
        assert kwargs["stdout"] == asyncio.subprocess.PIPE
        return process

    monkeypatch.setattr(sol_login.sys, "platform", "darwin")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", run)
    assert asyncio.run(sol_login._keychain_login()) == ("00000000", "test:only")
    process.returncode = 1
    assert asyncio.run(sol_login._keychain_login()) is None
    process.returncode = 0
    for invalid in (b"", b"bad:abc", b"00000000:", b"00000000:one\ntwo"):
        process.output = invalid
        assert asyncio.run(sol_login._keychain_login()) is None


def test_login_checks_destination_before_read_and_before_submit(monkeypatch):
    login = "https://ww1.sunat.gob.pe/xssecurity/SignOnVerification.htm"
    form = """
    <form id="formauth" method="POST" action="https://ww1.sunat.gob.pe/xssecurity/signon.htm">
      <input type="hidden" name="action" value="login">
      <button type="button" id="btnPorDni" onclick="txtDni.hidden=false">DNI</button>
      <input type="text" id="txtDni" hidden>
      <input type="password" id="txtContrasena">
      <button type="button" id="btnAceptar" onclick="window.submissions++">Entrar</button>
    </form><script>window.submissions=0</script>
    """
    monkeypatch.delenv("DEBUG", raising=False)
    monkeypatch.delenv("PWDEBUG", raising=False)
    reads = []

    async def check():
        async with async_playwright() as playwright:
            try:
                browser = await playwright.chromium.launch(channel="chrome", headless=True)
            except Error as exc:
                if "not found" in str(exc):
                    pytest.skip("Chrome no está instalado")
                raise
            page = await browser.new_page()

            async def intercept(route):
                await route.fulfill(content_type="text/html", body=form)

            async def keychain():
                reads.append(True)
                return "00000000", "test:only"

            monkeypatch.setattr(sol_login, "_keychain_login", keychain)
            await page.route("**/*", intercept)
            for wrong in (login.replace("https:", "http:"), login.replace(".pe/", ".pe.test/"),
                          login + "/other"):
                await page.goto(wrong)
                await sol_login.try_sol_login(page)
                assert not reads
            await page.goto(login)
            await page.evaluate("formauth.setAttribute('action', 'https://example.invalid/')")
            await sol_login.try_sol_login(page)
            assert not reads

            async def changed_during_unlock():
                await page.evaluate("formauth.setAttribute('action', 'https://example.invalid/')")
                return await keychain()

            await page.goto(login)
            monkeypatch.setattr(sol_login, "_keychain_login", changed_during_unlock)
            await sol_login.try_sol_login(page)
            assert not await page.locator("#txtContrasena").input_value()
            assert await page.evaluate("submissions") == 0
            await page.goto(login)
            monkeypatch.setattr(sol_login, "_keychain_login", keychain)
            await sol_login.try_sol_login(page)
            await sol_login.try_sol_login(page)
            assert await page.evaluate("submissions") == 1
            assert await page.locator("#txtDni").input_value() == "00000000"
            assert await page.locator("#txtContrasena").input_value() == "test:only"
            await page.goto(login)
            await page.evaluate("""() => {
                window.verified = false;
                window.grecaptcha = {getResponse: () => window.verified};
            }""")
            pending = asyncio.create_task(sol_login.try_sol_login(page))
            await page.wait_for_function("() => !!txtContrasena.value", timeout=3000)
            assert await page.evaluate("submissions") == 0
            await page.evaluate("window.verified = true")
            await asyncio.wait_for(pending, timeout=3)
            assert await page.evaluate("submissions") == 1
            await browser.close()

    asyncio.run(check())
