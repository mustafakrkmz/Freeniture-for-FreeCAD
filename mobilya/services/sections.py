"""Sections and details of a piece of furniture (November 2026): a plane through the cabinet, what it cuts, drawn.

A section is drawn on one of the cabinet's views (``services.sheets``): a vertical or horizontal line on the front,
side or top view is a plane across the cabinet (``Cut``: the axis the plane stands across, where, and the way it is
looked at). What the plane cuts is worked out from the cabinet itself, not from a CAD model, so it is exact and
immediate:

* every board it crosses, as a rectangle, with what the drilling plan takes out of it where the plane goes: grooves
  and rabbets, holes (a circle when the plane crosses a hole, a slot when it runs along one), edge profiles (the
  chamfer, radius or cove itself when the plane goes across the edge), and its edge bands;
* the fittings it crosses (handles, legs, profiles, glass…), from their solids: boxes, cylinders, cones and frustums;
* the boards and fittings beyond the plane, seen as outlines.

Every cut board carries its hatch (``domain.hatches``) from its material and, for solid wood, whether the plane goes
across or along its grain. A detail of a section is drawn larger with the measures of what it shows
(``detail_measures``). Pure Python: the drawing sheets paint what this gives.
"""
from dataclasses import dataclass, field, replace
import math
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet, CabinetPart
from mobilya.domain.hatches import fitting_hatch, material_hatch
from mobilya.i18n import tr

AXES = "XYZ"
VIEWS = ("front", "side", "top")
# The view a cut is drawn on: (u axis, v axis) of the picture, u to the right and v up.
VIEW_AXES = {"front": (0, 2), "side": (1, 2), "top": (0, 1), "left": (1, 2)}
# November 2026: the left side view (seen from -X, the projection of the three views): Y runs to the left (the front
# on the right), its u is -Y.
MIRRORED_VIEWS = frozenset({"left"})
LETTERS = "ABCDEFGHJKLMNPRSTUVWXYZ"               # no I, O or Q (they read as numbers)
EPS = 1e-6
CIRCLE_STEPS = 32


@dataclass(frozen=True)
class Cut:
    """A plane across ``axis`` at ``at`` mm (cabinet coordinates), drawn on ``view``, looked at towards +axis
    (``look`` 1) or -axis (-1)."""
    name: str
    view: str
    axis: str
    at: float
    look: int = 1


# --- what a section shows ----------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Face:
    """A cut board or fitting: its outline (u, v mm), what is taken out of it (``voids``, polygons), its hatch and
    coating, the way its grain lies in the picture ("across": the plane cuts across it, "u" or "v": along), the
    thickness direction of a board in the picture ("u", "v" or "": it lies in the plane) and its edge bands
    (rectangles)."""
    role: str
    name: str
    material: str
    outline: tuple
    hatch: str
    coating: str = ""
    grain: str = ""
    thickness: str = ""
    voids: tuple = ()
    bands: tuple = ()
    fitting: bool = False
    fills: tuple = ()           # November 2026: the fasteners in its holes (``Fill``)
    holes: tuple = ()           # December 2026: those of its voids that are drilled (nothing beyond shows through)


@dataclass(frozen=True)
class Fill:
    """A fastener drawn in a hole of a cut board, by its kind (``FASTENERS``): the hole's outline as the section
    meets it (a circle across the hole, a slot along it), the way its axis lies in the picture ("u", "v"; "" for a
    circle) and whether it is the head (a counterbore or a cam's housing)."""
    outline: tuple
    kind: str
    along: str = ""             # November 2026: "slant" for an angled hole (a pocket screw), outline[0]→[1] its axis
    head: bool = False
    symbol: Any = None          # November 2026: the fastener as a technical drawing shows it (``Symbol``)
    covered: bool = False       # … drawn by the symbol of another piece of the same hole (its counterbore's)


@dataclass(frozen=True)
class Symbol:
    """November 2026: a fastener as a technical drawing shows it in a section (ISO 128-40, ISO 6410-1). Screws, bolts,
    dowels, pins and the bought connectors are never hatched: they are drawn in view over the cut boards, at their
    own sizes (a Minifix bolt's thread, its shank and head in the Ø 8 channel, a Confirmat's Ø 7 thread over its
    Ø 5 pilot hole, a dowel with its chamfers, a shelf pin standing out of the side).

    Along its axis: ``body`` (a polygon, u v) painted the paper's colour, ``edges`` (polylines) its visible outline
    (thick; open where it goes on into the next board, so a dowel across a joint is one piece), ``roots`` the root
    lines of its thread (thin), ``limits`` where its thread ends (thick), ``axis`` its centre line (two points: thin,
    long dash and dot, run on a little past it). Seen end on: ``circle`` ((u, v), radius) thick, ``root`` the radius
    of its thread's root drawn as three quarters of a thin circle, ``recess`` "cross" (a screw head's Pozidriv) or
    "slot" (a cam); its centre lines cross."""
    kind: str
    body: tuple = ()
    edges: tuple = ()
    roots: tuple = ()
    limits: tuple = ()
    axis: tuple = ()
    circle: tuple = ()
    root: float = 0.0
    recess: str = ""


@dataclass(frozen=True)
class Seen:
    """December 2026: the half of a joint drawn in the section that lies in a board seen beyond the plane, not cut
    (the edge holes of a side seen under a top the plane cuts, its dowels drawn in it): its holes as if the plane went
    through them (``voids``, painted the paper's colour), their walls (``edges``, polylines left open at the hole's
    mouth on the board's face) and the fasteners in them (``fills``). Before, only the cut board's half was drawn."""
    role: str
    voids: tuple = ()
    edges: tuple = ()
    fills: tuple = ()


@dataclass(frozen=True)
class Note:
    """A machining the section crosses, for the detail's notes: where (u, v) and what ("Groove 8 × 10", "Ø 35")."""
    at: tuple
    text: str


@dataclass
class Section:
    cut: Cut
    faces: list = field(default_factory=list)
    beyond: list = field(default_factory=list)          # outlines (u0, v0, u1, v1) seen beyond the plane
    notes: list = field(default_factory=list)
    extras: list = field(default_factory=list)          # November 2026: fasteners in no hole (an angle connector)
    u_axis: int = 0
    v_axis: int = 2
    mirror: bool = False
    beyond_shapes: list = field(default_factory=list)   # December 2026: shaped and bent boards beyond, ((u, v), …)
    seen: list = field(default_factory=list)            # December 2026: joints' halves in boards seen beyond (Seen)

    def extent(self) -> tuple[float, float, float, float]:
        points = [p for face in self.faces for p in face.outline] + \
                 [p for box in self.beyond for p in ((box[0], box[1]), (box[2], box[3]))] + \
                 [p for outline in self.beyond_shapes for p in outline]
        if not points:
            return (0.0, 0.0, 1.0, 1.0)
        return (min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points),
                max(p[1] for p in points))


def section_axes(cut: Cut) -> tuple[int, int, bool]:
    """(u axis, v axis, u mirrored) of the picture of a section: looked at along the cut's axis, v up (the plan:
    the back up), u to the right as the viewer sees it."""
    n = AXES.index(cut.axis)
    if n == 0:          # side section: from the right the front (Y 0) is on the left
        return 1, 2, cut.look > 0
    if n == 1:          # front section: from the front X runs to the right
        return 0, 2, cut.look < 0
    return 0, 1, cut.look > 0       # plan section: from above X to the right, the back up


def _to_uv(point: Iterable[float], u: int, v: int, mirror: bool) -> tuple[float, float]:
    p = tuple(point)
    return (-p[u] if mirror else p[u], p[v])


def _rect(low: tuple, high: tuple, u: int, v: int, mirror: bool) -> tuple:
    u0, u1 = (-high[u], -low[u]) if mirror else (low[u], high[u])
    return ((u0, low[v]), (u1, low[v]), (u1, high[v]), (u0, high[v]))


def _crosses(low: float, high: float, at: float) -> bool:
    return low + EPS < at < high - EPS


def _circle(centre: tuple, radius: float) -> tuple:
    return tuple((centre[0] + radius * math.cos(2 * math.pi * k / CIRCLE_STEPS),
                  centre[1] + radius * math.sin(2 * math.pi * k / CIRCLE_STEPS)) for k in range(CIRCLE_STEPS))


def _grain(part: CabinetPart, n: int, u: int, v: int) -> str:
    if not part.grain_axis:
        return ""
    g = AXES.index(part.grain_axis)
    return "across" if g == n else "u" if g == u else "v" if g == v else ""


def _bands(part: CabinetPart, low: tuple, high: tuple, u: int, v: int, mirror: bool) -> tuple:
    """The edge bands the picture shows: a strip of the band's thickness along each banded edge in the plane."""
    result = []
    own = getattr(part, "banded", None)                 # a bound board knows its banded faces ("X-", "Z+" …)
    ends = [(f[0], "min" if f[1] == "-" else "max") for f in own if len(f) == 2] if own is not None else         part.banded_ends()
    for axis_name, end in ends if part.band_thickness else ():
        a = AXES.index(axis_name)
        if a not in (u, v):
            continue
        band_low, band_high = list(low), list(high)
        if end == "min":
            band_high[a] = low[a] + part.band_thickness
        else:
            band_low[a] = high[a] - part.band_thickness
        result.append(_rect(tuple(band_low), tuple(band_high), u, v, mirror))
    return tuple(result)


