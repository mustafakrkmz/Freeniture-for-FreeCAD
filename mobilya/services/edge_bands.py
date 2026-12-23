"""The workshop's edge bands (October 2026): named bands with a colour, a thickness, a width and a price per metre.

The bands live in the material catalogue (``Catalog.edge_bands``, saved with the user's prices). A board takes one band
for its banded edges through its exceptions: ``band`` (the band's code) with ``band_thickness`` (so the cut size
follows the band), and ``band_long`` / ``band_short`` (how many long and short edges are banded). A board without a
band of its own uses the default band of its band thickness.

Edges are named as on the labels: L1 (the visible long edge), L2, W1 and W2 (the ends). A part keeps a count per
direction, so one banded long edge is always L1: clicking an edge follows that rule (``toggle``).
"""
import math
import re
from dataclasses import dataclass, replace
from typing import Iterable

from mobilya.errors import FurnitureError
from mobilya.i18n import tr

EDGES = ("L1", "L2", "W1", "W2")
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
MAX_NAME = 40
CONTRAST, DARKEN = 0.12, 0.3     # a band this close to its board's colour is shown this much darker in 3D


@dataclass(frozen=True)
class EdgeBand:
    code: str                   # stable key, e.g. "EB3" (the exceptions refer to it)
    name: str                   # e.g. "Beyaz", "Antrasit", "Meşe"
    color: str = "#f4f4f2"      # #rrggbb
    thickness: float = 0.8      # mm
    width: float = 22.0         # mm
    price: float = 0.0          # per metre, in the catalogue's currency
    default: bool = False       # used for its thickness where a board has no band of its own

    def check(self) -> "EdgeBand":
        name = str(self.name or "").strip()
        if not 0 < len(name) <= MAX_NAME:
            raise FurnitureError(tr("An edge band name has 1–{count} characters.", count=MAX_NAME))
        if not COLOR.fullmatch(str(self.color)):
            raise FurnitureError(tr("Edge band {name}: the colour must be like #a0b1c2.", name=name))
        numbers = (self.thickness, self.width, self.price)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in numbers) \
                or not 0 < self.thickness <= 10 or not 0 < self.width <= 100 or self.price < 0:
            raise FurnitureError(tr("Edge band {name}: thickness 0–10 mm, width 0–100 mm and a price of zero or more.",
                                    name=name))
        return replace(self, name=name, color=self.color.lower(), thickness=float(self.thickness),
                       width=float(self.width), price=float(self.price))

    @property
    def text(self) -> str:
        """"Beyaz 0.8 mm" (the name people read in lists and on the cost table; "White 0.8 mm" in English)."""
        from mobilya.domain.material_names import shown
        return f"{shown(self.name)} {self.thickness:g} mm"

    def to_json(self) -> dict:
        return {"code": self.code, "name": self.name, "color": self.color, "thickness": self.thickness,
                "width": self.width, "price": self.price, "default": self.default}

    @classmethod
    def from_json(cls, data: dict) -> "EdgeBand":
        return cls(str(data["code"]), str(data["name"]), str(data.get("color", "#f4f4f2")),
                   float(data.get("thickness", 0.8)), float(data.get("width", 22)), float(data.get("price", 0)),
                   bool(data.get("default", False))).check()


def next_code(bands: Iterable[EdgeBand]) -> str:
    numbers = [int(match.group(1)) for band in bands if (match := re.fullmatch(r"EB(\d+)", band.code))]
    return f"EB{max(numbers, default=0) + 1}"


def find(bands: Iterable[EdgeBand], code: str) -> EdgeBand | None:
    return next((band for band in bands if band.code == code), None)


def for_part(bands: Iterable[EdgeBand], code: str, thickness: float) -> EdgeBand | None:
    """A board's band: its own (by code), else the default band of its thickness, else the first of that thickness."""
    bands = list(bands)
    own = find(bands, code) if code else None
    if own is not None:
        return own
    same = [band for band in bands if abs(band.thickness - thickness) < 1e-6]
    return next((band for band in same if band.default), same[0] if same else None)


def checked(bands: Iterable[EdgeBand]) -> list[EdgeBand]:
    """Every band checked; codes unique; at most one default per thickness (the first one stays)."""
    result, codes, defaults = [], set(), set()
    for band in bands:
        band = band.check()
        if band.code in codes or not band.code:
            raise FurnitureError(tr("Every edge band needs its own code."))
        codes.add(band.code)
        if band.default:
            if band.thickness in defaults:
                band = replace(band, default=False)
            defaults.add(band.thickness)
        result.append(band)
    return result


def without_band(bands: Iterable[EdgeBand], thicknesses: Iterable[float]) -> list[float]:
    """The thicknesses boards are banded with by the rule that no band of the list has: such boards show no colour and
    have no price."""
    have = [band.thickness for band in bands]
    return [t for t in thicknesses if not any(abs(t - h) < 1e-6 for h in have)]


def users(models: Iterable[dict], code: str) -> dict[str, list[str]]:
    """{cabinet name: the roles that have this band of their own} in the project's cabinets."""
    from mobilya.domain.cabinet import Cabinet
    found: dict[str, list[str]] = {}
    for model in models:
        try:
            cabinet = Cabinet.of(model["parameters"])
        except (KeyError, TypeError, ValueError, FurnitureError):
            continue
        roles = [o.role for o in cabinet.overrides if o.key == "band" and o.value == code]
        if roles:
            found[model["name"]] = roles
    return found


def edges_on(long_count: int, short_count: int) -> set[str]:
    """The banded edges of a board: a single band on a direction is on L1 / W1."""
    return {edge for edge, on in (("L1", long_count >= 1), ("L2", long_count >= 2), ("W1", short_count >= 1),
                                  ("W2", short_count >= 2)) if on}


def toggle(long_count: int, short_count: int, edge: str) -> tuple[int, int]:
    """The counts after clicking an edge. The first edge of a direction is always edge 1: clicking edge 2 of a bare
    direction bands both, clicking edge 1 of a fully banded one leaves edge 2's band on (as edge 1)."""
    count = long_count if edge[0] == "L" else short_count
    first = edge[1] == "1"
    if count == 0:
        count = 1 if first else 2
    elif count == 1:
        count = 0 if first else 2
    else:
        count = 1
    return (count, short_count) if edge[0] == "L" else (long_count, count)


def banded_faces(part) -> dict[str, str]:
    """{face of the board's box ("X-", "Y+", …): its band's code} for every banded edge ("" = the default band)."""
    return {axis + ("-" if end == "min" else "+"): part.band_code for axis, end in part.banded_ends()}


def shown_color(band_color: str, panel: tuple) -> tuple[float, float, float]:
    """The band's colour as the 3D view paints it (0–1 RGB): a band that would vanish on a board of nearly its own
    colour (white on white) is drawn a little darker, so a banded edge can always be told from a bare one."""
    rgb = tuple(int(band_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    if max(abs(a - b) for a, b in zip(rgb, panel[:3])) < CONTRAST:
        rgb = tuple(c * (1 - DARKEN) for c in rgb)
    return rgb


def changes(roles: Iterable[str], band: EdgeBand | None, long_count: int, short_count: int) -> list[tuple]:
    """The part exceptions that give these boards the band on these edges (no band: the edges are left bare)."""
    result = []
    for role in roles:
        result += [(role, "band_long", int(long_count)), (role, "band_short", int(short_count))]
        if band is not None and (long_count or short_count):
            result += [(role, "band", band.code), (role, "band_thickness", band.thickness)]
        else:
            result += [(role, "band", None), (role, "band_thickness", None)]
    return result
