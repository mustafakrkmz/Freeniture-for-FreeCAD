"""Real FreeCAD 1.0 acceptance for stage BP2 (bound parts by clicking): FreeCAD's own selection with a picked point
drives the panel — a shelf between a cabinet's sides, a partition in a room niche — with the faces shown in the 3D
view; flip, alignment, picking a face (Esc cancels) and editing by clicking a board, one Undo step per change and
none for a preview; the lesson clicked through."""
from dataclasses import asdict, replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import Opening, preset
from mobilya.i18n import tr

pytestmark = pytest.mark.integration

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)
WHERE = {"x": 500.0, "y": 300.0, "z": 0.0}           # the cabinet stands away from the origin: points are world


@pytest.fixture(scope="module")
def gui():
    FreeCADGui = pytest.importorskip("FreeCADGui", reason="runs inside the FreeCAD GUI")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    FreeCADGui.activateWorkbench("MobilyaWorkbench")
    from mobilya.ui import workbench
    workbench.show_panel()
    yield workbench
    controller = workbench._state["app"]
    if controller is not None:
        controller._catalog_dirty = False
        controller.bound.clicks.disarm()
        controller.lessons._stop()
        choice = controller.types.type_choice
        choice.setCurrentIndex(choice.findData("cabinet"))


@pytest.fixture
def documents(gui):
    import FreeCAD
    before = set(FreeCAD.listDocuments())
    yield
    app = gui.app()
    app.bound.clicks.disarm()
    app.lessons._stop()
    choice = app.types.type_choice
    choice.setCurrentIndex(choice.findData("cabinet"))
    for name in set(FreeCAD.listDocuments()) - before:
        FreeCAD.closeDocument(name)
    settle(0.4)


def settle(seconds: float = 0.4) -> None:
    from tests.test_gui_integration import settle as run
    run(seconds)


def click(button) -> None:
    from tests.test_stage_g_integration import click as press
    press(button)


def choose(segmented, data) -> None:
    for row, value in getattr(segmented, "shown_as", lambda d: [(segmented, d)])(data):   # the types: two rows
        click(row.buttons()[row.findData(value)])
    if data == "bound":
        # Since 2026-11-29 a click inside a cabinet offers the cabinet's own parts first (ui/space_card.py, its own
        # tests); these tests are about bound parts in a cabinet, so "Bound part" is chosen as a user would once.
        from mobilya.ui import workbench
        workbench.app().bound.clicks.inside.set_into("bound")


def state(doc) -> tuple:
    return (sorted(o.Name for o in doc.Objects), doc.UndoCount, tuple(doc.UndoNames))


def new_cabinet(app):
    import FreeCAD
    choose(app.types.type_choice, "cabinet")
    app.new_project()
    app.form.set_spec(CABINET)
    app.label_input.setText("Dolap BP2")
    app.auto_position.setChecked(False)
    for key, value in WHERE.items():            # the panel's Y is the back corner (``from_back_corner``)
        app.position_inputs[key].setValue(value + (CABINET.depth if key == "y" else 0.0))
    app.create_cabinet()
    settle()
    app.auto_position.setChecked(True)           # the next tests place their cabinets as a user would
    doc = FreeCAD.getDocument(app.document)
    root = doc.getObject(app.selected)
    assert tuple(root.Placement.Base) == pytest.approx(tuple(WHERE.values()))
    return doc, root


def shown(root, role: str):
    from mobilya.cad import holes
    return next(o for o in holes.shown_objects(root) if o.FurnitureRole.split("::")[0] == role)


def click_in_view(doc, top, child, point) -> None:
    """What a click in the 3D view does: the top object, the clicked face's sub-element and the picked point."""
    import FreeCADGui
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, top.Name, f"{child.Name}.Face1", *point)
    settle(0.3)


def world(x: float, y: float, z: float) -> tuple:
    return (WHERE["x"] + x, WHERE["y"] + y, WHERE["z"] + z)


