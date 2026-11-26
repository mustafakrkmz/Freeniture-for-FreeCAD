"""The cardboard box of a package, laid out flat (November 2026): the blank of a FEFCO slotted box, its cut lines
and creases, for a box maker's plotter or die. Pure Python.

The styles are the FEFCO code's slotted boxes (02 series), one piece with a glued manufacturer's joint:

* **0201** regular slotted container: all flaps as long as half the width, the outer ones meet in the middle;
* **0202** overlapping slotted container: the outer flaps overlap by ``overlap``;
* **0203** fully overlapping: every flap as long as the width.

The box's **inside** size is the package's outer size (the boards and the padding round them). Each panel is
measured from crease to crease: a length or width panel the inside size plus one board thickness, the depth the
inside depth plus two (the flaps fold over the board), a flap half its panel width (plus half the overlap). These are
the usual allowances of a box maker; for a die their own may be a millimetre different (the note on the drawing
says so). The flaps close the face ``length × width``; which face that is the ``opening`` says: the least board
(``auto``), the large face on top (``top``) or the smallest face (``end``, a long box loaded from its end).

The blank lies with the glue flap on the left, the panels length, width, length, width to the right, the bottom
flaps below and the top flaps above (x right, y up, mm, the lower left corner of the bottom flaps at y = 0).
"""
from dataclasses import dataclass

from mobilya.i18n import tr

STYLES = ("0201", "0202", "0203")
STYLE_NAMES = {"0201": "Regular slotted box (flaps meet)", "0202": "Overlapping flaps",
               "0203": "Fully overlapping flaps"}
# Flute: (name, board thickness mm) — the common single and double wall boards.
FLUTES = (("E", 1.5), ("B", 3.0), ("C", 4.0), ("EB", 4.5), ("BC", 7.0))
OPENINGS = ("auto", "top", "end")
GLUE_TAPER = 15.0        # mm: the glue flap's ends cut back
ASCII = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")


@dataclass(frozen=True)
class CartonOptions:
    style: str = "0201"
    flute: str = "C"
    thickness: float = 4.0          # mm, the board (from the flute; may be typed)
    glue_flap: float = 35.0         # mm, the manufacturer's joint
    overlap: float = 50.0           # mm, 0202: how far the outer flaps overlap
    opening: str = "auto"
    max_blank: float = 0.0          # mm, the longest blank the box maker makes (0 = no limit): a warning

    def check(self) -> None:
        if self.style not in STYLES:
            raise ValueError(tr("A box is FEFCO {styles}.", styles=", ".join(STYLES)))
        if self.opening not in OPENINGS:
            raise ValueError(tr("A box opens on its largest face, its smallest face or where the least board goes."))
        if not 0.5 <= self.thickness <= 15:
            raise ValueError(tr("The board of a box is 0.5 to 15 mm thick."))
        if not 15 <= self.glue_flap <= 80:
            raise ValueError(tr("The glue flap of a box is 15 to 80 mm wide."))
        if self.style == "0202" and not 0 < self.overlap <= 300:
            raise ValueError(tr("The flaps of a FEFCO 0202 box overlap by up to 300 mm."))


@dataclass(frozen=True)
class Blank:
    """One box laid flat: its inside size, the panels crease to crease, the lines to cut and to crease."""
    style: str
    inside: tuple[float, float, float]      # length, width, depth (the flaps close length × width)
    panel_length: float
    panel_width: float
    depth: float
    flap: float
    glue_flap: float
    slot: float
    cuts: tuple[tuple[tuple[float, float], ...], ...]        # closed outline(s)
    creases: tuple[tuple[float, float, float, float], ...]
    thickness: float

    @property
    def size(self) -> tuple[float, float]:
        """The blank's width and height, mm."""
        return self.glue_flap + 2 * (self.panel_length + self.panel_width), 2 * self.flap + self.depth

    @property
    def area(self) -> float:
        """m² of board the blank takes (its bounding rectangle, as it is cut from the sheet)."""
        return self.size[0] * self.size[1] / 1e6

    def panel(self, index: int) -> tuple[float, float, float, float]:
        """x, y, width, height of side panel 0 … 3 (length, width, length, width)."""
        x = self.glue_flap + (index + 1) // 2 * self.panel_length + index // 2 * self.panel_width
        return x, self.flap, self.panel_length if index % 2 == 0 else self.panel_width, self.depth


def _sides(inside: tuple[float, float, float], options: CartonOptions) -> list[tuple[float, float, float]]:
    """(length, width, depth) for each way the box may be closed; the length the longer side of the closed face."""
    a, b, c = inside
    ways = {"top": [(max(a, b), min(a, b), c)]}
    ordered = sorted(inside, reverse=True)
    ways["end"] = [(ordered[1], ordered[2], ordered[0])]
    ways["auto"] = [(max(x, y), min(x, y), z) for x, y, z in ((a, b, c), (a, c, b), (b, c, a))]
    return ways[options.opening]


