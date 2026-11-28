"""Drilling model, hinges: cup and plate holes, flap and bi-fold fittings, what a hinge needs room for."""
from dataclasses import dataclass, replace
from functools import lru_cache
import math

from mobilya.i18n import language, tr
from ..cabinet import Cabinet, CabinetPart, DoorLeaf, FRAME_GROOVE
from ..suppliers import hinge_setting, HingeSetting
from .common import (
    BIFOLD_EDGE, BIFOLD_PILOT, BIFOLD_PLATE_LINE, _blind, _boards_on, _Builder, DrillIssue, HINGE_BOARD_CLEARANCE,
    HINGE_CUP, HINGE_CUP_DEPTH, HINGE_CUP_DISTANCE, HINGE_CUP_GAP, HINGE_END, HINGE_FIXING, HINGE_MIN_END,
    HINGE_MIN_SPACING, HINGE_PLATE_HOLE, HINGE_PLATE_SPREAD, HINGE_SCREW_PILOT, HINGE_STAGGER, MIN_WALL, OPPOSITE,
    system_line, SYSTEM_PITCH,
)


def hinge_edge(angle: int) -> float:
    """Cup centre distance from the hinge edge of the door for this opening angle (Freeniture's generic hinge)."""
    return HINGE_CUP / 2 + HINGE_CUP_DISTANCE.get(angle, HINGE_CUP_DISTANCE[110])


@dataclass(frozen=True)
class HingeGeometry:
    """Where a cabinet's hinges are drilled: Freeniture's generic hinge, or the supplier system it was drawn with."""
    edge: float                         # cup centre from the hinge edge of the door
    cup: float
    cup_depth: float
    fixing: tuple = ()                  # (spacing, offset away from the edge) of the cup's dowels or screws
    fixing_hole: tuple = ()             # (Ø, depth); () = nothing drilled for them
    plate: tuple = ()                   # ((from the carcass front edge, up from the hinge height), …)
    plate_hole: tuple = HINGE_PLATE_HOLE
    setting: HingeSetting | None = None


def hinge_geometry(cabinet: Cabinet) -> HingeGeometry:
    """Stage F: the cup, its fixing and the plate holes of the cabinet's hinges (cached per cabinet and language)."""
    return _hinge_geometry(cabinet, language())


@lru_cache(maxsize=1024)
def _hinge_geometry(cabinet: Cabinet, _language: str) -> HingeGeometry:
    system = cabinet.hinge_system
    if system is None:
        line = system_line(cabinet)
        return HingeGeometry(hinge_edge(cabinet.hinge_angle), HINGE_CUP, HINGE_CUP_DEPTH, HINGE_FIXING,
                             plate=((line, -HINGE_PLATE_SPREAD / 2), (line, HINGE_PLATE_SPREAD / 2)))
    fallback = HINGE_CUP_DISTANCE.get(cabinet.hinge_angle, HINGE_CUP_DISTANCE[110])
    setting = hinge_setting(system, cabinet.door_overlay, cabinet.overlay, cabinet.hinge_angle, fallback)
    back = cabinet.front_recess + (system.inset_back if cabinet.inset else 0.0)
    plate = tuple((y + back, dz) for y, dz in system.plate_holes)
    return HingeGeometry(system.cup_diameter / 2 + setting.boring, system.cup_diameter, system.cup_depth,
                         system.fixing, system.fixing_hole, plate, system.plate_hole, setting)


def framed_hinge_minimum(angle: int, cabinet: Cabinet | None = None) -> float:
    """Narrowest stile of a framed door that holds the hinge cup with MIN_WALL of wood beyond it (below it a framed
    door is refused; files from before the quality round keep opening)."""
    if cabinet is not None and cabinet.hinge_system is not None:
        geometry = hinge_geometry(cabinet)
        return geometry.edge + geometry.cup / 2 + MIN_WALL
    return hinge_edge(angle) + HINGE_CUP / 2 + MIN_WALL


