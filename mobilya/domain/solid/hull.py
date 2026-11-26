"""Convex polyhedra for the joints that are not square to the piece (stage D+), without FreeCAD.

A ``Poly`` is a convex solid given by its corners and its faces (corner indices, counter-clockwise seen from
outside). It is what a mitred tenon tip, a flared through mortise, a wedge, a tusk key, a rail with angled
shoulders or a splayed leg is made of. Everything a part needs from a primitive works on it exactly:

- ``volume`` (divergence theorem), ``bounds``, ``contains_point``;
- ``intersection_volume(a, b)``: the volume two convex solids share (one is clipped by every face plane of the
  other), used for the exact volume of parts whose cuts open on a sloped face;
- ``penetration(a, b)``: the separating-axis test in 3D (face normals of both and the cross products of their edge
  directions); > 0 is the depth by which they share volume, ≤ 0 means they touch or are apart.

Boxes (also tilted chair-back boxes), lofts (tapered and splayed legs, segment by segment) and prisms are turned into
the same form by ``hulls(primitive)``. Pure Python.
"""
from dataclasses import dataclass
import math

EPS = 1e-9
Vector = tuple[float, float, float]


def _sub(a: Vector, b: Vector) -> Vector:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: Vector, b: Vector) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vector, b: Vector) -> Vector:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(a: Vector) -> Vector | None:
    length = math.sqrt(_dot(a, a))
    return None if length < 1e-12 else (a[0] / length, a[1] / length, a[2] / length)


def _newell(points: list[Vector]) -> Vector:
    """The (area-weighted) normal of a planar polygon, by Newell's method."""
    nx = ny = nz = 0.0
    for p, q in zip(points, points[1:] + points[:1]):
        nx += (p[1] - q[1]) * (p[2] + q[2])
        ny += (p[2] - q[2]) * (p[0] + q[0])
        nz += (p[0] - q[0]) * (p[1] + q[1])
    return nx, ny, nz


def _centre(points) -> Vector:
    points = list(points)
    return tuple(sum(p[i] for p in points) / len(points) for i in range(3))


