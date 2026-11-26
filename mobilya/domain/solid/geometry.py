"""Simple solids that solid-wood parts are made of, without FreeCAD.

Coordinates are the piece's own: X along its length (left → right seen from the front), Y from
the front (Y=0) to the back, Z up from the floor; all in mm. A part's body is the union of its
primitives, its joints (mortises, dowel holes, grooves) are subtracted. The CAD layer turns the
same primitives into OpenCASCADE solids, the drawings project them, the checks test them.

``tilt`` leans a box back by that many degrees about the X axis through ``pivot`` (y, z): its
"up" direction becomes (0, sin t, cos t). Chair backs use it; everything else is axis-aligned.
"""
from dataclasses import dataclass
import math

EPS = 1e-6
OVERSHOOT = 0.01   # cuts reach this far out of the faces they open onto (no coplanar boolean faces)


def _rotate(y: float, z: float, tilt: float, pivot: tuple[float, float]) -> tuple[float, float]:
    if not tilt:
        return y, z
    t = math.radians(tilt)
    dy, dz = y - pivot[0], z - pivot[1]
    return pivot[0] + dy * math.cos(t) + dz * math.sin(t), pivot[1] - dy * math.sin(t) + dz * math.cos(t)


def _unrotate(y: float, z: float, tilt: float, pivot: tuple[float, float]) -> tuple[float, float]:
    return _rotate(y, z, -tilt, pivot) if tilt else (y, z)


@dataclass(frozen=True)
class Box:
    low: tuple[float, float, float]
    size: tuple[float, float, float]
    tilt: float = 0.0
    pivot: tuple[float, float] = (0.0, 0.0)

    @property
    def high(self) -> tuple[float, float, float]:
        return tuple(self.low[i] + self.size[i] for i in range(3))

    def volume(self) -> float:
        return self.size[0] * self.size[1] * self.size[2]

    def section(self) -> list[tuple[float, float]]:
        """The rectangle seen along X (y, z), counter-clockwise, tilted."""
        (_, y0, z0), (_, y1, z1) = self.low, self.high
        return [_rotate(y, z, self.tilt, self.pivot) for y, z in ((y0, z0), (y1, z0), (y1, z1), (y0, z1))]

    def x_range(self) -> tuple[float, float]:
        return self.low[0], self.high[0]

    def pieces(self) -> list[tuple[float, float, list[tuple[float, float]]]]:
        return [(self.low[0], self.high[0], self.section())]

    def bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        section = self.section()
        return ((self.low[0], min(p[0] for p in section), min(p[1] for p in section)),
                (self.high[0], max(p[0] for p in section), max(p[1] for p in section)))

    def contains_point(self, point: tuple[float, float, float], tolerance: float = 1e-6) -> bool:
        y, z = _unrotate(point[1], point[2], self.tilt, self.pivot)
        local = (point[0], y, z)
        return all(self.low[i] - tolerance <= local[i] <= self.high[i] + tolerance for i in range(3))

    def corners(self) -> list[tuple[float, float, float]]:
        (x0, y0, z0), (x1, y1, z1) = self.low, self.high
        result = []
        for x in (x0, x1):
            for y, z in ((y0, z0), (y1, z0), (y1, z1), (y0, z1)):
                result.append((x, *_rotate(y, z, self.tilt, self.pivot)))
        return result


@dataclass(frozen=True)
class Cylinder:
    """A drilled hole: ``base`` on the entry face, along the unit vector ``direction``."""
    base: tuple[float, float, float]
    direction: tuple[float, float, float]
    radius: float
    length: float

    def volume(self) -> float:
        return math.pi * self.radius ** 2 * self.length

    def bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        end = tuple(self.base[i] + self.direction[i] * self.length for i in range(3))
        low, high = [], []
        for i in range(3):
            # Radial extent across the axis, exact for axis-parallel holes.
            spread = self.radius * math.sqrt(max(0.0, 1 - self.direction[i] ** 2))
            low.append(min(self.base[i], end[i]) - spread)
            high.append(max(self.base[i], end[i]) + spread)
        return tuple(low), tuple(high)

    def pieces(self) -> list[tuple[float, float, list[tuple[float, float]]]]:
        (x0, y0, z0), (x1, y1, z1) = self.bounds()
        return [(x0, x1, [(y0, z0), (y1, z0), (y1, z1), (y0, z1)])]


@dataclass(frozen=True)
class Prism:
    """A profile in the YZ plane (counter-clockwise) extruded from x0 to x1; ``convex`` splits it."""
    outline: tuple[tuple[float, float], ...]
    x0: float
    x1: float
    convex: tuple[tuple[tuple[float, float], ...], ...] = ()

    def volume(self) -> float:
        return polygon_area(self.outline) * (self.x1 - self.x0)

    def bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        return ((self.x0, min(p[0] for p in self.outline), min(p[1] for p in self.outline)),
                (self.x1, max(p[0] for p in self.outline), max(p[1] for p in self.outline)))

    def pieces(self) -> list[tuple[float, float, list[tuple[float, float]]]]:
        return [(self.x0, self.x1, list(polygon)) for polygon in (self.convex or (self.outline,))]


