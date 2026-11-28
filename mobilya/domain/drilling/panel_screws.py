"""Drilling model, filler and end panel screws, duct holes and the back panel's grooves."""
import math

from mobilya.i18n import tr
from ..cabinet import BACK_GROOVE_WIDTH_PLAY, Cabinet, CabinetPart
from .common import (
    AXIS_INDEX, BACK_PANEL_EDGE, BACK_PANEL_SPACING, _boards_on, _Builder, END_PANEL_EDGE, END_PANEL_SPACING,
    FILLER_PILOT, FILLER_SCREW, FILLER_SCREW_END, FILLER_SCREW_LENGTHS, Groove, MIN_WALL, _round_mm, _spread,
)


# --- fillers, grooves ----------------------------------------------------------------
def _filler_screws(b: _Builder) -> None:
    """Each filler cleat is screwed from inside the cabinet: through the side (or the top) into its end."""
    cabinet, parts = b.cabinet, b.parts
    for side, inner, cleat_face in (("left", "X+", "X+"), ("right", "X-", "X-")):
        cleat = parts.get(f"filler_{side}_cleat")
        if cleat is None:
            continue
        board = parts[side]
        y = cleat.position[1] + cleat.size[1] / 2
        low, high = cleat.position[2] + FILLER_SCREW_END, cleat.position[2] + cleat.size[2] - FILLER_SCREW_END
        wanted = _spread(low, high, 600.0) if high > low else [cleat.position[2] + cleat.size[2] / 2]
        face_x = board.position[0] + (board.size[0] if inner == "X+" else 0.0)
        covered = [(p.position[2], p.position[2] + p.size[2]) for p in _boards_on(b, board, 0, face_x, inner, y)]
        bounds = (cleat.position[2] + FILLER_SCREW_END / 2, cleat.position[2] + cleat.size[2] - FILLER_SCREW_END / 2)
        clear = _clear_on(b, board, inner, lambda z: (face_x, y, z))
        for index, z in enumerate(_uncovered(b, wanted, covered, bounds, cleat, clear)):
            joint = f"{cleat.role}-{index + 1}"
            b.face_hole(board, inner, [0.0, y, z], "filler_screw", FILLER_SCREW[0], board.size[0], joint,
                        through=True, counter=FILLER_SCREW[1])
            edge = [cleat.position[0] + (cleat.size[0] if cleat_face == "X+" else 0.0), y, z]
            pilot = filler_pilot_depth(cleat.size[0])
            b.face_hole(cleat, cleat_face, edge, "filler_pilot", FILLER_PILOT[0], pilot, joint)
            _count_filler_screw(b, board.size[0], pilot)
    cleat = parts.get("filler_top_cleat")
    if cleat is not None:
        top = parts["top"]
        y = cleat.position[1] + cleat.size[1] / 2
        bounds = (top.position[0] + 50, top.position[0] + top.size[0] - 50)
        covered = [(p.position[0], p.position[0] + p.size[0]) for p in _boards_on(b, top, 2, top.position[2], "Z-", y)]
        clear = _clear_on(b, top, "Z-", lambda x: (x, y, top.position[2]))
        for index, x in enumerate(_uncovered(b, _spread(*bounds, 400.0), covered, bounds, cleat, clear)):
            joint = f"{cleat.role}-{index + 1}"
            b.face_hole(top, "Z-", [x, y, top.position[2]], "filler_screw", FILLER_SCREW[0], top.size[2], joint,
                        through=True, counter=FILLER_SCREW[1])
            pilot = filler_pilot_depth(cleat.size[2])
            b.face_hole(cleat, "Z-", [x, y, cleat.position[2]], "filler_pilot", FILLER_PILOT[0], pilot, joint)
            _count_filler_screw(b, top.size[2], pilot)