def boards(doc, name: str) -> dict:
    from mobilya.cad import bound
    return bound.boards(doc.getObject(name))


def test_a_click_into_an_open_cabinet_makes_a_shelf_between_its_sides_in_one_step(gui, documents, tmp_path):
    from mobilya.ui import bound_view
    app = gui.app()
    doc, root = new_cabinet(app)
    choose(app.types.type_choice, "bound")
    bound = app.bound
    clicks, box = bound.clicks, bound.clicks.box
    before = state(doc)
    # FreeCAD's selection with a picked point on the back, above the top shelf.
    click_in_view(doc, root, shown(root, "back"), world(400, 552, 600))
    assert clicks.space is not None and clicks.space.host == root.Name, box.status.text()
    assert state(doc) == before                                     # the preview made nothing, no Undo step
    import FreeCADGui
    assert not FreeCADGui.Selection.getSelection()                  # the click is used, not kept selected
    lines = box.faces.text().splitlines()
    assert lines[0].startswith(tr("Below")) and tr("top face") in lines[0] and "114 mm" in lines[0]
    assert lines[-1] == tr("Space: {sizes}", sizes="764 mm × 552 mm × 216 mm")
    # The 3D view shows the faces with their names and the board-to-be, outside the document.
    assert bound_view.drawn(doc.Name)
    drawn = bound_view.info()
    assert [slot for slot, _ in drawn["faces"]] == ["start", "end", "a1", "a2", "b1", "b2"]
    assert drawn["see_through"] and drawn["boards"] == 1
    assert "99 mm" in dict(drawn["faces"])["start"]
    graph = FreeCADGui.getDocument(doc.Name).activeView().getSceneGraph()
    assert graph.findChild(bound_view._state["node"]) >= 0
    click(box.create_button)
    settle()
    assert doc.UndoCount == before[1] + 1 and doc.UndoNames[0] == tr("Create bound part")
    # Made in the cabinet: a part of it — the panel is back on the cabinet, with the shelf's own page.
    assert app.cabinet_stack.currentWidget() is app.hosted_page and app.selected == root.Name
    name = app.hosted_page.name
    shelf = boards(doc, name)["bound_1_01"]
    assert [round(v, 6) for v in (shelf.Length.Value, shelf.Width.Value, shelf.Height.Value)] == [764, 552, 18]
    assert shelf.Placement.Base.z == pytest.approx(486 + 99)
    assert shelf.ExpressionEngine and doc.getObject(name).Label == tr("Shelf")
    import Part
    shape = Part.getShape(doc.getObject(name))
    assert shape.isValid() and shape.BoundBox.XMin == pytest.approx(WHERE["x"] + 18)
    assert not bound_view.drawn(doc.Name)                           # off the bound part page: no marks
    click(app.hosted_page.edit_button)                              # its place and joints: the bound part page
    settle()
    assert bound.selected == name
    # Editing it: its faces are outlined, not see-through.
    assert bound_view.drawn(doc.Name) and not bound_view.info()["see_through"]
    # Undo takes it away, Redo brings it back; the marks never become document objects.
    FreeCADGui.runCommand("Std_Undo")
    settle(0.6)
    assert doc.getObject(name) is None
    FreeCADGui.runCommand("Std_Redo")
    settle(0.6)
    assert doc.getObject(name) is not None
    path = tmp_path / "clicked.FCStd"
    doc.saveAs(str(path))
    assert all(not o.Name.startswith("Mobilya") for o in doc.Objects)
    choose(app.types.type_choice, "cabinet")
    assert not bound_view.drawn(doc.Name)                           # leaving the page clears the 3D marks


