"""Drilling model, carcass joints (Minifix, dowels, confirmat, pocket screws, angles, Cabineo), joints of
frames and bent boards."""
from dataclasses import dataclass
import math
from typing import Any

from mobilya.i18n import tr
from ..cabinet import Cabinet, CabinetPart, FRAME_GROOVE, TOP_RAIL_ROLES
from .. import interior_tree
from ..cabinet import ANGLE_TYPES, CABINEO_NAMES, CABINEO_TYPES, DOWEL_SIZES, MINIFIX_SIZES
from ..connectors import OWN
from ..cabinet import NO_CONNECTOR
from .common import (
    ANGLE_PILOT, AXIS_INDEX, _blind, _Builder, CABINEO_AXIS, CABINEO_DEPTH, CABINEO_FIRST, CABINEO_INSERTS,
    CABINEO_MIN_BOARD, CABINEO_PITCH, CABINEO_POCKET, CONFIRMAT_HEAD, CONFIRMAT_LENGTH, CONFIRMAT_PILOT,
    CONFIRMAT_THROUGH, DOWEL, DOWEL_FACE_DEPTH, DOWEL_LENGTH, EDGE_DOWEL_DEPTH, Hole, JOINT_END_OFFSET, MIN_WALL,
    MINIFIX_BOLT, MINIFIX_EDGE_HOLE, MINIFIX_HOUSING, NICHE_BOARDS, OPPOSITE, POCKET, POCKET_ANGLE, _round, _round_mm,
    SYSTEM_PITCH, _thickness,
)


JOINT_SPACINGS = {"minifix": 600, "confirmat": 250, "dowel": 150, "pocket": 200, "angle": 400, "cabineo": 300}


def joint_positions(kind: str, length: float, end: float = JOINT_END_OFFSET, spacing: float = 0.0,
                    minimum: int = 0) -> list[float]:
    """Connector positions along a joint of the given length (stage BP3: a workshop rule may give its own distance
    from the ends and largest spacing; the defaults are the cabinets'). ``minimum``: at least this many connectors
    (a production rule: a centre one on a long joint), spread the same way; a joint too short for two keeps one."""
    if kind == NO_CONNECTOR:          # November 2026: no connectors, nothing along the joint
        return []
    e = end
    if length < 2 * e + SYSTEM_PITCH:
        if kind == "dowel" and length >= 64:
            return [_round(length / 2 - 16), _round(length / 2 + 16)]
        return [_round(length / 2)]
    spacing = spacing or JOINT_SPACINGS[kind]
    count = max(2, math.ceil((length - 2 * e) / spacing) + 1, int(minimum or 0))
    return [_round(e + i * (length - 2 * e) / (count - 1)) for i in range(count)]


# --- carcass joints -----------------------------------------------------------------
@dataclass(frozen=True)
class _End:
    """One end of a rail and the board it is jointed to."""
    axis: str            # the axis along which the rail ends
    sign: str            # "-": the end at the low coordinate, "+": the high one
    host: str            # role of the board the end meets
    face: str            # face of the host the end meets
    shift: float = 0.0   # joints moved along the joint line (rails meeting a partition from its right)


def _between(cabinet: Cabinet, rail: CabinetPart) -> list[_End]:
    """A horizontal rail between the two uprights of its bay (the carcass sides for full-width rails)."""
    left, right = cabinet.bay_uprights(rail.bay) if rail.bay >= 0 else ("left", "right")
    # Rails on both faces of a partition sit at the same heights; the right-hand ones move half a
    # pitch back so their bolt and dowel holes never meet inside the partition.
    shift = SYSTEM_PITCH / 2 if left.startswith("partition_") else 0.0
    return [_End("X", "-", left, "X+", shift), _End("X", "+", right, "X-")]


