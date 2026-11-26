"""Lines of a door: chains of straight pieces and circular arcs, closed or open, in the door's own plane (mm).

A path is a tuple of vertices ``(x, y, bulge)``: the bulge belongs to the piece from this vertex to the next and is
``tan(angle / 4)`` of its arc (0: straight, > 0: turning to the left, counter-clockwise), the form DXF files use, so
arcs stay true arcs in the 3D model, the drawings and the machine programs. ``x`` runs along the door's width from
its left edge, ``y`` up its height from its bottom edge, both as seen from the front.

Closed paths are kept counter-clockwise, so "inwards" is always to the left. ``offset`` moves every piece the same
distance sideways (lines stay parallel, arcs keep their centre) and joins the neighbours again where they meet; a
piece that vanishes (a corner radius smaller than the distance) is dropped and its neighbours meet in a sharp corner.
Pure Python.
"""
from dataclasses import dataclass
import math

EPS = 1e-7
JOIN = 1e-4                         # pieces closer than this meet


@dataclass(frozen=True)
class Path:
    vertices: tuple                 # ((x, y, bulge), …)
    closed: bool = True

    def points(self) -> list[tuple[float, float]]:
        return [(v[0], v[1]) for v in self.vertices]

    def segments(self) -> list[tuple[tuple, tuple, float]]:
        """((x0, y0), (x1, y1), bulge) of every piece."""
        v = self.vertices
        count = len(v) if self.closed else len(v) - 1
        return [((v[i][0], v[i][1]), (v[(i + 1) % len(v)][0], v[(i + 1) % len(v)][1]), v[i][2])
                for i in range(count)]

    def translated(self, dx: float, dy: float) -> "Path":
        return Path(tuple((x + dx, y + dy, b) for x, y, b in self.vertices), self.closed)


# ------------------------------------------------------------------------------------------------ one piece
def arc_of(p0: tuple, p1: tuple, bulge: float) -> tuple[tuple[float, float], float, float]:
    """(centre, radius, signed sweep angle) of an arc piece."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    chord = math.hypot(dx, dy)
    sweep = 4 * math.atan(bulge)
    radius = chord / (2 * math.sin(abs(sweep) / 2))
    nx, ny = -dy / chord, dx / chord               # left of the chord
    along = chord / 2 * (1 - bulge * bulge) / (2 * bulge)
    centre = ((p0[0] + p1[0]) / 2 + nx * along, (p0[1] + p1[1]) / 2 + ny * along)
    return centre, radius, sweep


def piece_length(p0: tuple, p1: tuple, bulge: float) -> float:
    if abs(bulge) < EPS:
        return math.dist(p0, p1)
    _, radius, sweep = arc_of(p0, p1, bulge)
    return radius * abs(sweep)


def sample_piece(p0: tuple, p1: tuple, bulge: float, tolerance: float = 0.1) -> list[tuple[float, float]]:
    """Points from p0 to p1 (both included), arcs within ``tolerance`` of the true arc."""
    if abs(bulge) < EPS or math.dist(p0, p1) < EPS:
        return [p0, p1]
    centre, radius, sweep = arc_of(p0, p1, bulge)
    step = 2 * math.acos(max(-1.0, 1 - tolerance / radius)) if radius > tolerance else math.pi / 4
    count = max(2, int(math.ceil(abs(sweep) / max(step, 1e-3))))
    start = math.atan2(p0[1] - centre[1], p0[0] - centre[0])
    points = [p0]
    for k in range(1, count):
        angle = start + sweep * k / count
        points.append((centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle)))
    points.append(p1)
    return points


def tangents(p0: tuple, p1: tuple, bulge: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """Unit directions of travel at the start and at the end of a piece."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy) or 1.0
    if abs(bulge) < EPS:
        return (dx / length, dy / length), (dx / length, dy / length)
    half = 2 * math.atan(bulge)                     # half the sweep: the tangent turns this much from the chord
    def turn(angle: float) -> tuple[float, float]:
        c, s = math.cos(angle), math.sin(angle)
        return ((dx * c - dy * s) / length, (dx * s + dy * c) / length)
    return turn(-half), turn(half)


