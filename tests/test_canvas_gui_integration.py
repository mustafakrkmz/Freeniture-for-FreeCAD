"""The canvas page inside a real FreeCAD GUI: draw a boundary, split it, drag the line, share a space out equally; every
change one Undo step of FreeCAD's own, the boards real bound parts in the document."""
import pytest

from mobilya.domain.canvas.design import Design, layout
from tests.test_gui_integration import gui, last_line, ok, settle  # noqa: F401 (fixtures)

pytestmark = pytest.mark.integration


def test_canvas_page_in_freecad(gui):
    FreeCADGui, workbench = gui
    import FreeCAD
    from mobilya.ui.qt import QPointF, Qt, QtTest
    controller = workbench.app()
    ok(controller, controller.new_project)
    doc = FreeCAD.getDocument(controller.document)
    canvas = controller.canvas
    choice = controller.solid.type_choice
    choice.setCurrentIndex(choice.findData("canvas"))
    assert canvas.page.isVisible() and not controller.cabinet_page.isVisible()
    canvas.new_size["width"].setValue(1200)
    canvas.new_size["height"].setValue(720)
    canvas.new_size["depth"].setValue(560)
    ok(controller, canvas.create_button.click)
    design = lambda: Design.from_json(next(m for m in controller.project["canvases"])["design"])  # noqa: E731
    view = canvas.view
    view.select("space", "S1")
    ok(controller, canvas.equal_buttons["x"].click)
    assert layout(design()).lines["D1"].at.value == 600

    scale, dx, dy = view._frame()
    point = QPointF(dx + 600 * scale, dy + 360 * scale).toPoint()
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=point)
    view.drag_to("D1", 800, 360)
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=point)
    assert " ✓ " in last_line(controller)
    assert layout(design()).lines["D1"].at.value == 800
    view.select("space", "S3")
    ok(controller, canvas.equal_buttons["z"].click)            # three equal spaces one above the other
    names = {o.Name for o in doc.Objects if getattr(o, "CanvasOwner", "")}
    assert len(names) >= 3                                     # the sides, the shared panel, the two level panels
    from mobilya.i18n import tr
    assert doc.UndoNames[0] == tr("Change canvas")             # FreeCAD's Edit menu names the step
    doc.undo()
    doc.recompute()
    settle()
    assert len(design().leaves()) == 2
    choice.setCurrentIndex(choice.findData("cabinet"))         # the panel as the next tests expect it
    assert not canvas.page.isVisible()
    FreeCAD.closeDocument(doc.Name)                            # nor this project left active (FreeCAD's Undo)
    settle()


def test_canvas_from_a_sloped_template_and_fronts_in_freecad(gui):
    FreeCADGui, workbench = gui
    controller = workbench.app()
    ok(controller, controller.new_project)
    canvas = controller.canvas
    choice = controller.solid.type_choice
    choice.setCurrentIndex(choice.findData("canvas"))
    canvas.new_box.show()
    canvas.new_template.setCurrentIndex(canvas.new_template.findData("attic"))
    ok(controller, canvas.create_button.click)
    model = next(m for m in controller.project["canvases"])
    assert Design.from_json(model["design"]).top and canvas.view.design is not None
    canvas.view.grab()                                         # the sloped boundary and the drawers drawn by Qt
    parts = [m for m in controller.project["bound"] if m.get("canvas") == model["name"]]
    assert parts and all(m["state"] == "ok" for m in parts)
    assert any(c.get("outline") for m in parts for c in m["copies"])          # boards cut to the slope
    assert any(m["canvas_key"].endswith(":drawer3") for m in parts)
    choice.setCurrentIndex(choice.findData("cabinet"))         # the panel as the next tests expect it
    import FreeCAD
    FreeCAD.closeDocument(controller.document)                 # nor this project left active (FreeCAD's Undo)
    settle()