def _slice(polygon: list, axis: int, at: float) -> tuple[float, float] | None:
    """The range of the other coordinate where the line ``coordinate[axis] == at`` crosses a polygon."""
    found = []
    for (a, b) in zip(polygon, polygon[1:] + polygon[:1]):
        p, q = a[axis], b[axis]
        if abs(q - p) < EPS:
            if abs(p - at) < EPS:
                found += [a[1 - axis], b[1 - axis]]
            continue
        if min(p, q) - EPS <= at <= max(p, q) + EPS:
            k = (at - p) / (q - p)
            found.append(a[1 - axis] + k * (b[1 - axis] - a[1 - axis]))
    return (min(found), max(found)) if len(found) >= 2 and max(found) - min(found) > EPS else None


def _profile_voids(profile, part: CabinetPart, n: int, at: float, u: int, v: int, mirror: bool) -> list:
    """What an edge profile takes out of the section of its board."""
    from mobilya.domain.operations import profile_section
    pos = part.position
    t, cross = AXES.index(profile.face[0]), AXES.index(profile.edge[0])
    run = 3 - t - cross
    corner_t = (profile.low[t] if profile.face[1] == "-" else profile.high[t]) + pos[t]
    corner_c = (profile.low[cross] if profile.edge[1] == "-" else profile.high[cross]) + pos[cross]
    sign_t = 1.0 if profile.face[1] == "-" else -1.0
    sign_c = 1.0 if profile.edge[1] == "-" else -1.0
    shape = profile_section(profile.kind, profile.size)
    run_low, run_high = profile.low[run] + pos[run], profile.high[run] + pos[run]
    if n == run:
        if not run_low - EPS <= at <= run_high + EPS:
            return []
        points = []
        for c, d in shape:
            point = [0.0, 0.0, 0.0]
            point[cross], point[t], point[run] = corner_c + sign_c * c, corner_t + sign_t * d, at
            points.append(_to_uv(point, u, v, mirror))
        return [tuple(points)]
    local = (at - corner_c) * sign_c if n == cross else (at - corner_t) * sign_t
    span = _slice(shape, 0 if n == cross else 1, local)
    if span is None:
        return []
    low, high = [0.0] * 3, [0.0] * 3
    other, corner, sign = (t, corner_t, sign_t) if n == cross else (cross, corner_c, sign_c)
    ends = sorted((corner + sign * span[0], corner + sign * span[1]))
    low[other], high[other] = ends
    low[run], high[run] = run_low, run_high
    low[n], high[n] = at, at
    return [_rect(tuple(low), tuple(high), u, v, mirror)]


# November 2026: what sits in a hole of the drilling plan, drawn in the sections "as it would look": a wooden dowel,
# a screw (confirmat, pocket, box, front, hinge plate, runner screws…), a connector bolt (Minifix, Rafix), a cam
# (the Minifix or Rafix housing), a pin (shelf pins, hidden supports), a hinge cup, a metal insert. Holes left empty
# on purpose (adjustment rows, ducts, dog-bones, own holes) have none.
FASTENERS = {
    "dowel_edge": "dowel", "dowel_face": "dowel", "hinge_fixing": "dowel",
    "confirmat_through": "screw", "confirmat_pilot": "screw", "pocket": "screw", "angle_pilot": "screw",
    "hinge_screw_pilot": "screw", "hinge_plate": "screw", "box_screw": "screw", "box_pilot": "screw",
    "face_screw": "screw", "face_pilot": "screw", "filler_screw": "screw", "filler_pilot": "screw",
    "end_panel_screw": "screw", "end_panel_pilot": "screw", "back_panel_screw": "screw",
    "back_panel_pilot": "screw", "track_screw": "screw", "rail_support": "screw", "pullout_runner": "screw",
    "lift_strut": "screw", "slide_carcass": "screw", "slide_drawer": "screw", "slide_rear": "screw",
    "handle": "screw", "handle_clearance": "screw", "bifold_plate": "screw", "own_connector": "screw",
    "box_front": "screw", "box_back": "screw", "box_gallery": "dowel", "cabineo_screw": "screw",
    "cabineo_pocket": "cam",
    "cam_bolt": "bolt", "cam_channel": "bolt", "rafix_bolt": "bolt",
    "cam_housing": "cam", "rafix_housing": "cam",
    "shelf_pin": "pin", "hidden_support": "pin", "hidden_support_shelf": "pin",
    "hinge_cup": "cup", "bifold_cup": "cup", "leveller_insert": "insert", "latch_plate": "insert",
}


MINIFIX_THREAD = (3.0, 2.5)          # radius of the Minifix bolt's thread and of its root (in the Ø 5 hole)
MINIFIX_SHANK = 2.75                 # … of its shank in the Ø 8 channel
MINIFIX_HEAD = (3.75, 4.0)           # … of its head in the cam's housing, and how long it is
CONFIRMAT_THREAD = (3.5, 2.5)        # a Confirmat 7 × 50: its thread's radius over the Ø 5 pilot, and its root
SHELF_PIN_OUT = 8.0                  # how far a shelf pin stands out of the side (the shelf lies on it)
DOWEL_CHAMFER = 1.0
SCREW_ROOT = 0.8                     # an unknown screw's root: this much of its radius (ISO 6410: about 0.8 d)


def _profile(hole, kind: str, length: float) -> tuple[list, bool, bool, float]:
    """What sits in a hole along its axis: (pieces [(t0, t1, radius, root radius or 0)], t from the hole's mouth into
    the board (negative: out of it); whether its start and its end are drawn (not where it goes on into the next
    board); the chamfer at its far end)."""
    purpose, r = hole.purpose, hole.diameter / 2
    if purpose in ("cam_bolt", "rafix_bolt"):
        thread, root = MINIFIX_THREAD
        pieces = [(0.0, max(length - 1.0, 1.0), thread, min(root, r))]
        if purpose == "cam_bolt":                       # it goes on through the channel of the other board
            return pieces, False, True, 0.5
        from mobilya.domain.drilling.common import RAFIX_CENTRE      # a Rafix bolt stands out into the shelf's housing
        head, head_length = MINIFIX_HEAD
        return [(-RAFIX_CENTRE - head_length / 2, -RAFIX_CENTRE + head_length / 2, head, 0.0),
                (-RAFIX_CENTRE + head_length / 2, 0.0, MINIFIX_SHANK, 0.0)] + pieces, True, True, 0.5
    if purpose == "cam_channel":
        head, head_length = MINIFIX_HEAD
        neck = max(length - head_length, 0.0)
        return [(0.0, neck, MINIFIX_SHANK, 0.0), (neck, length, head, 0.0)], False, True, 0.0
    if purpose == "confirmat_pilot":
        thread, root = CONFIRMAT_THREAD
        return [(0.0, max(length - 2.0, 1.0), thread, min(root, r))], False, True, 1.5
    if kind == "dowel":
        end = length - 1.0 if purpose == "dowel_edge" else length
        return [(0.0, max(end, 1.0), r, 0.0)], False, True, DOWEL_CHAMFER
    if purpose == "shelf_pin":
        return [(-SHELF_PIN_OUT, max(length - 1.0, 1.0), r, 0.0)], True, True, 0.5
    if kind in ("cam", "cup"):
        return [(0.0, length, r, 0.0)], True, True, 0.0
    pieces, t = [], 0.0
    if hole.counter_diameter and hole.counter_depth:          # a head in its counterbore
        pieces.append((0.0, hole.counter_depth, hole.counter_diameter / 2, 0.0))
        t = hole.counter_depth
    if purpose == "confirmat_through":          # its head in the counterbore, its neck through the board, on into the pilot
        pieces.append((t, max(length, t + 0.5), r, 0.0))
        return pieces, True, False, 0.0
    if kind in ("screw", "bolt", "insert"):
        pieces.append((t, max(length, t + 0.5), r, r * SCREW_ROOT))
        opened = purpose.endswith("_pilot") and not t           # a pilot: the screw comes in from the next board
        return pieces, not opened, True, 0.0 if hole.through else min(1.0, r / 2)
    pieces.append((t, max(length, t + 0.5), r, 0.0))
    return pieces, True, True, 0.5


