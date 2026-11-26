"""Quick measuring for people who do not know FreeCAD (November 2026): the pure part of ``ui.measure``.

- The size of a cabinet: its outside width, depth and height (every board, the fronts too) and three dimension lines
  to draw beside it in the 3D view, turned and moved as the cabinet stands.
- The tape measure: the point a click takes, snapped to what is near it (an end point of an edge, its
  middle, a point on an edge, a point on a face), and what the distance between two points reads: its length, how much
  along X, Y and Z, and the axis it runs along.
- The axis lock (November 2026): the second point held on the line through the first one along X, Y or Z, so only
  that one direction is measured (``locked``, ``dominant``, ``axis_guide``).
"""
from dataclasses import dataclass
import math
from typing import Callable, Iterable

from mobilya import units
from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr

OFFSET = 80.0               # mm: a dimension line stands this far from the cabinet
SNAP_PX = 12.0              # pixels: how near the cursor an end point or a middle must be to be taken
ALONG_MM = 0.05             # a distance runs along an axis when it moves less than this along the other two
KINDS = {"end": "End point", "middle": "Middle", "edge": "On edge", "face": "On face"}
COLOURS = {"end": (0.10, 0.65, 0.20), "middle": (0.05, 0.70, 0.80), "edge": (0.85, 0.15, 0.15),
           "face": (0.15, 0.35, 0.85)}
AXIS_COLOURS = {"X": (0.85, 0.15, 0.15), "Y": (0.10, 0.65, 0.20), "Z": (0.15, 0.35, 0.85), "": (0.95, 0.55, 0.10)}

Point = tuple[float, float, float]


@dataclass(frozen=True)
class Dimension:
    """A dimension line in the project's axes: from ``start`` to ``end``, its text at ``at``."""
    start: Point
    end: Point
    at: Point
    text: str
    axis: str               # "X" width, "Y" depth, "Z" height (the cabinet's own axes)


def extent(cabinet: Cabinet) -> tuple[Point, Point]:
    """The cabinet's outside box in its own axes: every board (fronts, plinth, worktop included)."""
    parts = [p for p in cabinet.parts() if not p.bought]
    low = tuple(min(p.position[i] for p in parts) for i in range(3))
    high = tuple(max(p.position[i] + p.size[i] for p in parts) for i in range(3))
    return low, high


def size(cabinet: Cabinet) -> tuple[float, float, float]:
    """(width, depth, height) outside."""
    low, high = extent(cabinet)
    return tuple(round(h - l, 1) for l, h in zip(low, high))


def world(point: Point, placement: dict | None) -> Point:
    """A cabinet's point in the project's axes (turned about Z, then moved), as FreeCAD places the cabinet."""
    placement = placement or {}
    angle = math.radians(float(placement.get("rotation", 0.0)))
    x, y, z = point
    return (x * math.cos(angle) - y * math.sin(angle) + float(placement.get("x", 0.0)),
            x * math.sin(angle) + y * math.cos(angle) + float(placement.get("y", 0.0)),
            z + float(placement.get("z", 0.0)))


def size_text(width: float, depth: float, height: float) -> str:
    return tr("Width {width} · Depth {depth} · Height {height}", width=units.size(width), depth=units.size(depth),
              height=units.size(height)) + " " + units.symbol()


def dimensions(cabinet: Cabinet, placement: dict | None) -> list[Dimension]:
    """Three dimension lines: the width under the front, the depth along the left side at the floor, the height up
    the front left corner; each OFFSET out from the cabinet."""
    (x0, y0, z0), (x1, y1, z1) = extent(cabinet)
    out = OFFSET
    lines = [
        ((x0, y0 - out, z0), (x1, y0 - out, z0), "X", tr("Width {value}", value=units.size(x1 - x0))),
        ((x0 - out, y0, z0), (x0 - out, y1, z0), "Y", tr("Depth {value}", value=units.size(y1 - y0))),
        ((x0 - out, y0 - out, z0), (x0 - out, y0 - out, z1), "Z", tr("Height {value}", value=units.size(z1 - z0))),
    ]
    result = []
    for start, end, axis, text in lines:
        middle = tuple((a + b) / 2 for a, b in zip(start, end))
        result.append(Dimension(world(start, placement), world(end, placement), world(middle, placement),
                                f"{text} {units.symbol()}", axis))
    return result


