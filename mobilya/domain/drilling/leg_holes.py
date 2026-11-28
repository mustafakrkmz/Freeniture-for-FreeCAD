"""Drilling model, legs, glides and levellers: where they stand and their holes in the bottom."""
import math

from ..cabinet import Cabinet
from .common import (
    _blind, _Builder, GLIDE_EDGE, LEG_PARTITION_CLEARANCE, LEG_PLINTH_ROOM, LEG_SPACING, LEVELLER_INSERT, _spread,
)


def _leg_frame(cabinet: Cabinet) -> tuple[float, float, float]:
    """(x from the outer sides, y of the front legs, y of the rear legs): the model's rule or the cabinet's own insets
    (November 2026); behind a clip-on plinth the legs stand right behind it (and in front of one at the back), so
    the plinth's setback moves them too."""
    from ..legs import edges, footprint
    leg = cabinet.leg
    side, edge = edges(leg, cabinet.leg_top, cabinet.leg_bottom, cabinet.leg_inset, cabinet.leg_edge)
    front, rear = edge, cabinet.interior_depth - edge
    if cabinet.is_table:
        # November 2026: a table's legs stand inside the aprons (the sides and the rails), screwed under the top.
        t, half = cabinet.panel_thickness, footprint(leg, cabinet.leg_top, cabinet.leg_bottom) / 2 + 1.0
        side = max(side, t + half)
        front = max(front, (t if cabinet.front_rail_height else 0.0) + half)
        rear = min(rear, cabinet.depth - (t if cabinet.has_back_rail else 0.0) - half)
    if cabinet.clip_plinth:
        room = footprint(leg, cabinet.leg_top, cabinet.leg_bottom) / 2 + LEG_PLINTH_ROOM
        t = cabinet.panel_thickness
        front = cabinet.plinth_setback + t + room
        if cabinet.plinth_back:
            carcass = cabinet.depth - cabinet.back_thickness if cabinet.back_type == "surface" else cabinet.depth
            rear = carcass - cabinet.plinth_back_setback - t - room
    return side, front, rear


def _glide_positions(cabinet: Cabinet) -> list[tuple[float, float]]:
    """Plastic glides under the sides' bottom edges, at the front and at the back, and more under the bottom of a
    wide cabinet; each lies along the depth."""
    from ..legs import GLIDE
    t, half = cabinet.panel_thickness, GLIDE[1] / 2
    edge = max(t, GLIDE[0]) / 2        # a glide wider than the side stays under the carcass
    xs = _spread(edge, cabinet.width - edge, LEG_SPACING)
    ys = (GLIDE_EDGE + half, cabinet.interior_depth - GLIDE_EDGE - half)
    return [(round(x, 1), y) for y in ys for x in xs]


def leg_positions(cabinet: Cabinet) -> list[tuple[float, float]]:
    """(x, y) centres of the legs (levelling feet, glides) under the carcass, in cabinet coordinates."""
    if not cabinet.on_feet:
        return []
    if cabinet.corner_type == "l_shape":
        return _l_leg_positions(cabinet)
    if cabinet.leg_model == "glide":
        return _clear_of_bends(cabinet, _glide_positions(cabinet))
    return _clear_of_bends(cabinet, _leg_rule_positions(cabinet))


def _leg_half(cabinet: Cabinet) -> float:
    """Half the widest part of a leg (a glide: half its length) under the carcass."""
    from ..legs import GLIDE, footprint
    if cabinet.leg_model == "glide":
        return max(GLIDE) / 2
    return footprint(cabinet.leg, cabinet.leg_top, cabinet.leg_bottom) / 2


