"""Drilling model, drawer runners, metal drawer boxes and drawer bottom grooves."""
import math

from mobilya.i18n import tr
from ..cabinet import BACK_GROOVE_WIDTH_PLAY, Cabinet, CabinetPart
from .common import (
    AXIS_INDEX, _blind, BOX_PILOT, BOX_SCREW, _Builder, FACE_PILOT, Groove, HANDLE_CLEARANCE, _round_mm, SLIDE_AXIS,
    SLIDE_PILOT, SYSTEM_LINE, SYSTEM_PITCH,
)
from .handle_holes import front_handle_layout


# --- drawers ---------------------------------------------------------------------------
def _slide_pattern(length: float) -> list[float]:
    rear = SYSTEM_LINE + SYSTEM_PITCH * math.floor((length - SYSTEM_LINE - 21) / SYSTEM_PITCH)
    middle = SYSTEM_LINE + SYSTEM_PITCH * round((rear - SYSTEM_LINE) / 2 / SYSTEM_PITCH)
    return sorted({SYSTEM_LINE, middle, rear})


def _shifted_slide_pattern(pattern: list[float]) -> list[float]:
    """Carcass screws of a slide on the right face of a partition: one pitch away from the left face's screws."""
    if len(pattern) == 1:
        return [pattern[0] + SYSTEM_PITCH]
    return [y - SYSTEM_PITCH if i == len(pattern) - 1 else y + SYSTEM_PITCH for i, y in enumerate(pattern)]


def _runner_patterns(cabinet: Cabinet, slide: float) -> tuple[list[float], list[float], list[float], bool]:
    """(carcass, partition right-face, drawer side) screw positions from the front, and whether they are drilled.

    Freeniture's generic slide, or a side-mounted runner with the catalogue's positions (else Freeniture's pattern behind
    its setback); a concealed runner's carcass screws only when the catalogue gives their height too."""
    runner = cabinet.runner_system
    if runner is None:
        pattern = _slide_pattern(slide)
        return pattern, _shifted_slide_pattern(pattern), pattern, True
    given = list(runner.holes_for(slide))
    if runner.mount == "under":
        drilled = bool(given and runner.hole_height)
        return given, given, [], drilled
    pattern = given or [y + runner.setback for y in _slide_pattern(slide)]
    drawer = list(runner.holes_for(slide, "drawer_holes")) or [y - runner.setback for y in pattern]
    return pattern, (pattern if given else _shifted_slide_pattern(pattern)), drawer, True


