"""Drilling model, handles and push latches: where they go and their holes."""
from dataclasses import dataclass, replace
import math
from typing import Any

from mobilya.i18n import tr
from ..cabinet import APPLIANCE_FRONT, Cabinet, CabinetPart, cutout_name, DoorLeaf, FACE_HANDLE_EDGE, handle_name
from ..cabinet import HANDLE_KEYS as _HANDLE_KEYS
from .common import (
    _blind, _Builder, HANDLE_CLEARANCE, HANDLE_EDGE, HANDLE_END, HANDLE_HEAD, HANDLE_HEAD_PROUD, HANDLE_HEAD_ROOM,
    HANDLE_HOLE, LATCH_EDGE, LATCH_PLATE_HOLE, MIN_WALL, system_line, SYSTEM_PITCH,
)
from .hinge_holes import bifold_face


# --- handles, latches, legs ------------------------------------------------------------
def handle_place(cabinet: Cabinet, role: str) -> tuple[str, float, float]:
    """(alignment, edge, end) of a front's handle, its own or the cabinet's: auto (the rule) | top | centre | bottom;
    how far its holes stay from the opening edge of a door (HANDLE_EDGE) and the nearest hole from the top or bottom
    edge (HANDLE_END)."""
    own = cabinet.overrides_by_role().get(role, {})
    return (own.get("handle_align", cabinet.handle_align(role)), float(own.get("handle_edge", HANDLE_EDGE)),
            float(own.get("handle_end", HANDLE_END)))


def _handle_centre(elevation: float, bottom: float, height: float, half: float, end: float = HANDLE_END,
                   align: str = "auto") -> float:
    """Height of a door handle's centre above the door's bottom edge: by the rule (auto), or at the top, in the centre
    or at the bottom of the door, its nearest hole ``end`` from that edge."""
    if align == "centre":
        return height / 2
    bottom_z = elevation + bottom
    if align == "top":
        centre = height - end - half
    elif align == "bottom":
        centre = end + half
    elif height >= 1200:
        centre = 1000 - bottom_z
    elif bottom_z >= 1000:
        centre = end + half
    else:
        centre = height - end - half
    return min(max(centre, end + half), height - end - half)


def face_handle_rule(height: float, align: str = "auto", end: float = HANDLE_END) -> float:
    """Height of a drawer front's handle line above its bottom edge: by the rule (the middle of a low front, ``end``
    under the top of a high one), or at the top, in the centre or at the bottom (never past the middle)."""
    if align == "top" or (align == "auto" and height >= 250):
        return max(height - end, height / 2)
    if align == "bottom":
        return min(end, height / 2)
    return height / 2


def door_handle_x(leaf: DoorLeaf, edge: float = HANDLE_EDGE) -> float:
    """Cabinet x of a door's handle screws: ``edge`` in from the opening edge."""
    width = leaf.size[0]
    return leaf.position[0] + (width - edge if leaf.hinge_side == "left" else edge)


@dataclass(frozen=True)
class HandleSetup:
    """What places one handle: its kind and bar (hole spacing), its own move, its alignment and its distances from
    the opening edge and from the top or bottom edge (see ``handle_place``)."""
    kind: str
    spacing: float
    offset: float
    align: str
    edge: float
    end: float


def handle_setup(cabinet: Cabinet, role: str, **changes: Any) -> HandleSetup:
    """The handle of a door or drawer front as it is, or with some of its settings changed (the editor's ranges)."""
    kind, spacing, offset = cabinet.handle_choice(role)
    align, edge, end = handle_place(cabinet, role)
    return replace(HandleSetup(kind, spacing, offset, align, edge, end), **changes)


def _door_boards(cabinet: Cabinet, leaf: DoorLeaf) -> list[CabinetPart]:
    """The boards behind a door whose front edge is at the carcass front, over the door's height (any x)."""
    if cabinet.corner_type == "l_shape" or leaf.bifold:
        return []
    front = cabinet.front_recess
    bottom, top = leaf.position[2], leaf.position[2] + leaf.size[2]
    return [part for part in cabinet.parts()
            if part.group in ("carcass", "shelf") and part.position[1] < front + HANDLE_HEAD_PROUD - 1e-6
            and part.position[2] < top - 1e-6 and part.position[2] + part.size[2] > bottom + 1e-6]


