"""Pictorial (3D) views for the drawing sheets (E+): an axonometric workshop picture, not a photo.

The furniture is built from the domain's own parts as convex solids: boxes (panels, rails,
tilted chair-back parts), ruled frustums (tapered legs; turned legs and round fittings as
many-sided frustums) and prisms. Each solid shows only its faces turned towards the viewer;
the solids are painted far to near in an order found from their bounding boxes (two boxes apart
along an axis cannot hide the nearer one), so nothing visible is painted over. Faces are flat
shaded by their direction to a light from the upper left front, panel faces and edges get their
board colours, end grain is a little darker, and the edges are thin dark lines, except between
the facets of a round surface.

The result is a list of 2D polygons and lines in paper millimetres at scale 1 (x right, y up),
which ``ui/pictorial_paint.py`` fits into a rectangle. Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass, field
import math
from typing import Iterable

# Directions to the viewer: FreeCAD's isometric (front, right side and top seen) and a dimetric.
DIRECTIONS = {"isometric": (1.0, -1.0, 1.0), "dimetric": (0.5, -1.0, 0.75)}
LIGHT = (0.267, -0.535, 0.802)          # from the viewer's side: top 100 %, front 87 %, side 73 % of the colour
AMBIENT = 0.6
ROUND_FACETS = 20                       # sides of a turned leg or a round fitting
SMOOTH_ANGLE = 25.0                     # degrees between facets drawn without a line
END_GRAIN = 0.86                        # solid wood: faces across the grain are a little darker
OUTLINE = (0.23, 0.25, 0.27)
EPS = 1e-6

Vector = tuple[float, float, float]
RGB = tuple[float, float, float]


def _hex(text: str) -> RGB:
    return tuple(int(text[i:i + 2], 16) / 255 for i in (1, 3, 5))


# Board colours (large face, edge) per cabinet part group; the 2D drawings use the same hues.
CABINET_COLORS = {
    "carcass": ("#ead2a8", "#d8a56a"), "shelf": ("#efd8b0", "#e0b47c"), "back": ("#efe8da", "#d6ccb8"),
    "bound": ("#efd8b0", "#e0b47c"),             # a bound part placed in the cabinet: one of its boards
    "plinth": ("#6e737b", "#5b5f66"), "front": ("#f3f1ec", "#d9d3c7"), "drawer": ("#dccaa4", "#c9b48c"),
    "filler": ("#ece8df", "#d3cdc0"), "worktop": ("#9a9188", "#7e766d"),
    "end_panel": ("#f3f1ec", "#d9d3c7"),
    "metal": ("#b3b7bd", "#8f949b"),            # November 2026: a bought metal part (a metal drawer side)
}


def colour_group(part) -> str:
    """The colour a part is drawn in: its group's, a bought metal part's (November 2026)."""
    return "metal" if getattr(part, "bought", "") else part.group
FITTING_COLORS = {"bar": "#4a4f57", "knob": "#4a4f57", "profile": "#9aa1aa", "latch": "#30343a",
                  "leg": "#2b2d31", "leveller": "#2b2d31", "glass": "#b9d8e8"}
CUTOUT_COLORS = {"sink": "#b9bec5", "hob": "#2b2d31"}
SOLID_SHADES = {"leg": 0.88, "apron": 0.94, "stretcher": 0.94, "rail": 0.94, "back": 0.94}


def _sub(a: Vector, b: Vector) -> Vector:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: Vector, b: Vector) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vector, b: Vector) -> Vector:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(a: Vector) -> Vector:
    length = math.sqrt(_dot(a, a)) or 1.0
    return a[0] / length, a[1] / length, a[2] / length


# ---------------------------------------------------------------------------------------------- solids
@dataclass(frozen=True)
class Face3:
    points: tuple[Vector, ...]          # counter-clockwise seen from outside
    color: RGB
    normal: Vector
    round: bool = False                 # a facet of a round surface (smooth to its round neighbours)


@dataclass
class Solid3:
    """A convex solid (or a turned body, painted far facet to near facet) with its faces."""
    faces: list[Face3]
    low: Vector = (0.0, 0.0, 0.0)
    high: Vector = (0.0, 0.0, 0.0)
    key: str = ""

    def __post_init__(self) -> None:
        points = [p for face in self.faces for p in face.points]
        if points:
            self.low = tuple(min(p[i] for p in points) for i in range(3))
            self.high = tuple(max(p[i] for p in points) for i in range(3))


def _face(points: list[Vector], color: RGB, centre: Vector, round_: bool = False) -> Face3:
    """A planar face; its normal is turned away from the solid's centre."""
    normal = (0.0, 0.0, 0.0)
    for i in range(len(points)):          # Newell's method: robust for any planar polygon
        a, b = points[i], points[(i + 1) % len(points)]
        normal = (normal[0] + (a[1] - b[1]) * (a[2] + b[2]), normal[1] + (a[2] - b[2]) * (a[0] + b[0]),
                  normal[2] + (a[0] - b[0]) * (a[1] + b[1]))
    normal = _unit(normal)
    middle = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
    if _dot(normal, _sub(middle, centre)) < 0:
        points = list(reversed(points))
        normal = (-normal[0], -normal[1], -normal[2])
    return Face3(tuple(points), color, normal, round_)


