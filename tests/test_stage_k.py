"""Stage K: kitchen room, runs on walls, appliances (domain and services, no FreeCAD)."""
from dataclasses import asdict, replace
import json
import math

import pytest

from mobilya.domain.appliances import (
    DEFAULT_APPLIANCES, DEFAULTS_BY_KEY, ApplianceType, appliance_fittings, copy_key, kind_of, merge_types,
    unit_appliances,
)
from mobilya.domain.cabinet import NICHE_VENT_GAP, Cabinet, from_native
from mobilya.domain.checks import check
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.domain import kitchen
from mobilya.domain.layout import worktop_pieces
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.domain.production import part_code
from mobilya.domain.room import Opening, Room, Wall, new_opening, preset
from mobilya.services.kitchen import (
    RunStyle, TEMPLATES, appliance_rows, cutout_hosts, export_appliance_csv, findings, kitchen_template,
    placement_for, room_moves, unit_for, variants, with_cutout,
)
from mobilya.services.materials import Catalog, load_catalog, save_catalog
from tests.helpers import ROOT_CATALOG
from tests.test_cabinet_features import inside_envelope, overlapping

BASE = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)
TYPES = {a.key: a for a in DEFAULT_APPLIANCES}


def model(spec: Cabinet, placement: dict, name: str = "Cabinet", label: str = "") -> dict:
    return {"name": name, "label": label or name, "parameters": asdict(spec), "placement": placement}


# --- room ------------------------------------------------------------------------------
def test_shape_presets_ask_only_for_wall_lengths():
    single = preset("single")
    assert [w.length for w in single.walls] == [3600] and single.layout == "chain"
    l_room = preset("l", [3000])
    assert [w.length for w in l_room.walls] == [3000, 2400] and l_room.shape == "l"
    u_room = preset("u", [2000, 3000, 2000])
    frames = u_room.frames()
    assert [f.angle for f in frames] == [0, 270, 180]
    assert frames[1].start == (2000, 0) and frames[2].start == (2000, -3000) and frames[2].end == (0, -3000)
    closed = preset("closed", [3600, 2400, 3600, 2400])
    assert closed.joined(1) == (True, True) and closed.joined(4) == (True, True)
    assert closed.outline(4)[2] == pytest.approx(closed.outline(1)[3])          # the last corner is mitred too
    galley = preset("galley", [3000, 2800], galley_width=2200)
    first, second = galley.frames()
    assert second.angle == 180 and second.start == (2800, -2200) and second.end == (0, -2200)
    assert galley.joined(1) == (False, False)


def test_walls_meet_in_mitred_corners_at_any_angle():
    room = preset("l", [3000, 2400])
    assert room.outline(1) == [(0, 0), (3000, 0), (3200, 200), (0, 200)]
    assert room.outline(2) == [(3000, 0), (3000, -2400), (3200, -2400), (3200, 200)]
    angled = replace(room, walls=(room.walls[0], replace(room.walls[1], angle=135)))
    second = angled.frame(2)
    assert second.angle == pytest.approx(315) and second.direction == pytest.approx((math.sqrt(0.5), -math.sqrt(0.5)))
    outer_end_1, outer_start_2 = angled.outline(1)[2], angled.outline(2)[3]
    assert outer_end_1 == pytest.approx(outer_start_2)       # one mitre point
    # Both outer lines run at the wall thickness from the inner faces.
    assert angled.frame(1).local(*outer_end_1)[1] == pytest.approx(200)
    assert angled.frame(2).local(*outer_start_2)[1] == pytest.approx(200)


def test_openings_validate_and_take_sensible_defaults():
    room = preset("single", [3600])
    window = new_opening(room, "window", 1)
    assert (window.width, window.height, window.elevation, window.position) == (1200, 1200, 1000, 1200)
    door = new_opening(room, "door", 1, hinge="right", swing="out")
    assert door.elevation == 0 and door.name == "Kapı 1"
    marker = new_opening(room, "socket", 1, position=500)
    assert marker.span() == (460, 540) and marker.z_range(2600) == (1060, 1140)
    with pytest.raises(ValueError, match="sığmıyor"):
        Room(walls=(Wall(1000),), openings=(Opening(1, "window", 1, 500, 800, 1000, 900),))
    with pytest.raises(ValueError, match="duvardan yüksek"):
        Room(openings=(Opening(1, "window", 1, 100, 800, 1000, 2000),))
    with pytest.raises(ValueError, match="sığ olmalı"):
        Room(openings=(Opening(1, "niche", 1, 100, 500, 400, 1000, 250),))
    with pytest.raises(ValueError):
        Room(openings=(Opening(1, "door", 1, 100, 800, 2000), Opening(1, "window", 1, 1500, 800, 800, 900)))
    with pytest.raises(ValueError, match="180"):
        Wall(angle=180)