def _boards_at(boards: list[CabinetPart], x: float) -> list[CabinetPart]:
    radius = HANDLE_HEAD / 2
    return [part for part in boards if part.position[0] - radius < x < part.position[0] + part.size[0] + radius]


def handle_boards(cabinet: Cabinet, leaf: DoorLeaf) -> list[CabinetPart]:
    """The boards right behind a door at its handle: their front edge is at the carcass front (an upright rail under a
    sink, a fixed shelf or middle panel, the top), where the heads of the handle screws would sit. Loose shelves stand
    SHELF_FRONT_SETBACK back and let the heads pass."""
    return _boards_at(_door_boards(cabinet, leaf), door_handle_x(leaf, handle_place(cabinet, leaf.role)[1]))


def _handle_blocked(boards: list[CabinetPart], zs: list[float]) -> CabinetPart | None:
    """The first board a handle screw head at one of the heights (cabinet z) would sit against."""
    margin = HANDLE_HEAD / 2 + HANDLE_HEAD_ROOM
    return next((board for board in boards for z in zs
                 if board.position[2] - margin + 1e-6 < z < board.position[2] + board.size[2] + margin - 1e-6), None)


HANDLE_LINE_WIDTH = 12.0        # mm: a door's shape is measured this wide round the handle line (a bar's Ø)


def door_span(cabinet: Cabinet, leaf: DoorLeaf, x: float) -> tuple[float, float]:
    """December 2026: (low, high) above the door's bottom edge where the door has board along its handle line at
    cabinet ``x`` (``HANDLE_LINE_WIDTH`` wide): its whole height, less a corner its own shape takes (a door rounded
    beside a bent edge)."""
    height = leaf.size[2]
    part = next((p for p in cabinet.parts() if p.role == leaf.role), None)
    if part is None or not part.shape or part.thickness_axis != "Y":
        return 0.0, height
    from ..board_shape import crossings, local, polygon
    points = [(part.position[0] + q[0], part.position[2] + q[2] - leaf.position[2])
              for q in (local(a, b, part.size, part.thickness_axis) for a, b in polygon(part.shape))]
    low, high = 0.0, height
    for at in (x - HANDLE_LINE_WIDTH / 2, x, x + HANDLE_LINE_WIDTH / 2):
        spans = crossings(points, 0, at)
        if not spans:
            continue
        a, b = max(spans, key=lambda span: span[1] - span[0])
        low, high = max(low, a), min(high, b)
    return low, high


def _door_range(leaf: DoorLeaf, setup: HandleSetup, span: tuple | None) -> tuple[float, float]:
    """Where a door handle's centre can go: its end holes ``end`` from the door's ends, or from the edge of the door's
    shape along the handle line (``span``, ``door_span``)."""
    half = setup.spacing / 2
    low_edge, high_edge = span if span is not None else (0.0, leaf.size[2])
    low = max(setup.end + half, low_edge + setup.end + half)
    return low, min(leaf.size[2] - setup.end - half, high_edge - setup.end - half)


def _door_centre(leaf: DoorLeaf, elevation: float, setup: HandleSetup, boards: list[CabinetPart],
                 span: tuple | None = None) -> float:
    """The handle centre above the door's bottom edge by its alignment, kept on the door's shape (``span``), moved
    (only when needed, as little as possible) so that no screw head sits against one of the boards behind it."""
    half = setup.spacing / 2
    bottom, height = leaf.position[2], leaf.size[2]
    rule = _handle_centre(elevation, bottom, height, half, setup.end, setup.align)
    low, high = _door_range(leaf, setup, span)
    if low <= high + 1e-6:
        rule = min(max(rule, low), high)
    offsets = (-half, half) if half else (0.0,)
    if not boards or _handle_blocked(boards, [bottom + rule + s for s in offsets]) is None:
        return rule
    margin = HANDLE_HEAD / 2 + HANDLE_HEAD_ROOM
    options = [round(edge - bottom - s, 1) for board in boards
               for edge in (board.position[2] - margin, board.position[2] + board.size[2] + margin) for s in offsets]
    options = sorted((c for c in options if low - 1e-6 <= c <= high + 1e-6
                      and _handle_blocked(boards, [bottom + c + s for s in offsets]) is None),
                     key=lambda c: (abs(c - rule), c))
    return options[0] if options else rule


