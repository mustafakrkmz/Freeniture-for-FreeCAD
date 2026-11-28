"""Drilling model, shelf pin rows, Rafix and hidden shelf supports."""
from dataclasses import dataclass

from mobilya.i18n import tr
from ..cabinet import Cabinet, CabinetPart, SHELF_FRONT_SETBACK, SHELF_PLAY, shelf_support_name
from .. import interior_tree
from ..cabinet import NO_SUPPORT
from .common import (
    AXIS_INDEX, _blind, _Builder, HIDDEN_MIN_SHELF, HIDDEN_SUPPORT, MIN_WALL, RAFIX_BOLT, RAFIX_CENTRE, RAFIX_HOUSING,
    RAFIX_MIN_SHELF, _round, SHELF_PIN, SHELF_PIN_DEPTH, SHELF_PIN_DROP, SYSTEM_LINE, SYSTEM_PITCH,
)
from .carcass_joints import _facing


# --- shelves -------------------------------------------------------------------------
@dataclass(frozen=True)
class _Upright:
    role: str
    face: str            # the face towards the shelves
    row_axis: str        # pin rows run across this axis (the board's depth)
    front: float         # cabinet coordinate of the front edge along row_axis
    depth: float         # usable depth from the front edge


def _pin_groups(cabinet: Cabinet, parts: dict[str, CabinetPart]
                ) -> list[tuple[list[CabinetPart], list[_Upright], tuple[float, float] | None]]:
    """(shelves on pins, the uprights carrying their pins, their zone (low, high) or None for the bay's shelf zone)
    per bay, and per space of a split gap with intermediate shelves on pins (November 2026)."""
    # November 2026: a shelf without supports ("none") gets no holes, and its uprights none for it.
    shelves = [p for p in cabinet.parts() if p.group == "shelf" and cabinet.shelf_kind(p.role) not in
               ("fixed", NO_SUPPORT)]
    inner = [s for s in shelves if interior_tree.is_board(s.role)]
    shelves = [s for s in shelves if not interior_tree.is_board(s.role)]
    # November 2026: full 32 mm rows drill every bay of a cabinet with shelves on pins, a bay without shelves too.
    full = cabinet.shelf_pin_line == "full" and bool(shelves or inner)
    if cabinet.corner_type == "l_shape":
        side = "left" if cabinet.corner_side == "right" else "right"
        end = parts["corner_end"]
        front = end.position[0] if cabinet.corner_side == "right" else end.position[0] + end.size[0]
        span = end.size[0]
        uprights = [_Upright(side, "X+" if side == "left" else "X-", "Y", 0.0, parts[side].size[1]),
                    _Upright("corner_end", "Y+", "X", front, span if cabinet.corner_side == "right" else -span)]
        own = [s for s in shelves if not s.role.endswith("_b")]
        return [(own, uprights, None)] if own else []     # an L corner without shelves has no pin group
    usable = cabinet.interior_depth
    groups = []
    for bay in range(cabinet.bay_count):
        left, right = cabinet.bay_uprights(bay)
        own = [s for s in shelves if s.bay == bay]
        if own or (full and cabinet.corner_type == "none" and not cabinet.is_gap):
            zone = None
            if not own:                 # a bay without shelves: its shelf zone, as the bay's shelves would have
                from ..expressions import evaluate
                values = cabinet.expression_values()
                zone = tuple(evaluate(text, values) for text in cabinet._shelf_bounds(bay))
                if zone[1] - zone[0] < 2 * SYSTEM_PITCH:
                    continue
            groups.append((own, [_bent_upright(parts, left, "X+", usable), _bent_upright(parts, right, "X-", usable)],
                           zone))
    boxes = cabinet.space_boxes() if inner else {}
    for space in sorted({interior_tree.board_of(s.role)[1] for s in inner}):
        if space not in boxes:
            continue
        x0, x1, z0, z1 = boxes[space]
        own = [s for s in inner if interior_tree.board_of(s.role)[1] == space]
        centre = [0.0, own[0].position[1] + own[0].size[1] / 2, (z0 + z1) / 2]
        left, right = _facing(parts, "X", x0, True, centre), _facing(parts, "X", x1, False, centre)
        if left is not None and right is not None:
            groups.append((own, [_bent_upright(parts, left.role, "X+", usable),
                                 _bent_upright(parts, right.role, "X-", usable)], (z0, z1)))
    return groups


def _bent_upright(parts: dict, role: str, face: str, usable: float) -> "_Upright":
    """An upright's pin rows, on a bent side only along its straight part (November 2026)."""
    start, depth = 0.0, usable
    for bend in getattr(parts.get(role), "bends", ()):
        if bend.a != 1:                 # bent at its top or bottom: its depth stays
            continue
        if bend.end == "front":
            start += bend.radius
        depth -= bend.radius
    return _Upright(role, face, "Y", start, depth)


