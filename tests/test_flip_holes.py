"""October 2026: a board's cam lock housings or pocket holes drilled into its other large face (a part exception)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, faced_roles
from mobilya.errors import FurnitureError
from mobilya.services import overrides as ov
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


def _faces(cabinet, role, purposes):
    return {h.face for h in drilling_plan(cabinet).holes if h.role == role and h.purpose in purposes}


@pytest.mark.parametrize("connector, purpose", [("minifix", "cam_housing"), ("pocket", "pocket")])
def test_the_housings_or_pockets_go_to_the_other_face_and_the_bolts_stay(connector, purpose):
    cabinet = Cabinet(connector=connector, shelf_count=1, door_count=1)
    flipped = ov.change(cabinet, [("bottom", "flip_holes", True)], 0.0)
    before, after = _faces(cabinet, "bottom", {purpose}), _faces(flipped, "bottom", {purpose})
    assert len(before) == len(after) == 1 and before != after and before.pop()[0] == after.pop()[0]
    others = {"cam_bolt", "cam_channel", "dowel_edge", "dowel_face"}
    assert [h for h in drilling_plan(cabinet).holes if h.purpose in others] == \
        [h for h in drilling_plan(flipped).holes if h.purpose in others]
    item = next(a for a in ov.adjustable(flipped, "bottom") if a.key == "flip_holes")
    assert item.current is True and item.rule is False


def test_only_a_board_with_housings_or_pockets_offers_it():
    doweled = Cabinet(connector="dowel", shelf_count=1, door_count=1)
    assert faced_roles(doweled) == set()
    assert "flip_holes" not in {a.key for a in ov.adjustable(doweled, "bottom")}
    with pytest.raises((FurnitureError, ValueError)):
        ov.change(doweled, [("bottom", "flip_holes", True)], 0.0)
    assert "flip_holes" not in {a.key for a in ov.adjustable(Cabinet(door_count=1), "door_1")}


def test_the_part_page_toggles_it(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    w.form.set_spec(Cabinet(shelf_count=1, door_count=1))
    w.create_cabinet()
    w.show_part_page(["bottom"])
    button = w.part_page.buttons["set:flip_holes"]
    assert button.isCheckable() and not button.isChecked()
    button.click()
    model = next(c for c in w.project["cabinets"] if c["name"] == w.selected)
    assert Cabinet(**model["parameters"]).overrides_by_role()["bottom"]["flip_holes"] is True
    w.part_page.buttons["set:flip_holes"].click()                  # pressed again: back to the rule
    model = next(c for c in w.project["cabinets"] if c["name"] == w.selected)
    assert "flip_holes" not in Cabinet(**model["parameters"]).overrides_by_role().get("bottom", {})
    w.panel.close()