def door_handle_rule(cabinet: Cabinet, leaf: DoorLeaf, elevation: float = 0.0, half: float | None = None) -> float:
    """The rule's handle centre above the door's bottom edge, moved (only when needed, as little as possible) so that
    no screw head sits against a board behind the door: under a sink the rail stands on edge right behind the top of
    the door, so the handle of a base door goes below it."""
    setup = handle_setup(cabinet, leaf.role)
    if half is not None:
        setup = replace(setup, spacing=2 * half)
    x = door_handle_x(leaf, setup.edge)
    return _door_centre(leaf, elevation, setup, _boards_at(_door_boards(cabinet, leaf), x), door_span(cabinet, leaf, x))


def _door_place(leaf: DoorLeaf, elevation: float, setup: HandleSetup, boards: list[CabinetPart],
                span: tuple | None = None) -> tuple[float, str]:
    """(centre, problem): the aligned centre moved by the handle's own offset; an offset that would take the handle
    off the door (or off its shape, ``span``) is not applied (problem)."""
    rule = _door_centre(leaf, elevation, setup, boards, span)
    if not setup.offset or setup.kind == "none":
        return rule, ""
    low, high = _door_range(leaf, setup, span)
    if low - 1e-6 <= rule + setup.offset <= high + 1e-6:
        return rule + setup.offset, ""
    return rule, tr("{part}: the handle would come off the door; from where the rule puts it, it can move from {low} "
                    "to {high} mm.", part=leaf.title, low=f"{low - rule:+g}", high=f"{high - rule:+g}")


def door_handle(cabinet: Cabinet, leaf: DoorLeaf, elevation: float = 0.0) -> tuple[str, float, float, str]:
    """(kind, hole spacing, centre above the door's bottom edge, problem) of a door's handle.

    The centre is the rule's (top of a base door, bottom of a wall door, 1 m from the floor on a tall one, clear of the
    boards behind the door: ``door_handle_rule``) moved by the door's own exception; an offset that would take the
    handle off the door is not applied ("problem")."""
    setup = handle_setup(cabinet, leaf.role)
    x = door_handle_x(leaf, setup.edge)
    boards = _boards_at(_door_boards(cabinet, leaf), x)
    centre, problem = _door_place(leaf, elevation, setup, boards, door_span(cabinet, leaf, x))
    return setup.kind, setup.spacing, centre, problem


def _handle_role(message: str) -> str:
    """The part a handle_fit message is about (its text before the first ':'): the same door with another spacing."""
    return message.split(":", 1)[0]


def door_handle_layout(cabinet: Cabinet, leaf: DoorLeaf, elevation: float = 0.0, setup: HandleSetup | None = None,
                       boards: list[CabinetPart] | None = None) -> tuple[str, list[tuple[float, float]], str, str]:
    """(host role, hole points (x, z), issue code, message) of a door's handle (not an L corner's): a flap's across
    its free edge, a door's along its opening edge. Code "" when it is drilled cleanly; handle_fit and handle_stile
    leave it undrilled, handle_board drills it with the warning, handle_offset is a move that is not applied."""
    setup = setup or handle_setup(cabinet, leaf.role)
    if setup.kind == "none":
        return leaf.role, [], "", ""
    if boards is None:
        boards = _door_boards(cabinet, leaf)
    half = setup.spacing / 2
    width, _, height = leaf.size
    if leaf.flap:
        free = "bottom" if leaf.hinge_side == "top" else "top"
        host, length = leaf.stile(free), width
    else:
        host, length = leaf.stile("right" if leaf.hinge_side == "left" else "left"), height
    if setup.spacing and length < setup.spacing + 2 * setup.end:
        return host, [], "handle_fit", tr("{part}: a {spacing} mm handle does not fit the door; choose a knob.",
                                          part=leaf.title, spacing=f"{setup.spacing:g}")
    if leaf.framed and setup.edge + HANDLE_HOLE / 2 + MIN_WALL > cabinet.frame_of(leaf):
        return host, [], "handle_stile", tr("{part}: the handle holes do not fit a {frame} mm stile.",
                                            part=leaf.title, frame=f"{cabinet.frame_of(leaf):g}")
    if leaf.flap:
        x = leaf.position[0] + width / 2
        z = leaf.position[2] + (setup.edge if free == "bottom" else height - setup.edge)
        return host, ([(x - half, z), (x + half, z)] if setup.spacing else [(x, z)]), "", ""
    x = door_handle_x(leaf, setup.edge)
    boards = _boards_at(boards, x)
    centre, problem = _door_place(leaf, elevation, setup, boards, door_span(cabinet, leaf, x))
    centre += leaf.position[2]
    points = [(x, centre - half), (x, centre + half)] if setup.spacing else [(x, centre)]
    board = _handle_blocked(boards, [z for _, z in points])
    if board is not None:
        return host, points, "handle_board", tr("{part}: the handle screw heads would sit against {board} behind the "
                                                "door; move the handle.", part=leaf.title, board=board.display_name)
    return host, points, ("handle_offset" if problem else ""), problem