def test_room_json_round_trip_and_older_data():
    room = preset("u", [2400, 3000, 2400])
    room = room.with_opening(new_opening(room, "door", 2, hinge="right"))
    room = room.with_opening(new_opening(room, "column", 3, position=200, width=300, depth=250))
    text = json.dumps(room.to_json())
    assert Room.from_json(json.loads(text)) == room
    assert Room.from_json({"walls": [{"length": 2000}]}).walls[0].thickness == 200
    assert room.without_opening(1).next_opening_id() == 3      # ids are never reused while others remain


def test_door_swing_is_a_quarter_circle_into_the_room():
    room = preset("single", [3600])
    door = new_opening(room, "door", 1, position=1000, width=900, hinge="left")
    swing = room.door_swing(door, steps=4)
    assert swing[0] == (1000, 0) and swing[1] == (1900, 0) and swing[-1] == pytest.approx((1000, -900))
    out = replace(door, swing="out")
    assert all(y >= 0 for _, y in room.door_swing(out))


# --- appliance cabinets and slots ------------------------------------------------------
NICHES = {
    "base_oven": dict(width=600, niche_heights=(600,), niche_bottom=202, niche_appliances="oven_60", shelf_count=0,
                      **BASE),
    "tall_oven": dict(width=600, height=2170, depth=560, plinth_height=100, niche_heights=(600,), niche_bottom=820,
                      drawer_count=2, door_count=1, shelf_count=1, niche_appliances="oven_60"),
    "oven_microwave": dict(width=600, height=2170, depth=560, plinth_height=100, niche_heights=(600, 380),
                           niche_bottom=820, drawer_count=2, door_count=1, shelf_count=0,
                           niche_appliances="oven_60;microwave_38"),
    "fridge": dict(width=600, height=2170, depth=560, plinth_height=100, niche_heights=(1780,), niche_bottom=118,
                   niche_front="door", door_count=1, shelf_count=0, hinge_side="right", handle_spacing=96,
                   niche_appliances="fridge_builtin_178"),
    "fridge_freezer": dict(width=600, height=2170, depth=560, plinth_height=100, niche_heights=(1780,),
                           niche_bottom=118, niche_front="door", niche_split=700, door_count=1, shelf_count=0,
                           handle_spacing=96, niche_appliances="fridge_builtin_178"),
    "hood": dict(width=600, height=662, depth=320, niche_heights=(200,), niche_bottom=0, door_count=1, shelf_count=1,
                 niche_appliances="hood_integrated_60"),
}


@pytest.mark.parametrize("key", NICHES)
def test_appliance_cabinets_are_valid_and_do_not_overlap(key):
    spec = Cabinet(**NICHES[key])
    parts = spec.parts()
    assert overlapping(parts) == [] and len({p.role for p in parts}) == len(parts)
    inside_envelope(spec)
    plan = drilling_plan(spec)
    assert not [i for i in plan.issues if i.code not in ("pin_moved", "skipped")], plan.issues
    for fitting in fittings(spec):
        assert fitting.solids
    # Every niche keeps its clear height between the boards.
    boards = sorted((p for p in parts if p.role in ("bottom", "niche_floor", "niche_shelf", "niche_top", "top")),
                    key=lambda p: p.position[2])
    for low, high in spec.niche_levels():
        below = max(p.position[2] + p.size[2] for p in boards if p.position[2] + p.size[2] <= low + 1e-6) \
            if not spec.niche_open_bottom else 0.0
        above = min(p.position[2] for p in boards if p.position[2] >= high - 1e-6)
        assert below == pytest.approx(low) and above == pytest.approx(high)


