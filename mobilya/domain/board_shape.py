"""A board's own shape (November 2026): rounded, chamfered or notched corners, arched or hollow edges, or an outline
of its own, drawn here or in FreeCAD's Sketcher.

A cabinet board is the rectangle the rules make. Its shape is one part exception, ``<role>/shape=<text>``, stored,
shown, marked and taken back like every other one (``domain.overrides``). The rectangle stays the board's blank (the
cut list, the saw and the nesting keep it); the shape is what is cut from it: the 3D model cuts the rest away
(``cad.holes``), a router program follows the outline (``CabinetPart.face_outline``) and a hole the shape would cut
away is refused by the drilling plan (``drilling._shape_issues``).

The shape is written in the board's own terms, like its operations (``domain.operations``), so it fits the board on
any cabinet and follows a change of its size: ``u`` runs along the board's length from its short edge ``S1`` to
``S2``, ``v`` along its width from its long edge ``L1`` to ``L2``. The corners are named by their two edges:

* ``round corner=S1L1 radius=50``: the corner rounded;
* ``chamfer corner=S2L2 length=30 width=30``: cut off straight, ``length`` along the board's length and ``width``
  along its width;
* ``notch corner=S1L1 length=100 width=70``: a rectangle cut out of the corner (a skirting or a pipe);
* ``arch edge=L2 rise=50``: the edge bowed out, its ends ``rise`` lower than its middle (a rounded top);
* ``hollow edge=L1 rise=30``: the edge bowed in, its middle ``rise`` in from its ends (a cut-out plinth line);
* ``outline 0,0 600,0 600,700,0.4142 0,700``: an outline of its own (Sketcher), corners ``u,v``; a third number is the
  bulge of the edge to the next corner (0 straight, ±tan(angle/4) an arc: positive bows out to the right).

One feature per corner and per edge, ``;`` between them; an arched or hollow edge keeps its two corners square (and
so the edges at its ends straight); an outline stands alone. Pure Python, no FreeCAD, no Qt.
"""
from dataclasses import dataclass
from functools import lru_cache
import math

from mobilya.i18n import tr
from .operations import board_axes

CORNERS = ("S1L1", "S2L1", "S2L2", "S1L2")     # anticlockwise from (0, 0), seen with u right and v up
EDGES = ("L1", "S2", "L2", "S1")               # the edge after each corner: L1 runs from S1L1 to S2L1 …
CORNER_KINDS = ("round", "chamfer", "notch")
EDGE_KINDS = ("arch", "hollow")
KINDS = CORNER_KINDS + EDGE_KINDS + ("outline",)
MAX_TEXT = 6000
MAX_CORNERS = 200               # corners of an own outline
MIN_SIZE = 0.5                  # mm: a radius, a leg or a rise at least this
ARC_STEP = math.radians(5)      # an arc as a polygon: a corner every 5° (the checks, the pictures)
EPS = 1e-6
ON_EDGE = 0.01                  # mm: an outline's corner this far outside the rectangle is on it
KIND = "shaped"                 # the cut list's kind of a board with a shape of its own

Vertex = tuple[float, float, float]     # u, v and the bulge of the edge to the next corner


@dataclass(frozen=True)
class Feature:
    kind: str                   # round | chamfer | notch | arch | hollow | outline
    at: str = ""                # a corner (S1L1 …) or an edge (L1 …)
    radius: float = 0.0
    length: float = 0.0         # along the board's length (a chamfer's or a notch's)
    width: float = 0.0          # along its width
    rise: float = 0.0
    points: tuple = ()          # an outline: ((u, v, bulge), …)

    def text(self) -> str:
        if self.kind == "outline":
            return "outline " + " ".join(_point_text(p) for p in self.points)
        if self.kind in EDGE_KINDS:
            return f"{self.kind} edge={self.at} rise={_number(self.rise)}"
        if self.kind == "round":
            return f"round corner={self.at} radius={_number(self.radius)}"
        return f"{self.kind} corner={self.at} length={_number(self.length)} width={_number(self.width)}"


def _number(value: float) -> str:
    return f"{round(value, 2):g}"


