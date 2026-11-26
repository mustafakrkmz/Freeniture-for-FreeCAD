from collections import defaultdict
import math

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import (
    AXIS_INDEX, CONNECTORS, MIN_WALL, POCKET_ANGLE, SYSTEM_LINE, drilling_plan, face_view, hole_signature,
    joint_positions,
)
from mobilya.domain.hardware import hardware
from mobilya.domain.presets import PRESETS

CONFIGS = [(preset.key, preset.cabinet(connector=connector), preset.elevation)
           for preset in PRESETS for connector in CONNECTORS]


def parts_of(cabinet):
    return {p.role: p for p in cabinet.parts()}


def global_point(part, local):
    return tuple(part.position[i] + local[i] for i in range(3))


def end_point(hole):
    return tuple(hole.origin[i] + hole.direction[i] * hole.depth for i in range(3))


@pytest.mark.parametrize("key, cabinet, elevation", CONFIGS, ids=[f"{k}-{c.connector}" for k, c, _ in CONFIGS])
def test_every_hole_starts_on_its_face_and_stays_in_the_panel(key, cabinet, elevation):
    plan = drilling_plan(cabinet, elevation)
    parts = parts_of(cabinet)
    assert plan.holes
    for hole in plan.holes:
        part = parts[hole.role]
        axis = AXIS_INDEX[hole.face[0]]
        plane = 0.0 if hole.face[1] == "-" else part.size[axis]
        assert hole.origin[axis] == pytest.approx(plane), hole
        assert math.isclose(math.hypot(*hole.direction), 1, abs_tol=1e-6)
        end = end_point(hole)
        for i in range(3):
            assert -1e-6 <= end[i] <= part.size[i] + 1e-6, (hole, end)
        if hole.angled:
            continue
        inward = hole.direction[axis] * (1 if hole.face[1] == "-" else -1)
        assert inward == 1
        if hole.face[0] == part.thickness_axis and not hole.through:
            assert hole.depth <= part.size[axis] - MIN_WALL + 1e-6, hole
        if hole.through:
            assert hole.depth == pytest.approx(part.size[axis])


@pytest.mark.parametrize("key, cabinet, elevation", CONFIGS, ids=[f"{k}-{c.connector}" for k, c, _ in CONFIGS])
def test_mating_holes_share_one_axis(key, cabinet, elevation):
    plan = drilling_plan(cabinet, elevation)
    parts = parts_of(cabinet)
    joints = defaultdict(list)
    for hole in plan.holes:
        if hole.joint:
            joints[hole.joint].append(hole)
    pairs = {("dowel_edge", "dowel_face"), ("cam_channel", "cam_bolt"), ("confirmat_through", "confirmat_pilot"),
             ("box_screw", "box_pilot"), ("face_screw", "face_pilot")}
    checked = 0
    for holes in joints.values():
        by_purpose = {h.purpose: h for h in holes}
        for first, second in pairs:
            if first in by_purpose and second in by_purpose:
                a, b = by_purpose[first], by_purpose[second]
                # The second hole starts where the first one meets the mating panel.
                start_b = global_point(parts[b.role], b.origin)
                if a.through:
                    meet = global_point(parts[a.role], end_point(a))
                else:
                    meet = global_point(parts[a.role], a.origin)
                assert meet == pytest.approx(start_b, abs=1e-6), (a, b)
                checked += 1
    # Their holes are not on one axis (a Cabineo's screw runs across its pocket: tests/test_cabineo.py checks it).
    connectors = cabinet.connector not in ("pocket", "angle", "cabineo")
    assert checked > 0 or not connectors


def test_hinge_plates_centre_on_their_cups():
    cabinet = Cabinet(width=600, height=820, plinth_height=100, door_count=1, hinge_side="right", shelf_count=1)
    plan = drilling_plan(cabinet)
    parts = parts_of(cabinet)
    cups = [h for h in plan.holes if h.purpose == "hinge_cup"]
    assert len(cups) == 2
    for cup in cups:
        plates = [h for h in plan.holes if h.purpose == "hinge_plate" and h.joint == cup.joint]
        assert {p.role for p in plates} == {"right"} and len(plates) == 2
        cup_z = global_point(parts["door_1"], cup.origin)[2]
        assert sum(p.origin[2] for p in plates) / 2 == pytest.approx(cup_z)
        assert all(p.origin[1] == SYSTEM_LINE for p in plates)
        # Right hinge: cup 22.5 mm from the door's right edge.
        assert cup.origin[0] == pytest.approx(parts["door_1"].size[0] - 22.5)


def test_left_and_right_sides_are_mirror_drilled():
    for preset in PRESETS:
        cabinet = preset.cabinet()
        if cabinet.is_corner or cabinet.bay_shelves:   # not symmetric: one side, or different bays
            continue
        plan = drilling_plan(cabinet, preset.elevation)
        def pattern(role):
            return sorted((h.purpose, h.origin[1], h.origin[2], h.diameter) for h in plan.holes
                          if h.role == role and h.purpose not in ("hinge_plate", "confirmat_through"))
        assert pattern("left") == pattern("right"), preset.key


