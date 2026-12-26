"""Interactive design studies with synthetic data, independent of billing and delivery."""

from textwrap import fill

from rich import box
from rich.align import Align
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.events import Resize
from textual.widgets import Static

from .billing import MONTH_NAMES
from .gallery_art import knight, skyline
from .tui_themes import FOLIOS, THEMES


TABS = ("Resumen", "Carta", "Acciones")
RECIPIENT = "tesoreria@example.com"
COMMANDS = ("Revisar carta", "Simular envío", "Registrar envío", "Recibo")


def two_columns(left, right, width):
    grid = Table.grid(expand=True)
    grid.add_column(width=width)
    grid.add_column(ratio=1)
    grid.add_row(left, right)
    return grid


def months(selected, highlight):
    rows = Text()
    for index, name in enumerate(MONTH_NAMES):
        if index:
            rows.append("\n")
        cursor = "▶" if index == selected else " "
        rows.append(f"{cursor} {index + 1:02} {name.upper():<10}", highlight if index == selected else "")
    return rows


def letter(month):
    return Text(
        f"Para: {RECIPIENT}\nAsunto: Factura Mes {month}\n"
        f"Adjunto: Ejemplo{month}.pdf\n\nEstimados,\n\n"
        f"Adjunto la factura correspondiente al mes de {month.lower()}."
        "\n\nSaludos cordiales."
    )


def grimoire(index, width, height):
    month = MONTH_NAMES[index]
    book_width, book_height = min(width, 122), min(height, 34)
    left = book_width // 3 - 5
    right = book_width - left - 14
    rows = book_height - 4
    ink = "#352417 on #ECD6A4"
    ruby = "bold #782635 on #ECD6A4"
    leather = "#EAB465 on #542B21"
    desk = "#D6AD60 on #261711"
    edge = "#AB7540 on #D8BC85"
    ribbon = "bold #FFF1BC on #85293B"
    contents = [Text("❖  Í N D I C E  ❖", ruby), Text("Anno 2026", ink)]
    spaced = rows >= 28
    for i, label in enumerate(MONTH_NAMES):
        if spaced:
            contents.append(Text("", ink))
        contents.append(Text(f" {FOLIOS[i]:>4}  {label:<10} ", ribbon if i == index else ink))
    contents.append(Text("─── ◆ ───", ruby))

    page = [Text(f"Folio {FOLIOS[index]}  ·  {month} 2026".center(right), ruby),
            Text("────── ❖ ──────".center(right), ruby)]
    if rows >= 21:
        page.append(Text(""))
    page.extend([Text("Factura: Disponible   RHE: Sin PDF local", ink),
                 Text("Estado: Pendiente", ruby), Text("")])
    for line in letter(month).plain.splitlines():
        page.extend(Text(part, ink) for part in fill(line, right - 2).split("\n"))
    if rows >= 22:
        page.append(Text(""))
        page.extend(Text(line.rjust(right - 4), ruby) for line in
                    (" ▄████▄ ", "█▓ ◆ ▓█", " ▀████▀ ", "  ▀  ▀  "))
    candle = ("    ▄  ", "   ▄█  ", "   ▀▀  ", "  ████ ", "  █▓██ ", "  █▓██ ", " ▄████▄", "▀▀▀▀▀▀▀")
    quill = ("       ▄█", "     ▄██▀", "    ███▀ ", "   ▄█▀   ", "  ▄▀     ", " ▄█▄     ", "█▓▓▓█    ", "▀▀▀▀▀    ")
    margin = (width - book_width) // 2
    top = (height - book_height) // 2
    art = Text()
    for y in range(height):
        if y:
            art.append("\n")
        line = y - top
        prop = line - 4
        wick = candle[prop] if margin >= 10 and 0 <= prop < len(candle) else ""
        art.append(wick.center(margin), "#FFDE82 on #261711" if prop < 3 else desk)
        if not 0 <= line < book_height:
            art.append(" " * book_width, desk)
        elif line in (0, book_height - 1):
            art.append("◆" + "═" * (book_width - 2) + "◆", leather)
        elif line in (1, book_height - 2):
            art.append("▐", leather)
            art.append("▀" * (book_width - 2) if line == 1 else "▄" * (book_width - 2), edge)
            art.append("▌", leather)
        else:
            row = line - 2
            li = row - (rows - len(contents)) // 2
            ri = row - (rows - len(page)) // 2
            entry = contents[li] if 0 <= li < len(contents) else Text("", ink)
            detail = page[ri] if 0 <= ri < len(page) else Text("", ink)
            art.append("▐", leather)
            art.append("│ ", edge)
            art.append(entry.plain.center(left), entry.style)
            art.append(" ░▓", edge)
            art.append("│" if row % 3 else "▪", leather)
            art.append("▓░ ", edge)
            padding = 3 if right >= 64 and not detail.plain.startswith(" ") else 0
            art.append((" " * padding + detail.plain).ljust(right), detail.style or ink)
            art.append("  │", edge)
            art.append("▌", leather)
        prop = line - book_height + 11
        feather = quill[prop] if margin >= 10 and 0 <= prop < len(quill) else ""
        art.append(feather.center(width - margin - book_width), "#ECD6A4 on #261711")
    return art