def _point_text(point: tuple) -> str:
    u, v, bulge = point
    text = f"{_number(u)},{_number(v)}"
    return text + f",{round(bulge, 5):g}" if abs(bulge) > EPS else text


def _bad(text: str) -> ValueError:
    return ValueError(tr("This shape cannot be read: {shape}", shape=text[:80]))


def _corner(name: str) -> str:
    """``S1L1`` or ``L1S1`` → ``S1L1``."""
    name = name.upper()
    if len(name) == 4:
        for corner in CORNERS:
            if name in (corner, corner[2:] + corner[:2]):
                return corner
    raise ValueError(tr("A corner is named by its two edges: S1L1, S2L1, S2L2 or S1L2."))


def _parse_one(text: str) -> Feature:
    words = text.split()
    if not words or words[0] not in KINDS:
        raise ValueError(tr("A shape starts with round, chamfer, notch, arch, hollow or outline: {shape}",
                            shape=text[:80]))
    kind = words[0]
    if kind == "outline":
        points = []
        for word in words[1:]:
            bits = word.split(",")
            if len(bits) not in (2, 3):
                raise _bad(text)
            try:
                numbers = [float(bit) for bit in bits]
            except ValueError:
                raise _bad(text) from None
            if not all(math.isfinite(n) for n in numbers):
                raise _bad(text)
            u, v, bulge = numbers[0], numbers[1], numbers[2] if len(numbers) == 3 else 0.0
            if abs(bulge) > 1 + EPS:
                raise ValueError(tr("An arc of an outline is at most a half circle (bulge up to 1)."))
            points.append((round(u, 2), round(v, 2), round(bulge, 5)))
        if not 3 <= len(points) <= MAX_CORNERS:
            raise ValueError(tr("An outline has 3 to {count} corners.", count=MAX_CORNERS))
        return Feature("outline", points=tuple(points))
    values: dict = {}
    for word in words[1:]:
        name, separator, value = word.partition("=")
        if not separator or name in values:
            raise _bad(text)
        if name in ("corner", "edge"):
            values[name] = value
            continue
        if name not in ("radius", "length", "width", "rise"):
            raise _bad(text)
        try:
            number = float(value.replace(",", "."))
        except ValueError:
            raise _bad(text) from None
        if not math.isfinite(number) or number < MIN_SIZE:
            raise ValueError(tr("The sizes of a shape are at least {size} mm.", size=_number(MIN_SIZE)))
        values[name] = round(number, 2)
    if kind in EDGE_KINDS:
        if set(values) != {"edge", "rise"}:
            raise ValueError(tr("An arched or hollow edge takes its edge and its rise: arch edge=L2 rise=50."))
        edge = values["edge"].upper()
        if edge not in EDGES:
            raise ValueError(tr("The edge is L1, L2 (the long edges), S1 or S2 (the short edges)."))
        return Feature(kind, edge, rise=values["rise"])
    wanted = {"corner", "radius"} if kind == "round" else {"corner", "length", "width"}
    if set(values) != wanted:
        raise ValueError(tr("A rounded corner takes its corner and its radius; a chamfer or a notch its corner, its "
                            "length and its width."))
    return Feature(kind, _corner(values["corner"]), values.get("radius", 0.0), values.get("length", 0.0),
                   values.get("width", 0.0))


def parse_shape(text: str) -> tuple[Feature, ...]:
    if not isinstance(text, str):
        raise ValueError(tr("The shape of a part is text."))
    if len(text) > MAX_TEXT:
        raise ValueError(tr("This shape is too long."))
    items = tuple(_parse_one(item.strip()) for item in text.split(";") if item.strip())
    if not items:
        raise ValueError(tr("There is no shape in the text."))
    if any(f.kind == "outline" for f in items) and len(items) > 1:
        raise ValueError(tr("An own outline stands alone: it is the whole shape."))
    taken: dict[str, str] = {}
    for feature in items:
        places = (feature.at,) if feature.kind in CORNER_KINDS else _edge_places(feature.at) \
            if feature.kind in EDGE_KINDS else ()
        for place in places:
            if place in taken:
                raise ValueError(tr("{place} is shaped twice; an arched or hollow edge keeps its corners square.",
                                    place=place))
            taken[place] = feature.kind
    order = {name: k for k, name in enumerate(CORNERS + EDGES)}
    return tuple(sorted(items, key=lambda f: (f.kind == "outline", f.kind in EDGE_KINDS, order.get(f.at, 0))))


