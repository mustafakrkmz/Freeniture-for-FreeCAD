"""November 2026: "None" as the carcass connector and as the shelf support. A cabinet with no connector gets no holes
in its carcass joints and no connector in its hardware; shelves without supports get no holes in them or in the boards
beside them (the full 32 mm rows too), and nothing goes into the drilling plan for them."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import CONNECTOR_CHOICES, SHELF_SUPPORT_CHOICES, Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import drilling_notes
from mobilya.domain.presets import PRESETS_BY_KEY

JOINT_PURPOSES = {"cam_housing", "cam_channel", "cam_bolt", "dowel_edge", "dowel_face", "confirmat_through",
                  "confirmat_pilot", "pocket", "angle_pilot", "cabineo_pocket", "cabineo_screw"}
SHELF_PURPOSES = {"shelf_pin", "shelf_pin_adjust", "rafix_bolt", "rafix_bolt_adjust", "rafix_housing",
                  "hidden_support", "hidden_support_adjust", "hidden_support_shelf"}
CONNECTOR_COUNTS = {"minifix", "dowel", "confirmat", "pocket", "angle", "cabineo"}


def _purposes(cabinet, elevation=0.0):
    return {h.purpose for h in drilling_plan(cabinet, elevation).holes}


@pytest.mark.parametrize("key", ["kitchen_base", "wardrobe", "bookcase_split", "corner_base", "chest_of_drawers"])
def test_no_connector_drills_no_joint_and_counts_none(key):
    preset = PRESETS_BY_KEY[key]
    cabinet = preset.cabinet(shelf_count=2) if key == "bookcase_split" else preset.cabinet()
    assert _purposes(cabinet, preset.elevation) & JOINT_PURPOSES          # it had connectors
    bare = replace(cabinet, connector="none")
    plan = drilling_plan(bare, preset.elevation)
    assert not {h.purpose for h in plan.holes} & JOINT_PURPOSES
    assert not set(plan.counts) & CONNECTOR_COUNTS
    assert "none" in CONNECTOR_CHOICES and drilling_notes(bare, plan)        # the notes say it in words
    # the rest stays: hinges, runners and shelf pins are drilled as before
    kept = _purposes(cabinet, preset.elevation) - JOINT_PURPOSES
    assert kept <= {h.purpose for h in plan.holes}


def test_a_board_of_its_own_without_connectors():
    cabinet = Cabinet(width=800, height=720, depth=560, shelf_count=1, partition_count=1)
    plan = drilling_plan(replace(cabinet, overrides=(("partition_1", "connector", "none"),)))
    joined = {h.joint.split("-")[0] for h in plan.holes if h.purpose in JOINT_PURPOSES and h.joint}
    assert "partition_1" not in joined and {"bottom", "top"} & joined


@pytest.mark.parametrize("line", ["shelves", "full"])
def test_shelves_without_supports_leave_no_holes(line):
    cabinet = Cabinet(width=900, height=2000, depth=580, partition_count=1, shelf_count=3, door_count=2,
                      shelf_pin_line=line)
    assert _purposes(cabinet) & SHELF_PURPOSES
    bare = replace(cabinet, shelf_support="none")
    plan = drilling_plan(bare)
    assert not {h.purpose for h in plan.holes} & SHELF_PURPOSES
    assert not {"shelf_pin", "rafix", "hidden_support"} & set(plan.counts)
    assert "none" in SHELF_SUPPORT_CHOICES and not bare.shelf_fixed("shelf_b1_1")
    assert [p for p in bare.parts() if p.group == "shelf"]          # the shelves are still there


def test_one_shelf_without_supports():
    cabinet = Cabinet(width=600, height=1200, depth=400, shelf_count=2)
    pins = [h for h in drilling_plan(cabinet).holes if h.purpose == "shelf_pin"]
    one = replace(cabinet, overrides=(("shelf_01", "support", "none"),))
    left = [h for h in drilling_plan(one).holes if h.purpose == "shelf_pin"]
    assert 0 < len(left) < len(pins)


def test_everything_none_leaves_an_empty_plan():
    plan = drilling_plan(Cabinet(width=600, height=1200, depth=400, shelf_count=3, door_count=0,
                                 connector="none", shelf_support="none", back_type="none"))
    assert not plan.holes and not plan.counts


def test_the_form_offers_none_for_both(qt_app):  # noqa: F811
    from mobilya.ui.cabinet_form import CabinetForm
    from mobilya.ui.choice_icons import icon
    form = CabinetForm(["Suntalam"])
    for key in ("connector", "shelf_support"):
        tiles = form.choices[key]
        index = tiles.findData("none")
        assert index >= 0, key
        tiles.setCurrentIndex(index)
        assert icon(key, "none") is not None and not icon(key, "none").isNull()
    spec = form.spec()
    assert spec.connector == "none" and spec.shelf_support == "none"
    from mobilya.i18n import tr
    assert form.hole_template_note.text().startswith(tr("No connectors: nothing is drilled for the carcass joints."))


@pytest.fixture
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])