def _clear_on(b: _Builder, board: CabinetPart, face: str, point_at):
    """Whether a filler screw head at a position (point_at gives its cabinet point) stays clear of the
    required holes already drilled in that face of the board."""
    holes = [h for h in b.plan.holes if h.role == board.role and h.face == face and not h.optional]
    axes = [i for i in range(3) if i != AXIS_INDEX[face[0]]]
    radius = max(FILLER_SCREW[0], FILLER_SCREW[1][0]) / 2

    def clear(value: float) -> bool:
        point = point_at(value)
        local = [point[i] - board.position[i] for i in range(3)]
        return all(math.dist([local[i] for i in axes], [h.origin[i] for i in axes])
                   >= radius + max(h.diameter, h.counter_diameter) / 2 + 2 for h in holes)
    return clear


def _uncovered(b: _Builder, wanted: list[float], covered: list[tuple[float, float]], bounds: tuple[float, float],
               cleat: CabinetPart, clear) -> list[float]:
    """Filler screw positions moved off the boards inside the cabinet (the head would sit under them) and
    clear of the other holes in that face."""
    margin = FILLER_SCREW[1][0] / 2 + 2
    blocked = [(low - margin, high + margin) for low, high in covered]

    def free(value: float) -> bool:
        return (bounds[0] - 1e-6 <= value <= bounds[1] + 1e-6 and not any(lo < value < hi for lo, hi in blocked)
                and clear(value))

    result: list[float] = []
    for value in wanted:
        if not free(value):
            # Just past the board(s) in the way, or a few steps along the cleat; the nearest free one.
            options = [edge for lo, hi in blocked if lo - 64 < value < hi + 64 for edge in (lo, hi)]
            options += [value + sign * 8 * k for k in range(1, 9) for sign in (-1, 1)]
            options = sorted((v for v in options if free(v)), key=lambda v: abs(v - value))
            if not options:
                continue
            value = round(options[0], 1)
        if all(abs(value - other) >= FILLER_SCREW_END / 2 for other in result):
            result.append(value)
    if len(result) < min(2, len(wanted)):
        b.issue("filler_screw", tr("{part}: the boards inside the cabinet leave too little room for the filler "
                                   "screws; fix the filler on site.", part=cleat.display_name), cleat.role)
    return result


def filler_pilot_depth(cleat_width: float) -> float:
    """Pilot into the end of a filler cleat: FILLER_PILOT deep, but MIN_WALL short of a narrow cleat's far face."""
    return round(max(0.0, min(FILLER_PILOT[1], cleat_width - MIN_WALL)), 2)


def filler_screw_length(board: float, pilot: float) -> float:
    """The longest stock screw that stays inside the pilot after passing the carcass board."""
    fitting = [length for length in FILLER_SCREW_LENGTHS if length <= board + pilot + 1e-6]
    return fitting[-1] if fitting else FILLER_SCREW_LENGTHS[0]


def _count_filler_screw(b: _Builder, board: float, pilot: float) -> None:
    b.plan.counts["filler_screw"] += 1
    b.plan.counts[f"filler_screw_{filler_screw_length(board, pilot):g}"] += 1