# ------------------------------------------------------------------------------------------------ whole paths
def sample(path: Path, tolerance: float = 0.1) -> list[tuple[float, float]]:
    """The path as a polyline (a closed one without repeating its first point)."""
    points: list[tuple[float, float]] = []
    for p0, p1, bulge in path.segments():
        points.extend(sample_piece(p0, p1, bulge, tolerance)[:-1])
    if not path.closed and path.vertices:
        points.append(path.points()[-1])
    return points


def length(path: Path) -> float:
    return sum(piece_length(*seg) for seg in path.segments())


def area(path: Path) -> float:
    """Signed area (> 0: counter-clockwise), arcs exact."""
    total = 0.0
    for p0, p1, bulge in path.segments():
        total += (p0[0] * p1[1] - p1[0] * p0[1]) / 2
        if abs(bulge) > EPS:
            _, radius, sweep = arc_of(p0, p1, bulge)
            # A counter-clockwise arc bulges to the right of its chord: outwards of a counter-clockwise path.
            total += math.copysign(radius * radius / 2 * (abs(sweep) - math.sin(abs(sweep))), sweep)
    return total


def bounds(path: Path) -> tuple[float, float, float, float]:
    points = sample(path, 0.05)
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def contains(path: Path, point: tuple, polygon: list | None = None) -> bool:
    """Whether a point is inside a closed path (even-odd)."""
    poly = polygon if polygon is not None else sample(path, 0.05)
    x, y = point
    inside = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def distance(path: Path, point: tuple) -> float:
    """The shortest distance from a point to the path (arcs exact)."""
    best = math.inf
    for p0, p1, bulge in path.segments():
        if abs(bulge) < EPS:
            best = min(best, _segment_distance(point, p0, p1))
            continue
        centre, radius, sweep = arc_of(p0, p1, bulge)
        angle = math.atan2(point[1] - centre[1], point[0] - centre[0])
        start = math.atan2(p0[1] - centre[1], p0[0] - centre[0])
        turned = (angle - start) % (2 * math.pi) if sweep > 0 else (start - angle) % (2 * math.pi)
        if turned <= abs(sweep):
            best = min(best, abs(math.dist(point, centre) - radius))
        else:
            best = min(best, math.dist(point, p0), math.dist(point, p1))
    return best


def _segment_distance(p: tuple, a: tuple, b: tuple) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 < EPS else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def reversed_path(path: Path) -> Path:
    v = path.vertices
    n = len(v)
    if path.closed:
        out = [(v[(n - i) % n][0], v[(n - i) % n][1], -v[(n - i - 1) % n][2]) for i in range(n)]
    else:
        out = [(v[n - 1 - i][0], v[n - 1 - i][1], -v[n - 2 - i][2] if i < n - 1 else 0.0) for i in range(n)]
    return Path(tuple(out), path.closed)


def counter_clockwise(path: Path) -> Path:
    return path if area(path) > 0 else reversed_path(path)