def _edge_places(edge: str) -> tuple[str, ...]:
    """An edge and the two corners at its ends (which it keeps square)."""
    k = EDGES.index(edge)
    return (edge, CORNERS[k], CORNERS[(k + 1) % 4])


def shape_text(features) -> str:
    return "; ".join(f.text() for f in features)


def normalise_text(value) -> str:
    """The exception key's parser: the canonical text (the same shape always reads the same)."""
    return shape_text(parse_shape(value))


# ------------------------------------------------------------------------------------------------ the outline
def _corner_points(length: float, width: float) -> list[tuple[float, float]]:
    return [(0.0, 0.0), (length, 0.0), (length, width), (0.0, width)]


@lru_cache(maxsize=512)
def outline(text: str, length: float, width: float) -> tuple[Vertex, ...]:
    """The board's outline, anticlockwise, in (u, v) from its S1L1 corner; a translated ValueError when the shape does
    not fit a board this long and wide."""
    features = parse_shape(text)
    if features[0].kind == "outline":
        found = _anticlockwise(features[0].points)
    else:
        found = _from_features(features, length, width)
    _check_outline(found, length, width)
    return found


def _from_features(features, length: float, width: float) -> tuple[Vertex, ...]:
    corners = _corner_points(length, width)
    at = {f.at: f for f in features}
    sides = (length, width, length, width)          # the length of each edge (EDGES order)
    for k, edge in enumerate(EDGES):               # the corners at both ends of an edge leave some of it
        taken = sum(_take(at.get(corner), edge) for corner in (CORNERS[k], CORNERS[(k + 1) % 4]))
        if taken >= sides[k] - EPS:
            raise ValueError(tr("The corners of edge {edge} take more than its {size} mm.", edge=edge,
                                size=_number(sides[k])))
    for feature in features:
        if feature.kind in EDGE_KINDS:
            k = EDGES.index(feature.at)
            across = sides[(k + 1) % 4]
            if feature.rise >= across - EPS:
                raise ValueError(tr("The rise of edge {edge} must stay under the board's {size} mm.",
                                    edge=feature.at, size=_number(across)))
            if feature.rise > sides[k] / 2 + EPS:
                raise ValueError(tr("An arched or hollow edge is at most a half circle: a rise up to {size} mm.",
                                    size=_number(sides[k] / 2)))
    found: list[Vertex] = []
    for k, corner in enumerate(CORNERS):
        point = corners[k]
        incoming = _direction(corners[k - 1], point)
        outgoing = _direction(point, corners[(k + 1) % 4])
        feature = at.get(corner)
        before, after = EDGES[k - 1], EDGES[k]      # the edge that ends here and the one that starts here
        lifted = [f for f in (at.get(before), at.get(after)) if f is not None and f.kind == "arch"]
        if lifted:                                  # an arch lowers its ends: the corner moves along the other edge
            arch = lifted[0]
            normal = _inward(_edge_direction(arch.at, corners))
            points = [(point[0] + normal[0] * arch.rise, point[1] + normal[1] * arch.rise)]
        elif feature is None:
            points = [point]
        elif feature.kind == "round":
            r = feature.radius
            points = [_along(point, incoming, -r), _along(point, outgoing, r)]
        else:
            first = feature.length if abs(incoming[0]) > 0.5 else feature.width
            second = feature.length if abs(outgoing[0]) > 0.5 else feature.width
            if feature.kind == "chamfer":
                points = [_along(point, incoming, -first), _along(point, outgoing, second)]
            else:
                inner = _along(_along(point, incoming, -first), outgoing, second)
                points = [_along(point, incoming, -first), inner, _along(point, outgoing, second)]
        bulges = [0.0] * len(points)
        if feature is not None and feature.kind == "round":
            bulges[0] = math.tan(math.pi / 8)       # a convex quarter circle: bows out of its chord
        edge = at.get(after)
        if edge is not None and edge.kind in EDGE_KINDS:
            bow = 2 * edge.rise / sides[k]          # the chord stays as long as the edge (an arch's ends lowered)
            bulges[-1] = bow if edge.kind == "arch" else -bow
        found += [(round(p[0], 4), round(p[1], 4), round(b, 6)) for p, b in zip(points, bulges)]
    return tuple(found)


