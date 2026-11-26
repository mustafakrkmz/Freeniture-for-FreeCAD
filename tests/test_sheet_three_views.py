"""November 2026: the three views on a drawing sheet in one click, laid out as the first-angle projection (the
European method) lays them out: the top view under the front view, the left side view to its right, in line and at
one scale. The left side view is the right one mirrored (the front on its right); a section is taken from it the
right way round; the arrow keys move the chosen view (one Undo takes a row of presses back); hidden edges are paler
and a view's outline thicker than its other edges."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import sections as S
from mobilya.services import sheets as SH
from tests.test_sheets_gui import _paint, _sheet, window  # noqa: F401 (fixture)
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

CABINET = P["kitchen_base"].cabinet()


def test_the_left_side_view_is_the_right_one_mirrored():
    right, left = S.view_extent(CABINET, "side"), S.view_extent(CABINET, "left")
    assert left == pytest.approx((-right[2], right[1], -right[0], right[3]))
    outlines = {role: box for role, _, box in S.view_outlines(CABINET, "left")}
    for role, _, box in S.view_outlines(CABINET, "side"):
        assert outlines[role] == pytest.approx((-box[2], box[1], -box[0], box[3]))
    doors = [box for role, _, box in S.view_outlines(CABINET, "left") if role.startswith("door")]
    assert doors and all(box[2] > -10 for box in doors)                # the fronts on the right (Y 0 is u 0)
    order = [role for role, _, _ in S.view_outlines(CABINET, "left")]
    assert order.index("left") > order.index("right")                  # the left side is nearest: drawn last
    assert S.view_hidden(CABINET, "left")


def test_three_views_lie_in_line_as_the_first_angle_projection():
    sheet = SH.Sheets().new_sheet()
    extents = {k: S.view_extent(CABINET, k) for k in ("front", "top", "left")}
    front, top, left = SH.three_views(sheet, "C", extents)
    assert (front.kind, top.kind, left.kind) == ("front", "top", "left")
    assert front.scale == top.scale == left.scale in SH.SCALES
    assert top.x == front.x and top.y > front.y                        # under it, X in line
    assert left.y == front.y and left.x > front.x                      # to its right, Z in line
    for view in (front, top, left):
        sheet = sheet.with_view(view)
    boxes = [SH.paper_box(v, SH.picture(sheet, v, {"C": CABINET})) for v in sheet.views]
    area = SH.drawing_area(sheet)
    assert all(area[0] <= b[0] and b[2] <= area[2] and area[1] <= b[1] and b[3] <= area[3] for b in boxes)
    f, t, s = boxes
    assert t[1] > f[3] and s[0] > f[2]                                 # no view over another
    assert f[0] - area[0] < 40 and f[1] - area[1] < 40                 # in the top left corner, room for measures


def test_the_tab_puts_three_views_and_the_arrows_move_the_chosen_one(window):  # noqa: F811
    from mobilya.ui.qt import QEvent, QKeyEvent, QPointF, Qt
    tab = window.sheets
    tab.refresh()
    assert tab.new_sheet() and tab.add_three_views()
    kinds = [v.kind for v in _sheet(window).views]
    assert kinds == ["front", "top", "left"] and len(tab._undo) == 2   # the sheet and the three views
    left = next(v for v in _sheet(window).views if v.kind == "left")
    tab.selected = left.id
    for _ in range(3):
        tab.canvas.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier))
    tab.canvas.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier))
    moved = _sheet(window).view(left.id)
    assert (moved.x, moved.y) == (pytest.approx(left.x + 3), pytest.approx(left.y - 10))
    assert tab.undo() and _sheet(window).view(left.id) == left        # one Undo takes the presses back
    # a section from the left side view: dragged to the right, its line goes towards the front (Y less)
    _paint(tab)
    box = tab.canvas.drawn.boxes[left.id]
    x = box.left() + box.width() * 0.25
    tab._set_mode("section")
    tab._press(QPointF(x, box.top() + 10), None)
    tab._release(QPointF(x + 1, box.bottom() - 10), None)
    section = next(v for v in _sheet(window).views if v.kind == "section")
    assert section.axis == "Y" and section.at > CABINET.depth / 2      # a quarter from the back: near the back
    _paint(tab)
    a, b = tab.canvas.drawn.lines[section.id]
    assert abs(a.x() - x) < 3                                          # drawn where it was made
    tab._press((a + b) / 2, None)
    tab._move((a + b) / 2 + QPointF(30, 0), None)
    tab._release((a + b) / 2 + QPointF(30, 0), None)
    assert _sheet(window).view(section.id).at < section.at - 1        # to the right: towards the front


def test_hidden_edges_are_paler_and_the_outline_thicker():
    from mobilya.ui import sheet_paint as SP
    assert SP.hidden_pen(4.0).color() != SP.INK and SP.OUTLINE_MM > SP.LINE_MM


def _three(window):  # noqa: F811
    tab = window.sheets
    tab.refresh()
    assert tab.new_sheet() and tab.add_three_views()
    return tab


def test_measures_are_kept_with_their_view_and_go_with_it():
    sheet = SH.Sheets().new_sheet()
    extents = {k: S.view_extent(CABINET, k) for k in ("front", "top", "left")}
    for view in SH.three_views(sheet, "C", extents):
        sheet = sheet.with_view(view)
    for view in list(sheet.views):
        for dim in SH.overall_dims(sheet, view, SH.picture(sheet, view, {"C": CABINET})):
            sheet = sheet.with_dim(dim)
    values = sorted((d.kind, round(d.value())) for d in sheet.dims)
    width, height = round(CABINET.width), None
    assert len(sheet.dims) == 6 and ("h", width) in values
    again = SH.Sheets.from_json(SH.Sheets().with_sheet(sheet).text()).sheets[0]
    assert again.dims == sheet.dims
    front = sheet.views[0]
    assert not SH.overall_dims(sheet, front, SH.picture(sheet, front, {"C": CABINET}))   # not twice
    assert all(d.view != front.id for d in sheet.without(front.id).dims)
    assert SH.dim_text(521.5) == "521.5" and SH.dim_text(600.0) == "600"
    dim = SH.Dim("D9", front.id, (0, 0), (30, 40), "a", 10)
    (a, b) = dim.line()
    assert dim.value() == pytest.approx(50) and a == pytest.approx((-8, 6))


def test_the_measure_tool_snaps_to_the_corners(window):  # noqa: F811
    from mobilya.ui.qt import QPointF
    tab = _three(window)
    _paint(tab)
    front = next(v for v in _sheet(window).views if v.kind == "front")
    found = tab.canvas.pictures[front.id]
    u0, v0, u1, v1 = found.extent
    a, b = tab._screen(front, u0, v0), tab._screen(front, u1, v0)
    tab._set_mode("measure")
    tab._press(a + QPointF(-3, 2), None)                                # near the corners: snapped to them
    tab._release(b + QPointF(4, 3), None)
    dim = _sheet(window).dims[0]
    assert dim.kind == "h" and dim.value() == pytest.approx(u1 - u0) and dim.at < v0
    assert tab.mode == "measure" and tab.selected == dim.id            # the tool stays for the next measure
    _paint(tab)
    tab._set_mode("select")
    p, q = tab.canvas.drawn.dims[dim.id]
    tab._press((p + q) / 2, None)
    tab._move((p + q) / 2 + QPointF(0, 20), None)                      # the line dragged down
    tab._release((p + q) / 2 + QPointF(0, 20), None)
    assert _sheet(window).dim(dim.id).at < dim.at - 1
    assert tab.add_overall() and len(_sheet(window).dims) == 6         # the width drawn by hand is not put twice
    assert not tab.add_overall()                                       # all there already
    tab.selected = dim.id
    assert tab.remove() and _sheet(window).dim(dim.id) is None and len(_sheet(window).views) == 3


def test_ctrl_chooses_several_views_that_move_together(window):  # noqa: F811
    from mobilya.ui.qt import QEvent, QKeyEvent, QMouseEvent, QPointF, Qt
    tab = _three(window)
    _paint(tab)
    sheet = _sheet(window)
    front, top, left = sheet.views
    boxes = tab.canvas.drawn.boxes

    def press(view, ctrl):
        point = boxes[view.id].center()
        modifiers = Qt.KeyboardModifier.ControlModifier if ctrl else Qt.KeyboardModifier.NoModifier
        event = QMouseEvent(QEvent.Type.MouseButtonPress, point, point, Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, modifiers)
        tab._press(point, event)
        return point
    press(front, False)
    tab._release(boxes[front.id].center(), None)
    press(top, True)
    tab._release(boxes[top.id].center(), None)
    assert tab._chosen() == {front.id, top.id}
    start = press(front, False)                                        # a press on a chosen one keeps both
    tab._move(start + QPointF(40, 0), None)
    tab._release(start + QPointF(40, 0), None)
    moved = _sheet(window)
    k = tab.canvas.k()
    for view in (front, top):
        assert moved.view(view.id).x == pytest.approx(view.x + 40 / k, abs=0.1)
    assert moved.view(left.id).x == left.x and tab._chosen() == {front.id, top.id}
    tab.canvas.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier))
    assert all(_sheet(window).view(i).y == pytest.approx(moved.view(i).y + 1) for i in (front.id, top.id))
    press(top, True)                                                   # Ctrl on a chosen one: off again
    tab._release(boxes[top.id].center(), None)
    assert tab._chosen() == {front.id}
    press(left, True)
    tab._release(boxes[left.id].center(), None)
    assert tab.remove() and [v.kind for v in _sheet(window).views] == ["top"]


def test_one_view_comes_from_the_view_menu(window):  # noqa: F811
    tab = window.sheets
    tab.refresh()
    assert tab.new_sheet()
    assert set(tab.view_actions) == {"front", "side", "top", "left"}
    tab.view_actions["left"].trigger()
    assert [v.kind for v in _sheet(window).views] == ["left"]