def _symbol(hole, kind: str, origin: list, axis: int, sign: float, length: float, n: int, at: float, u: int, v: int,
            mirror: bool, projected: bool) -> Symbol | None:
    """The ``Symbol`` of what sits in a straight hole where the plane meets it (``projected``: as if through its
    axis)."""
    pieces, start, end, chamfer = _profile(hole, kind, length)
    if n == axis:                                       # seen end on
        t = (at - origin[axis]) * sign
        piece = next((p for p in pieces if p[0] - EPS <= t <= p[1] + EPS), None)
        if piece is None:
            return None
        head = kind == "screw" and piece is pieces[0] and len(pieces) > 1
        return Symbol(kind, circle=(_to_uv(origin, u, v, mirror), piece[2]), root=piece[3],
                      recess="cross" if head else "slot" if kind == "cam" else "")
    other = 3 - axis - n
    off = 0.0 if projected else abs(at - origin[n])

    def width(radius: float) -> float:
        return math.sqrt(radius * radius - off * off) if off < radius - EPS else 0.0

    def point(t: float, c: float) -> tuple:
        p = list(origin)
        p[axis] = origin[axis] + sign * t
        p[other] = origin[other] + c
        p[n] = at
        return _to_uv(p, u, v, mirror)
    upper = []
    for index, (t0, t1, radius, _) in enumerate(pieces):
        w = width(radius)
        if index == len(pieces) - 1 and chamfer and w > chamfer * 1.5:
            upper += [(t0, w), (t1 - chamfer, w), (t1, w - chamfer)]
        else:
            upper += [(t0, w), (t1, w)]
    if not any(c > 0 for _, c in upper):
        return None
    lower = [(t, -c) for t, c in upper]
    up, down = [point(t, c) for t, c in upper], [point(t, c) for t, c in lower]
    body = tuple(up + down[::-1])
    if start and end:
        edges = (tuple(up + down[::-1] + up[:1]),)
    elif start:
        edges = (tuple(up[::-1] + down),)
    elif end:
        edges = (tuple(up + down[::-1]),)
    else:
        edges = (tuple(up), tuple(down))
    roots, limits = [], []
    for index, (t0, t1, radius, root) in enumerate(pieces):
        w, rw = width(radius), width(root)
        if not root or not rw or rw >= w:
            continue
        stop = t1 - (chamfer if index == len(pieces) - 1 else 0.0)
        roots += [(point(t0, rw), point(stop, rw)), (point(t0, -rw), point(stop, -rw))]
        if index > 0 or start:
            limits.append((point(t0, -w), point(t0, w)))
    shown = off < min(p[2] for p in pieces) * 0.5
    axis_line = (point(pieces[0][0], 0.0), point(pieces[-1][1], 0.0)) if shown else ()
    return Symbol(kind, body, edges, tuple(roots), tuple(limits), axis_line)


def _hole_voids(hole, part: CabinetPart, n: int, at: float, u: int, v: int,
                mirror: bool, projected: bool = False) -> tuple[list, list, list]:
    """(voids, notes, fills) of a hole of the drilling plan where the plane meets it (straight holes only);
    ``projected``: as if the plane went through the hole's axis (a joint near the plane, drawn in it)."""
    if hole.angled:
        return _angled_voids(hole, part, n, at, u, v, mirror, projected)
    axis = next((i for i in range(3) if abs(hole.direction[i]) > 0.5), None)
    if axis is None:
        return [], [], []
    kind = FASTENERS.get(hole.purpose, "")
    along = "u" if axis == u else "v" if axis == v else ""
    fills = []
    pos = part.position
    origin = [hole.origin[i] + pos[i] for i in range(3)]
    sign = 1.0 if hole.direction[axis] > 0 else -1.0
    depth = part.size[axis] if hole.through else hole.depth
    voids, notes = [], []
    pieces = [(hole.diameter, depth)]
    if hole.counter_diameter and hole.counter_depth:
        pieces.append((hole.counter_diameter, hole.counter_depth))
    for index, (diameter, length) in enumerate(pieces):
        start, end = sorted((origin[axis], origin[axis] + sign * length))
        radius = diameter / 2
        head = index == 1 or kind == "cam"
        if n == axis:
            if not start - EPS <= at <= end + EPS:
                continue
            centre = _to_uv(origin, u, v, mirror)
            voids.append(_circle(centre, radius))
            if kind:
                fills.append(Fill(voids[-1], kind, "", head))
        else:
            off = 0.0 if projected else abs(at - origin[n])
            if off >= radius - EPS:
                continue
            half = math.sqrt(radius * radius - off * off)
            low, high = list(origin), list(origin)
            low[axis], high[axis] = start, end
            other = 3 - axis - n
            low[other], high[other] = origin[other] - half, origin[other] + half
            voids.append(_rect(tuple(low), tuple(high), u, v, mirror))
            if kind:
                fills.append(Fill(voids[-1], kind, along, head))
        if voids and len(notes) == 0:
            point = list(origin)
            point[axis] = (start + end) / 2
            text = f"Ø {hole.diameter:g}" + (f" × {hole.depth:g}" if not hole.through else "")
            notes.append(Note(_to_uv(point, u, v, mirror), text))
    if fills:                                           # November 2026: drawn as a technical drawing shows it
        symbol = _symbol(hole, kind, origin, axis, sign, depth, n, at, u, v, mirror, projected)
        if symbol is not None:
            fills = [replace(fills[0], symbol=symbol)] + [replace(f, covered=True) for f in fills[1:]]
    return voids, notes, fills


POCKET_SCREW = (8.0, 3.0, 4.0, 12.0)      # a pocket screw: head Ø and length, shank Ø, how far it reaches into the host


def _slanted(p0: tuple, p1: tuple, half: float, u: int, v: int, mirror: bool) -> tuple:
    """A rectangle 2·``half`` wide from p0 to p1 (3D points), as (u, v) corners: [0]→[1] along its axis."""
    a, b = _to_uv(p0, u, v, mirror), _to_uv(p1, u, v, mirror)
    du, dv = b[0] - a[0], b[1] - a[1]
    length = math.hypot(du, dv) or 1.0
    nu, nv = -dv / length * half, du / length * half
    return ((a[0] + nu, a[1] + nv), (b[0] + nu, b[1] + nv), (b[0] - nu, b[1] - nv), (a[0] - nu, a[1] - nv))


def _angled_voids(hole, part: CabinetPart, n: int, at: float, u: int, v: int, mirror: bool,
                  projected: bool = False) -> tuple[list, list, list]:
    """November 2026: an angled hole (a pocket hole) where the plane holds its axis (or ``projected``): the hole
    slanted; for a pocket hole the screw too, its head on the pocket's floor and its shank on through the board's
    edge into the board it holds (``POCKET_SCREW``)."""
    if abs(hole.direction[n]) > 1e-6:
        return [], [], []
    pos = part.position
    origin = tuple(hole.origin[i] + pos[i] for i in range(3))
    radius = hole.diameter / 2
    off = 0.0 if projected else abs(at - origin[n])
    if off >= radius - EPS:
        return [], [], []
    half = math.sqrt(radius * radius - off * off)
    d = hole.direction
    end = tuple(origin[i] + d[i] * hole.depth for i in range(3))
    voids = [_slanted(origin, end, half, u, v, mirror)]
    fills = []
    if hole.purpose == "pocket":
        head_d, head_l, shank_d, reach = POCKET_SCREW
        exit_t = math.inf                               # where the shank leaves the board
        for i in range(3):
            if abs(d[i]) > 1e-9:
                bound = pos[i] if d[i] < 0 else pos[i] + part.size[i]
                exit_t = min(exit_t, (bound - end[i]) / d[i])
        exit_t = max(exit_t if math.isfinite(exit_t) else 0.0, 0.0)
        tip = tuple(end[i] + d[i] * (exit_t + reach) for i in range(3))
        seat = tuple(end[i] - d[i] * head_l for i in range(3))
        if off < head_d / 2:
            fills.append(Fill(_slanted(seat, end, math.sqrt((head_d / 2) ** 2 - off * off), u, v, mirror), "screw",
                              "slant", True))
        if off < shank_d / 2:
            shank = _slanted(end, tip, math.sqrt((shank_d / 2) ** 2 - off * off), u, v, mirror)
            voids.append(shank)
            fills.append(Fill(shank, "screw", "slant"))
        for fill in fills:
            if fill.outline not in voids:
                voids.append(fill.outline)
    middle = tuple((origin[i] + end[i]) / 2 for i in range(3))
    notes = [Note(_to_uv(middle, u, v, mirror), f"Ø {hole.diameter:g} × {hole.depth:g}")]
    return voids, notes, fills


ANGLE_ARM = 8.0          # an angle connector's arm goes this far past its screw
ANGLE_WALL = 3.0         # … and stands this thick off the board


def _angle_bracket(holes: list, n: int, at: float, u: int, v: int, mirror: bool) -> tuple | None:
    """November 2026: the outline (u, v) of a two-part angle connector in the inside corner of its joint, an L along
    both boards' faces, from the screws drawn of it (``holes``: (hole, part) of one joint, its pilots in both
    boards); None unless both boards' screws lie in the picture."""
    groups: dict[int, list] = {}
    for hole, part in holes:
        axis = next((i for i in range(3) if abs(hole.direction[i]) > 0.5), None)
        if axis is None or axis == n:
            return None
        origin = tuple(hole.origin[i] + part.position[i] for i in range(3))
        groups.setdefault(axis, []).append((abs(origin[n] - at), origin, hole.direction[axis]))
    if len(groups) != 2:
        return None
    (a, one), (b, other) = sorted(groups.items())
    _, origin_a, dir_a = min(one)
    _, origin_b, dir_b = min(other)
    s_a, s_b = origin_a[a], origin_b[b]                 # the two faces the arms lie on
    out_a, out_b = -math.copysign(1.0, dir_a), -math.copysign(1.0, dir_b)
    end_b = origin_a[b] + math.copysign(ANGLE_ARM, origin_a[b] - s_b)     # the arm on board A runs along b
    end_a = origin_b[a] + math.copysign(ANGLE_ARM, origin_b[a] - s_a)     # the arm on board B along a

    def point(pa: float, pb: float) -> tuple[float, float]:
        p = [0.0, 0.0, 0.0]
        p[a], p[b], p[n] = pa, pb, at
        return _to_uv(p, u, v, mirror)
    wall_a, wall_b = s_a + out_a * ANGLE_WALL, s_b + out_b * ANGLE_WALL
    return (point(s_a, s_b), point(s_a, end_b), point(wall_a, end_b), point(wall_a, wall_b), point(end_a, wall_b),
            point(end_a, s_b))


