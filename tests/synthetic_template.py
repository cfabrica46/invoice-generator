"""Builds a synthetic invoice template with the same form fields and layout as the real one."""
from pathlib import Path

import pymupdf

LABEL = (110, 110, 110)

# (field name, rect in top-origin points, font, size, multiline)
FIELDS = [
    ("UX design", (111.7, 252.4, 485.6, 278.7), "Helv", 10, False),
    ("Nombre Completo", (423.0, 41.2, 577.9, 59.2), "HeBo", 9, False),
    ("Dirección", (423.2, 62.3, 578.1, 99.6), "Helv", 9, True),
    ("Monto.Monto", (491.6, 252.8, 569.6, 279.1), "Helv", 12, False),
    ("Fecha", (117.8, 144.9, 267.8, 166.9), "HeBo", 9, False),
    ("ID de Factura", (118.4, 120.8, 268.4, 142.8), "Helv", 9, False),
    ("Monto a Pagar", (492.2, 343.6, 568.3, 365.0), "HeBo", 12, False),
]


def build_template(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((40, 62), "FACTURA", fontname="hebo", fontsize=24)
    for text, x, y in [
        ("Nombre", 372, 54), ("Dirección", 368, 77), ("ID de Factura", 40, 136),
        ("Fecha", 40, 156), ("Para", 390, 138), ("Servicio", 40, 268),
        ("Monto", 560, 244),
    ]:
        page.insert_text((x, y), text, fontname="helv", fontsize=8, color=[c / 255 for c in LABEL])
    page.insert_text((423, 136), "CLIENTE SYNTHETIC SA", fontname="hebo", fontsize=9)
    page.insert_text((423, 150), "Calle Cliente 1.", fontname="helv", fontsize=8)
    page.insert_text((111.7, 244), "Descripción", fontname="hebo", fontsize=7)
    page.insert_text((408, 360), "Monto a Pagar", fontname="hebo", fontsize=10)
    page.insert_text((270, 780), "Page 1 of 1", fontname="helv", fontsize=8)
    for y in (240, 283):
        page.draw_line((36, y), (570, y), color=(0.8, 0.8, 0.8), width=0.7)
    for name, rect, font, size, multiline in FIELDS:
        widget = pymupdf.Widget()
        widget.field_name = name
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.rect = pymupdf.Rect(rect)
        widget.text_font = font
        widget.text_fontsize = size
        widget.border_width = 0
        if multiline:
            widget.field_flags = pymupdf.PDF_TX_FIELD_IS_MULTILINE
        page.add_widget(widget)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path
