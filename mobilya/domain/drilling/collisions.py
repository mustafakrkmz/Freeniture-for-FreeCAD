"""Drilling model, holes that meet each other, a groove or the board's edge."""
from dataclasses import replace
import math

from mobilya.i18n import tr
from ..cabinet import CabinetPart
from .common import (
    ADJUST_PURPOSES, AXIS_INDEX, _Builder, CROSS_WALL, Groove, Hole, MIN_WALL, OPEN_PURPOSES, SHELF_PIN,
    SIDE_SUPPORTS, SYSTEM_PITCH, _thickness,
)


# --- checks ---------------------------------------------------------------------------
def _priority(hole: Hole) -> int:
    """Fitting holes first, then shelf pins, then optional pilots; extra pin positions yield to all of them."""
    if hole.purpose in ADJUST_PURPOSES:
        return 3
    return 2 if hole.optional else 1 if hole.purpose in SIDE_SUPPORTS else 0


def _check_collisions_and_bounds(b: _Builder) -> None:
    order = {id(h): n for n, h in enumerate(b.plan.holes)}
    by_face: dict[tuple[str, str], list[Hole]] = {}
    for hole in b.plan.holes:
        by_face.setdefault((hole.role, hole.face), []).append(hole)
    parts = b.parts
    by_role: dict[str, list[Hole]] = {}
    # Phase 1: every face on its own (bounds, grooves, holes too close together).
    for (role, face), holes in by_face.items():
        part = parts[role]
        grooves = b.plan.grooves_for(role) + [profile.box() for profile in b.plan.profiles_for(role)]
        others = [AXIS_INDEX[a] for a in "XYZ" if a != face[0]]
        accepted: list[Hole] = []
        lows, highs = [0.0, 0.0, 0.0], list(part.size)
        for bend in getattr(part, "bends", ()):     # November 2026: a bent board's flat blank runs on past its box
            if bend.s2 > 0:
                lows[bend.a] -= bend.developed
            else:
                highs[bend.a] += bend.developed
        # Required holes first, so an adjustment hole yields to a fitting hole.
        for hole in sorted(holes, key=lambda h: h.optional):
            radius = max(hole.diameter, hole.counter_diameter) / 2
            inside = all(lows[i] + radius - 1e-6 <= hole.origin[i] <= highs[i] - radius + 1e-6 for i in others) \
                or hole.angled or (hole.purpose in OPEN_PURPOSES and all(lows[i] <= hole.origin[i] <= highs[i]
                                                                         for i in others))
            if not inside:
                b.issue("outside", tr("{part}: the {hole} hole runs off the panel.", part=part.display_name,
                                      hole=hole.name), role)
                continue
            met = next((groove for groove in grooves if _in_groove(hole, groove, part)
                        and not (hole.purpose == "dog_bone" and groove.through)), None)
            if met is not None:
                if not hole.optional and not met.kind:
                    b.issue("groove_clash", tr("{part}: the {hole} hole meets the back panel groove.",
                                               part=part.display_name, hole=hole.name), role)
                elif not hole.optional:
                    b.issue("groove_clash", tr("{part}: the {hole} hole meets the {groove}.", part=part.display_name,
                                               hole=hole.name, groove=met.name.lower()), role)
                continue
            clash = next((other for other in accepted if _too_close(hole, other, others)
                          and not (hole.joint and hole.joint == other.joint and hole.purpose == other.purpose
                                   and hole.purpose in ("dog_bone", "cabineo_pocket", "own_connector"))), None)
            if clash is not None and hole.purpose == "shelf_pin":
                moved = _relocated_pin(hole, part, accepted)
                if moved is not None:
                    b.issue("pin_moved", tr("{part}: a shelf pin hole was moved {pitch} mm because of a {hole} "
                                            "hole; the shelf height did not change.", part=part.display_name,
                                            pitch=f"{SYSTEM_PITCH:g}", hole=clash.name), role)
                    order[id(moved)] = order[id(hole)]
                    accepted.append(moved)
                    continue
            if clash is not None:
                if hole.purpose in ADJUST_PURPOSES:
                    continue
                if hole.optional:
                    b.issue("skipped", tr("{part}: the {hole} pilot hole was skipped because it meets a {other} "
                                          "hole; drill it on site.", part=part.display_name, hole=hole.name,
                                          other=clash.name), role)
                    continue
                b.issue("collision", tr("{part}: the {hole} and {other} holes collide.", part=part.display_name,
                                        hole=hole.name, other=clash.name), role)
            accepted.append(hole)
        by_role.setdefault(role, []).extend(accepted)
    # Phase 2: boards drilled from both faces (partitions, sides with through screws), and edge holes (cam channels,
    # edge dowels, pilots) next to the holes of other joints in a face: holes must not meet inside the board.
    keep: list[Hole] = []
    for role, holes in by_role.items():
        part = parts[role]
        faces = {h.face for h in holes if h.face[0] == part.thickness_axis}
        edges = any(h.face[0] != part.thickness_axis and not h.angled for h in holes)
        if len(faces) < 2 and not (edges and len({h.face for h in holes}) > 1):
            keep.extend(holes)
            continue
        accepted = []
        for hole in sorted(holes, key=_priority):
            clash = next((other for other in accepted if _meets(hole, other, part) or _crosses(hole, other, part)),
                         None)
            if clash is None:
                accepted.append(hole)
                continue
            if _through_pair(hole, clash, part):
                # Pin holes at one spot on both faces of a partition: one hole drilled through serves both bays.
                purpose = min((hole.purpose, clash.purpose), key=lambda p: p in ADJUST_PURPOSES)
                merged = replace(clash, purpose=purpose, depth=_thickness(part), through=True)
                order[id(merged)] = order[id(clash)]
                accepted[accepted.index(clash)] = merged
                continue
            if hole.purpose == "shelf_pin":
                moved = _relocated_pin(hole, part, accepted)
                if moved is not None:
                    b.issue("pin_moved", tr("{part}: a shelf pin hole was moved {pitch} mm because of a {hole} "
                                            "hole; the shelf height did not change.", part=part.display_name,
                                            pitch=f"{SYSTEM_PITCH:g}", hole=clash.name), role)
                    order[id(moved)] = order[id(hole)]
                    accepted.append(moved)
                    continue
            if hole.purpose in ADJUST_PURPOSES:
                continue
            if hole.optional:
                b.issue("skipped", tr("{part}: the {hole} pilot hole was skipped because it meets a {other} "
                                      "hole; drill it on site.", part=part.display_name, hole=hole.name,
                                      other=clash.name), role)
                continue
            if _meets(hole, clash, part):
                b.issue("meet", tr("{part}: the {hole} hole meets the {other} hole drilled from the other face.",
                                   part=part.display_name, hole=hole.name, other=clash.name), role)
            else:
                b.issue("meet", tr("{part}: the {hole} and {other} holes collide.", part=part.display_name,
                                   hole=hole.name, other=clash.name), role)
            accepted.append(hole)
        keep.extend(accepted)
    b.plan.holes = sorted(keep, key=lambda h: order[id(h)])