def _box(polygon) -> tuple[float, float, float, float]:
    return (min(p[0] for p in polygon), min(p[1] for p in polygon), max(p[0] for p in polygon),
            max(p[1] for p in polygon))


def _overlap(a: tuple, b: tuple) -> bool:
    return a[0] < b[2] - 0.1 and b[0] < a[2] - 0.1 and a[1] < b[3] - 0.1 and b[1] < a[3] - 0.1


JOINT_CHOICES = ("connector", "dowel", "nearest")       # which joint a section draws where several share a place
CONNECTOR_KINDS = {"cam", "bolt", "screw"}


def _rank(kinds: set, prefer: str) -> int:
    connector, dowel = bool(kinds & CONNECTOR_KINDS), "dowel" in kinds and not kinds & CONNECTOR_KINDS
    if prefer == "connector":
        return 0 if connector else 1 if dowel else 2
    if prefer == "dowel":
        return 0 if dowel else 1 if connector else 2
    return 0


def _walls(polygon, box) -> list[tuple]:
    """December 2026: the edges of a hole's outline (u, v) that are not on the board's outline ``box`` (its mouth on
    the board's face), as polylines."""
    us, vs = [p[0] for p in box], [p[1] for p in box]
    lines_u, lines_v = (min(us), max(us)), (min(vs), max(vs))

    def on_face(a: tuple, b: tuple) -> bool:
        return any(abs(a[0] - x) < 1e-3 and abs(b[0] - x) < 1e-3 for x in lines_u) or \
            any(abs(a[1] - y) < 1e-3 and abs(b[1] - y) < 1e-3 for y in lines_v)
    points = list(polygon)
    count = len(points)
    keep = [not on_face(points[i], points[(i + 1) % count]) for i in range(count)]
    if all(keep):
        return [tuple(points + points[:1])]
    first = keep.index(False)
    lines, current = [], []
    for step in range(1, count + 1):
        i = (first + step) % count
        if keep[i]:
            current = current or [points[i]]
            current.append(points[(i + 1) % count])
        elif current:
            lines.append(tuple(current))
            current = []
    if current:
        lines.append(tuple(current))
    return lines


def _nearest_joints(plan, crossed: dict, n: int, at: float, u: int, v: int, mirror: bool,
                    prefer: str = "connector", seen: dict | None = None,
                    unseen: Iterable = ()) -> tuple[dict[str, list], dict[str, list]]:
    """The joints the plane does not go through, drawn in it as a drafter would: where the cut boards are joined
    (a side and the bottom…), the joint nearest the plane, its holes (both boards' halves of it: the cam, the bolt,
    a dowel…) drawn as if the plane went through them. Joints nearer the plane come first; one whose picture would
    cover another's (a dowel and a Minifix on the same line) is left out, as is anything over a fastener the plane
    really cuts. ``prefer``: "connector" (a Minifix, a screw before a dowel), "dowel" or "nearest" (only the
    distance).

    December 2026: ``seen`` (role: part), the boards seen beyond the plane: a joint's half in one of them is drawn
    with the joint (the side's edge hole under the top's face hole), and of joints alike the one whose halves are all
    drawn comes first (not one going into a board behind the viewer, ``unseen`` roles). ({role: holes} of the cut
    boards, {role: holes} of the boards seen)."""
    taken = []
    for entry in crossed.values():
        taken += [_box(fill.outline) for fill in entry[5]]
    joints: dict[str, list] = {}
    cut: set[str] = set()                               # the joints the plane goes through
    from mobilya.domain.drilling import ADJUST_PURPOSES
    for role, (part, *_rest) in crossed.items():
        for index, hole in enumerate(plan.for_role(role)):
            if hole.purpose in ADJUST_PURPOSES or hole.purpose not in FASTENERS:
                continue
            key = hole.joint or f"{role}#{index}"
            if hole.angled:                             # a pocket hole: drawn when the plane holds its axis
                if abs(hole.direction[n]) < 1e-6 and \
                        abs(hole.origin[n] + part.position[n] - at) < hole.diameter / 2:
                    cut.add(key)
                continue
            axis = next((i for i in range(3) if abs(hole.direction[i]) > 0.5), None)
            if axis is None or axis == n:
                continue
            origin = hole.origin[n] + part.position[n]
            radius = max(hole.diameter, hole.counter_diameter) / 2
            if abs(origin - at) < radius:               # the plane cuts it: drawn as it is
                cut.add(key)
                continue
            joints.setdefault(key, []).append((abs(origin - at), role, hole, part))
    partners: dict[str, list] = {}                      # December 2026: the halves in boards seen beyond
    for role, part in (seen or {}).items():
        for hole in plan.for_role(role):
            if hole.joint and hole.purpose in FASTENERS and hole.purpose not in ADJUST_PURPOSES:
                partners.setdefault(hole.joint, []).append((role, hole, part))
    behind = {hole.joint for role in unseen for hole in plan.for_role(role) if hole.joint}
    # a pilot hole (optional: the screw finds its own way) is drawn with a joint the plane cuts, not on its own,
    # except an angle connector's, whose screws are all pilots
    for key in set(joints) - cut:
        joints[key] = [m for m in joints[key] if not m[2].optional or m[2].purpose == "angle_pilot"]
        if not joints[key]:
            del joints[key]
    chosen: dict[str, list] = {}
    beyond: dict[str, list] = {}

    def halves(key: str) -> tuple[list, bool]:
        """The boxes of the joint's halves in the boards seen, and whether they cover nothing drawn."""
        boxes = []
        for _, hole, part in partners.get(key, []):
            voids, _, _ = _hole_voids(hole, part, n, at, u, v, mirror, projected=True)
            boxes += [_box(void) for void in voids]
        return boxes, not any(_overlap(a, b) for a in boxes for b in taken)
    # November 2026: a joint the plane goes through keeps its other holes (the other board's half of an angle
    # connector, the second screw…), each drawn where it covers nothing already drawn; before, a twin of a cut hole
    # on the same line took the whole joint out and the connector showed only in part.
    for key in sorted(cut & set(joints)):
        for _, role, hole, part in sorted(joints.pop(key), key=lambda m: m[0]):
            voids, _, _ = _hole_voids(hole, part, n, at, u, v, mirror, projected=True)
            boxes = [_box(void) for void in voids]
            if not boxes or any(_overlap(a, b) for a in boxes for b in taken):
                continue
            taken += boxes
            chosen.setdefault(role, []).append(hole)
    for key in sorted(cut & set(partners)):             # December 2026: … and its half in a board seen beyond
        boxes, free = halves(key)
        if boxes and free:
            taken += boxes
            for role, hole, _ in partners[key]:
                beyond.setdefault(role, []).append(hole)

    def order(item) -> tuple:
        key, members = item
        return (_rank({FASTENERS[m[2].purpose] for m in members}, prefer), key in behind,
                min(m[0] for m in members), -len(partners.get(key, ())))
    for key, members in sorted(joints.items(), key=order):
        boxes = []
        for _, role, hole, part in members:
            voids, _, _ = _hole_voids(hole, part, n, at, u, v, mirror, projected=True)
            boxes += [_box(void) for void in voids]
        if not boxes or any(_overlap(a, b) for a in boxes for b in taken):
            continue
        taken += boxes
        for _, role, hole, _ in members:
            chosen.setdefault(role, []).append(hole)
        boxes, free = halves(key)
        if boxes and free:
            taken += boxes
            for role, hole, _ in partners[key]:
                beyond.setdefault(role, []).append(hole)
    return chosen, beyond


def _groove_voids(groove, part: CabinetPart, n: int, at: float, u: int, v: int, mirror: bool) -> tuple[list, list]:
    pos = part.position
    low = tuple(groove.low[i] + pos[i] for i in range(3))
    high = tuple(groove.high[i] + pos[i] for i in range(3))
    if not low[n] - EPS <= at <= high[n] + EPS:
        return [], []
    rect = _rect(low, high, u, v, mirror)
    centre = ((rect[0][0] + rect[2][0]) / 2, (rect[0][1] + rect[2][1]) / 2)
    kind = tr("Rabbet") if groove.kind == "rabbet" else tr("Groove")
    return [rect], [Note(centre, f"{kind} {groove.width:g} × {groove.depth:g}")]


def _plan_of(unit, plan=None):
    """The drilling plan a drawing of ``unit`` reads: given, an Assembly's own (its bound boards' joints too), or the
    cabinet's."""
    if plan is not None:
        return plan
    if hasattr(unit, "own_plan"):
        return unit.plan()
    from mobilya.domain.drilling import drilling_plan
    return drilling_plan(unit)


def _fittings_of(unit, plan=None) -> list:
    if hasattr(unit, "own_plan"):
        return unit.fittings()
    from mobilya.domain.fittings import fittings
    return fittings(unit, plan=plan) if plan is not None else fittings(unit)


def _worktops(cabinet: Cabinet) -> list:
    from mobilya.domain.layout import worktop_outline
    outline = cabinet.worktops() if hasattr(cabinet, "own_plan") else worktop_outline(cabinet)
    return [(min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), axis) for x0, x1, y0, y1, axis in outline]