def _rails(cabinet: Cabinet, parts: dict[str, CabinetPart]) -> list[tuple[CabinetPart, str, list[_End]]]:
    """(rail part, housing face sign, jointed ends) for every butt joint of the carcass."""
    if cabinet.corner_type == "l_shape":
        return _l_rails(cabinet, parts)
    if cabinet.is_gap:              # an appliance slot has no carcass to joint
        return []
    over, under = cabinet.top_over_sides, cabinet.bottom_under_sides
    rails = [(parts[role], sign) for role, sign in (("bottom", "+"), ("top", "-")) if role in parts
             and not (role == "top" and all(over)) and not (role == "bottom" and all(under))]
    # Under a sink or hob: the rails replacing the top, housings on the underside or on the inner face.
    for role in TOP_RAIL_ROLES:
        if role in parts:
            flat = parts[role].thickness_axis == "Z"
            rails.append((parts[role], "-" if flat or role == "top_rail_back" else "+"))
    rails += [(p, "+") for p in parts.values() if p.role.startswith("divider")]
    rails += [(p, "-") for p in parts.values() if p.group == "shelf" and cabinet.shelf_fixed(p.role)
              and not interior_tree.is_board(p.role)]       # an intermediate shelf: between its own boards (below)
    if "plinth" in parts and cabinet.has_plinth:        # a clip-on plinth (on legs) has no joints
        rails.append((parts["plinth"], "+"))
    if "plinth_back" in parts and cabinet.has_plinth:   # its hidden face is towards the front
        rails.append((parts["plinth_back"], "-"))
    # Back rails of an open cabinet: housings on the face against the wall; a table's or a bed's front rail: on its
    # inner face.
    rails += [(p, "+") for p in parts.values() if p.role.startswith("back_rail") or p.role == "front_rail"]
    # Stage K: the fixed boards round an appliance niche, housings on their undersides.
    rails += [(p, "-") for p in parts.values() if p.role in NICHE_BOARDS]
    result = [(rail, sign, _between(cabinet, rail)) for rail, sign in rails]
    # November 2026: a top over one side only (a bottom under one side) is jointed only into the other side.
    for k, (rail, sign, ends) in enumerate(result):
        lying = over if rail.role == "top" else under if rail.role == "bottom" else None
        if lying is not None and any(lying):
            result[k] = (rail, sign, [e for e in ends if not lying[e.host == "right"]])
    for k in range(1, cabinet.partition_count + 1):
        result.append((parts[f"partition_{k}"], "+",
                       [_End("Z", "-", "bottom", "Z+"), _End("Z", "+", "top", "Z-")]))
    result += _split_rails(cabinet, parts)
    # A top over the sides: the sides end on its underside; a bottom under them (November 2026): they stand on its top
    # face. The housings on their inner faces.
    for index, (side, sign) in enumerate((("left", "+"), ("right", "-"))):
        side_ends = ([_End("Z", "-", "bottom", "Z+")] if under[index] else []) + \
            ([_End("Z", "+", "top", "Z-")] if over[index] else [])
        if side_ends:
            result.append((parts[side], sign, side_ends))
    if "headboard" in parts:
        # November 2026: a bed's sides and bottom end on the headboard's front face.
        head = [_End("Y", "+", "headboard", "Y-")]
        result += [(parts["left"], "+", head), (parts["right"], "-", head)]
        if "bottom" in parts:
            result.append((parts["bottom"], "+", head))
    return result


def _facing(parts: dict[str, CabinetPart], axis: str, at: float, high: bool, point: list[float]) -> CabinetPart | None:
    """The board lying across ``axis`` (its thickness along it) whose high (or low) face is at ``at`` and that covers
    ``point`` in its other two directions: what an intermediate board meets, as built (the bottom, a fixed middle
    panel, a moved shelf, a side, a partition, another intermediate board …)."""
    i = AXIS_INDEX[axis]
    for part in parts.values():
        if part.thickness_axis != axis or part.bought:
            continue
        if abs(part.position[i] + (part.size[i] if high else 0.0) - at) > 0.5:
            continue
        if all(part.position[j] - 0.5 <= point[j] <= part.position[j] + part.size[j] + 0.5 for j in range(3) if j != i):
            return part
    return None


def _split_rails(cabinet: Cabinet, parts: dict[str, CabinetPart]) -> list[tuple[CabinetPart, str, list[_End]]]:
    """November 2026: the intermediate boards of the split gaps (interior_tree): an upright jointed to the boards under
    and over it (housings on its X+ face, like a partition), a fixed intermediate shelf to the boards beside it. Like
    the rails on a partition's right face, the joints coming to a board from its other face move half a pitch: an
    upright under a shelf another one stands on, a shelf meeting a board that is not the left side."""
    if not cabinet.splits:
        return []
    boxes = cabinet.space_boxes()
    uprights = [p for p in parts.values() if (interior_tree.board_of(p.role) or ("",))[0] == "x"]
    result = []
    for part in parts.values():
        board = interior_tree.board_of(part.role)
        if board is None:
            continue
        axis, space, _ = board
        if axis == "x":
            centre = [part.position[0] + part.size[0] / 2, part.position[1] + part.size[1] / 2, 0.0]
            top = part.position[2] + part.size[2]
            below = _facing(parts, "Z", part.position[2], True, centre)
            above = _facing(parts, "Z", top, False, centre)
            ends = [_End("Z", "-", below.role, "Z+")] if below is not None else []
            if above is not None:
                stacked = any(other is not part and abs(other.position[0] - part.position[0]) < 1.0
                              and abs(other.position[2] - (above.position[2] + above.size[2])) < 0.5
                              for other in uprights)
                ends.append(_End("Z", "+", above.role, "Z-", SYSTEM_PITCH / 2 if stacked else 0.0))
            result.append((part, "+", ends))
        elif cabinet.shelf_fixed(part.role) and space in boxes:
            x0, x1 = boxes[space][:2]
            centre = [0.0, part.position[1] + part.size[1] / 2, part.position[2] + part.size[2] / 2]
            left, right = _facing(parts, "X", x0, True, centre), _facing(parts, "X", x1, False, centre)
            ends = [_End("X", "-", left.role, "X+", SYSTEM_PITCH / 2 if left.role != "left" else 0.0)] \
                if left is not None else []
            if right is not None:
                ends.append(_End("X", "+", right.role, "X-"))
            result.append((part, "-", ends))
    return result