def box(low: Vector, high: Vector, color: RGB, edge: RGB | None = None, thickness_axis: int | None = None,
        key: str = "") -> Solid3:
    """An axis-aligned box; with ``thickness_axis`` the two large faces get ``color``, the edges ``edge``."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    corners = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
               (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    return hexahedron(corners, color, edge, thickness_axis, key)


def hexahedron(corners: list[Vector], color: RGB, edge: RGB | None = None, thickness_axis: int | None = None,
               key: str = "") -> Solid3:
    """Eight corners: bottom ring 0–3 then top ring 4–7 (a box, a tilted box or a frustum)."""
    centre = tuple(sum(c[i] for c in corners) / 8 for i in range(3))
    rings = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    faces = []
    for ring in rings:
        face = _face([corners[i] for i in ring], color, centre)
        if edge is not None and thickness_axis is not None and abs(face.normal[thickness_axis]) < 0.9:
            face = Face3(face.points, edge, face.normal)
        faces.append(face)
    return Solid3(faces, key=key)


def frustum(bottom: list[Vector], top: list[Vector], color: RGB, round_: bool = False, key: str = "",
            caps: bool = True) -> Solid3:
    """Ruled between two rings with the same number of corners (a round body when ``round_``)."""
    points = bottom + top
    centre = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
    count = len(bottom)
    faces = []
    for i in range(count):
        j = (i + 1) % count
        quad = [bottom[i], bottom[j], top[j], top[i]]
        if math.dist(quad[0], quad[1]) < EPS and math.dist(quad[2], quad[3]) < EPS:
            continue
        faces.append(_face(quad, color, centre, round_))
    if caps:
        faces += [_face(list(bottom), color, centre), _face(list(top), color, centre)]
    return Solid3(faces, key=key)


def ring(centre: Vector, radius: float, axis: int, count: int = ROUND_FACETS) -> list[Vector]:
    """A regular polygon around ``axis`` (0 X, 1 Y, 2 Z) through ``centre``."""
    points = []
    for k in range(count):
        angle = 2 * math.pi * (k + 0.5) / count
        a, b = radius * math.cos(angle), radius * math.sin(angle)
        offset = [0.0, 0.0, 0.0]
        others = [i for i in range(3) if i != axis]
        offset[others[0]], offset[others[1]] = a, b
        points.append(tuple(centre[i] + offset[i] for i in range(3)))
    return points


def cylinder(start: Vector, direction: Vector, diameter: float, length: float, color: RGB, key: str = "") -> Solid3:
    axis = max(range(3), key=lambda i: abs(direction[i]))
    end = tuple(start[i] + direction[i] * length for i in range(3))
    return frustum(ring(start, diameter / 2, axis), ring(end, diameter / 2, axis), color, True, key)


def turned(cx: float, cy: float, profile: Iterable[tuple[float, float]], color: RGB, key: str = "") -> Solid3:
    """A turned body (lathe profile r, z from bottom to top) as stacked many-sided frustums."""
    profile = list(profile)
    faces: list[Face3] = []
    for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
        if abs(z1 - z0) < EPS and abs(r1 - r0) < EPS:
            continue
        lower = ring((cx, cy, z0), max(r0, EPS), 2)
        upper = ring((cx, cy, z1), max(r1, EPS), 2)
        faces += frustum(lower, upper, color, True, caps=False).faces
    centre = (cx, cy, (profile[0][1] + profile[-1][1]) / 2)
    faces.append(_face(ring((cx, cy, profile[0][1]), max(profile[0][0], EPS), 2), color, centre))
    faces.append(_face(ring((cx, cy, profile[-1][1]), max(profile[-1][0], EPS), 2), color, centre))
    return Solid3(faces, key=key)


# ---------------------------------------------------------------------------------------------- projection
@dataclass(frozen=True)
class Polygon:
    points: tuple[tuple[float, float], ...]
    fill: RGB
    edges: tuple[bool, ...]             # stroke edge i (from point i to i + 1)


@dataclass
class Picture:
    polygons: list[Polygon] = field(default_factory=list)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        xs = [p[0] for polygon in self.polygons for p in polygon.points]
        ys = [p[1] for polygon in self.polygons for p in polygon.points]
        if not xs:
            return 0.0, 0.0, 1.0, 1.0
        return min(xs), min(ys), max(xs), max(ys)


class Camera:
    def __init__(self, direction: Vector = DIRECTIONS["isometric"]):
        self.view = _unit(direction)
        up = (0.0, 0.0, 1.0)
        self.right = _unit(_cross(up, self.view))
        self.up = _cross(self.view, self.right)
        # The light comes from the viewer's side (left or right of the front), always from above.
        self.light = _unit((math.copysign(LIGHT[0], self.view[0] or 1.0), math.copysign(LIGHT[1], self.view[1] or -1.0),
                            LIGHT[2]))

    def project(self, point: Vector) -> tuple[float, float]:
        return _dot(point, self.right), _dot(point, self.up)

    def depth(self, point: Vector) -> float:
        """Larger is nearer to the viewer."""
        return _dot(point, self.view)


def shade(color: RGB, normal: Vector, light: Vector = _unit(LIGHT)) -> RGB:
    """Flat shading: a face turned up keeps its colour, one turned away from the light gets AMBIENT of it."""
    factor = min(1.0, AMBIENT + (1.0 - AMBIENT) * max(0.0, _dot(normal, light)) / light[2])
    return tuple(min(1.0, c * factor) for c in color)


def _hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Convex hull, counter-clockwise (monotone chain)."""
    points = sorted(set((round(x, 6), round(y, 6)) for x, y in points))
    if len(points) < 3:
        return points

    def turn(o, a, b) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in points:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(points):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _hulls_overlap(a: list[tuple[float, float]], b: list[tuple[float, float]], margin: float = 1e-3) -> bool:
    """Whether two convex outlines share more than an edge (separating axis test)."""
    for polygon in (a, b):
        for k in range(len(polygon)):
            p, q = polygon[k], polygon[(k + 1) % len(polygon)]
            nx, ny = q[1] - p[1], p[0] - q[0]
            length = math.hypot(nx, ny)
            if length < 1e-12:
                continue
            nx, ny = nx / length, ny / length
            pa = [x * nx + y * ny for x, y in a]
            pb = [x * nx + y * ny for x, y in b]
            if max(pa) <= min(pb) + margin or max(pb) <= min(pa) + margin:
                return False
    return True


