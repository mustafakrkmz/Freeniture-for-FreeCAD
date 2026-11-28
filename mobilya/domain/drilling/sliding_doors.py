"""Drilling model, sliding door tracks and pulls."""
import math

from mobilya.i18n import tr
from ..cabinet import Cabinet
from .common import _blind, _Builder, Groove, MIN_WALL


def sliding_pull_points(cabinet: Cabinet, elevation: float = 0.0) -> dict[str, tuple[str, float, float]]:
    """Door role -> (host part role, x, z) of its flush pull: at PULL_HEIGHT above the floor (the door's middle when
    it is lower), PULL_EDGE in from the edge it is pulled by, beyond the overlap where a front door covers that edge."""
    from ..sliding import PULL_EDGE, PULL_HEIGHT, pull_edge
    leaves = cabinet.door_leaves()
    overlap = cabinet.sliding_overlap_mm
    found = {}
    for k, leaf in enumerate(leaves):
        x0, _, z0 = leaf.position
        width, _, height = leaf.size
        edge = pull_edge(k, len(leaves))
        neighbour = leaves[k - 1] if edge == "left" and k > 0 else leaves[k + 1] if edge == "right" and \
            k + 1 < len(leaves) else None
        inward = PULL_EDGE + (overlap if neighbour is not None and neighbour.track == "front" else 0.0)
        x = x0 + inward if edge == "left" else x0 + width - inward
        low, high = z0 + 150.0, z0 + height - 150.0
        z = min(max(PULL_HEIGHT - elevation, low), high) if high > low else z0 + height / 2
        host = leaf.stile(edge) if leaf.framed else leaf.role
        found[leaf.role] = (host, x, z)
    return found


