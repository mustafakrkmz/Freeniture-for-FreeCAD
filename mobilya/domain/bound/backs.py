"""A back for a frame of bound boards (November 2026). Pure Python: no FreeCAD, no Qt.

A carcass built from bound parts — two sides, a bottom and a top standing in a reference volume, against a wall or
on the floor — has an opening at its rear. The mouse over the face behind that opening (the volume's back, the
wall: a face that is no board) finds it: ``opening_at`` steps into the space in front of the face and checks that a
board closes it on all four sides across (their faces look into the opening) and that the boards' rear edges reach
the clicked face. ``propose_back`` makes the back as the cabinets make theirs (``domain.cabinet.BACK_TYPES``):

- ``surface`` (screwed on the back): on the plane of the boards' rear edges, behind them, out to the outermost face
  of the frame each way (it covers the sides', the bottom's and the top's edges);
- ``groove``: between the four inner faces, reaching ``GROOVE_REACH`` mm into each (a groove of ``BACK_GROOVE_DEPTH``
  is cut there by the joint rule "groove"), its back face ``BACK_GROOVE_SETBACK`` mm in from the rear edges;
- ``rabbet``: the same reach, flush with the rear edges (a rabbet open to the rear edge).

Every edge of the back is bound to a face of a frame board, so the back follows them: a side moved, a carcass made
wider. ``back_type`` reads the type back from a part's specification; ``retype`` turns a back into another type
(from the boards its edges are bound to).
"""
from dataclasses import dataclass, replace

from mobilya.i18n import tr
from .geometry import Box, Frame, side_axis, side_of
from .scene import Scene
from .spec import Anchor, BoundPart, FaceRef, Layout, Span

TYPES = ("surface", "groove", "rabbet")
TYPE_NAMES = {"surface": "Nailed on (overlay)", "groove": "In a groove", "rabbet": "In a rabbet"}
THICKNESS = 8.0              # mm: the cabinets' back_thickness
MATERIAL = "MDF"             # the cabinets' back_material
GROOVE_DEPTH = 8.0           # the cabinets' BACK_GROOVE_DEPTH (and BACK_RABBET_DEPTH)
PLAY = 1.0                   # the cabinets' BACK_GROOVE_PLAY: the back stops this short of the groove's bottom
GROOVE_REACH = GROOVE_DEPTH - PLAY
SETBACK = 18.0               # the cabinets' BACK_GROOVE_SETBACK: the rear edges to the back face of the back
FRAME_REACH = 50.0           # mm: the frame's rear edges end at most this far from the face behind the opening
NEAR = 0.5                   # mm: two planes this close are one
MAX_INSIDE = 20              # shelves and partitions looked past at most, each way


@dataclass(frozen=True)
class Opening:
    """The rear of an opening framed by four boards: the back's thickness runs along ``axis`` of ``frame``."""
    frame: Frame
    axis: int                        # the axis the back's thickness runs along
    inner: dict                      # direction across ("-x", "+z" …) -> the frame board's face looking in
    outer: dict                      # direction across -> the outermost face of the frame that way
    plane: FaceRef                   # the frame boards' rear edges (the face looking out of the carcass)
    label: str = ""                  # what the opening is in (the clicked face's object)


def _unit(frame: Frame, axis: int, sign: int) -> tuple[float, float, float]:
    vector = [0.0, 0.0, 0.0]
    vector[axis] = float(sign)
    return frame.direction(vector)


def _side_toward(box: Box, world: tuple) -> str:
    local = box.frame.local_direction(world)
    axis = max(range(3), key=lambda i: abs(local[i]))
    return side_of(axis, 1 if local[axis] > 0 else -1)


def _coordinate(frame: Frame, box: Box, side: str, axis: int) -> float:
    return frame.local(box.face_point(side))[axis]


def _frame(scene: Scene, frame: Frame, axis: int, rear: int, boxes: dict, label: str = "") -> Opening | None:
    """The opening from its four boards (``boxes``: direction across -> board box) and the side of the rear."""
    inner, outer = {}, {}
    rear_world = _unit(frame, axis, rear)
    plane, plane_at = None, None
    for direction, box in boxes.items():
        other, sign = side_axis(direction), (1 if direction[0] == "+" else -1)
        inner[direction] = FaceRef(box.owner, box.role, _side_toward(box, _unit(frame, other, -sign)))
        side = _side_toward(box, rear_world)
        at = rear * _coordinate(frame, box, side, axis)
        if plane_at is None or at > plane_at + NEAR:
            plane, plane_at = FaceRef(box.owner, box.role, side), at
    for direction in boxes:
        other, sign = side_axis(direction), (1 if direction[0] == "+" else -1)
        best = None
        for box in boxes.values():
            side = _side_toward(box, _unit(frame, other, sign))
            at = sign * _coordinate(frame, box, side, other)
            if best is None or at > best[0] + NEAR:
                best = (at, FaceRef(box.owner, box.role, side))
        outer[direction] = best[1]
    return Opening(frame, axis, inner, outer, plane, label)