def _plane_verdict(a: Solid3, b: Solid3, i: int, j: int, view: Vector) -> int | None:
    """The nearer of two convex solids whose boxes overlap but which only touch: the separating plane decides."""
    pa = [p for face in a.faces for p in face.points]
    pb = [p for face in b.faces for p in face.points]
    normals = [face.normal for face in a.faces] + [face.normal for face in b.faces]
    best = None
    for n in normals:
        length = math.sqrt(_dot(n, n))
        if length < 1e-12:
            continue
        n = (n[0] / length, n[1] / length, n[2] / length)
        a0, a1 = min(_dot(n, p) for p in pa), max(_dot(n, p) for p in pa)
        b0, b1 = min(_dot(n, p) for p in pb), max(_dot(n, p) for p in pb)
        for gap, sign in ((b0 - a1, 1), (a0 - b1, -1)):
            if gap >= -0.01 and (best is None or gap > best[0]):
                best = (gap, sign, n)
    if best is None or abs(_dot(best[2], view)) < 1e-6:
        return None
    _, sign, n = best
    toward = _dot(n, view) * sign          # > 0: b is on the viewer's side of the plane
    return j if toward > 0 else i


def _graph(solids: list[Solid3], camera: Camera) -> tuple[list[set[int]], list[float]]:
    """For each solid the solids that must be painted after it, and the depth of every solid."""
    count = len(solids)
    boxes = []
    for solid in solids:
        corners = [(x, y, z) for x in (solid.low[0], solid.high[0]) for y in (solid.low[1], solid.high[1])
                   for z in (solid.low[2], solid.high[2])]
        flat = [camera.project(c) for c in corners]
        boxes.append((min(p[0] for p in flat), min(p[1] for p in flat), max(p[0] for p in flat),
                      max(p[1] for p in flat)))
    hulls = [_hull([camera.project(p) for face in s.faces for p in face.points]) for s in solids]
    depth = [camera.depth(tuple((a + b) / 2 for a, b in zip(s.low, s.high))) for s in solids]
    after: list[set[int]] = [set() for _ in range(count)]      # i → solids painted after i
    view = camera.view
    for i in range(count):
        a = solids[i]
        for j in range(i + 1, count):
            b = solids[j]
            ba, bb = boxes[i], boxes[j]
            if ba[2] <= bb[0] + EPS or bb[2] <= ba[0] + EPS or ba[3] <= bb[1] + EPS or bb[3] <= ba[1] + EPS:
                continue                    # the pictures do not overlap: any order
            if not _hulls_overlap(hulls[i], hulls[j]):
                continue                    # the outlines do not overlap: any order
            verdicts = set()
            for axis in range(3):
                if abs(view[axis]) < EPS:
                    continue
                if a.high[axis] <= b.low[axis] + 0.01:
                    verdicts.add(j if view[axis] > 0 else i)
                elif b.high[axis] <= a.low[axis] + 0.01:
                    verdicts.add(i if view[axis] > 0 else j)
            if len(verdicts) > 1:
                continue                    # apart along two axes with opposite answers: neither can hide the other
            nearer = verdicts.pop() if verdicts else None
            if nearer is None:              # D+: convex solids that only touch at a slope (an arm cut to a rake)
                nearer = _plane_verdict(a, b, i, j, view)
            if nearer is None:              # touching through each other (a back in its groove): least overlap
                overlaps = []
                for axis in range(3):
                    if abs(view[axis]) < EPS:
                        continue
                    overlap = min(a.high[axis], b.high[axis]) - max(a.low[axis], b.low[axis])
                    centre_a = (a.low[axis] + a.high[axis]) / 2
                    centre_b = (b.low[axis] + b.high[axis]) / 2
                    overlaps.append((overlap, axis, centre_a, centre_b))
                _, axis, centre_a, centre_b = min(overlaps)
                higher = i if centre_a > centre_b else j
                lower = j if higher == i else i
                nearer = higher if view[axis] > 0 else lower
            far = j if nearer == i else i
            after[far].add(nearer)
    return after, depth