def _take(feature, edge: str) -> float:
    """How much of ``edge`` a corner's feature takes from its end."""
    if feature is None or feature.kind not in CORNER_KINDS:
        return 0.0
    if feature.kind == "round":
        return feature.radius
    return feature.length if edge.startswith("L") else feature.width


def _direction(a: tuple, b: tuple) -> tuple[float, float]:
    d = math.dist(a, b)
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d)


def _edge_direction(edge: str, corners: list) -> tuple[float, float]:
    k = EDGES.index(edge)
    return _direction(corners[k], corners[(k + 1) % 4])


def _inward(direction: tuple) -> tuple[float, float]:
    """Left of the way round (inside an anticlockwise outline)."""
    return (-direction[1], direction[0])


def _along(point: tuple, direction: tuple, distance: float) -> tuple[float, float]:
    return (point[0] + direction[0] * distance, point[1] + direction[1] * distance)


def _anticlockwise(points: tuple) -> tuple[Vertex, ...]:
    points = tuple(points)
    if _signed_area(polygon(points)) >= 0:
        return points
    n = len(points)
    return tuple((points[n - 1 - j][0], points[n - 1 - j][1], -points[(n - 2 - j) % n][2] + 0.0) for j in range(n))


def arc(a: tuple, b: tuple, bulge: float) -> tuple[tuple[float, float], float, float, float]:
    """(centre, radius, start angle, sweep) of the edge from ``a`` to ``b`` with this bulge (sweep > 0:
    anticlockwise)."""
    chord = math.dist(a[:2], b[:2])
    sweep = 4 * math.atan(bulge)
    radius = chord / (2 * math.sin(abs(sweep) / 2))
    middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    left = (-(b[1] - a[1]) / chord, (b[0] - a[0]) / chord)
    h = chord * (1 - bulge * bulge) / (4 * bulge)
    centre = (middle[0] + left[0] * h, middle[1] + left[1] * h)
    return centre, radius, math.atan2(a[1] - centre[1], a[0] - centre[0]), sweep


def arc_middle(a: tuple, b: tuple, bulge: float) -> tuple[float, float]:
    """The point half way along the edge from ``a`` to ``b`` (its sagitta off the chord's middle)."""
    chord = math.dist(a[:2], b[:2])
    left = (-(b[1] - a[1]) / chord, (b[0] - a[0]) / chord)
    sagitta = bulge * chord / 2
    return ((a[0] + b[0]) / 2 - left[0] * sagitta, (a[1] + b[1]) / 2 - left[1] * sagitta)


def polygon(vertices, step: float = ARC_STEP) -> list[tuple[float, float]]:
    """The outline as corners only: every arc a corner each ``step`` radians."""
    found = []
    n = len(vertices)
    for k, a in enumerate(vertices):
        b = vertices[(k + 1) % n]
        found.append((a[0], a[1]))
        if abs(a[2]) > EPS and math.dist(a[:2], b[:2]) > EPS:
            centre, radius, start, sweep = arc(a, b, a[2])
            count = max(2, math.ceil(abs(sweep) / step))
            found += [(centre[0] + radius * math.cos(start + sweep * i / count),
                       centre[1] + radius * math.sin(start + sweep * i / count)) for i in range(1, count)]
    return found


