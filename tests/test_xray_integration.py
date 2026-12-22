"""Real FreeCAD GUI: X-Ray on and off keeps every part's own transparency and leaves hidden parts hidden; it is
remembered, goes with the active document and stays on through a rebuild; Select Through picks the shelf behind a door
and the bound part page takes that face; Smart X-Ray makes the door in front of a selected shelf transparent and
restores it; normal selection is untouched."""
import pytest

from mobilya.domain.cabinet import Cabinet

pytestmark = pytest.mark.integration


def _settle(ms: int = 0):
    import time
    from mobilya.ui.qt import QApplication
    end = time.monotonic() + ms / 1000      # the selection observers wait a moment (one update for a box selection)
    while True:
        QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)
    for _ in range(4):
        QApplication.processEvents()


def _front_view(doc):
    import FreeCAD
    import FreeCADGui as Gui
    FreeCAD.setActiveDocument(doc)
    view = Gui.getDocument(doc).activeView()
    view.viewFront()
    view.fitAll()
    _settle()
    return view


def _part(doc, role):
    import FreeCAD
    return next(o for o in FreeCAD.getDocument(doc).Objects if getattr(o, "FurnitureRole", "") == role)


def _shelf_point(view, shelf):
    """The middle of the shelf's front edge on the screen: the closed door is in front of it."""
    import FreeCAD
    box = shelf.Shape.BoundBox
    point = view.getPointOnScreen(FreeCAD.Vector(box.Center.x, box.YMin + 1, box.Center.z))
    return int(point[0]), int(point[1])


def test_xray_keeps_own_values_hidden_parts_and_ends_with_the_document(cad):
    import FreeCAD
    from mobilya.ui import xray
    doc = cad.new_project()
    cad.create_cabinet(doc, Cabinet(door_count=2, shelf_count=2))
    _front_view(doc)
    door, shelf, side, hidden = (_part(doc, r) for r in ("door_1", "shelf_01", "left", "door_2"))
    shelf.ViewObject.Transparency, side.ViewObject.Transparency = 30, 90
    hidden.ViewObject.Visibility = False
    assert xray.set_xray(True)
    assert (door.ViewObject.Transparency, shelf.ViewObject.Transparency, side.ViewObject.Transparency) == (75, 75, 90)
    assert hidden.ViewObject.Transparency == 0 and not hidden.ViewObject.Visibility
    assert door.ViewObject.Visibility and door.ViewObject.ShapeColor == _part(doc, "door_1").ViewObject.ShapeColor
    assert not xray.set_xray(False)
    assert (door.ViewObject.Transparency, shelf.ViewObject.Transparency, side.ViewObject.Transparency) == (0, 30, 90)
    xray.set_xray(True)
    other = FreeCAD.newDocument("XrayOther")
    FreeCAD.setActiveDocument(other.Name)
    _settle(400)
    # October 2026: X-Ray is remembered and goes with the active document; the first gets its own values back.
    assert xray.xray_wanted() and door.ViewObject.Transparency == 0 and shelf.ViewObject.Transparency == 30
    FreeCAD.closeDocument(other.Name)
    FreeCAD.setActiveDocument(doc)
    _settle(400)
    assert door.ViewObject.Transparency == 75
    xray.set_xray(False)


def test_xray_stays_on_through_a_rebuild_and_new_parts(cad):
    """October 2026: a cabinet rebuilt with another shelf: X-Ray is on its new parts a moment later."""
    from mobilya.ui import xray
    doc = cad.new_project()
    made = cad.create_cabinet(doc, Cabinet(door_count=2, shelf_count=1))
    _front_view(doc)
    assert xray.set_xray(True)
    cad.resize_cabinet(doc, made["name"], Cabinet(door_count=2, shelf_count=3))
    _settle(400)
    assert all(_part(doc, role).ViewObject.Transparency == 75 for role in ("door_1", "shelf_01", "shelf_03"))
    xray.set_xray(False)
    assert not xray.xray_wanted() and _part(doc, "shelf_03").ViewObject.Transparency == 0