def _order(solids: list[Solid3], camera: Camera) -> list[Solid3]:
    """Far to near: a solid apart from another along an axis is behind it when the viewer is on the other's side.

    A topological order of those relations, the farthest first among the free ones; a cycle (which
    furniture parts in their usual places do not make) is broken at the farthest solid left.
    """
    return [solids[k] for k in _sequence(solids, camera)[0]]


def _sequence(solids: list[Solid3], camera: Camera) -> tuple[list[int], list[set[int]]]:
    after, depth = _graph(solids, camera)
    count = len(solids)
    before = [0] * count
    for targets in after:
        for m in targets:
            before[m] += 1
    order, ready = [], sorted((k for k in range(count) if not before[k]), key=lambda k: depth[k])
    done = [False] * count
    while len(order) < count:
        if not ready:                       # a cycle: break it at the farthest solid left
            k = min((k for k in range(count) if not done[k]), key=lambda k: (before[k], depth[k]))
            before[k] = 0
            ready = [k]
        k = ready.pop(0)
        if done[k]:
            continue
        done[k] = True
        order.append(k)
        for m in after[k]:
            before[m] -= 1
            if before[m] == 0 and not done[m]:
                ready.append(m)
        ready.sort(key=lambda m: depth[m])
    return order, after


def ordering_problems(solids: Iterable[Solid3], direction: Vector = DIRECTIONS["isometric"]) -> list[tuple[str, str]]:
    """Pairs painted in the wrong order (a nearer solid under a farther one); [] when the picture is right."""
    solids = [s for s in solids if s.faces]
    order, after = _sequence(solids, Camera(direction))
    position = {k: index for index, k in enumerate(order)}
    return [(solids[far].key, solids[near].key) for far, targets in enumerate(after) for near in targets
            if position[near] < position[far]]