# The joints a production rule names: what a board is jointed as (domain.production_rules targets them by these).
JOINT_CLASSES = ("carcass", "fixed_shelf", "divider", "partition", "rail", "plinth")


def joint_class(cabinet: Cabinet, rail: CabinetPart) -> str:
    role = rail.role
    if role.startswith("divider"):
        return "divider"
    if role.startswith(("partition_", "upright_")):    # an intermediate upright is jointed like a partition
        return "partition"
    if role.startswith("plinth"):
        return "plinth"
    if role.startswith("back_rail"):
        return "rail"
    if rail.group == "shelf":
        return "fixed_shelf"
    return "carcass"            # bottom, top (and the rails replacing it), the boards round a niche, sides under a top


def joint_lines(cabinet: Cabinet) -> list[tuple[str, str, float]]:
    """(board role, joint class, joint length) of every butt joint of the carcass, as the joint engine drills them
    (one line per jointed board: both its ends have the same length)."""
    parts = {p.role: p for p in cabinet.parts()}
    result = []
    for rail, _, ends in _rails(cabinet, parts):
        if not ends:
            continue
        joint_axis = next(a for a in "XYZ" if a not in (rail.thickness_axis, ends[0].axis))
        result.append((rail.role, joint_class(cabinet, rail), rail.size[AXIS_INDEX[joint_axis]]))
    return result


def _l_rails(cabinet: Cabinet, parts: dict[str, CabinetPart]) -> list[tuple[CabinetPart, str, list[_End]]]:
    """L corner: arm A boards end on the side of arm A, arm B boards on the corner end panel."""
    side = "left" if cabinet.corner_side == "right" else "right"
    a_end = _End("X", "-", side, "X+") if side == "left" else _End("X", "+", side, "X-")
    b_end = _End("Y", "-", "corner_end", "Y+")
    rails = [(parts["bottom"], "+", [a_end]), (parts["bottom_b"], "+", [b_end]),
             (parts["top"], "-", [a_end]), (parts["top_b"], "-", [b_end])]
    for part in parts.values():
        if part.group == "shelf" and cabinet.shelf_fixed(part.role):
            rails.append((part, "-", [b_end] if part.role.endswith("_b") else [a_end]))
    if "plinth" in parts and cabinet.has_plinth:
        # Plinth A meets plinth B, whose hidden face is towards the wall.
        inner = "X-" if side == "left" else "X+"
        plinth_end = _End("X", "+", "plinth_b", inner) if side == "left" else _End("X", "-", "plinth_b", inner)
        rails.append((parts["plinth"], "+", [a_end, plinth_end]))
        rails.append((parts["plinth_b"], "+" if side == "left" else "-", [b_end]))
    return rails


def carcass_joint_positions(cabinet: Cabinet, kind: str, length: float, role: str,
                            minimum: int | None = None) -> list[float]:
    """Connector positions along one carcass joint: by the rule its connector has in the cabinet's hole template
    (October 2026) when there is one, by the cabinets' own rule otherwise; a production rule's least number of
    connectors on top."""
    if kind == NO_CONNECTOR:
        return []
    from ..hole_templates import read
    template = read(cabinet.hole_template)
    own = cabinet.own if kind == OWN else None
    rule_kind = own.kind if own is not None else kind
    rule = template.rule(rule_kind) if template is not None else None
    minimum = cabinet.connectors_for(role) if minimum is None else minimum
    spacing = own.spacing if own is not None else JOINT_SPACINGS[kind]
    if rule is not None:
        found = rule.positions(length, spacing, minimum)
        if found is not None:
            return found
    if own is not None:         # the workshop's connector by Freeniture's rule: its own spacing and distance
        return joint_positions("own", length, own.end, own.spacing, minimum)
    return joint_positions(kind, length, minimum=minimum)