def framed_cup_minimum(angle: int, cabinet: Cabinet | None = None) -> float:
    """Narrowest stile whose hinge cup (and the cup's dowels or screws) keeps MIN_WALL of wood to the panel groove.

    The groove runs FRAME_GROOVE deep into the stile's inner edge in the middle of its thickness, and the 13 mm deep
    cup reaches that depth: the cup must stop MIN_WALL short of the groove bottom (110°: 22.5 + 17.5 + 3 + 10 = 53 mm).
    A narrower stile is drilled but reported (``cup_stile``): the boring head would open the groove and cut the panel."""
    if cabinet is not None and cabinet.hinge_system is not None:
        geometry = hinge_geometry(cabinet)
        reach = geometry.cup / 2
        if geometry.fixing and geometry.fixing_hole:
            reach = max(reach, geometry.fixing[1] + geometry.fixing_hole[0] / 2)
        return geometry.edge + reach + MIN_WALL + FRAME_GROOVE
    return hinge_edge(angle) + HINGE_CUP / 2 + MIN_WALL + FRAME_GROOVE


def hinge_count(door_height: float) -> int:
    """Common manufacturer guidance for 18 mm fronts of normal weight."""
    if door_height <= 900:
        return 2
    if door_height <= 1600:
        return 3
    if door_height <= 2000:
        return 4
    return 5


HINGE_MIN_PITCH = 250.0         # mm: hinges closer together than this along a door do nothing but cost
HINGE_EXTRA = 2                 # a door may take this many hinges more than its height asks for (a heavy front)


