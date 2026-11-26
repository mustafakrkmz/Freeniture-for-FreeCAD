"""The workshop's October 2026 list: fronts never meet the boards behind them, appliances that tell themselves apart,
the top over the sides, drawers in any gap between the shelves (the gap map and the click flow of bound parts)."""
from dataclasses import replace
import itertools

import pytest

from mobilya.domain.appliances import DEFAULT_APPLIANCES, appliance_fittings
from mobilya.domain.bound import pick
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, hole_signature
from mobilya.domain.hardware import hardware
from mobilya.domain.production import part_code
from mobilya.services import overrides as ov
from mobilya.services.part_editor import describe
from tests.test_stage_bp2 import cabinet_model, ref, scene_with


def overlaps(cabinet: Cabinet) -> list[tuple[str, str]]:
    return [(a.role, b.role) for a, b in itertools.combinations(cabinet.parts(), 2)
            if all(min(a.position[i] + a.size[i], b.position[i] + b.size[i]) - max(a.position[i], b.position[i]) > 1e-6
                   for i in range(3))]


# ------------------------------------------------------------------------------------- 1, 2: fronts and the boards
@pytest.mark.parametrize("position", ["bottom", "top"])
def test_the_fixed_middle_panel_comes_to_the_front_between_inset_fronts(position):
    cabinet = Cabinet(door_count=2, drawer_count=1, drawer_height=150, drawer_position=position, door_overlay="inset")
    divider = next(p for p in cabinet.parts() if p.role == "divider")
    top = next(p for p in cabinet.parts() if p.role == "top")
    assert divider.position[1] == top.position[1] == 0.0            # flush with the carcass front, like the top
    assert divider.size[1] == pytest.approx(cabinet.interior_depth)
    assert overlaps(cabinet) == []


def test_an_inset_door_closes_the_space_a_click_finds_behind_it():
    inset = Cabinet(width=800, height=720, depth=560, door_count=1, shelf_count=2, door_overlay="inset")
    scene = scene_with(cabinet_model(inset))
    door = next(p for p in inset.parts() if p.role == "door_1")
    hit = pick.face_at(scene, (400, door.position[1], 600), "Cabinet", "door_1")
    space = pick.space_at(scene, hit)
    assert space.bounds["-y"].ref == ref("door_1", "+y")             # a shelf stops behind the door, not in it
    overlay = replace(inset, door_overlay="full")                     # an overlay door still never closes it
    scene = scene_with(cabinet_model(overlay))
    door = next(p for p in overlay.parts() if p.role == "door_1")
    space = pick.space_at(scene, pick.face_at(scene, (400, door.position[1], 600), "Cabinet", "door_1"))
    assert space.bounds["-y"].ref == ref("left", "-y")


# ------------------------------------------------------------------------------------- 3: appliances
def test_every_appliance_kind_has_its_own_look():
    from mobilya.services.kitchen import RunStyle, unit_for
    looks = {}
    for appliance in DEFAULT_APPLIANCES:
        if appliance.mount == "cutout":
            kind = "hob" if appliance.kind == "hob" else "sink"
            cabinet = Cabinet(width=900, height=820, depth=560, plinth_height=100, door_count=2, worktop_thickness=38,
                              cutout=kind, cutout_width=appliance.cutout[0], cutout_depth=appliance.cutout[1],
                              cutout_appliance=appliance.key)
        else:
            cabinet = unit_for(appliance, RunStyle()).spec
        (stand_in,) = [f for f in appliance_fittings(cabinet)]
        looks.setdefault(appliance.kind, set()).add(stand_in.tone)
        for solid in stand_in.solids:            # never into a board of its unit
            low, high = solid.bounds()
            for part in cabinet.parts():
                if part.role == "plinth":
                    continue
                assert not all(min(high[i], part.position[i] + part.size[i]) - max(low[i], part.position[i]) > 1e-6
                               for i in range(3)), (appliance.key, part.role)
    tones = [next(iter(t)) for t in looks.values()]
    assert all(len(t) == 1 for t in looks.values()) and len(set(tones)) == len(tones)
    sink = Cabinet(width=900, height=820, depth=560, door_count=2, worktop_thickness=38, cutout="sink",
                   cutout_width=760, cutout_depth=460, cutout_appliance="sink_drainer")
    hob = replace(sink, cutout="hob", cutout_width=560, cutout_depth=490, cutout_appliance="hob_60")
    assert any(s.kind == "cylinder" and s.direction == (0.0, 0.0, 1.0) and s.size[1] > 100
               for s in appliance_fittings(sink)[0].solids)            # the sink's tap
    assert sum(s.kind == "cylinder" for s in appliance_fittings(hob)[0].solids) == 4      # four cooking zones