def _edge_key(a: Vector, b: Vector) -> tuple:
    pa, pb = tuple(round(v, 3) for v in a), tuple(round(v, 3) for v in b)
    return (pa, pb) if pa <= pb else (pb, pa)


def picture(solids: Iterable[Solid3], direction: Vector = DIRECTIONS["isometric"]) -> Picture:
    """The solids painted far to near as shaded 2D polygons with their visible edges."""
    camera = Camera(direction)
    result = Picture()
    smooth = math.cos(math.radians(SMOOTH_ANGLE))
    for solid in _order([s for s in solids if s.faces], camera):
        visible = [f for f in solid.faces if _dot(f.normal, camera.view) > 1e-4]
        visible.sort(key=lambda f: camera.depth(tuple(sum(p[i] for p in f.points) / len(f.points)
                                                      for i in range(3))))
        shared: dict[tuple, list[Face3]] = {}
        for face in visible:
            for a, b in zip(face.points, face.points[1:] + face.points[:1]):
                shared.setdefault(_edge_key(a, b), []).append(face)
        for face in visible:
            edges = []
            for a, b in zip(face.points, face.points[1:] + face.points[:1]):
                others = [f for f in shared[_edge_key(a, b)] if f is not face]
                soft = any(face.round and other.round and _dot(face.normal, other.normal) > smooth for other in others)
                edges.append(not soft)
            result.polygons.append(Polygon(tuple(camera.project(p) for p in face.points),
                                           shade(face.color, face.normal, camera.light), tuple(edges)))
    return result


# ---------------------------------------------------------------------------------------------- furniture
def cabinet_direction(cabinet, name: str = "isometric") -> Vector:
    """From the front and the side that shows most: an L corner unit is seen from its open (door) side."""
    x, y, z = DIRECTIONS[name]
    if getattr(cabinet, "corner_type", "") == "l_shape" and cabinet.corner_side == "right":
        return -x, y, z
    return x, y, z


