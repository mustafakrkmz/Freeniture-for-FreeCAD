"""Stage C+ in the guided form: drawer bays, worktop cut-outs, L shelf cleats, the other wall of a left corner."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest
from mobilya.ui.qt import QApplication

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.settings import Settings
from mobilya.ui.app import MobilyaApp
from tests.helpers import model_at
from tests.test_stage_c_gui import choose


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def load_project(window, models):
    for i, model in enumerate(models):
        model["name"] = f"Cabinet{i}"
        model["fronts_visible"] = True
    env = {"freecad_version": ["1", "0", "2"], "documents": ["Doc"]}
    window._success({"kind": "select", "environment": env, "document": "Doc", "selected": None,
                     "project": {"document": "Doc", "label": "Mutfak", "file": "", "cabinets": models,
                                 "worktops": [], "worktops_stale": False}, "path": None})
    window._enter_create_mode()


def test_drawer_bays_are_chosen_with_one_box_per_bay(window):
    form = window.form
    window.inputs["width"].setValue(1500)
    window.inputs["partition_count"].setValue(2)
    assert not form.row_visible("drawer_bays")
    window.inputs["drawer_count"].setValue(3)
    choose(form.drawer_mode, "auto")
    assert form.row_visible("drawer_bays") and form.drawer_bays.count() == 3
    # Equal drawers in every bay: no shelves or doors anywhere.
    assert window.inputs["door_count"].value() == 0 and not form.fields["door_count"].isEnabled()
    form.drawer_bays.boxes[0].setChecked(False)
    form.drawer_bays.boxes[2].setChecked(False)
    assert form.fields["door_count"].isEnabled()           # the other bays keep shelves and doors
    window.inputs["door_count"].setValue(1)
    window.inputs["shelf_count"].setValue(1)
    spec = window._spec()
    assert spec.drawer_bays == (2,) and spec.total_drawers == 3 and spec.total_doors == 2
    assert window._spec_error == ""
    form.drawer_bays.boxes[1].setChecked(False)             # the last ticked bay cannot be emptied
    assert form.drawer_bays.values() == (2,)
    window.inputs["partition_count"].setValue(0)
    assert not form.row_visible("drawer_bays") and window._spec().drawer_bays == ()


def test_cut_out_offers_the_sizes_that_fit(window):
    form = window.form
    assert not form.row_visible("cutout")
    form.toggles["worktop"].setChecked(True)
    assert form.row_visible("cutout") and not form.row_visible("cutout_size")
    window.inputs["width"].setValue(600)
    choose(window.choices["cutout"], "sink")
    sizes = [form.cutout_size.itemData(i) for i in range(form.cutout_size.count())]
    assert sizes == [(560.0, 460.0), None]                  # 760 and 860 wide do not fit 600
    spec = window._spec()
    assert (spec.cutout, spec.cutout_width, spec.cutout_depth, spec.cutout_position) == ("sink", 560, 460, 0)
    form.cutout_size.setCurrentIndex(1)                     # other size
    assert form.row_visible("cutout_width") and window.inputs["cutout_width"].maximum() == 564
    window.inputs["cutout_width"].setValue(700)             # clamped between the sides, never an error
    assert window._spec().cutout_width == 564 and window._spec_error == ""
    window.inputs["cutout_width"].setValue(400)
    form.cutout_centred.setChecked(False)
    assert form.row_visible("cutout_position")
    window.inputs["cutout_position"].setValue(10)           # moved back inside: centre at least 18 + 200
    assert window._spec().cutout_position == 218
    choose(window.choices["cutout"], "hob")
    assert window._spec().cutout == "hob" and window._spec_error == ""
    # A wall cabinet has no worktop and so no cut-out.
    window.position_inputs["z"].setValue(1450)
    assert not form.row_visible("cutout") and window._spec().cutout == "none"


def test_l_corner_offers_shelf_cleats(window):
    window.preset_selector.setCurrentIndex(window.preset_selector.findData("corner_base"))
    window.apply_preset()
    form = window.form
    assert form.row_visible("corner_cleats") and form.corner_cleats.isChecked()
    form.corner_cleats.setChecked(False)
    assert window._spec().corner_cleats is False
    window.inputs["shelf_count"].setValue(0)
    assert not form.row_visible("corner_cleats")
    choose(window.choices["corner_type"], "none")
    assert not form.row_visible("corner_cleats") and window._spec().corner_cleats is True


@pytest.mark.parametrize("key", ["corner_base", "blind_corner_base"])
def test_other_wall_of_a_left_corner_is_offered_and_placed(window, key):
    corner = model_at(PRESETS_BY_KEY[key].cabinet(corner_side="left"), 0, label="Köşe")
    load_project(window, [corner])
    form = window.form
    assert form.row_visible("run_wall")
    spec = Cabinet(width=600, door_count=1, height=820, plinth_height=100)
    assert window._placement(spec, creating=True)["rotation"] == 0
    choose(form.run_wall, "other")
    placement = window._placement(spec, creating=True)
    assert placement["rotation"] == 90 and placement["x"] == pytest.approx(560)
    form.auto_position.setChecked(False)
    assert not form.row_visible("run_wall") and window._placement(spec, creating=True)["rotation"] == 0


def test_no_other_wall_without_a_left_corner(window):
    load_project(window, [model_at(Cabinet(width=600, door_count=1), 0, label="Alt")])
    assert not window.form.row_visible("run_wall")


def test_a_cut_out_takes_away_the_partitions_and_the_grooved_back(window):
    # Review fix: the form can no longer build a partition under a sink, or a grooved back without a top.
    form = window.form
    form.toggles["worktop"].setChecked(True)
    window.inputs["width"].setValue(1200)
    window.inputs["partition_count"].setValue(1)
    choose(window.choices["back_type"], "groove")
    choose(window.choices["cutout"], "sink")
    spec = window._spec()
    assert spec.cutout == "sink" and spec.partition_count == 0 and spec.back_type != "groove"
    assert spec.top_rails and window._spec_error == ""
    assert not form.row_visible("partition_count")
    choose(window.choices["cutout"], "none")
    assert form.row_visible("partition_count")
