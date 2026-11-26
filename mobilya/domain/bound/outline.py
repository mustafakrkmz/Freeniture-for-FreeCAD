"""Boards between faces at an angle (stage BP4): a board as a convex solid cut from its slab. Pure Python.

A bound part between square faces is a box. Between faces at an angle (a sloped ceiling, an angled wall, the face of
a board standing at an angle) it is still a flat board — its two large faces stay square to the placing face — but
its outline becomes a trapezoid, a triangle or another convex polygon, and an end against a face tilted across the
thickness gets a bevelled edge. Every such board is the intersection of **half-spaces** (``Half``: the points ``p``
with ``normal · p ≥ offset``): the two of its thickness (``t1``, ``t2``) and one for each face that ends it (``a1``,
``a2``, ``b1``, ``b2``), plus the cuts another part asks for (a bisector corner, ``cut:<role>``).

``Solid`` is that intersection: its corners (with the ``Lin`` of each, so the native expressions of the box around
it still follow the faces), its faces (each named by the half-space that made it, anticlockwise seen from outside),
its volume and its box. ``Shape`` is the same solid as data (vertices relative to the corner of its box), which is
what the CAD layer stores on the board and every output reads: the outline of a face seen from outside, the
projection a saw or a router cuts, the true length of every edge (edge bands), the bevels, the kind of shape
(trapezoid, triangle …).
"""
from dataclasses import dataclass
import math
from typing import Any, Iterable

from mobilya.i18n import tr
from .geometry import Lin, dot

EPS = 1e-6              # mm: a point this close to a plane lies on it
MERGE = 1e-5            # mm: two corners this close are one corner
FAR = 1.0e7             # mm: the box that tells an open board (it reaches it) from a closed one
MIN_AREA = 1e-3         # mm²: a face smaller than this is an edge or a point of the solid
ROUND = 6               # decimals of the stored shape
PARALLEL_EDGES = 1e-4   # |sin| under which two edges of an outline are parallel (a trapezoid's sides)
SQUARE = 1e-6           # |component| under which a face is square to an axis

KINDS = ("rectangle", "trapezoid", "triangle", "quadrilateral", "polygon")
KIND_NAMES = {"rectangle": "rectangle", "trapezoid": "trapezoid", "triangle": "triangle",
              "quadrilateral": "quadrilateral", "polygon": "polygon"}


class OpenBoard(ValueError):
    """The half-spaces leave the board open on one side (it would run on for ever)."""


class EmptyBoard(ValueError):
    """The half-spaces leave nothing of the board."""


@dataclass(frozen=True)
class Half:
    """The points ``p`` (host frame) with ``normal · p ≥ offset``; ``tag`` names the face of the board it makes."""
    normal: tuple[float, float, float]
    offset: Lin
    tag: str

    def distance(self, point: Iterable[float]) -> float:
        """How far inside (positive) or outside the point is."""
        return dot(self.normal, point) - self.offset.value


def square(axis: int, sign: int, coordinate: Lin, tag: str) -> Half:
    """``sign · x[axis] ≥ sign · coordinate``: the side of a square plane."""
    normal = [0.0, 0.0, 0.0]
    normal[axis] = float(sign)
    return Half(tuple(normal), coordinate.scale(float(sign)), tag)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a) -> float:
    return math.sqrt(dot(a, a))


def _unit(a):
    length = _norm(a)
    return tuple(v / length for v in a) if length > 1e-15 else (0.0, 0.0, 0.0)


def _det(m) -> float:
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def _inverse(m) -> list[list[float]] | None:
    det = _det(m)
    if abs(det) < 1e-12:
        return None
    c = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            rows = [r for r in range(3) if r != j]
            cols = [k for k in range(3) if k != i]
            minor = m[rows[0]][cols[0]] * m[rows[1]][cols[1]] - m[rows[0]][cols[1]] * m[rows[1]][cols[0]]
            c[i][j] = ((-1) ** (i + j)) * minor / det
    return c


