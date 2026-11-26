"""November 2026 in the panel (in-memory FreeCAD): every drawer's own front height in the form (step 5) with the
block drawn, one drawer's height and depth on "This part"."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

DRAWERS = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=0, shelf_count=0, drawer_count=3)


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.panel.resize(420, 760)
    w.new_project()
    w.form.set_spec(DRAWERS)
    w.create_cabinet()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _spec(window):
    return Cabinet(**next(c for c in window.project["cabinets"] if c["name"] == "Cabinet")["parameters"])


def test_the_form_asks_every_drawer_its_height_and_draws_the_block(window):
    form = window.form
    each = form.drawer_mode.buttons()[2]                                   # "Each drawer its own", in the layout
    assert form.row_visible("drawer_mode") and not each.isHidden() and not form.row_visible("drawer_heights")
    each.click()
    assert form.row_visible("drawer_heights") and form.drawer_heights.count() == 3
    assert form.drawer_heights.picture.pitches == pytest.approx([620 / 3] * 3, abs=0.01)   # the common share
    form.drawer_heights.boxes[0].setValue(140)                              # a shallow drawer at the bottom
    form._refresh()
    assert form.drawer_heights.picture.pitches == [140.0, 240.0, 240.0]
    assert form.spec().drawer_heights == (140, 0, 0)
    form.drawer_heights.boxes[1].setValue(300)
    form.drawer_heights.boxes[2].setValue(300)                              # 740 mm in a 620 mm front
    form._refresh()
    assert form.drawer_heights.picture.problem and "620" in form.drawer_heights.picture.problem
    form.drawer_heights.split_equally()
    form._refresh()
    assert form.spec().drawer_heights == ()
    form.drawer_heights.boxes[2].setValue(160)
    window.update_cabinet()
    assert _spec(window).drawer_heights == (0, 0, 160)


def test_this_part_sets_one_drawers_height_and_depth(window):
    assert window.show_part_page(["drawer_1_face"])
    page = window.part_page
    height = page.page.setting("front_height")
    assert height is not None and round(height.value) == 207 and "front_height" in page.controls
    window.change_parts([("drawer_1_face", "front_height", 150)])           # the exact value, Enter
    spec = _spec(window)
    assert spec.drawer_heights == (150, 0, 206.7)                         # the next one takes the rest
    assert [round(p) for p in spec.drawer_pitches()] == [150, 263, 207]     # the drawer above took the rest
    assert not window.form_is_dirty()                                       # the form follows
    page.buttons["up:front_height"].click()                                 # ▲ 10 mm
    assert round(_spec(window).drawer_pitches()[0]) == 160
    window.change_parts([("drawer_1_face", "front_height", 500)])          # too much: refused with the reason
    assert "en az" in page.status.text()
    assert window.show_part_page(["drawer_2_face"])
    window.change_parts([("drawer_2_face", "depth", 400)])
    spec = _spec(window)
    sides = {p.role: p.size[1] for p in spec.parts() if p.role.endswith("_side_l")}
    assert sides == {"drawer_1_side_l": 500, "drawer_2_side_l": 400, "drawer_3_side_l": 500}


def test_a_click_on_a_drawer_front_sets_its_inside_height(window):
    assert window.show_part_page(["drawer_2_face"])
    page = window.part_page
    box = page.page.setting("box")
    assert box is not None and box.value == box.rule and box.step == 10
    window.change_parts([("drawer_2_face", "box", 100)])
    sides = {p.role: p.size[2] for p in _spec(window).parts() if p.role.endswith("_side_l")}
    assert sides["drawer_2_side_l"] == 100 and sides["drawer_1_side_l"] != 100
    page.buttons["up:box"].click()                                          # ▲ 10 mm
    assert {p.role: p.size[2] for p in _spec(window).parts()}["drawer_2_side_l"] == 110
    window.change_parts([("drawer_2_face", "box", 900)])                    # higher than its front: refused
    assert not page.status.isHidden() and "en fazla" in page.status.text()
