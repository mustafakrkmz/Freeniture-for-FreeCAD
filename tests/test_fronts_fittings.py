"""Stage B: front fit, framed doors, hinge angles, handle types and legs — geometry, holes, hardware, cut sizes."""
from dataclasses import asdict, replace
import itertools

import pytest

from mobilya.domain.cabinet import (
    BASE_TYPES, DOOR_OVERLAYS, EDGE_PROFILE_HEIGHT, FRAME_GROOVE, HANDLE_TYPES, PARAMETERS, SHELF_BACK_PLAY,
    SHELF_FRONT_SETBACK, Cabinet, from_native,
)
from mobilya.domain.drilling import (
    HINGE_CUP, HINGE_CUP_DISTANCE, LEG_EDGE, LEG_INSET, SYSTEM_LINE, drilling_plan, hinge_edge,
)
from mobilya.domain.fittings import fitting_signature, fittings
from mobilya.domain.hardware import drilling_notes, hardware, hinge_key
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services.cutlist import from_model
from tests.helpers import fake_model
from tests.test_cabinet_features import inside_envelope, overlapping


def parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def holes(cabinet, purpose, elevation=0.0):
    return [h for h in drilling_plan(cabinet, elevation).holes if h.purpose == purpose]


def quantities(cabinet):
    return {item.key: item.quantity for item in hardware(cabinet)}


def global_point(part, origin):
    return tuple(part.position[i] + origin[i] for i in range(3))


# --- front fit ---------------------------------------------------------------------------------
@pytest.mark.parametrize("overlay, edge", [("full", 1.5), ("half", 10.5), ("inset", 21.0)])
def test_door_edges_follow_the_front_fit(overlay, edge):
    cabinet = Cabinet(width=800, height=720, door_count=2, door_overlay=overlay)
    door_1, door_2 = parts(cabinet)["door_1"], parts(cabinet)["door_2"]
    assert door_1.position[0] == pytest.approx(edge) and door_1.position[2] == pytest.approx(edge)
    assert door_2.position[0] + door_2.size[0] == pytest.approx(800 - edge)
    assert door_1.position[2] + door_1.size[2] == pytest.approx(720 - edge)
    assert door_2.position[0] - (door_1.position[0] + door_1.size[0]) == pytest.approx(3)   # the gap stays
    assert cabinet.overlay == pytest.approx({"full": 16.5, "half": 7.5, "inset": -3}[overlay])


def test_inset_fronts_sit_inside_and_push_the_interior_back():
    cabinet = Cabinet(width=600, height=820, plinth_height=100, door_count=1, shelf_count=1, drawer_count=1,
                      drawer_height=170, drawer_position="top", door_overlay="inset")
    p = parts(cabinet)
    assert cabinet.outer_size == (600, 560, 820)            # nothing in front of the carcass
    assert p["door_1"].position[1] == 0 and p["drawer_1_face"].position[1] == 0
    for role in ("drawer_1_side_l", "drawer_1_bottom"):
        assert p[role].position[1] == 18, role
    # The fixed middle panel shows between the fronts: flush with the carcass front like the top and the bottom.
    assert p["divider"].position[1] == 0 and p["divider"].size[1] == 560 - 8
    # A shelf on pins starts behind the fronts (no shelf inset by default) and stops SHELF_BACK_PLAY short of the back.
    assert p["shelf_01"].position[1] == 18
    assert p["shelf_01"].size[1] == 560 - 8 - 18 - SHELF_BACK_PLAY
    # With the shelf inset of the cabinets made before October 2026 it stands SHELF_FRONT_SETBACK further back.
    older = parts(replace(cabinet, shelf_inset=SHELF_FRONT_SETBACK))["shelf_01"]
    assert older.position[1] == 18 + SHELF_FRONT_SETBACK
    assert older.size[1] == 560 - 8 - 18 - SHELF_FRONT_SETBACK - SHELF_BACK_PLAY
    # Door between the bottom panel and the divider, drawer between the divider and the top, 3 mm all round.
    divider = p["divider"]
    assert p["door_1"].position[2] == pytest.approx(100 + 18 + 3)
    assert p["door_1"].position[2] + p["door_1"].size[2] == pytest.approx(divider.position[2] - 3)
    assert p["drawer_1_face"].position[2] == pytest.approx(divider.position[2] + 18 + 3)
    assert p["drawer_1_face"].position[2] + p["drawer_1_face"].size[2] == pytest.approx(820 - 18 - 3)
    # The slide is chosen for the shorter inside depth: 560 − 8 − 10 − 18 = 524 → 500.
    assert cabinet.drawer_slide_length_resolved == 500
    assert Cabinet(drawer_count=3, shelf_count=0, depth=500).drawer_slide_length_resolved == 450
    assert Cabinet(drawer_count=3, shelf_count=0, depth=500, door_overlay="inset").drawer_slide_length_resolved == 450
    assert overlapping(cabinet.parts()) == []


