import asyncio

import pytest

from invoice_generator.theme_gallery import ThemeGallery


@pytest.mark.parametrize("size", [(80, 24), (120, 36), (186, 50)])
def test_gallery_preview_and_restore(size):
    async def review():
        app = ThemeGallery()

        def screen():
            return "\n".join(line.text for line in app.screen._compositor.render_strips())

        async with app.run_test(size=size) as pilot:
            await pilot.press("left")
            for feature in ("Folio XI ", "Mensajero", "VISOR", "RESUMEN"):
                view = screen()
                assert feature in view
                assert "Noviembre 2026" in view
                assert "MAQUETA · SIMULACIÓN" in view
                assert "tesoreria@example.com" in view
                assert "Esc Restaurar" in view
                if feature in ("Folio XI ", "Mensajero"):
                    assert "Saludos cordiales." in view
                    assert "RHE: Sin PDF local" in view
                    assert "Pendiente" in view
                if feature != "RESUMEN":
                    await pilot.press("down")

            assert "Tab Ficha" in screen()
            await pilot.press("tab")
            assert "EjemploNoviembre.pdf" in screen()
            await pilot.press("enter", "tab", "down")
            assert "▶ Simular envío" in screen()
            await pilot.press("t", "down")
            assert "Folio XI " in screen()
            await pilot.press("escape")
            assert "POCKET" in screen()
            assert "▶ Simular envío" in screen()
            assert "Noviembre 2026" in screen()
            assert "T/F2 Temas" in screen()
            await pilot.press("f2")
            assert "Esc Restaurar" in screen()

    asyncio.run(review())


def test_gallery_resize_keeps_book_and_controls_in_view():
    async def resize():
        app = ThemeGallery()
        async with app.run_test(size=(186, 50)) as pilot:
            for size in ((80, 30), (120, 36), (160, 60), (80, 24)):
                await pilot.resize_terminal(*size)
                await pilot.pause()
                for key in ("down", "up"):
                    lines = app.screen._compositor.render_strips()
                    assert "Saludos cordiales." in "\n".join(line.text for line in lines)
                    assert "Esc Restaurar" in lines[-1].text
                    await pilot.press(key)

    asyncio.run(resize())