def test_select_through_the_door_and_the_bound_part_takes_the_face(cad, monkeypatch):
    import FreeCADGui as Gui
    from mobilya.ui import workbench, xray
    Gui.activateWorkbench("MobilyaWorkbench")
    _settle()
    app = workbench.app()
    app.new_project()
    app.form.set_spec(Cabinet(door_count=2, shelf_count=2))
    app.create_cabinet()
    doc = app.document
    view = _front_view(doc)
    shelf = _part(doc, "shelf_01")
    entries = xray.pick_entries(view, _shelf_point(view, shelf))
    faces = [i for i, e in enumerate(entries) if e["kind"] == "face" and "Shelf_01" in e["sub"]]
    assert faces and entries[0]["sub"].startswith("Door_")          # the door is in front, nearest first
    # FreeCAD has its own "Clarify Selection" since 1.1.
    import FreeCAD
    has_it = tuple(int(n) for n in FreeCAD.Version()[:2]) >= (1, 1)
    assert xray.clarify_command() == ("Std_ClarifySelection" if has_it else "")
    choice = app.types.type_choice
    choice.setCurrentIndex(choice.findData("bound"))                  # the bound part page waits for a click
    _settle()
    _settle(250)
    # The page may give the 3D view another size: the list is read again where the shelf is now.
    entries = xray.pick_entries(view, _shelf_point(view, shelf))
    faces = [i for i, e in enumerate(entries) if e["kind"] == "face" and e["sub"].startswith("Shelf_01.")]
    entry = xray.choose_at(view, _shelf_point(view, shelf), chosen=faces[0])
    assert entry["sub"].startswith("Shelf_01.")
    selected = Gui.Selection.getSelectionEx("", 0)                   # FreeCAD's own selection, with its point
    assert [s.SubElementNames for s in selected] == [(entry["sub"],)]
    clicks = app.bound.clicks
    for _ in range(40):                                               # the bound part page takes the click
        _settle(50)
        if clicks.space is not None:
            break
    assert clicks.space is not None, app.message_label.text()        # the space in front of the shelf's face
    # Smart X-Ray: the doors in front of the selected shelf go transparent, the shelf keeps its look.
    door = _part(doc, "door_1")
    choice.setCurrentIndex(choice.findData("cabinet"))
    _settle()
    xray.select_entry(entry)                                          # the shelf's face selected again
    assert xray.set_smart(True)
    _settle(250)
    door_2 = _part(doc, "door_2")
    assert max(door.ViewObject.Transparency, door_2.ViewObject.Transparency) == xray.SMART
    assert shelf.ViewObject.Transparency == 0
    Gui.Selection.clearSelection()
    _settle(400)                                                      # both see-through layers end by themselves
    assert door.ViewObject.Transparency == 0 and door_2.ViewObject.Transparency == 0
    xray.set_smart(False)
    # Normal selection and navigation: no callback of ours is left on the view; a plain selection still works.
    monkeypatch.setattr(xray, "clarify_command", lambda: "")          # our own list, as in a FreeCAD without the command
    assert xray.select_through() == "armed"
    assert xray._state["pick"] is not None
    xray._disarm()
    assert xray._state["pick"] is None
    Gui.Selection.addSelection(doc, door.getParentGeoFeatureGroup().Name, "Door_1.Face1")
    assert Gui.Selection.getSelectionEx("", 0)
    Gui.Selection.clearSelection()


def test_the_toolbar_buttons_toggle_and_their_shortcuts_are_free(cad):
    import FreeCADGui as Gui
    from mobilya.ui import xray
    Gui.activateWorkbench("MobilyaWorkbench")
    doc = cad.new_project()
    cad.create_cabinet(doc, Cabinet(door_count=1))
    _front_view(doc)
    action = Gui.Command.get("Mobilya_XRay").getAction()[0]
    assert action.isCheckable()
    action.trigger()                                  # as the toolbar button: on, its state shown
    _settle()
    assert xray.xray_on() and action.isChecked()
    action.trigger()
    _settle()
    assert not xray.xray_on() and not action.isChecked() and _part(doc, "door_1").ViewObject.Transparency == 0
    ours = {"X, R", "X, A", "X, S", "X, O"}
    for name in Gui.listCommands():
        if not name.startswith("Mobilya_"):
            shortcut = Gui.Command.get(name).getShortcut()
            assert shortcut not in ours, name