def _drawers(b: _Builder) -> None:
    cabinet, parts = b.cabinet, b.parts
    runner = cabinet.runner_system
    slide_pilot = runner.pilot if runner is not None else SLIDE_PILOT
    adjust = runner.box_length if runner is not None and runner.box_length else 0.0
    for _, drawer in cabinet.drawer_boxes():
        if cabinet.metal_box:           # November 2026: the maker's metal sides with the runners in them
            _metal_box(b, drawer)
            continue
        side_l, side_r = parts[f"{drawer}_side_l"], parts[f"{drawer}_side_r"]
        # Each drawer on its own slides: the drawer block's, or a shorter one behind the doors (a drawer between the
        # shelves); the slides start at the front of its box.
        slide = round(side_l.size[1] - adjust, 3)
        pattern, shifted, drawer_pattern, drilled = _runner_patterns(cabinet, int(slide) if slide.is_integer() else slide)
        box_front = side_l.position[1]
        bottom = parts[f"{drawer}_bottom"]
        front, back, face = parts[f"{drawer}_front"], parts[f"{drawer}_back"], parts[f"{drawer}_face"]
        left, right = cabinet.drawer_uprights(drawer, max(side_l.bay, 0))
        joined = cabinet.drawer_bottom_of(drawer)
        if joined in ("groove", "rabbet"):      # the bottom lies in the walls: the box is as high as they are
            box_height, underside = side_l.size[2], side_l.position[2]
            axis_z = underside + min(SLIDE_AXIS, box_height / 2)
            _bottom_grooves(b, joined, bottom, (side_l, side_r, front, back))
        else:
            box_height = side_l.size[2] + bottom.size[2]
            underside = min(bottom.position[2], side_l.position[2])
            axis_z = bottom.position[2] + min(SLIDE_AXIS, box_height / 2)
        if runner is not None and runner.hole_height:
            axis_z = underside + runner.hole_height
        for n, y in enumerate(pattern):
            # Slides start at the drawer box front (behind inset fronts).
            y += box_front
            for carcass, inner, box_side, outer in ((parts[left], "X+", side_l, "X-"),
                                                    (parts[right], "X-", side_r, "X+")):
                b.plan.counts["slide_screw"] += 2 if runner is None or runner.mount == "side" else 1
                if not drilled:
                    continue
                carcass_y = y
                if carcass.role.startswith(("partition_", "upright_")) and inner == "X+":
                    carcass_y = shifted[n] + box_front
                b.face_hole(carcass, inner, [0.0, carcass_y, axis_z], "slide_carcass", slide_pilot[0],
                            _blind(slide_pilot[1], carcass.size[0]))
                if n < len(drawer_pattern):
                    b.face_hole(box_side, outer, [0.0, drawer_pattern[n] + box_front, axis_z],
                                "slide_drawer", slide_pilot[0], _blind(slide_pilot[1], box_side.size[0]))
        if runner is not None and runner.rear_hole and runner.rear_hole_in == "back":
            # A concealed runner hooking into the drawer back (Hettich, Grass): beside each side's inner face, up
            # from the drawer bottom's underside.
            diameter, inward, up, depth = runner.rear_hole
            end = back.position[1] + back.size[1]
            for k, x in enumerate((side_l.position[0] + side_l.size[0] + inward, side_r.position[0] - inward)):
                b.face_hole(back, "Y+", [x, end, bottom.position[2] + up], "slide_rear", diameter,
                            _blind(depth, back.size[1]), f"{drawer}-rear-{k}")
        elif runner is not None and runner.rear_hole:
            # Stage F: a concealed runner hooks into a hole in the rear end of each drawer side.
            diameter, inward, up, depth = runner.rear_hole
            for box_side, outer_x in ((side_l, side_l.position[0]), (side_r, side_r.position[0] + side_r.size[0])):
                x = outer_x + inward if box_side is side_l else outer_x - inward
                end = box_side.position[1] + box_side.size[1]
                b.face_hole(box_side, "Y+", [x, end, box_side.position[2] + up], "slide_rear", diameter,
                            _blind(depth, box_side.size[1]), f"{drawer}-rear")
        wall = side_l.size[2]
        heights = [wall / 2] if wall < 80 else [wall * 0.25, wall * 0.75]
        for box_side, outer, end in ((side_l, "X-", "-"), (side_r, "X+", "+")):
            for panel in (front, back):
                for k, dz in enumerate(heights):
                    joint = f"{drawer}-{panel.role}-{end}-{k}"
                    point = [box_side.position[0], panel.position[1] + panel.size[1] / 2, box_side.position[2] + dz]
                    b.face_hole(box_side, outer, point, "box_screw", BOX_SCREW[0], box_side.size[0], joint,
                                through=True, counter=BOX_SCREW[1])
                    edge = list(point)
                    edge[0] = panel.position[0] if end == "-" else panel.position[0] + panel.size[0]
                    b.face_hole(panel, f"X{end}", edge, "box_pilot", BOX_PILOT[0],
                                min(BOX_PILOT[1], panel.size[0] / 2), joint)
                    b.plan.counts["box_screw"] += 1
        inner_width = front.size[0]
        handle_points = front_handle_layout(cabinet, face)[0]
        for k, (fx, fz) in enumerate((fx, fz) for fx in (0.2, 0.8) for fz in (0.3, 0.7)):
            joint = f"{drawer}-face-{k}"
            x, z = _clear_of_handle(front, front.position[0] + inner_width * fx, front.position[2] + wall * fz,
                                    handle_points)
            point = [x, front.position[1] + front.size[1], z]
            b.face_hole(front, "Y+", point, "face_screw", BOX_SCREW[0], front.size[1], joint,
                        through=True, counter=BOX_SCREW[1])
            pilot = list(point)
            pilot[1] = face.position[1] + face.size[1]
            b.face_hole(face, "Y+", pilot, "face_pilot", FACE_PILOT[0], _blind(FACE_PILOT[1], face.size[1]), joint)
            b.plan.counts["face_screw"] += 1


def metal_box_holes(cabinet: Cabinet, slide: float) -> list[float]:
    """November 2026: the carcass screws of a metal drawer box's runner from the front, by its load (the heavy
    package's extra screws from the length it starts at)."""
    runner = cabinet.runner_system
    positions = list(runner.holes_for(slide))
    package = runner.box.package(cabinet.box_load, slide)
    if package is not None and package[0] > min(runner.box.loads()):
        positions += [y for y in runner.box.holes_for_heavy(slide) if y not in positions]
    return sorted(positions)