# ------------------------------------------------------------------------------------- 4: the top over the sides
@pytest.mark.parametrize("connector", ["minifix", "dowel", "confirmat", "pocket"])
def test_the_top_over_the_sides_is_one_click_and_drilled_as_it_stands(connector):
    cabinet = Cabinet(door_count=2, partition_count=1, back_type="groove", connector=connector, top_mount="inside")
    page = describe(cabinet, ["top"])
    setting = page.setting("mount")
    assert setting.value == setting.rule == "inside" and         {v for v, _ in setting.choices} == {"inside", "over", "over_left", "over_right"}
    over = ov.set_value(cabinet, "top", "mount", "over")
    parts = {p.role: p for p in over.parts()}
    t = over.panel_thickness
    assert parts["top"].size[0] == over.width and parts["top"].position[0] == 0.0
    assert parts["left"].size[2] == parts["right"].size[2] == over.height - t
    assert ("Y", 2) in parts["top"].band_edges                     # its two ends show
    plan = drilling_plan(over)
    assert not plan.issues
    joints = {h.joint for h in plan.holes if h.role in ("left", "right") and h.joint.startswith(("left-top",
                                                                                                    "right-top"))}
    assert joints and not any(h.joint.startswith("top-") for h in plan.holes)
    groove = next(g for g in plan.grooves if g.role == "top")
    assert 0 < groove.low[0] and groove.high[0] < over.width       # stopped: never through its visible ends
    assert ov.set_value(over, "top", "mount", "inside").overrides == ()
    # Over the sides is the rule of a new cabinet (October 2026): the same boards without an exception.
    rule = replace(cabinet, top_mount="over")
    assert describe(rule, ["top"]).setting("mount").rule == "over" and rule.overrides == ()
    assert [(p.role, p.size, p.position) for p in rule.parts()] == [(p.role, p.size, p.position) for p in over.parts()]
    assert hole_signature(drilling_plan(rule)) == hole_signature(drilling_plan(over))


# ------------------------------------------------------------------------------------- 6, 7: drawers in a gap
def test_a_drawer_goes_into_any_gap_between_the_shelves():
    cabinet = Cabinet(height=2000, shelf_count=4, door_count=2, gap_drawers=(1002,))
    assert [(bay, gap) for bay, gap, *_ in cabinet.gaps()] == [(0, 1), (0, 2), (0, 3), (0, 4), (0, 5)]
    parts = {p.role: p for p in cabinet.parts()}
    face, shelf_1, shelf_2 = parts["drawer_12_face"], parts["shelf_01"], parts["shelf_02"]
    assert shelf_1.position[2] + shelf_1.size[2] < face.position[2] and \
        face.position[2] + face.size[2] < shelf_2.position[2]          # in gap 2, between shelves 1 and 2
    assert face.position[1] > 0                                       # behind the doors
    assert cabinet.handle_choice("drawer_12_face")[0] == "none"       # no handle to hit the doors
    assert overlaps(cabinet) == [] and not drilling_plan(cabinet).issues
    assert part_code("drawer_12_face") == "612" and cabinet.total_drawers == 1
    assert any(i.key.startswith("slide_") and i.quantity == 1 for i in hardware(cabinet))
    # A moved shelf takes its drawer along; without doors the drawer fills the opening and keeps its handle.
    moved = ov.set_value(cabinet, "shelf_02", "height", shelf_2.position[2] + 64)
    assert next(p for p in moved.parts() if p.role == "drawer_12_face").size[2] > face.size[2]
    open_ = replace(cabinet, door_count=0)
    assert next(p for p in open_.parts() if p.role == "drawer_12_face").position[1] == 0.0
    assert open_.handle_choice("drawer_12_face")[0] != "none"
    with pytest.raises(ValueError):
        Cabinet(shelf_count=1, gap_drawers=(1003,))                   # one shelf: gaps 1 and 2 only
    assert Cabinet(shelf_count=1).gap_at(400, 100) == (0, 1)


def test_the_gap_map_of_the_form_puts_a_drawer_into_the_clicked_gap(qtbot_free_app):
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam", "MDF"])
    form.set_spec(Cabinet(height=1400, shelf_count=2, door_count=2))
    form._refresh()
    # November 2026: the gap map keeps the state, the window shows it (the row is retired).
    assert not form.row_visible("gap_drawers") and form.row_visible("fronts_editor") and form.gap_map.gap_count() == 3
    form.gap_map.click_gap(0, 2)
    assert form.spec().gap_drawers == (1002,)
    form.gap_map.click_gap(0, 2)
    assert form.spec().gap_drawers == ()


@pytest.fixture
def qtbot_free_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])