@dataclass(frozen=True)
class Loft:
    """A tapered block: horizontal rectangles (x0, y0, x1, y1) at rising heights, ruled together.

    A tapered leg is one loft: the foot, the square where the taper ends and the square at the top.
    """
    sections: tuple[tuple[float, tuple[float, float, float, float]], ...]

    def volume(self) -> float:
        # Prismatoid per segment: h/6 (A0 + 4 Am + A1); exact for ruled rectangles.
        area = lambda r: (r[2] - r[0]) * (r[3] - r[1])  # noqa: E731
        total = 0.0
        for (z0, bottom), (z1, top) in zip(self.sections, self.sections[1:]):
            middle = tuple((a + b) / 2 for a, b in zip(bottom, top))
            total += (z1 - z0) / 6 * (area(bottom) + 4 * area(middle) + area(top))
        return total

    def bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        rects = [r for _, r in self.sections]
        return ((min(r[0] for r in rects), min(r[1] for r in rects), self.sections[0][0]),
                (max(r[2] for r in rects), max(r[3] for r in rects), self.sections[-1][0]))

    def pieces(self) -> list[tuple[float, float, list[tuple[float, float]]]]:
        (x0, y0, z0), (x1, y1, z1) = self.bounds()
        return [(x0, x1, [(y0, z0), (y1, z0), (y1, z1), (y0, z1)])]

    def outline(self, axis: int) -> list[tuple[float, float]]:
        """Side outline seen along X (axis=0: points (y, z)) or along Y (axis=1: points (x, z))."""
        lo, hi = (1, 3) if axis == 0 else (0, 2)
        right = [(r[hi], z) for z, r in self.sections]
        left = [(r[lo], z) for z, r in reversed(self.sections)]
        return right + left


@dataclass(frozen=True)
class Revolve:
    """A turned body around the vertical axis through (cx, cy); profile (r, z) from bottom to top."""
    cx: float
    cy: float
    profile: tuple[tuple[float, float], ...]

    def closed(self) -> list[tuple[float, float]]:
        points = list(self.profile)
        return [(0.0, points[0][1]), *points, (0.0, points[-1][1])]

    def volume(self) -> float:
        total = 0.0
        points = self.closed()
        for (r0, z0), (r1, z1) in zip(points, points[1:] + points[:1]):
            total += math.pi * (z1 - z0) * (r0 * r0 + r0 * r1 + r1 * r1) / 3
        return abs(total)

    @property
    def radius(self) -> float:
        return max(r for r, _ in self.profile)

    def bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        r = self.radius
        z = [p[1] for p in self.profile]
        return (self.cx - r, self.cy - r, min(z)), (self.cx + r, self.cy + r, max(z))

    def pieces(self) -> list[tuple[float, float, list[tuple[float, float]]]]:
        (x0, y0, z0), (x1, y1, z1) = self.bounds()
        return [(x0, x1, [(y0, z0), (y1, z0), (y1, z1), (y0, z1)])]


from .hull import Poly  # noqa: E402  (D+: convex polyhedra for angled joints)

Primitive = Box | Cylinder | Prism | Loft | Revolve | Poly


def clip(subject, clipper) -> list[tuple[float, float]]:
    """Intersection of two convex polygons (Sutherland–Hodgman; ``clipper`` counter-clockwise)."""
    output = list(subject)
    for a, b in zip(clipper, clipper[1:] + clipper[:1]):
        if not output:
            break
        inside = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= -1e-12  # noqa: E731
        points, output = output, []
        for p, q in zip(points, points[1:] + points[:1]):
            if inside(q):
                if not inside(p):
                    output.append(_crossing(p, q, a, b))
                output.append(q)
            elif inside(p):
                output.append(_crossing(p, q, a, b))
    return output


def _crossing(p, q, a, b) -> tuple[float, float]:
    dx, dy = q[0] - p[0], q[1] - p[1]
    ex, ey = b[0] - a[0], b[1] - a[1]
    denominator = dx * ey - dy * ex
    t = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / denominator
    return p[0] + t * dx, p[1] + t * dy


def polygon_area(points) -> float:
    points = list(points)
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


def _project(polygon, axis) -> tuple[float, float]:
    values = [p[0] * axis[0] + p[1] * axis[1] for p in polygon]
    return min(values), max(values)


def convex_overlap(a, b) -> float:
    """Penetration depth of two convex polygons (separating-axis test): 0 when they touch, negative when apart."""
    depth = math.inf
    for polygon in (a, b):
        for p, q in zip(polygon, polygon[1:] + polygon[:1]):
            edge = (q[0] - p[0], q[1] - p[1])
            length = math.hypot(*edge)
            if length < EPS:
                continue
            axis = (-edge[1] / length, edge[0] / length)
            a0, a1 = _project(a, axis)
            b0, b1 = _project(b, axis)
            depth = min(depth, min(a1, b1) - max(a0, b0))
    return depth


def overlap(first, second, tolerance: float = 0.05) -> bool:
    """Whether two primitives share volume (deeper than ``tolerance`` mm); touching faces do not count.

    A negative tolerance also finds primitives closer than that gap. Convex polyhedra (stage D+: angled joints, splayed
    legs) are tested exactly in 3D (separating axes); the other primitives as before, slab by slab along X."""
    if isinstance(first, Poly) or isinstance(second, Poly):
        from .hull import penetration
        return penetration(first, second) > tolerance
    for x0, x1, polygon in first.pieces():
        for u0, u1, other in second.pieces():
            if min(x1, u1) - max(x0, u0) > tolerance and convex_overlap(list(polygon), list(other)) > tolerance:
                return True
    return False


def contains(outer, inner, tolerance: float = 0.02) -> bool:
    if isinstance(outer, Box) and isinstance(inner, Box):
        return all(outer.contains_point(c, tolerance) for c in inner.corners())
    from .hull import contains_hull
    return contains_hull(outer, inner, tolerance)


def bounds_of(primitives) -> tuple[tuple[float, ...], tuple[float, ...]]:
    boxes = [p.bounds() for p in primitives]
    return (tuple(min(b[0][i] for b in boxes) for i in range(3)), tuple(max(b[1][i] for b in boxes) for i in range(3)))