def _click(view, position, shift: bool) -> None:
    """A real left click on the 3D view (through Qt, the navigation style and the scene graph, as a user's)."""
    import FreeCADGui as Gui
    from mobilya.ui.qt import QGraphicsView, QMdiArea, QPoint, Qt, QTest
    window = Gui.getMainWindow().findChild(QMdiArea).activeSubWindow()
    viewport = window.widget().findChildren(QGraphicsView)[0].viewport()
    ratio = viewport.devicePixelRatioF()
    point = QPoint(int(position[0] / ratio), int(viewport.height() - position[1] / ratio))
    QTest.mouseClick(viewport, Qt.LeftButton, Qt.ShiftModifier if shift else Qt.NoModifier, point)
    _settle(200)


@pytest.mark.parametrize("style", ["Gui::TinkerCADNavigationStyle", "Gui::CADNavigationStyle"])
def test_shift_click_selects_the_solid_behind_and_again_the_next_one(cad, style):
    import FreeCAD
    import FreeCADGui as Gui
    from mobilya.ui import xray
    from mobilya.ui.qt import QMdiArea
    Gui.activateWorkbench("MobilyaWorkbench")
    doc = cad.new_project()
    cad.create_cabinet(doc, Cabinet(door_count=2, shelf_count=2))
    view = _front_view(doc)
    view.setNavigationType(style)              # the release never reaches the scene graph in these styles
    xray.install_shift_pick()
    window = Gui.getMainWindow().findChild(QMdiArea).activeSubWindow()
    assert window.property(xray.SHIFT_PROPERTY)                           # hooked once on this view
    shelf, door = _part(doc, "shelf_01"), _part(doc, "door_1")
    box = shelf.Shape.BoundBox
    point = view.getPointOnScreen(FreeCAD.Vector(box.XMin + box.XLength / 4, box.YMin + 1, box.Center.z))
    position = int(point[0]), int(point[1])                              # in the middle of door 1, not at the seam
    solids = xray.solids_at(view, position)
    assert [e["sub"] for e in solids][:2] == ["Door_1.", "Shelf_01."] and all(e["kind"] == "object" for e in solids)
    Gui.Selection.clearSelection()
    _click(view, position, shift=False)                                   # a plain click: FreeCAD's own, the door
    assert [s.SubElementNames[0].split(".")[0] for s in Gui.Selection.getSelectionEx("", 0)] == ["Door_1"]
    xray._state["behind"] = None
    _click(view, position, shift=True)
    first = [s.SubElementNames for s in Gui.Selection.getSelectionEx("", 0)]
    assert first == [(solids[1]["sub"],)]                                 # the one behind the door, whole part
    assert door.ViewObject.Transparency == xray.SMART and shelf.ViewObject.Transparency == 0   # the shelf is seen
    _click(view, position, shift=True)
    second = [s.SubElementNames for s in Gui.Selection.getSelectionEx("", 0)]
    assert second == [(solids[2 % len(solids)]["sub"],)]                  # again: one further back
    Gui.Selection.clearSelection()
    _settle(250)
    assert door.ViewObject.Transparency == 0 and shelf.ViewObject.Transparency == 0   # their own look back


@pytest.mark.parametrize("first, then", [
    (dict(door_count=0, top_front_overhang=30), dict(door_count=2, top_front_overhang=30)),
    (dict(door_count=2), dict(door_count=2, top_front_overhang=30)),
    (dict(door_count=0, shelf_count=2, top_front_overhang=30),
     dict(door_count=0, shelf_count=2, top_front_overhang=30, gap_doors=(1010103,)))])
def test_the_fronts_stay_under_a_top_reaching_past_them_in_either_order(cad, first, then):
    """October 2026: the top reaching past the front and the doors, whichever came first: in FreeCAD's own shapes no
    door reaches into the top."""
    doc = cad.new_project()
    made = cad.create_cabinet(doc, Cabinet(**first))
    cad.resize_cabinet(doc, made["name"], Cabinet(**then))
    _settle()
    top = _part(doc, "top").Shape.BoundBox
    import FreeCAD
    doors = [o for o in FreeCAD.getDocument(doc).Objects if str(getattr(o, "FurnitureRole", "")).startswith("door_")
             and hasattr(o, "Shape") and o.Shape.Volume > 0]
    assert doors and all(o.Shape.BoundBox.ZMax <= top.ZMin + 1e-6 for o in doors)
    assert top.YMin <= -30 + 1e-6                                   # the top reaches past the fronts