def _clashes(a: Hole, b: Hole, part: CabinetPart) -> bool:
    """Same face: too close together. Opposite faces of the board: the two holes meet inside it."""
    if a.face == b.face:
        return _too_close(a, b, [AXIS_INDEX[x] for x in "XYZ" if x != a.face[0]])
    return _meets(a, b, part)


def _meets(a: Hole, b: Hole, part: CabinetPart) -> bool:
    """Holes on the two faces of a board that overlap and together go deeper than the board allows."""
    axis = part.thickness_axis
    if a.face == b.face:
        return False
    if a.face[0] != axis or b.face[0] != axis or a.angled or b.angled:
        return False
    plane = [AXIS_INDEX[x] for x in "XYZ" if x != axis]
    gap = math.dist([a.origin[i] for i in plane], [b.origin[i] for i in plane])
    if gap >= (max(a.diameter, a.counter_diameter) + max(b.diameter, b.counter_diameter)) / 2:
        return False
    return a.through or b.through or a.depth + b.depth > _thickness(part) - MIN_WALL


def _span(hole: Hole) -> tuple[int, float, float]:
    """(axis, low, high) of an axis-parallel hole along its own axis, part-local."""
    axis = AXIS_INDEX[hole.face[0]]
    start = hole.origin[axis]
    end = start + hole.direction[axis] * hole.depth
    return axis, min(start, end), max(start, end)