def chord_polygon(vertices, tolerance: float = 0.05) -> list[tuple[float, float]]:
    """The outline as corners only, every arc within ``tolerance`` mm (what a router's straight moves follow)."""
    found = []
    n = len(vertices)
    for k, a in enumerate(vertices):
        b = vertices[(k + 1) % n]
        found.append((a[0], a[1]))
        if abs(a[2]) > EPS and math.dist(a[:2], b[:2]) > EPS:
            centre, radius, start, sweep = arc(a, b, a[2])
            step = 2 * math.acos(max(-1.0, 1 - tolerance / radius)) if radius > tolerance else ARC_STEP
            count = max(2, math.ceil(abs(sweep) / max(step, math.radians(0.5))))
            found += [(centre[0] + radius * math.cos(start + sweep * i / count),
                       centre[1] + radius * math.sin(start + sweep * i / count)) for i in range(1, count)]
    return found


def _signed_area(points: list) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


def area(vertices) -> float:
    return abs(_signed_area(polygon(vertices, math.radians(1))))


def clip_strip(vertices, along: int, low: float, high: float) -> list[tuple[float, float, tuple | None]]:
    """December 2026 (a split back): the part of an outline between ``low`` and ``high`` along u (``along`` 0) or v
    (1), as (u, v, centre of the arc to the next corner or None); the arcs cut where the strip ends them."""
    edges = []
    for j, (u, v, curve) in enumerate(vertices):
        nxt = vertices[(j + 1) % len(vertices)]
        edges.append(((u, v), (nxt[0], nxt[1]), arc((u, v), nxt[:2], curve) if abs(curve) > EPS else None))
    for keep_above, at in ((True, low), (False, high)):
        edges = _clip_edges(edges, along, at, keep_above)
        if not edges:
            return []
    found: list[tuple[float, float, tuple | None]] = []
    for start, _, circle in edges:
        point = (start[0], start[1], circle[0] if circle else None)
        if found and math.dist(found[-1][:2], start) < EPS:
            found[-1] = point
        else:
            found.append(point)
    if len(found) > 1 and math.dist(found[0][:2], found[-1][:2]) < EPS:
        found.pop()
    return found


def _clip_edges(edges: list, along: int, at: float, keep_above: bool) -> list:
    """The closed run of edges (start, end, arc or None) on one side of the line u = ``at`` (v = ``at``); where it
    leaves the side and comes back a straight edge along the line joins the two."""
    def inside(point) -> bool:
        return point[along] >= at - EPS if keep_above else point[along] <= at + EPS

    pieces = []
    for start, end, circle in edges:
        cuts = []
        if circle is None:
            d0, d1 = start[along] - at, end[along] - at
            if d0 * d1 < 0:
                s = d0 / (d0 - d1)
                cuts.append(((start[0] + s * (end[0] - start[0]), start[1] + s * (end[1] - start[1])), None))
        else:
            centre, radius, angle, sweep = circle
            offset = at - centre[along]
            if abs(offset) < radius:
                other = math.sqrt(radius * radius - offset * offset)
                for sign in (1, -1):
                    point = [0.0, 0.0]
                    point[along], point[1 - along] = at, centre[1 - along] + sign * other
                    turn = math.atan2(point[1] - centre[1], point[0] - centre[0]) - angle
                    turn = turn % (2 * math.pi) if sweep > 0 else -((-turn) % (2 * math.pi))
                    if EPS < abs(turn) < abs(sweep) - EPS:
                        cuts.append((tuple(point), turn))
                cuts.sort(key=lambda c: abs(c[1]))
        points = [start] + [p for p, _ in cuts] + [end]
        for a, b in zip(points, points[1:]):
            if math.dist(a, b) < EPS:
                continue
            if circle is None:
                middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                piece_arc = None
            else:
                centre, radius = circle[0], circle[1]
                ta = math.atan2(a[1] - centre[1], a[0] - centre[0])
                tb = math.atan2(b[1] - centre[1], b[0] - centre[0])
                step = (tb - ta) % (2 * math.pi) if circle[3] > 0 else -((ta - tb) % (2 * math.pi))
                middle = (centre[0] + radius * math.cos(ta + step / 2), centre[1] + radius * math.sin(ta + step / 2))
                piece_arc = (centre, radius, ta, step)
            if inside(middle):
                pieces.append((a, b, piece_arc))
    result = []
    for j, (a, b, piece_arc) in enumerate(pieces):
        result.append((a, b, piece_arc))
        following = pieces[(j + 1) % len(pieces)][0]
        if math.dist(b, following) > EPS:           # left the side here, back at ``following``: along the line
            result.append((b, following, None))
    return result