def _mitre_voids(triangle, part: CabinetPart, n: int, at: float, u: int, v: int, mirror: bool) -> list:
    """What a 45° mitre cuts off a framed door's stile or rail: a triangle in its x–z plane, through its
    thickness."""
    pos, size = part.position, part.size
    corners = [(pos[0] + x, pos[2] + z) for x, z in triangle]
    if n == 1:                                          # across the thickness: the triangle itself
        if not _crosses(pos[1], pos[1] + size[1], at):
            return []
        return [tuple(_to_uv((x, at, z), u, v, mirror) for x, z in corners)]
    axis = 0 if n == 0 else 1                           # the line x = at or z = at across the triangle
    span = _slice(corners, axis, at)
    if span is None:
        return []
    low, high = [0.0, pos[1], 0.0], [0.0, pos[1] + size[1], 0.0]
    other = 2 if n == 0 else 0
    low[n], high[n] = at, at
    low[other], high[other] = span
    return [_rect(tuple(low), tuple(high), u, v, mirror)]


def _shape_points(part: CabinetPart) -> list[tuple[float, float, float]]:
    """November 2026: a board's own outline (``board_shape``) as cabinet points on its low face, arcs every 5°."""
    from mobilya.domain.board_shape import local, polygon
    return [tuple(part.position[i] + point[i] for i in range(3))
            for point in (local(a, b, part.size, part.thickness_axis) for a, b in polygon(part.shape))]


def _shape_cut(part: CabinetPart, n: int, at: float, u: int, v: int, mirror: bool):
    """November 2026: what the plane cuts of a board with a shape of its own: across its thickness its outline (the
    face itself, a polygon), along it the spans its outline leaves (voids in its rectangle); None where the plane meets
    only what the shape cut away."""
    from mobilya.domain.board_shape import crossings
    t = AXES.index(part.thickness_axis)
    # () where the plane misses what the shape cut away (the plain rectangle)
    points = _shape_points(part)
    if n == t:
        return [_to_uv(p[:n] + (at,) + p[n + 1:], u, v, mirror) for p in points], []
    other = next(i for i in range(3) if i not in (n, t))
    spans = crossings([(p[n], p[other]) for p in points], 0, at)
    if not spans:
        return None
    low, high = part.position[other], part.position[other] + part.size[other]
    if len(spans) == 1:                                 # one piece: its own rectangle (no outline over the void)
        a, b = spans[0]
        if a <= low + EPS and b >= high - EPS:
            return ()                                   # the plane misses what the shape cut away
        lo, hi = list(part.position), [part.position[i] + part.size[i] for i in range(3)]
        lo[other], hi[other] = max(a, low), min(b, high)
        return list(_rect(tuple(lo), tuple(hi), u, v, mirror)), []
    gaps, start = [], low
    for a, b in spans:
        if a - start > EPS:
            gaps.append((start, a))
        start = max(start, b)
    if high - start > EPS:
        gaps.append((start, high))
    voids = []
    for a, b in gaps:
        lo, hi = list(part.position), [part.position[i] + part.size[i] for i in range(3)]
        lo[n], hi[n] = at, at
        lo[other], hi[other] = a, b
        voids.append(_rect(tuple(lo), tuple(hi), u, v, mirror))
    return None, voids


def _bend_pieces(part: CabinetPart, n: int, at: float, u: int, v: int, mirror: bool) -> list:
    """November 2026: what a plane standing across a bent board (or an arc's lining) cuts of its arcs and runs
    (beside its straight box): rectangles through its width."""
    from mobilya.domain.bends import bend_axes, section_outline
    from mobilya.domain.board_shape import crossings
    t, a = bend_axes(part)
    k = 0 if n == t else 1
    other = (t, a)[1 - k]
    box = (part.position[other], part.position[other] + part.size[other])
    straight = part.arc is None and part.position[n] - EPS <= at <= part.position[n] + part.size[n] + EPS
    pieces = []
    for low_o, high_o in crossings(section_outline(part, kerfs=True), k, at):     # December 2026: between kerfs
        spans = [(low_o, high_o)]
        if straight:                                # the straight part is the box's own face
            spans = [(low_o, min(high_o, box[0])), (max(low_o, box[1]), high_o)]
        for s0, s1 in spans:
            if s1 - s0 <= EPS:
                continue
            low, high = list(part.position), [part.position[i] + part.size[i] for i in range(3)]
            low[n], high[n] = at, at
            low[other], high[other] = s0, s1
            pieces.append(_rect(tuple(low), tuple(high), u, v, mirror))
    return pieces


def _bend_outline(part: CabinetPart, at: float, u: int, v: int, mirror: bool) -> list:
    """A bent board's (an arc lining's) cross-section on a plane across its bends, with its kerfs open at the inner
    face (December 2026: the section's outline goes in and out of them, ``bends.kerf_outlines``)."""
    from mobilya.domain.bends import bend_axes, section_outline, world
    t, a = bend_axes(part)
    return [_to_uv(world(t, a, point, at), u, v, mirror) for point in section_outline(part, kerfs=True)]


def _solid_section(solid, n: int, at: float, u: int, v: int, mirror: bool) -> list:
    """The outline of a fitting's solid where the plane crosses it (box, cylinder, cone, frustum along an axis)."""
    if solid.kind == "box":
        low, high = solid.origin, tuple(o + s for o, s in zip(solid.origin, solid.size))
        return [_rect(low, high, u, v, mirror)] if _crosses(low[n], high[n], at) else []
    axis = next((i for i in range(3) if abs(solid.direction[i]) > 0.5), None)
    if axis is None:
        return []
    sign = 1.0 if solid.direction[axis] > 0 else -1.0
    start_d, length = solid.size[0], solid.size[1]
    end_d = solid.size[2] if solid.kind in ("cone", "frustum") else start_d
    origin = solid.origin
    start, end = origin[axis], origin[axis] + sign * length
    square = solid.kind == "frustum"
    if n == axis:
        if not min(start, end) + EPS < at < max(start, end) - EPS:
            return []
        k = abs(at - start) / length if length else 0.0
        size = start_d + (end_d - start_d) * k
        centre = _to_uv(origin, u, v, mirror)
        if square:
            h = size / 2
            return [((centre[0] - h, centre[1] - h), (centre[0] + h, centre[1] - h), (centre[0] + h, centre[1] + h),
                     (centre[0] - h, centre[1] + h))]
        return [_circle(centre, size / 2)]
    other = 3 - axis - n
    off = abs(at - origin[n])
    points_a, points_b = [], []
    steps = 8
    for k in range(steps + 1):
        f = k / steps
        size = start_d + (end_d - start_d) * f
        radius = size / 2
        if off >= radius - EPS:
            half = 0.0
        else:
            half = radius if square else math.sqrt(radius * radius - off * off)
        point = list(origin)
        point[axis] = start + sign * length * f
        point[n] = at
        point[other] = origin[other] - half
        points_a.append(_to_uv(point, u, v, mirror))
        point[other] = origin[other] + half
        points_b.append(_to_uv(point, u, v, mirror))
    if all(abs(a[0] - b[0]) + abs(a[1] - b[1]) < EPS for a, b in zip(points_a, points_b)):
        return []
    return [tuple(points_a + points_b[::-1])]