def _sliding(b: _Builder) -> None:
    """Sliding doors: the track screws into the bottom and the top along the double track's middle, the flush pulls,
    and the warnings of what a track system carries badly (a heavy, a too wide or a narrow tall door; a drawer inside
    wider than the opening a door leaves)."""
    from ..sliding import (
        DRAWER_PLAY, NARROW_RATIO, PULL, TRACK_PILOT, TRACK_SCREW_END, TRACK_SCREW_PITCH, door_weight, opening,
    )
    cabinet, parts = b.cabinet, b.parts
    if not cabinet.sliding:
        return
    spec, overlap = cabinet.sliding_spec, cabinet.sliding_overlap_mm
    t = float(cabinet.panel_thickness)
    left, right = parts.get("left"), parts.get("right")
    start = (left.position[0] + left.size[0] if left else t) + TRACK_SCREW_END
    end = (right.position[0] if right else float(cabinet.width) - t) - TRACK_SCREW_END
    pitch = cabinet.sliding_maker.track_screw_pitch if cabinet.sliding_maker is not None and         cabinet.sliding_maker.track_screw_pitch else TRACK_SCREW_PITCH
    count = max(2, math.ceil((end - start) / pitch) + 1)
    xs = [start + (end - start) * i / (count - 1) for i in range(count)]
    y = spec.track_depth / 2
    for role, face in (("bottom", "Z+"), ("top", "Z-")):
        board = parts.get(role)
        if board is None:
            continue
        for i, x in enumerate(xs):
            b.face_hole(board, face, [x, y, 0.0], "track_screw", TRACK_PILOT[0],
                        _blind(TRACK_PILOT[1], board.size[2]), f"{role}-track-{i + 1}")
            b.plan.counts["track_screw"] += 1
    leaves = cabinet.door_leaves()
    maker = cabinet.sliding_maker
    for leaf in leaves if maker is not None else ():          # the maker's fittings on every door, both side edges
        part = parts.get(leaf.role)
        if part is None:
            continue
        x0, y0, z0 = part.position
        width, thickness, height = part.size
        for what, end, face, along, across, diameter, depth in maker.door_holes:
            for side, x in (("l", x0 + along), ("r", x0 + width - along)):
                if face == "back":
                    z = z0 + across if end == "bottom" else z0 + height - across
                    b.face_hole(part, "Y+", [x, 0.0, z], "sliding_fitting", diameter, _blind(depth, thickness),
                                f"{leaf.role}-{end}-{side}-{what}")
                else:
                    y = y0 + thickness - across
                    b.face_hole(part, "Z-" if face == "bottom" else "Z+", [x, y, 0.0], "sliding_fitting", diameter,
                                _blind(depth, height), f"{leaf.role}-{end}-{side}-{what}")
                b.plan.counts["sliding_fitting_screw"] += 1
        for edge, groove, depth in maker.door_grooves:       # a guide's groove along the bottom (or top) edge
            low_y = (thickness - groove) / 2
            z0, z1 = (0.0, depth) if edge == "bottom" else (height - depth, height)
            b.plan.grooves.append(Groove(leaf.role, "Z-" if edge == "bottom" else "Z+", (0.0, low_y, z0),
                                         (width, low_y + groove, z1), "groove"))
    if cabinet.sliding_pull == "flush":
        for leaf in leaves:
            host, x, z = sliding_pull_points(cabinet, b.elevation)[leaf.role]
            part = parts.get(host)
            if part is None:
                continue
            if leaf.framed and part.size[0] < PULL[0] + 2 * MIN_WALL:
                b.issue("sliding_pull", tr("{part}: the {diameter} mm flush pull does not fit its stile; choose no pull "
                                           "or a wider frame.", part=leaf.title, diameter=f"{PULL[0]:g}"), host)
                continue
            b.face_hole(part, "Y-", [x, 0.0, z], "flush_pull", PULL[0], _blind(PULL[1], part.size[1]),
                        f"{leaf.role}-pull")
            b.plan.counts["flush_pull"] += 1
    for leaf in leaves:
        width, thickness, height = leaf.size
        weight = door_weight(width, height, thickness)
        if weight > spec.max_weight:
            b.issue("sliding_weight", tr("{part} weighs about {weight} kg; {system} carries {most} kg a door. Choose "
                                         "more doors or a stronger system.", part=leaf.title, weight=f"{weight:.0f}",
                                         system=tr(spec.name), most=f"{spec.max_weight:g}"), leaf.role)
        if width > spec.max_width + 1e-6:
            b.issue("sliding_width", tr("{part} is {width} mm wide; {system} takes doors up to {most} mm. Choose more "
                                        "doors.", part=leaf.title, width=f"{width:.0f}", system=tr(spec.name),
                                        most=f"{spec.max_width:g}"), leaf.role)
        if spec.max_height and height > spec.max_height + 1e-6:
            b.issue("sliding_height", tr("{part} is {height} mm tall; {system} takes doors up to {most} mm.",
                                         part=leaf.title, height=f"{height:.0f}", system=tr(spec.name),
                                         most=f"{spec.max_height:g}"), leaf.role)
        if height > NARROW_RATIO * width:
            b.issue("sliding_narrow", tr("{part} is {height} mm tall but only {width} mm wide: a narrow sliding door "
                                         "racks and jams. Choose fewer, wider doors.", part=leaf.title,
                                         height=f"{height:.0f}", width=f"{width:.0f}"), leaf.role)
    if leaves:
        clear = opening(min(leaf.size[0] for leaf in leaves), overlap)
        for face in (p for p in cabinet.parts() if p.role.endswith("_face") and cabinet.gap_of(p.role)):
            if face.size[0] > clear - DRAWER_PLAY:
                b.issue("sliding_drawer", tr("{part} is {width} mm wide, but an open sliding door leaves {opening} mm: "
                                             "the drawer cannot come out. Add a partition so that its bay is narrower, "
                                             "or choose fewer, wider doors.", part=face.display_name,
                                             width=f"{face.size[0]:.0f}", opening=f"{clear:.0f}"), face.role)