# ---------------------------------------------------------------------------------------------- the tape
def distance(a: Point, b: Point) -> float:
    return math.dist(a, b)


def along(a: Point, b: Point) -> str:
    """The axis the distance runs along exactly ("X", "Y", "Z"): the other two change by less than ALONG_MM; "" for
    none (a corner 1.5 mm lower is not "along X": the reading then gives all three)."""
    deltas = [abs(q - p) for p, q in zip(a, b)]
    if max(deltas) < ALONG_MM:
        return ""
    for index, axis in enumerate("XYZ"):
        if all(d < ALONG_MM for i, d in enumerate(deltas) if i != index):
            return axis
    return ""


def reading(a: Point, b: Point, axis: str = "") -> str:
    """"845.2 mm · X 600 · Y 0 · Z 595.3" (the length, then how much along each axis), "along X" when it does.
    November 2026: ``axis`` (the axis lock) says "along X" even for a length of 0."""
    deltas = [abs(q - p) for p, q in zip(a, b)]
    text = f"{units.size(round(distance(a, b), 1))} {units.symbol()}"
    axis = axis or along(a, b)
    if axis:
        return text + " · " + tr("along {axis}", axis=axis)
    return text + " · " + " · ".join(f"{name} {units.size(round(value, 1))}" for name, value in zip("XYZ", deltas))


def label(a: Point, b: Point, locked_axis: str = "") -> str:
    """The short text drawn on the tape: the length (and the axis it runs along). November 2026: with the axis lock
    on, "(X locked)"."""
    length = f"{units.size(round(distance(a, b), 1))} {units.symbol()}"
    if locked_axis:
        return f"{length} ({tr('{axis} locked', axis=locked_axis)})"
    axis = along(a, b)
    return length + (f" ({axis})" if axis else "")


# ---------------------------------------------------------------------------------------------- the axis lock
AXES = "XYZ"


def locked(a: Point, b: Point, axis: str) -> Point:
    """``b`` held on the line through ``a`` along ``axis``: it keeps only its own ``axis`` coordinate (the point of
    that line nearest to ``b``); ``b`` itself for no axis."""
    if not axis or axis not in AXES:
        return tuple(b)
    index = AXES.index(axis)
    return tuple(b[i] if i == index else a[i] for i in range(3))


def dominant(a: Point, b: Point) -> str:
    """The axis the tape from ``a`` to ``b`` runs most along (X before Y before Z on a tie); "" when ``b`` is ``a``."""
    deltas = [abs(q - p) for p, q in zip(a, b)]
    if max(deltas) < ALONG_MM:
        return ""
    return AXES[deltas.index(max(deltas))]


def axis_guide(a: Point, b: Point, axis: str, reach: float = 300.0) -> tuple[Point, Point]:
    """A guide line along ``axis`` through ``a``, past both ``a`` and ``b`` (held on it) by ``reach``."""
    index = AXES.index(axis)
    low, high = sorted((a[index], b[index]))
    start, end = list(a), list(a)
    start[index], end[index] = low - reach, high + reach
    return tuple(start), tuple(end)


def snap(cursor: tuple[float, float], picked: Point, ends: Iterable[Point], middles: Iterable[Point],
         edges: Iterable[Callable[[Point], Point]], on_screen: Callable[[Point], tuple[float, float]],
         kind: str = "face") -> tuple[Point, str]:
    """The point a click at ``cursor`` takes: an end point or a middle near the cursor (SNAP_PX), else
    the nearest point of an edge near it, else the picked point itself (``kind``: "face", or "edge" for a point the
    view found on an edge). ``edges`` give the nearest point of an edge to a point; ``on_screen`` a point's pixel."""
    def pixels(point: Point) -> float:
        x, y = on_screen(point)
        return math.hypot(x - cursor[0], y - cursor[1])
    for found_kind, points in (("end", ends), ("middle", middles)):
        near = [(pixels(p), p) for p in points]
        near = [item for item in near if item[0] <= SNAP_PX]
        if near:
            return min(near)[1], found_kind
    nearest = [(pixels(q), q) for q in (edge(picked) for edge in edges)]
    nearest = [item for item in nearest if item[0] <= SNAP_PX]
    if nearest:
        return min(nearest)[1], "edge"
    return picked, kind


def kind_text(kind: str) -> str:
    return tr(KINDS.get(kind, "On face"))
