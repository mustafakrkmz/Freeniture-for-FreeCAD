"""The 3D preview of a machining operation while it is set (November 2026): what it will take out of the part.

``operation_polygons(cabinet, role, text, placement)`` and ``hole_polygons(...)`` give the faces of the volume an
operation (or a changed hole) removes, as polygons of world points (mm): a groove or a rabbet as its box, a hole as a
16-sided prism, a chamfer, roundover or cove as its section (``domain.operations.profile_points``) swept along the
edge. ``ui.operation_view`` draws them over the model; nothing goes into the document. Pure Python.
"""
import math
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.operations import Cut, geometry, parse_operations, profile_points

SIDES = 16
BOX_FACES = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))


def _world(point: tuple, placement: dict) -> tuple[float, float, float]:
    """A point of the cabinet (mm) in the 3D view: its placement turned about Z, then moved."""
    angle = math.radians(float(placement.get("rotation", 0.0) or 0.0))
    x, y, z = point
    return (round(x * math.cos(angle) - y * math.sin(angle) + float(placement.get("x", 0.0) or 0.0), 3),
            round(x * math.sin(angle) + y * math.cos(angle) + float(placement.get("y", 0.0) or 0.0), 3),
            round(z + float(placement.get("z", 0.0) or 0.0), 3))


def cut_polygons(cut: Cut) -> list[list[tuple]]:
    """The faces of what one cut removes, part-local."""
    if cut.kind == "hole":
        axis = next(i for i in range(3) if abs(cut.direction[i]) > 0.5)
        a, b = [i for i in range(3) if i != axis]
        radius = cut.diameter / 2
        rings = []
        for along in (0.0, cut.depth):
            ring = []
            for k in range(SIDES):
                angle = 2 * math.pi * k / SIDES
                point = list(cut.origin)
                point[axis] += cut.direction[axis] * along
                point[a] += radius * math.cos(angle)
                point[b] += radius * math.sin(angle)
                ring.append(tuple(point))
            rings.append(ring)
        sides = [[rings[0][k], rings[0][(k + 1) % SIDES], rings[1][(k + 1) % SIDES], rings[1][k]]
                 for k in range(SIDES)]
        return [rings[0], rings[1][::-1]] + sides
    if cut.edge:                        # an edge profile: its section at both ends, joined
        start, end = profile_points(cut)
        count = len(start)
        sides = [[start[k], start[(k + 1) % count], end[(k + 1) % count], end[k]] for k in range(count)]
        return [start, end[::-1]] + sides
    corners = [(x, y, z) for x in (cut.low[0], cut.high[0]) for y in (cut.low[1], cut.high[1])
               for z in (cut.low[2], cut.high[2])]
    return [[corners[i] for i in face] for face in BOX_FACES]


def _placed(cabinet: Cabinet, role: str, cuts: list, placement: dict) -> list[list[tuple]]:
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        return []
    return [[_world(tuple(part.position[i] + point[i] for i in range(3)), placement) for point in polygon]
            for cut in cuts for polygon in cut_polygons(cut)]


def operation_polygons(cabinet: Cabinet, role: str, text: str, placement: dict | None = None) -> list[list[tuple]]:
    """The faces of what these operations (their text) take out of the part, in the 3D view; [] when the text makes
    no operation that fits the board."""
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None or not text:
        return []
    try:
        cuts = [cut for op in parse_operations(text) for cut in geometry(op, part.size, part.thickness_axis)]
    except ValueError:
        return []
    return _placed(cabinet, role, cuts, placement or {})


def hole_polygons(cabinet: Cabinet, spot: Any, diameter: float, depth: float, u: float, v: float,
                  placement: dict | None = None) -> list[list[tuple]]:
    """The faces of a rule's hole as it would be drilled with these values (``services.part_editor.HoleSpot``)."""
    from mobilya.domain.drilling import AXIS_INDEX, face_view
    part = next((p for p in cabinet.parts() if p.role == spot.role), None)
    if part is None or diameter <= 0 or depth <= 0:
        return []
    axis = AXIS_INDEX[spot.face[0]]
    view = face_view(cabinet, part, spot.face, [])
    origin = list(spot.origin)
    origin[AXIS_INDEX[view.u_axis]] = view.width - u if view.flip_u else u
    origin[AXIS_INDEX[view.v_axis]] = v
    direction = [0.0, 0.0, 0.0]
    direction[axis] = 1.0 if spot.face[1] == "-" else -1.0
    cut = Cut(spot.face, origin=tuple(origin), direction=tuple(direction), diameter=diameter,
              depth=min(depth, part.size[axis]), kind="hole")
    return _placed(cabinet, spot.role, [cut], placement or {})


__all__ = ["cut_polygons", "hole_polygons", "operation_polygons"]
