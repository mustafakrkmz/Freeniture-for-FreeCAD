"""November 2026: Ctrl+Z on the "Drawing sheets" tab in a real FreeCAD takes back the sheet's change, never FreeCAD's
Undo of the cabinets (its shortcut went first and took back the last cabinet); Ctrl+Y puts it back."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_gui_integration import gui, ok, settle  # noqa: F401 (fixtures)

pytestmark = pytest.mark.integration


def test_ctrl_z_on_a_sheet_takes_back_the_sheet_not_the_cabinet(gui):
    FreeCADGui, workbench = gui
    import FreeCAD
    from mobilya.ui.qt import Qt, QtTest
    controller = workbench.app()
    ok(controller, controller.new_project)
    doc = FreeCAD.getDocument(controller.document)
    controller.form.set_spec(Cabinet(door_count=2))
    ok(controller, controller.create_cabinet)
    cabinets = len(controller.project["cabinets"])
    steps = doc.UndoCount
    workbench.show_outputs()
    tab = controller.sheets
    controller.tabs.setCurrentWidget(tab.tab)
    settle(0.3)
    assert tab.new_sheet() and tab.add_view("front")
    sheet = tab.sheets().sheets[0]
    front = sheet.views[0]
    assert tab._store_sheet(sheet.with_view(replace(front, y=front.y + 30)))
    y = lambda: tab.sheets().sheets[0].view(front.id).y        # noqa: E731

    tab.canvas.setFocus()
    settle(0.3)
    QtTest.QTest.keyClick(tab.canvas, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    settle()
    assert y() == front.y                                       # the sheet's change taken back ...
    assert len(controller.project["cabinets"]) == cabinets and doc.UndoCount == steps     # ... not the cabinet
    tab.fit_button.setFocus()
    QtTest.QTest.keyClick(tab.fit_button, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
    settle()
    assert y() == front.y + 30 and doc.UndoCount == steps
    controller.tabs.setCurrentIndex(0)
    workbench.show_3d_view()
    FreeCAD.closeDocument(doc.Name)
    settle()
