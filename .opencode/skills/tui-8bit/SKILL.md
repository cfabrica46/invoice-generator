---
name: tui-8bit
description: Diseñar y revisar la UX de la TUI de facturación en Textual con estética pixel art de 8 bits.
---

1. Recorre el flujo con teclado: elegir mes y año, revisar PDF y destinatarios,
   actuar y cancelar. Identifica qué datos deben seguir visibles al desplazar el correo.
2. Usa `invoice_generator/tui.tcss` para la paleta y el foco. Dibuja sprites
   en una cuadrícula monoespaciada con `▀▄█`; evita emoji de ancho variable.
   Reduce primero la decoración cuando falte espacio.
3. Reserva el cian para selección, el verde para éxito, el ámbar para revisión
   y el coral para errores. Acompaña cada estado con texto. Distingue siempre
   simulación y Gmail real. Mantén Cancelar como primera acción en los diálogos.
4. Compón los datos variables como texto literal, sin interpretar markup.
   Prueba rutas largas, PDF ausente, PDF válido y registro pendiente de revisión.
5. Usa `App.run_test` con datos sintéticos en 80×24 y una ventana amplia.
   Revisa el render, el orden de Tab, el desplazamiento y Esc. Ejecuta
   `.venv/bin/python -m pytest tests/test_tui.py`. No envíes correos reales.
