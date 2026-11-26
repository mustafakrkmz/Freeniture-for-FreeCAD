"""November 2026: home furniture on the cabinet side - a table, a desk or a bench (a top on two sides, or on legs
under aprons, no bottom) and a bed (no top, a headboard), with everything a cabinet has: holes, legs, hardware."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, leg_positions
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import drilling_notes
from mobilya.domain.legs import footprint
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

DINING = dict(body="table", width=1600, height=760, depth=900, shelf_count=0, base_type="legs", leg_model="cone_tip",
              plinth_height=640, back_rail_height=84, front_rail_height=84, top_front_overhang=40,
              top_back_overhang=40, top_left_overhang=40, top_right_overhang=40)
BED = dict(body="bed", width=1636, height=420, depth=2036, base_type="legs", leg_model="cone", plinth_height=200,
           front_rail_height=202, headboard_height=700)


def _roles(cabinet):
    return {p.role: p for p in cabinet.parts()}


def test_a_desk_is_a_top_on_two_sides_with_a_modesty_panel_and_no_bottom():
    desk = Cabinet(body="table", width=1200, height=750, depth=600, shelf_count=0, back_rail_height=350,
                   door_count=2, drawer_count=1, partition_count=1, back_type="groove", plinth_height=80)
    assert (desk.door_count, desk.drawer_count, desk.partition_count, desk.back_type, desk.plinth_height) == (
        0, 0, 0, "none", 0)                    # a table has none of these: one way to write it
    parts = _roles(desk)
    assert set(parts) == {"left", "right", "top", "back_rail"}
    assert parts["back_rail"].size[2] == 350 and parts["left"].size[2] == 750 - 18     # sides on the floor
    plan = drilling_plan(desk)
    assert not plan.issues
    joints = {h.joint.rsplit("-", 1)[0] for h in plan.holes}
    assert {"left-top", "right-top", "back_rail-left", "back_rail-right"} <= joints
    assert any("350" in note for note in drilling_notes(desk))            # the table's note names its rail


def test_a_table_on_legs_stands_on_four_legs_inside_its_aprons_screwed_under_the_top():
    table = Cabinet(**DINING)
    parts = _roles(table)
    assert "bottom" not in parts and {"front_rail", "back_rail"} <= set(parts)
    assert parts["left"].size[2] == 760 - 640 - 18                   # the sides are aprons
    assert parts["top"].size[0] == 1680 and parts["top"].size[1] == 980          # past every edge, the back too
    assert table.leg_length == 742
    points = leg_positions(table)
    assert len(points) == 4                                          # the corners only (room for the knees)
    half = footprint(table.leg, table.leg_top, table.leg_bottom) / 2
    for x, y in points:                                              # clear of the aprons
        assert 18 + half <= x <= 1600 - 18 - half and 18 + half <= y <= 900 - 18 - half
    legs = [f for f in fittings(table) if f.kind == "leg"]
    assert legs and {f.host for f in legs} == {"top"}
    assert max(s.origin[2] for f in legs for s in f.solids) == pytest.approx(742, abs=1)
    assert not drilling_plan(table).issues
    x0, x1, y0, y1 = max(table.plan_outline(), key=lambda r: r[3])
    assert (x0, x1, y1) == (-40, 1640, 940)


def test_a_bed_has_no_top_its_sides_and_bottom_joined_to_the_headboard_on_rows_of_legs():
    bed = Cabinet(**BED, shelf_count=3, top_front_overhang=20)
    assert bed.shelf_count == 0 and bed.top_front_overhang == 0
    parts = _roles(bed)
    assert "top" not in parts and "back_rail" not in parts
    head = parts["headboard"]
    assert head.size == (1636, 18, 1120) and head.position == (0, 2018, 0)
    assert parts["left"].size[1] == 2018 and parts["front_rail"].size[2] == 202
    plan = drilling_plan(bed)
    assert not plan.issues
    joints = {h.joint.rsplit("-", 1)[0] for h in plan.holes}
    assert {"left-headboard", "right-headboard", "bottom-headboard", "front_rail-left"} <= joints
    assert {h.face for h in plan.holes if h.role == "headboard"} == {"Y-"}
    assert len({round(y) for _, y in leg_positions(bed)}) >= 3          # rows under the long bottom too
    assert any("700" in note for note in drilling_notes(bed))              # the bed's note names its headboard


def test_rails_and_the_back_overhang_have_their_limits():
    open_box = Cabinet(back_type="none", back_rail_height=0)
    assert "back_rail" not in _roles(open_box)                         # a coffee table open at the back
    with pytest.raises(ValueError):
        Cabinet(body="table", height=450, back_rail_height=500)       # taller than the sides
    with pytest.raises(ValueError):
        Cabinet(body="table", front_rail_height=10)
    with pytest.raises(ValueError):
        Cabinet(body="sofa")
    assert Cabinet(top_back_overhang=30).top_back_overhang == 0         # only a table's top reaches past the back
    assert Cabinet(front_rail_height=80).front_rail_height == 0
    with pytest.raises(ValueError):
        Cabinet(body="bed", headboard_height=2000)


def test_the_templates_and_the_form_offer_tables_and_beds(qt_app):  # noqa: F811
    from mobilya.domain.presets import GROUPS, PRESETS_BY_KEY
    from mobilya.ui.cabinet_form import CabinetForm
    groups = dict(GROUPS)
    assert set(groups["Tables, desks and benches"]) == {"desk", "panel_table", "dining_table", "bench"}
    assert {"bed_double", "chest_of_drawers"} <= set(groups["Bedroom and living room"])   # bed_single: kept out
    for key in ("desk", "panel_table", "dining_table", "coffee_table", "bench", "wall_shelf", "bed_double",
                "bed_single", "chest_of_drawers"):
        assert not drilling_plan(PRESETS_BY_KEY[key].cabinet()).issues, key
    form = CabinetForm([])
    form.set_spec(Cabinet(**DINING))
    assert form.spec() == Cabinet(**DINING)
    hidden = {s.key for s in form.sections if s.isHidden()}
    assert {"doors", "drawers", "accessories"} <= hidden and "back" not in hidden      # its rails are in the back step
    assert not form.row_visible("back_type")
    assert form.row_visible("front_rail_height") and not form.row_visible("partition_count")
    form.choices["body"].setCurrentIndex(form.choices["body"].findData("bed"))
    assert form.spec().body == "bed" and form.row_visible("headboard_height") and not form.row_visible("shelf_count")
    form.choices["body"].setCurrentIndex(form.choices["body"].findData("carcass"))
    assert "doors" not in {s.key for s in form.sections if s.isHidden()}       # the drawers are on its step