def _board_at(scene: Scene, bound_ref, frame: Frame, axis: int, rear: int, behind: float):
    """The board box of a face closing the space (None: no board, or a board stopping short of the rear)."""
    found = scene.resolve(bound_ref)
    if isinstance(found, str) or found.box.thickness_axis < 0:
        return None
    box = found.box
    edge = _side_toward(box, _unit(frame, axis, rear))
    if abs(_coordinate(frame, box, edge, axis) - behind) > FRAME_REACH:
        return None                                  # the board stops short of the rear: no carcass rear here
    return box


def _span(frame: Frame, box: Box, axis: int) -> tuple[float, float]:
    low = _coordinate(frame, box, _side_toward(box, _unit(frame, axis, -1)), axis)
    high = _coordinate(frame, box, _side_toward(box, _unit(frame, axis, 1)), axis)
    return min(low, high), max(low, high)


def _framed(scene: Scene, space, axis: int, rear: int, behind: float, label: str = "") -> Opening | None:
    """The opening when boards close the space on all four sides across ``axis`` (their faces looking in) and their
    rear edges reach ``behind`` (the coordinate of the rear along ``axis``). A shelf or a partition inside the
    carcass is looked past (the boards across it reach beyond it both ways): the back covers the whole carcass."""
    from .solver import nearest_faces
    frame = space.frame
    boxes = {}
    for other in (i for i in range(3) if i != axis):
        for sign in (-1, 1):
            bound = space.bound(other, sign)
            if not bound.found or bound.how != "face":
                return None
            box = _board_at(scene, bound.ref, frame, axis, rear, behind)
            if box is None:
                return None
            boxes[side_of(other, sign)] = box
    for _ in range(MAX_INSIDE):
        moved = False
        for direction, box in list(boxes.items()):
            other, sign = side_axis(direction), (1 if direction[0] == "+" else -1)
            across = [b for d, b in boxes.items() if side_axis(d) != other and side_axis(d) != axis]
            low, high = _span(frame, box, other)
            if not across or not all(_span(frame, b, other)[0] < low - NEAR and _span(frame, b, other)[1] > high + NEAR
                                     for b in across):
                continue                             # it closes the carcass that way
            point = list(frame.local(space.point))
            point[other] = (high if sign > 0 else low) + sign * 1.0      # just past the board inside
            beyond = nearest_faces(scene, frame.world(point), frame).get(side_of(other, sign))
            if beyond is None:
                return None
            box = _board_at(scene, beyond.ref, frame, axis, rear, behind)
            if box is None:
                return None
            boxes[direction] = box
            moved = True
        if not moved:
            break
    return _frame(scene, frame, axis, rear, boxes, label)


def opening_at(scene: Scene, hit) -> Opening | None:
    """The opening in front of a clicked face that is no board, framed by four boards reaching it; None otherwise."""
    from .pick import space_at
    if hit is None or hit.see_through or hit.box.thickness_axis >= 0:
        return None                                  # a board was clicked: the opening has its back (or is a shelf's)
    space = space_at(scene, hit)
    look = space.frame.local_direction(hit.box.normal(hit.side))      # into the space
    axis = max(range(3), key=lambda i: abs(look[i]))
    if axis == 2 or 1.0 - abs(look[axis]) > 1e-6:
        return None                                  # a back stands upright, square to the frame
    rear = -1 if look[axis] > 0 else 1               # the clicked face is on this side of the opening
    owner = scene.owners.get(hit.box.owner)
    return _framed(scene, space, axis, rear, space.frame.local(hit.point)[axis], owner.label if owner else "")


def _across(opening: Opening) -> tuple[int, int]:
    return tuple(i for i in range(3) if i != opening.axis)


