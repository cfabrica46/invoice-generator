"""Shared visual choices for the operational TUI and the theme gallery."""

from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import Static


THEMES = ("GRIMOIRE", "QUEST", "COMMAND", "POCKET")
FOLIOS = "I II III IV V VI VII VIII IX X XI XII".split()


def palette(name, background, surface, text, edge, label, active, inverse, success, review, error):
    return Theme(
        name=name, background=background, surface=surface, foreground=text,
        primary=label, accent=active, success=success, warning=review, error=error,
        dark=name in ("QUEST", "COMMAND"),
        variables={
            "desk": background, "page": surface, "ink": text, "edge": edge,
            "label": label, "cursor": active, "inverse": inverse, "failure": error,
        },
    )


PALETTES = (
    palette("GRIMOIRE", "#261711", "#ECD6A4", "#352417", "#AD7741", "#782635",
            "#85293B", "#FFF1BC", "#20512D", "#763D0E", "#85172A"),
    palette("QUEST", "#101736", "#162F77", "#F8F8FF", "#BBDBFF", "#FFD681",
            "#FFE66D", "#080D30", "#89F5AD", "#FFE66D", "#FFA89F"),
    palette("COMMAND", "#000000", "#0000AA", "#FFFFFF", "#55FFFF", "#55FFFF",
            "#00AAAA", "#000000", "#55FF55", "#FFFF55", "#FFB099"),
    palette("POCKET", "#306230", "#9BBC0F", "#0F380F", "#306230", "#0F380F",
            "#0F380F", "#9BBC0F", "#0F380F", "#0F380F", "#0F380F"),
)


def saved_theme(path: Path) -> str:
    try:
        name = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return THEMES[0]
    return name if name in THEMES else THEMES[0]


class ThemePicker(ModalScreen[str | None]):
    """A modal keeps preview keystrokes away from invoice actions."""

    BINDINGS = [
        Binding("up,left", "move(-1)", "Anterior"),
        Binding("down,right", "move(1)", "Siguiente"),
        Binding("escape", "cancel", "Restaurar"),
        Binding("enter", "accept", "Aplicar"),
    ]

    def compose(self) -> ComposeResult:
        yield Static(id="theme-options")

    def on_mount(self) -> None:
        self.original = self.app.theme
        self.action_move(0)

    def action_move(self, offset: int) -> None:
        name = THEMES[(THEMES.index(self.app.theme) + offset) % len(THEMES)]
        if offset:
            self.app.apply_design(name)
        options = "    ".join(f"[reverse bold] {item} [/]" if item == name else item for item in THEMES)
        self.query_one("#theme-options", Static).update(
            f"{options}\n↑↓ Tema   Enter Aplicar   Esc Restaurar"
        )

    def action_cancel(self) -> None:
        self.app.apply_design(self.original)
        self.dismiss()

    def action_accept(self) -> None:
        self.dismiss(self.app.theme)