def _carcass_joints(b: _Builder) -> None:
    cabinet, parts = b.cabinet, b.parts
    from ..hole_templates import read
    template = read(cabinet.hole_template)
    cam_rule = template.rule("minifix") if template is not None else None
    flipped = flipped_roles(cabinet)
    dowels = DOWEL_SIZES[cabinet.dowel_size]                    # (Ø, length, face depth)
    cam, cam_a, cam_least = MINIFIX_SIZES[cabinet.minifix_size]
    for rail, housing_sign, ends in _rails(cabinet, parts):
        if rail.role in flipped:        # the cam housings and pocket holes on the other face (October 2026)
            housing_sign = OPPOSITE[housing_sign]
        thickness_axis = rail.thickness_axis
        t_index = AXIS_INDEX[thickness_axis]
        rail_t = rail.size[t_index]
        own_kind = cabinet.connector_of(rail.role)
        if own_kind == NO_CONNECTOR:        # November 2026: "none": no holes, no connectors in its joints
            continue
        for end in ends:
            if cabinet.bends and end.host not in parts:     # November 2026: a board a bend replaced
                continue
            host = parts[end.host]
            kind = own_kind
            if kind == "confirmat" and end.host.startswith(("partition_", "upright_")) and end.axis == "X":
                # The screw head would sit under the board on the other face of the partition.
                kind = "dowel"
                b.issue("confirmat_partition", tr("Confirmat screws cannot be driven through a partition with boards "
                                                  "on both faces; those joints are doweled."), end.host)
            joint_axis = next(a for a in "XYZ" if a not in (thickness_axis, end.axis))
            e_index, j_index = AXIS_INDEX[end.axis], AXIS_INDEX[joint_axis]
            length = rail.size[j_index]
            host_t = _thickness(host)
            outer = f"{end.face[0]}{OPPOSITE[end.face[1]]}"
            end_coord = rail.position[e_index] if end.sign == "-" else rail.position[e_index] + rail.size[e_index]
            inward = 1 if end.sign == "-" else -1
            start = rail.position[j_index]
            if cabinet.bends:               # November 2026: joined along a bent board's straight part only
                if not host.position[e_index] - 0.5 <= end_coord <= host.position[e_index] + host.size[e_index] + 0.5:
                    continue                # the rail stops beside the bend: it does not meet the side
                low = max(start, host.position[j_index])
                length = min(start + length, host.position[j_index] + host.size[j_index]) - low
                start = low
                if length <= 2 * JOINT_END_OFFSET:
                    continue
            for index, p in enumerate(carcass_joint_positions(cabinet, kind, length, rail.role)):
                p = min(p + end.shift, length - MINIFIX_HOUSING) if end.shift else p
                joint = f"{rail.role}-{end.host}-{index + 1}"
                point = list(rail.position)
                point[e_index] = end_coord
                point[j_index] = start + p
                point[t_index] = rail.position[t_index] + rail_t / 2
                edge_face = f"{end.axis}{end.sign}"
                if kind == "minifix":
                    housing_face = f"{thickness_axis}{housing_sign}"
                    housing = list(point)
                    housing[e_index] = end_coord + inward * cam_a
                    b.face_hole(rail, housing_face, housing, "cam_housing", cam,
                                _blind(rail_t / 2 + 4.5, rail_t), joint)
                    b.face_hole(rail, edge_face, point, "cam_channel", MINIFIX_EDGE_HOLE, cam_a, joint)
                    b.face_hole(host, end.face, point, "cam_bolt", MINIFIX_BOLT[0], _blind(MINIFIX_BOLT[1], host_t),
                                joint)
                    b.plan.counts["minifix"] += 1
                    if length >= 2 * JOINT_END_OFFSET + SYSTEM_PITCH and (cam_rule is None or cam_rule.dowels):
                        dowel = list(point)
                        dowel[j_index] += SYSTEM_PITCH if p < length / 2 else -SYSTEM_PITCH
                        _dowel(b, rail, host, edge_face, end.face, dowel, f"{joint}d", host_t, dowels)
                elif kind == "dowel":
                    _dowel(b, rail, host, edge_face, end.face, point, joint, host_t, dowels)
                elif kind == OWN:
                    _own_connector(b, cabinet.own, rail, host, end, point, joint, housing_sign,
                                   1.0 if p < length / 2 else -1.0)
                elif kind == "angle":
                    # A two-part angle connector in the inside corner (on the face a cam housing would take): two
                    # screws into each board, where the maker's drawing puts them (cabinet.ANGLE_TYPES); the bolt
                    # joining the halves needs no hole.
                    rail_spacing, rail_from, host_spacing, host_from, _ = ANGLE_TYPES[cabinet.angle_type]
                    corner = housing_sign
                    if rail.role not in flipped and not _angle_fits(rail, host, t_index, corner, host_from):
                        corner = OPPOSITE[corner]           # the other inside corner (the host ends there)
                    surface = rail.position[t_index] + (rail_t if corner == "+" else 0.0)
                    for along in (-rail_spacing / 2, rail_spacing / 2):
                        on_rail = list(point)
                        on_rail[e_index] = end_coord + inward * rail_from
                        on_rail[j_index] += along
                        b.face_hole(rail, f"{thickness_axis}{corner}", on_rail, "angle_pilot", ANGLE_PILOT[0],
                                    _blind(ANGLE_PILOT[1], rail_t), joint)
                    for along in (-host_spacing / 2, host_spacing / 2):
                        on_host = list(point)
                        on_host[t_index] = surface + (host_from if corner == "+" else -host_from)
                        on_host[j_index] += along
                        b.face_hole(host, end.face, on_host, "angle_pilot", ANGLE_PILOT[0],
                                    _blind(ANGLE_PILOT[1], host_t), joint)
                    b.plan.counts["angle"] += 1
                    b.plan.counts[f"angle:{cabinet.angle_type}"] += 1
                elif kind == "cabineo":
                    _cabineo(b, rail, host, end, point, joint, f"{thickness_axis}{housing_sign}", end_coord, inward)
                elif kind == "confirmat":
                    b.face_hole(host, outer, point, "confirmat_through", CONFIRMAT_THROUGH, host_t, joint,
                                through=True, counter=CONFIRMAT_HEAD)
                    b.face_hole(rail, edge_face, point, "confirmat_pilot", CONFIRMAT_PILOT,
                                CONFIRMAT_LENGTH - host_t + 2, joint)
                    b.plan.counts["confirmat"] += 1
                else:
                    _pocket(b, rail, thickness_axis, _pocket_face_sign(rail, housing_sign), end.sign, end_coord,
                            point, joint, end.axis)
            if kind == "minifix" and min(rail_t, host_t) < cam_least:
                b.issue("minifix_thin", tr("Minifix {size} needs boards of at least {minimum} mm ({part} {thickness} "
                                           "mm). Choose dowels or confirmat.", size=f"{cam:g}",
                                           minimum=f"{cam_least:g}", part=rail.display_name,
                                           thickness=f"{rail_t:g}"), rail.role)
            if kind == "cabineo":
                _cabineo_checks(b, rail, host)
            if own_kind == OWN:
                for problem in cabinet.own.problems(rail_t, min(_thickness(parts[e.host]) for e in ends)):
                    b.issue("own_connector", tr("{part}: {problem}", part=rail.display_name, problem=problem),
                            rail.role)
            edge_diameter = {"minifix": MINIFIX_EDGE_HOLE, "dowel": dowels[0],
                             "confirmat": CONFIRMAT_PILOT}.get(kind, 0)
            if edge_diameter and rail_t - edge_diameter < 6:
                b.issue("edge_burst", tr("{part} edge is {thickness} mm; too thin for a Ø{diameter} edge hole, the "
                                         "edge may burst.", part=rail.display_name, thickness=f"{rail_t:g}",
                                         diameter=f"{edge_diameter:g}"), rail.role)


