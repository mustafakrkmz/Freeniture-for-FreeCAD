"""A design's cuts as FreeCAD solids: what the tools remove, exactly, for the door's 3D model.

A tool moving along a straight piece removes its section pushed along the piece; along an arc, its section turned
about the arc's centre; at a corner (and at the ends of an open groove) the tool itself, a body of revolution. Their
union is the cut a real machine makes: rounded on the outside of a corner, as a turning cutter leaves it. ``sharp``
adds what lifting a V cutter out of a corner removes: where the two straight cuts, carried on past the corner, meet.
The inside of a pocket or a cut-out is its floor region pushed up through the face.

Solids are built in the face's own frame (x, y along the door seen from the front, z up out of the face) and then
placed on the board: ``on_board`` maps that frame onto a Freeniture door (thickness along Y, the front at the low
end). Only FreeCAD's ``Part`` is used.
"""
import math
from typing import Any

from formniture.domain import paths as P
from formniture.domain.build import Machining, Sweep
from . import motif_store  # noqa: F401,E402 - November 2026: patterns kept with the documents

ABOVE = 1.0                         # every cut reaches this far out of the face, so the boolean leaves it cleanly
TANGENT = 1e-6


def _v(x: float, y: float, z: float = 0.0) -> Any:
    import FreeCAD
    return FreeCAD.Vector(x, y, z)


def _section_face(tool, depth: float, at: tuple, across: tuple, section: list | None = None) -> Any:
    """The tool's section in the vertical plane through ``at`` across the travel (``across``: unit, in the plane)."""
    import Part
    section = tool.section(depth, ABOVE) if section is None else section
    points = [_v(at[0] + across[0] * u, at[1] + across[1] * u, w) for u, w in section]
    return Part.Face(Part.makePolygon(points + points[:1]))


def _clipped(section: list, at: float, keep_above: bool) -> list:
    """The part of a section polygon (u, w) on one side of the line u = ``at`` (Sutherland–Hodgman)."""
    def inside(point) -> bool:
        return point[0] >= at - 1e-12 if keep_above else point[0] <= at + 1e-12
    out = []
    for k, current in enumerate(section):
        previous = section[k - 1]
        if inside(current):
            if not inside(previous):
                out.append(_crossing(previous, current, at))
            out.append(current)
        elif inside(previous):
            out.append(_crossing(previous, current, at))
    cleaned = []
    for point in out:
        if not cleaned or math.dist(cleaned[-1], point) > 1e-9:
            cleaned.append(point)
    if len(cleaned) > 1 and math.dist(cleaned[0], cleaned[-1]) < 1e-9:
        cleaned.pop()
    return cleaned


def _crossing(p: tuple, q: tuple, at: float) -> tuple:
    t = (at - p[0]) / (q[0] - p[0])
    return (at, p[1] + t * (q[1] - p[1]))


def _area(polygon: list) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(polygon, polygon[1:] + polygon[:1]))) / 2


def _body(tool, depth: float, at: tuple) -> Any:
    """The cutter itself standing at a point: its half section turned once about its axis."""
    import Part
    if tool.kind == "E":
        return Part.makeCylinder(tool.radius, depth + ABOVE, _v(at[0], at[1], -depth))
    half = [(u, w) for u, w in tool.section(depth, ABOVE) if u >= -1e-9]
    points = [_v(at[0], at[1], half[0][1])] + [_v(at[0] + u, at[1], w) for u, w in half if u > 1e-9]
    points.append(_v(at[0], at[1], ABOVE))
    face = Part.Face(Part.makePolygon(points + points[:1]))
    return face.revolve(_v(at[0], at[1], 0), _v(0, 0, 1), 360)


def _piece(tool, depth: float, p0: tuple, p1: tuple, bulge: float) -> Any:
    if abs(bulge) < P.EPS:
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return None
        face = _section_face(tool, depth, p0, (-dy / length, dx / length))
        return face.extrude(_v(dx, dy, 0))
    centre, _, sweep = P.arc_of(p0, p1, bulge)
    rx, ry = p0[0] - centre[0], p0[1] - centre[1]
    radius = math.hypot(rx, ry)
    across = (rx / radius, ry / radius)
    axis, angle = _v(centre[0], centre[1], 0), math.degrees(sweep)
    section = tool.section(depth, ABOVE)
    if min(u for u, _ in section) > -radius + 1e-9:
        return _section_face(tool, depth, p0, across, section).revolve(axis, _v(0, 0, 1), angle)
    # November 2026: an arc tighter than the cutter (a small corner radius, a cathedral's shoulder on a narrow door):
    # its section reaches over the axis it turns about, which a revolve cannot take. Each side of the axis is turned
    # on its own; together they are what the cutter sweeps (its ends are the cutter bodies at the corners).
    halves = [half for half in (_clipped(section, -radius, True), _clipped(section, -radius, False))
              if len(half) >= 3 and _area(half) > 1e-9]
    solids = [_section_face(tool, depth, p0, across, half).revolve(axis, _v(0, 0, 1), angle) for half in halves]
    return solids[0].fuse(solids[1:]) if len(solids) > 1 else solids[0]


