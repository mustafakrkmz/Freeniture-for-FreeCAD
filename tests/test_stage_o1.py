"""Stage O1: per-part exceptions — rules first, then exceptions keyed by the part's stable role.

Every output reads the overridden parts (cut list, banding, holes, hardware, fittings, notes, checks, JSON, CNC);
impossible exceptions are refused with the reason; orphans are kept, reported and come back with their part."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya.domain.cabinet import Cabinet, from_native
from mobilya.domain.cabinet_exceptions import exception_states
from mobilya.domain.checks import check
from mobilya.domain.drilling import drilling_plan, hole_signature
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.domain.overrides import Override, parse
from mobilya.domain.presets import PRESETS, PRESETS_BY_KEY
from mobilya.domain.production import part_code
from mobilya import i18n
from mobilya.i18n import tr
from mobilya.services import overrides as ov
from mobilya.services.cutlist import from_model, group_rows
from tests.helpers import ROOT_CATALOG, fake_model, model_at

BASE = Cabinet(width=600, height=820, depth=560, plinth_height=100, door_count=1, shelf_count=1)
# Shelves 5 mm back (as before October 2026): the heads of the handle screws pass in front of them.
TALL = Cabinet(width=800, height=2000, depth=560, plinth_height=80, door_count=2, shelf_count=4, shelf_inset=5)
DRAWERS = Cabinet(width=600, height=820, depth=560, plinth_height=100, shelf_count=0, drawer_count=3)


def parts(cabinet: Cabinet) -> dict:
    return {p.role: p for p in cabinet.parts()}


def rows(cabinet: Cabinet) -> dict:
    return {r.role: r for r in from_model(fake_model(cabinet), "M1-D1")}


def holes(cabinet: Cabinet, role: str, purpose: str | None = None, elevation: float = 0.0) -> list:
    return [h for h in drilling_plan(cabinet, elevation).for_role(role) if purpose is None or h.purpose == purpose]


def states(cabinet: Cabinet, elevation: float = 0.0) -> dict:
    return {(s.override.role, s.override.key): s.state for s in exception_states(cabinet, elevation)}


# ------------------------------------------------------------------------------------- storage and vocabulary
def test_exceptions_have_one_normal_form_in_every_storage():
    cabinet = Cabinet(**{**asdict(TALL), "overrides": (
        "shelf_02/rows=2", {"role": "left", "key": "material", "value": "Meşe"}, ("door_1", "hinge_side", "right"),
        Override("shelf_03", "deleted", True), "door_2/handle_offset=-100.0")})
    assert [o.text() for o in cabinet.overrides] == [
        "door_1/hinge_side=right", "door_2/handle_offset=-100", "left/material=Meşe", "shelf_02/rows=2",
        "shelf_03/deleted=true"]
    # The FreeCAD property (a string list), the JSON / form dicts and the native values all give the same cabinet.
    native = cabinet.native_values()
    assert native["Overrides"] == [o.text() for o in cabinet.overrides]
    assert from_native(native) == cabinet
    assert Cabinet(**asdict(cabinet)) == cabinet
    assert Cabinet(**json.loads(json.dumps(asdict(cabinet)))) == cabinet
    assert hash(cabinet) == hash(Cabinet(**asdict(cabinet)))
    assert parse("door_1/material=Oak = Natural").value == "Oak = Natural"    # the value may hold "="


@pytest.mark.parametrize("bad, text", [
    ("shelf_02/colour=red", "cannot be changed for this part"), ("left/hinge_side=left", "cannot be changed"),
    ("shelf_02/rows=1.5", "not a valid value"), ("door_1/hinge_side=up", "not a valid value"),
    ("shelf_02/deleted=false", "not a valid value"), ("Left/material=Oak", "cannot exist"),
    ("left/material=" + "x" * 121, "1–120"), ("no separator", "role/key=value"),
    ("door_1/handle=chrome", "not a valid value"), ("left/band_long=3", "not a valid value"),
])
def test_impossible_exception_values_are_refused_with_a_reason(bad, text):
    i18_text = {"cannot be changed for this part": "bu parçanın", "cannot be changed": "değiştirilemez",
                "not a valid value": "geçerli bir değer değil", "cannot exist": "olamayacak",
                "1–120": "1–120", "role/key=value": "rol/anahtar=değer"}[text]
    with pytest.raises(ValueError, match=i18_text):
        Cabinet(overrides=(bad,))


def test_two_values_or_a_height_and_pin_rows_on_one_shelf_are_refused():
    with pytest.raises(ValueError, match="iki değer"):
        Cabinet(overrides=("shelf_01/rows=1", "shelf_01/rows=2"))
    with pytest.raises(ValueError, match="birlikte"):
        Cabinet(overrides=("shelf_01/rows=1", "shelf_01/height=400"))


@pytest.mark.parametrize("preset", PRESETS, ids=[p.key for p in PRESETS])
def test_a_cabinet_without_exceptions_builds_exactly_by_its_rules(preset):
    cabinet = preset.cabinet()
    assert cabinet.overrides == () and exception_states(cabinet) == ()
    assert cabinet.door_leaves() == cabinet.rule_leaves()
    assert not cabinet.blocked_exceptions()


# ------------------------------------------------------------------------------------- shelves
def test_a_shelf_on_pins_moves_along_its_32_mm_pin_row():
    rule = parts(TALL)["shelf_02"].position[2]
    moved = ov.set_value(TALL, "shelf_02", "height", rule + 64)
    assert moved.overrides == (Override("shelf_02", "rows", 2),)
    shelf = parts(moved)["shelf_02"]
    assert shelf.position[2] == pytest.approx(rule + 64)
    assert shelf.position_expressions[2] == parts(TALL)["shelf_02"].position_expressions[2] + " + 64 mm"
    # Its pins follow on both sides; the other shelves keep theirs.
    for side in ("left", "right"):
        pins = {h.origin[2] for h in holes(moved, side, "shelf_pin")}
        assert round((rule + 64 - 4) * 2) / 2 in pins and round((rule - 4) * 2) / 2 not in pins
    for role in ("shelf_01", "shelf_03", "shelf_04"):
        assert parts(moved)[role] == parts(TALL)[role]
    # Off the pin row: refused with the two nearest heights.
    with pytest.raises(ValueError, match="32 mm") as refused:
        ov.set_value(TALL, "shelf_02", "height", rule + 50)
    assert i18n.number(rule + 32) in str(refused.value) and i18n.number(rule + 64) in str(refused.value)
    # Back to the rule height = no exception.
    assert ov.set_value(moved, "shelf_02", "height", rule).overrides == ()


def test_a_fixed_shelf_stands_at_any_height_and_is_jointed_like_the_carcass():
    fixed = ov.change(BASE, [("shelf_01", "support", "fixed"), ("shelf_01", "height", 512)])
    assert fixed.overrides == (Override("shelf_01", "height", 512), Override("shelf_01", "support", "fixed"))
    assert parts(fixed)["shelf_01"].position[2] == 512
    assert parts(fixed)["shelf_01"].position_expressions[2] == "512 mm"
    purposes = {h.purpose for h in holes(fixed, "shelf_01")}
    assert {"cam_housing", "cam_channel"} <= purposes
    assert not holes(fixed, "left", "shelf_pin") and drilling_plan(fixed).counts["shelf_pin"] == 0
    assert {h.purpose for h in holes(fixed, "left")} >= {"cam_bolt"}
    items = {i.key: i.quantity for i in hardware(fixed)}
    assert "shelf_pin_5" not in items and items["minifix15"] > {i.key: i.quantity for i in hardware(BASE)}["minifix15"]


def test_a_shelf_left_out_takes_its_pins_cut_list_row_and_label_with_it():
    gone = ov.set_value(TALL, "shelf_03", "deleted", True)
    assert "shelf_03" not in parts(gone) and "shelf_03" not in rows(gone)
    assert drilling_plan(gone).counts["shelf_pin"] == drilling_plan(TALL).counts["shelf_pin"] - 4
    # Nothing else is renamed or renumbered.
    assert {r: row.part_id for r, row in rows(gone).items()} == \
        {r: row.part_id for r, row in rows(TALL).items() if r != "shelf_03"}


def test_a_shelf_cannot_be_moved_onto_a_drawer_or_out_of_its_bay():
    cabinet = Cabinet(width=600, height=820, depth=560, plinth_height=100, drawer_count=1, drawer_height=170,
                      drawer_position="top", door_count=1, shelf_count=1, shelf_support="fixed")
    with pytest.raises(ValueError, match="sığmıyor"):
        ov.set_value(cabinet, "shelf_01", "height", 640)           # into the drawer above
    with pytest.raises(ValueError, match="sığmıyor"):
        ov.set_value(cabinet, "shelf_01", "height", 110)           # into the bottom
    two = replace(TALL, shelf_support="fixed")
    shelf_03 = parts(two)["shelf_03"].position[2]
    with pytest.raises(ValueError, match="çok yaklaşıyor"):
        ov.set_value(two, "shelf_02", "height", shelf_03 - 25)     # onto the next shelf
    item = next(a for a in ov.adjustable(two, "shelf_02") if a.key == "height")
    assert item.step == 1 and item.minimum > 0 and item.maximum < 2000 - 18


def test_a_moved_shelf_keeps_clear_of_the_hinges_or_is_refused():
    cabinet = ov.set_value(TALL, "shelf_01", "rows", -2)
    plan = drilling_plan(cabinet)
    shelf = parts(cabinet)["shelf_01"]
    for leaf in cabinet.door_leaves():
        door = parts(cabinet)[leaf.role]
        for cup in (h for h in plan.for_role(leaf.role) if h.purpose == "hinge_cup"):
            z = door.position[2] + cup.origin[2]
            assert not shelf.position[2] - 35 < z < shelf.position[2] + 18 + 35
    assert not [i for i in plan.issues if i.code == "hinge_board"]


def test_l_corner_shelves_only_take_material_banding_and_grain():
    corner = PRESETS_BY_KEY["corner_base"].cabinet()
    with pytest.raises(ValueError, match="L köşe rafı"):
        ov.set_value(corner, "shelf_01", "deleted", True)
    keys = {a.key for a in ov.adjustable(corner, "shelf_01")}
    assert keys == {"ops", "shape", "name", "material", "band_long", "band_short", "grain"}       # October 2026: its own machining
    oak = ov.set_value(corner, "shelf_01_b", "material", "Meşe")
    assert parts(oak)["shelf_01_b"].material == "Meşe" and parts(oak)["shelf_01"].material == corner.material


# ------------------------------------------------------------------------------------- doors
def test_a_door_hinged_on_the_other_side_moves_its_hinges_plates_and_handle():
    turned = ov.set_value(BASE, "door_1", "hinge_side", "right")
    leaf = turned.leaf("door_1")
    assert leaf.hinge_side == "right" and turned.hinge_upright(leaf) == "right"
    assert {h.role for h in drilling_plan(turned).holes if h.purpose == "hinge_plate"} == {"right"}
    door = parts(turned)["door_1"]
    assert {h.origin[0] for h in holes(turned, "door_1", "hinge_cup")} == {door.size[0] - 22.5}
    assert {h.origin[0] for h in holes(turned, "door_1", "handle")} == {40.0}
    assert "door_1" in {f.host for f in fittings(turned)}


def test_a_door_cannot_hinge_where_no_side_or_partition_is_behind_it():
    with pytest.raises(ValueError, match="menteşe için yan ya da ara bölme yok"):
        ov.set_value(TALL, "door_1", "hinge_side", "right")       # the middle of a pair
    blind = PRESETS_BY_KEY["blind_corner_base"].cabinet()
    with pytest.raises(ValueError, match="Kör köşe"):
        ov.set_value(blind, "door_1", "hinge_side", "left")
    corner = PRESETS_BY_KEY["corner_base"].cabinet()
    with pytest.raises(ValueError, match="L köşe dolabın kapakları"):
        ov.set_value(corner, "door_1", "style", "framed")


def test_a_glass_door_is_a_frame_with_a_glass_pane_from_the_glazier():
    glass = ov.set_value(TALL, "door_1", "style", "glass")
    roles = set(parts(glass))
    assert {"door_1_stile_l", "door_1_stile_r", "door_1_rail_b", "door_1_rail_t"} <= roles
    assert "door_1" not in roles and "door_1_panel" not in roles and "door_2" in roles
    leaf = glass.leaf("door_1")
    assert leaf.framed and leaf.glass and leaf.part_roles() == ("door_1_stile_l", "door_1_stile_r", "door_1_rail_b",
                                                                "door_1_rail_t")
    pane = next(f for f in fittings(glass) if f.kind == "glass")
    assert pane.key == "door_1::glass" and pane.group == "front"
    (low, high) = pane.bounds()
    width, height = high[0] - low[0], high[2] - low[2]
    assert width == pytest.approx(leaf.size[0] - 2 * glass.frame_width + 18)
    item = next(i for i in hardware(glass) if i.key.startswith("glass_pane_"))
    assert item.quantity == 1 and f"{width:g}" in item.name and f"{height:g}" in item.name
    assert "door_1_panel" not in rows(glass)                        # never cut from a sheet
    assert {h.role for h in drilling_plan(glass).holes if h.purpose == "hinge_cup"} >= {"door_1_stile_l"}
    assert part_code("door_1_rail_t") == "501T"
    framed = ov.set_value(TALL, "door_2", "style", "framed")
    assert {"door_2_panel", "door_2_stile_r"} <= set(parts(framed))
    assert any("Çerçeveli kapaklar" in n or "Framed doors" in n for n in drilling_notes(framed))


def test_a_framed_door_with_its_own_frame_goes_back_to_flat():
    framed = ov.change(TALL, [("door_1", "style", "framed"), ("door_1", "frame", 70), ("door_1", "joint", "mitre")])
    for flat in (ov.set_value(framed, "door_1", "style", "slab"), ov.change(framed, [("door_1", "style", None)])):
        assert not flat.leaf("door_1").framed and not [o for o in flat.overrides if o.role == "door_1"]


def test_a_door_too_small_for_a_frame_is_refused():
    small = Cabinet(width=160, height=300, depth=300, door_count=1, shelf_count=0)
    with pytest.raises(ValueError, match="çerçeve için çok küçük|too small"):
        ov.set_value(small, "door_1", "style", "framed")


def test_a_door_left_out_leaves_an_open_bay():
    open_bay = ov.set_value(TALL, "door_2", "deleted", True)
    assert [leaf.role for leaf in open_bay.door_leaves()] == ["door_1"] and open_bay.total_doors == 1
    assert "door_2" not in parts(open_bay)
    items = {i.key: i.quantity for i in hardware(open_bay)}
    rule = {i.key: i.quantity for i in hardware(TALL)}
    assert items["door_bumper"] == rule["door_bumper"] // 2 and items["handle_128"] == 1
    assert not [h for h in drilling_plan(open_bay).holes if h.joint.startswith("door_2-")]
    fridge = Cabinet(width=600, height=2170, depth=560, plinth_height=100, niche_heights=(1780,), niche_bottom=118,
                     niche_front="door", niche_split=700, door_count=1, shelf_count=0)
    with pytest.raises(ValueError, match="nişinin önündeki kapak"):
        ov.set_value(fridge, "door_3", "deleted", True)


# ------------------------------------------------------------------------------------- handles
def test_a_handle_moved_on_its_door_moves_its_holes_and_fitting():
    lower = ov.set_value(BASE, "door_1", "handle_offset", -100)
    before = sorted(h.origin[2] for h in holes(BASE, "door_1", "handle"))
    after = sorted(h.origin[2] for h in holes(lower, "door_1", "handle"))
    assert after == [z - 100 for z in before]
    handle = next(f for f in fittings(lower) if f.key == "door_1::handle")
    rule_handle = next(f for f in fittings(BASE) if f.key == "door_1::handle")
    assert handle.bounds()[0][2] == pytest.approx(rule_handle.bounds()[0][2] - 100)
    item = next(a for a in ov.adjustable(lower, "door_1") if a.key == "handle_offset")
    assert item.current == -100 and item.rule == 0 and item.changed
    with pytest.raises(ValueError, match="kapaktan taşar"):
        ov.set_value(BASE, "door_1", "handle_offset", item.maximum + 1)


def test_a_wall_cabinet_handle_range_depends_on_where_it_hangs():
    wall = PRESETS_BY_KEY["kitchen_wall"].cabinet()
    high = ov.set_value(wall, "door_1", "handle_offset", 200, elevation=1450)
    assert states(high, 1450) == {("door_1", "handle_offset"): "applied"}
    floor = next(a for a in ov.adjustable(wall, "door_1", 0.0) if a.key == "handle_offset")
    hung = next(a for a in ov.adjustable(wall, "door_1", 1450.0) if a.key == "handle_offset")
    assert hung.minimum == pytest.approx(0) and floor.maximum == pytest.approx(0)


def test_handle_types_per_front_knob_or_none():
    knob = ov.set_value(TALL, "door_1", "handle", "knob")
    assert len(holes(knob, "door_1", "handle")) == 1 and len(holes(knob, "door_2", "handle")) == 2
    items = {i.key: i.quantity for i in hardware(knob)}
    assert items["knob"] == 1 and items["handle_128"] == 1
    none = ov.set_value(TALL, "door_2", "handle", "none")
    assert not holes(none, "door_2", "handle") and "door_2::handle" not in {f.key for f in fittings(none)}
    knobs = Cabinet(width=600, door_count=1, shelf_count=1, handle_type="knob")
    with pytest.raises(ValueError, match="düğme kulp var"):
        ov.set_value(knobs, "door_1", "handle", "bar")
    push = PRESETS_BY_KEY["handleless_wall"].cabinet()
    with pytest.raises(ValueError, match="kulp deliği yok"):
        ov.set_value(push, "door_1", "handle_offset", 20)


def test_a_drawer_handle_moves_with_its_clearance_holes_in_the_box_front():
    moved = ov.set_value(DRAWERS, "drawer_1_face", "handle_offset", 50)
    face = sorted((h.origin[0], h.origin[2]) for h in holes(moved, "drawer_1_face", "handle"))
    rule = sorted((h.origin[0], h.origin[2]) for h in holes(DRAWERS, "drawer_1_face", "handle"))
    assert [z for _, z in face] == [z + 50 for _, z in rule]
    p = parts(moved)
    box = sorted((round(p["drawer_1_front"].position[0] + h.origin[0], 3), round(p["drawer_1_front"].position[2]
                  + h.origin[2], 3)) for h in holes(moved, "drawer_1_front", "handle_clearance"))
    assert box == sorted((round(p["drawer_1_face"].position[0] + x, 3), round(p["drawer_1_face"].position[2] + z, 3))
                         for x, z in face)
    with pytest.raises(ValueError, match="klapadan taşar"):
        ov.set_value(DRAWERS, "drawer_1_face", "handle_offset", 120)


# ------------------------------------------------------------------------------------- boards
def test_a_board_in_another_material_banding_and_grain_reaches_every_list():
    changed = ov.change(BASE, [("left", "material", "Meşe Kaplama 18"), ("shelf_01", "band_short", 2),
                               ("shelf_01", "grain", "width"), ("bottom", "band_long", 0)])
    table = rows(changed)
    assert table["left"].material == "Meşe Kaplama 18" and table["right"].material == BASE.material
    assert (table["shelf_01"].band_length, table["shelf_01"].band_width) == (1, 2)
    assert table["shelf_01"].grain == "width" and table["bottom"].band_length == 0
    assert table["shelf_01"].cut_length == rows(BASE)["shelf_01"].cut_length - 2 * 0.8
    assert {r.role: r.part_id for r in table.values()} == {r.role: r.part_id for r in rows(BASE).values()}
    grouped = group_rows(table.values())
    assert any(r.material == "Meşe Kaplama 18" and r.quantity == 1 for r in grouped)
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    analysis = analyze([dict(model_at(changed), name="Cabinet")], load_catalog(ROOT_CATALOG))
    assert any(layout.material == "Meşe Kaplama 18" for layout in analysis.nesting.layouts)
    framed = ov.change(TALL, [("door_1", "style", "framed"), ("door_1", "material", "Meşe Masif")])
    assert {parts(framed)[role].material for role in framed.leaf("door_1").part_roles()} == {"Meşe Masif"}
    banded = ov.set_value(DRAWERS, "drawer_1_bottom", "band_long", 1)
    assert parts(banded)["drawer_1_bottom"].band_thickness == 0.8


def test_exceptions_never_touch_the_other_parts():
    changed = ov.change(TALL, [("shelf_02", "rows", 1), ("door_1", "hinge_side", "left"), ("left", "material", "X")])
    before, after = parts(TALL), parts(changed)
    untouched = {"right", "bottom", "top", "back", "plinth", "shelf_01", "shelf_03", "shelf_04", "door_2"}
    assert {r: after[r] for r in untouched} == {r: before[r] for r in untouched}
    assert sorted(map(repr, holes(changed, "door_2"))) == sorted(map(repr, holes(TALL, "door_2")))


# ------------------------------------------------------------------------------------- orphans and blocked
def test_an_orphan_is_kept_reported_and_comes_back_with_its_part():
    spec = ov.set_value(Cabinet(shelf_count=3), "shelf_03", "rows", 1)
    fewer = replace(spec, shelf_count=2)                            # the rule takes shelf 3 away
    assert fewer.overrides == spec.overrides                        # never dropped
    row, = ov.exceptions(fewer)
    assert row.state == "orphan" and "artık yok" in row.reason and row.part == tr("Shelf {number}", number=3)
    assert ov.orphans(fewer) == [row]
    assert any(w.code == "exception_orphan" for w in check(fewer))
    assert any("uygulanmadı" in n for n in drilling_notes(fewer))
    again = replace(fewer, shelf_count=3)
    assert states(again) == {("shelf_03", "rows"): "applied"}
    assert parts(again)["shelf_03"].position[2] == pytest.approx(parts(Cabinet(shelf_count=3))["shelf_03"].position[2]
                                                                 + 32)
    assert ov.reset(fewer, "shelf_03").overrides == ()              # only the user removes it


def test_a_rule_change_that_makes_an_exception_impossible_blocks_it_until_it_fits():
    spec = ov.set_value(BASE, "shelf_01", "rows", 6)
    tighter = replace(spec, drawer_count=1, drawer_height=300, drawer_position="top")
    assert states(tighter) == {("shelf_01", "rows"): "blocked"}
    rule = replace(tighter, overrides=())
    assert parts(tighter)["shelf_01"] == parts(rule)["shelf_01"]    # at its rule place meanwhile
    row, = ov.exceptions(tighter)
    assert "sığmıyor" in row.reason
    assert any(w.code == "exception_blocked" for w in check(tighter))
    assert states(replace(tighter, drawer_count=0)) == {("shelf_01", "rows"): "applied"}


def test_a_template_keeps_the_exceptions_of_the_cabinet():
    spec = ov.change(TALL, [("shelf_04", "deleted", True), ("door_2", "handle", "knob")])
    other = replace(PRESETS_BY_KEY["wardrobe"].cabinet(), overrides=spec.overrides)
    assert states(other) == {("door_2", "handle"): "applied", ("shelf_04", "deleted"): "orphan"}


def test_a_door_left_out_makes_its_other_exceptions_wait():
    spec = ov.change(TALL, [("door_2", "handle_offset", -50), ("door_2", "deleted", True)])
    assert states(spec) == {("door_2", "deleted"): "applied", ("door_2", "handle_offset"): "orphan"}
    assert next(r for r in ov.exceptions(spec) if r.key == "handle_offset").reason == \
        tr("The part is left out by another exception.")


# ------------------------------------------------------------------------------------- the service
def test_what_each_kind_of_part_offers():
    def keys(cabinet, role):
        return [a.key for a in ov.adjustable(cabinet, role)]
    assert keys(TALL, "shelf_02") == ["deleted", "support", "height", "inset", "ops", "shape", "name", "thickness",
                                     "material", "band_long", "band_short", "grain"]
    handle = ["handle", "handle_align", "handle_offset", "handle_spacing", "handle_edge", "handle_end"]
    assert keys(TALL, "door_1") == ["deleted", "hinge_side", "hinge_angle", "hinge_system", "hinges", "style", *handle, "ops", "shape", "name",
                                    "material", "band_long", "band_short", "grain"]
    # November 2026: a drawer of the block has its own depth too.
    assert keys(DRAWERS, "drawer_1_face") == [*(k for k in handle if k != "handle_edge"), "depth", "box", "bottom", "ops",
                                              "shape", "name",
                                              "material", "band_long", "band_short", "grain"]
    assert keys(TALL, "left") == ["connector", "flip_holes", "ops", "shape", "name", "thickness", "material", "band_long",
                                  "band_short", "grain"]
    framed = ov.set_value(TALL, "door_1", "style", "framed")
    assert keys(framed, "door_1") == ["deleted", "hinge_side", "hinge_angle", "hinge_system", "hinges", "style", "frame", "joint", *handle,
                                      "material"]
    assert ov.part_kind(TALL, "door_1") == "door" and ov.part_kind(TALL, "nothing") is None
    kinds = {p.role: p.kind for p in ov.editable_parts(framed)}
    assert kinds["door_1"] == "door" and kinds["door_1_stile_l"] == "board" and kinds["shelf_01"] == "shelf"
    height = next(a for a in ov.adjustable(TALL, "shelf_02") if a.key == "height")
    assert height.step == 32 and height.anchor == height.rule and (height.maximum - height.anchor) % 32 == 0
    assert "32 mm" in height.note


def test_several_parts_change_together_or_not_at_all():
    both = ov.change(TALL, [("shelf_01", "rows", 1), ("shelf_02", "rows", 1)])
    assert len(both.overrides) == 2
    with pytest.raises(ValueError):
        ov.change(TALL, [("shelf_01", "rows", 1), ("door_1", "hinge_side", "right")])
    with pytest.raises(ValueError, match="dolapta yok"):
        ov.set_value(TALL, "shelf_09", "deleted", True)
    with pytest.raises(ValueError, match="değiştirilemez"):
        ov.set_value(TALL, "left", "hinge_side", "left")


def test_a_change_that_would_stop_another_exception_is_refused():
    spec = replace(TALL, shelf_support="fixed")
    low = ov.set_value(spec, "shelf_02", "rows", 3)
    third = parts(low)["shelf_03"].position[2]
    assert parts(low)["shelf_02"].position[2] + 18 + 20 <= third
    with pytest.raises(ValueError):
        ov.set_value(low, "shelf_03", "height", parts(low)["shelf_02"].position[2] + 18 + 5)


def test_reset_brings_the_rule_back():
    spec = ov.change(TALL, [("shelf_02", "rows", 2), ("shelf_02", "material", "X"), ("door_1", "handle", "knob")])
    assert ov.reset(spec, "shelf_02", "height").overrides == (Override("door_1", "handle", "knob"),
                                                             Override("shelf_02", "material", "X"))
    assert ov.reset(spec, "shelf_02").overrides == (Override("door_1", "handle", "knob"),)
    assert ov.reset(ov.reset(spec, "shelf_02"), "door_1", "handle").overrides == ()
    assert ov.reset(TALL, "door_1") is TALL


def test_exception_texts_say_what_is_made_differently():
    spec = ov.change(TALL, [("shelf_02", "rows", 2), ("shelf_03", "deleted", True), ("door_1", "style", "glass"),
                            ("door_2", "handle_offset", -100), ("left", "material", "Meşe")])
    texts = [row.text for row in ov.exceptions(spec)]
    assert texts == ["Kapak 1: Camlı kapak (çerçeveli, ortası cam)", "Kapak 2: kulp 100 mm aşağıda",
                     "Sol Yan: malzeme Meşe", "Raf 2: pim sırasında 64 mm yukarıda (2 × 32 mm)", "Raf 3: çıkarıldı"]
    note = next(n for n in drilling_notes(spec) if n.startswith("Kuraldan farklı"))
    assert all(text in note for text in texts)
    assert ov.summary(spec) == "5 parçaya özel ayar"


def test_bay_parts_take_exceptions_by_their_own_roles():
    spec = Cabinet(**PRESETS_BY_KEY["wardrobe_partition"].spec)
    changed = ov.change(spec, [("shelf_b2_03", "deleted", True), ("door_b2_1", "handle", "knob")])
    assert "shelf_b2_03" not in parts(changed) and len(holes(changed, "door_b2_1", "handle")) == 1
    # Fewer shelves in bay 1 never touch bay 2's exceptions.
    other = replace(changed, bay_shelves=(3, 5))
    assert states(other) == {("door_b2_1", "handle"): "applied", ("shelf_b2_03", "deleted"): "applied"}


# ------------------------------------------------------------------------------------- outputs
def test_the_project_json_carries_the_exceptions_and_rebuilds_them(tmp_path):
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    from mobilya.services.project_json import comparable, export_data, read_project, validation_errors, write_json
    spec = ov.change(TALL, [("shelf_02", "rows", 2), ("door_1", "style", "glass"), ("left", "material", "Meşe")])
    model = dict(model_at(spec, label="Dolap"), name="Cabinet")
    catalog = load_catalog(ROOT_CATALOG)
    data = export_data({"label": "O1", "code": "AK", "cabinets": [model], "solids": []},
                       analyze([model], catalog, project_code="AK"), catalog, [])
    assert validation_errors(data) == []
    assert data["cabinets"][0]["parameters"]["overrides"] == [
        {"role": "door_1", "key": "style", "value": "glass"}, {"role": "left", "key": "material", "value": "Meşe"},
        {"role": "shelf_02", "key": "rows", "value": 2}]
    exported = {p["role"]: p for p in data["cabinets"][0]["parts"]}
    assert exported["left"]["material"] == "Meşe" and "door_1_panel" not in exported
    target = tmp_path / "o1.json"
    write_json(data, target)
    rebuilt = Cabinet(**read_project(target).items[0].parameters)
    assert rebuilt == spec
    again = export_data({"label": "O1", "code": "AK", "cabinets": [dict(model_at(rebuilt, label="Dolap"),
                                                                          name="Cabinet")], "solids": []},
                        analyze([model], catalog, project_code="AK"), catalog, [])
    assert comparable(again) == comparable(data)
    # Without exceptions the export stays exactly as before stage O1.
    plain = export_data({"label": "P", "code": "AK", "cabinets": [dict(model_at(TALL), name="Cabinet")], "solids": []})
    assert "overrides" not in plain["cabinets"][0]["parameters"]


def test_cnc_files_and_the_hole_signature_follow_the_exceptions(tmp_path):
    from mobilya.services.drilling_export import DrilledCabinet, export_cnc
    spec = ov.change(TALL, [("shelf_02", "rows", 2), ("door_2", "handle_offset", -150)])
    assert hole_signature(drilling_plan(spec)) != hole_signature(drilling_plan(TALL))
    for label, cabinet in (("rule", TALL), ("o1", spec)):
        export_cnc([DrilledCabinet.of("O1", cabinet, 0.0, code="M1-D1")], tmp_path / label)
    files = {label: {p.name: p.read_bytes() for p in (tmp_path / label).rglob("*.dxf")} for label in ("rule", "o1")}
    assert set(files["rule"]) == set(files["o1"])        # same panels, same names (IDs)
    changed = {name for name in files["o1"] if files["o1"][name] != files["rule"][name]}
    # The sides carry the moved shelf pins, door 2 its lower handle holes; door 1 is as the rule makes it.
    assert any(name.startswith("M1-D1-01_") for name in changed) and any(name.startswith("M1-D1-502_")
                                                                          for name in changed)
    assert not any(name.startswith("M1-D1-501_") for name in changed)


def test_a_wall_cabinet_handle_exception_is_judged_where_the_cabinet_hangs():
    """The project analysis checks a handle exception at the cabinet's height: no false alarm on wall cabinets."""
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    wall = ov.set_value(replace(PRESETS_BY_KEY["kitchen_wall"].cabinet(), shelf_inset=5), "door_1", "handle_offset", 300,
                        elevation=1450)
    assert states(wall, 0.0) == {("door_1", "handle_offset"): "blocked"}       # on the floor it would not fit
    analysis = analyze([dict(model_at(wall, z=1450), name="Cabinet")], load_catalog(ROOT_CATALOG))
    assert not [w for _, w in analysis.warnings if w.code.startswith("exception_")]
    assert any(n.startswith("Dolap: Kuraldan farklı") for n in analysis.drilling)


def _offered_edges():
    for preset in PRESETS:
        cabinet = preset.cabinet()
        if cabinet.partition_count:
            continue        # a fixed shelf's joints on a shared partition can meet the other bay's: refused by reason
        for elevation in (0.0, preset.elevation):
            for info in ov.editable_parts(cabinet):
                for item in ov.adjustable(cabinet, info.role, elevation):
                    if item.kind == "length":
                        yield pytest.param(cabinet, info.role, item, elevation, id=f"{preset.key}-{info.role}-"
                                           f"{item.key}-{elevation:g}")


@pytest.mark.parametrize("cabinet, role, item, elevation", list(_offered_edges()))
def test_every_end_of_an_offered_range_is_accepted(cabinet, role, item, elevation):
    """What the editor offers can be chosen: the ends of every range and the next pin row (shown in tenths of mm)."""
    values = [item.minimum, item.maximum] + ([item.anchor + item.step] if item.anchor is not None else [])
    for value in values:
        if item.anchor is not None and not item.minimum <= value <= item.maximum:
            continue
        changed = ov.set_value(cabinet, role, item.key, value, elevation)
        assert all(state == "applied" for state in states(changed, elevation).values())