def section(cabinet: Cabinet, cut: Cut, plan=None, fitting_list=None, materials: Iterable = (),
            prefer: str = "connector") -> Section:
    """What the plane of ``cut`` cuts in the cabinet and what lies beyond it. ``plan`` (the drilling plan) and
    ``fitting_list`` are worked out when not given; ``materials``: the workshop's board materials (their types and
    own hatches); ``prefer``: which joint is drawn where several would share a place (``_nearest_joints``)."""
    from mobilya.services.board_materials import find, type_of
    n = AXES.index(cut.axis)
    u, v, mirror = section_axes(cut)
    materials = list(materials)
    plan = _plan_of(cabinet, plan)
    fitting_list = fitting_list if fitting_list is not None else _fittings_of(cabinet, plan)
    result = Section(cut, u_axis=u, v_axis=v, mirror=mirror)
    at = cut.at

    mitres = cabinet.mitre_offcuts()

    def ahead(low: tuple, high: tuple) -> bool:         # wholly on the side the viewer looks at
        return low[n] >= at - EPS if cut.look > 0 else high[n] <= at + EPS

    crossed: dict[str, tuple] = {}
    seen: dict[str, CabinetPart] = {}                   # December 2026: the boards seen beyond the plane
    unseen: set[str] = set()                            # … and those behind the viewer
    drawn: dict[str, list] = {}                         # an angle connector's screws drawn, by joint
    shaped: dict[str, tuple] = {}                       # November 2026: role -> (its face's outline or None, voids)
    for part in cabinet.parts():
        low = part.position
        high = tuple(p + s for p, s in zip(part.position, part.size))
        cut_shape = _shape_cut(part, n, at, u, v, mirror) if part.shape and _crosses(low[n], high[n], at) else ()
        if cut_shape is None:                           # the plane passes where the shape cut the board away
            continue
        if cut_shape:
            shaped[part.role] = cut_shape
        curved = part.bends or part.arc is not None
        if curved:
            from mobilya.domain.bends import bend_axes
            line = 3 - sum(bend_axes(part))
        if curved and n == line and _crosses(low[n], high[n], at):  # across the bends: all of it
            shaped[part.role] = (_bend_outline(part, at, u, v, mirror), [])
        elif curved:                                    # along it: its arcs and runs beside the straight part
            entry = find(materials, part.material)
            hatch, coating = material_hatch(part.material, type_of(materials, part.material) if materials else "",
                                            getattr(entry, "hatch", "") if entry is not None else "")
            for piece in _bend_pieces(part, n, at, u, v, mirror):
                result.faces.append(Face(part.role, part.display_name or part.name, part.material, piece, hatch,
                                         coating, "", "u" if u == AXES.index(part.thickness_axis) else ""))
        if part.arc is not None and part.role not in shaped:    # a lining: no box of its own
            continue
        if not _crosses(low[n], high[n], at):
            if ahead(low, high) and (part.shape or curved):     # December 2026: as it is (a corner cut round)
                result.beyond_shapes.append(tuple((-a if mirror else a, b) for a, b in part_outline(part, u, v)))
            elif ahead(low, high):
                outline = _rect(low, high, u, v, mirror)
                result.beyond.append((outline[0][0], outline[0][1], outline[2][0], outline[2][1]))
            if ahead(low, high) and not curved:
                seen[part.role] = part
            else:
                unseen.add(part.role)
            continue
        entry = find(materials, part.material)
        hatch, coating = material_hatch(part.material, type_of(materials, part.material) if materials else "",
                                        getattr(entry, "hatch", "") if entry is not None else "")
        voids, notes, fills, holes = [], [], [], []
        for groove in plan.grooves_for(part.role):
            found, said = _groove_voids(groove, part, n, at, u, v, mirror)
            voids += found
            notes += said
        for hole in plan.for_role(part.role):
            found, said, filled = _hole_voids(hole, part, n, at, u, v, mirror)
            voids += found
            holes += found
            notes += said
            fills += filled
            if filled and hole.purpose == "angle_pilot":
                drawn.setdefault(hole.joint, []).append((hole, part))
        for profile in plan.profiles_for(part.role):
            found = _profile_voids(profile, part, n, at, u, v, mirror)
            voids += found
            if found:
                centre = found[0][0]
                notes.append(Note(centre, f"{profile.name} {profile.size:g}"))
        for triangle in mitres.get(part.role, ()):
            voids += _mitre_voids(triangle, part, n, at, u, v, mirror)
        voids += shaped.get(part.role, (None, []))[1]
        crossed[part.role] = (part, hatch, coating, voids, notes, fills, holes)
    joined, halves = _nearest_joints(plan, crossed, n, at, u, v, mirror, prefer, seen, unseen)
    for role, chosen in joined.items():
        part, _, _, voids, notes, fills, holes = crossed[role]
        for hole in chosen:
            found, said, filled = _hole_voids(hole, part, n, at, u, v, mirror, projected=True)
            voids += found
            holes += found
            notes += said
            fills += filled
            if filled and hole.purpose == "angle_pilot":
                drawn.setdefault(hole.joint, []).append((hole, part))
    for role, chosen in halves.items():                 # December 2026: the joint's halves in boards seen beyond
        part = seen[role]
        box = _rect(part.position, tuple(p + s for p, s in zip(part.position, part.size)), u, v, mirror)
        voids, edges, fills = [], [], []
        for hole in chosen:
            found, _, filled = _hole_voids(hole, part, n, at, u, v, mirror, projected=True)
            voids += found
            fills += filled
            edges += [line for void in found for line in _walls(void, box)]
            if filled and hole.purpose == "angle_pilot":
                drawn.setdefault(hole.joint, []).append((hole, part))
        if voids:
            result.seen.append(Seen(role, tuple(voids), tuple(edges), tuple(fills)))
    for joint, holes in drawn.items():                  # the connector's body in the corner, over its screws
        outline = _angle_bracket(holes, n, at, u, v, mirror) if joint else None
        if outline:
            result.extras.append(Fill(outline, "bracket"))
    for part, hatch, coating, voids, notes, fills, holes in crossed.values():
        low = part.position
        high = tuple(p + s for p, s in zip(part.position, part.size))
        t = AXES.index(part.thickness_axis)
        thickness = "u" if t == u else "v" if t == v else ""
        outline = shaped.get(part.role, (None, []))[0]
        if outline and (part.bends or part.arc is not None):   # a bent board's section: no lines along a box
            thickness = ""
        result.faces.append(Face(part.role, part.display_name or part.name, part.material,
                                 tuple(outline) if outline else _rect(low, high, u, v, mirror), hatch, coating,
                                 _grain(part, n, u, v), thickness, tuple(voids),
                                 () if outline else _bands(part, low, high, u, v, mirror), fills=tuple(fills),
                                 holes=tuple(holes)))
        result.notes += notes
    for index, (x0, x1, y0, y1, _) in enumerate(_worktops(cabinet)):
        low, high = (x0, y0, cabinet.height), (x1, y1, cabinet.height + cabinet.worktop_thickness)
        if not _crosses(low[n], high[n], at):
            if ahead(low, high):
                outline = _rect(low, high, u, v, mirror)
                result.beyond.append((outline[0][0], outline[0][1], outline[2][0], outline[2][1]))
            continue
        hatch, coating = material_hatch(cabinet.worktop_material, type_of(materials, cabinet.worktop_material)
                                        if materials else "")
        result.faces.append(Face(f"worktop_{index + 1}", tr("Worktop"), cabinet.worktop_material,
                                 _rect(low, high, u, v, mirror), hatch, coating, "", "v" if v == 2 else ""))
    for fitting in fitting_list:
        hatch = fitting_hatch(fitting.kind, fitting.finish)
        cut_any = False
        for solid in fitting.solids:
            for outline in _solid_section(solid, n, at, u, v, mirror):
                cut_any = True
                if hatch:
                    result.faces.append(Face(fitting.key, fitting.label, "", outline, hatch, fitting=True))
        if not cut_any:
            low, high = fitting.bounds()
            if ahead(low, high) and hatch:
                outline = _rect(low, high, u, v, mirror)
                result.beyond.append((outline[0][0], outline[0][1], outline[2][0], outline[2][1]))
    return result


def section_of(model: dict, cut: Cut, materials: Iterable = (), prefer: str = "connector") -> Section:
    """The section of an inspected cabinet (its bound parts' joints and its placement height included)."""
    from mobilya.domain.drilling import model_plan
    from mobilya.domain.fittings import fittings
    spec = Cabinet.of(model["parameters"])
    plan = model_plan(model, spec)
    elevation = float((model.get("placement") or {}).get("z", 0.0))
    return section(spec, cut, plan, fittings(spec, elevation, plan), materials, prefer)


# --- the line on the view ----------------------------------------------------------------------------------------
def view_extent(cabinet: Cabinet, view: str) -> tuple[float, float, float, float]:
    """(u0, v0, u1, v1) of a view of the cabinet (its parts and fittings)."""
    u, v = VIEW_AXES[view]
    boxes = [(p.position, tuple(a + b for a, b in zip(p.position, p.size))) for p in cabinet.parts()]
    boxes += [f.bounds() for f in _fittings_of(cabinet) if f.kind != "appliance"]
    if not boxes:
        return (0.0, 0.0, 1.0, 1.0)
    u0, u1 = min(b[0][u] for b in boxes), max(b[1][u] for b in boxes)
    if view in MIRRORED_VIEWS:
        u0, u1 = -u1, -u0
    return (u0, min(b[0][v] for b in boxes), u1, max(b[1][v] for b in boxes))


def _mirrored(points, view: str) -> tuple:
    """(u, v) points as a mirrored view (the left side view) draws them."""
    return tuple((-a, b) for a, b in points) if view in MIRRORED_VIEWS else tuple(points)


# November 2026: the fittings a front, side, top or left view draws with the boards: the legs and the handles (what
# stands out of the cabinet); the inner ones (rails, tracks, struts) and the appliances are left out.
VIEW_FITTINGS = frozenset({"leg", "leveller", "bar", "knob", "pull", "profile"})
FITTING_ROLE = "fitting:"       # the role of a fitting's solid on a view: "fitting:<key>:<solid's number>"


def _solid_outline(solid, u: int, v: int) -> tuple:
    """What a view along the third axis sees of a fitting's solid, as (u, v) points (never mirrored): a box as its
    rectangle, a cylinder or a cone seen along its axis as a circle (a frustum, square across, as a square), seen
    from the side as the rectangle or trapezoid from its start to its end."""
    if solid.kind == "box":
        low, high = solid.origin, tuple(o + s for o, s in zip(solid.origin, solid.size))
        return ((low[u], low[v]), (high[u], low[v]), (high[u], high[v]), (low[u], high[v]))
    axis = next((i for i in range(3) if abs(solid.direction[i]) > 0.5), 2)
    sign = 1.0 if solid.direction[axis] > 0 else -1.0
    start_d, length = solid.size[0], solid.size[1]
    end_d = solid.size[2] if solid.kind in ("cone", "frustum") else start_d
    centre = (solid.origin[u], solid.origin[v])
    if axis not in (u, v):                                  # seen along its axis
        half = max(start_d, end_d) / 2
        if solid.kind == "frustum":
            return ((centre[0] - half, centre[1] - half), (centre[0] + half, centre[1] - half),
                    (centre[0] + half, centre[1] + half), (centre[0] - half, centre[1] + half))
        return tuple(_circle(centre, half))
    along = 0 if axis == u else 1                           # which of (u, v) runs along the axis
    def point(k: float, half: float) -> tuple[float, float]:
        p = [centre[0], centre[1]]
        p[along] += sign * length * k
        p[1 - along] += half
        return (p[0], p[1])
    return (point(0, -start_d / 2), point(1, -end_d / 2), point(1, end_d / 2), point(0, start_d / 2))


