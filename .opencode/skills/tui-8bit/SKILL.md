---
name: tui-8bit
description: Diseñar y revisar la UX de la TUI de facturación en Textual con estética pixel art de 8 bits.
---

1. Recorre el flujo con teclado: elegir mes y año, revisar PDF y destinatarios,
   actuar y cancelar. Identifica qué datos deben seguir visibles al desplazar el correo.
2. Consulta `docs/SPEC-TUI-DISENO.md` para la composición y la paleta.
   Usa `invoice_generator/tui.tcss` para el foco y los marcos. Dibuja sprites
   en una cuadrícula monoespaciada con `▀▄█`; evita emoji de ancho variable.
   Reduce primero la decoración cuando falte espacio.
3. Usa las paletas de `invoice_generator/tui_themes.py`. En GRIMOIRE la cinta
   granate marca el mes; en POCKET respeta los cuatro tonos LCD. Acompaña cada
   estado con texto. Distingue simulación, Gmail real y el portal real de SOL.
   Mantén Cancelar como primera acción en los diálogos.
4. Compón los datos variables como texto literal, sin interpretar markup.
   Prueba rutas largas, PDF ausente, PDF válido y registro pendiente de revisión.
5. Usa `App.run_test` con datos sintéticos en 80×24, 120×36 y 186×50.
   Revisa F2, el mes visible, Tab, el desplazamiento, R y Esc. Ejecuta
   `.venv/bin/python -m pytest tests/test_tui.py tests/test_theme_gallery.py tests/test_sol_download.py`.
   No envíes correos ni emitas recibos reales.
