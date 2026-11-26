"""October 2026 requests: shelves and partitions set back from the front (one by one, all shelves, shelves following a
partition) with their pins, the new defaults (shelves flush, the top over the sides, a 20 mm plinth setback) and what
older models and files keep, and drawers between the shelves with an overlay front, a depth and a bottom joint."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import (
    DRAWER_BOTTOM_GROOVE_UP, LEGACY_DEFAULTS, PARAMETERS, SHELF_BACK_PLAY, SHELF_FRONT_SETBACK, Cabinet, from_native,
)
from mobilya.domain.drilling import SYSTEM_LINE, drilling_plan
from mobilya.services import overrides as ov
from mobilya.services import part_editor as pe


def parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def pins(cabinet, role):
    """y of the shelf pin holes (shelf_pin) on a board, in cabinet coordinates."""
    board = parts(cabinet)[role]
    return sorted({round(board.position[1] + h.origin[1], 1) for h in drilling_plan(cabinet).for_role(role)
                   if h.purpose == "shelf_pin"})


# ------------------------------------------------------------------------------------------- 2, 3, 4, 5: defaults
def test_a_new_cabinet_has_flush_shelves_a_top_over_the_sides_and_a_20_mm_plinth_setback():
    cabinet = Cabinet(height=820, plinth_height=100, shelf_count=1)
    p = parts(cabinet)
    assert cabinet.shelf_inset == 0 and p["shelf_01"].position[1] == 0
    assert p["shelf_01"].size[1] == cabinet.interior_depth - SHELF_BACK_PLAY
    assert cabinet.top_over and p["top"].size[0] == cabinet.width and p["left"].size[2] == 820 - 18
    assert cabinet.plinth_setback == 20 and p["plinth"].position[1] == 20
    assert pins(cabinet, "left") == [SYSTEM_LINE, cabinet.interior_depth - SYSTEM_LINE]
    assert not drilling_plan(cabinet).issues


def test_an_older_model_keeps_its_shelves_5_mm_back_and_its_top_between_the_sides():
    old = {prop: value for field, (prop, _) in PARAMETERS.items()
           for value in [getattr(Cabinet(width=900, shelf_count=2), field)]
           if field not in ("shelf_inset", "top_mount", "overrides", "rule_values", "hinge_system", "runner_system",
                            "bay_widths", "bay_shelves", "drawer_bays", "gap_drawers", "appliance_size",
                            "niche_heights")}
    spec = from_native(old)
    assert (spec.shelf_inset, spec.top_mount) == (LEGACY_DEFAULTS["shelf_inset"], LEGACY_DEFAULTS["top_mount"])
    p = parts(spec)
    assert p["shelf_01"].position[1] == SHELF_FRONT_SETBACK and not spec.top_over
    assert pins(spec, "left")[0] == SYSTEM_LINE                     # the pins stay on the 37 mm line
    assert from_native({**old, "ShelfInset": 0.0, "TopMount": "over"}).top_over


def test_a_project_file_of_version_1_0_keeps_what_it_was_made_with():
    from mobilya.services.project_json import SCHEMA_VERSION, read_project
    from tests.helpers import model_at
    from mobilya.services.project_json import export_data
    data = export_data({"label": "P", "code": "AK", "cabinets": [dict(model_at(Cabinet(shelf_count=2)), name="Cabinet")],
                        "solids": []})
    assert data["schema_version"] == SCHEMA_VERSION == "1.1"
    assert read_project(data).items[0].parameters["top_mount"] == "over"
    older = dict(data, schema_version="1.0")
    older["cabinets"] = [dict(c, parameters={k: v for k, v in c["parameters"].items()
                                             if k not in ("shelf_inset", "top_mount")}) for c in data["cabinets"]]
    spec = read_project(older).items[0].parameters
    assert (spec["shelf_inset"], spec["top_mount"]) == (5, "inside")


# ------------------------------------------------------------------------------------------- 2: every shelf set back
def test_every_shelf_set_back_takes_its_pins_with_it():
    cabinet = Cabinet(shelf_count=2, shelf_inset=40)
    p = parts(cabinet)
    assert p["shelf_01"].position[1] == p["shelf_02"].position[1] == 40
    assert p["shelf_01"].size[1] == cabinet.interior_depth - 40 - SHELF_BACK_PLAY
    # The front row stays 32 mm behind the shelf's front edge; the back row stays where it was.
    assert pins(cabinet, "left") == [40 + 32, cabinet.interior_depth - SYSTEM_LINE]
    assert not drilling_plan(cabinet).issues
    fixed = replace(cabinet, shelf_support="fixed")
    assert parts(fixed)["shelf_01"].position[1] == 40 and not drilling_plan(fixed).issues
    with pytest.raises(ValueError, match="sığ"):
        Cabinet(shelf_count=2, shelf_inset=500)


def test_one_shelf_is_set_back_in_5_mm_steps_or_to_any_value():
    cabinet = Cabinet(shelf_count=2)
    page = pe.describe(cabinet, ["shelf_02"])
    inset = page.setting("inset")
    assert inset.value == inset.rule == 0 and inset.step == 5
    stepped = ov.change(cabinet, pe.step_changes(cabinet, ["shelf_02"], "inset", 1, count=3))
    assert parts(stepped)["shelf_02"].position[1] == 15 and parts(stepped)["shelf_01"].position[1] == 0
    typed = ov.set_value(cabinet, "shelf_02", "inset", 23.5)
    assert parts(typed)["shelf_02"].position[1] == 23.5
    assert pins(typed, "left")[0] == SYSTEM_LINE and len(pins(typed, "left")) == 3     # 37 for shelf 1, 55.5 for 2
    assert [r.text for r in ov.exceptions(typed)] == ["Raf 2: önden 23,5 mm içeride"]
    with pytest.raises(ValueError, match="sığ"):
        ov.set_value(cabinet, "shelf_02", "inset", 480)
    assert ov.set_value(typed, "shelf_02", "inset", 0).overrides == ()


# ------------------------------------------------------------------------------------------- 1: a partition set back
def test_a_partition_is_set_back_and_the_shelves_beside_it_follow_when_aligned():
    cabinet = Cabinet(width=1200, partition_count=2, shelf_count=2, door_count=0)
    moved = ov.set_value(cabinet, "partition_1", "inset", 50)
    p = parts(moved)
    assert p["partition_1"].position[1] == 50 and p["partition_1"].size[1] == cabinet.interior_depth - 50
    assert p["partition_2"].position[1] == 0
    assert all(s.position[1] == 0 for s in p.values() if s.group == "shelf")      # not aligned: they stay
    # The pins on the partition stay on its board, 32 mm behind its front edge.
    assert pins(moved, "partition_1")[0] == 50 + 32 and not drilling_plan(moved).issues
    aligned = ov.set_value(moved, "partition_1", "shelves", True)
    p = parts(aligned)
    assert {s.role: s.position[1] for s in p.values() if s.group == "shelf"} == {
        "shelf_b1_01": 50, "shelf_b1_02": 50, "shelf_b2_01": 50, "shelf_b2_02": 50,
        "shelf_b3_01": 0, "shelf_b3_02": 0}
    assert pins(aligned, "left")[0] == 50 + 32 and pins(aligned, "right")[0] == SYSTEM_LINE
    assert not drilling_plan(aligned).issues
    # A shelf's own inset wins over the partition it would follow.
    own = ov.set_value(aligned, "shelf_b1_02", "inset", 10)
    assert parts(own)["shelf_b1_02"].position[1] == 10
    texts = [r.text for r in ov.exceptions(own)]
    assert "Ara Dikme 1: yanındaki raflar da onunla içeri girer" in texts


def test_fixed_shelves_never_stand_in_front_of_a_partition_they_are_jointed_into():
    cabinet = Cabinet(width=1200, partition_count=1, shelf_count=2, door_count=0, shelf_support="fixed")
    moved = ov.set_value(cabinet, "partition_1", "inset", 60)
    assert all(s.position[1] == 60 for s in moved.parts() if s.group == "shelf")
    assert not drilling_plan(moved).issues


def test_a_partition_carrying_hinges_or_runners_stays_at_the_front():
    with pytest.raises(ValueError, match="kapakları taşıyor"):
        ov.set_value(Cabinet(width=1200, partition_count=1, door_count=2), "partition_1", "inset", 50)
    with pytest.raises(ValueError, match="rayları"):
        ov.set_value(Cabinet(width=1200, partition_count=1, drawer_count=2, shelf_count=0, drawer_bays=(1,)),
                     "partition_1", "inset", 50)
    with pytest.raises(ValueError, match="sığ"):
        ov.set_value(Cabinet(width=1200, partition_count=1), "partition_1", "inset", 500)


# ------------------------------------------------------------------------------------------- 6: drawers in a gap
GAPS = dict(height=2000, shelf_count=4, door_count=0, gap_drawers=(1001, 1003, 1005))


def test_a_gap_drawer_front_can_lie_over_the_carcass_edges_as_wide_as_the_cabinet():
    inset = parts(Cabinet(**GAPS))
    over = Cabinet(**GAPS, gap_drawer_front="overlay")
    p = parts(over)
    for role in ("drawer_11_face", "drawer_13_face", "drawer_15_face"):
        face = p[role]
        assert face.position[1] == -over.front_thickness                      # in front of the carcass
        assert face.position[0] == over.front_gap / 2 and face.size[0] == over.width - over.front_gap
        assert inset[role].size[0] == over.width - 2 * 18 - over.front_gap      # inside the opening before
    t, gap = over.panel_thickness, over.front_gap
    assert p["drawer_11_face"].position[2] == gap / 2                           # the whole bottom covered
    shelf_2, shelf_3 = p["shelf_02"], p["shelf_03"]
    middle = p["drawer_13_face"]                                                # half of each shelf it shares
    assert middle.position[2] == pytest.approx(shelf_2.position[2] + t / 2 + gap / 2)
    assert middle.position[2] + middle.size[2] == pytest.approx(shelf_3.position[2] + t / 2 - gap / 2)
    assert p["drawer_15_face"].position[2] + p["drawer_15_face"].size[2] == over.height - gap / 2
    assert p["drawer_11_side_l"].position[1] == 0                               # the box starts at the carcass front
    assert over.handle_choice("drawer_13_face")[0] == "bar"
    assert not [i for i in drilling_plan(over).issues if i.code != "skipped"]


def test_behind_doors_a_gap_drawer_front_stays_inside_and_one_drawer_can_differ():
    doors = Cabinet(**dict(GAPS, door_count=2), gap_drawer_front="overlay")
    assert all(p.position[1] > 0 for p in doors.parts() if p.role.endswith("_face"))
    with pytest.raises(ValueError, match="Kapakların arkasında"):
        ov.set_value(Cabinet(**dict(GAPS, door_count=2)), "drawer_13_face", "front", "overlay")
    one = ov.set_value(Cabinet(**GAPS), "drawer_13_face", "front", "overlay")
    p = parts(one)
    assert p["drawer_13_face"].position[1] == -18 and p["drawer_11_face"].position[1] == 0


def test_a_gap_drawer_takes_a_depth_from_the_slides_that_fit():
    cabinet = Cabinet(**GAPS)
    assert cabinet.gap_drawer_depths(0, 3)[-1] == cabinet.gap_drawer_slide(0, 3) == 500
    page = pe.describe(cabinet, ["drawer_13_face"])
    assert {value for value, _ in page.setting("depth").choices} == {250, 300, 350, 400, 450, 500}
    short = ov.set_value(cabinet, "drawer_13_face", "depth", 350)
    assert parts(short)["drawer_13_side_l"].size[1] == 350 and parts(short)["drawer_11_side_l"].size[1] == 500
    assert parts(replace(cabinet, gap_drawer_depth=400))["drawer_11_side_l"].size[1] == 400
    with pytest.raises(ValueError, match="derin olabilir"):
        replace(cabinet, gap_drawer_depth=550)
    with pytest.raises(ValueError, match="derin olabilir"):
        ov.set_value(cabinet, "drawer_13_face", "depth", 600)


@pytest.mark.parametrize("joint", ["groove", "rabbet"])
def test_a_drawer_bottom_in_a_groove_or_a_rabbet_lies_in_its_walls(joint):
    nailed = Cabinet(**GAPS, drawer_count=1, drawer_height=200)
    cabinet = replace(nailed, drawer_bottom=joint)
    depth = cabinet.bottom_joint_depth(joint)
    plan = drilling_plan(cabinet)
    for prefix in ("drawer_1", "drawer_11", "drawer_13"):
        before, p = parts(nailed), parts(cabinet)
        bottom, side, front = p[f"{prefix}_bottom"], p[f"{prefix}_side_l"], p[f"{prefix}_front"]
        # The walls stand where the nailed bottom was and are as high as the box; the bottom reaches into them.
        assert side.position[2] == before[f"{prefix}_bottom"].position[2]
        assert side.size[2] == pytest.approx(before[f"{prefix}_side_l"].size[2] + cabinet.back_thickness)
        assert bottom.size[0] == pytest.approx(front.size[0] + 2 * depth)
        assert bottom.size[1] == pytest.approx(side.size[1] - 2 * cabinet.drawer_box_thickness + 2 * depth)
        up = DRAWER_BOTTOM_GROOVE_UP if joint == "groove" else 0.0
        assert bottom.position[2] == pytest.approx(side.position[2] + up)
        grooves = [g for g in plan.grooves if g.role.startswith(prefix + "_")]
        assert {g.role.removeprefix(prefix + "_") for g in grooves} == {"side_l", "side_r", "front", "back"}
        assert all(g.depth == depth for g in grooves)
        for groove in grooves:
            wall = p[groove.role]
            assert all(0 <= groove.low[i] <= groove.high[i] <= wall.size[i] + 1e-6 for i in range(3))
    assert not [i for i in plan.issues if i.code not in ("skipped",)]
    # One drawer by its own exception (the overlap of a bottom in its walls is by design).
    one = ov.set_value(nailed, "drawer_13_face", "bottom", joint)
    assert one.drawer_bottom_of("drawer_13") == joint and one.drawer_bottom_of("drawer_11") == "nailed"