def test_oven_niche_boards_leave_an_air_duct_and_the_back_stays_open():
    spec = Cabinet(**NICHES["tall_oven"])
    parts = {p.role: p for p in spec.parts()}
    assert parts["niche_floor"].size[1] == spec.depth - spec.back_thickness - NICHE_VENT_GAP
    low, high = spec.niche_levels()[0]
    assert parts["back"].position[2] + parts["back"].size[2] == pytest.approx(low)
    assert parts["back_upper"].position[2] == pytest.approx(high)
    # The drawers share the zone below the niche, the door covers the zone above it.
    faces = [p for p in parts.values() if p.role.endswith("_face")]
    assert len(faces) == 2 and max(f.position[2] + f.size[2] for f in faces) == pytest.approx(low - 1.5)
    assert parts["door_1"].position[2] == pytest.approx(high + 1.5)
    assert part_code("niche_floor") == "81" and part_code("back_upper") == "85" and part_code("appliance_front") == "86"


def test_base_oven_has_a_blind_panel_and_no_doors_above():
    spec = Cabinet(**{**NICHES["base_oven"], "door_count": 2, "shelf_count": 3})
    roles = {p.role for p in spec.parts()}
    assert spec.door_count == 0 and spec.shelf_count == 0 and "niche_top" not in roles
    assert "niche_blind" in roles and spec.has_fronts and spec.door_leaves() == []


def test_fridge_doors_cover_the_niche_and_hinge_on_the_carcass():
    spec = Cabinet(**NICHES["fridge_freezer"])
    leaves = spec.door_leaves()
    niche = [leaf for leaf in leaves if leaf.niche]
    # The doors over the niche keep their numbers (3, 4) whatever the doors above it do.
    assert [leaf.number for leaf in leaves] == [1, 3, 4] and len(niche) == 2
    assert niche[0].size[2] == pytest.approx(700 - 3) and all(l.hinge_side == spec.hinge_side for l in niche)
    plan = drilling_plan(spec)
    plates = {h.role for h in plan.holes if h.purpose == "hinge_plate"}
    assert plates == {"left"} or plates == {"right"}
    assert not any(p.role == "back" for p in spec.parts())      # no back behind the fridge
    assert any(item.key == "vent_grille" for item in hardware(spec))


def test_hood_cabinet_has_no_bottom_panel():
    spec = Cabinet(**NICHES["hood"])
    roles = {p.role for p in spec.parts()}
    assert "bottom" not in roles and "niche_top" in roles
    assert drilling_plan(spec).holes


@pytest.mark.parametrize("values, message", [
    (dict(niche_heights=(600,), niche_bottom=100), "alt tablanın altında"),
    (dict(niche_heights=(600,), niche_bottom=150), "en az 40"),
    (dict(niche_heights=(700,), niche_bottom=202), "100 mm sığmıyor"),
    (dict(niche_heights=(600,), niche_bottom=202, back_type="groove"), "arkalığı vidalı"),
    (dict(niche_heights=(600,), niche_bottom=202, partition_count=1), "ara dikmesiz"),
    (dict(niche_heights=(600, 380), niche_bottom=118, niche_front="door"), "yalnız bir nişi"),
])
def test_impossible_niches_are_refused(values, message):
    with pytest.raises(ValueError, match=message):
        Cabinet(**{**BASE, "width": 600, **values})


def test_appliance_slot_has_only_its_front_panel_and_plinth():
    slot = Cabinet(unit_type="gap", width=600, door_count=1, appliance="dishwasher_60_integrated",
                   shelf_count=3, partition_count=2, filler_left=50, **BASE)
    assert (slot.shelf_count, slot.partition_count, slot.filler_left) == (0, 0, 0)
    assert [p.role for p in slot.parts()] == ["appliance_front", "plinth"]
    front = slot.parts()[0]
    assert front.size == (597, 18, 717) and front.group == "front"
    assert slot.door_leaves() == [] and slot.total_doors == 0
    plan = drilling_plan(slot)
    assert {h.purpose for h in plan.holes} == {"handle"}
    assert not any(i.key.startswith("hinge") or i.key == "worktop_screw_4x40" for i in hardware(slot))
    assert "Ankastre" not in " ".join(drilling_notes(slot)) and drilling_notes(slot)
    washer = Cabinet(unit_type="gap", width=600, appliance="washer_60", appliance_size=(597, 850, 600), **BASE)
    assert washer.parts() == () and washer.plinth_height == 0
    assert washer.plan_outline() == [(0, 600, -40, 560)]
    assert check(washer) == []


