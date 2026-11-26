"""Editing the canvas with the mouse (in-memory FreeCAD): Shift stretches the boundary by its relations, Ctrl+Shift
moves one part by its meaning (the bottom panel over a plinth, a line keeping its kind of relation — or asking), Ctrl
slopes the top from a corner; Esc cancels, Ctrl+Z asks for Undo. The outputs (cut list, holes, CSV) follow the
chosen canvas; the bound part page binds a board to a picked face and changes the face of a part."""
import csv
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.canvas.design import Design, layout
from mobilya.ui.qt import QPointF, Qt, QtTest
from tests.test_canvas_gui import _design, _open, qt_app, window  # noqa: F401 - the fixtures

SHIFT = Qt.KeyboardModifier.ShiftModifier
CTRL = Qt.KeyboardModifier.ControlModifier


def _pixel(view, x, z):
    scale, dx, dy = view._frame()
    return QPointF(dx + x * scale, dy + (view._top_edge() - z) * scale).toPoint()


def _drag(view, start, end, modifiers):
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, modifiers, _pixel(view, *start))
    QtTest.QTest.mouseMove(view, _pixel(view, *end))
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, modifiers, _pixel(view, *end))


def _cabinet(window, width=800, height=720, depth=560):
    canvas = _open(window)
    for key, value in (("width", width), ("height", height), ("depth", depth)):
        canvas.new_size[key].setValue(value)
    canvas.create_button.click()
    canvas.view.resize(500, 460)
    return canvas


def _split(canvas, space, axis, rule, value, kind="shared"):
    canvas._run("canvas_split", {"space": space, "axis": axis, "rule": rule, "value": value, "kind": kind})


def test_shift_stretches_the_boundary_by_its_relations(window):
    canvas = _cabinet(window)
    _split(canvas, "S1", "x", "width_low", 300)                # S2 keeps a clear width of 300 mm
    _split(canvas, "S3", "x", "ratio", 0.5)                    # an upright in the middle of the rest
    view = canvas.view
    count = len(window.cad.transactions)
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, SHIFT, _pixel(view, 800, 360))
    view.gesture_to(900, 360)
    assert layout(view.preview).outer[0][1].value == 900 and len(window.cad.transactions) == count   # live, unsent
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, SHIFT, _pixel(view, 900, 360))
    assert window.cad.transactions[-1] == "Change canvas" and len(window.cad.transactions) == count + 1
    design = _design(window)
    solved = layout(design)
    s2 = solved.regions["S2"].clear[0]
    s3 = solved.regions["S3"].outer[0]
    assert design.width == 900 and round(s2[1].value - s2[0].value) == 300          # the fixed width stays
    assert solved.lines["D2"].at.value == pytest.approx((s3[0].value + s3[1].value) / 2)   # centred again
    tops = {m["canvas_key"]: m for m in window.project["bound"]}
    assert tops["outer:top"]["copies"][0]["size_mm"][0] == pytest.approx(900 - 2 * 18)     # the top follows
    # Too narrow for the 300 mm space: drawn red with the reason, never sent.
    count = len(window.cad.transactions)
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, SHIFT, _pixel(view, 900, 360))
    view.gesture_to(400, 360)
    assert view._wrong and "S" in canvas.status.text()
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, SHIFT, _pixel(view, 400, 360))
    assert len(window.cad.transactions) == count and _design(window).width == 900
    # The left edge is not stretched (the canvas keeps its place): said, nothing changed.
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, SHIFT, _pixel(view, 0, 360))
    assert "sağ" in canvas.status.text().lower() and view._gesture is None
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, SHIFT, _pixel(view, 0, 360))
    assert len(window.cad.transactions) == count


def test_ctrl_shift_moves_one_part_by_its_meaning(window):
    canvas = _cabinet(window)
    canvas._run("canvas_function", {"space": "S1", "function": "shelves", "shelves": 2})
    view = canvas.view
    before = {m["canvas_key"]: m for m in window.project["bound"]}["S1:shelves"]["copies"][0]["position_mm"][2]
    # The bottom panel, Ctrl+Shift + dragged 100 mm up: a plinth; the sides stay on the floor, the shelves follow.
    _drag(view, (400, 9), (400, 109), CTRL | SHIFT)
    design = _design(window)
    assert design.plinth == 100 and window.cad.transactions[-1] == "Change canvas"
    assert layout(design).regions["S1"].clear[2][0].value == 118
    parts = {m["canvas_key"]: m for m in window.project["bound"]}
    assert parts["outer:bottom"]["copies"][0]["position_mm"][2] == pytest.approx(100)
    assert parts["outer:left"]["copies"][0]["position_mm"][2] == pytest.approx(0)
    assert parts["outer:left"]["copies"][0]["size_mm"][2] == pytest.approx(720)
    assert parts["S1:shelves"]["copies"][0]["position_mm"][2] > before
    # A side cannot move by itself: said, nothing sent.
    count = len(window.cad.transactions)
    _drag(view, (9, 400), (60, 400), CTRL | SHIFT)
    assert len(window.cad.transactions) == count and canvas.status.text()
    # A line of equal spaces cannot stay equal: the release asks; Cancel keeps it, a choice sends one step.
    canvas._run("canvas_split_equal", {"space": "S1", "axis": "x", "count": 3, "kind": "shared"})
    at = layout(_design(window)).lines["D1"].at.value
    asked = []
    canvas.choose = lambda title, text, options: asked.append([key for key, _ in options]) or ""
    count = len(window.cad.transactions)
    _drag(view, (at, 400), (at + 60, 400), CTRL | SHIFT)
    assert asked == [["width_low", "ratio"]] and len(window.cad.transactions) == count
    canvas.choose = lambda title, text, options: "ratio"
    _drag(view, (at, 400), (at + 60, 400), CTRL | SHIFT)
    divider = _design(window).divider("D1")
    assert divider.rule == "ratio" and len(window.cad.transactions) == count + 1
    assert layout(_design(window)).lines["D1"].at.value == pytest.approx(at + 60, abs=2)


