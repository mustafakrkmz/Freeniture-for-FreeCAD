"""A common door over several spaces (Shift + click them), and an arm's number and boards: the arm grown after S2 and
S3 is S4, and a new section beyond it keeps an upright between them."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.canvas import faces, fronts
from mobilya.domain.canvas.design import (
    Design, cover, grow, layout, merge, set_function, side_board, split, split_equal, uncover,
)
from mobilya.ui.qt import QtTest, Qt
from tests.test_canvas_direct import _cabinet, _pixel
from tests.test_canvas_gui import _design, qt_app, window  # noqa: F401 - the fixtures

SIDES = tuple((side, 18.0) for side in ("left", "right", "bottom", "top", "back"))


def _body_and_arm():
    design = split_equal(Design(1800, 600, 450, outer=SIDES), "S1", "z", 2, "shared")      # S2 below, S3 above
    return grow(design, "S2", "right", 600)


def test_an_arm_takes_the_next_number_and_a_section_beyond_keeps_its_upright():
    design = _body_and_arm()
    assert [s.id for s in design.occupied()] == ["S2", "S3", "S4"]
    beyond = grow(design, "S4", "right", 600)
    new = next(s.id for s in beyond.occupied() if s.id not in ("S2", "S3", "S4"))
    assert new == "S8" and side_board(beyond, "S4", "right") == ("S4:right", 18.0)      # an upright, not a line


def test_a_common_door_over_spaces_making_one_rectangle():
    design = _body_and_arm()
    body = cover(design, ["S1"], 2)                                  # a split space stands for its spaces
    doors = [c for c in fronts.cells(body, layout(body)) if c.kind == "door"]
    assert [(c.key, c.hinge, c.board) for c in doors] == [("S2:door1", "left", "outer:left"),
                                                          ("S2:door2", "right", "D2")]
    assert {"S2:door1", "S2:door2"} <= set(faces.parts(body, "C")) and Design.from_json(body.text()) == body
    wide = cover(design, ["S2", "S4"])                               # the body's bottom and the arm beside it
    assert fronts.cells(wide, layout(wide))[0].members == ("S2", "S4")
    with pytest.raises(ValueError, match="S3, S4"):
        cover(design, ["S3", "S4"])                                  # not a rectangle
    with pytest.raises(ValueError, match="S2"):
        set_function(body, "S2", "doors")                            # behind the common door
    halves = split(body, "S2", "x", "ratio", 0.5)                    # split behind it: both halves stay behind
    assert halves.covers[0].spaces == ("S3", "S8", "S9")
    assert merge(halves, halves.dividers[-1].id).covers[0].spaces == ("S2", "S3")
    assert uncover(body, "S3").covers == ()


def test_shift_click_selects_several_spaces_and_gives_them_a_common_door(window):
    canvas = _cabinet(window, 1200, 720)
    canvas.equal_count.setValue(2)
    canvas.view.select("space", "S1")
    canvas.equal_buttons["z"].click()                                # S2 below, S3 above
    view = canvas.view
    QtTest.QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=_pixel(view, 600, 150))
    QtTest.QTest.mouseClick(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier,
                            _pixel(view, 600, 550))
    assert view.selection == ("spaces", "S2,S3") and canvas.context.currentIndex() == 4
    assert canvas.cover_button.isEnabled() and canvas.cover_count.value() == 2     # wide: two doors offered
    canvas.cover_button.click()
    assert _design(window).covers[0].spaces == ("S2", "S3")
    assert {"S2:door1", "S2:door2"} <= {m.get("canvas_key") for m in window.project["bound"]}