def face_handle(cabinet: Cabinet, face: CabinetPart, setup: HandleSetup | None = None) -> tuple[str, float, float, str]:
    """(kind, hole spacing, centre above the bottom edge, problem) of the handle across a drawer front."""
    setup = setup or handle_setup(cabinet, face.role)
    kind, spacing, offset = setup.kind, setup.spacing, setup.offset
    height = face.size[2]
    rule = face_handle_rule(height, setup.align, setup.end)
    if not offset or kind == "none":
        return kind, spacing, rule, ""
    low, high = FACE_HANDLE_EDGE, height - FACE_HANDLE_EDGE
    if low - 1e-6 <= rule + offset <= high + 1e-6:
        return kind, spacing, rule + offset, ""
    return kind, spacing, rule, tr("{part}: the handle would come off the front; from where the rule puts it, it can "
                                   "move from {low} to {high} mm.", part=face.display_name, low=f"{low - rule:+g}",
                                   high=f"{high - rule:+g}")


def handle_issue(cabinet: Cabinet, role: str, elevation: float = 0.0, **changes: Any) -> str:
    """Why the handle of this door or drawer front could not be fitted cleanly with these settings changed
    (spacing, edge, end, …); "" when it can. The editor offers only ranges in which every value is ""."""
    if cabinet.handle_type not in ("bar", "knob"):
        return ""
    setup = handle_setup(cabinet, role, **changes)
    leaf = cabinet.leaf(role)
    if leaf is not None:
        if cabinet.corner_type == "l_shape":            # the bi-fold door's handle (_bifold_handle)
            if setup.kind == "none" or not leaf.bifold:
                return ""
            if setup.spacing and leaf.size[2] < setup.spacing + 2 * HANDLE_END:
                return tr("{part}: a {spacing} mm handle does not fit the door; choose a knob.", part=leaf.title,
                          spacing=f"{setup.spacing:g}")
            return _door_place(leaf, elevation, setup, [])[1]
        return door_handle_layout(cabinet, leaf, elevation, setup)[3]
    face = next((p for p in cabinet.parts() if p.role == role), None)
    if face is None:
        return ""
    points, code, message = front_handle_layout(cabinet, face, setup)
    return message