def test_ctrl_slopes_the_top_from_a_corner_and_esc_cancels(window):
    canvas = _cabinet(window)
    view = canvas.view
    # Too gentle a slope (under 5°) is refused while dragging.
    count = len(window.cad.transactions)
    _drag(view, (0, 720), (0, 710), CTRL)
    assert len(window.cad.transactions) == count
    # Esc drops a drag: nothing sent.
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, CTRL, _pixel(view, 0, 720))
    view.gesture_to(0, 420)
    assert view.preview is not None
    QtTest.QTest.keyClick(view, Qt.Key.Key_Escape)
    assert view.preview is None and view._gesture is None
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, CTRL, _pixel(view, 0, 420))
    assert len(window.cad.transactions) == count
    # The top-left corner 300 mm down: one step — the top sloped, the top panel along the slope (BP6).
    _drag(view, (0, 720), (0, 420), CTRL)
    design = _design(window)
    assert design.top == ((0, 420), (800, 720)) and "top" in dict(design.outer)
    assert len(window.cad.transactions) == count + 1
    parts = {m["canvas_key"]: m for m in window.project["bound"]}
    assert "outer:top" in parts and parts["outer:left"]["copies"][0].get("outline")          # cut to the slope
    # Ctrl+Z on the drawing asks the model for Undo (one step).
    count = len(window.cad.transactions)
    QtTest.QTest.keyClick(view, Qt.Key.Key_Z, CTRL)
    assert len(window.cad.transactions) == count - 1


def test_the_outputs_follow_the_chosen_canvas(window, tmp_path):
    canvas = _cabinet(window, width=1200)
    _split(canvas, "S1", "x", "ratio", 0.5)                    # one shared panel, D1
    window.cut_scope.setCurrentIndex(window.cut_scope.findData("cabinet"))
    assert window.focus_canvas() == canvas.selected
    rows = [window.parts_table.item(r, 0).text() for r in range(window.parts_table.rowCount())]
    assert len(rows) == 5 and sum("D1" in r for r in rows) == 1                # four outer boards, D1 once
    assert "Tuval" in window.summary.text() and not window.canvas_drawing.isHidden()
    lengths = sorted(float(window.parts_table.item(r, 3).text().replace(",", ".")) for r in range(len(rows)))
    canvas._run("canvas_resize", {"size": {"width": 1400}})
    longer = sorted(float(window.parts_table.item(r, 3).text().replace(",", ".")) for r in range(len(rows)))
    assert longer != lengths                                   # the sizes follow the canvas
    assert window._drill_plan is not None and len(window._drill_plan.cabinet.parts()) == 5
    path = tmp_path / "canvas.csv"
    window.export_path(path)
    table = list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert len(table) == 6                                     # a header and the five boards
    # Back to the cabinets: the outputs show the cabinet form again.
    window.solid.type_choice.setCurrentIndex(window.solid.type_choice.findData("cabinet"))
    window.canvas.selected = None
    window.focus_changed()
    assert window.focus_canvas() is None and window.canvas_drawing.isHidden()


def test_the_bound_part_page_binds_a_board_to_a_picked_face(window):
    from mobilya.domain.bound import pick
    from mobilya.domain.bound.scene import scene_of
    window.create_cabinet()
    bound = window.bound
    window.solid.type_choice.setCurrentIndex(window.solid.type_choice.findData("bound"))
    clicks = bound.clicks
    assert "1." in clicks.box.steps.text() and not clicks.box.face_button.isHidden()
    cabinet = window.project["cabinets"][0]["name"]
    scene = scene_of(window.project)

    def hit(role, side):
        box = scene.boxes[(cabinet, role)]
        return pick.Hit(box, side, tuple(box.face_point(side)))
    clicks.arm_binding()
    assert clicks.armed is bound.start and clicks.binding
    clicks.disarm()
    assert clicks.bind_to(hit("bottom", "+z"))                 # a shelf on the bottom, between the sides
    assert bound.start.face().role == "bottom" and bound.span_a.first.face() is not None
    assert "3." in clicks.box.steps.text()
    bound.create_part()
    model = bound._selected_model() or bound.parts()[-1]
    assert window.cad.transactions[-1] == "Create bound part", window.cad.transactions[-1:]
    bound.select_part(model["name"])
    bound.label_input.setText("Benim rafım")
    bound.update_part()
    # The reference changed by one pick: on the left side now (a partition), its name kept; Apply changes it.
    assert clicks.bind_to(hit("left", "+x"))
    assert bound.start.face().role == "left" and bound.label_input.text() == "Benim rafım"
    bound.update_part()
    changed = bound._selected_model()
    assert changed["label"] == "Benim rafım" and window.cad.transactions[-1] == "Change bound part"
    # A door front carries no board: said, nothing changed.
    front = next((role for (owner, role), box in scene.boxes.items()
                  if owner == cabinet and box.group in pick.SEE_THROUGH), None)
    if front is not None:
        assert not clicks.bind_to(hit(front, "-y")) and clicks.box.status.text()