def test_inset_moves_hinge_plates_and_slides_back_by_the_front_thickness():
    full = Cabinet(door_count=1, door_overlay="full")
    inset = Cabinet(door_count=1, door_overlay="inset")
    assert {h.origin[1] for h in holes(full, "hinge_plate")} == {SYSTEM_LINE}
    assert {h.origin[1] for h in holes(inset, "hinge_plate")} == {SYSTEM_LINE + 18}
    drawers = dict(width=600, height=720, shelf_count=0, drawer_count=2)
    slide_y = lambda c: sorted({h.origin[1] for h in holes(c, "slide_carcass")})   # noqa: E731
    assert slide_y(Cabinet(**drawers, door_overlay="inset")) == [y + 18 for y in slide_y(Cabinet(**drawers))]


def test_half_overlay_drawer_fronts_and_validation():
    cabinet = Cabinet(width=600, height=720, shelf_count=0, drawer_count=3, door_overlay="half")
    faces = [p for p in cabinet.parts() if p.role.endswith("_face")]
    assert all(f.position[0] == pytest.approx(10.5) for f in faces)
    assert faces[0].position[2] == pytest.approx(10.5) and faces[-1].position[2] + faces[-1].size[2] == \
        pytest.approx(720 - 10.5)
    with pytest.raises(ValueError, match="bindirme"):
        Cabinet(door_overlay="flush")
    with pytest.raises(ValueError, match="Gömme"):
        Cabinet(depth=70, back_thickness=8, door_count=1, door_overlay="inset")


# --- framed doors --------------------------------------------------------------------------------
def test_framed_door_parts_and_cut_sizes():
    cabinet = Cabinet(width=600, height=820, plinth_height=100, door_count=1, door_style="framed",
                      front_thickness=20, frame_width=60, frame_panel_thickness=6)
    p = parts(cabinet)
    leaf = cabinet.door_leaves()[0]
    assert leaf.size == pytest.approx((597, 20, 717)) and leaf.framed
    assert "door_1" not in p
    assert set(leaf.part_roles()) <= set(p)
    assert p["door_1_stile_l"].size == pytest.approx((60, 20, 717))
    assert p["door_1_stile_r"].position[0] + 60 == pytest.approx(leaf.position[0] + 597)
    # Butt joint (October 2026): the rails sit between the stiles on dowels; the panel stops 1 mm short of each
    # groove bottom.
    assert p["door_1_rail_b"].size == pytest.approx((597 - 120, 20, 60))
    assert p["door_1_rail_b"].position[0] == pytest.approx(leaf.position[0] + 60)
    assert p["door_1_rail_t"].position[2] == pytest.approx(leaf.position[2] + 717 - 60)
    assert p["door_1_panel"].size == pytest.approx((597 - 120 + 18, 6, 717 - 120 + 18))
    assert p["door_1_panel"].position[1] == pytest.approx(-20 + 7)              # centred in the frame
    assert cabinet.door_size == pytest.approx((597, 717))
    rows = {r.role: r for r in from_model(fake_model(cabinet))}
    assert (rows["door_1_stile_l"].length, rows["door_1_stile_l"].width) == (717, 60)
    assert (rows["door_1_rail_b"].cut_length, rows["door_1_rail_b"].cut_width) == (477, 60)
    assert rows["door_1_panel"].thickness == 6 and rows["door_1_panel"].grain == "length"
    assert all(r.band_length == r.band_width == 0 for r in rows.values() if r.role.startswith("door_1"))
    assert overlapping(cabinet.parts()) == []


def test_framed_door_holes_go_into_the_stiles():
    cabinet = Cabinet(width=600, door_count=1, hinge_side="right", door_style="framed", handle_spacing=160)
    plan = drilling_plan(cabinet)
    cups = [h for h in plan.holes if h.purpose == "hinge_cup"]
    handles = [h for h in plan.holes if h.purpose == "handle"]
    assert {h.role for h in cups} == {"door_1_stile_r"} and len(cups) == 2
    assert all(h.origin[0] == pytest.approx(60 - 22.5) for h in cups)
    assert {h.role for h in handles} == {"door_1_stile_l"} and {h.origin[0] for h in handles} == {40}
    assert not plan.issues