def _notched(part, cuts) -> list[tuple[tuple, tuple]]:
    """(low, high) boxes of a board with notches at its front edge (y from 0, across its thickness): full depth
    between the notches, behind them where they are."""
    low = tuple(part.position)
    high = tuple(p + s for p, s in zip(part.position, part.size))
    if not cuts:
        return [(low, high)]
    spans = sorted((low[2] + c.low[2], low[2] + c.high[2], c.high[1]) for c in cuts)
    boxes, z = [], low[2]
    for z0, z1, depth in spans:
        if z0 > z + 1e-6:
            boxes.append(((low[0], low[1], z), (high[0], high[1], z0)))
        boxes.append(((low[0], low[1] + depth, z0), (high[0], high[1], z1)))
        z = z1
    if high[2] > z + 1e-6:
        boxes.append(((low[0], low[1], z), (high[0], high[1], high[2])))
    return boxes


def part_outline3(part) -> tuple[list[Vector], int, float, float, bool] | None:
    """November 2026: a shaped or bent board (or an arc's lining) as a prism: (its outline in the cabinet's frame at
    the prism's low end, the axis it runs along, from, to, whether the outline is a cross-section of the board (its
    caps are edges) rather than its face); None for a plain board."""
    if part.bends or getattr(part, "arc", None) is not None:
        from mobilya.domain.bends import bend_axes, section_outline, world
        t, a = bend_axes(part)
        h = 3 - t - a
        low = part.position[h]
        return [world(t, a, point, low) for point in section_outline(part, math.radians(10))], h, low, \
            low + part.size[h], True
    if part.shape:
        from mobilya.services.sections import _shape_points
        t = "XYZ".index(part.thickness_axis)
        return [tuple(p) for p in _shape_points(part)], t, part.position[t], part.position[t] + part.size[t], False
    return None


def prism(outline: list[Vector], axis: int, low: float, high: float, color: RGB, edge: RGB, section: bool,
          key: str = "", offset: Vector = (0.0, 0.0, 0.0)) -> Solid3:
    """A straight prism over a planar outline (convex or not), its caps across ``axis``; ``section``: the caps are the
    board's edges (a bent board's cross-section), else its faces. The sides along an arc are round (no lines between
    their facets)."""
    def moved(p: Vector, at: float) -> Vector:
        q = list(p)
        q[axis] = at
        return tuple(q[i] + offset[i] for i in range(3))
    points = [p for k, p in enumerate(outline) if math.dist(p, outline[k - 1]) > 1e-6]
    u, v = [i for i in range(3) if i != axis]
    area = sum(p[u] * q[v] - q[u] * p[v] for p, q in zip(points, points[1:] + points[:1]))
    if area < 0:
        points = points[::-1]
    up = tuple(1.0 if i == axis else 0.0 for i in range(3))
    sign = 1.0 if (u, v) in ((0, 1), (1, 2), (2, 0)) else -1.0      # (u, v, axis) right-handed or not
    cap, side = (edge, color) if section else (color, edge)
    faces = [Face3(tuple(moved(p, high) for p in points) if sign > 0 else tuple(moved(p, high) for p in points[::-1]),
                   cap, up),
             Face3(tuple(moved(p, low) for p in points[::-1]) if sign > 0 else tuple(moved(p, low) for p in points),
                   cap, tuple(-c for c in up))]
    n = len(points)

    def direction(k: int) -> tuple[float, float]:
        p, q = points[k % n], points[(k + 1) % n]
        d = math.hypot(q[u] - p[u], q[v] - p[v]) or 1.0
        return (q[u] - p[u]) / d, (q[v] - p[v]) / d
    for k in range(n):
        p, q = points[k], points[(k + 1) % n]
        du, dv = direction(k)
        out = [0.0, 0.0, 0.0]
        out[u], out[v] = dv * sign, -du * sign
        before, after = direction(k - 1), direction(k + 1)
        bend = min(abs(du * before[0] + dv * before[1]), abs(du * after[0] + dv * after[1]))
        round_ = bend > math.cos(math.radians(16)) and (abs(du * before[0] + dv * before[1]) < 1 - 1e-9
                                                         or abs(du * after[0] + dv * after[1]) < 1 - 1e-9)
        quad = [moved(p, low), moved(q, low), moved(q, high), moved(p, high)]
        normal = tuple(out)
        newell = _sub(quad[1], quad[0])
        if _dot(_cross(newell, _sub(quad[2], quad[1])), normal) < 0:
            quad = quad[::-1]
        faces.append(Face3(tuple(quad), side, normal, round_))
    return Solid3(faces, key=key)


