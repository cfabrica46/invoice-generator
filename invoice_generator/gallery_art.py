"""Pixel art for the gallery. Each terminal cell holds two vertical pixels."""

from rich.text import Text


STEEL = {
    ".": "#101736", "k": "#080d20", "s": "#344569", "m": "#738eb3",
    "l": "#bcdaf1", "w": "#fff8e2", "g": "#f6bc54", "b": "#97512c",
    "r": "#8f233a", "R": "#ec4644", "p": "#ff9770", "t": "#592b2c",
}

# Plumed helm, barred visor, mantle, shoulder plates and a sealed letter.
KNIGHT = """
..................rrrrrr.......
................rRppRRRRrr.....
...............rRpRRrrrrRRr....
..............rRrtr.....rrRr...
.............kggbk........rr...
...........kkbgggbkk.......r...
.........kklwlmglmmsskk........
........klwwlmmgmlmmsssk.......
.......klwllmmmgmmmmmsssk......
.......kllmmsssgssssssssk......
......kbggggggggggggggggbk.....
......kmskkkkkkgkkkkkkksmk.....
......kmskksskkgkksskkksmk.....
.......kgllmmmsglmmmmssgk......
.......klwlmmmsgmmmmssssk......
.......klwlksksgmsksksssk......
.......kllmksksgmsksksssk......
......rtklmksksgmsksksskrr.....
....rRRrtklmmmsgmmsssskrrRRr...
...rRprrrtklmmsgmsssskrrrRpRr..
..rrrttRRrtkkmmgmsskkrrRRttrrr.
.kkllmmkkrrrtkkkkkkrrrttkkmmkk.
klwwllmmskrrrRrrrrRrrtbblwlmmmk
kwllmmmsssktttrrrrttbbgkllmmssk
kgggggggbkglmmmmmsbbggbkgggggbk
klmmsssskmlwllmmbbggbkmskmmsssk
kmmssskkmlwllmbbggbkkkkkkkkkkks
kskkkkskmlmmbbggbkkgwwwwwwwwwgk
krRRrkskllbbggbbmskwgwwwwwwwgwk
krRrrkskbbggbbmmmskwwggwrwggwwk
krRrrkbbggbbmmsssskwwwgRRRgwwwk
krRrbbggbbmmsssssskwwwwrrrwwwwk
krbbggbbmmskkssmskkgggggggggggk
kbbgbbmmmksmmssmskksmlmmssksrrk
""".strip().splitlines()

HELM = """
..........rRRRrr..
.........rRrrrRRr.
........kgbk...rr.
......klwlmmkk....
.....klwlmgmmsk...
....klwlmmgmmssk..
....klmmmmsgsssk..
...kbggggggggggbk.
...kmskkkkgkkksmk.
....kgllmmgmmmgk..
....klwmmmgmmssk..
....klmkskgskssk..
....klmkskgskssk..
...rrklmmmgmsskrr.
..rRRrklmmgmmskrRr
.kllmkrkkkgkkrrkmk
klwlmskrrrRrrkmlmk
kgggggktttttbkgggk
""".strip().splitlines()


def knight(width, height):
    image = KNIGHT if width >= 31 and height >= 17 else HELM
    size = min(width / len(image[0]), height * 2 / len(image), 2)
    cols, rows = int(len(image[0]) * size), int(len(image) * size) // 2
    portrait = Text()
    for y in range(rows):
        if y:
            portrait.append("\n")
        upper = image[int(2 * y / size)]
        lower = image[int((2 * y + 1) / size)]
        for x in range(cols):
            col = int(x / size)
            portrait.append("▀", f"{STEEL[upper[col]]} on {STEEL[lower[col]]}")
    return portrait


def skyline(width, height):
    """Dusk over the guild, with a keep silhouetted against layered hills."""
    sky = ("#111837", "#212452", "#42356b", "#844675", "#ce666b", "#ffa66e")
    tower = (
        "              ▄▄▄        ",
        "             █▀▀         ",
        "       ▄     █     ▄     ",
        "      ▄█▄   ▄█▄   ▄█▄    ",
        "     ▄███▄ ▄███▄ ▄███▄   ",
        "      █·█▄▄██·██▄▄█·█    ",
        "    ▄▄███·███████·███▄▄  ",
        "   █·███████▀▀▀██████·█  ",
        "  ██████████   █████████ ",
    )
    lines = Text()
    for y in range(height):
        if y:
            lines.append("\n")
        zone = y * 6 // height
        backdrop = sky[zone]
        row = int(y * len(tower) / height) if height < len(tower) else y - height + len(tower)
        for x in range(width):
            pos = x - width // 2 + 12
            peak = tower[row][pos] if row >= 0 and 0 <= pos < len(tower[row]) else " "
            if peak == "·":
                lines.append("▪", "#ffdc86 on #101736")
            elif peak != " ":
                lines.append(peak, f"#101736 on {backdrop}")
            elif y >= height - 1 - abs(x % 26 - 13) * height // 40:
                lines.append(" ", "on #20204a")
            elif y >= height - 2 - abs((x + 7) % 38 - 19) * height // 42:
                lines.append(" ", "on #573964")
            elif zone < 3 and (x * 17 + y * 31) % 59 == 0:
                lines.append("✦", f"#ffe4a0 on {backdrop}")
            else:
                lines.append(" ", f"on {backdrop}")
    return lines