@dataclass(frozen=True)
class Face:
    tag: str
    loop: tuple[int, ...]                  # corner indices, anticlockwise seen from outside
    normal: tuple[float, float, float]     # outward


@dataclass
class Solid:
    """A convex board: the intersection of its half-spaces."""
    halves: tuple[Half, ...]
    points: list[tuple[float, float, float]]
    lins: list[tuple[Lin, Lin, Lin]]
    faces: list[Face]

    @property
    def volume(self) -> float:
        return _volume(self.points, [f.loop for f in self.faces])

    def bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        return (tuple(min(p[i] for p in self.points) for i in range(3)),
                tuple(max(p[i] for p in self.points) for i in range(3)))

    def low(self, axis: int) -> Lin:
        index = min(range(len(self.points)), key=lambda k: (self.points[k][axis], k))
        return self.lins[index][axis]

    def high(self, axis: int) -> Lin:
        index = max(range(len(self.points)), key=lambda k: (self.points[k][axis], -k))
        return self.lins[index][axis]

    def face(self, tag: str) -> Face | None:
        return next((f for f in self.faces if f.tag == tag), None)

    def polygon(self, tag: str) -> list[tuple[float, float, float]]:
        face = self.face(tag)
        return [self.points[i] for i in face.loop] if face is not None else []

    def on(self, tag: str) -> list[tuple[float, float, float]]:
        """The corners lying on a half-space's plane (also where it only touches the solid in an edge or a point)."""
        half = next((h for h in self.halves if h.tag == tag), None)
        if half is None:
            return []
        return [p for p in self.points if abs(half.distance(p)) <= EPS * 10]

    def centre(self) -> tuple[float, float, float]:
        return tuple(sum(p[i] for p in self.points) / len(self.points) for i in range(3))

    def shape(self, origin: Iterable[float]) -> "Shape":
        """The solid as data, relative to ``origin`` (the low corner of the board's box)."""
        o = tuple(origin)
        vertices = tuple(tuple(round(p[i] - o[i], ROUND) + 0.0 for i in range(3)) for p in self.points)
        return Shape(vertices, tuple((f.tag, f.loop) for f in self.faces))


def build(halves: Iterable[Half]) -> Solid:
    """The convex solid of the half-spaces (raises ``EmptyBoard`` or ``OpenBoard``)."""
    unique: list[Half] = []
    for half in halves:
        n = _unit(half.normal)
        if _norm(n) < 0.5:
            continue
        scale = _norm(half.normal)
        half = Half(n, half.offset.scale(1.0 / scale), half.tag) if abs(scale - 1.0) > 1e-12 else half
        if any(dot(other.normal, half.normal) > 1 - 1e-12 and abs(other.offset.value - half.offset.value) < EPS
               for other in unique):
            continue                      # the same plane twice (a square end touching the face it replaces)
        unique.append(half)
    far = [Half(tuple(float(s) if i == axis else 0.0 for i in range(3)), Lin.constant(-FAR), "far")
           for axis in range(3) for s in (1, -1)]
    planes = unique + far
    found: list[list] = []                # [point, {plane indices}, best (det, triple)]
    count = len(planes)
    for i in range(count):
        for j in range(i + 1, count):
            for k in range(j + 1, count):
                m = [planes[i].normal, planes[j].normal, planes[k].normal]
                det = _det(m)
                if abs(det) < 1e-9:
                    continue
                inverse = _inverse(m)
                b = (planes[i].offset.value, planes[j].offset.value, planes[k].offset.value)
                point = tuple(sum(inverse[r][s] * b[s] for s in range(3)) for r in range(3))
                if any(h.distance(point) < -EPS * max(1.0, _norm(point) * 1e-6) for h in planes):
                    continue
                for item in found:
                    if math.dist(item[0], point) <= MERGE:
                        item[1].update((i, j, k))
                        if abs(det) > abs(item[2][0]):
                            item[2] = (det, (i, j, k))
                        break
                else:
                    found.append([point, {i, j, k}, (det, (i, j, k))])
    if not found:
        raise EmptyBoard("empty")
    far_index = set(range(len(unique), count))
    if any(item[1] & far_index for item in found):
        raise OpenBoard("open")
    points = [item[0] for item in found]
    lins = []
    for item in found:
        _, triple = item[2]
        m = [planes[t].normal for t in triple]
        inverse = _inverse(m)
        lins.append(tuple(_combine([(inverse[r][s], planes[triple[s]].offset) for s in range(3)], item[0][r])
                          for r in range(3)))
    faces = []
    for index, half in enumerate(unique):
        members = [k for k, item in enumerate(found) if abs(half.distance(points[k])) <= EPS * 10]
        if len(members) < 3:
            continue
        outward = tuple(-v for v in half.normal)
        loop = _ordered(points, members, outward)
        if _area(points, loop) < MIN_AREA:
            continue
        faces.append(Face(half.tag, tuple(loop), outward))
    solid = Solid(tuple(unique), points, lins, faces)
    if solid.volume < 1e-3:
        raise EmptyBoard("flat")
    return solid