@dataclass(frozen=True)
class Poly:
    """A convex polyhedron: corner points and faces as tuples of corner indices (outside counter-clockwise)."""
    points: tuple[Vector, ...]
    faces: tuple[tuple[int, ...], ...]

    def face_points(self) -> list[list[Vector]]:
        return [[self.points[i] for i in face] for face in self.faces]

    def volume(self) -> float:
        return faces_volume(self.face_points())

    def bounds(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        return (tuple(min(p[i] for p in self.points) for i in range(3)),
                tuple(max(p[i] for p in self.points) for i in range(3)))

    def corners(self) -> list[Vector]:
        return list(self.points)

    def pieces(self) -> list[tuple[float, float, list[tuple[float, float]]]]:
        """Bounding box slab (the older slab test); exact tests go through ``penetration``."""
        (x0, y0, z0), (x1, y1, z1) = self.bounds()
        return [(x0, x1, [(y0, z0), (y1, z0), (y1, z1), (y0, z1)])]

    def contains_point(self, point: Vector, tolerance: float = 1e-6) -> bool:
        return all(_dot(n, point) <= d + tolerance for n, d in planes(self.face_points()))

    def translated(self, offset: Vector) -> "Poly":
        return Poly(tuple((p[0] + offset[0], p[1] + offset[1], p[2] + offset[2]) for p in self.points), self.faces)


# ---------------------------------------------------------------------------------------------- building
def prism(outline, axis: int, low: float, high: float) -> Poly:
    """A convex polygon in the plane of the two other axes (in increasing order: X→(y, z), Y→(x, z), Z→(x, y)),
    extruded along ``axis`` from ``low`` to ``high``. The outline may run either way round."""
    others = [i for i in range(3) if i != axis]
    outline = [tuple(map(float, p)) for p in outline]
    if _signed_area(outline) < 0:
        outline = list(reversed(outline))

    def point(uv, w) -> Vector:
        p = [0.0, 0.0, 0.0]
        p[others[0]], p[others[1]], p[axis] = uv[0], uv[1], w
        return tuple(p)
    count = len(outline)
    points = tuple(point(uv, low) for uv in outline) + tuple(point(uv, high) for uv in outline)
    faces = [tuple(range(count))[::-1], tuple(range(count, 2 * count))]
    for k in range(count):
        faces.append((k, (k + 1) % count, count + (k + 1) % count, count + k))
    return _oriented(Poly(points, tuple(faces)))


def from_corners(corners: list[Vector]) -> Poly:
    """Eight corners: a bottom ring 0–3 and a top ring 4–7 in the same order (box, tilted box, loft segment)."""
    faces = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
    return _oriented(Poly(tuple(tuple(map(float, c)) for c in corners), faces))


def _signed_area(points) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


def _oriented(poly: Poly) -> Poly:
    """Every face turned to point away from the centre."""
    centre = _centre(poly.points)
    faces = []
    for face in poly.faces:
        points = [poly.points[i] for i in face]
        if _dot(_newell(points), _sub(_centre(points), centre)) < 0:
            face = tuple(reversed(face))
        faces.append(face)
    return Poly(poly.points, tuple(faces))


def hulls(primitive) -> list[list[list[Vector]]]:
    """Convex solids (as face polygons) that make up a primitive; None-like [] when it has no exact form."""
    from .geometry import Box, Cylinder, Loft, Prism, Revolve
    if isinstance(primitive, Poly):
        return [primitive.face_points()]
    if isinstance(primitive, Box):
        (x0, y0, z0), (x1, y1, z1) = primitive.low, primitive.high
        from .geometry import _rotate
        ring = lambda x: [(x, *_rotate(y, z, primitive.tilt, primitive.pivot))  # noqa: E731
                          for y, z in ((y0, z0), (y1, z0), (y1, z1), (y0, z1))]
        return [from_corners(ring(x0) + ring(x1)).face_points()]
    if isinstance(primitive, Loft):
        result = []
        for (z0, r0), (z1, r1) in zip(primitive.sections, primitive.sections[1:]):
            ring = lambda z, r: [(r[0], r[1], z), (r[2], r[1], z), (r[2], r[3], z), (r[0], r[3], z)]  # noqa: E731
            result.append(from_corners(ring(z0, r0) + ring(z1, r1)).face_points())
        return result
    if isinstance(primitive, Prism):
        return [prism(piece, 0, primitive.x0, primitive.x1).face_points()
                for piece in (primitive.convex or (primitive.outline,))]
    if isinstance(primitive, Cylinder):
        return [_cylinder_hull(primitive)]
    if isinstance(primitive, Revolve):
        (x0, y0, z0), (x1, y1, z1) = primitive.bounds()
        return [prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 2, z0, z1).face_points()]
    raise TypeError(type(primitive).__name__)