def test_stand_ins_follow_the_unit_and_never_the_catalogue():
    oven = Cabinet(**NICHES["base_oven"], cutout="hob", cutout_width=560, cutout_depth=490, cutout_appliance="hob_60")
    keys = [f.key for f in appliance_fittings(oven)]
    assert keys == ["niche_1::appliance", "cutout::appliance"]
    assert all(f.group == "appliance" for f in appliance_fittings(oven))
    hood = Cabinet(unit_type="gap", width=600, height=662, depth=500, appliance="hood_chimney_60")
    (stand_in,) = appliance_fittings(hood)
    assert len(stand_in.solids) == 2            # canopy and chimney
    assert appliance_fittings(Cabinet(width=600, **BASE)) == []
    # A plain cut-out of an older file has no appliance: nothing new appears.
    assert appliance_fittings(Cabinet(width=800, cutout="sink", **BASE)) == []


def test_older_files_open_without_the_kitchen_fields():
    native = Cabinet(**BASE).native_values()
    for prop in ("UnitType", "Appliance", "ApplianceSize", "NicheHeights", "NicheBottom", "NicheFront", "NicheSplit",
                 "NicheAppliances", "CutoutAppliance"):
        native.pop(prop)
    assert from_native(native) == Cabinet(**BASE)


# --- the catalogue ---------------------------------------------------------------------
def test_catalogue_defaults_are_european_sizes():
    assert TYPES["oven_60"].niche_width == (560, 568) and TYPES["oven_60"].niche_default == 600
    assert TYPES["microwave_38"].niche_default == 380 and TYPES["microwave_45"].niche_default == 455
    assert TYPES["dishwasher_60_integrated"].adjust == (815, 875) and TYPES["dishwasher_45_integrated"].slot == 450
    assert [TYPES[k].niche_default for k in ("fridge_builtin_178", "fridge_builtin_122", "fridge_builtin_88")] == \
        [1780, 1220, 880]
    assert TYPES["hob_60"].cutout == (560, 490) and TYPES["hood_chimney_90"].slot == 900
    assert all(kind_of(a.key) for a in DEFAULT_APPLIANCES)


def test_local_appliances_win_and_shipped_ones_are_not_copied(tmp_path):
    catalog = load_catalog(ROOT_CATALOG)
    assert "appliances" not in catalog.to_json()
    own = replace(TYPES["oven_60"], key=copy_key(catalog.appliances, "oven"), name="Fırınım", niche_default=598)
    changed = catalog.with_appliance(own).with_appliance(replace(TYPES["hob_60"], cutout=(565, 495)))
    target = tmp_path / "materials.local.json"
    save_catalog(changed, target)
    stored = json.loads(target.read_text(encoding="utf-8"))["appliances"]
    assert {a["key"] for a in stored} == {"oven_own_1", "hob_60"}
    loaded = load_catalog(ROOT_CATALOG, target)
    assert loaded.appliance("hob_60").cutout == (565, 495) and loaded.appliance("oven_own_1").title == "Fırınım"
    assert loaded.appliance("oven_60") == TYPES["oven_60"]
    with pytest.raises(ValueError):
        ApplianceType("pizza_60", "Pizza", "gap", 600, 800, 600)
    assert merge_types(DEFAULT_APPLIANCES, [own])[-1] == own


# --- runs on walls ---------------------------------------------------------------------
def build(room, items, models=None):
    models = models if models is not None else []
    for spec, z, *wall in items:
        placement = placement_for(room, models, spec, z, wall[0] if wall else None)
        models.append(model(spec, placement, f"Cabinet{len(models):03d}" if models else "Cabinet",
                            f"Dolap {len(models) + 1}"))
    return models


def test_new_units_go_against_the_walls_and_turn_at_the_corner():
    room = preset("l", [2000, 2400])
    base = Cabinet(width=600, door_count=1, **BASE)
    models = build(room, [(base, 0.0)] * 5)
    found = [kitchen.attachment(room, m) for m in models]
    assert [(a.wall, a.offset) for a in found] == [(1, 0), (1, 600), (1, 1200), (2, 578), (2, 1178)]
    assert models[3]["placement"] == {"x": 1440.0, "y": -578.0, "z": 0.0, "rotation": 270.0}
    # Wall cabinets hang against the wall too (their own depth), above the base run.
    wall = Cabinet(width=600, height=720, depth=320, door_count=1)
    models = build(room, [(wall, 1450.0, 1)], models)
    assert models[-1]["placement"]["y"] == -320 and kitchen.attachment(room, models[-1]).wall == 1