def _combine(parts: list[tuple[float, Lin]], value: float) -> Lin:
    """Σ coefficient × Lin, with the value of the solved corner (the same, without rounding noise)."""
    total = Lin.constant(0.0)
    for coefficient, lin in parts:
        if abs(coefficient) > 1e-15:
            total = total + lin.scale(coefficient)
    return Lin(value, total.terms, total.const) if total.terms else Lin.constant(value)


def _ordered(points, members: list[int], outward) -> list[int]:
    centre = tuple(sum(points[k][i] for k in members) / len(members) for i in range(3))
    first = next((k for k in members if math.dist(points[k], centre) > 1e-9), members[0])
    u = _unit(_sub(points[first], centre))
    w = _cross(outward, u)
    return sorted(members, key=lambda k: math.atan2(dot(_sub(points[k], centre), w), dot(_sub(points[k], centre), u)))


def _area(points, loop) -> float:
    total = (0.0, 0.0, 0.0)
    for index, k in enumerate(loop):
        a, b = points[k], points[loop[(index + 1) % len(loop)]]
        total = (total[0] + a[1] * b[2] - a[2] * b[1], total[1] + a[2] * b[0] - a[0] * b[2],
                 total[2] + a[0] * b[1] - a[1] * b[0])
    return _norm(total) / 2


def _volume(points, loops) -> float:
    if not points:
        return 0.0
    c = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
    total = 0.0
    for loop in loops:
        a = _sub(points[loop[0]], c)
        for index in range(1, len(loop) - 1):
            b, d = _sub(points[loop[index]], c), _sub(points[loop[index + 1]], c)
            total += dot(a, _cross(b, d)) / 6
    return total