def test_a_click_into_a_room_niche_makes_a_partition(gui, documents):
    import FreeCAD
    from mobilya import api
    from mobilya.cad import room as room_model
    from mobilya.domain.bound.geometry import Frame
    from mobilya.ui import bound_view
    app = gui.app()
    choose(app.types.type_choice, "cabinet")
    app.new_project()
    settle()
    room = preset("single", (3000,), thickness=250, height=2600)
    room = replace(room, openings=(Opening(1, "niche", 1, 1000, 800, 1000, 900, 150),))
    api.Session(app.cad, app.document, app.settings).execute("room_create", {"room": room.to_json()})
    app.refresh()
    settle()
    doc = FreeCAD.getDocument(app.document)
    root = room_model.container(doc)
    wall = next(o for o in root.Group if getattr(o, "FurnitureRole", "") == "wall_1")
    choose(app.types.type_choice, "bound")
    bound = app.bound
    clicks = bound.clicks
    frame = room.frames()[0]
    wall_frame = Frame(frame.start[0], frame.start[1], 0.0, frame.angle)
    before = state(doc)
    click_in_view(doc, root, wall, wall_frame.world((1400, 150, 1400)))       # the back of the niche
    assert clicks.space is not None, clicks.box.status.text()
    assert state(doc) == before
    choose(clicks.box.kind, "partition")
    faces = dict(bound_view.info()["faces"])
    assert set(faces) == {"start", "end", "a1", "a2", "b1", "b2"} and state(doc) == before
    assert {ref.role for _, ref in bound.spec().references()} == {"opening_1", "wall_1"}
    assert bound.span_b.second.face().role == "wall_1" or bound.span_b.first.face().role == "wall_1"
    click(clicks.box.create_button)
    settle()
    assert doc.UndoCount == before[1] + 1 and doc.UndoNames[0] == tr("Create bound part")
    import Part
    box = Part.getShape(doc.getObject(bound.selected)).BoundBox
    assert sorted(round(v, 3) for v in (box.XLength, box.YLength, box.ZLength)) == [18, 150, 1000]
    assert box.ZMin == pytest.approx(900)