def view_fittings(cabinet: Cabinet, view: str, fitting_list=None) -> list[tuple[float, str, str, tuple, tuple]]:
    """(depth, role, group, (u0, v0, u1, v1), outline) of every solid of the legs and handles (``VIEW_FITTINGS``) on a
    view, mirrored as the view draws it; ``depth`` along the view's depth axis (its middle). ``fitting_list`` is
    worked out when not given."""
    u, v = VIEW_AXES[view]
    depth_axis = 3 - u - v
    found = []
    for fitting in fitting_list if fitting_list is not None else _fittings_of(cabinet):
        if fitting.kind not in VIEW_FITTINGS:
            continue
        for index, solid in enumerate(fitting.solids, 1):
            outline = _mirrored(_solid_outline(solid, u, v), view)
            us, vs = [q[0] for q in outline], [q[1] for q in outline]
            low, high = solid.bounds()
            found.append(((low[depth_axis] + high[depth_axis]) / 2, f"{FITTING_ROLE}{fitting.key}:{index}",
                          "fitting", (min(us), min(vs), max(us), max(vs)), outline))
    return found


def view_outlines(cabinet: Cabinet, view: str, fitting_list=None) -> list[tuple[str, str, tuple]]:
    """(role, group, (u0, v0, u1, v1)) of every part on a view, the farthest first (the nearest drawn last); a board
    with a shape of its own as far as its outline reaches. November 2026: the legs and the handles among them
    (``view_fittings``, their outlines in ``view_shapes``)."""
    u, v = VIEW_AXES[view]
    depth_axis = 3 - u - v
    near_first = {"front": 1, "side": -1, "top": -1, "left": 1}[view]   # front: low Y is near; side: high X; top:
    # high Z; left: low X
    def depth(p) -> float:
        if p.bends and depth_axis == 1:                 # November 2026: a bent edge stands at the front (back)
            front = [b.radius for b in p.bends if b.a == 1 and b.s2 > 0]
            if view == "front" and front:
                return p.position[1] - max(front)
        return p.position[depth_axis] + p.size[depth_axis] / 2
    parts = sorted(cabinet.parts(), key=lambda p: -near_first * depth(p))
    found = []
    for p in parts:
        box = (p.position[u], p.position[v], p.position[u] + p.size[u], p.position[v] + p.size[v])
        if p.bends or p.arc is not None:                # November 2026: as far as its arcs and runs reach
            from mobilya.domain.bends import bend_axes, section_outline, world
            t, a = bend_axes(p)
            h = 3 - t - a
            ends = (p.position[h], p.position[h] + p.size[h])
            flat = [world(t, a, q, e) for q in section_outline(p) for e in ends]
            box = (min(q[u] for q in flat), min(q[v] for q in flat), max(q[u] for q in flat),
                   max(q[v] for q in flat))
        elif p.shape:
            t = AXES.index(p.thickness_axis)
            points = _shape_points(p)
            us = [q[u] for q in points] + ([p.position[u] + p.size[u]] if t == u else [])
            vs = [q[v] for q in points] + ([p.position[v] + p.size[v]] if t == v else [])
            box = (min(us), min(vs), max(us), max(vs))
        if view in MIRRORED_VIEWS:
            box = (-box[2], box[1], -box[0], box[3])
        found.append((depth(p), p.role, p.group, box))
    found += [(depth_, role, group, box) for depth_, role, group, box, _ in view_fittings(cabinet, view, fitting_list)]
    found.sort(key=lambda item: -near_first * item[0])      # stable: the parts keep their order among themselves
    return [(role, group, box) for _, role, group, box in found]


@dataclass(frozen=True)
class Hidden:
    """November 2026: what a front, side or top view sees through the boards, drawn as hidden lines (thin dashes,
    ISO 128): a hole of the drilling plan (a connector's, a dowel's, a screw's, a hinge cup…) or a groove, as its
    outline (u, v) on the view, with the part it is in. ``open``: its mouth faces the viewer, so it is seen (solid)
    wherever no nearer part covers it; ``kind``: "hole" or "groove"."""
    role: str
    outline: tuple
    open: bool = False
    kind: str = "hole"


VIEWER_FACE = {"front": "Y-", "side": "X+", "top": "Z+", "left": "X-"}    # the face of a part that looks at the viewer
TOWARD_VIEWER = {"front": -1, "side": 1, "top": 1, "left": -1}           # the viewer's side along the view's depth axis
HIDDEN_SKIP = {"chamfer", "roundover", "cove"}                # edge profiles: seen on the edge, not through it


def _slot(p0: tuple, p1: tuple, width: float) -> tuple:
    """A rectangle ``width`` wide from p0 to p1 (u, v), at any angle."""
    du, dv = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(du, dv) or 1.0
    nu, nv = -dv / length * width / 2, du / length * width / 2
    return ((p0[0] + nu, p0[1] + nv), (p1[0] + nu, p1[1] + nv), (p1[0] - nu, p1[1] - nv), (p0[0] - nu, p0[1] - nv))


def view_hidden(cabinet: Cabinet, view: str, plan=None) -> list[Hidden]:
    """The holes and grooves of every part as a view sees them (``Hidden``): a hole along the view a circle (and
    its counterbore), across it a slot as long as it is deep, an angled one (a pocket screw) slanted; a groove its
    rectangle. The other places a shelf may go (ADJUST_PURPOSES) are left out."""
    plan = _plan_of(cabinet, plan)
    u, v = VIEW_AXES[view]
    depth_axis = 3 - u - v
    toward = TOWARD_VIEWER[view]
    found: list[Hidden] = []
    from mobilya.domain.drilling import ADJUST_PURPOSES
    for part in cabinet.parts():
        pos = part.position
        for hole in plan.for_role(part.role):
            if hole.purpose in ADJUST_PURPOSES:      # the other places a shelf may go: not machined
                continue
            origin = tuple(hole.origin[i] + pos[i] for i in range(3))
            centre = (origin[u], origin[v])
            if hole.angled:
                end = tuple(origin[i] + hole.direction[i] * hole.depth for i in range(3))
                if math.hypot(end[u] - origin[u], end[v] - origin[v]) < 0.5:
                    found.append(Hidden(part.role, _circle(centre, hole.diameter / 2)))
                else:
                    found.append(Hidden(part.role, _slot(centre, (end[u], end[v]), hole.diameter)))
                continue
            axis = next((i for i in range(3) if abs(hole.direction[i]) > 0.5), None)
            if axis is None:
                continue
            sign = 1.0 if hole.direction[axis] > 0 else -1.0
            pieces = [(hole.diameter, part.size[axis] if hole.through else hole.depth)]
            if hole.counter_diameter and hole.counter_depth:
                pieces.append((hole.counter_diameter, hole.counter_depth))
            for diameter, length in pieces:
                if axis == depth_axis:
                    seen = hole.through or sign * toward < 0     # it goes away from the viewer: its mouth faces him
                    found.append(Hidden(part.role, _circle(centre, diameter / 2), seen))
                else:
                    end = list(origin)
                    end[axis] += sign * length
                    found.append(Hidden(part.role, _slot(centre, (end[u], end[v]), diameter)))
        for groove in plan.grooves_for(part.role):
            if groove.kind in HIDDEN_SKIP:
                continue
            low = tuple(groove.low[i] + pos[i] for i in range(3))
            high = tuple(groove.high[i] + pos[i] for i in range(3))
            outline = ((low[u], low[v]), (high[u], low[v]), (high[u], high[v]), (low[u], high[v]))
            found.append(Hidden(part.role, outline, groove.face == VIEWER_FACE[view] or groove.through, "groove"))
    if view in MIRRORED_VIEWS:
        found = [replace(h, outline=_mirrored(h.outline, view)) for h in found]
    return found


def view_shapes(cabinet: Cabinet, view: str, fitting_list=None) -> dict[str, tuple]:
    """November 2026: role -> the outline ((u, v), …) of the boards with a shape of their own seen face on in a
    view (a side seen from the side, a door from the front), and of the solids of the legs and the handles."""
    u, v = VIEW_AXES[view]
    depth_axis = 3 - u - v
    found = {p.role: tuple((q[u], q[v]) for q in _shape_points(p)) for p in cabinet.parts()
             if p.shape and AXES.index(p.thickness_axis) == depth_axis}
    from mobilya.domain.bends import bend_axes, section_outline, world
    for p in cabinet.parts():                           # November 2026: a bent board seen along its bends
        if (p.bends or p.arc is not None) and 3 - sum(bend_axes(p)) == depth_axis:
            t, a = bend_axes(p)
            found[p.role] = tuple((q[u], q[v]) for q in (world(t, a, point, 0.0) for point in section_outline(p)))
    shapes = {role: _mirrored(points, view) for role, points in found.items()}
    shapes.update({role: outline for _, role, _, _, outline in view_fittings(cabinet, view, fitting_list)})
    return shapes


# December 2026: where each view's viewer stands along its depth axis (the front view from the front, -Y; the side
# view from the right, +X; the left one from -X; the top view from above, +Z).
VIEWER_SIDE = {"front": -1, "side": 1, "left": -1, "top": 1}