# ---------------------------------------------------------------------------------------------- as data
@dataclass(frozen=True)
class Shape:
    """A board's solid as stored and read by the outputs: corners relative to the low corner of its box (host axes)
    and faces (tag, corner indices anticlockwise from outside)."""
    vertices: tuple[tuple[float, float, float], ...]
    faces: tuple[tuple[str, tuple[int, ...]], ...]

    def to_json(self) -> dict[str, Any]:
        return {"vertices": [list(v) for v in self.vertices],
                "faces": [{"tag": tag, "loop": list(loop)} for tag, loop in self.faces]}

    @classmethod
    def from_json(cls, data: Any) -> "Shape | None":
        if not isinstance(data, dict) or not data.get("vertices"):
            return None
        try:
            vertices = tuple(tuple(float(v) for v in point) for point in data["vertices"])
            faces = tuple((str(face["tag"]), tuple(int(i) for i in face["loop"])) for face in data["faces"])
        except (KeyError, TypeError, ValueError):
            return None
        if any(len(v) != 3 for v in vertices) or any(i >= len(vertices) for _, loop in faces for i in loop):
            return None
        return cls(vertices, faces)

    @property
    def volume(self) -> float:
        return _volume(list(self.vertices), [loop for _, loop in self.faces])

    def tags(self) -> list[str]:
        return [tag for tag, _ in self.faces]

    def polygon(self, tag: str) -> list[tuple[float, float, float]]:
        loop = next((loop for t, loop in self.faces if t == tag), None)
        return [self.vertices[i] for i in loop] if loop is not None else []

    def normal(self, tag: str) -> tuple[float, float, float]:
        """The outward normal of a face (from its corners)."""
        points = self.polygon(tag)
        total = (0.0, 0.0, 0.0)
        for index, a in enumerate(points):
            b = points[(index + 1) % len(points)]
            total = (total[0] + a[1] * b[2] - a[2] * b[1], total[1] + a[2] * b[0] - a[0] * b[2],
                     total[2] + a[0] * b[1] - a[1] * b[0])
        return _unit(total)

    def area(self, tag: str) -> float:
        points = self.polygon(tag)
        return _area(points, list(range(len(points)))) if len(points) >= 3 else 0.0

    def projected(self, u_axis: int, v_axis: int, flip_u: float | None = None) -> list[tuple[float, float]]:
        """The convex hull of the solid seen along the third axis, in (u, v); ``flip_u`` mirrors u (u → flip_u − u).
        Anticlockwise. This is what a saw or a router square to the board cuts: a bevel is cut afterwards."""
        points = [(p[u_axis] if flip_u is None else flip_u - p[u_axis], p[v_axis]) for p in self.vertices]
        return simplified(hull(points))

    def face_outline(self, tag: str, u_axis: int, v_axis: int, flip_u: float | None = None
                     ) -> list[tuple[float, float]]:
        """One face's polygon in (u, v) (its own corners; a face square to the view keeps its true shape)."""
        points = [(p[u_axis] if flip_u is None else flip_u - p[u_axis], p[v_axis]) for p in self.polygon(tag)]
        return simplified(hull(points)) if len(points) >= 3 else []

    def tag_under(self, point: tuple[float, float], u_axis: int, v_axis: int, flip_u: float | None = None) -> str:
        """The edge face (not a large face) whose outline in (u, v) runs under a point of the projection's edge."""
        best, found = math.inf, ""
        for tag, loop in self.faces:
            if tag in ("t1", "t2"):
                continue
            polygon = [((self.vertices[i][u_axis] if flip_u is None else flip_u - self.vertices[i][u_axis]),
                        self.vertices[i][v_axis]) for i in loop]
            for index, a in enumerate(polygon):
                b = polygon[(index + 1) % len(polygon)]
                dx, dy = b[0] - a[0], b[1] - a[1]
                length = dx * dx + dy * dy
                t = 0.0 if length < 1e-12 else max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy)
                                                             / length))
                distance = math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy)
                if distance < best - 1e-9:
                    best, found = distance, tag
        return found

    def bevel(self, tag: str, t_axis: int) -> float:
        """Degrees a face is off square to the board's large faces (0: a square edge)."""
        if tag in ("t1", "t2"):
            return 0.0
        component = abs(self.normal(tag)[t_axis])
        return math.degrees(math.asin(min(1.0, component))) if component > SQUARE else 0.0

    def edge_length(self, tag: str, t_axis: int) -> float:
        """The true length of an edge face along the board (its longest side lying in a large face): what an edge
        band covers."""
        points = self.polygon(tag)
        if len(points) < 2:
            return 0.0
        lows = min(p[t_axis] for p in self.vertices)
        highs = max(p[t_axis] for p in self.vertices)
        best = 0.0
        for index, a in enumerate(points):
            b = points[(index + 1) % len(points)]
            on_face = any(abs(a[t_axis] - level) < 1e-4 and abs(b[t_axis] - level) < 1e-4 for level in (lows, highs))
            if on_face:
                best = max(best, math.dist(a, b))
        return best