def _end_panel_screws(b: _Builder) -> None:
    """Stage K+: each decor end panel is screwed from inside through the carcass side, in two columns (front and
    back) off the boards inside; a decor back panel through the back, between the boards behind it."""
    parts = b.parts
    for side, inner, panel_face in (("left", "X+", "X+"), ("right", "X-", "X-")):
        panel = parts.get(f"end_panel_{side}")
        if panel is None:
            continue
        board = parts[side]
        face_x = board.position[0] + (board.size[0] if inner == "X+" else 0.0)
        low, high = board.position[2] + FILLER_SCREW_END, board.position[2] + board.size[2] - FILLER_SCREW_END
        wanted = _spread(low, high, END_PANEL_SPACING) if high > low else [board.position[2] + board.size[2] / 2]
        bounds = (board.position[2] + FILLER_SCREW_END / 2, board.position[2] + board.size[2] - FILLER_SCREW_END / 2)
        pilot = filler_pilot_depth(panel.size[0])
        found = 0
        for column, y in enumerate((board.position[1] + END_PANEL_EDGE,
                                    board.position[1] + board.size[1] - END_PANEL_EDGE), 1):
            covered = [(p.position[2], p.position[2] + p.size[2]) for p in _boards_on(b, board, 0, face_x, inner, y)]
            clear = _clear_on(b, board, inner, lambda z, y=y: (face_x, y, z))
            for index, z in enumerate(_free_positions(wanted, covered, bounds, clear), 1):
                joint = f"{panel.role}-{column}-{index}"
                b.face_hole(board, inner, [0.0, y, z], "end_panel_screw", FILLER_SCREW[0], board.size[0], joint,
                            through=True, counter=FILLER_SCREW[1])
                b.face_hole(panel, panel_face, [0.0, y, z], "end_panel_pilot", FILLER_PILOT[0], pilot, joint)
                b.plan.counts["end_panel_screw"] += 1
                b.plan.counts[f"end_panel_screw_{filler_screw_length(board.size[0], pilot):g}"] += 1
                found += 1
        if found < 4:
            b.issue("end_panel_screw", tr("{part}: the boards inside the cabinet leave too little room for its "
                                          "screws; glue it and fix it on site.", part=panel.display_name), panel.role)
    panel, back = parts.get("end_panel_back"), parts.get("back")
    if panel is None or back is None:
        return
    face_y = back.position[1]
    behind = [p for p in parts.values() if p.group in ("carcass", "shelf") and p.role != "back"
              and abs(p.position[1] + p.size[1] - face_y) < 1e-6]
    uprights = [(p.position[0], p.position[0] + p.size[0]) for p in behind if p.thickness_axis == "X"]
    levels = [(p.position[2], p.position[2] + p.size[2]) for p in behind if p.thickness_axis == "Z"]
    columns = _free_positions(_spread(back.position[0] + BACK_PANEL_EDGE,
                                      back.position[0] + back.size[0] - BACK_PANEL_EDGE, BACK_PANEL_SPACING),
                              uprights, (back.position[0] + 30, back.position[0] + back.size[0] - 30), lambda _: True)
    z_low, z_high = back.position[2] + BACK_PANEL_EDGE, back.position[2] + back.size[2] - BACK_PANEL_EDGE
    pilot = filler_pilot_depth(panel.size[1])
    found = 0
    for column, x in enumerate(columns, 1):
        clear = _clear_on(b, back, "Y-", lambda z, x=x: (x, face_y, z))
        rows = _free_positions(_spread(z_low, z_high, BACK_PANEL_SPACING), levels,
                               (back.position[2] + 30, back.position[2] + back.size[2] - 30), clear)
        for index, z in enumerate(rows, 1):
            joint = f"{panel.role}-{column}-{index}"
            b.face_hole(back, "Y-", [x, 0.0, z], "back_panel_screw", FILLER_SCREW[0], back.size[1], joint,
                        through=True, counter=FILLER_SCREW[1])
            b.face_hole(panel, "Y-", [x, 0.0, z], "back_panel_pilot", FILLER_PILOT[0], pilot, joint)
            b.plan.counts["back_panel_screw"] += 1
            b.plan.counts[f"back_panel_screw_{filler_screw_length(back.size[1], pilot):g}"] += 1
            found += 1
    if found < 4:
        b.issue("back_panel_screw", tr("{part}: the boards behind the back leave too little room for its screws; "
                                       "glue it and fix it on site.", part=panel.display_name), panel.role)


def duct_boards(cabinet: Cabinet) -> list[CabinetPart]:
    """Stage K+: the boards a hood's duct goes through: every horizontal board above the niche (without a niche:
    every horizontal board but the bottom), up to and with the top."""
    if not cabinet.duct_diameter:
        return []
    low = cabinet.niche_top_z if cabinet.has_niche else 0.0
    return [p for p in cabinet.parts() if p.thickness_axis == "Z" and p.group in ("carcass", "shelf")
            and p.position[2] >= low - 1e-6 and p.role not in ("bottom", "bottom_b")]


def duct_centre(cabinet: Cabinet) -> tuple[float, float]:
    """(x, y) of the duct hole: centred across the cabinet and in the depth inside it."""
    return cabinet.width / 2, cabinet.interior_depth / 2