def test_flip_alignment_pick_esc_and_editing_by_clicking_a_board(gui, documents):
    import FreeCADGui
    from mobilya.ui.qt import QApplication, QEvent, QKeyEvent, Qt
    app = gui.app()
    doc, root = new_cabinet(app)
    choose(app.types.type_choice, "bound")
    bound = app.bound
    clicks, box = bound.clicks, bound.clicks.box
    click_in_view(doc, root, shown(root, "back"), world(400, 552, 600))
    before = state(doc)
    assert clicks.kind == "shelf"                                   # a new project starts with the shelf
    bound.advanced.setChecked(True)                                 # ⇅, placing, gap: 'Advanced' (closed again below)
    click(box.flip_button)                                          # a partition
    assert clicks.kind == "partition" and "552 × 216 × 18 mm" in bound.preview.text()
    click(box.flip_button)                                          # a divider: into the space (November 2026)
    choose(box.placing, "face")                                     # on the clicked back when asked
    choose(box.align, "centre")
    choose(box.placing, "spread")
    box.count.setValue(2)
    click(box.flip_button)                                          # back to a shelf
    assert state(doc) == before                                     # previews add no Undo step
    click(box.create_button)
    settle()
    assert doc.UndoCount == before[1] + 1
    name = app.hosted_page.name
    # A click on one board of it in the 3D view: the cabinet's page for it; the bound part page on request, with
    # both copies selected and its faces outlined.
    first = boards(doc, name)["bound_1_01"]
    click_in_view(doc, doc.getObject(name), first, world(400, 300, first.Placement.Base.z + 18))
    assert app.cabinet_stack.currentWidget() is app.hosted_page and app.hosted_page.name == name
    click(app.hosted_page.edit_button)
    settle()
    assert bound.selected == name and clicks._mode() == "part"
    assert sorted(o.Name for o in FreeCADGui.Selection.getSelection()) == sorted(o.Name for o in
                                                                                  boards(doc, name).values())
    steps = doc.UndoCount
    box.count.setValue(3)
    settle()
    assert doc.UndoCount == steps + 1 and doc.UndoNames[0] == tr("Change bound part") and len(boards(doc, name)) == 3
    click(box.flip_button)
    settle()
    assert doc.UndoCount == steps + 2 and boards(doc, name)["bound_1_01"].Length.Value == pytest.approx(18)
    choose(box.placing, "face")
    settle()
    choose(box.align, "below")              # before the side's face: inside the side, refused (November 2026)
    settle()
    assert doc.UndoCount == steps + 3 and bound.spec().layout.align == "above" and "⇲" in box.status.text()
    box.gap.setValue(50)                     # 50 mm off the side instead: Enter applies it
    box.gap.lineEdit().returnPressed.emit()
    settle()
    assert doc.UndoCount == steps + 4 and bound.spec().layout.start.gap == 50
    # Pick one face: ⌖, Esc cancels (nothing changes), ⌖ and a click sets it; Apply is one Undo step.
    bound.expert.setChecked(True)
    picker = bound.span_b.first
    click(picker.pick_button)
    assert clicks.armed is picker
    view = FreeCADGui.getDocument(doc.Name).activeView()
    target = view.graphicsView() if hasattr(view, "graphicsView") else FreeCADGui.getMainWindow()
    QApplication.sendEvent(target, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
    assert clicks.armed is None and not bound.form_is_dirty() and doc.UndoCount == steps + 4
    click(picker.pick_button)
    shelf = shown(root, "shelf_01")
    front = next(p for p in CABINET.parts() if p.role == "shelf_01")     # on pins: set back from the front
    click_in_view(doc, root, shelf, world(400, front.position[1], front.position[2] + 6))   # the lower shelf's front
    assert clicks.armed is None and picker.face().role == "shelf_01" and picker.face().side == "-y"
    assert bound.form_is_dirty() and doc.UndoCount == steps + 4
    click(bound.update_button)
    settle()
    assert doc.UndoCount == steps + 5 and doc.UndoNames[0] == tr("Change bound part")
    # Every step undone one by one, back to the shelf just made.
    for _ in range(5):
        FreeCADGui.runCommand("Std_Undo")
        settle(0.3)
    settle(0.4)
    assert len(boards(doc, name)) == 2 and boards(doc, name)["bound_1_01"].Height.Value == pytest.approx(18)
    bound.expert.setChecked(False)
    bound.advanced.setChecked(False)


def test_the_bound_part_lesson_in_freecad(gui, documents):
    """November 2026 (the bound part revision, stage 4): the lesson in a real niche, a U-shaped room."""
    import FreeCAD
    from mobilya.cad import room as room_model
    from tests.test_stage_g_integration import Lesson, finished, user_project
    document, before = user_project(gui)
    lesson = Lesson(gui, "bound_niche")
    app = lesson.app
    kitchen = app.kitchen
    lesson.do("room_mode", lambda: choose(app.types.type_choice, "room"))

    def room():
        if not kitchen.sections[1].is_expanded():
            click(kitchen.sections[1].header)
        choose(kitchen.shape, "u")
        for (field, *_), length in zip(kitchen.wall_rows, (600, 1000, 600)):
            field.box.setValue(length)
        click(kitchen.room_button)
    lesson.do("room", room)
    lesson.do("mode", lambda: choose(app.types.type_choice, "bound"))

    def click_wall():
        doc = FreeCAD.getDocument(app.document)
        root = room_model.container(doc)
        wall = next(o for o in root.Group if getattr(o, "FurnitureRole", "") == "wall_2")
        box = wall.Shape.BoundBox           # the panel keeps the last room's wall thickness: the face is where it is
        click_in_view(doc, root, wall, (box.XMin, box.Center.y, 1000.0))        # the back of the niche
    lesson.do("click", click_wall)
    lesson.do("pieces", lambda: click(app.bound.clicks.box.pieces.buttons()[2]))
    lesson.do("shelf", lambda: click(app.bound.clicks.box.create_button))

    def wider():
        choose(app.types.type_choice, "room")
        kitchen.wall_rows[1][0].box.setValue(1200)
        click(kitchen.room_button)
    lesson.do("follow", wider)
    finished(gui, lesson, document, before, "bound_niche")