def sides(shape: Shape) -> tuple[str, ...]:
    """The sides of the box (``+x`` …) that are faces of the board (another part may be bound to them)."""
    from .geometry import SIDES
    found = []
    for side in SIDES:
        axis, sign = "xyz".index(side[1]), (1.0 if side[0] == "+" else -1.0)
        if any(abs(shape.normal(tag)[axis] - sign) < 1e-6 for tag in shape.tags()):
            found.append(side)
    return tuple(found)


def offcuts(solid: Solid, origin: Iterable[float], size: Iterable[float], overshoot: float = 1.0) -> list[Shape]:
    """What the saw takes off the board's box: one convex piece per face that cuts the box (the box made
    ``overshoot`` larger all round, so no face of a piece lies on a face of the box), relative to ``origin`` (the
    box's low corner). The 3D model is the box minus these pieces."""
    o, size = tuple(origin), tuple(size)
    corners = [tuple(o[i] + (size[i] if (k >> i) & 1 else 0.0) for i in range(3)) for k in range(8)]
    pieces = []
    for half in solid.halves:
        if all(half.distance(c) >= -EPS * 10 for c in corners):
            continue                      # a face of the box itself (or one that cuts nothing)
        box = [square(axis, sign, Lin.constant(o[axis] - overshoot if sign > 0 else o[axis] + size[axis] + overshoot),
                      "box") for axis in range(3) for sign in (1, -1)]
        outside = Half(tuple(-v for v in half.normal), half.offset.scale(-1.0), half.tag)
        try:
            piece = build(box + [outside])
        except (EmptyBoard, OpenBoard):
            continue
        pieces.append(piece.shape(o))
    return pieces


def hull(points: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    """The convex hull, anticlockwise (Andrew's monotone chain)."""
    unique = sorted({(round(p[0], 6) + 0.0, round(p[1], 6) + 0.0) for p in points})
    if len(unique) <= 2:
        return unique

    def turn(o, a, b) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower: list = []
    for p in unique:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 1e-9:
            lower.pop()
        lower.append(p)
    upper: list = []
    for p in reversed(unique):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 1e-9:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def simplified(points: list[tuple[float, float]], tolerance: float = 1e-4) -> list[tuple[float, float]]:
    """Corners on a straight line between their neighbours left out."""
    result = list(points)
    changed = True
    while changed and len(result) > 3:
        changed = False
        for index in range(len(result)):
            a, b, c = result[index - 1], result[index], result[(index + 1) % len(result)]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            if abs(cross) <= tolerance * max(1.0, math.dist(a, c)) or math.dist(a, b) < tolerance:
                del result[index]
                changed = True
                break
    return result


def polygon_area(points: list[tuple[float, float]]) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


def kind(points: list[tuple[float, float]]) -> str:
    """What a convex outline is, as the workshop names it."""
    count = len(points)
    if count == 3:
        return "triangle"
    if count != 4:
        return "polygon"
    edges = [(points[(i + 1) % 4][0] - points[i][0], points[(i + 1) % 4][1] - points[i][1]) for i in range(4)]

    def parallel(a, b) -> bool:
        return abs(a[0] * b[1] - a[1] * b[0]) <= PARALLEL_EDGES * math.hypot(*a) * math.hypot(*b)
    pairs = [parallel(edges[0], edges[2]), parallel(edges[1], edges[3])]
    if all(pairs):
        square_corner = abs(edges[0][0] * edges[1][0] + edges[0][1] * edges[1][1]) <= \
            PARALLEL_EDGES * math.hypot(*edges[0]) * math.hypot(*edges[1])
        return "rectangle" if square_corner else "quadrilateral"
    return "trapezoid" if any(pairs) else "quadrilateral"


def kind_name(key: str) -> str:
    return tr(KIND_NAMES.get(key, key))


__all__ = ["EmptyBoard", "Face", "Half", "OpenBoard", "Shape", "Solid", "build", "hull", "kind", "kind_name",
           "offcuts", "polygon_area", "sides", "simplified", "square"]