def bend_tangents(part: CabinetPart, depth: int, viewer: int) -> list[tuple[tuple, tuple]]:
    """December 2026: the tangent edges a view along axis ``depth`` sees on a bent board's arcs, as 3D segments: where
    an arc's outer face runs into the straight part or into the run, along the bend's whole width (ISO 128-30 draws
    such smooth edges as thin continuous lines). Looked at along the board's straight part (``a``) the edge between
    the arc and the run is seen, along its thickness (``t``) the one between the arc and the straight part; only on the
    arc's outer side (``viewer``: +1/-1 where the viewer stands along ``depth``)."""
    from mobilya.domain.bends import world
    found = []
    for bend in part.bends:
        if depth == bend.h:
            continue
        ct, ca = bend.centre(part)
        h0, h1 = bend.span(part)
        if depth == bend.a and viewer == -bend.s2:          # the arc's outer face turns towards the viewer
            corner_a = ca - bend.s2 * bend.radius
            point = (ct, corner_a)
        elif depth == bend.t and viewer == -bend.s1:
            point = (ct - bend.s1 * bend.radius, ca)
        else:
            continue
        found.append((world(bend.t, bend.a, point, h0), world(bend.t, bend.a, point, h1)))
    return found


def view_tangents(cabinet: Cabinet, view: str) -> list[tuple[str, tuple, tuple]]:
    """December 2026: (role, (u, v), (u, v)) of the tangent edges of the bent boards a front, side, top or left view
    sees (``bend_tangents``), mirrored as the view draws them."""
    u, v = VIEW_AXES[view]
    depth = 3 - u - v
    found = []
    for part in cabinet.parts():
        for p, q in bend_tangents(part, depth, VIEWER_SIDE[view]):
            a, b = _mirrored(((p[u], p[v]), (q[u], q[v])), view)
            found.append((part.role, a, b))
    return found


def part_extent(part: CabinetPart) -> tuple[tuple, tuple]:
    """December 2026: (low, high) corners of what a part takes, its arcs and runs with it (a bent board's box is only
    its straight part)."""
    low = list(part.position)
    high = [part.position[i] + part.size[i] for i in range(3)]
    if part.bends or part.arc is not None:
        from mobilya.domain.bends import bend_axes, section_outline, world
        t, a = bend_axes(part)
        h = 3 - t - a
        points = [world(t, a, q, part.position[h]) for q in section_outline(part)]
        for axis in (t, a):
            values = [q[axis] for q in points]
            if part.bends:                              # with its straight box
                values += [low[axis], high[axis]]
            low[axis], high[axis] = min(values), max(values)
    return tuple(low), tuple(high)


def part_outline(part: CabinetPart, u: int, v: int) -> list[tuple[float, float]]:
    """November 2026: what a view along the third axis sees of a part, as (u, v) points (never mirrored): a board's
    own shape or a bent board's cross-section when seen face on, else as far as its arcs and runs reach (its box for
    a plain board)."""
    depth = 3 - u - v
    curved = part.bends or part.arc is not None
    if curved:
        from mobilya.domain.bends import bend_axes, section_outline, world
        t, a = bend_axes(part)
        if 3 - t - a == depth:          # December 2026: with its kerfs (seen at its end, as a section has them)
            return [(q[u], q[v]) for q in (world(t, a, point, 0.0) for point in section_outline(part, kerfs=True))]
        _, _, (u0, v0, u1, v1) = next(item for item in _outline_boxes([part], u, v))
        return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    if part.shape and AXES.index(part.thickness_axis) == depth:
        return [(q[u], q[v]) for q in _shape_points(part)]
    low, high = part.position, tuple(p + s for p, s in zip(part.position, part.size))
    return [(low[u], low[v]), (high[u], low[v]), (high[u], high[v]), (low[u], high[v])]


def _outline_boxes(parts, u: int, v: int):
    for p in parts:
        box = (p.position[u], p.position[v], p.position[u] + p.size[u], p.position[v] + p.size[v])
        if p.bends or p.arc is not None:
            from mobilya.domain.bends import bend_axes, section_outline, world
            t, a = bend_axes(p)
            h = 3 - t - a
            ends = (p.position[h], p.position[h] + p.size[h])
            flat = [world(t, a, q, e) for q in section_outline(p) for e in ends]
            if p.bends:                                 # with its straight box
                flat += [p.position, tuple(p.position[i] + p.size[i] for i in range(3))]
            box = (min(q[u] for q in flat), min(q[v] for q in flat), max(q[u] for q in flat),
                   max(q[v] for q in flat))
        yield p.role, p.group, box


def part_cut(part: CabinetPart, n: int, at: float, u: int, v: int) -> list[list[tuple[float, float]]] | None:
    """November 2026: what the plane ``n = at`` cuts of a part, as (u, v) polygons (never mirrored); None when the
    part is a plain board (its rectangle), [] when the plane misses what is left of it."""
    curved = part.bends or part.arc is not None
    if curved:
        from mobilya.domain.bends import bend_axes
        t, a = bend_axes(part)
        if 3 - t - a == n:
            return [_bend_outline(part, at, u, v, False)]
        pieces = [list(piece) for piece in _bend_pieces(part, n, at, u, v, False)]
        low, high = part.position[n], part.position[n] + part.size[n]
        if part.bends and low - EPS <= at <= high + EPS:
            pieces.append(list(_rect(tuple(part.position), tuple(p + s for p, s in zip(part.position, part.size)),
                                     u, v, False)))
        return pieces
    if part.shape:
        found = _shape_cut(part, n, at, u, v, False)
        if found is None or found == ():
            return [] if found is None else None
        outline, voids = found
        if outline is not None:
            return [list(outline)]
        return None if not voids else [list(_rect(tuple(part.position),
                                                  tuple(p + s for p, s in zip(part.position, part.size)), u, v,
                                                  False))]
    return None


# --- a detail -----------------------------------------------------------------------------------------------------
def _square(points) -> bool:
    """Every edge of the polygon runs along u or along v."""
    return all(abs(a[0] - b[0]) < EPS or abs(a[1] - b[1]) < EPS for a, b in zip(points, points[1:] + points[:1]))


def detail_measures(found: Section, window: tuple, limit: int = 14) -> tuple[list[float], list[float]]:
    """The places along u and along v where an edge of what the window shows lies (the boards' faces, their bands,
    grooves and holes), for the chains of measures under and beside a detail; close places (< 0.5 mm) are one."""
    u0, v0, u1, v1 = window
    us, vs = [], []

    def add(points) -> None:
        """An axis-aligned rectangle that reaches into the window: its edges inside the window."""
        a, b = min(p[0] for p in points), max(p[0] for p in points)
        c, d = min(p[1] for p in points), max(p[1] for p in points)
        if b < u0 - EPS or a > u1 + EPS or d < v0 - EPS or c > v1 + EPS:
            return
        us.extend(round(x, 2) for x in (a, b) if u0 - EPS <= x <= u1 + EPS)
        vs.extend(round(y, 2) for y in (c, d) if v0 - EPS <= y <= v1 + EPS)

    for face in found.faces:
        filled = {fill.outline for fill in face.fills}         # a fastener's hole is not measured (it crowds)
        for shape in (face.outline, *(void for void in face.voids if void not in filled), *face.bands):
            if len(shape) == 4 and _square(shape):     # a bent side's kerfs stand at an angle: not measured
                add(shape)

    def chain(values: list[float], low: float, high: float) -> list[float]:
        values = sorted(set([low, high] + [max(low, min(high, x)) for x in values]))
        kept = []
        for x in values:
            if not kept or x - kept[-1] >= 0.5:
                kept.append(x)
        if len(kept) > limit:
            step = math.ceil(len(kept) / limit)
            kept = kept[::step] + ([kept[-1]] if kept[-1] not in kept[::step] else [])
        return kept

    face_us = [p[0] for f in found.faces for p in f.outline if u0 <= p[0] <= u1]
    face_vs = [p[1] for f in found.faces for p in f.outline if v0 <= p[1] <= v1]
    low_u, high_u = (min(face_us), max(face_us)) if face_us else (u0, u1)
    low_v, high_v = (min(face_vs), max(face_vs)) if face_vs else (v0, v1)
    return chain(us, max(u0, low_u), min(u1, high_u)), chain(vs, max(v0, low_v), min(v1, high_v))


def detail_notes(found: Section, window: tuple) -> list[Note]:
    u0, v0, u1, v1 = window
    seen, result = set(), []
    for note in found.notes:
        if u0 <= note.at[0] <= u1 and v0 <= note.at[1] <= v1 and note.text not in seen:
            seen.add(note.text)
            result.append(note)
    return result


def detail_faces(found: Section, window: tuple) -> list[Face]:
    """The cut boards and fittings a detail shows (any part of them inside its window)."""
    u0, v0, u1, v1 = window
    return [f for f in found.faces if min(p[0] for p in f.outline) < u1 and max(p[0] for p in f.outline) > u0
            and min(p[1] for p in f.outline) < v1 and max(p[1] for p in f.outline) > v0]


__all__ = ["AXES", "Cut", "Face", "LETTERS", "Note", "Section", "Seen", "VIEWS", "VIEW_AXES", "detail_faces",
           "detail_measures", "detail_notes", "part_cut", "part_outline", "section", "section_axes", "section_of", "view_extent", "view_fittings", "view_outlines"]