def propose_back(opening: Opening, kind: str = "surface", thickness: float = THICKNESS, panel=None,
                 label: str | None = None, role: str = "bound_1") -> BoundPart:
    """The back of the opening, every edge bound to a face of the frame (``kind`` one of ``TYPES``)."""
    from .panel_models import DEFAULT_MODEL
    if kind not in TYPES:
        raise ValueError(tr("A back is screwed on the back, in a groove or in a rabbet."))
    spans = []
    for axis in _across(opening):
        low, high = side_of(axis, -1), side_of(axis, 1)
        if kind == "surface":
            spans.append(Span(Anchor(opening.outer[low]), Anchor(opening.outer[high])))
        else:
            spans.append(Span(Anchor(opening.inner[low], -GROOVE_REACH), Anchor(opening.inner[high], -GROOVE_REACH)))
    if kind == "surface":
        layout = Layout("face", Anchor(opening.plane, 0.0), None, "above")
    else:
        layout = Layout("face", Anchor(opening.plane, -SETBACK if kind == "groove" else 0.0), None, "below")
    return BoundPart(layout, spans[0], spans[1], role, tr("Back") if label is None else label, thickness,
                     panel or DEFAULT_MODEL)


def back_type(spec: BoundPart, scene: Scene | None = None) -> str:
    """"surface", "groove" or "rabbet" for a back made by ``propose_back`` (its gaps and placing), else "". With the
    scene, its placing face must be the edge of a board (the carcass's rear edges), not a board's large face (a
    partition standing on a side)."""
    layout = spec.layout
    if layout.mode != "face" or layout.count != 1:
        return ""
    if scene is not None:
        found = scene.resolve(layout.start.face)
        if isinstance(found, str) or found.box.thickness_axis < 0                 or side_axis(found.side) == found.box.thickness_axis:
            return ""
    gaps = [anchor.gap for span in (spec.a, spec.b) for anchor in (span.first, span.second) if anchor is not None]
    if len(gaps) != 4:
        return ""
    if layout.align == "above" and all(abs(gap) < 1e-6 for gap in gaps) and abs(layout.start.gap) < 1e-6:
        return "surface"
    if layout.align == "below" and all(gap < -1e-6 for gap in gaps):
        return "rabbet" if abs(layout.start.gap) < 1e-6 else "groove"
    return ""


def opening_of(scene: Scene, spec: BoundPart, solution) -> Opening | None:
    """The opening a back closes, found again in front of it (``scene`` without the back itself): to change its
    type."""
    from .pick import space_around
    if solution is None or not solution.ok or not solution.copies or not back_type(spec, scene):
        return None
    frame, axis = solution.host.frame, solution.axes["t"]
    plane = scene.resolve(spec.layout.start.face)
    if isinstance(plane, str):
        return None
    rear = 1 if frame.local_direction(plane.box.normal(plane.side))[axis] > 0 else -1
    copy = solution.copies[0]
    centre = [(lo.value + hi.value) / 2 for lo, hi in zip(copy.low, copy.high)]
    front = (copy.low if rear > 0 else copy.high)[axis].value
    point = list(centre)
    point[axis] = front - rear * 1.0                 # just in front of the back: inside the opening
    space = space_around(scene, frame.world(point), frame)
    behind = frame.local(plane.box.face_point(plane.side))[axis]
    return _framed(scene, space, axis, rear, behind)


def retype(scene: Scene, spec: BoundPart, solution, kind: str) -> BoundPart:
    """The back as another type, its name, panel, thickness, bands, grain and joint rules kept."""
    opening = opening_of(scene, spec, solution)
    if opening is None:
        raise ValueError(tr("This part is not a back bound to the boards round its opening."))
    new = propose_back(opening, kind, spec.thickness, spec.panel, spec.label, spec.role)
    return replace(new, bands=spec.bands, grain=spec.grain, reference=spec.reference, joints=spec.joints)


def back_panel(models) -> object | None:
    """The panel model for a back: the cabinets' back material at their back thickness, else any of that thickness."""
    models = list(models)
    for model in models:
        if model.material.casefold() == MATERIAL.casefold() and abs(model.thickness - THICKNESS) < 1e-6:
            return model
    return next((model for model in models if abs(model.thickness - THICKNESS) < 1e-6), None)


__all__ = ["GROOVE_REACH", "Opening", "SETBACK", "THICKNESS", "TYPES", "TYPE_NAMES", "back_panel", "back_type",
           "opening_at", "opening_of", "propose_back", "retype"]