def blank(inside: tuple[float, float, float], options: CartonOptions | None = None) -> Blank:
    """The blank of a box with this inside size (mm, any order for ``auto``; X, Y the footprint, Z up otherwise)."""
    options = options or CartonOptions()
    options.check()
    found = [_blank(sides, options) for sides in _sides(inside, options)]
    return min(found, key=lambda b: (round(b.area, 6), b.size[0]))


def _blank(sides: tuple[float, float, float], options: CartonOptions) -> Blank:
    t = options.thickness
    length, width, depth = sides
    pl, pw, pd = length + t, width + t, depth + 2 * t
    flap = {"0201": pw / 2, "0202": (pw + options.overlap) / 2, "0203": pw}[options.style]
    slot = max(2 * t, 4.0)
    g = options.glue_flap
    edges = [g, g + pl, g + pl + pw, g + 2 * pl + pw, g + 2 * (pl + pw)]
    top, bottom = 2 * flap + pd, 0.0
    low, high = flap, flap + pd
    # The outline, anticlockwise from the glue flap's lower crease corner: the bottom flaps, the right edge, the top
    # flaps back, the glue flap.
    taper = min(GLUE_TAPER, pd / 4)
    points: list[tuple[float, float]] = [(edges[0], low), (edges[0], bottom)]
    for k in range(1, 4):
        points += [(edges[k] - slot / 2, bottom), (edges[k] - slot / 2, low), (edges[k] + slot / 2, low),
                   (edges[k] + slot / 2, bottom)]
    points += [(edges[4], bottom), (edges[4], top)]
    for k in range(3, 0, -1):
        points += [(edges[k] + slot / 2, top), (edges[k] + slot / 2, high), (edges[k] - slot / 2, high),
                   (edges[k] - slot / 2, top)]
    points += [(edges[0], top), (edges[0], high), (0.0, high - taper), (0.0, low + taper)]
    creases = [(edges[k], low, edges[k], high) for k in range(4)]
    for y in (low, high):
        for k in range(4):
            x0 = edges[k] + (slot / 2 if k else 0.0)
            x1 = edges[k + 1] - (slot / 2 if k < 3 else 0.0)
            creases.append((x0, y, x1, y))
    rounded = tuple((round(x, 3), round(y, 3)) for x, y in points)
    return Blank(options.style, (length, width, depth), pl, pw, pd, flap, g, slot, (rounded,),
                 tuple(tuple(round(v, 3) for v in c) for c in creases), t)


def warnings(item: Blank, options: CartonOptions) -> list[str]:
    """What a box maker would not make as it is."""
    found = []
    if options.max_blank and max(item.size) > options.max_blank + 1e-6:
        found.append(tr("The blank is {size} mm long, more than the box maker's {limit} mm: a box in two pieces (two "
                        "glue joints) or a telescope box is needed.", size=f"{max(item.size):.0f}",
                        limit=f"{options.max_blank:g}"))
    if item.style == "0203" and item.flap > item.panel_length:
        found.append(tr("The flaps are longer than the box: FEFCO 0201 suits this box better."))
    return found


def flute_thickness(flute: str) -> float:
    return dict(FLUTES).get(flute, 4.0)


def box_id(project_code: str, number: int) -> str:
    """The box's code, printed as a barcode: the project's code, K and its number (``M1-K03``)."""
    return f"{project_code}-K{number:02d}" if project_code else f"K{number:02d}"


def qr_text(project: str, code: str, number: int, count: int, inside: tuple[float, float, float], weight: float,
            cabinets: tuple[str, ...], pieces: int, limit: int = 180) -> str:
    """What the box's QR code says (ASCII, short enough for a small code): the box, its size, what is in it."""
    lines = [f"FREENITURE {code}", f"{project}".translate(ASCII), f"KOLI {number}/{count}",
             "{:.0f}x{:.0f}x{:.0f} mm".format(*inside), f"{weight:.1f} kg, {pieces} parca"]
    head = "\n".join(line for line in lines if line)
    rest = ", ".join(cabinets).translate(ASCII)
    text = f"{head}\n{rest}" if rest else head
    text = "".join(ch if 32 <= ord(ch) < 127 or ch == "\n" else "?" for ch in text)
    return text if len(text) <= limit else text[:limit - 3] + "..."


__all__ = ["Blank", "CartonOptions", "FLUTES", "OPENINGS", "STYLES", "STYLE_NAMES", "blank", "box_id",
           "flute_thickness", "qr_text", "warnings"]