def test_framed_door_checks():
    with pytest.raises(ValueError, match="ince"):
        Cabinet(door_count=1, door_style="framed", front_thickness=12, frame_panel_thickness=8)
    with pytest.raises(ValueError, match="Çerçeve genişliği"):
        Cabinet(door_count=1, door_style="framed", frame_width=20)
    with pytest.raises(ValueError, match="çok küçük"):
        Cabinet(width=200, height=200, door_count=1, door_style="framed", frame_width=80)
    with pytest.raises(ValueError, match="Ø35"):         # the hinge cup would run off a 40 mm stile
        Cabinet(door_count=2, door_style="framed", frame_width=40)
    # 43 mm holds the cup but the cup opens the panel groove: drilled and reported; 53 mm keeps 3 mm to the groove.
    assert {"cup_stile"} & {i.code for i in drilling_plan(Cabinet(door_count=2, door_style="framed",
                                                                  frame_width=43)).issues}
    assert not {"cup_stile"} & {i.code for i in drilling_plan(Cabinet(door_count=2, door_style="framed",
                                                                      frame_width=53)).issues}
    # Slab settings do not matter while there are no framed doors.
    assert Cabinet(frame_width=20, door_style="framed").parts()


# --- hinges --------------------------------------------------------------------------------------
@pytest.mark.parametrize("angle", [95, 110, 165])
def test_hinge_angle_sets_the_cup_distance(angle):
    cabinet = Cabinet(width=600, door_count=1, hinge_angle=angle)
    expected = HINGE_CUP / 2 + HINGE_CUP_DISTANCE[angle]
    assert hinge_edge(angle) == expected
    assert {h.origin[0] for h in holes(cabinet, "hinge_cup")} == {expected}
    assert any(f"{expected:g} mm".replace(".", ",") in note for note in drilling_notes(cabinet))   # Turkish
    with pytest.raises(ValueError, match="açısı"):
        Cabinet(hinge_angle=120)


def test_hinge_type_follows_the_fit_and_keeps_the_old_price_key():
    assert hinge_key(Cabinet(door_count=1)) == "hinge_35_full_overlay"
    assert hinge_key(Cabinet(door_count=1, door_overlay="half", hinge_angle=165)) == "hinge_35_half_overlay_165"
    assert hinge_key(Cabinet(door_count=1, door_overlay="inset", handle_type="push")) == "hinge_35_inset_push"
    names = {i.key: i.name for i in hardware(Cabinet(door_count=1, door_overlay="inset", hinge_angle=95))}
    assert names["hinge_35_inset_95"] == "Menteşe Ø35 kap, Gömme, tam kıvrık kol (gömme), 95° (montaj tabanı dahil)"


# --- handles -------------------------------------------------------------------------------------
def test_handle_types_drill_count_and_model():
    base = dict(width=600, height=720, door_count=1, drawer_count=2, drawer_height=150, shelf_count=1)
    bar, knob = Cabinet(**base), Cabinet(**base, handle_type="knob")
    profile, push = Cabinet(**base, handle_type="profile"), Cabinet(**base, handle_type="push")
    assert len(holes(bar, "handle")) == 2 * 3 and quantities(bar)["handle_128"] == 3
    assert len(holes(knob, "handle")) == 3 and quantities(knob)["knob"] == 3 and knob.handle_spacing == 0
    for cabinet in (profile, push):
        assert not holes(cabinet, "handle")
        assert "handle_screw_m4" not in quantities(cabinet)
    assert {f.kind for f in fittings(bar)} == {"bar"} and len(fittings(bar)) == 3
    assert {f.kind for f in fittings(knob)} == {"knob"}
    assert {f.kind for f in fittings(profile)} == {"profile"} and len(fittings(profile)) == 3
    assert {f.kind for f in fittings(push)} == {"latch"} and len(fittings(push)) == 1


