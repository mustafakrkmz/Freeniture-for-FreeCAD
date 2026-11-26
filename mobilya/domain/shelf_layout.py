"""Shelf layouts (November 2026): the gaps between the shelves of a bay, from the bottom, as a short text.

A layout lists the clear gaps of one bay from the bottom, separated by spaces; a shelf stands between two gaps:

* ``=``      an equal share of the room that is left (every ``=`` of the bay gets the same);
* ``300``    a gap of exactly 300 mm;
* ``600/3``  600 mm (shelves inside included) split into 3 equal gaps, i.e. two shelves inside;
* ``=/3``    an equal share split into 3 equal gaps.

``"= = ="`` is two shelves at equal spacing (like a shelf count of 2); ``"300 = = 400"`` keeps 300 mm at the bottom
and 400 mm at the top and shares the rest; ``"= 900/3"`` splits the top 900 mm into three. A layout without any
``=`` gets one at the top: ``"300 400"`` is a 300 and a 400 mm gap from the bottom and the rest above the second
shelf (written ``"300 400 ="``). Pure Python.
"""
from dataclasses import dataclass
import re

from mobilya.i18n import tr

FILL = "="
MAX_PARTS = 20                  # one token splits into at most this many gaps
MAX_GAPS = 101                  # a bay has at most 100 shelves
_TOKEN = re.compile(r"(=|\d+(?:[.,]\d+)?)(?:/(\d+))?")


@dataclass(frozen=True)
class Gap:
    """One token of a layout: ``size`` mm (None = an equal share), split into ``parts`` equal gaps."""
    size: float | None
    parts: int = 1

    @property
    def fill(self) -> bool:
        return self.size is None

    def text(self) -> str:
        size = FILL if self.size is None else f"{self.size:g}"
        return size if self.parts == 1 else f"{size}/{self.parts}"


def _error() -> ValueError:
    return ValueError(tr("A shelf layout lists the gaps from the bottom: = (an equal share), a size in mm, or "
                         "size/count to split a gap equally (e.g. 300 = = 600/2)."))


def tokens(text: str) -> tuple[Gap, ...]:
    """The tokens of one layout, with an ``=`` added at the top when it has none."""
    found = []
    for word in str(text).replace(";", " ").split():
        match = _TOKEN.fullmatch(word.strip())
        if not match:
            raise _error()
        size = None if match.group(1) == FILL else float(match.group(1).replace(",", "."))
        parts = int(match.group(2) or 1)
        if not 1 <= parts <= MAX_PARTS or (size is not None and size <= 0):
            raise _error()
        found.append(Gap(size, parts))
    if not found:
        raise _error()
    if not any(gap.fill for gap in found):
        found.append(Gap(None))
    if sum(gap.parts for gap in found) > MAX_GAPS:
        raise ValueError(tr("A bay can have at most {count} shelves.", count=MAX_GAPS - 1))
    return tuple(found)


def normalise(text: str) -> str:
    """One way to write a layout: ``" 300  =  400"`` -> ``"300 = 400"``."""
    return " ".join(gap.text() for gap in tokens(text))


def parse(value: object) -> tuple[str, ...]:
    """``"= = ;300 ="``, ``["= =", "300 ="]`` or ``()`` -> the layouts of the bays from the left, normalised."""
    if value is None or value == "":
        return ()
    if isinstance(value, str):
        items = value.split(";")
    elif isinstance(value, (list, tuple)):
        items = [str(item) for item in value]
    else:
        raise _error()
    items = [item.strip() for item in items]
    if not any(items):
        return ()
    return tuple(normalise(item) for item in items)


def shelf_count(text: str) -> int:
    return sum(gap.parts for gap in tokens(text)) - 1


def equal(count: int) -> str:
    """The layout of ``count`` shelves at equal spacing."""
    return " ".join([FILL] * (int(count) + 1))


def gap_expressions(text: str, low: str, high: str, thickness: str = "PanelThickness") -> list[str]:
    """The clear gaps of a bay from the bottom as expressions, between ``low`` and ``high`` (the zone's faces)."""
    found = tokens(text)
    fixed = [gap.size for gap in found if not gap.fill]
    fills = sum(1 for gap in found if gap.fill)
    used = f" - {' - '.join(_mm(size) for size in fixed)}" if fixed else ""
    share = f"(({high} - {low} - {len(found) - 1}*{thickness}{used})/{fills})"
    result = []
    for gap in found:
        outer = share if gap.fill else _mm(gap.size)
        result += [outer if gap.parts == 1 else f"(({outer} - {gap.parts - 1}*{thickness})/{gap.parts})"] * gap.parts
    return result


def gap_sizes(text: str, room: float, thickness: float) -> list[float]:
    """The clear gaps in mm of a zone ``room`` mm high (the same arithmetic as ``gap_expressions``)."""
    found = tokens(text)
    fixed = sum(gap.size for gap in found if not gap.fill)
    fills = sum(1 for gap in found if gap.fill)
    share = (room - (len(found) - 1) * thickness - fixed) / fills
    result = []
    for gap in found:
        outer = share if gap.fill else gap.size
        result += [(outer - (gap.parts - 1) * thickness) / gap.parts] * gap.parts
    return result


def split(text: str, index: int, parts: int) -> str:
    """The layout with token ``index`` split into ``parts`` equal gaps (1 joins it back into one)."""
    found = list(tokens(text))
    found[index] = Gap(found[index].size, max(1, min(MAX_PARTS, int(parts))))
    return " ".join(gap.text() for gap in found)


def _mm(value: float) -> str:
    return f"{value:g} mm"
