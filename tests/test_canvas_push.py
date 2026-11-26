"""Push / pull on the canvas: a line, a board or a side dragged moves only it — every other line stays
where it is in the room; it stops where a space would get too small; Ctrl pulls out a copy of a line. A space's clear
width and height typed exactly move one of its sides the same way."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.canvas.design import Design, clear_size, layout, push, size_space, split, split_equal
from mobilya.ui.qt import QtTest, Qt
from tests.test_canvas_direct import CTRL, _cabinet, _drag, _pixel, _split
from tests.test_canvas_gui import _design, qt_app, window  # noqa: F401 - the fixtures


def _places(design):
    return {k: round(v.at.value, 1) for k, v in layout(design).lines.items()}


def _three_bays():
    design = Design(1800, 720, 560, outer=(("left", 18), ("right", 18), ("bottom", 18), ("top", 18)))
    design = split(design, "S1", "x", "ratio", 0.5, "shared")         # D1 at 900
    design = split(design, "S3", "x", "from_low", 300, "shared")      # D2 at 1200
    return split_equal(design, "S2", "z", 3, "shared")               # D3, D4: three equal spaces in S2


def test_push_moves_only_what_is_pushed():
    design = _three_bays()
    before = _places(design)
    moved = push(design, "D1", 100)                                   # the upright: D2 stays where it is
    assert _places(moved) == {**before, "D1": 1000.0} and moved.divider("D1").rule == "width_low"
    assert moved.divider("D2").rule == "from_low"                      # each keeps its kind of relation
    wider = push(design, "right", 200)                                # pulled on the right: the last bay grows
    assert wider.width == 2000 and _places(wider) == before
    left = push(design, "left", -150)                                 # on the left: everything moves with the frame
    assert left.width == 1950 and _places(left)["D2"] == 1350 and _places(left)["D3"] == before["D3"]
    taller = push(design, "top", 100)                                 # equal spaces stay equal
    assert taller.height == 820 and _places(taller)["D3"] > before["D3"]
    with pytest.raises(ValueError, match="50 mm"):
        push(design, "D1", 290)                                       # past D2: the space between too small


def test_dragging_pushes_and_ctrl_pulls_out_a_copy(window):
    canvas = _cabinet(window, 1200, 720)
    _split(canvas, "S1", "x", "ratio", 0.5)                           # an upright at 600
    _split(canvas, "S3", "x", "from_low", 300)                        # another at 900
    view = canvas.view
    count = len(window.cad.transactions)
    QtTest.QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=_pixel(view, 600, 400))     # a click selects only
    assert view.selection == ("divider", "D1") and len(window.cad.transactions) == count
    _drag(view, (600, 400), (500, 400), Qt.KeyboardModifier.NoModifier)                     # pushed to the left
    assert _places(_design(window)) == {"D1": 500.0, "D2": 900.0} and len(window.cad.transactions) == count + 1
    _drag(view, (1200, 400), (1400, 400), Qt.KeyboardModifier.NoModifier)                   # the right side pulled
    design = _design(window)
    assert design.width == 1400 and _places(design) == {"D1": 500.0, "D2": 900.0}
    _drag(view, (900, 400), (1100, 400), CTRL)                                               # a copy of D2
    design = _design(window)
    assert len(design.dividers) == 3 and _places(design)["D3"] == pytest.approx(1100.0, abs=3)     # dropped: ±1 px
    assert design.divider("D3").kind == "shared"
    canvas._run("canvas_push", {"item": "left", "by": -100})                                # out on the left
    found = next(m for m in window.project["canvases"])
    assert _design(window).width == 1500 and found["placement"]["x"] == -100
    assert _places(_design(window))["D1"] == 600.0                                          # the same place in the room


def test_a_typed_size_moves_one_side_of_the_space():
    design = _three_bays()                          # S4 between D1 and D2 (282 mm), S5 on the right edge (573 mm)
    middle, _ = size_space(design, "S4", 400)       # auto: the line on its right; S5 gives the difference
    assert _places(middle)["D2"] == 1318 and _places(middle)["D1"] == 900 and clear_size(middle, "S5", "x") == 455
    edge, _ = size_space(design, "S5", 400)         # on the edge: its left line, the furniture keeps its width
    assert edge.width == 1800 and clear_size(edge, "S4", "x") == 455
    wider, shift = size_space(design, "S5", 700, width_side="high")       # its right side: the furniture grows
    assert wider.width == 1927 and shift == 0
    narrower, shift = size_space(design, "S6", 700, width_side="low")     # the left side: the origin moves
    assert narrower.width == 1627 and shift == 173
    both, _ = size_space(design, "S4", 400, width_side="both")
    assert _places(both)["D1"] == 841 and _places(both)["D2"] == 1259
    shared, _ = size_space(design, "S8", height=250, height_side="low")   # equal spaces above share: still exact
    assert clear_size(shared, "S8", "z") == 250 and clear_size(shared, "S9", "z") == 250
    with pytest.raises(ValueError, match="805"):
        size_space(design, "S4", 1000)
    with pytest.raises(ValueError, match="S6"):
        size_space(design, "S6", height=300, height_side="low")


def test_the_space_page_types_a_size_and_shows_it_first(window):
    canvas = _cabinet(window, 1200, 720)
    _split(canvas, "S1", "x", "ratio", 0.5)                           # S2 | S3, a panel at 600
    view = canvas.view
    view.select("space", "S2")
    assert canvas.space_size["x"].value() == 573 and "D1" in canvas.size_note.text()
    count = len(window.cad.transactions)
    canvas.space_size["x"].setValue(400)
    assert view.preview is not None and "S3 573 → 746 mm" in canvas.size_note.text()
    assert len(window.cad.transactions) == count                      # shown, not applied
    canvas.space_size["x"].setValue(1200)
    assert view.preview is None and not canvas.size_button.isEnabled() and "1096" in canvas.size_note.text()
    canvas.space_size["x"].setValue(400)
    canvas.size_button.click()
    assert len(window.cad.transactions) == count + 1 and _places(_design(window)) == {"D1": 427.0}