def _metal_box(b: _Builder, drawer: str) -> None:
    """November 2026: a drawer in a metal drawer box (``suppliers.BoxSystem``): the runner screws in the carcass
    ``carcass_row`` over the runners' underside, the front's connection holes and the gallery rail holes in its back
    face, the back holders' screws in the back's rear face. The metal sides are bought: no holes."""
    cabinet, parts = b.cabinet, b.parts
    runner = cabinet.runner_system
    box = runner.box
    side_l, side_r = parts[f"{drawer}_side_l"], parts[f"{drawer}_side_r"]
    face, back, bottom = parts[f"{drawer}_face"], parts[f"{drawer}_back"], parts[f"{drawer}_bottom"]
    height = cabinet.box_height_of(drawer)
    slide = round(side_l.size[1], 3)
    slide = int(slide) if float(slide).is_integer() else slide
    rail, box_front = side_l.position[2], side_l.position[1]
    left, right = cabinet.drawer_uprights(drawer, max(side_l.bay, 0))
    positions = metal_box_holes(cabinet, slide)
    if not runner.holes_for(slide):
        b.issue("box_holes", tr("{system}: the catalogue gives no screw positions for {length} mm runners; set them "
                                "with the maker's template.", system=runner.title, length=f"{slide:g}"))
    for y in positions:
        for carcass, inner in ((parts[left], "X+"), (parts[right], "X-")):
            b.plan.counts["slide_screw"] += 1
            b.face_hole(carcass, inner, [0.0, box_front + y, rail + box.carcass_row], "slide_carcass",
                        runner.pilot[0], _blind(runner.pilot[1], carcass.size[0]))
    # The front: the connection pieces and the gallery rails, symmetric about the bay's middle.
    inside = side_r.position[0] + side_r.size[0] - side_l.position[0]
    middle = side_l.position[0] + inside / 2
    back_face = face.position[1] + face.size[1]
    low, high = face.position[2], face.position[2] + face.size[2]
    rows = [("box_front", box.front_spacing, box.front_hole, z) for z in box.front_holes]
    rows += [("box_gallery", box.gallery_spacing, box.gallery_hole, z) for z in (height.gallery if height else ())]
    for purpose, spacing, (diameter, depth), up in rows:
        z = rail + up
        if not low + diameter / 2 - 1e-6 <= z <= high - diameter / 2 + 1e-6:
            b.issue("box_front", tr("{part}: the front is too low for the {system} connection {height} mm over the "
                                    "runners: make it higher or set its holes by hand.", part=face.display_name,
                                    system=runner.title, height=f"{up:g}"), face.role)
            continue
        for k, x in enumerate((middle - (inside - spacing) / 2, middle + (inside - spacing) / 2)):
            b.face_hole(face, "Y+", [x, back_face, z], purpose, diameter, _blind(depth, face.size[1]),
                        f"{drawer}-{purpose}-{up:g}-{k}")
    # The back holders: screwed into the back's rear face near its ends.
    rear = back.position[1] + back.size[1]
    top = bottom.position[2] + bottom.size[2]
    for up in box.back_holes:
        if up > back.size[2] - box.back_hole[0]:
            continue
        for k, x in enumerate((back.position[0] + box.back_hole_in, back.position[0] + back.size[0] - box.back_hole_in)):
            b.face_hole(back, "Y+", [x, rear, top + up], "box_back", box.back_hole[0],
                        _blind(box.back_hole[1], back.size[1]), f"{drawer}-box_back-{up:g}-{k}")
            b.plan.counts["box_back_screw"] += 1


def _bottom_grooves(b: _Builder, joined: str, bottom: CabinetPart, walls: tuple) -> None:
    """The groove (or the rabbet at the lower edge) in the inner face of each drawer wall that holds the bottom."""
    depth = b.cabinet.bottom_joint_depth(joined)
    z0 = bottom.position[2]
    z1 = z0 + bottom.size[2] + (BACK_GROOVE_WIDTH_PLAY if joined == "groove" else 0.0)
    side_l, side_r, front, back = walls
    for part, face in ((side_l, "X+"), (side_r, "X-"), (front, "Y+"), (back, "Y-")):
        index = AXIS_INDEX[face[0]]
        low = [0.0, 0.0, z0 - part.position[2]]
        high = [part.size[0], part.size[1], z1 - part.position[2]]
        if face[1] == "+":
            low[index] = part.size[index] - depth
        else:
            high[index] = depth
        b.plan.grooves.append(Groove(part.role, face, tuple(_round_mm(v) for v in low),
                                     tuple(_round_mm(v) for v in high), "drawer_bottom"))
        b.plan.counts["groove"] += 1


def _clear_of_handle(front: CabinetPart, x: float, z: float,
                     handle_points: list[tuple[float, float]]) -> tuple[float, float]:
    """A front screw position that keeps its countersink clear of the handle screw holes (moved only when needed)."""
    limit = (BOX_SCREW[1][0] + HANDLE_CLEARANCE) / 2 + 2.5

    def clear(px: float, pz: float) -> bool:
        return all(math.dist((px, pz), point) >= limit for point in handle_points)

    if clear(x, z):
        return x, z
    edge = BOX_SCREW[1][0] / 2 + 2
    x0, x1 = front.position[0] + edge, front.position[0] + front.size[0] - edge
    z0, z1 = front.position[2] + edge, front.position[2] + front.size[2] - edge
    hx, hz = min(handle_points, key=lambda point: math.dist((x, z), point))
    below, left = (z <= hz), (x <= hx)
    candidates = [(x, hz - limit if below else hz + limit), (x, hz + limit if below else hz - limit),
                  (hx - limit if left else hx + limit, z), (hx + limit if left else hx - limit, z)]
    for px, pz in candidates:
        if x0 <= px <= x1 and z0 <= pz <= z1 and clear(px, pz):
            return round(px, 1), round(pz, 1)
    return x, z         # no room: the collision check reports it