def test_units_skip_columns_doors_and_windows_that_are_in_the_way():
    room = preset("single", [3600])
    room = room.with_opening(new_opening(room, "column", 1, position=600, width=300, depth=300))
    room = room.with_opening(new_opening(room, "door", 1, position=2400, width=900))
    room = room.with_opening(new_opening(room, "window", 1, position=1500, width=800, elevation=1000))
    base = Cabinet(width=600, door_count=1, **BASE)
    models = build(room, [(base, 0.0)] * 3)
    assert [kitchen.attachment(room, m).offset for m in models] == [0, 900, 1500]   # past the column; under the window
    wall = Cabinet(width=600, height=720, depth=320, door_count=1)
    models = build(room, [(wall, 1450.0)] * 2, models)
    assert [kitchen.attachment(room, m).offset for m in models[3:]] == [0, 900]
    # The window and the door take the rest of the wall: a third wall cabinet only fits past its end, and says so.
    models = build(room, [(wall, 1450.0)], models)
    assert kitchen.attachment(room, models[-1]).offset == 3300
    assert "run_too_long" in codes(room, models)
    assert kitchen.free_offset(room, models, base, 0.0, 1) == 3300


def test_corner_units_go_into_their_corner():
    room = preset("l", [3000, 2400])
    base = Cabinet(width=600, door_count=1, **BASE)
    corner = Cabinet(**{**PRESETS_BY_KEY["corner_base"].spec, "worktop_thickness": 38})
    models = build(room, [(base, 0.0), (corner, 0.0), (base, 0.0)])
    assert kitchen.attachment(room, models[1]).offset == 2100           # at the end of wall 1, not after the base
    assert kitchen.attachment(room, models[2]).wall == 1 and kitchen.attachment(room, models[2]).offset == 600
    after = build(room, [(base, 0.0)] * 3, models)
    places = [(kitchen.attachment(room, m).wall, kitchen.attachment(room, m).offset) for m in after[3:]]
    assert places == [(1, 1200), (2, 900), (2, 1500)]        # the run turns after the L's second arm
    left = Cabinet(**{**PRESETS_BY_KEY["blind_corner_base"].spec})
    models = build(room, [(left, 0.0, 2)])
    assert kitchen.attachment(room, models[0]).offset == 0


def test_fit_to_wall_adds_a_filler_or_suggests_a_wider_cabinet():
    room = preset("single", [1837])
    base = Cabinet(width=600, door_count=1, **BASE)
    models = build(room, [(base, 0.0)] * 3)
    (finding,) = kitchen.fit_suggestions(room, models)
    assert finding.code == "fit_filler" and "37 mm" in finding.message
    assert finding.done == "Duvarda 37 mm boşluk kalıyor: 'Dolap 3' dolabının sağına 37 mm dolgu eklendi."
    (model_, parameters, placement), = kitchen.apply_changes(models, finding.changes)
    assert parameters["filler_right"] == 37 and placement == models[2]["placement"]
    wide = preset("single", [2250])
    models = build(wide, [(base, 0.0)] * 3)
    (finding,) = kitchen.fit_suggestions(wide, models)
    assert finding.code == "fit_widen" and finding.changes[0].value == 1050
    play = preset("single", [1806])
    (finding,) = kitchen.fit_suggestions(play, build(play, [(base, 0.0)] * 3))
    assert finding.code == "fit_play" and not finding.fixable


def test_room_changes_move_the_units_on_its_walls():
    room = preset("l", [2000, 2400])
    base = Cabinet(width=600, door_count=1, **BASE)
    models = build(room, [(base, 0.0)] * 4)
    longer = replace(room, walls=(replace(room.walls[0], length=2600), room.walls[1]))
    moves = room_moves(room, longer, models)
    assert [m["name"] for m in moves] == [models[3]["name"]]
    assert moves[0]["placement"]["x"] == pytest.approx(2040)


# --- checks ----------------------------------------------------------------------------
def codes(room, models):
    return [f.code for f in findings(room, models)]