def test_bar_handle_stands_on_its_holes():
    cabinet = Cabinet(width=600, door_count=1, handle_spacing=192)
    door = parts(cabinet)["door_1"]
    points = sorted(global_point(door, h.origin) for h in holes(cabinet, "handle"))
    handle, = fittings(cabinet)
    posts = [s for s in handle.solids if s.size[0] == 10]
    assert sorted((s.origin[0], s.origin[2]) for s in posts) == [(p[0], p[2]) for p in points]
    assert all(s.origin[1] == door.position[1] and s.direction == (0, -1, 0) for s in posts)
    (low, high) = handle.bounds()
    assert high[1] == door.position[1] and low[1] == door.position[1] - 32
    assert high[2] - low[2] == pytest.approx(192 + 2 * 12)                      # vertical bar on a door


def test_edge_profile_replaces_the_top_of_every_front():
    plain = Cabinet(width=600, height=720, shelf_count=0, drawer_count=3)
    profiled = Cabinet(width=600, height=720, shelf_count=0, drawer_count=3, handle_type="profile")
    for a, b in zip((p for p in plain.parts() if p.group == "front"), (p for p in profiled.parts() if p.group == "front")):
        assert b.size[2] == pytest.approx(a.size[2] - EDGE_PROFILE_HEIGHT) and b.position == a.position
        fitting = next(f for f in fittings(profiled) if f.host == b.role)
        low, high = fitting.bounds()
        assert low[2] == pytest.approx(b.position[2] + b.size[2]) and high[2] == pytest.approx(a.position[2] + a.size[2])
        assert (low[0], high[0]) == pytest.approx((b.position[0], b.position[0] + b.size[0]))
    found = quantities(profiled)
    assert found["edge_profile_597"] == 3 and "door_bumper" in found
    rows = {r.role: r for r in from_model(fake_model(profiled))}
    assert rows["drawer_1_face"].length == 597 and rows["drawer_1_face"].width == pytest.approx(237 - 20)


def test_push_to_open_latch_holes_hardware_and_body():
    cabinet = Cabinet(width=800, height=720, depth=320, door_count=2, shelf_count=2, handle_type="push",
                      drawer_count=0)
    plates = holes(cabinet, "latch_plate")
    assert {h.role for h in plates} == {"top"} and len(plates) == 4
    assert sorted({h.origin[1] for h in plates}) == [SYSTEM_LINE, SYSTEM_LINE + 32]
    found = quantities(cabinet)
    assert found["push_latch"] == 2 and "door_bumper" not in found
    assert found[hinge_key(cabinet)] == 4 and hinge_key(cabinet).endswith("_push")
    top = parts(cabinet)["top"]
    for latch in fittings(cabinet):
        low, high = latch.bounds()
        assert high[2] == pytest.approx(top.position[2])                         # hangs under the top
        assert low[1] == pytest.approx(0)                                        # plunger touches the door
    drawers = Cabinet(width=600, height=720, shelf_count=0, drawer_count=3, handle_type="push")
    assert quantities(drawers)["push_drawer"] == 3 and not fittings(drawers)


def test_legacy_knob_spec_and_native_values_still_work():
    assert Cabinet(handle_spacing=0).handle_type == "knob"
    assert Cabinet(handle_type="profile", handle_spacing=128).handle_spacing == 0
    with pytest.raises(ValueError, match="Kulp"):
        Cabinet(handle_type="ring")
    # A v0.5 model has none of the new native properties: it opens with the v0.5 behaviour.
    old = {prop: value for field, (prop, _) in PARAMETERS.items()
           if field not in ("base_type", "hinge_angle", "door_overlay", "door_style", "frame_width",
                            "frame_panel_thickness", "handle_type")
           for value in [getattr(Cabinet(door_count=1, handle_spacing=0), field)]}
    restored = from_native(old)
    assert restored == Cabinet(door_count=1, handle_type="knob")
    assert asdict(restored)["door_overlay"] == "full" and restored.base_type == "plinth"


# --- legs and levelling feet ---------------------------------------------------------------------
def test_legs_replace_the_plinth():
    cabinet = Cabinet(width=600, height=820, plinth_height=100, base_type="legs", door_count=1, shelf_count=1)
    p = parts(cabinet)
    assert "plinth" not in p
    for side in ("left", "right"):
        assert p[side].position[2] == 100 and p[side].size[2] == 720 - 18     # under the top (over the sides)
    assert p["bottom"].position[2] == 100 and cabinet.outer_size == (600, 578, 820)
    legs = fittings(cabinet)
    assert [f.kind for f in legs].count("leg") == 4
    for leg in (f for f in legs if f.kind == "leg"):
        low, high = leg.bounds()
        assert low[2] == pytest.approx(0) and high[2] == pytest.approx(100)
    centres = sorted((round(f.solids[0].origin[0], 1), round(f.solids[0].origin[1], 1))
                     for f in legs if f.kind == "leg")
    assert centres == [(LEG_INSET, LEG_EDGE), (LEG_INSET, 552 - LEG_EDGE),
                       (600 - LEG_INSET, LEG_EDGE), (600 - LEG_INSET, 552 - LEG_EDGE)]
    found = quantities(cabinet)
    assert found["leg_100"] == 4 and found["leg_screw_4x16"] == 16
    assert not holes(cabinet, "leveller_insert")
    assert overlapping(cabinet.parts()) == []