def perimeter(vertices) -> float:
    total = 0.0
    n = len(vertices)
    for k, a in enumerate(vertices):
        b = vertices[(k + 1) % n]
        chord = math.dist(a[:2], b[:2])
        if abs(a[2]) > EPS and chord > EPS:
            _, radius, _, sweep = arc(a, b, a[2])
            total += radius * abs(sweep)
        else:
            total += chord
    return total


def _check_outline(vertices, length: float, width: float) -> None:
    points = polygon(vertices)
    for u, v in points:
        if not (-ON_EDGE <= u <= length + ON_EDGE and -ON_EDGE <= v <= width + ON_EDGE):
            raise ValueError(tr("The shape goes past the board ({length} × {width} mm).", length=_number(length),
                                width=_number(width)))
    if _crossing(points):
        raise ValueError(tr("The outline crosses itself."))
    if abs(_signed_area(points)) < 1.0:
        raise ValueError(tr("The shape leaves nothing of the board."))


def _crossing(points: list) -> bool:
    """Two edges of the closed polygon meet anywhere but at the corner they share."""
    n = len(points)
    edges = [(points[k], points[(k + 1) % n]) for k in range(n)]
    boxes = [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for a, b in edges]
    for i in range(n):
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue
            p, q = boxes[i], boxes[j]
            if p[2] < q[0] - EPS or q[2] < p[0] - EPS or p[3] < q[1] - EPS or q[3] < p[1] - EPS:
                continue
            if _segments_meet(*edges[i], *edges[j]):
                return True
    return False


def _segments_meet(a, b, c, d) -> bool:
    def side(p, q, r):
        value = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(value) < 1e-9 else (1 if value > 0 else -1)
    s1, s2, s3, s4 = side(a, b, c), side(a, b, d), side(c, d, a), side(c, d, b)
    if s1 != s2 and s3 != s4 and 0 not in (s1, s2, s3, s4):
        return True
    def on(p, q, r):
        return min(p[0], q[0]) - EPS <= r[0] <= max(p[0], q[0]) + EPS and \
            min(p[1], q[1]) - EPS <= r[1] <= max(p[1], q[1]) + EPS
    return (s1 == 0 and on(a, b, c)) or (s2 == 0 and on(a, b, d)) or (s3 == 0 and on(c, d, a)) or \
        (s4 == 0 and on(c, d, b))


def inside(points: list, point: tuple) -> bool:
    """The point lies inside the polygon (even-odd)."""
    x, y = point
    found = False
    n = len(points)
    for k in range(n):
        (x0, y0), (x1, y1) = points[k], points[(k + 1) % n]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            found = not found
    return found


def edge_distance(points: list, point: tuple) -> float:
    """The distance from the point to the polygon's outline."""
    best = math.inf
    n = len(points)
    for k in range(n):
        a, b = points[k], points[(k + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        span = dx * dx + dy * dy
        t = 0.0 if span < EPS else max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / span))
        best = min(best, math.dist(point, (a[0] + dx * t, a[1] + dy * t)))
    return best


def crossings(points: list, along: int, at: float) -> list[tuple[float, float]]:
    """Where the line ``u = at`` (``along`` 0) or ``v = at`` (``along`` 1) runs inside the polygon: the spans of the
    other coordinate, low to high (a section through a shaped board)."""
    other = 1 - along
    hits = []
    n = len(points)
    for k in range(n):
        a, b = points[k], points[(k + 1) % n]
        if (a[along] > at) != (b[along] > at):
            t = (at - a[along]) / (b[along] - a[along])
            hits.append(a[other] + (b[other] - a[other]) * t)
    hits.sort()
    return [(hits[i], hits[i + 1]) for i in range(0, len(hits) - 1, 2)]


# ------------------------------------------------------------------------------------------------ on a board
def board_size(size: tuple, thickness_axis: str) -> tuple[float, float]:
    """(length, width) of a board of this part-local ``size``."""
    _, length, width = board_axes(size, thickness_axis)
    return size[length], size[width]