def _duct_holes(b: _Builder) -> None:
    from ..cabinet import DUCT_CLEARANCE
    cabinet = b.cabinet
    x, y = duct_centre(cabinet)
    for board in duct_boards(cabinet):
        b.face_hole(board, "Z+", [x, y, 0.0], "duct", cabinet.duct_diameter + DUCT_CLEARANCE, board.size[2],
                    "duct", through=True)
        b.plan.counts["duct"] += 1


def _free_positions(wanted: list[float], covered: list[tuple[float, float]], bounds: tuple[float, float],
                    clear) -> list[float]:
    """Screw positions moved off the boards in the way (a screw head would sit under them), within the bounds,
    clear of the other holes (``clear``) and at least FILLER_SCREW_END / 2 apart."""
    margin = FILLER_SCREW[1][0] / 2 + 2
    blocked = [(low - margin, high + margin) for low, high in covered]

    def free(value: float) -> bool:
        return (bounds[0] - 1e-6 <= value <= bounds[1] + 1e-6 and not any(lo < value < hi for lo, hi in blocked)
                and clear(value))

    result: list[float] = []
    for value in wanted:
        if not free(value):
            options = [edge for lo, hi in blocked if lo - 64 < value < hi + 64 for edge in (lo, hi)]
            options += [value + sign * 8 * k for k in range(1, 9) for sign in (-1, 1)]
            options = sorted((v for v in options if free(v)), key=lambda v: abs(v - value))
            if not options:
                continue
            value = round(options[0], 1)
        if all(abs(value - other) >= FILLER_SCREW_END / 2 for other in result):
            result.append(value)
    return result


def _back_grooves(b: _Builder) -> None:
    """A back in a groove: one groove in each side, the bottom and the top, the cabinet's distance from the rear; in
    a rabbet: a rabbet along their rear inner edge instead, the back flush with the rear."""
    cabinet, parts = b.cabinet, b.parts
    if cabinet.back_type not in ("groove", "rabbet"):
        return
    back = parts["back"]
    depth = cabinet.back_seat_depth
    play = BACK_GROOVE_WIDTH_PLAY / 2
    y0, y1 = back.position[1] - play, back.position[1] + back.size[1] + play
    kind = ""
    if cabinet.back_type == "rabbet":
        y1, kind = float(cabinet.depth), "back_rabbet"      # open to the rear edge
    # November 2026: from the faces of the boards as built (a board may have a thickness of its own)
    t = cabinet.panel_thickness
    bottom, top, left, right = (parts.get(role) for role in ("bottom", "top", "left", "right"))
    z0 = (bottom.position[2] + bottom.size[2] if bottom else cabinet.plinth_height + t) - depth
    z1 = (top.position[2] if top else cabinet.height - t) + depth
    inner_left = left.position[0] + left.size[0] if left else t
    inner_right = right.position[0] if right else cabinet.width - t
    for role, face in (("left", "X+"), ("right", "X-"), ("bottom", "Z+"), ("top", "Z-")):
        part = parts[role]
        low = [0.0, y0 - part.position[1], 0.0]
        high = [part.size[0], y1 - part.position[1], part.size[2]]
        if (role == "top" and cabinet.top_over) or (role == "bottom" and cabinet.bottom_under):
            # A top over the sides (a bottom under them): the groove stops in the sides' grooves, never through its
            # visible ends.
            low[0] = max(inner_left - depth - part.position[0], 0.0)
            high[0] = min(inner_right + depth - part.position[0], part.size[0])
        index = AXIS_INDEX[face[0]]
        if face[1] == "+":
            low[index] = part.size[index] - depth
        else:
            high[index] = depth
        if role in ("left", "right"):
            low[2], high[2] = max(z0 - part.position[2], 0.0), min(z1 - part.position[2], part.size[2])
        b.plan.grooves.append(Groove(role, face, tuple(_round_mm(v) for v in low), tuple(_round_mm(v) for v in high),
                                     kind))
    b.plan.counts["groove"] += 4