def _own_connector(b: _Builder, own: Any, rail: CabinetPart, host: CabinetPart, end: _End, point: list[float],
                   joint: str, housing_sign: str, inward_along: float) -> None:
    """The workshop's connector (domain/connectors.py) at one point of a joint: its holes in the jointed board's face
    (where a cam housing goes) and edge and in the face of the board it meets; a shift along the joint goes towards
    the middle of the joint, an offset from the middle of the board towards its face side."""
    t_index = AXIS_INDEX[rail.thickness_axis]
    e_index = AXIS_INDEX[end.axis]
    j_index = next(AXIS_INDEX[a] for a in "XYZ" if a not in (rail.thickness_axis, end.axis))
    rail_t, host_t = _thickness(rail), _thickness(host)
    inward = 1 if end.sign == "-" else -1
    towards_face = 1 if housing_sign == "+" else -1
    for hole in own.holes:             # one joint: its holes may meet on purpose (a housing and its channel)
        at = list(point)
        at[j_index] += inward_along * hole.shift
        if hole.surface == "face":
            at[e_index] += inward * hole.from_end
            b.face_hole(rail, f"{rail.thickness_axis}{housing_sign}", at, "own_connector", hole.diameter,
                        hole.blind(rail_t), joint, through=hole.through)
        elif hole.surface == "edge":
            at[t_index] += towards_face * hole.off_centre
            b.face_hole(rail, f"{end.axis}{end.sign}", at, "own_connector", hole.diameter, hole.depth, joint)
        else:                           # a through hole from the outside, where its screw goes in
            at[t_index] += towards_face * hole.off_centre
            face = f"{end.face[0]}{OPPOSITE[end.face[1]]}" if hole.through else end.face
            b.face_hole(host, face, at, "own_connector", hole.diameter, hole.blind(host_t), joint,
                        through=hole.through)
    b.plan.counts["own_connector"] += 1