def test_window_door_and_column_checks_say_what_to_do():
    room = preset("single", [3000])
    room = room.with_opening(new_opening(room, "window", 1, position=0, width=1000, elevation=870, height=1200))
    room = room.with_opening(new_opening(room, "door", 1, position=2000, width=900))
    room = room.with_opening(new_opening(room, "column", 1, position=1000, width=200, depth=200))
    base = Cabinet(width=1000, door_count=2, **BASE)
    tall = Cabinet(width=600, height=2100, depth=560, door_count=1)
    models = [model(base, kitchen.place_on_wall(room, base, 1, 0, 0), "Cabinet"),
              model(tall, kitchen.place_on_wall(room, tall, 1, 900, 0), "Cabinet001"),
              model(base, kitchen.place_on_wall(room, base, 1, 2100, 0), "Cabinet002")]
    found = codes(room, models)
    for code in ("window_sill", "window_cover", "column", "door_swing", "door_blocked", "overlap", "run_too_long"):
        assert code in found, (code, found)
    message = next(f.message for f in findings(room, models) if f.code == "column")
    assert message == "'Cabinet001' Kolon 3 ile çakışıyor: yanına kaydırın ya da 200 mm daraltın."


def test_kitchen_rules():
    room = preset("l", [3400, 2400])
    style = RunStyle()
    fridge = unit_for(TYPES["fridge_builtin_178"], style).spec
    hob = with_cutout(style.base(width=600, drawer_count=3, shelf_count=0), TYPES["hob_60"])
    dishwasher = unit_for(TYPES["dishwasher_60_integrated"], style).spec
    sink = with_cutout(style.base(width=800, door_count=2), TYPES["sink_single"])
    models = build(room, [(fridge, 0.0), (hob, 0.0), (style.base(width=600), 0.0), (sink, 0.0), (dishwasher, 0.0)])
    found = codes(room, models)
    assert "hob_fridge" in found and "hood_missing" in found and "dishwasher_sink" not in found
    # Three cabinets away from the sink:
    long_wall = preset("single", [4400])
    models = build(long_wall, [(sink, 0.0)] + [(style.base(width=600), 0.0)] * 3 + [(dishwasher, 0.0)])
    assert "dishwasher_sink" in codes(long_wall, models)
    # The dishwasher right in the corner, against the run on the other wall:
    room2 = preset("l", [1800, 2400])
    models = build(room2, [(style.base(width=600), 0.0)] * 3 + [(dishwasher, 0.0, 2)])
    assert "corner_door" in codes(room2, models)
    # A washing machine too high for the worktop, and a hood too low over the hob.
    washer = unit_for(TYPES["washer_60"], style).spec
    single = preset("single", [3000])
    hood = unit_for(TYPES["hood_chimney_60"], style)
    models = build(single, [(washer, 0.0), (hob, 0.0)])
    models.append(model(hood.spec, kitchen.place_on_wall(single, hood.spec, 1, 600, hood.elevation - 100), "Hood"))
    found = findings(single, models)
    assert any(f.code == "slot_height" and "850" in f.message for f in found)
    assert "hood_low" in [f.code for f in found] and "hood_missing" not in [f.code for f in found]


def test_fridge_hinge_against_a_wall_and_niche_sizes():
    room = preset("single", [2400])
    style = RunStyle()
    fridge = replace(unit_for(TYPES["fridge_builtin_178"], style).spec, hinge_side="left")
    models = build(room, [(fridge, 0.0)])
    assert "fridge_hinge" in codes(room, models)
    narrow = replace(unit_for(TYPES["oven_60"], style, "tall").spec, width=650)
    assert "niche_width" in codes(None, [model(narrow, {"x": 0, "y": 0, "z": 0, "rotation": 0})])


@pytest.mark.parametrize("key", TEMPLATES)
def test_kitchen_templates_have_no_warnings(key):
    room, units = kitchen_template(key)
    models = [model(Cabinet(**u["spec"]), u["placement"], f"Cabinet{i:03d}" if i else "Cabinet", u["label"])
              for i, u in enumerate(units)]
    assert findings(room, models) == []
    kinds = {row.kind for row in appliance_rows(models)}
    assert {"fridge", "oven", "hob", "sink", "dishwasher", "hood"} <= kinds
    pieces = worktop_pieces(models)
    assert sum(len(p.cutouts) for p in pieces) == 2
    # Every unit stands against a wall, or (stage K+) in an island.
    islands = {u.name for run in kitchen.free_runs(room, models) for u in run.units}
    assert all(kitchen.attachment(room, m) is not None or m["name"] in islands for m in models)