def _clear_of_bends(cabinet: Cabinet, points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """November 2026: a leg under a bent edge stood in the air (the corner the arc takes is not under the carcass any
    more): at a bent vertical edge it moves in along the corner's diagonal until all of it is under the boards inside
    the arc; at a bent bottom edge (left, right, front, back) it moves in past the arc, onto the flat underside."""
    if not cabinet.bends:
        return points
    from ..bends import bends_of
    half, t = _leg_half(cabinet), cabinet.panel_thickness
    w, d = float(cabinet.width), float(cabinet.depth)
    parts = {p.role: p for p in cabinet.parts()}
    moved = []
    for x, y in points:
        for bend in bends_of(cabinet.bends):
            r = float(bend.radius)
            if bend.edge in ("front_left", "front_right", "back_left", "back_right"):
                sx = 1.0 if bend.side == "left" else -1.0
                sy = 1.0 if bend.end == "front" else -1.0
                side = parts.get(bend.side)
                if side is None:
                    continue
                # The side's straight part starts where its arc ends: the arc's centre is r in from both faces.
                cx = side.position[0] + r if sx > 0 else side.position[0] + side.size[0] - r
                cy = side.position[1] if sy > 0 else side.position[1] + side.size[1]
                t = side.size[0]
                inside_x, inside_y = (x < cx) if sx > 0 else (x > cx), (y < cy) if sy > 0 else (y > cy)
                if not (inside_x and inside_y):
                    continue                    # not in the corner the arc rounds
                reach = max(0.0, r - t - float(bend.cover) - half)
                dx, dy = x - cx, y - cy
                far = math.hypot(dx, dy)
                if far > reach + 1e-6:
                    x, y = (cx + dx * reach / far, cy + dy * reach / far) if far > 1e-9 else (cx, cy)
            elif bend.edge == "bottom_left":
                x = max(x, r + half)
            elif bend.edge == "bottom_right":
                x = min(x, w - r - half)
            elif bend.edge == "bottom_front":
                y = max(y, r + half)
            elif bend.edge == "bottom_back":
                y = min(y, d - r - half)
        moved.append((round(x, 1), round(y, 1)))
    return moved


def _leg_rule_positions(cabinet: Cabinet) -> list[tuple[float, float]]:
    """The legs where the rule puts them (no bends taken into account)."""
    side, front, rear = _leg_frame(cabinet)
    xs = _spread(side, cabinet.width - side, LEG_SPACING)
    ys = _spread(front, rear, LEG_SPACING)          # a deep piece (a bed) gets rows of legs between too
    if cabinet.is_table:                            # a table stands on its four corners (room for the knees)
        xs, ys = [xs[0], xs[-1]], [ys[0], ys[-1]]
    # A middle foot under a partition would meet the partition's joint holes in the bottom: move it aside.
    centres = [p.position[0] + p.size[0] / 2 for p in cabinet.parts() if p.role.startswith("partition_")]
    for index, x in enumerate(xs):
        for centre in centres:
            if abs(x - centre) < LEG_PARTITION_CLEARANCE:
                xs[index] = round(centre + (LEG_PARTITION_CLEARANCE if x >= centre else -LEG_PARTITION_CLEARANCE), 1)
    return [(x, y) for y in ys for x in xs]


def _l_leg_positions(cabinet: Cabinet) -> list[tuple[float, float]]:
    """Legs under both arms of an L corner: arm A like a straight cabinet, arm B along its own front."""
    w, d, wb, b = cabinet.width, cabinet.depth, cabinet.corner_width, cabinet.back_thickness
    inset, front, rear = _leg_frame(cabinet)
    edge = d - b - rear             # from the back panel
    xs = _spread(inset, w - inset, LEG_SPACING)
    points = [(x, y) for y in (front, d - b - edge) for x in xs]
    ys = _spread(d - wb + inset, -inset, LEG_SPACING)
    points += [(x, y) for x in (w - d + front, w - b - edge) for y in ys]
    if cabinet.corner_side == "left":
        points = [(round(w - x, 1), y) for x, y in points]
    return points


def _levellers(b: _Builder) -> None:
    cabinet = b.cabinet
    if not cabinet.on_feet:
        return
    bottoms = [b.parts[r] for r in ("bottom", "bottom_b") if r in b.parts] or [b.parts["top"]]   # a table's top
    for index, (x, y) in enumerate(leg_positions(cabinet), 1):
        if cabinet.leg.mount == "insert":
            bottom = next((p for p in bottoms if p.position[1] - 1e-6 <= y <= p.position[1] + p.size[1] + 1e-6
                           and p.position[0] - 1e-6 <= x <= p.position[0] + p.size[0] + 1e-6), bottoms[0])
            b.face_hole(bottom, "Z-", [x, y, bottom.position[2]], "leveller_insert", LEVELLER_INSERT[0],
                        _blind(LEVELLER_INSERT[1], bottom.size[2]), f"leg-{index}")
        b.plan.counts["leg"] += 1