def max_hinges(length: float) -> int:
    """The most hinges a door of this length along its hinge edge sensibly takes: two more than its height asks for
    (``hinge_count``), at most one every ``HINGE_MIN_PITCH`` between the end cups — never fewer than two."""
    by_pitch = int(max(length - 2 * HINGE_END, 0.0) // HINGE_MIN_PITCH) + 1
    return max(2, min(hinge_count(length) + HINGE_EXTRA, by_pitch))


def hinge_positions(door_height: float, staggered: bool = False, count: int | None = None,
                    end: float = HINGE_END) -> list[float]:
    """Cup centre heights measured from the door bottom edge; staggered ones move towards the middle.

    The two cups of a short door keep HINGE_CUP_GAP between them (they move towards the door ends, never
    closer than HINGE_MIN_END), and a staggered pair moves only as far as that gap allows (outwards when it
    cannot move in). ``count``: the number of hinges a production rule or the door's own setting asks for (None: by
    the door height). ``end``: the first and last cup from the door ends (the cabinet's ``hinge_end``, November
    2026); on a door too short for it the cups keep HINGE_CUP_GAP between them."""
    count = count or hinge_count(door_height)
    end = float(end)
    if count == 2 and door_height - 2 * end < HINGE_CUP_GAP:
        end = max(HINGE_MIN_END, (door_height - HINGE_CUP_GAP) / 2)
    elif count > 2 and end > HINGE_END:       # a longer distance asked for: the cups keep HINGE_CUP_GAP between them
        end = max(HINGE_END, min(end, (door_height - HINGE_CUP_GAP * (count - 1)) / 2))
    span = door_height - 2 * end
    positions = [round(end + i * span / (count - 1), 1) for i in range(count)]
    if staggered:
        shift = HINGE_STAGGER
        if count == 2:
            # Plate holes of the two doors (±16 mm around each cup) must stay `reach` apart: the shift avoids
            # 0 and the plate spread.
            reach = HINGE_PLATE_HOLE[0] + 2
            shift = min(shift, (span - HINGE_CUP_GAP) / 2)
            if shift < HINGE_PLATE_SPREAD + reach:
                shift = min(shift, HINGE_PLATE_SPREAD - reach)
            if shift < reach:
                shift = -min(reach, end - HINGE_MIN_END)
        positions = [round(z + shift if z <= door_height / 2 else z - shift, 1) for z in positions]
    return positions


def _rule_plated(cabinet: Cabinet) -> set[tuple[str, str]]:
    """(partition, face) pairs that carry hinge plates by the rule when every bay has its doors.

    A door hinged on the right-hand face of a partition staggers its hinges when the bay on the left would hinge
    a door on the other face, also when that bay has no doors (drawers down to the floor): the doors of one bay
    never move their hinges because another bay changed."""
    if not cabinet.door_count or not cabinet.partition_count or cabinet.is_corner or cabinet.sliding:
        return set()
    plated = set()
    for bay in range(cabinet.bay_count - 1):
        k = cabinet.door_count - 1               # the rightmost door of the bay meets the partition
        if cabinet._rule_hinge_side(bay, k) == "right":
            plated.add((f"partition_{bay + 1}", "X-"))
    return plated


def _hinges(b: _Builder) -> None:
    cabinet, parts = b.cabinet, b.parts
    leaves = [leaf for leaf in cabinet.door_leaves() if not leaf.bifold and not leaf.track]
    geometry = hinge_geometry(cabinet)
    edge, cup_depth = geometry.edge, geometry.cup_depth
    line = system_line(cabinet)
    hosts = {leaf.role: cabinet.hinge_upright(leaf) for leaf in leaves}
    plated: set[tuple[str, str]] = set()
    rule_plated = _rule_plated(cabinet)
    # Stage 4: doors over spaces on the two faces of one upright may be of other heights: a door on its right-hand face
    # staggers its hinges only where its plates would meet those of a door on the other face.
    faced: dict[tuple[str, str], list[float]] = {}
    for leaf in leaves:
        if leaf.space and not leaf.flap and hosts[leaf.role].startswith(("partition_", "upright_")):
            faced.setdefault((hosts[leaf.role], "X+" if leaf.hinge_side == "left" else "X-"), []).extend(
                leaf.position[2] + z for z in hinge_positions(leaf.size[2], False, cabinet.hinges_for(leaf.role),
                                                              cabinet.hinge_end))
    if leaves:
        _hinge_system_issues(b, geometry)
    for leaf in leaves:
        own = hinge_cabinet(cabinet, leaf.role)          # October 2026: a door's own hinge
        geometry = hinge_geometry(own)
        edge, cup_depth = geometry.edge, geometry.cup_depth
        if leaf.flap:
            _flap_hinges(b, leaf, geometry, line)
            continue
        width, ft, height = leaf.size
        name = leaf.title
        side_name = leaf.hinge_side
        host = parts[leaf.stile(side_name)]
        if ft < cup_depth + MIN_WALL:
            b.issue("door_thin", tr("{part} {thickness} mm; a Ø35 hinge cup needs a door of at least {minimum} mm.",
                                    part=name, thickness=f"{ft:g}",
                                    minimum=f"{cup_depth + MIN_WALL:g}"), host.role)
        if height < 2 * HINGE_MIN_END + HINGE_CUP_GAP:
            b.issue("door_short", tr("{part} {height} mm; too short for two hinges.", part=name,
                                     height=f"{height:g}"), host.role)
        if leaf.framed and framed_cup_minimum(own.hinge_angle, own) > cabinet.frame_of(leaf) + 1e-9:
            b.issue("cup_stile", tr("{part}: the Ø35 hinge cup does not fit a {frame} mm stile; use a frame of at "
                                    "least {minimum} mm.", part=name, frame=f"{cabinet.frame_of(leaf):g}",
                                    minimum=f"{framed_cup_minimum(own.hinge_angle, own):g}"), host.role)
        x = leaf.position[0] + (edge if side_name == "left" else width - edge)
        upright = hosts[leaf.role]
        inner = "X+" if side_name == "left" else "X-"
        # The second door hinged on a partition (from its other face) staggers its hinges.
        other_face = (upright, f"X{OPPOSITE[inner[1]]}")
        staggered = bool(upright) and inner == "X+" and (other_face in plated or other_face in rule_plated)
        wanted = cabinet.hinges_for(leaf.role)              # the door's own setting or a production rule
        if wanted and wanted > max_hinges(height):
            b.issue("door_hinges", tr("{part} {height} mm takes at most {most} hinges; it gets {most}, not {count}.",
                                      part=name, height=f"{height:g}", most=max_hinges(height), count=wanted),
                    host.role)
            wanted = max_hinges(height)
        if wanted and (height - 2 * HINGE_MIN_END) / (wanted - 1) < HINGE_CUP_GAP - 1e-9:
            b.issue("door_hinges", tr("{part} {height} mm is too short for {count} hinges.", part=name,
                                      height=f"{height:g}", count=wanted), host.role)
            wanted = None
        # November 2026: on a side bent at its top or bottom the plates stay on its straight part
        end = max(own.hinge_end, cabinet.bent_hinge_end(leaf, parts) if cabinet.bends else 0.0)
        if leaf.space and upright and inner == "X+":
            mine = [leaf.position[2] + z for z in hinge_positions(height, False, wanted, end)]
            reach = HINGE_PLATE_SPREAD + HINGE_PLATE_HOLE[0] + 2
            staggered = any(abs(a - b) < reach for a in mine for b in faced.get(other_face, ()))
        positions = hinge_positions(height, staggered, wanted, end)
        if upright:
            plated.add((upright, inner))
            positions = _clear_of_boards(b, leaf, parts[upright], inner, line, positions)
        for number, z in enumerate(positions, 1):
            joint = f"{leaf.role}-hinge-{number}"
            cup = [x, host.position[1] + host.size[1], leaf.position[2] + z]
            b.face_hole(host, "Y+", cup, "hinge_cup", geometry.cup, _blind(cup_depth, host.size[1]), joint)
            if geometry.fixing:
                # Stage F: the cup's dowels, or the pilots of its screws (November 2026), away from the hinge edge.
                spacing, offset = geometry.fixing
                purpose, (diameter, depth) = _cup_fixing(geometry)
                fx = x + (offset if side_name == "left" else -offset)
                for dz in (-spacing / 2, spacing / 2):
                    b.face_hole(host, "Y+", [fx, cup[1], cup[2] + dz], purpose, diameter,
                                _blind(depth, host.size[1]), joint)
            _count_hinge(b, leaf)
            if not upright:
                continue
            side = parts[upright]
            for y, offset in geometry.plate:
                plate = [0.0, y, leaf.position[2] + z + offset]
                b.face_hole(side, inner, plate, "hinge_plate", geometry.plate_hole[0],
                            _blind(geometry.plate_hole[1], side.size[0]), joint)
        if not upright:
            b.issue("hinge_mount", tr("{part}: there is no carcass side on the hinge side; a middle upright is "
                                      "needed (plates were not drilled).", part=name), host.role)
    _bifold(b)


def _cup_fixing(geometry: HingeGeometry) -> tuple[str, tuple]:
    """(purpose, (Ø, depth)) of the holes for a hinge cup's two dowels, or for its two screws (pilots)."""
    if geometry.fixing_hole:
        return "hinge_fixing", geometry.fixing_hole
    return "hinge_screw_pilot", HINGE_SCREW_PILOT


def _flap_hinges(b: _Builder, leaf: DoorLeaf, geometry: HingeGeometry, line: float) -> None:
    """A door hinged at its top or bottom edge (a flap): the cups along that edge, the plates on the fixed board
    behind it (its underside above the door, its top face below it), the hinges spread along the door's width."""
    cabinet, parts = b.cabinet, b.parts
    width, ft, height = leaf.size
    side = leaf.hinge_side
    host = parts[leaf.stile(side)]
    name = leaf.title
    if ft < geometry.cup_depth + MIN_WALL:
        b.issue("door_thin", tr("{part} {thickness} mm; a Ø35 hinge cup needs a door of at least {minimum} mm.",
                                part=name, thickness=f"{ft:g}", minimum=f"{geometry.cup_depth + MIN_WALL:g}"),
                host.role)
    if width < 2 * HINGE_MIN_END + HINGE_CUP_GAP:
        b.issue("door_short", tr("{part} {height} mm; too short for two hinges.", part=name, height=f"{width:g}"),
                host.role)
    if leaf.framed and framed_cup_minimum(cabinet.hinge_angle, cabinet) > cabinet.frame_of(leaf) + 1e-9:
        b.issue("cup_stile", tr("{part}: the Ø35 hinge cup does not fit a {frame} mm stile; use a frame of at "
                                "least {minimum} mm.", part=name, frame=f"{cabinet.frame_of(leaf):g}",
                                minimum=f"{framed_cup_minimum(cabinet.hinge_angle, cabinet):g}"), host.role)
    wanted = cabinet.hinges_for(leaf.role)
    if wanted and wanted > max_hinges(width):
        b.issue("door_hinges", tr("{part} {height} mm takes at most {most} hinges; it gets {most}, not {count}.",
                                  part=name, height=f"{width:g}", most=max_hinges(width), count=wanted), host.role)
        wanted = max_hinges(width)
    if wanted and (width - 2 * HINGE_MIN_END) / (wanted - 1) < HINGE_CUP_GAP - 1e-9:
        b.issue("door_hinges", tr("{part} {height} mm is too short for {count} hinges.", part=name,
                                  height=f"{width:g}", count=wanted), host.role)
        wanted = None
    board_role = cabinet.hinge_upright(leaf)
    z = leaf.position[2] + (height - geometry.edge if side == "top" else geometry.edge)
    face = "Z-" if side == "top" else "Z+"
    for number, along in enumerate(hinge_positions(width, False, wanted, cabinet.hinge_end), 1):
        joint = f"{leaf.role}-hinge-{number}"
        x = leaf.position[0] + along
        cup = [x, host.position[1] + host.size[1], z]
        b.face_hole(host, "Y+", cup, "hinge_cup", geometry.cup, _blind(geometry.cup_depth, host.size[1]), joint)
        if geometry.fixing:
            spacing, offset = geometry.fixing
            purpose, (diameter, depth) = _cup_fixing(geometry)
            fz = z + (-offset if side == "top" else offset)
            for dx in (-spacing / 2, spacing / 2):
                b.face_hole(host, "Y+", [x + dx, cup[1], fz], purpose, diameter, _blind(depth, host.size[1]), joint)
        _count_hinge(b, leaf)
        if not board_role:
            continue
        board = parts[board_role]
        for y, offset in geometry.plate:
            b.face_hole(board, face, [x + offset, y, 0.0], "hinge_plate", geometry.plate_hole[0],
                        _blind(geometry.plate_hole[1], board.size[2]), joint)
    if not board_role:
        b.issue("hinge_mount", tr("{part}: there is no fixed board along the hinge edge (plates were not drilled).",
                                  part=name), host.role)


OWN_HINGE = "hinge_own|"          # a plan count of the hinges of doors with their own hinge: |arm|angle|system key


def hinge_cabinet(cabinet: Cabinet, role: str) -> Cabinet:
    """The cabinet as one door's hinge sees it: its own opening angle and hinge system (October 2026); the cabinet
    itself when the door has none or they do not go together (``door_hinge_problems`` says why)."""
    return _hinge_cabinet(cabinet, role)


@lru_cache(maxsize=1024)
def _hinge_cabinet(cabinet: Cabinet, role: str) -> Cabinet:
    own = cabinet.overrides_by_role().get(role, {}) if cabinet.overrides else {}
    if "hinge_angle" not in own and "hinge_system" not in own:
        return cabinet
    try:
        angle, system = cabinet.door_hinge(role)
        return replace(cabinet, hinge_angle=angle, hinge_system=system)
    except ValueError:
        return cabinet


def door_hinge_problems(cabinet: Cabinet) -> dict[tuple[str, str], str]:
    """A door's own hinge that cannot be: an unknown system, or an angle the system does not have."""
    found = {}
    for role, own in (cabinet.overrides_by_role().items() if cabinet.overrides else ()):
        keys = [key for key in ("hinge_angle", "hinge_system") if key in own]
        if not keys:
            continue
        try:
            angle, system = cabinet.door_hinge(role)
            replace(cabinet, hinge_angle=angle, hinge_system=system)
        except ValueError as exc:
            for key in keys:
                found[(role, key)] = str(exc)
    return found


def _count_hinge(b: _Builder, leaf: DoorLeaf) -> None:
    """One hinge drilled: by its arm, or by arm, angle and system for a door with its own hinge."""
    cabinet = b.cabinet
    own = hinge_cabinet(cabinet, leaf.role)
    arm = cabinet.hinge_arm(leaf)
    b.plan.counts["hinge"] += 1
    if own is cabinet:
        b.plan.counts[f"hinge_{arm}"] += 1
    else:
        key = own.hinge_system.key if own.hinge_system is not None else "generic"
        b.plan.counts[f"{OWN_HINGE}{arm}|{own.hinge_angle}|{key}"] += 1


def _hinge_system_issues(b: _Builder, geometry: HingeGeometry) -> None:
    """Stage F: what the chosen hinge system cannot do for these doors (reported, the doors are still drilled)."""
    cabinet = b.cabinet
    system = cabinet.hinge_system
    if system is None:
        return
    if geometry.setting is not None and geometry.setting.problem:
        b.issue("hinge_overlay", geometry.setting.problem)
    if system.door_thickness:
        low, high = system.door_thickness
        if not low - 1e-9 <= cabinet.front_thickness <= high + 1e-9:
            b.issue("hinge_door", tr("{hinge} hinges take doors of {low}–{high} mm; the doors are {thickness} mm.",
                                     hinge=system.title, low=f"{low:g}", high=f"{high:g}",
                                     thickness=f"{cabinet.front_thickness:g}"))
    if system.article(cabinet.door_overlay, cabinet.hinge_angle, cabinet.handle_type == "push") is None:
        b.issue("hinge_article", tr("{hinge}: the library has no article number for this front fit and angle; ask "
                                    "the supplier.", hinge=system.title))


def _hinge_boards(b: _Builder, upright: CabinetPart, inner: str, line: float) -> list[CabinetPart]:
    """Boards (fixed or shelves in their default places) standing against the hinge face of an upright anywhere
    between the carcass front and the plate line: the hinge arm runs from the door to the plate, so a rail standing
    on edge at the front (under a sink) is in its way as much as a board reaching the plate line."""
    plane = upright.position[0] + (upright.size[0] if inner == "X+" else 0.0)
    return _boards_on(b, upright, 0, plane, inner, 0.0, line)


def _clear_of_boards(b: _Builder, leaf: DoorLeaf, upright: CabinetPart, inner: str, line: float,
                     positions: list[float]) -> list[float]:
    """Hinge heights (from the door bottom) moved off the boards on the upright, only where one is in the way."""
    gap = HINGE_BOARD_CLEARANCE
    bottom, height = leaf.position[2], leaf.size[2]
    # Rounded outwards to the 0.1 mm the hinge heights are given in.
    blocked = [(math.floor((p.position[2] - gap) * 10) / 10, math.ceil((p.position[2] + p.size[2] + gap) * 10) / 10)
               for p in _hinge_boards(b, upright, inner, line)]
    if not blocked or height < 2 * HINGE_END + 20:      # a door too short for two hinges is reported as such
        return positions

    # Plate holes of a door hinged on the other face of a partition: ours must not meet them inside it.
    opposite = f"X{OPPOSITE[inner[1]]}"
    plates = [upright.position[2] + h.origin[2] for h in b.plan.holes
              if h.role == upright.role and h.face == opposite and h.purpose == "hinge_plate"]
    reach = HINGE_PLATE_HOLE[0] + 2

    def blocked_at(z: float) -> bool:
        return any(lo + 1e-6 < bottom + z < hi - 1e-6 for lo, hi in blocked)

    def free(z: float, others: list[float]) -> bool:
        return (HINGE_MIN_END - 1e-6 <= z <= height - HINGE_MIN_END + 1e-6 and not blocked_at(z)
                and all(abs(z - other) >= HINGE_MIN_SPACING - 1e-6 for other in others)
                and all(abs(bottom + z + offset - plate) >= reach
                        for offset in (-HINGE_PLATE_SPREAD / 2, HINGE_PLATE_SPREAD / 2) for plate in plates))

    result = list(positions)
    for index, z in enumerate(positions):
        if not blocked_at(z):
            continue
        # The hinges that stay (or have moved already) keep their spacing; the next blocked one moves itself.
        others = [other for k, other in enumerate(result) if k != index and not blocked_at(other)]
        edges = [round(edge - bottom, 1) for lo, hi in blocked for edge in (lo, hi)]
        steps = [round(edge + sign * SYSTEM_PITCH / 4 * k, 1) for edge in edges for k in range(1, 9)
                 for sign in ((-1,) if edge + bottom in (lo for lo, _ in blocked) else (1,))]
        options = sorted((v for v in edges + steps if free(v, others)), key=lambda v: (abs(v - z), v))
        if options:
            result[index] = options[0]
    return sorted(result)


def _hinge_board_issues(b: _Builder) -> None:
    """A hinge left at the height of a board on its upright: the board would have to be notched."""
    cabinet, parts = b.cabinet, b.parts
    line = system_line(cabinet)
    for leaf in cabinet.door_leaves():
        if leaf.track:
            continue
        upright = cabinet.hinge_upright(leaf)
        if leaf.bifold or leaf.flap or not upright or leaf.size[2] < 2 * HINGE_END + 20:
            continue
        inner = "X+" if leaf.hinge_side == "left" else "X-"
        door = parts[leaf.stile(leaf.hinge_side)]
        boards = _hinge_boards(b, parts[upright], inner, line)
        for hole in b.plan.holes:
            if hole.purpose != "hinge_cup" or not hole.joint.startswith(f"{leaf.role}-hinge-"):
                continue
            z = door.position[2] + hole.origin[2]
            for board in boards:
                low = board.position[2] - HINGE_BOARD_CLEARANCE
                high = board.position[2] + board.size[2] + HINGE_BOARD_CLEARANCE
                if low + 1e-6 < z < high - 1e-6:
                    b.issue("hinge_board", tr("{part}: a hinge is at the height of {board}; move the board or "
                                              "notch it for the hinge.", part=leaf.title,
                                              board=board.display_name), board.role)


@dataclass(frozen=True)
class HingeFix:
    """A change that takes every hinge off the shelves (November 2026): ``key`` is the cabinet setting, ``value`` its
    new value; ``title`` says it in words."""
    key: str                # "shelf_count" | "hinge_end"
    value: float
    title: str


def hinge_clash_text(cabinet: Cabinet, clashes: list[DrillIssue]) -> str:
    """The warning of the form: which boards meet a hinge, and what to check."""
    names = {p.role: p.display_name for p in cabinet.parts()}
    boards = ", ".join(dict.fromkeys(names.get(issue.role, issue.role) for issue in clashes))
    return tr("The current settings make the hinges meet the shelves ({boards}). Check the number of shelves or the "
              "hinges' distance from the door ends.", boards=boards)


def bifold_face(cabinet: Cabinet) -> tuple[str, str]:
    """(inner, outer) face of the second door of an L corner, which stands across the X axis."""
    return ("X+", "X-") if cabinet.corner_side == "right" else ("X-", "X+")


def _bifold(b: _Builder) -> None:
    """L corner: the second door hangs on the first one with bi-fold hinges (cups at its corner edge)."""
    cabinet = b.cabinet
    leaf = next((l for l in cabinet.door_leaves() if l.bifold), None)
    if leaf is None:
        return
    door = b.parts[leaf.role]
    first = b.parts["door_1"]
    inner, _ = bifold_face(cabinet)
    y = door.position[1] + door.size[1] - BIFOLD_EDGE
    x = door.position[0] + (door.size[0] if inner == "X+" else 0.0)
    # The plate goes on the back of door 1, near its corner edge (the edge at door 2).
    plate_x = first.position[0] + first.size[0] - BIFOLD_PLATE_LINE if cabinet.corner_side == "right" else \
        first.position[0] + BIFOLD_PLATE_LINE
    for number, z in enumerate(hinge_positions(door.size[2]), 1):
        joint = f"{leaf.role}-bifold-{number}"
        b.face_hole(door, inner, [x, y, door.position[2] + z], "bifold_cup", HINGE_CUP,
                    _blind(HINGE_CUP_DEPTH, door.size[0]), joint)
        for dz in (-HINGE_FIXING[0] / 2, HINGE_FIXING[0] / 2):     # the cup's screws, away from the corner edge
            b.face_hole(door, inner, [x, y - HINGE_FIXING[1], door.position[2] + z + dz], "hinge_screw_pilot",
                        HINGE_SCREW_PILOT[0], _blind(HINGE_SCREW_PILOT[1], door.size[0]), joint)
        for offset in (-HINGE_PLATE_SPREAD / 2, HINGE_PLATE_SPREAD / 2):
            b.face_hole(first, "Y+", [plate_x, 0.0, door.position[2] + z + offset], "bifold_plate",
                        BIFOLD_PILOT[0], _blind(BIFOLD_PILOT[1], first.size[1]), joint)
        b.plan.counts["bifold_hinge"] += 1