def test_presets_have_no_unresolved_collisions():
    for preset in PRESETS:
        for connector in CONNECTORS:
            plan = drilling_plan(preset.cabinet(connector=connector), preset.elevation)
            assert not [i for i in plan.issues if i.code in ("collision", "outside")], (preset.key, plan.issues)


def test_wardrobe_hinge_moves_off_the_shelf_and_the_pins_stay():
    # The middle hinge used to sit at the shelf; it moves off it, so the pins keep the system line.
    cabinet = PRESETS[6].cabinet()
    plan = drilling_plan(cabinet)
    assert not any(i.code in ("pin_moved", "hinge_board") for i in plan.issues)
    pins = [h for h in plan.holes if h.purpose == "shelf_pin" and h.role == "left"]
    assert len(pins) == 2 and {p.origin[2] for p in pins} == {parts_of(cabinet)["shelf_01"].position[2] - 4}
    assert sorted(p.origin[1] for p in pins)[0] == SYSTEM_LINE


def test_pin_moves_away_from_a_hinge_plate_without_moving_the_shelf():
    # Four shelves in a 500 mm TV unit leave a hinge no room off the shelves: the pin moves instead.
    cabinet = next(p for p in PRESETS if p.key == "tv_unit").cabinet(shelf_count=4)
    plan = drilling_plan(cabinet)
    assert any(i.code == "pin_moved" for i in plan.issues)
    rows = (SYSTEM_LINE, cabinet.interior_depth - SYSTEM_LINE)
    pins = [h for h in plan.holes if h.purpose == "shelf_pin" and h.role == "left"]
    moved = [h for h in pins if h.origin[1] not in rows]
    assert moved and all(min(abs(h.origin[1] - row) for row in rows) == 32 for h in moved)
    shelf_heights = {p.position[2] - 4 for p in cabinet.parts() if p.group == "shelf"}
    assert {h.origin[2] for h in plan.holes if h.purpose == "shelf_pin" and h.role == "left"} <= \
        {round(z * 2) / 2 for z in shelf_heights}


def test_joint_positions():
    assert joint_positions("minifix", 552) == [50, 502]
    assert joint_positions("minifix", 1400) == [50, 483.5, 916.5, 1350]
    assert joint_positions("dowel", 552) == [50, 163, 276, 389, 502]
    assert joint_positions("confirmat", 552) == [50, 276, 502]
    for kind, spacing in (("minifix", 600), ("confirmat", 250), ("dowel", 150), ("pocket", 200)):
        for length in (300, 552, 800, 2200):
            positions = joint_positions(kind, length)
            assert positions[0] == 50 and positions[-1] == length - 50
            assert max(b - a for a, b in zip(positions, positions[1:])) <= spacing + 0.5
    assert joint_positions("minifix", 100) == [50]
    assert joint_positions("dowel", 100) == [34, 66]


def test_connector_counts_match_holes_and_hardware():
    for connector, hole, item in (("minifix", "cam_housing", "Minifix 15 (eksantrik + cıvata)"),
                                  ("confirmat", "confirmat_pilot", "Konfirmat vida 7×50"),
                                  ("dowel", "dowel_face", "Kavela Ø8×30"),
                                  ("pocket", "pocket", "Cep vidası 4×30 (kaba diş)")):
        cabinet = Cabinet(plinth_height=100, height=820, connector=connector)
        plan = drilling_plan(cabinet)
        holes = sum(1 for h in plan.holes if h.purpose == hole)
        found = {i.name: i.quantity for i in hardware(cabinet, plan)}
        assert found[item] == holes > 0


def test_pocket_holes_are_15_degrees_and_exit_at_the_edge_centre():
    cabinet = Cabinet(connector="pocket")
    plan = drilling_plan(cabinet)
    pockets = [h for h in plan.holes if h.purpose == "pocket"]
    assert pockets and all(h.angled for h in pockets)
    bottom = parts_of(cabinet)["bottom"]
    for hole in (h for h in pockets if h.role == "bottom"):
        assert hole.face == "Z-"   # hidden underside
        angle = math.degrees(math.asin(abs(hole.direction[2])))
        assert angle == pytest.approx(POCKET_ANGLE)
        # Extending the drill axis reaches the end face exactly at mid-thickness.
        t = (0 - hole.origin[0]) / hole.direction[0] if hole.origin[0] < bottom.size[0] / 2 else \
            (bottom.size[0] - hole.origin[0]) / hole.direction[0]
        assert hole.origin[2] + t * hole.direction[2] == pytest.approx(bottom.size[2] / 2, abs=1e-3)