def _crosses(a: Hole, b: Hole, part: CabinetPart) -> bool:
    """An edge hole and a hole of another joint (in a face or another edge) meeting inside the board, with less than
    CROSS_WALL of wood between them. Holes on one face are phase 1's check, holes from the two large faces ``_meets``;
    the holes of one joint (a cam housing and its channel) meet on purpose; pocket screws are angled (open by nature)."""
    axis = part.thickness_axis
    if a.face == b.face or (a.face[0] == axis and b.face[0] == axis) or a.angled or b.angled:
        return False
    if a.joint and a.joint == b.joint:
        return False
    ia, a0, a1 = _span(a)
    ib, b0, b1 = _span(b)
    ra = max(a.diameter, a.counter_diameter) / 2 + CROSS_WALL / 2
    rb = max(b.diameter, b.counter_diameter) / 2 + CROSS_WALL / 2
    if ia == ib:                    # parallel (two edge holes from both ends of a board): the discs and the depths
        plane = [i for i in range(3) if i != ia]
        return (math.dist([a.origin[i] for i in plane], [b.origin[i] for i in plane]) < ra + rb - 1e-9
                and min(a1, b1) - max(a0, b0) > -CROSS_WALL + 1e-9)
    k = 3 - ia - ib
    di = max(0.0, a0 - b.origin[ia], b.origin[ia] - a1)     # B's axis to the nearest point of A's length
    dj = max(0.0, b0 - a.origin[ib], a.origin[ib] - b1)     # A's axis to the nearest point of B's length
    if di >= rb - 1e-9 or dj >= ra - 1e-9:
        return False
    return abs(a.origin[k] - b.origin[k]) < math.sqrt(ra * ra - dj * dj) + math.sqrt(rb * rb - di * di) - 1e-9


def _through_pair(a: Hole, b: Hole, part: CabinetPart) -> bool:
    plane = [AXIS_INDEX[x] for x in "XYZ" if x != part.thickness_axis]
    return (a.purpose in SIDE_SUPPORTS and b.purpose in SIDE_SUPPORTS and a.face != b.face and a.diameter == b.diameter
            and all(abs(a.origin[i] - b.origin[i]) < 1e-6 for i in plane))


def _in_groove(hole: Hole, groove: Groove, part: CabinetPart | None = None) -> bool:
    """A hole that meets a milled groove: on the groove's face over it; from the opposite face over it and deeper than
    the board left under the groove allows (MIN_WALL); from any other face (an edge hole, a hole in the other large
    face of a board grooved in its edge) when its cylinder runs into the groove's box (CROSS_WALL of wood kept)."""
    if hole.angled:
        return False
    radius = max(hole.diameter, hole.counter_diameter) / 2
    if hole.face == groove.face:
        plane = [AXIS_INDEX[x] for x in "XYZ" if x != hole.face[0]]
        return all(groove.low[i] - radius < hole.origin[i] < groove.high[i] + radius for i in plane)
    if part is None:
        return False
    axis = AXIS_INDEX[hole.face[0]]
    if hole.face[0] == groove.face[0]:          # from the opposite face
        plane = [i for i in range(3) if i != axis]
        if not all(groove.low[i] - radius < hole.origin[i] < groove.high[i] + radius for i in plane):
            return False
        return hole.through or hole.depth + groove.depth > part.size[axis] - MIN_WALL + 1e-9
    _, h0, h1 = _span(hole)
    if min(h1, groove.high[axis]) - max(h0, groove.low[axis]) <= -CROSS_WALL + 1e-9:
        return False
    across = [i for i in range(3) if i != axis]
    gaps = [max(0.0, groove.low[i] - hole.origin[i], hole.origin[i] - groove.high[i]) for i in across]
    return math.hypot(*gaps) < radius + CROSS_WALL - 1e-9


def _relocated_pin(hole: Hole, part: CabinetPart, accepted: list[Hole]) -> Hole | None:
    index = 0 if part.thickness_axis == "Y" else 1     # pins move along the board's depth
    value = hole.origin[index]
    step = SYSTEM_PITCH if value < part.size[index] / 2 else -SYSTEM_PITCH
    for k in (1, 2):
        origin = list(hole.origin)
        origin[index] = value + k * step
        candidate = replace(hole, origin=tuple(origin))
        if SHELF_PIN <= origin[index] <= part.size[index] - SHELF_PIN and \
                not any(_clashes(candidate, other, part) for other in accepted if other is not hole):
            return candidate
    return None


def _too_close(a: Hole, b: Hole, axes: list[int]) -> bool:
    gap = math.dist([a.origin[i] for i in axes], [b.origin[i] for i in axes])
    return gap < (max(a.diameter, a.counter_diameter) + max(b.diameter, b.counter_diameter)) / 2 + 2