def command_list(selected, highlight):
    menu = Text()
    for i, label in enumerate(COMMANDS):
        if i:
            menu.append("\n")
        menu.append(("▶ " if i == selected else "  ") + label, highlight if i == selected else "")
    return menu


def quest(index, width, height, selected):
    month = MONTH_NAMES[index]
    scene_height = min(14, height - 26) if height >= 32 else 0
    frame_width = min(width, 126)
    panel_space = height - scene_height
    height = min(panel_space, 32)
    side = min(frame_width - 50, max(24, frame_width // 3))
    window = dict(style="#F8F8FF on #162F77", border_style="#BBDBFF", box=box.DOUBLE)
    portrait = knight(side - 4, height - 9)
    hero = Panel(Align.center(portrait, vertical="middle"), subtitle="Mensajero",
                 height=height - 7, style="#F8F8FF on #101736",
                 border_style="#FFD681", box=box.DOUBLE)
    menu = command_list(selected, "bold #FFE66D")
    commands = Panel(menu, title="Comandos", height=7, **window)
    stats = Panel(
        Text.from_markup("[bold #FFE66D]Pendiente[/]\nFactura: Disponible\nRHE: Sin PDF local"),
        title=f"◀ {month} 2026 ▶", height=5, **window,
    )
    mail = Panel(letter(month), title="Carta", height=height - 5,
                 padding=(2, 3) if height >= 26 else (0, 1), **window)
    layout = two_columns(Group(hero, commands), Group(stats, mail), side)
    layout.width = frame_width
    panels = Align.center(layout, style="on #101736", height=panel_space, vertical="middle")
    if scene_height:
        return Group(skyline(width, scene_height), panels)
    return panels


def command(index, height):
    month = MONTH_NAMES[index]
    window = dict(style="#FFFFFF on #0000AA", border_style="#55FFFF",
                  box=box.DOUBLE, height=height)
    directory = Panel(
        months(index, "bold #000000 on #00AAAA"),
        title=r"C:\FACTURAS\2026", subtitle="12 períodos", **window,
    )
    viewer = Text()
    viewer.append(f"PERÍODO   {month} 2026\n", "#FFFF55")
    viewer.append("FACTURA   Disponible\nRHE       Sin PDF local\nESTADO    Pendiente\n", "#FFFFFF")
    viewer.append("──────────────────────────────────────────\n", "#55FFFF")
    viewer.append_text(letter(month))
    return two_columns(directory, Panel(viewer, title="VISOR", **window), 23)


def pocket(index, height, tab, selected):
    month = MONTH_NAMES[index]
    ink, shadow, shade, lcd = "#0F380F", "#306230", "#8BAC0F", "#9BBC0F"
    tabs = Text()
    for i, label in enumerate(TABS):
        tabs.append(f"  {label.upper()}  ", f"{lcd} on {ink}" if tab == i else f"{ink} on {shade}")
    if tab == 0:
        body = Text("    ▄██████▄\n    █▀▀▀▀▀▀█   Factura: Disponible\n"
                    "    █ ▀▀▀▀ █   RHE: Sin PDF local\n    █ ▀▀▀  █\n"
                    "    ▀▀▀▀▀▀▀▀   Estado: Pendiente\n\n"
                    f"    Para: {RECIPIENT}")
    elif tab == 1:
        body = letter(month)
    else:
        body = command_list(selected, f"{lcd} on {ink}")
    return Panel(
        Group(Align.center(tabs), Align.center(body, vertical="middle", height=height - 3)),
        title=f"◀ {month} 2026 ▶", subtitle=f" {tab + 1} / 3 ", height=height,
        style=f"{ink} on {lcd}", border_style=shadow, box=box.HEAVY,
    )


class ThemeGallery(App[None]):
    TITLE = "Galería de temas · Datos ficticios"
    # The scene already fills the viewport. A transient scrollbar during resize
    # would steal two columns and wrap every row of the book.
    CSS = "Screen { overflow: hidden; } #gallery { height: 100%; }"
    BINDINGS = [
        ("t,f2", "choose", "Temas"), ("escape", "cancel", "Cancelar"),
        ("enter", "apply", "Aplicar"), ("q", "quit", "Salir"),
        ("up", "move(-1)", "Anterior"), ("down", "move(1)", "Siguiente"),
        ("left", "month(-1)", "Mes anterior"), ("right", "month(1)", "Mes siguiente"),
        Binding("tab", "page", "Pestaña", priority=True),
    ]
    selected = 0
    preview = 0
    choosing = True
    month_index = 11
    tab = 0
    cursor = 0

    def compose(self) -> ComposeResult:
        yield Static(id="gallery")

    def on_resize(self, event: Resize) -> None:
        self.draw_gallery(event.size)

    def on_mount(self) -> None:
        self.draw_gallery()

    def draw_gallery(self, size=None) -> None:
        width, height = size or self.size
        display = self.query_one("#gallery", Static)
        if width < 80 or height < 24:
            display.update("Amplía la terminal a 80×24 para comparar los temas. Q · Salir")
            return

        name = THEMES[self.preview]
        body_height = height - 4
        if name == "GRIMOIRE":
            base, accent = "#F2E8CE on #261711", "#FFEBB0 on #85293B"
            title = "◆ GRIMOIRE  /  Libro de cuentas"
            body = grimoire(self.month_index, width, body_height)
        elif name == "QUEST":
            base, accent = "#F8F8FF on #080D30", "#080D30 on #FFE66D"
            title = "★ QUEST  /  Gremio de mensajeros"
            body = quest(self.month_index, width, body_height, self.cursor)
        elif name == "COMMAND":
            base, accent = "#000000 on #AAAAAA", "#000000 on #00AAAA"
            title = " COMMAND   Archivo   Período   Documentos   Vista"
            body = command(self.month_index, body_height)
        else:
            base, accent = "#0F380F on #9BBC0F", "#9BBC0F on #0F380F"
            title = "▣ POCKET  /  LCD"
            body = pocket(self.month_index, body_height, self.tab, self.cursor)

        mode = "MAQUETA · SIMULACIÓN  "
        header = Text(title.ljust(width - len(mode)) + mode, style="bold " + base)
        if self.choosing:
            strip = Text(style=base)
            for i, theme in enumerate(THEMES):
                strip.append(f"  {theme}  ", accent if i == self.preview else base)
            help_text = "↑↓ Tema   Enter Aplicar   Esc Restaurar   ←→ Mes   Q Salir"
        else:
            strip = Text(f" {name}  ·  {MONTH_NAMES[self.month_index]} 2026  ·  Pendiente ", accent)
            help_text = "T/F2 Temas    ←→ Mes    Q Salir"
            if self.has_menu:
                help_text += "    ↑↓ Cursor"
            elif name == "COMMAND":
                help_text = "Visor de documentos  ·  Solo lectura"
                strip = Text(style=base)
                for key, label in ((" T/F2 ", "Temas"), (" ← ", "Anterior"), (" → ", "Siguiente"), (" Q ", "Salir")):
                    strip.append(key, "#FFFFFF on #000000")
                    strip.append(f" {label} ", accent)
        if name == "POCKET":
            help_text += "   Tab Ficha"
        strip.align("center", width)
        keys = Text(help_text, style=base)
        keys.align("center", width)
        display.update(Group(header, body, Text(" " * width, style=base), strip, keys))

    def action_choose(self) -> None:
        self.choosing = True
        self.draw_gallery()

    @property
    def has_menu(self) -> bool:
        name = THEMES[self.preview]
        return name == "QUEST" or (name == "POCKET" and self.tab == 2)

    def action_move(self, step: int) -> None:
        if self.choosing:
            self.preview = (self.preview + step) % len(THEMES)
        elif self.has_menu:
            self.cursor = (self.cursor + step) % len(COMMANDS)
        else:
            return
        self.draw_gallery()

    def action_month(self, step: int) -> None:
        self.month_index = (self.month_index + step) % 12
        self.draw_gallery()

    def action_page(self) -> None:
        if THEMES[self.preview] == "POCKET":
            self.tab = (self.tab + 1) % len(TABS)
            self.draw_gallery()

    def action_cancel(self) -> None:
        self.preview = self.selected
        self.choosing = False
        self.draw_gallery()

    def action_apply(self) -> None:
        self.selected = self.preview
        self.choosing = False
        self.draw_gallery()


if __name__ == "__main__":
    ThemeGallery().run()