def handle_problems(cabinet: Cabinet, elevation: float = 0.0) -> dict[tuple[str, str], str]:
    """(role, key) -> why a handle exception cannot be applied: no handle holes in this cabinet, a bar on a cabinet
    with knobs, a handle moved off its front, the door of an L corner without the handle."""
    table = cabinet.overrides_by_role()
    wanted = [(role, key) for role, keys in table.items() for key in _HANDLE_KEYS if key in keys]
    if not wanted:
        return {}
    problems: dict[tuple[str, str], str] = {}
    if cabinet.handle_type not in ("bar", "knob"):
        reason = tr("The fronts of this cabinet have no handle holes ({handle}); a handle exception needs bar handles "
                    "or knobs.", handle=handle_name(cabinet.handle_type))
        return {slot: reason for slot in wanted}
    leaves = {leaf.role: leaf for leaf in cabinet.door_leaves()}
    faces = {p.role: p for p in cabinet.parts() if p.role.endswith("_face") or p.role == APPLIANCE_FRONT}
    for role, key in wanted:
        own = table[role]
        leaf = leaves.get(role)
        if key == "handle" and own[key] == "bar" and not cabinet.handle_spacing and not own.get("handle_spacing"):
            problems[(role, key)] = tr("A bar handle needs the hole spacing of the cabinet's bar handles; this cabinet "
                                       "has knobs.")
        elif key == "handle_spacing" and own[key] % 32:
            problems[(role, key)] = tr("The handle hole spacing is a multiple of 32 mm (96, 128, 160 …).")
        elif key == "handle_spacing" and cabinet.handle_choice(role)[0] != "bar":
            problems[(role, key)] = tr("Only a bar handle has a hole spacing; this front has a knob or no handle.")
        elif key == "handle_edge" and leaf is None:
            problems[(role, key)] = tr("A drawer handle stays in the middle of its front.")
        elif key == "handle_edge" and own[key] > leaf.size[0 if not leaf.flap else 2] / 2 + 1e-6:
            problems[(role, key)] = tr("{part}: the handle can stand at most {most} mm from the opening edge (the "
                                       "middle of the door).", part=leaf.title,
                                       most=f"{leaf.size[0 if not leaf.flap else 2] / 2:g}")
        elif key in ("handle_align", "handle_offset") and leaf is not None and leaf.flap:
            problems[(role, key)] = tr("A flap's handle runs along its free edge, in the middle; it is not moved up "
                                       "or down.")
        elif cabinet.corner_type == "l_shape" and role in leaves and not leaves[role].bifold:
            problems[(role, key)] = tr("The handle of an L-shaped corner is on door 2.")
        elif key == "handle_offset" and own.get("handle") == "none":
            problems[(role, key)] = tr("There is no handle on this front to move.")
        elif key in ("handle_offset", "handle_end") and role in leaves:
            problem = door_handle(cabinet, leaves[role], elevation)[3]
            if problem:
                problems[(role, key)] = problem
        elif key in ("handle_offset", "handle_end") and role in faces:
            problem = face_handle(cabinet, faces[role])[3]
            if problem:
                problems[(role, key)] = problem
    return problems


def _handles(b: _Builder) -> None:
    """Bar handles and knobs are screwed through the front; profiles and push latches need no front holes."""
    cabinet, parts = b.cabinet, b.parts
    if cabinet.handle_type not in ("bar", "knob"):
        return
    for leaf in cabinet.door_leaves():
        if cabinet.corner_type == "l_shape":
            if leaf.bifold:
                _bifold_handle(b, leaf)
            continue
        host, points, code, message = door_handle_layout(cabinet, leaf, b.elevation)
        if code in ("handle_fit", "handle_stile", "handle_board"):
            b.issue(code, message, host)
        if points:
            _handle_holes(b, parts[host], points)
    # Drawer fronts, and the decor panel of a fully integrated appliance, take the handle across their top.
    for face in (p for p in cabinet.parts() if p.role.endswith("_face") or p.role == APPLIANCE_FRONT):
        points, code, message = front_handle_layout(cabinet, face)
        if code == "handle_fit":
            b.issue(code, message, face.role)
            continue
        if not points:
            continue                    # its handle is left off by an exception
        _handle_holes(b, face, points)
        box_front = _box_front(parts, face)
        if box_front is not None:
            _handle_clearance(b, face, box_front, points)


def _box_front(parts: dict, face: CabinetPart) -> CabinetPart | None:
    return parts.get(face.role.removesuffix("_face") + "_front") if face.role.endswith("_face") else None


def front_handle_layout(cabinet: Cabinet, face: CabinetPart, setup: HandleSetup | None = None
                        ) -> tuple[list[tuple[float, float]], str, str]:
    """(hole points (x, z), issue code, message) of the handle across a drawer front: no points without a handle,
    handle_fit when the bar is longer than the front, handle_box when a screw meets the drawer box, handle_offset
    for a move that is not applied."""
    if cabinet.handle_type not in ("bar", "knob"):
        return [], "", ""
    setup = setup or handle_setup(cabinet, face.role)
    kind, spacing, centre_z, problem = face_handle(cabinet, face, setup)
    if kind == "none":
        return [], "", ""
    half = spacing / 2
    width, _, height = face.size
    if spacing and width < spacing + 2 * HANDLE_END:
        return [], "handle_fit", tr("{part}: a {spacing} mm handle does not fit the drawer front.",
                                    part=face.display_name, spacing=f"{spacing:g}")
    x, z = face.position[0] + width / 2, face.position[2] + centre_z
    points = [(x - half, z), (x + half, z)] if spacing else [(x, z)]
    box_front = next((p for p in cabinet.parts() if p.role == face.role.removesuffix("_face") + "_front"), None) \
        if face.role.endswith("_face") else None
    if box_front is not None and any(_meets_box(box_front, point) for point in points):
        return points, "handle_box", tr("{part}: the handle screw meets the drawer box; choose another handle or "
                                        "handle spacing.", part=face.display_name)
    return points, ("handle_offset" if problem else ""), problem