def _corner_fill(tool, depth: float, at: tuple, incoming: tuple, outgoing: tuple) -> Any:
    """What a V cutter lifted out of a corner removes: the two straight cuts carried on past the corner, where they
    meet (only the part beyond the corner, so the inside of the corner is untouched)."""
    reach = 4 * tool.radius + 10.0
    ahead = _section_face(tool, depth, at, (-incoming[1], incoming[0])).extrude(
        _v(incoming[0] * reach, incoming[1] * reach, 0))
    behind = _section_face(tool, depth, at, (-outgoing[1], outgoing[0])).extrude(
        _v(-outgoing[0] * reach, -outgoing[1] * reach, 0))
    common = ahead.common(behind)
    return common if common.Volume > 1e-6 else None


def sweep_solids(sweep: Sweep) -> list:
    """The solids one sweep removes (face frame)."""
    tool, depth = sweep.tool, sweep.depth
    pieces = sweep.path.segments()
    solids = [s for s in (_piece(tool, depth, *piece) for piece in pieces) if s is not None]
    count = len(pieces)
    corners = range(count) if sweep.path.closed else range(1, count)
    for i in corners:
        before, after = pieces[i - 1], pieces[i]
        incoming = P.tangents(*before)[1]
        outgoing = P.tangents(*after)[0]
        if abs(incoming[0] * outgoing[1] - incoming[1] * outgoing[0]) < TANGENT and \
                incoming[0] * outgoing[0] + incoming[1] * outgoing[1] > 0:
            continue                    # a smooth join: the two pieces already meet
        solids.append(_body(tool, depth, after[0]))
        if sweep.sharp:
            fill = _corner_fill(tool, depth, after[0], incoming, outgoing)
            if fill is not None:
                solids.append(fill)
    if not sweep.path.closed:
        solids.append(_body(tool, depth, pieces[0][0]))
        solids.append(_body(tool, depth, pieces[-1][1]))
    return solids


def wire(path: P.Path, z: float = 0.0) -> Any:
    """A path as a FreeCAD wire at height z (true arcs)."""
    import Part
    edges = []
    for p0, p1, bulge in path.segments():
        if abs(bulge) < P.EPS:
            edges.append(Part.LineSegment(_v(p0[0], p0[1], z), _v(p1[0], p1[1], z)).toShape())
        else:
            centre, radius, sweep = P.arc_of(p0, p1, bulge)
            start = math.atan2(p0[1] - centre[1], p0[0] - centre[0])
            middle = start + sweep / 2
            mid = _v(centre[0] + radius * math.cos(middle), centre[1] + radius * math.sin(middle), z)
            edges.append(Part.Arc(_v(p0[0], p0[1], z), mid, _v(p1[0], p1[1], z)).toShape())
    return Part.Wire(edges)


def floor_solid(region: P.Path, depth: float) -> Any:
    import Part
    face = Part.Face(wire(region, -depth))
    return face.extrude(_v(0, 0, depth + ABOVE))


def face_solids(machining: Machining, face: str) -> list:
    """Every solid the cuts of one face remove, in that face's frame."""
    solids = []
    for floor in machining.floors:
        if floor.face == face:
            solids.append(floor_solid(floor.region, floor.depth))
    for sweep in machining.sweeps:
        if sweep.face == face:
            solids.extend(sweep_solids(sweep))
    return solids


def door_matrix(front: str, width: float, thickness: float) -> Any:
    """From the door's own frame (width along X, thickness along Y with the face to the room at 0, height along Z) to
    a board whose box starts at the origin and whose face ``front`` faces the room: "Y-" (as it is), or "X-" / "X+"
    (November 2026: the second door of an L corner, standing across; seen from the room its width runs along -Y or
    +Y)."""
    import FreeCAD
    if front == "X-":
        return FreeCAD.Matrix(0, 1, 0, 0,
                              -1, 0, 0, width,
                              0, 0, 1, 0,
                              0, 0, 0, 1)
    if front == "X+":
        return FreeCAD.Matrix(0, -1, 0, thickness,
                              1, 0, 0, 0,
                              0, 0, 1, 0,
                              0, 0, 0, 1)
    return FreeCAD.Matrix()


def on_board(machining: Machining, origin: tuple = (0.0, 0.0, 0.0), front: str = "Y-") -> list:
    """The cuts placed on a door whose box starts at ``origin``: width along X, thickness along Y (the front at the
    low end), height along Z; ``front`` "X-" / "X+": a door standing across, its face to the room that face."""
    import FreeCAD
    result = []
    to_door = FreeCAD.Matrix(1, 0, 0, 0,
                             0, 0, -1, 0,
                             0, 1, 0, 0,
                             0, 0, 0, 1)
    for solid in face_solids(machining, "A"):
        result.append(_placed(solid, to_door))
    for solid in face_solids(machining, "B"):
        placed = _placed(solid, to_door)
        result.append(placed.mirror(_v(0, machining.thickness / 2, 0), _v(0, 1, 0)))
    turned = door_matrix(front, machining.width, machining.thickness)
    turned.move(_v(*origin))
    return [_placed(solid, turned) for solid in result]


def _placed(solid: Any, matrix: Any) -> Any:
    copy = solid.copy()
    copy.transformShape(matrix)
    return copy


def fused(solids: list) -> Any:
    """One solid of overlapping tools (a raw compound of intersecting tools can split the board in the boolean)."""
    if not solids:
        return None
    from mobilya.cad.document_ops import fuse_checked
    shape = fuse_checked(solids)
    try:
        shape = shape.removeSplitter()
    except Exception:  # noqa: BLE001 - a refinement only
        pass
    return shape


__all__ = ["door_matrix", "face_solids", "floor_solid", "fused", "on_board", "sweep_solids", "wire"]