def _pin_setback(cabinet: Cabinet, shelf: CabinetPart) -> float:
    """How far a shelf's front pin row moves back from the 37 mm line: as far as the shelf stands back beyond the 5 mm
    shelves on pins always had (so the pins stay 32 mm behind its front edge)."""
    if cabinet.corner_type == "l_shape":
        return 0.0
    return max(0.0, round(shelf.position[1] - cabinet.front_recess - SHELF_FRONT_SETBACK, 6))


def _support(cabinet: Cabinet, shelf: CabinetPart, t: float | None = None) -> tuple[str, str, float, float, float]:
    """(purpose, adjustment purpose, Ø, depth in the upright, hole height above the shelf underside) of what carries
    a shelf that is not fixed: shelf pins under it, or a Rafix bolt or a hidden support at half its thickness. ``t``:
    the upright's thickness (the cabinet's boards by default)."""
    kind = cabinet.shelf_kind(shelf.role)
    t, half = cabinet.panel_thickness if t is None else t, shelf.size[2] / 2
    if kind == "rafix":
        return "rafix_bolt", "rafix_bolt_adjust", RAFIX_BOLT[0], _blind(RAFIX_BOLT[1], t), half
    if kind == "hidden":
        return "hidden_support", "hidden_support_adjust", HIDDEN_SUPPORT[0], _blind(HIDDEN_SUPPORT[1], t), half
    return "shelf_pin", "shelf_pin_adjust", SHELF_PIN, _blind(SHELF_PIN_DEPTH, t), -SHELF_PIN_DROP


def rafix_depth(thickness: float) -> float:
    """The Rafix housing's bore in a shelf of this thickness: 12.7 mm in 16 mm, half a millimetre more per mm."""
    return round(min(12.7 + (thickness - 16.0) * 0.5, thickness - MIN_WALL), 1)


def _shelf_holes(b: _Builder, shelf: CabinetPart, upright: "_Upright", y: float, z: float) -> None:
    """The shelf's own part of a Rafix connector or a hidden support, at the end against `upright`, in row `y`."""
    kind = b.cabinet.shelf_kind(shelf.role)
    left = upright.face == "X+"             # the upright on the shelf's left: the shelf's left (X-) end
    x_end = shelf.position[0] if left else shelf.position[0] + shelf.size[0]
    if kind == "rafix":
        side = shelf.position[0] - SHELF_PLAY if left else shelf.position[0] + shelf.size[0] + SHELF_PLAY
        x = side + (RAFIX_CENTRE if left else -RAFIX_CENTRE)
        b.face_hole(shelf, "Z-", [x, y, shelf.position[2]], "rafix_housing", RAFIX_HOUSING,
                    rafix_depth(shelf.size[2]), joint=f"rafix:{shelf.role}:{'l' if left else 'r'}:{y:g}")
    elif kind == "hidden":
        b.face_hole(shelf, "X-" if left else "X+", [x_end, y, z], "hidden_support_shelf", HIDDEN_SUPPORT[0],
                    min(HIDDEN_SUPPORT[2], shelf.size[0] / 2 - 10))