def _cylinder_hull(cylinder, sides: int = 24) -> list[list[Vector]]:
    """The prism round a hole (circumscribed), for collision tests only."""
    axis = _unit(cylinder.direction)
    helper = (1.0, 0.0, 0.0) if abs(axis[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = _unit(_cross(axis, helper))
    v = _cross(axis, u)
    r = cylinder.radius / math.cos(math.pi / sides)
    end = tuple(cylinder.base[i] + axis[i] * cylinder.length for i in range(3))
    ring = []
    for k in range(sides):
        a = 2 * math.pi * k / sides
        ring.append(tuple(math.cos(a) * r * u[i] + math.sin(a) * r * v[i] for i in range(3)))
    bottom = [tuple(cylinder.base[i] + p[i] for i in range(3)) for p in ring]
    top = [tuple(end[i] + p[i] for i in range(3)) for p in ring]
    faces = [list(reversed(bottom)), top]
    for k in range(sides):
        faces.append([bottom[k], bottom[(k + 1) % sides], top[(k + 1) % sides], top[k]])
    return _outward(faces)


def _outward(faces: list[list[Vector]]) -> list[list[Vector]]:
    centre = _centre([p for face in faces for p in face])
    return [face if _dot(_newell(face), _sub(_centre(face), centre)) >= 0 else list(reversed(face)) for face in faces]


# ---------------------------------------------------------------------------------------------- measuring
def faces_volume(faces: list[list[Vector]]) -> float:
    """Volume of a closed solid from its outward face polygons."""
    total = 0.0
    for face in faces:
        p0 = face[0]
        for p1, p2 in zip(face[1:], face[2:]):
            total += _dot(p0, _cross(p1, p2))
    return abs(total) / 6.0


def planes(faces: list[list[Vector]]) -> list[tuple[Vector, float]]:
    """(outward unit normal, offset) of every face: inside is n·x ≤ d."""
    result = []
    for face in faces:
        normal = _unit(_newell(face))
        if normal is None:
            continue
        result.append((normal, _dot(normal, _centre(face))))
    return result


def clip(faces: list[list[Vector]], normal: Vector, offset: float) -> list[list[Vector]]:
    """The part of a convex solid with n·x ≤ offset (the cut face closes it)."""
    distances = [_dot(normal, p) - offset for face in faces for p in face]
    if not distances or max(distances) <= EPS:
        return faces                    # nothing beyond the plane
    if min(distances) >= -EPS:
        return []                       # all of it beyond (or touching) the plane
    kept: list[list[Vector]] = []
    section: list[Vector] = []
    for face in faces:
        out: list[Vector] = []
        for p, q in zip(face, face[1:] + face[:1]):
            dp, dq = _dot(normal, p) - offset, _dot(normal, q) - offset
            if dp <= EPS:
                out.append(p)
            if (dp < -EPS and dq > EPS) or (dp > EPS and dq < -EPS):
                t = dp / (dp - dq)
                crossing = tuple(p[i] + t * (q[i] - p[i]) for i in range(3))
                out.append(crossing)
                section.append(crossing)
            elif abs(dp) <= EPS:
                section.append(p)
        if len(out) >= 3:
            kept.append(out)
    if len(kept) < len(faces) or section:
        cap = _cap(section, normal)
        if len(cap) >= 3:
            kept.append(cap)
    return kept if len(kept) >= 4 else []


def _cap(points: list[Vector], normal: Vector) -> list[Vector]:
    unique: list[Vector] = []
    for p in points:
        if all(math.dist(p, q) > 1e-7 for q in unique):
            unique.append(p)
    if len(unique) < 3:
        return []
    centre = _centre(unique)
    helper = (1.0, 0.0, 0.0) if abs(normal[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = _unit(_cross(normal, helper))
    v = _cross(normal, u)
    unique.sort(key=lambda p: math.atan2(_dot(_sub(p, centre), v), _dot(_sub(p, centre), u)))
    return unique          # counter-clockwise about the normal: points out of the kept side


def intersect(a: list[list[Vector]], b: list[list[Vector]]) -> list[list[Vector]]:
    result = a
    for normal, offset in planes(b):
        result = clip(result, normal, offset)
        if not result:
            return []
    return result


def intersection_volume(first, second) -> float:
    """Volume two primitives share (each split into its convex pieces)."""
    total = 0.0
    for a in hulls(first):
        for b in hulls(second):
            if _boxes_apart(a, b):
                continue
            common = intersect(a, b)
            if common:
                total += faces_volume(common)
    return total


def _boxes_apart(a, b) -> bool:
    for i in range(3):
        if max(p[i] for f in a for p in f) <= min(p[i] for f in b for p in f) + 1e-9 or \
                max(p[i] for f in b for p in f) <= min(p[i] for f in a for p in f) + 1e-9:
            return True
    return False


def _axes(faces: list[list[Vector]]) -> tuple[list[Vector], list[Vector]]:
    normals, edges = [], []
    for face in faces:
        n = _unit(_newell(face))
        if n is not None and all(abs(abs(_dot(n, m)) - 1) > 1e-9 for m in normals):
            normals.append(n)
        for p, q in zip(face, face[1:] + face[:1]):
            e = _unit(_sub(q, p))
            if e is not None and all(abs(abs(_dot(e, m)) - 1) > 1e-9 for m in edges):
                edges.append(e)
    return normals, edges


def penetration(first, second) -> float:
    """How deep two primitives share volume (> 0), by the separating-axis test on their convex pieces."""
    deepest = -math.inf
    for a in hulls(first):
        for b in hulls(second):
            deepest = max(deepest, _sat(a, b))
    return deepest


def _sat(a: list[list[Vector]], b: list[list[Vector]]) -> float:
    na, ea = _axes(a)
    nb, eb = _axes(b)
    axes = na + nb
    for e in ea:
        for f in eb:
            c = _unit(_cross(e, f))
            if c is not None:
                axes.append(c)
    pa = [p for face in a for p in face]
    pb = [p for face in b for p in face]
    depth = math.inf
    for axis in axes:
        a0, a1 = min(_dot(axis, p) for p in pa), max(_dot(axis, p) for p in pa)
        b0, b1 = min(_dot(axis, p) for p in pb), max(_dot(axis, p) for p in pb)
        depth = min(depth, min(a1, b1) - max(a0, b0))
        if depth < -1.0:
            return depth
    return depth


def contains_hull(outer, inner, tolerance: float = 0.02) -> bool:
    """Every corner of ``inner`` inside one of the convex pieces of ``outer``."""
    corners = [p for face in hulls(inner)[0] for p in face]
    for piece in hulls(outer):
        bounds = planes(piece)
        if all(all(_dot(n, p) <= d + tolerance for n, d in bounds) for p in corners):
            return True
    return False


def removed_volume(body, cuts) -> float:
    """Wood a part loses to its cuts, exactly: the cuts clipped to the body, pairs of cuts that meet counted once.

    The body's primitives may share volume (``SolidPart.overlap``); a cut is clipped to each of them and the volume
    they share inside the cut is taken off again. Holes (cylinders) and turned sections are taken as they are
    (holes lie inside the body; joints never reach a turned section)."""
    from .geometry import Cylinder, Revolve
    solid = [p for p in body if not isinstance(p, Revolve)]
    total = 0.0
    for index, cut in enumerate(cuts):
        if isinstance(cut, Cylinder):
            total += cut.volume()
            continue
        total += _inside(solid, cut)
        for other in cuts[index + 1:]:
            if isinstance(other, Cylinder):
                continue
            for a in hulls(cut):
                for b in hulls(other):
                    if _boxes_apart(a, b):
                        continue
                    common = intersect(a, b)
                    if common:
                        total -= _inside_faces(solid, common)
    return total


def _inside(solid: list, cut) -> float:
    return sum(_inside_faces(solid, piece) for piece in hulls(cut))


def _inside_faces(solid: list, faces: list[list[Vector]]) -> float:
    """Volume of a convex piece inside the union of the body primitives (pairs that meet counted once)."""
    total = 0.0
    clipped = []
    for primitive in solid:
        for piece in hulls(primitive):
            if _boxes_apart(piece, faces):
                continue
            common = intersect(faces, piece)
            if common:
                total += faces_volume(common)
                clipped.append(common)
    for i, a in enumerate(clipped):
        for b in clipped[i + 1:]:
            if _boxes_apart(a, b):
                continue
            common = intersect(a, b)
            if common:
                total -= faces_volume(common)
    return total


__all__ = ["Poly", "contains_hull", "faces_volume", "from_corners", "hulls", "intersection_volume", "penetration",
           "prism", "removed_volume"]