def cabineo_hole(cabinet: Cabinet, host_t: float) -> tuple[float, float, str]:
    """(Ø, depth, the insert or the screw it takes: "insert_12.3" …, "screw_12" …) of a Cabineo's hole in the other
    board's face, for that board's thickness."""
    return cabineo_hole_of(cabinet.cabineo_type, host_t)


def cabineo_hole_of(kind: str, host_t: float) -> tuple[float, float, str]:
    """``cabineo_hole`` for a Cabineo type ("8", "12", "8_m6", "x")."""
    length, diameter, _, _ = CABINEO_TYPES[kind]
    if kind == "8_m6":
        for low, high, insert, depth in CABINEO_INSERTS:
            if host_t <= high + 1e-6 and (host_t >= low - 1e-6 or insert == CABINEO_INSERTS[0][2]):
                return diameter, depth, f"insert_{insert:g}"
        return diameter, CABINEO_INSERTS[-1][3], f"insert_{CABINEO_INSERTS[-1][2]:g}"
    if kind == "x":
        length = 12.0 if host_t >= CABINEO_TYPES["12"][2] - 1e-6 else 8.0
        return diameter, length, f"screw_{length:g}"
    return diameter, length, ""


def _cabineo(b: _Builder, rail: CabinetPart, host: CabinetPart, end: _End, point: list[float], joint: str,
             face: str, end_coord: float, inward: int) -> None:
    """November 2026: one Lamello Cabineo: its pocket in the jointed board's face (where a cam housing goes) at its
    end, its screw's hole in the other board CABINEO_AXIS under that face."""
    t_index, e_index = AXIS_INDEX[rail.thickness_axis], AXIS_INDEX[end.axis]
    rail_t, host_t = _thickness(rail), _thickness(host)
    depth = min(CABINEO_DEPTH, rail_t - 1.0)
    for k in range(3):
        at = list(point)
        at[e_index] = end_coord + inward * (CABINEO_FIRST + k * CABINEO_PITCH)
        b.face_hole(rail, face, at, "cabineo_pocket", CABINEO_POCKET, depth, joint)
    surface = rail.position[t_index] + (rail_t if face[1] == "+" else 0.0)
    at = list(point)
    at[t_index] = surface - CABINEO_AXIS if face[1] == "+" else surface + CABINEO_AXIS
    diameter, hole, part = cabineo_hole(b.cabinet, host_t)
    # The brochure drills the hole as deep as the screw or the insert needs, also in a board only 1 mm thicker.
    b.face_hole(host, end.face, at, "cabineo_screw", diameter, max(0.0, min(hole, host_t - 1.0)), joint)
    b.plan.counts["cabineo"] += 1
    if part:
        b.plan.counts[f"cabineo:{part}"] += 1


def _cabineo_checks(b: _Builder, rail: CabinetPart, host: CabinetPart) -> None:
    """What the brochure asks of the boards: the pocket's board from 12 mm, the other board from the type's least."""
    cabinet = b.cabinet
    name = tr(CABINEO_NAMES[cabinet.cabineo_type])
    if _thickness(rail) < CABINEO_MIN_BOARD - 1e-6:
        b.issue("cabineo_thin", tr("{connector} needs boards of at least {minimum} mm for its pocket ({part} "
                                   "{thickness} mm).", connector=name, minimum=f"{CABINEO_MIN_BOARD:g}",
                                   part=rail.display_name, thickness=f"{_thickness(rail):g}"), rail.role)
    least = CABINEO_TYPES[cabinet.cabineo_type][2]
    if _thickness(host) < least - 1e-6:
        b.issue("cabineo_thin", tr("{connector} needs a board of at least {minimum} mm for its screw ({part} "
                                   "{thickness} mm).", connector=name, minimum=f"{least:g}", part=host.display_name,
                                   thickness=f"{_thickness(host):g}"), host.role)


def _angle_fits(rail: CabinetPart, host: CabinetPart, t_index: int, sign: str, reach: float) -> bool:
    """An angle connector on this face of the board has the other board beside it to take its screws (`reach` from
    the board's face)."""
    surface = rail.position[t_index] + (rail.size[t_index] if sign == "+" else 0.0)
    at = surface + (reach if sign == "+" else -reach)
    margin = ANGLE_PILOT[0]
    return host.position[t_index] + margin <= at <= host.position[t_index] + host.size[t_index] - margin


FACED_PURPOSES = ("cam_housing", "pocket", "angle_pilot", "cabineo_pocket")     # holes a board takes in a large face


def flipped_roles(cabinet: Cabinet) -> set[str]:
    """The boards whose cam lock housings and pocket holes go into their other large face (a part exception)."""
    if not cabinet.overrides:
        return set()
    return {role for role, own in cabinet.overrides_by_role().items() if own.get("flip_holes")}