def test_unit_for_every_appliance_builds():
    style = RunStyle()
    for appliance in DEFAULT_APPLIANCES:
        for variant in variants(appliance):
            if variant == "worktop":
                assert cutout_hosts([model(style.base(width=900), {"x": 0, "y": 0, "z": 0, "rotation": 0})],
                                    appliance) == ["Cabinet"]
                continue
            new = unit_for(appliance, style, variant)
            assert unit_appliances(new.spec)[0].key == appliance.key
            found = codes(None, [model(new.spec, {"x": 0, "y": 0, "z": new.elevation, "rotation": 0})])
            # Alone, a cooker misses its hood and a washing machine is too high for an 820 mm base run.
            expected = {"cooker_60": ["hood_missing"], "washer_60": ["slot_height"],
                        "dishwasher_60_free": ["slot_height"], "dishwasher_45_free": ["slot_height"]}
            assert found == expected.get(appliance.key, []), (appliance.key, found)


def test_appliance_list_and_csv(tmp_path):
    room, units = kitchen_template("straight_36")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"Cabinet{i:03d}" if i else "Cabinet", u["label"])
              for i, u in enumerate(units)]
    rows = appliance_rows(models, project_code="M1")
    dishwasher = next(r for r in rows if r.kind == "dishwasher")
    assert dishwasher.unit_id == "M1-D6" and "M1-D6-86" in dishwasher.note
    target = tmp_path / "cihazlar.csv"
    export_appliance_csv(rows, target)
    text = target.read_text(encoding="utf-8-sig")
    assert text.splitlines()[0] == "unit;unit_id;appliance;kind;mount;size_mm;fit;note"
    assert "Ankastre fırın 60 cm" in text
    with pytest.raises(Exception):
        export_appliance_csv(rows, target)          # never overwritten


def test_the_room_and_the_appliance_units_travel_in_the_project_json(tmp_path):
    from mobilya.services.project_json import export_data, read_project, write_json
    room, units = kitchen_template("l_30_23")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"Cabinet{i:03d}" if i else "Cabinet", u["label"])
              for i, u in enumerate(units)]
    for item in models:
        item["parts"] = [{"valid": True, "solid_count": 1, "thickness_axis": p.thickness_axis, "size_mm": list(p.size),
                          "label": p.name, "role": p.role, "material": p.material}
                         for p in Cabinet(**item["parameters"]).parts()]
    project = {"document": "Doc", "label": "Mutfak", "file": "", "cabinets": models, "worktops": [], "code": "M1",
               "room": {"spec": room.to_json(), "stale": False}}
    data = export_data(project)
    assert data["room"] == room.to_json()
    slot = next(c for c in data["cabinets"] if c["parameters"].get("unit_type") == "gap")
    assert slot["parameters"]["appliance"] == "dishwasher_60_integrated"
    plain = next(c for c in data["cabinets"] if c["label"] == "Alt dolap 1")
    assert "unit_type" not in plain["parameters"] and "niche_heights" not in plain["parameters"]
    target = tmp_path / "mutfak.json"
    write_json(data, target)
    imported = read_project(target)
    assert Room.from_json(imported.room) == room
    rebuilt = [Cabinet(**item.parameters) for item in imported.items]
    assert rebuilt == [Cabinet(**u["spec"]) for u in units]
    assert "room" not in export_data({**project, "room": None})


def test_floor_gaps_are_found_under_the_wall_cabinets():
    room, units = kitchen_template("straight_36")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"Cabinet{i:03d}" if i else "Cabinet", u["label"])
              for i, u in enumerate(units) if u["label"] != "Bulaşık makinesi 1"]
    gaps = [f for f in kitchen.fit_suggestions(room, models) if "600 mm" in f.message]
    assert len(gaps) == 1 and gaps[0].subject == next(m["name"] for m in models if m["label"] == "Evye dolabı 1")


def test_the_users_own_fridge_keeps_its_hinge_side_in_the_checks():
    own = replace(TYPES["fridge_free_60"], key="fridge_own_1", name="Benim buzdolabım", hinge="left")
    room = preset("single", [2400])
    style = RunStyle()
    fridge = replace(unit_for(own, style).spec, appliance="fridge_own_1")
    models = build(room, [(fridge, 0.0)])
    assert "fridge_hinge" in [f.code for f in findings(room, models, [*DEFAULT_APPLIANCES, own])]
    assert "fridge_hinge" not in [f.code for f in findings(room, models)]      # unknown model: hinge not known
