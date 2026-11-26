"""November 2026: the top and the bottom on a step of their own; the bottom between the sides or under them (reaching
past the carcass); the doors always keep to the sides and the partitions; drawers split equally stay equal under a top
or over a bottom reaching past the front, also when the overhang is given after the drawers."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

LEGS = dict(width=800, height=720, depth=560, plinth_height=100, base_type="legs", shelf_count=1)


def _parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def _fronts(cabinet):
    return {p.role: p for p in cabinet.parts() if p.group == "front"}


# ------------------------------------------------------------------------------------------------ the bottom
def test_a_bottom_under_the_sides_carries_them_and_is_jointed_to_them():
    cabinet = Cabinet(**LEGS, door_count=2, bottom_mount="under", back_type="groove")
    parts = _parts(cabinet)
    t = cabinet.panel_thickness
    bottom, left, top = parts["bottom"], parts["left"], parts["top"]
    assert bottom.size[0] == 800 and bottom.position == (0.0, 0.0, 100.0)
    assert left.position[2] == 100 + t and left.size[2] == 720 - 100 - 2 * t   # on the bottom, under the top
    assert {("Y", "min"), ("X", "min"), ("X", "max")} <= set(bottom.banded_ends())   # its front and both ends show
    assert parts["partition_1"].position[2] == 100 + t if "partition_1" in parts else True
    plan = drilling_plan(cabinet)
    assert not plan.issues
    assert {h.face for h in plan.holes if h.role == "bottom" and h.purpose in ("cam_bolt", "dowel_face")} == {"Z+"}
    assert {h.face for h in plan.holes if h.role == "left" and h.purpose == "dowel_edge"} == {"Z-", "Z+"}
    groove = next(g for g in plan.grooves if g.role == "bottom")
    assert groove.low[0] > 0 and groove.high[0] < bottom.size[0]      # never through its visible ends
    side = next(g for g in plan.grooves if g.role == "left")
    assert side.low[2] == 0                                            # from the side's own lower edge
    hung = Cabinet(width=600, height=700, depth=320, plinth_height=0, door_count=1, hung=True, bottom_mount="under")
    assert ("Z", "min") not in _parts(hung)["left"].banded_ends()      # the bottom covers the sides' lower edges


def test_a_bottom_reaching_past_the_carcass_and_what_it_refuses():
    cabinet = Cabinet(**LEGS, door_count=2, bottom_mount="under", bottom_front_overhang=20, bottom_left_overhang=15,
                      bottom_right_overhang=10)
    bottom, side = _parts(cabinet)["bottom"], _parts(cabinet)["left"]
    assert bottom.position == (-15.0, -20.0, 100.0) and bottom.size[:2] == (825.0, side.size[1] + 20)
    assert cabinet.outer_left == 15 and cabinet.outer_right == 10
    assert min(r[2] for r in cabinet.plan_outline()) == -20
    with pytest.raises(ValueError, match="plinth|[Bb]aza"):
        Cabinet(width=600, height=720, depth=560, plinth_height=100, base_type="plinth", bottom_mount="under")
    with pytest.raises(ValueError):
        Cabinet(**LEGS, bottom_front_overhang=20)                     # an overhang lies under the sides
    with pytest.raises(ValueError):
        Cabinet(**LEGS, bottom_mount="under", bottom_left_overhang=20, filler_left=50)
    with pytest.raises(ValueError):
        Cabinet(**LEGS, bottom_mount="sideways")
    table = Cabinet(width=1200, height=750, depth=600, body="table", bottom_mount="under", bottom_front_overhang=20)
    assert table.bottom_mount == "inside" and table.bottom_front_overhang == 0


# ------------------------------------------------------------------------------------------------ the fronts
def test_the_doors_keep_to_the_sides_and_the_partitions_whatever_overhangs():
    plain = Cabinet(**LEGS, door_count=1, partition_count=1)
    over = replace(plain, top_front_overhang=30, top_left_overhang=40, top_right_overhang=25, bottom_mount="under",
                   bottom_front_overhang=20, bottom_left_overhang=40, bottom_right_overhang=25)
    for role, door in _fronts(plain).items():
        moved = _fronts(over)[role]
        assert (moved.position[0], moved.size[0]) == (door.position[0], door.size[0])     # across: the same
    t = plain.panel_thickness
    door = _fronts(over)["door_b1_1"]
    assert door.position[2] == pytest.approx(100 + t + plain.front_gap / 2)              # over the bottom
    assert door.position[2] + door.size[2] == pytest.approx(720 - t - plain.front_gap / 2)  # under the top


@pytest.mark.parametrize("given", [dict(top_front_overhang=30),
                                   dict(top_front_overhang=30, bottom_mount="under", bottom_front_overhang=20),
                                   dict(bottom_mount="under", bottom_front_overhang=20)])
def test_drawers_split_equally_stay_equal_when_an_overhang_comes_after_them(given):
    drawers = Cabinet(**{**LEGS, "shelf_count": 0}, door_count=0, drawer_count=4)
    before = sorted(round(p.size[2], 3) for p in _fronts(drawers).values())
    assert len(set(before)) == 1
    after = replace(drawers, **given)                     # the drawers first, then the top (or the bottom) overhang
    heights = [round(p.size[2], 3) for p in _fronts(after).values()]
    assert len(set(heights)) == 1 and heights[0] < before[0]
    t = drawers.panel_thickness
    lost = t * (bool(given.get("top_front_overhang")) + bool(given.get("bottom_front_overhang")))
    assert heights[0] == pytest.approx(before[0] - lost / 4, abs=0.01)
    assert sum(after.drawer_pitches()) == pytest.approx(after.drawer_zone_height())


def test_fixed_drawers_keep_their_height_under_a_top_reaching_past_the_front():
    cabinet = Cabinet(**LEGS, door_count=1, drawer_count=2, drawer_height=150, drawer_position="top",
                      top_front_overhang=30)
    faces = [p for p in cabinet.parts() if p.role.endswith("_face")]
    assert {round(p.size[2], 3) for p in faces} == {150 - cabinet.front_gap}
    each = Cabinet(**{**LEGS, "shelf_count": 0}, door_count=0, drawer_count=3, drawer_heights=(200, 0, 0),
                   top_front_overhang=30, bottom_mount="under", bottom_front_overhang=20)
    pitches = each.drawer_pitches()
    assert pitches[0] == 200 and pitches[1] == pitches[2] and sum(pitches) == pytest.approx(each.drawer_zone_height())


# ------------------------------------------------------------------------------------------------ the form
@pytest.fixture
def form(qt_app):  # noqa: F811
    from mobilya.ui.cabinet_form import CabinetForm
    widget = CabinetForm(["Suntalam", "MDF"])
    widget.set_spec(Cabinet(**LEGS, door_count=2))
    return widget


def test_the_top_and_the_bottom_have_their_own_step_after_the_size(form):
    order, _ = form.layout_state()
    assert order[:3] == ["type", "size", "tops"]
    step = form.step("tops")
    assert form.choices["top_mount"] in step.findChildren(type(form.choices["top_mount"]))
    assert form.choices["bottom_mount"] in step.findChildren(type(form.choices["bottom_mount"]))
    assert step.number == 3
    bottom = form.choices["bottom_mount"]
    bottom.setCurrentIndex(bottom.findData("under"))
    assert form.spec().bottom_mount == "under" and not form.row_visible("bottom_front_overhang")
    form.bottom_overhang.setChecked(True)
    form.inputs["bottom_front_overhang"].setValue(20)
    form.inputs["bottom_left_overhang"].setValue(15)
    spec = form.spec()
    assert (spec.bottom_front_overhang, spec.bottom_left_overhang) == (20, 15)
    assert "alt" in step.summary.lower() or "bottom" in step.summary.lower()
    form.set_spec(spec)
    assert form.bottom_overhang.isChecked() and form.inputs["bottom_front_overhang"].value() == 20
    form.bottom_overhang.setChecked(False)
    assert form.spec().bottom_front_overhang == 0 and form.spec().bottom_mount == "under"


def test_with_a_plinth_the_bottom_stays_between_the_sides(form):
    form.base_kind.setCurrentIndex(form.base_kind.findData("plinth"))
    bottom = form.choices["bottom_mount"]
    bottom.setCurrentIndex(bottom.findData("under"))
    assert bottom.currentData() == "inside" and form.row_visible("bottom_note")
    assert not form.row_visible("bottom_overhang") and form.spec().bottom_mount == "inside"