def test_wide_cabinet_gets_middle_legs_and_levellers_get_inserts():
    wide = Cabinet(width=1200, height=820, plinth_height=100, base_type="legs", door_count=2)
    assert [f.kind for f in fittings(wide)].count("leg") == 6
    feet = Cabinet(width=800, height=800, plinth_height=20, base_type="levellers", door_count=2)
    inserts = holes(feet, "leveller_insert")
    assert len(inserts) == 4 and {h.role for h in inserts} == {"bottom"} and {h.face for h in inserts} == {"Z-"}
    assert {h.diameter for h in inserts} == {10} and {h.depth for h in inserts} == {13}
    found = quantities(feet)
    assert found["leveller_m8"] == 4 and found["insert_m8"] == 4 and "leg_20" not in found
    assert not drilling_plan(feet).issues


@pytest.mark.parametrize("base, height, word", [("legs", 40, "60–250"), ("legs", 300, "60–250"),
                                                 ("levellers", 60, "8–40"), ("plinth_or_not", 100, "Alt")])
def test_base_height_ranges(base, height, word):
    with pytest.raises(ValueError, match=word):
        Cabinet(height=820, plinth_height=height, base_type=base)


# --- every combination ---------------------------------------------------------------------------
def test_every_front_handle_and_base_combination_builds_and_drills_cleanly():
    checked = 0
    for overlay, style, handle, base, angle in itertools.product(
            DOOR_OVERLAYS, ("slab", "framed"), HANDLE_TYPES, BASE_TYPES, (95, 165)):
        height = {"plinth": 100, "legs": 120, "plinth_legs": 120}[base]
        if handle == "gola" and overlay == "inset":
            continue                    # October 2026: the Gola profile takes overlay fronts (refused otherwise)
        for layout in (dict(door_count=2, shelf_count=1),
                       dict(door_count=1, shelf_count=1, drawer_count=1, drawer_height=170, drawer_position="top"),
                       dict(shelf_count=0, drawer_count=3)):
            cabinet = Cabinet(width=800, height=820, depth=560, plinth_height=height, base_type=base,
                              door_overlay=overlay, door_style=style, handle_type=handle, hinge_angle=angle,
                              front_thickness=20, **layout)
            assert overlapping(cabinet.parts()) == [], asdict(cabinet)
            inside_envelope(cabinet)
            plan = drilling_plan(cabinet)
            bad = [i.message for i in plan.issues if i.code in ("collision", "outside")]
            assert not bad, (asdict(cabinet), bad)
            items = fittings(cabinet, plan=plan)
            assert len({f.key for f in items}) == len(items)
            assert all(f.solids for f in items)
            checked += 1
    assert checked == 3 * 2 * 5 * 3 * 2 * 3 - 2 * 3 * 2 * 3      # Gola (October 2026) only on overlay fronts


def test_fitting_signature_tracks_placement_and_options():
    cabinet = Cabinet(width=600, height=720, door_count=1)
    same = fitting_signature(fittings(cabinet))
    assert same == fitting_signature(fittings(Cabinet(width=600, height=720, door_count=1)))
    assert same != fitting_signature(fittings(cabinet, elevation=1450))           # wall cabinet: handle lower
    assert same != fitting_signature(fittings(Cabinet(width=600, height=720, door_count=1, handle_type="knob")))


@pytest.mark.parametrize("key", ["shaker_base", "handleless_wall", "inset_sideboard", "profile_drawers"])
def test_new_presets_show_the_options(key):
    preset = PRESETS_BY_KEY[key]
    cabinet = preset.cabinet()
    plan = drilling_plan(cabinet, preset.elevation)
    assert not [i for i in plan.issues if i.code in ("collision", "outside")]
    assert fittings(cabinet, preset.elevation, plan)
    assert hardware(cabinet, plan)