def simple(path: Path) -> bool:
    """Whether a closed path never crosses itself."""
    poly = sample(path, 0.2)
    n = len(poly)
    edges = [(poly[i], poly[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        a0, a1 = edges[i]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b0, b1 = edges[j]
            if _cross(a0, a1, b0, b1):
                return False
    return True


def _cross(a0, a1, b0, b1) -> bool:
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if max(a0[0], a1[0]) < min(b0[0], b1[0]) or max(b0[0], b1[0]) < min(a0[0], a1[0]) or \
            max(a0[1], a1[1]) < min(b0[1], b1[1]) or max(b0[1], b1[1]) < min(a0[1], a1[1]):
        return False
    d1, d2 = side(b0, b1, a0), side(b0, b1, a1)
    d3, d4 = side(a0, a1, b0), side(a0, a1, b1)
    return (d1 * d2 < -1e-9) and (d3 * d4 < -1e-9)


def clip_line(path: Path, axis: int, value: float) -> list[tuple[float, float]]:
    """The intervals of the line ``x = value`` (axis 0) or ``y = value`` (axis 1) inside a closed path."""
    poly = sample(path, 0.02)
    other = 1 - axis
    hits = []
    for p, q in zip(poly, poly[1:] + poly[:1]):
        if (p[axis] > value) != (q[axis] > value):
            t = (value - p[axis]) / (q[axis] - p[axis])
            hits.append(p[other] + t * (q[other] - p[other]))
    hits.sort()
    return [(hits[k], hits[k + 1]) for k in range(0, len(hits) - 1, 2) if hits[k + 1] - hits[k] > EPS]


# ------------------------------------------------------------------------------------------------ building
def rectangle(x0: float, y0: float, x1: float, y1: float, radius: float = 0.0) -> Path:
    """A counter-clockwise rectangle, its corners rounded with ``radius``."""
    if radius <= EPS:
        return Path(((x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)))
    b = math.tan(math.pi / 8)
    r = radius
    return Path(((x0 + r, y0, 0.0), (x1 - r, y0, b), (x1, y0 + r, 0.0), (x1, y1 - r, b), (x1 - r, y1, 0.0),
                 (x0 + r, y1, b), (x0, y1 - r, 0.0), (x0, y0 + r, b)))


def cleaned(vertices: list) -> list:
    """Without pieces shorter than JOIN (their neighbour takes their place)."""
    out = []
    for vertex in vertices:
        if out and math.dist(out[-1][:2], vertex[:2]) < JOIN:
            out[-1] = (out[-1][0], out[-1][1], vertex[2])
            continue
        out.append(vertex)
    while len(out) > 2 and math.dist(out[-1][:2], out[0][:2]) < JOIN:
        out.pop()
    return out


# ------------------------------------------------------------------------------------------------ offset
class OffsetError(ValueError):
    """The path cannot be moved this far (it would vanish or cross itself)."""


@dataclass
class _Piece:
    kind: str                       # "line" | "arc"
    a: tuple                        # line: start; arc: centre
    b: tuple                        # line: end; arc: (radius, ccw)
    start: tuple
    end: tuple
    sweep: float = 0.0              # arc: the original sweep (signed)

    def point_dir(self) -> tuple:
        return (self.end[0] - self.start[0], self.end[1] - self.start[1])


def _offset_piece(p0, p1, bulge, d) -> _Piece | None:
    if abs(bulge) < EPS:
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length_ = math.hypot(dx, dy)
        nx, ny = -dy / length_ * d, dx / length_ * d
        s, e = (p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny)
        return _Piece("line", s, e, s, e)
    centre, radius, sweep = arc_of(p0, p1, bulge)
    new = radius - d if sweep > 0 else radius + d
    if new <= JOIN:
        return None
    k = new / radius
    s = (centre[0] + (p0[0] - centre[0]) * k, centre[1] + (p0[1] - centre[1]) * k)
    e = (centre[0] + (p1[0] - centre[0]) * k, centre[1] + (p1[1] - centre[1]) * k)
    return _Piece("arc", centre, (new, sweep > 0), s, e, sweep)


def _line_line(p, q):
    (a0, a1), (b0, b1) = (p.a, p.b), (q.a, q.b)
    d1 = (a1[0] - a0[0], a1[1] - a0[1])
    d2 = (b1[0] - b0[0], b1[1] - b0[1])
    det = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(det) < 1e-12:
        return []
    t = ((b0[0] - a0[0]) * d2[1] - (b0[1] - a0[1]) * d2[0]) / det
    return [(a0[0] + t * d1[0], a0[1] + t * d1[1])]


def _line_circle(line, centre, radius):
    a0, a1 = line.a, line.b
    dx, dy = a1[0] - a0[0], a1[1] - a0[1]
    fx, fy = a0[0] - centre[0], a0[1] - centre[1]
    a = dx * dx + dy * dy
    b = 2 * (fx * dx + fy * dy)
    c = fx * fx + fy * fy - radius * radius
    disc = b * b - 4 * a * c
    if disc < -1e-9:
        return []
    root = math.sqrt(max(0.0, disc))
    return [(a0[0] + t * dx, a0[1] + t * dy) for t in ((-b - root) / (2 * a), (-b + root) / (2 * a))]


def _circle_circle(c0, r0, c1, r1):
    d = math.dist(c0, c1)
    if d < EPS or d > r0 + r1 + 1e-9 or d < abs(r0 - r1) - 1e-9:
        return []
    a = (r0 * r0 - r1 * r1 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r0 * r0 - a * a))
    mx, my = c0[0] + a * (c1[0] - c0[0]) / d, c0[1] + a * (c1[1] - c0[1]) / d
    ox, oy = -(c1[1] - c0[1]) / d * h, (c1[0] - c0[0]) / d * h
    return [(mx + ox, my + oy), (mx - ox, my - oy)]


def _meet(p: _Piece, q: _Piece) -> tuple | None:
    """Where the end of p meets the start of q: an intersection of their lines/circles near the gap."""
    if math.dist(p.end, q.start) < JOIN:
        return ((p.end[0] + q.start[0]) / 2, (p.end[1] + q.start[1]) / 2)
    if p.kind == "line" and q.kind == "line":
        found = _line_line(p, q)
    elif p.kind == "line":
        found = _line_circle(p, q.a, q.b[0])
    elif q.kind == "line":
        found = _line_circle(q, p.a, p.b[0])
    else:
        found = _circle_circle(p.a, p.b[0], q.a, q.b[0])
    if not found:
        return None
    gap = ((p.end[0] + q.start[0]) / 2, (p.end[1] + q.start[1]) / 2)
    return min(found, key=lambda point: math.dist(point, gap))


def _arc_sweep(piece: _Piece, start: tuple, end: tuple) -> float | None:
    centre, (radius, ccw) = piece.a, piece.b
    a0 = math.atan2(start[1] - centre[1], start[0] - centre[0])
    a1 = math.atan2(end[1] - centre[1], end[0] - centre[0])
    turned = (a1 - a0) % (2 * math.pi) if ccw else (a0 - a1) % (2 * math.pi)
    original = abs(piece.sweep)
    if turned < 1e-6 or turned > 2 * math.pi - 1e-6:
        return None
    if turned > original + (2 * math.pi - original) / 2:     # wrapped round: the arc turned the other way
        return None
    return turned if ccw else -turned


def offset(path: Path, d: float, sharp: bool = True) -> Path:
    """The closed counter-clockwise path moved ``d`` to the left (inwards; < 0 outwards). Raises OffsetError."""
    if abs(d) < EPS:
        return path
    if not path.closed:
        raise OffsetError("open path")
    pieces = [_offset_piece(p0, p1, b, d) for p0, p1, b in path.segments()]
    corners = [path.points()[i] for i in range(len(pieces))]
    alive = [(piece, corners[i]) for i, piece in enumerate(pieces) if piece is not None]
    for _ in range(len(pieces) + 2):
        if len(alive) < 2:
            raise OffsetError("vanished")
        n = len(alive)
        meets: list = []
        extra: dict[int, list] = {}
        for i in range(n):
            p, q = alive[i][0], alive[(i + 1) % n][0]
            point = _meet(p, q)
            if point is None or (not sharp and d < 0 and math.dist(p.end, q.start) > JOIN):
                point = None
                corner = alive[(i + 1) % n][1]
                # A gap (outwards at a convex corner): round about the original corner, or a straight bridge.
                extra[i] = [p.end, q.start, corner]
            meets.append(point)
        # Each piece now runs from the meet before it to the meet after it.
        collapsed = []
        result = []
        for i in range(n):
            piece = alive[i][0]
            start = meets[i - 1] if meets[i - 1] is not None else piece.start
            end = meets[i] if meets[i] is not None else piece.end
            if piece.kind == "line":
                ox, oy = piece.point_dir()
                if (end[0] - start[0]) * ox + (end[1] - start[1]) * oy <= JOIN * math.hypot(ox, oy):
                    collapsed.append(i)
                    continue
                result.append((start, 0.0))
            else:
                sweep = _arc_sweep(piece, start, end)
                if sweep is None:
                    collapsed.append(i)
                    continue
                result.append((start, math.tan(sweep / 4)))
            if i in extra:
                p_end, q_start, corner = extra[i]
                if sharp:
                    result.append((p_end, 0.0))
                else:
                    a0 = math.atan2(p_end[1] - corner[1], p_end[0] - corner[0])
                    a1 = math.atan2(q_start[1] - corner[1], q_start[0] - corner[0])
                    turn = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
                    result.append((p_end, math.tan(turn / 4)))
        if collapsed:
            alive = [item for k, item in enumerate(alive) if k not in collapsed]
            continue
        vertices = cleaned([(x, y, b) for (x, y), b in result])
        if len(vertices) < 2:
            raise OffsetError("vanished")
        out = Path(tuple(vertices))
        if area(out) <= EPS or not simple(out):
            raise OffsetError("crossed")
        return out
    raise OffsetError("vanished")


__all__ = ["OffsetError", "Path", "arc_of", "area", "bounds", "clip_line", "contains", "counter_clockwise",
           "distance", "length", "offset", "piece_length", "rectangle", "reversed_path", "sample", "sample_piece",
           "simple", "tangents"]