def _shelf_pins(b: _Builder) -> None:
    cabinet, parts = b.cabinet, b.parts
    groups = _pin_groups(cabinet, parts)
    if not groups:
        return
    from ..expressions import evaluate
    values = cabinet.expression_values()
    # November 2026: the thinnest board carrying shelves (a board may have a thickness of its own)
    t = min([parts[u.role].size[AXIS_INDEX[u.face[0]]] for _, uprights, _ in groups for u in uprights]
            or [cabinet.panel_thickness])
    from ..hole_templates import NO_SPACING, read
    template = read(cabinet.hole_template)
    pin_rule = template.rule("shelf_pin") if template is not None else None
    if _blind(SHELF_PIN_DEPTH, t) < 8:
        b.issue("pin_shallow", tr("In a {thickness} mm side panel the shelf pin hole can only be {depth} mm deep.",
                                  thickness=f"{t:g}", depth=f"{_blind(SHELF_PIN_DEPTH, t):g}"))
    for shelves, uprights, zone in groups:
        # Each bay has its own shelf zone (bays without drawers use the whole height); a space of a split gap its own.
        if zone is None:
            low_text, high_text = cabinet._shelf_bounds(max(shelves[0].bay, 0))
            zone_low, zone_high = evaluate(low_text, values), evaluate(high_text, values)
        else:
            zone_low, zone_high = zone
        # z -> (purpose, how far the front row moves back, Ø, depth, the shelf whose own holes go with it)
        heights: dict[float, tuple[str, float, float, float, CabinetPart | None]] = {}
        pin_rows = 2
        full = cabinet.shelf_pin_line == "full"
        for shelf in shelves:
            purpose, adjust, diameter, depth, rise = _support(cabinet, shelf, float("inf"))     # by the upright
            kind = cabinet.shelf_kind(shelf.role)
            if kind in ("rafix", "hidden") and shelf.size[2] < (RAFIX_MIN_SHELF if kind == "rafix"
                                                                else HIDDEN_MIN_SHELF) - 1e-6:
                b.issue("support_thin", tr("{part}: a {thickness} mm shelf is too thin for {support}; it needs "
                                           "{minimum} mm.", part=shelf.display_name, thickness=f"{shelf.size[2]:g}",
                                           support=shelf_support_name(kind).lower(),
                                           minimum=f"{RAFIX_MIN_SHELF if kind == 'rafix' else HIDDEN_MIN_SHELF:g}"),
                        shelf.role)
            back = _pin_setback(cabinet, shelf)
            base = shelf.position[2] + rise
            heights[_round(base)] = (purpose, back, diameter, depth, shelf)
            # An adjustment hole behind the end of another shelf of the bay would be hidden and useless.
            behind = [(s.position[2] - diameter / 2, s.position[2] + s.size[2] + diameter / 2) for s in shelves]
            for k in range(1, 0 if full else cabinet.shelf_pin_steps + 1):
                for z in (base - k * SYSTEM_PITCH, base + k * SYSTEM_PITCH):
                    fits = z - diameter / 2 >= zone_low + 10 and z - rise + shelf.size[2] <= zone_high - 10
                    hidden = any(low + 1e-6 < z < high - 1e-6 for low, high in behind)
                    if fits and not hidden and _round(z) not in heights:
                        heights[_round(z)] = (adjust, back, diameter, depth, None)
        if full:
            _full_rows(cabinet, shelves, heights, zone_low, zone_high)
        for upright in uprights:
            usable = abs(upright.depth)
            rule = pin_rule
            direction = 1 if upright.depth >= 0 else -1
            stand = max(0.0, cabinet.partition_inset(upright.role) - SHELF_FRONT_SETBACK)
            board = parts[upright.role]
            index = AXIS_INDEX[upright.row_axis]
            thickness = board.size[AXIS_INDEX[upright.face[0]]]
            for z, (purpose, back, diameter, depth, shelf) in sorted(heights.items()):
                depth = _blind(depth, thickness)
                # The front row stays 32 mm behind the front edges of the shelf and of the upright (37 mm line); a
                # hole template's shelf pin rule says how many rows by the shelf's depth and how far from its ends.
                front = max(back, stand)
                rows = [SYSTEM_LINE + front, usable - SYSTEM_LINE]
                found = rule.positions(usable - front, NO_SPACING) if rule is not None else None
                if found:
                    rows = [front + row for row in found]
                    pin_rows = len(rows)
                if len(rows) == 2 and rows[1] - rows[0] < SYSTEM_PITCH:
                    rows = [(rows[0] + rows[1]) / 2]
                    b.issue("pin_rows", tr("The carcass is very shallow; shelf pins were drilled in one row, the shelf "
                                           "may tip."))
                for row in rows:
                    point = [0.0, 0.0, z]
                    point[index] = upright.front + direction * row
                    b.face_hole(board, upright.face, point, purpose, diameter, depth)
                    if shelf is not None and upright.row_axis == "Y":
                        _shelf_holes(b, shelf, upright, point[1], z)
        for shelf in shelves:            # a pin, a Rafix connector or a hidden support in each row of both uprights
            key = {"rafix": "rafix", "hidden": "hidden_support"}.get(cabinet.shelf_kind(shelf.role), "shelf_pin")
            b.plan.counts[key] += 2 * pin_rows


def _full_rows(cabinet: Cabinet, shelves: list[CabinetPart], heights: dict, low: float, high: float) -> None:
    """November 2026: a full 32 mm system: adjustment holes every 32 mm the whole height of the shelf zone, from the
    first hole above the bottom to the last below the top. The shelves keep their own holes; a row hole nearer to one
    than a pitch (32 mm), or hidden behind a shelf's end, is left out."""
    if shelves:
        purpose, adjust, diameter, depth, _ = _support(cabinet, shelves[0], float("inf"))
    else:
        purpose, adjust, diameter, depth = "shelf_pin", "shelf_pin_adjust", SHELF_PIN, SHELF_PIN_DEPTH
    back = min((_pin_setback(cabinet, s) for s in shelves), default=0.0)
    own = list(heights)
    behind = [(s.position[2] - diameter / 2, s.position[2] + s.size[2] + diameter / 2) for s in shelves]
    z, last = low + cabinet.pin_line_bottom, high - cabinet.pin_line_top
    while z <= last + 1e-6:
        near = any(abs(z - other) < SYSTEM_PITCH - 1e-6 for other in own)
        hidden = any(lo + 1e-6 < z < hi - 1e-6 for lo, hi in behind)
        if not near and not hidden and _round(z) not in heights:
            heights[_round(z)] = (adjust, back, diameter, depth, None)
        z += SYSTEM_PITCH
