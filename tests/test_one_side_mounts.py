"""November 2026: the top over one side only and the bottom under one side only; the choices by pictures; the back
nailed on (overlay) as the standard; the help pictures on light paper."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain import drilling, hardware
from mobilya.domain.cabinet import Cabinet


def parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def test_a_top_over_the_left_side_only():
    c = Cabinet(width=600, height=720, depth=560, top_mount="over_left", top_left_overhang=20)
    p = parts(c)
    t = c.panel_thickness
    assert p["left"].size[2] == pytest.approx(p["right"].size[2] - t)       # the left side stops under the top
    assert p["top"].position[0] == pytest.approx(-20) and p["top"].size[0] == pytest.approx(600 - t + 20)
    holes = drilling.drilling_plan(c).holes
    faces = {(h.role, h.face) for h in holes if h.role in ("left", "right", "top") and "shelf" not in h.purpose}
    assert ("left", "Z+") in faces and ("top", "X+") in faces           # the left side's end, the top's right end
    assert ("right", "Z+") not in faces and ("top", "X-") not in faces


def test_a_bottom_under_the_right_side_only():
    c = Cabinet(width=600, height=720, depth=560, plinth_height=100, base_type="legs", bottom_mount="under_right")
    p = parts(c)
    assert p["right"].position[2] == pytest.approx(p["left"].position[2] + c.panel_thickness)
    assert p["bottom"].position[0] == pytest.approx(c.panel_thickness)
    assert p["bottom"].size[0] == pytest.approx(600 - c.panel_thickness)


def test_an_overhang_only_past_a_side_the_board_lies_on():
    with pytest.raises(ValueError):
        Cabinet(top_mount="over_left", top_right_overhang=20)
    with pytest.raises(ValueError):
        Cabinet(plinth_height=100, base_type="legs", bottom_mount="under_left", bottom_right_overhang=20)


def test_the_back_is_nailed_on():
    c = Cabinet()
    assert c.back_type == "surface"
    keys = {line.key for line in hardware.hardware(c)}
    assert "back_nail" in keys and "back_screw_3.5x16" not in keys


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_the_form_shows_the_mounts_by_pictures(qt_app):
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam"])
    top, bottom = form.choices["top_mount"], form.choices["bottom_mount"]
    assert [top._data[i] for i in range(top.count())] == ["inside", "over_left", "over_right", "over"]
    assert [bottom._data[i] for i in range(bottom.count())] == ["inside", "under_left", "under_right", "under"]
    for button in top.buttons() + bottom.buttons():
        assert button.text() == "" and not button.icon().isNull() and button.accessibleName()
    form.set_spec(Cabinet(top_mount="over_right"))
    assert form.spec().top_mount == "over_right"
    for key in ("height", "width", "depth"):
        assert form.fields[key].icon.pixmap() is not None


def test_the_help_pictures_are_on_light_paper(qt_app):
    from mobilya.ui.qt import QPalette
    from mobilya.ui.tips import TipPopup
    popup = TipPopup()
    paper = popup.drawing.palette().color(QPalette.ColorRole.Base)
    assert paper.lightness() > 230