def _through_box(box_front: CabinetPart, point: tuple[float, float]) -> bool:
    radius = HANDLE_CLEARANCE / 2
    x0, z0 = box_front.position[0], box_front.position[2]
    x1, z1 = x0 + box_front.size[0], z0 + box_front.size[2]
    x, z = point
    return x0 + radius <= x <= x1 - radius and z0 + radius <= z <= z1 - radius


def _meets_box(box_front: CabinetPart, point: tuple[float, float]) -> bool:
    """A handle screw that neither passes through the drawer box front nor stands above it meets the box."""
    radius = HANDLE_CLEARANCE / 2
    x0, x1 = box_front.position[0], box_front.position[0] + box_front.size[0]
    x, z = point
    above = x0 + radius <= x <= x1 - radius and z - radius >= box_front.position[2] + box_front.size[2]
    return not _through_box(box_front, point) and not above


def _handle_clearance(b: _Builder, face: CabinetPart, box_front: CabinetPart,
                      points: list[tuple[float, float]]) -> None:
    """The handle screws of a drawer go through the drawer box front too: clearance holes at the same X/Z.

    Above the box walls the screw head is reachable from inside without one; anywhere else the screw
    would meet the box (or the carcass) and the handle cannot be fitted."""
    joint = f"{box_front.role}-handle"
    drilled = 0
    for x, z in points:
        if _through_box(box_front, (x, z)):
            b.face_hole(box_front, "Y+", [x, 0.0, z], "handle_clearance", HANDLE_CLEARANCE, box_front.size[1], joint,
                        through=True)
            drilled += 1
        elif _meets_box(box_front, (x, z)):
            b.issue("handle_box", tr("{part}: the handle screw meets the drawer box; choose another handle or "
                                     "handle spacing.", part=face.display_name), face.role)
    b.plan.counts["handle_screw_long"] += drilled


def _bifold_handle(b: _Builder, leaf: DoorLeaf) -> None:
    """L corner: the handle sits on the second door near its free edge, at the end of arm B."""
    door = b.parts[leaf.role]
    kind, spacing, centre, _ = door_handle(b.cabinet, leaf, b.elevation)
    if kind == "none":
        return
    width, height = leaf.size[0], leaf.size[2]
    half = spacing / 2
    if spacing and height < spacing + 2 * HANDLE_END:
        b.issue("handle_fit", tr("{part}: a {spacing} mm handle does not fit the door; choose a knob.",
                                 part=leaf.title, spacing=f"{spacing:g}"), door.role)
        return
    inner, _ = bifold_face(b.cabinet)
    y = door.position[1] + handle_place(b.cabinet, leaf.role)[1]
    centre = door.position[2] + centre
    joint = f"{door.role}-handle"
    for z in ((centre - half, centre + half) if spacing else (centre,)):
        b.face_hole(door, inner, [0.0, y, z], "handle", HANDLE_HOLE, door.size[0], joint, through=True)
    b.plan.counts["handle_bar" if spacing else "handle_knob"] += 1
    if spacing:
        b.plan.counts[f"handle_bar_{spacing:g}"] += 1
    _count_model(b, leaf.role, spacing)


def _handle_holes(b: _Builder, front: CabinetPart, points: list[tuple[float, float]]) -> None:
    """Through holes at (x, z) in cabinet coordinates, drilled from the inside of the front."""
    joint = f"{front.role}-handle"
    for x, z in points:
        b.face_hole(front, "Y+", [x, 0.0, z], "handle", HANDLE_HOLE, front.size[1], joint, through=True)
    b.plan.counts["handle_bar" if len(points) == 2 else "handle_knob"] += 1
    if len(points) == 2:            # October 2026: a front may have a bar of its own length
        b.plan.counts[f"handle_bar_{round(math.dist(*points), 1):g}"] += 1
    _count_model(b, front.role, round(math.dist(*points), 1) if len(points) == 2 else 0.0)


def _count_model(b: _Builder, role: str, spacing: float) -> None:
    """November 2026: the handles by model, hole spacing and colour, for the hardware list ("handle:model:Ø:colour")."""
    model, finish = b.cabinet.handle_of(role)
    if model:
        b.plan.counts[f"handle:{model}:{spacing:g}:{finish}"] += 1