def test_fixed_shelves_are_jointed_not_pinned():
    pinned = drilling_plan(Cabinet(shelf_count=2))
    fixed = drilling_plan(Cabinet(shelf_count=2, shelf_support="fixed"))
    assert any(h.purpose == "shelf_pin" for h in pinned.holes)
    assert not any(h.purpose.startswith("shelf_pin") for h in fixed.holes)
    assert any(h.role == "shelf_01" and h.purpose == "cam_housing" for h in fixed.holes)
    assert fixed.counts["minifix"] == pinned.counts["minifix"] + 2 * 2 * 2
    assert "Raf pimi Ø5" not in {i.name for i in hardware(Cabinet(shelf_count=2, shelf_support="fixed"))}


def test_pin_adjustment_steps_stay_inside_the_shelf_zone():
    cabinet = Cabinet(height=2000, shelf_count=4, shelf_pin_steps=3)
    plan = drilling_plan(cabinet)
    zs = sorted({h.origin[2] for h in plan.holes if h.role == "left" and h.purpose.startswith("shelf_pin")})
    assert zs[0] > 18 and zs[-1] < 2000 - 18 - 18
    none = drilling_plan(Cabinet(height=2000, shelf_count=4, shelf_pin_steps=0))
    assert not any(h.purpose == "shelf_pin_adjust" for h in none.holes)
    assert sum(1 for h in none.holes if h.purpose == "shelf_pin") == 4 * 2 * 2


def test_handle_heights_follow_cabinet_type():
    base = drilling_plan(Cabinet(height=820, plinth_height=100, door_count=1, shelf_count=1))
    wall = drilling_plan(Cabinet(height=720, depth=320, door_count=1), elevation=1450)
    tall = drilling_plan(Cabinet(height=2200, depth=600, door_count=2, shelf_count=1, plinth_height=80))
    def handle_z(plan, role="door_1"):
        return sorted(h.origin[2] for h in plan.holes if h.purpose == "handle" and h.role == role)
    door_h = 820 - 100 - 3
    assert handle_z(base) == [door_h - 60 - 128, door_h - 60]
    assert handle_z(wall) == [60, 188]
    assert sum(handle_z(tall)) / 2 == pytest.approx(1000 - 80 - 1.5)
    knob = drilling_plan(Cabinet(door_count=1, handle_spacing=0))
    assert len([h for h in knob.holes if h.purpose == "handle"]) == 1
    tiny = drilling_plan(Cabinet(width=600, height=300, depth=300, shelf_count=0, drawer_count=1,
                                 handle_spacing=640))
    assert any(i.code == "handle_fit" for i in tiny.issues)


def test_thin_panels_are_reported():
    plan = drilling_plan(Cabinet(panel_thickness=12, back_thickness=4, door_count=1, front_thickness=12))
    codes = {i.code for i in plan.issues}
    assert {"minifix_thin", "door_thin", "edge_burst"} <= codes


def test_inner_doors_without_a_side_are_refused_not_drilled_into_air():
    # A middle door would have no side or partition to hinge on: such a cabinet is not built.
    with pytest.raises(ValueError):
        Cabinet(width=1200, door_count=3)


def test_face_views_are_never_mirrored():
    cabinet = Cabinet(door_count=2, drawer_count=1, drawer_height=180, plinth_height=80, height=800)
    plan = drilling_plan(cabinet)
    for role in plan.roles():
        for view in plan.face_views(role):
            u = [0, 0, 0]
            v = [0, 0, 0]
            u[AXIS_INDEX[view.u_axis]] = -1 if view.flip_u else 1
            v[AXIS_INDEX[view.v_axis]] = 1
            cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            outward = 1 if view.face[1] == "+" else -1
            assert cross[AXIS_INDEX[view.face[0]]] == outward, (role, view.face)
            for x, y, hole in view.points:
                assert -1e-6 <= x <= view.width + 1e-6 and -1e-6 <= y <= view.height + 1e-6
            if "Z" in (view.u_axis, view.v_axis):
                assert view.v_axis == "Z" and view.edges["top"] == "üst"


def test_face_names_are_plain_language():
    cabinet = Cabinet(door_count=1)
    parts = parts_of(cabinet)
    assert face_view(cabinet, parts["left"], "X+", []).name == "Sağ yüz (iç)"
    assert face_view(cabinet, parts["left"], "X-", []).name == "Sol yüz (dış)"
    assert face_view(cabinet, parts["door_1"], "Y-", []).name == "Ön yüz (dış, görünen)"
    assert face_view(cabinet, parts["bottom"], "X-", []).name == "Sol kenar"


def test_signature_tracks_drilling_changes():
    a = hole_signature(drilling_plan(Cabinet()))
    assert a == hole_signature(drilling_plan(Cabinet()))
    assert a != hole_signature(drilling_plan(Cabinet(connector="dowel")))
    assert a != hole_signature(drilling_plan(Cabinet(width=900)))


@pytest.mark.parametrize("kwargs, message", [
    ({"connector": "glue"}, "Bağlantı"), ({"shelf_support": "magnets"}, "Raf tipi"),
    ({"shelf_pin_steps": 9}, "ayar"), ({"handle_spacing": 100}, "Kulp"), ({"model_holes": "yes"}, "model_holes"),
])
def test_invalid_drilling_options(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Cabinet(**kwargs)
