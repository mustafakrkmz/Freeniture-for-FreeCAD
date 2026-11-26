"""Real FreeCAD GUI (October 2026): under Smart X-Ray a Ctrl+click goes through the see-through door to a second
shelf (and again takes it away); doors and drawers open and close in the 3D view only (no change to the document); a Shift+click on a
drawer front reaches its box and the "This part" page takes it."""
import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_xray_integration import _front_view, _part, _settle

pytestmark = pytest.mark.integration


def _ctrl_click(position) -> None:
    import FreeCADGui as Gui
    from mobilya.ui.qt import QGraphicsView, QMdiArea, QPoint, Qt, QTest
    window = Gui.getMainWindow().findChild(QMdiArea).activeSubWindow()
    viewport = window.widget().findChildren(QGraphicsView)[0].viewport()
    ratio = viewport.devicePixelRatioF()
    point = QPoint(int(position[0] / ratio), int(viewport.height() - position[1] / ratio))
    QTest.mouseClick(viewport, Qt.LeftButton, Qt.ControlModifier, point)
    _settle(300)


def _screen(view, part, fx=0.25):
    import FreeCAD
    box = part.Shape.BoundBox
    point = view.getPointOnScreen(FreeCAD.Vector(box.XMin + box.XLength * fx, box.YMin + 1, box.Center.z))
    return int(point[0]), int(point[1])


def _selected():
    import FreeCADGui as Gui
    return sorted(name.split(".")[0] for s in Gui.Selection.getSelectionEx("", 0) for name in s.SubElementNames)


def test_smart_xray_lets_a_ctrl_click_through_to_a_second_shelf(cad):
    import FreeCADGui as Gui
    from mobilya.ui import xray
    Gui.activateWorkbench("MobilyaWorkbench")
    doc = cad.new_project()
    cad.create_cabinet(doc, Cabinet(door_count=2, shelf_count=2))
    view = _front_view(doc)
    xray.install_shift_pick()
    shelf_1, shelf_2, door = (_part(doc, r) for r in ("shelf_01", "shelf_02", "door_1"))
    entry = next(e for e in xray.solids_at(view, _screen(view, shelf_1)) if e["sub"].startswith("Shelf_01"))
    xray.select_entry(entry)
    assert xray.set_smart(True)
    _settle(250)
    assert door.ViewObject.Transparency == xray.SMART
    _ctrl_click(_screen(view, shelf_2))                         # through door 1, which is see-through
    assert _selected() == ["Shelf_01", "Shelf_02"]
    _ctrl_click(_screen(view, shelf_2))                         # again: taken away, as FreeCAD's Ctrl+click does
    assert _selected() == ["Shelf_01"]
    xray.set_smart(False)
    assert door.ViewObject.Transparency == 0
    Gui.Selection.clearSelection()


def test_doors_and_drawers_open_in_the_view_only(cad):
    import FreeCAD
    import FreeCADGui as Gui
    from mobilya.ui import open_close
    Gui.activateWorkbench("MobilyaWorkbench")
    doc = cad.new_project()
    cad.create_cabinet(doc, Cabinet(door_count=2, shelf_count=1))
    cad.create_cabinet(doc, Cabinet(drawer_count=3, shelf_count=0, handle_type="bar"))
    _front_view(doc)
    document = FreeCAD.getDocument(doc)
    door, drawer = _part(doc, "door_1"), _part(doc, "drawer_1_face")
    placements = {o.Name: o.Placement.toMatrix().A for o in document.Objects if hasattr(o, "Placement")}
    undo = document.UndoCount
    Gui.Selection.clearSelection()
    assert open_close.toggle() == "opened"
    assert open_close.open_count(document) == 2 + 3
    assert door.ViewObject.RootNode.getChild(0).getTypeId().getName() == "Transform"
    handle = next(o for o in document.Objects if getattr(o, "FittingHost", "") == "drawer_1_face")
    assert handle.ViewObject.RootNode.getChild(0).getTypeId().getName() == "Transform"     # the handle comes along
    assert document.UndoCount == undo and not any(
        o.Placement.toMatrix().A != placements[o.Name] for o in document.Objects if hasattr(o, "Placement"))
    document.recompute()                                            # a rebuild: they stay open
    _settle(100)
    assert open_close.open_count(document) == 5
    assert open_close.toggle() == "closed" and open_close.open_count(document) == 0
    assert door.ViewObject.RootNode.getChild(0).getTypeId().getName() != "Transform"
    Gui.Selection.addSelection(doc, drawer.getParentGeoFeatureGroup().Name, drawer.Name + ".Face1")
    assert open_close.toggle() == "opened" and open_close.open_count(document) == 1     # only the selected one
    assert open_close.toggle() == "closed" and open_close.open_count(document) == 0
    Gui.Selection.clearSelection()


def test_shift_click_on_a_drawer_front_reaches_its_box_and_this_part_takes_it(cad):
    import FreeCADGui as Gui
    from mobilya.ui import workbench, xray
    Gui.activateWorkbench("MobilyaWorkbench")
    _settle()
    app = workbench.app()
    app.new_project()
    app.form.set_spec(Cabinet(drawer_count=2, shelf_count=0))
    app.create_cabinet()
    view = _front_view(app.document)
    face = _part(app.document, "drawer_1_face")
    position = _screen(view, face, 0.5)
    solids = xray.solids_at(view, position)
    assert [e["sub"] for e in solids][:2] == ["Drawer_1_Face.", "Drawer_1_Front."]
    xray._state["behind"] = None
    xray.select_behind(view, position)
    for _ in range(40):
        _settle(50)
        if app.part_page_open():
            break
    assert app.part_page_open() and "drawer_1_front" in app.part_page.page.roles, app.message_label.text()
    Gui.Selection.clearSelection()