def latch_positions(cabinet: Cabinet) -> list[tuple[DoorLeaf, CabinetPart, float]]:
    """Push to open: (door, panel above it, latch x) — one latch under the panel above each door."""
    if cabinet.handle_type != "push":
        return []
    parts = {p.role: p for p in cabinet.parts()}
    result = []
    niche_leaves = [leaf for leaf in cabinet.door_leaves() if leaf.niche]
    top = parts.get("top") or _latch_rail(cabinet, parts.get("top_rail_front"))
    for leaf in cabinet.door_leaves():
        if leaf.flap or leaf.track:
            continue                # a flap is pushed open at its free edge: its latch is fitted on site
        on_top = cabinet.drawers_on_top and cabinet.bay_has_drawers(leaf.bay)
        if leaf.span or leaf.space:     # a door of the map or over spaces: under the board above it
            above = cabinet.edge_board(leaf, "top")
            above = parts.get(above.role) if above is not None else None
            if above is None:
                continue
            width = leaf.size[0]
            x = leaf.position[0] + (width - LATCH_EDGE if leaf.hinge_side == "left" else LATCH_EDGE)
            low, high = above.position[0] + 15, above.position[0] + above.size[0] - 15
            result.append((leaf, above, min(max(x, low), high)))
            continue
        if leaf.niche:
            # door_leaves() builds new objects on every call: compare by number, not identity.
            if len(niche_leaves) > 1 and leaf.number == niche_leaves[0].number:
                continue            # the lower of two fridge doors has no panel above it
            above = parts.get("niche_top", top)
        else:
            above = parts[cabinet.divider_role(leaf.bay)] if on_top else top
        if above is None:
            continue                # under a sink or hob without a flat front rail: see _top_rail_issues
        width = leaf.size[0]
        x = leaf.position[0] + (width - LATCH_EDGE if leaf.hinge_side == "left" else LATCH_EDGE)
        low, high = above.position[0] + 15, above.position[0] + above.size[0] - 15
        result.append((leaf, above, min(max(x, low), high)))
    return result


def _latch_rail(cabinet: Cabinet, rail: CabinetPart | None) -> CabinetPart | None:
    """A flat front rail under a sink or hob carries the push latches when both plate holes fit under it."""
    if rail is None or rail.thickness_axis != "Z":
        return None
    line = system_line(cabinet)
    low, high = rail.position[1], rail.position[1] + rail.size[1]
    margin = LATCH_PLATE_HOLE[0] / 2 + MIN_WALL
    return rail if low + margin <= line and line + SYSTEM_PITCH <= high - margin else None


def _top_rail_issues(b: _Builder) -> None:
    """Under a sink or hob: a rail that found no room, and push latches without a board to hang under."""
    cabinet, parts = b.cabinet, b.parts
    if not cabinet.top_rails:
        return
    kind = cutout_name(cabinet.cutout).lower()
    if "top_rail_front" not in parts:
        b.issue("top_rail", tr("There is no room for a front rail under the {kind}: the worktop alone holds the sides "
                               "together at the front; screw it to both sides.", kind=kind))
    back = "back_rail" if cabinet.back_type == "none" else "top_rail_back"
    if back not in parts:
        b.issue("top_rail", tr("There is no room for a back rail under the {kind}: the worktop alone holds the sides "
                               "together at the back; screw it to both sides.", kind=kind))
    if cabinet.handle_type == "push" and any(not leaf.niche for leaf in cabinet.door_leaves()) and \
            _latch_rail(cabinet, parts.get("top_rail_front")) is None and not cabinet.drawers_on_top:
        b.issue("latch_mount", tr("Under the {kind} there is no flat front rail for the push latches; fit them to "
                                  "the sides with an angled adapter plate.", kind=kind))


def _latches(b: _Builder) -> None:
    line = system_line(b.cabinet)
    for leaf, above, x in latch_positions(b.cabinet):
        joint = f"{leaf.role}-latch"
        for y in (line, line + SYSTEM_PITCH):
            b.face_hole(above, "Z-", [x, y, above.position[2]], "latch_plate", LATCH_PLATE_HOLE[0],
                        _blind(LATCH_PLATE_HOLE[1], above.size[2]), joint)
        b.plan.counts["latch"] += 1