def _dowel(b: _Builder, rail: CabinetPart, side: CabinetPart, edge_face: str, inner: str, point: list[float],
           joint: str, side_t: float, size: tuple = (DOWEL, DOWEL_LENGTH, DOWEL_FACE_DEPTH)) -> None:
    diameter, length, face = size
    face_depth = _blind(face, side_t)
    b.face_hole(rail, edge_face, point, "dowel_edge", diameter, length - face_depth + 1, joint)
    b.face_hole(side, inner, point, "dowel_face", diameter, face_depth, joint)
    b.plan.counts["dowel"] += 1
    if face_depth < 9:
        b.issue("dowel_shallow", tr("{part} {thickness} mm; the dowel face hole can only be {depth} mm deep (at "
                                    "least 9 mm recommended).", part=side.display_name, thickness=f"{side_t:g}",
                                    depth=f"{face_depth:g}"), side.role)


def _pocket_face_sign(rail: CabinetPart, housing_sign: str) -> str:
    """The face the pocket holes go in: the hidden one. Plinths and back rails show their front, shelves and
    the boards round a niche their top, so their pockets go where a cam housing would (back face, underside);
    the other boards take them on the face opposite the housing (the bottom's underside, the top's top face,
    a fixed middle panel's underside)."""
    hidden_housing = rail.group in ("plinth", "shelf") or rail.role.startswith("back_rail") or \
        rail.role in NICHE_BOARDS or rail.role in ("left", "right")      # sides under a top over them: inner face
    return housing_sign if hidden_housing else OPPOSITE[housing_sign]


def _pocket(b: _Builder, rail: CabinetPart, thickness_axis: str, face_sign: str, end: str, end_coord: float,
            point: list[float], joint: str, end_axis: str = "X") -> None:
    t_index, e_index = AXIS_INDEX[thickness_axis], AXIS_INDEX[end_axis]
    half = rail.size[t_index] / 2
    angle = math.radians(POCKET_ANGLE)
    run = half / math.tan(angle)
    inward = 1 if end == "-" else -1
    entry = list(point)
    entry[e_index] = end_coord + inward * run
    entry[t_index] = rail.position[t_index] + (0.0 if face_sign == "-" else rail.size[t_index])
    local = [entry[i] - rail.position[i] for i in range(3)]
    direction = [0.0, 0.0, 0.0]
    direction[e_index] = -inward * math.cos(angle)
    direction[t_index] = (1 if face_sign == "-" else -1) * math.sin(angle)
    depth = half / math.sin(angle) - 8
    b.plan.holes.append(Hole(rail.role, "pocket", f"{thickness_axis}{face_sign}",
                             tuple(_round_mm(v) for v in local), tuple(round(v, 6) for v in direction),
                             POCKET, round(depth, 2), False, 0.0, 0.0, joint))
    b.plan.counts["pocket"] += 1


def _edge_dowels(b: _Builder) -> None:
    """L corner: the A and B boards of the bottom, top and shelves are glued edge to edge on dowels."""
    cabinet, parts = b.cabinet, b.parts
    if cabinet.corner_type != "l_shape" or cabinet.connector == NO_CONNECTOR:
        return
    pairs = [(role[:-2], role) for role in parts if role.endswith("_b") and role[:-2] in parts
             and parts[role].thickness_axis == "Z"]
    for a_role, b_role in pairs:
        a, bb = parts[a_role], parts[b_role]
        length = bb.size[0]
        for index, p in enumerate(joint_positions("dowel", length)):
            joint = f"{a_role}-{b_role}-{index + 1}"
            point = [bb.position[0] + p, 0.0, bb.position[2] + bb.size[2] / 2]
            b.face_hole(a, "Y-", point, "dowel_edge", DOWEL, EDGE_DOWEL_DEPTH, joint)
            b.face_hole(bb, "Y+", point, "dowel_edge", DOWEL, EDGE_DOWEL_DEPTH, joint)
            b.plan.counts["dowel"] += 1