def part_solids(part, color: RGB, edge: RGB, key: str = "", offset: Vector = (0.0, 0.0, 0.0)) -> list[Solid3]:
    """A board as the pictures draw it: its box, or (November 2026) its shape or its bend as a prism; a bent board's
    straight part is its box beside the prism of its whole cross-section."""
    found = part_outline3(part)
    low = tuple(p + d for p, d in zip(part.position, offset))
    high = tuple(p + s + d for p, s, d in zip(part.position, part.size, offset))
    if found is None:
        return [box(low, high, color, edge, "XYZ".index(part.thickness_axis), key)]
    outline, axis, start, end, section = found
    return [prism(outline, axis, start, end, color, edge, section, key, offset)]


def cabinet_solids(cabinet, fronts: bool = True, elevation: float = 0.0, extra: tuple = ()) -> list[Solid3]:
    """Every panel, the cabinet's own worktop (with its cut-out) and the fittings; without fronts on request.
    ``extra``: more boards in the cabinet's frame (the bound parts placed in it)."""
    from mobilya.domain.fittings import fittings
    from mobilya.domain.layout import worktop_outline
    solids = []
    notches = {}                        # October 2026: a board notched for a Gola profile is drawn notched
    if getattr(cabinet, "handle_type", "") == "gola":
        from mobilya.domain.front_designs import gola_cuts
        notches = gola_cuts(cabinet, {p.role: p for p in cabinet.parts()})
    for part in cabinet.parts() + tuple(extra):
        if not fronts and part.group == "front":
            continue
        face, edge = (_hex(c) for c in CABINET_COLORS.get(colour_group(part), ("#e0ddd6", "#c8c4bb")))
        if part.shape or part.bends or getattr(part, "arc", None) is not None:     # November 2026: as it is
            solids += part_solids(part, face, edge, part.role)
            continue
        for index, (low, high) in enumerate(_notched(part, notches.get(part.role, ()))):
            key = part.role if not index else f"{part.role}:{index}"
            solids.append(box(low, high, face, edge, "XYZ".index(part.thickness_axis), key))
    face, edge = (_hex(c) for c in CABINET_COLORS["worktop"])
    for x0, x1, y0, y1, _ in worktop_outline(cabinet):
        low = (min(x0, x1), min(y0, y1), float(cabinet.height))
        high = (max(x0, x1), max(y0, y1), float(cabinet.height + cabinet.worktop_thickness))
        solids.append(box(low, high, face, edge, 2, "worktop"))
    cutout = cabinet.cutout_outline() if cabinet.worktop_thickness else None
    if cutout is not None:      # the opening on the worktop's top face (sink basin or hob glass)
        x0, x1, y0, y1 = cutout
        top = cabinet.height + cabinet.worktop_thickness
        color = _hex(CUTOUT_COLORS.get(cabinet.cutout, "#555555"))
        if cabinet.cutout_curved:       # November 2026: a round or elliptic opening
            from mobilya.domain.cabinet import ellipse_points
            ring_ = [(x, y, top) for x, y in ellipse_points((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2,
                                                            (y1 - y0) / 2, 0.0, 2.0)]
            solids.append(frustum(ring_, [(x, y, top + 0.5) for x, y, _ in ring_], color, True, "cutout"))
        else:
            solids.append(box((x0, y0, top), (x1, y1, top + 0.5), color, key="cutout"))
    for fitting in fittings(cabinet, elevation):
        if not fronts and fitting.group == "front":
            continue
        color = tuple(fitting.tone) if fitting.tone else _hex(FITTING_COLORS.get(fitting.kind, "#4a4f57"))
        for index, part in enumerate(p for solid in fitting.solids for p in solid.simple()):
            key = f"{fitting.key}:{index}"
            if part.kind == "box":
                low = part.origin
                high = tuple(o + s for o, s in zip(part.origin, part.size))
                solids.append(box(low, high, color, key=key))
            else:
                solids.append(cylinder(part.origin, part.direction, part.size[0], part.size[1], color, key))
    return solids


def _grain(body) -> Vector:
    """Direction of the grain of a box: its longest side (leaned back with a chair back's tilt)."""
    axis = max(range(3), key=lambda i: body.size[i])
    if axis == 0 or not body.tilt:
        return tuple(1.0 if i == axis else 0.0 for i in range(3))
    t = math.radians(body.tilt)
    return (0.0, math.cos(t), -math.sin(t)) if axis == 1 else (0.0, math.sin(t), math.cos(t))


def solid_solids(spec) -> list[Solid3]:
    """The visible body of every solid-wood part (tenons stay inside their mortises and are left out)."""
    from mobilya.domain.solid.geometry import Box, Loft, Prism, Revolve
    from mobilya.domain.solid.hull import Poly
    from mobilya.domain.solid.species import species_color
    base = species_color(spec.species)
    solids = []
    for part in spec.parts():
        shade_factor = SOLID_SHADES.get(part.group, 1.0)
        color = tuple(c * shade_factor for c in (species_color(part.species) if part.species else base))
        end = tuple(c * END_GRAIN for c in color)
        for index, body in enumerate(part.body):
            if body in part.tenons:
                continue
            key = f"{part.role}:{index}"
            if isinstance(body, Box):
                solid = hexahedron(body.corners(), color, key=key)     # the x0 ring, then the x1 ring
                grain = _grain(body)
                faces = [Face3(f.points, end if abs(_dot(f.normal, grain)) > 0.9 else color, f.normal)
                         for f in solid.faces]                      # faces across the grain show end grain
                solids.append(Solid3(faces, key=key))
            elif isinstance(body, Loft):
                for (z0, r0), (z1, r1) in zip(body.sections, body.sections[1:]):
                    bottom = [(r0[0], r0[1], z0), (r0[2], r0[1], z0), (r0[2], r0[3], z0), (r0[0], r0[3], z0)]
                    top = [(r1[0], r1[1], z1), (r1[2], r1[1], z1), (r1[2], r1[3], z1), (r1[0], r1[3], z1)]
                    solid = frustum(bottom, top, color, key=key)
                    faces = [Face3(f.points, end if abs(f.normal[2]) > 0.9 else color, f.normal) for f in solid.faces]
                    solids.append(Solid3(faces, key=key))
            elif isinstance(body, Revolve):
                solid = turned(body.cx, body.cy, body.profile, color, key)
                faces = [Face3(f.points, end if (abs(f.normal[2]) > 0.99 and not f.round) else color, f.normal,
                               f.round) for f in solid.faces]
                solids.append(Solid3(faces, key=key))
            elif isinstance(body, Prism):
                for piece in body.convex or (body.outline,):
                    bottom = [(body.x0, y, z) for y, z in piece]
                    top = [(body.x1, y, z) for y, z in piece]
                    solids.append(frustum(bottom, top, color, key=key))
            elif isinstance(body, Poly):      # D+: wedges, keys, angled rails and splayed legs
                centre = tuple(sum(p[i] for p in body.points) / len(body.points) for i in range(3))
                solids.append(Solid3([_face(list(points), color, centre) for points in body.face_points()], key=key))
    return solids