def fit(text: str, size: tuple, thickness_axis: str) -> tuple[Vertex, ...]:
    length, width = board_size(size, thickness_axis)
    return outline(text, round(length, 4), round(width, 4))


def local(u: float, v: float, size: tuple, thickness_axis: str, t: float = 0.0) -> tuple[float, float, float]:
    """A point of the board's outline in part-local coordinates (``t`` along its thickness)."""
    thickness, length, width = board_axes(size, thickness_axis)
    point = [0.0, 0.0, 0.0]
    point[length], point[width], point[thickness] = u, v, t
    return tuple(point)


def to_board(point: tuple, size: tuple, thickness_axis: str) -> tuple[float, float]:
    """A part-local point as (u, v) on the board."""
    _, length, width = board_axes(size, thickness_axis)
    return point[length], point[width]


# ------------------------------------------------------------------------------------------------ in words
def describe(feature: Feature, names: dict[str, str] | None = None) -> str:
    """In words: "Rounded corner R50 (front edge · bottom edge)"."""
    names = names or {}

    def place(code: str) -> str:
        if code in CORNERS:
            return f"{names.get(code[:2], code[:2])} · {names.get(code[2:], code[2:])}"
        return names.get(code, code)
    if feature.kind == "round":
        return tr("Rounded corner R{radius} ({place})", radius=_number(feature.radius), place=place(feature.at))
    if feature.kind == "chamfer":
        return tr("Chamfered corner {length} × {width} mm ({place})", length=_number(feature.length),
                  width=_number(feature.width), place=place(feature.at))
    if feature.kind == "notch":
        return tr("Notch {length} × {width} mm ({place})", length=_number(feature.length),
                  width=_number(feature.width), place=place(feature.at))
    if feature.kind == "arch":
        return tr("Arched edge, rise {rise} mm ({place})", rise=_number(feature.rise), place=place(feature.at))
    if feature.kind == "hollow":
        return tr("Hollow edge, {rise} mm in ({place})", rise=_number(feature.rise), place=place(feature.at))
    arcs = sum(1 for p in feature.points if abs(p[2]) > EPS)
    return tr("Own outline: {count} corners, {arcs} arcs", count=len(feature.points), arcs=arcs)


def summary(text: str) -> str:
    """The whole shape in a few words (the cut list, the labels): "R50 · notch 100×70"."""
    try:
        features = parse_shape(text)
    except ValueError:
        return ""
    words = []
    for f in features:
        place = f" ({f.at[:2]}·{f.at[2:]})" if f.at in CORNERS else f" ({f.at})"
        if f.kind == "round":
            words.append(f"R{_number(f.radius)}" + place)
        elif f.kind == "chamfer":
            words.append(tr("chamfer {length}×{width}", length=_number(f.length), width=_number(f.width)) + place)
        elif f.kind == "notch":
            words.append(tr("notch {length}×{width}", length=_number(f.length), width=_number(f.width)) + place)
        elif f.kind == "arch":
            words.append(tr("arch {rise}", rise=_number(f.rise)) + place)
        elif f.kind == "hollow":
            words.append(tr("hollow {rise}", rise=_number(f.rise)) + place)
        else:
            words.append(tr("own outline"))
    return "; ".join(words)


def kind_name(kind: str) -> str:
    return {"round": tr("Rounded corner"), "chamfer": tr("Chamfered corner"), "notch": tr("Notched corner"),
            "arch": tr("Arched edge"), "hollow": tr("Hollow edge"), "outline": tr("Own outline")}.get(kind, kind)


__all__ = ["CORNERS", "CORNER_KINDS", "EDGES", "EDGE_KINDS", "Feature", "KIND", "KINDS", "arc", "arc_middle", "area",
           "board_size", "chord_polygon", "clip_strip", "crossings", "describe", "edge_distance", "fit", "inside", "kind_name",
           "local", "normalise_text", "outline", "parse_shape", "perimeter", "polygon", "shape_text", "summary",
           "to_board"]