def _bend_seams(b: _Builder) -> None:
    """November 2026: where the run of a bent board meets another board: the board shortened beside a bent top or
    bottom edge edge to edge on dowels; a run to the far side on the side beyond it (into its face, or the side's top
    edge into the run's inner face). Holes on the run stand where the flat blank has them (past the box)."""
    cabinet, parts = b.cabinet, b.parts
    if not cabinet.bends:
        return
    diameter, length, face_depth = DOWEL_SIZES[cabinet.dowel_size]
    for part in list(parts.values()):
        for bend in part.bends:
            if not bend.meets or bend.join != "dowel" or bend.meets not in parts:
                continue
            other = parts[bend.meets]
            t, a, h = bend.t, bend.a, bend.h
            low = max(part.position[h], other.position[h])
            high = min(part.position[h] + part.size[h], other.position[h] + other.size[h])
            if high - low <= 2 * JOINT_END_OFFSET:
                continue
            corner_t, corner_a = bend.corner(part)
            end_t = corner_t + bend.s1 * (bend.radius + bend.extend)          # the run's end
            box_end = part.position[a] if bend.s2 > 0 else part.position[a] + part.size[a]
            other_face = "XYZ"[t] + ("-" if bend.s1 > 0 else "+")
            facing = other.position[t] if bend.s1 > 0 else other.position[t] + other.size[t]
            edge_to_edge = "XYZ".index(other.thickness_axis) == a
            for index, p in enumerate(joint_positions("dowel", high - low)):
                joint = f"{part.role}-{other.role}-bend-{index + 1}"
                on_run, on_other = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
                on_run[h] = on_other[h] = low + p
                if edge_to_edge or abs(facing - end_t) < 0.5:
                    # the run's end edge: on the flat blank the box's end face (``PartBend.end_face``)
                    on_run[a], on_run[t] = box_end, part.position[t] + part.size[t] / 2
                    on_other[t] = end_t
                    on_other[a] = corner_a + bend.s2 * bend.thickness / 2
                    depth = EDGE_DOWEL_DEPTH if edge_to_edge else _blind(face_depth, _thickness(other))
                    b.face_hole(part, bend.end_face, on_run, "dowel_edge", diameter,
                                EDGE_DOWEL_DEPTH if edge_to_edge else length - depth + 1, joint)
                    b.face_hole(other, other_face, on_other, "dowel_edge" if edge_to_edge else "dowel_face",
                                diameter, depth, joint)
                else:
                    # the side beyond lies under the run: its end edge into the run's inner face
                    middle = other.position[t] + other.size[t] / 2
                    along = bend.kerfs.arc + bend.s1 * (middle - corner_t) - bend.radius
                    on_run[a] = box_end - bend.s2 * along
                    on_run[t] = part.position[t] + part.size[t] if bend.s1 > 0 else part.position[t]
                    on_other[t], on_other[a] = middle, corner_a + bend.s2 * bend.thickness
                    end_face = "XYZ"[a] + ("+" if bend.s2 < 0 else "-")
                    depth = _blind(face_depth, bend.thickness)
                    b.face_hole(part, bend.inner_face, on_run, "dowel_face", diameter, depth, joint)
                    b.face_hole(other, end_face, on_other, "dowel_edge", diameter, length - depth + 1, joint)
                b.plan.counts["dowel"] += 1


def frame_dowel_heights(frame: float) -> list[float]:
    """Dowels in a butt joint of a framed door, from the rail's outer edge: clear of that edge and of the panel
    groove along its inner edge (MIN_WALL of wood to both); two when they fit a dowel apart, else one."""
    low = MIN_WALL + DOWEL / 2
    high = frame - FRAME_GROOVE - MIN_WALL - DOWEL / 2
    if high < low - 1e-9:
        return []
    if high - low < 2 * DOWEL - 1e-9:
        return [round((low + high) / 2, 3)]
    return [round(low + (high - low) / 4, 3), round(high - (high - low) / 4, 3)]


def _frame_dowels(b: _Builder) -> None:
    """Butt-jointed framed doors: every rail end on dowels into the inner edge of its stile (half a dowel each)."""
    cabinet, parts = b.cabinet, b.parts
    for leaf in cabinet.door_leaves():
        if not leaf.framed or cabinet.joint_of(leaf) != "butt" or f"{leaf.role}_rail_b" not in parts:
            continue
        frame = cabinet.frame_of(leaf)
        heights = frame_dowel_heights(frame)
        if not heights:
            b.issue("frame_dowel", tr("{part}: a {frame} mm frame leaves no room for the dowels beside the panel "
                                      "groove.", part=leaf.title, frame=f"{frame:g}"), f"{leaf.role}_rail_b")
            continue
        for rail_name in ("rail_b", "rail_t"):
            rail = parts[f"{leaf.role}_{rail_name}"]
            for end, stile_name, rail_face, stile_face in (("l", "stile_l", "X-", "X+"), ("r", "stile_r", "X+", "X-")):
                stile = parts[f"{leaf.role}_{stile_name}"]
                x = rail.position[0] if end == "l" else rail.position[0] + rail.size[0]
                for index, height in enumerate(heights):
                    z = rail.position[2] + (height if rail_name == "rail_b" else rail.size[2] - height)
                    point = [x, rail.position[1] + rail.size[1] / 2, z]
                    joint = f"{rail.role}-{end}-{index + 1}"
                    b.face_hole(rail, rail_face, point, "dowel_edge", DOWEL, EDGE_DOWEL_DEPTH, joint)
                    b.face_hole(stile, stile_face, point, "dowel_edge", DOWEL, EDGE_DOWEL_DEPTH, joint)
                    b.plan.counts["dowel"] += 1
