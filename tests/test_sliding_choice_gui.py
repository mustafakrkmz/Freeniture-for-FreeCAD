"""November 2026: sliding doors chosen by their track type (top-hung or bottom-running), then whose system; the same
choice on a sliding door's page; every hinged door says which hinge it takes (straight, half crank, inset crank)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY as P
from tests.test_placement_gui import app  # noqa: F401 (fixture)


def test_the_track_type_filters_the_systems_and_says_what_they_give(app):
    form = app.form
    form.set_spec(P["sliding_wardrobe"].cabinet())
    form.sliding_carrier.setCurrentIndex(form.sliding_carrier.findData("top"))
    keys = [form.sliding_choice.itemData(i) for i in range(form.sliding_choice.count())]
    assert keys[0] == "generic:top" and "generic:bottom" not in keys
    assert "hafele_slido_classic_40_if_c" in keys and "hettich_slideline_m_inset_2" not in keys
    assert "kg" in form.sliding_facts.text() and "mm" in form.sliding_facts.text()
    assert app._spec().sliding_system == "top"
    index = form.sliding_choice.findData("hafele_slido_classic_40_if_c")
    form.sliding_choice.setCurrentIndex(index)
    spec = app._spec()
    assert spec.sliding_maker is not None and spec.sliding_maker.key == "hafele_slido_classic_40_if_c"
    form.set_spec(replace(P["sliding_wardrobe"].cabinet(), sliding_system="bottom"))
    assert form.sliding_carrier.currentData() == "bottom"                     # read back from the cabinet


def test_a_sliding_doors_page_changes_the_track(app):
    form = app.form
    app._enter_create_mode()
    form.set_spec(P["sliding_wardrobe"].cabinet())
    app.create_cabinet()
    model = app.project["cabinets"][-1]
    app.select_cabinet(model["name"])
    role = Cabinet(**model["parameters"]).door_leaves()[0].role
    app.select_parts(app.selected, [role])
    assert "sliding_carrier:top" in app.part_page.buttons and "sliding_system" in app.part_page.controls
    app.part_page.buttons["sliding_carrier:top"].click()                    # the other type: its generic system
    assert Cabinet(**app._selected_model()["parameters"]).sliding_system == "top"
    assert app.set_sliding_system("hafele_slido_classic_40_if_c")
    assert app.sliding_choices()[0] == "hafele_slido_classic_40_if_c"
    assert not app.set_sliding_system("hettich_topline_l")                   # in front of the carcass: not built yet


@pytest.mark.parametrize("overlay, arm", [("full", "full"), ("half", "half"), ("inset", "inset")])
def test_every_hinged_door_says_which_hinge_it_takes(app, overlay, arm):
    app._enter_create_mode()
    app.form.set_spec(replace(P["kitchen_base"].cabinet(), door_overlay=overlay))
    app.create_cabinet()
    model = app.project["cabinets"][-1]
    app.select_cabinet(model["name"])
    found, why = app.hinge_info(["door_1"])
    assert found == arm and why
    app.select_parts(app.selected, ["door_1"])
    assert "hinge_arm" in app.part_page.controls
    from mobilya.domain.drilling import HINGE_ARMS
    from mobilya.i18n import tr
    assert tr(HINGE_ARMS[arm]) in app.form.system_notes["hinge"].text()      # the form's hinges, by door
