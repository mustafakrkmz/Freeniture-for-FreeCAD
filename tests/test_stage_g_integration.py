"""Stage G inside a real FreeCAD: every lesson clicked through in the real panel, leave and resume, the user's
project untouched, the illustrated tips and the keyboard shortcuts in FreeCAD's own Qt."""
from pathlib import Path

import pytest

from mobilya.i18n import tr

pytestmark = pytest.mark.integration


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
        controller.lessons._stop()


@pytest.fixture
def documents(gui):
    """The documents a test opens are closed afterwards (the user's FreeCAD would keep them)."""
    import FreeCAD
    before = set(FreeCAD.listDocuments())
    yield
    gui.app().lessons._stop()
    for name in set(FreeCAD.listDocuments()) - before:
        FreeCAD.closeDocument(name)
    from tests.test_gui_integration import settle
    settle(0.4)


def settle(seconds: float = 0.4) -> None:
    from tests.test_gui_integration import settle as run
    run(seconds)


def click(button) -> None:
    from mobilya.ui.qt import QCheckBox, QPoint, QTest, Qt
    assert button.isVisible() and button.isEnabled(), button.text()
    clicked = []
    button.clicked.connect(lambda *_: clicked.append(True))
    if isinstance(button, QCheckBox):      # on its box: a check box stretched over the row only reacts there
        QTest.mouseClick(button, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(8, button.height() // 2))
    else:
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    if not clicked:
        # FreeCAD's Qt 5 now and then drops a synthetic QTest press right after a PDF was written (the button was
        # visible, enabled and the widget under the mouse): the same click through the button itself.
        button.click()


def pick(combo, data) -> None:
    index = combo.findData(data)
    assert index >= 0, data
    combo.setCurrentIndex(index)
    combo.activated.emit(index)


def choose(segmented, data) -> None:
    for row, value in getattr(segmented, "shown_as", lambda d: [(segmented, d)])(data):   # the types: two rows
        click(row.buttons()[row.findData(value)])


def open_step(section) -> None:
    if not section.is_expanded():
        click(section.header)


def with_modal(action, handle) -> None:
    """Run ``action`` that opens a modal dialog; ``handle(dialog)`` answers it as a user would."""
    from mobilya.ui.qt import QApplication, QTimer
    done = []

    def answer() -> None:
        dialog = QApplication.activeModalWidget()
        if dialog is None:
            QTimer.singleShot(100, answer)
            return
        done.append(type(dialog).__name__)
        handle(dialog)
    QTimer.singleShot(150, answer)
    action()
    assert done, "no dialog opened"


def document_state(name: str) -> tuple:
    import FreeCAD
    doc = FreeCAD.getDocument(name)
    return (sorted((o.Name, o.Label) for o in doc.Objects), doc.UndoCount, tuple(doc.UndoNames), doc.FileName)


def file_names(app, folder: Path) -> None:
    counter = iter(range(1, 1000))
    app._save_name = lambda title, stem, suffix, filters: folder / f"file_{next(counter)}{suffix}"


class Lesson:
    """The lesson box driven like a user: the step's action, then Next — which must be off before the action."""

    def __init__(self, workbench, key: str) -> None:
        self.workbench = workbench
        app = workbench.app()

        def start(dialog) -> None:
            dialog.choose(key)
            click(dialog.start_button)
        with_modal(app.lessons.open_list, start)          # the toolbar's Lessons button
        settle(0.3)
        assert self.controller.run is not None and self.controller.run.lesson.key == key

    @property
    def app(self):
        return self.workbench.app()

    @property
    def controller(self):
        return self.app.lessons

    def ready(self) -> bool:
        self.controller.tick()
        return self.controller.box.next_button.isEnabled()

    def do(self, key: str, action) -> None:
        assert self.controller.run.step.key == key
        assert not self.ready(), f"{key}: done before the action"
        action()
        settle(0.5)
        if not self.ready():
            context = self.controller.context
            context.invalidate()
            cabinets = [(c["label"], c["placement"], c["parameters"].get("appliance"))
                        for c in context.project().get("cabinets", [])]
            raise AssertionError(f"{key}: not done after the action; log: {self.app.log.toPlainText()[-600:]}; "
                                 f"cabinets: {cabinets}; checks: {context.read('checks_run', {}).get('kitchen')}")
        index = self.controller.run.index
        click(self.controller.box.next_button)
        settle(0.3)
        assert self.controller.run is None or self.controller.run.index == index + 1, key


def user_project(workbench):
    """The user's own project, open before the lesson: it must stay exactly as it was."""
    from tests.test_gui_integration import ok
    app = workbench.app()
    choose(app.solid.type_choice, "cabinet")
    ok(app, app.new_project)
    pick(app.preset_selector, "bookcase")
    ok(app, app.create_cabinet)
    settle()
    return app.document, document_state(app.document)


def finished(workbench, lesson: Lesson, document: str, before: tuple, key: str) -> None:
    import FreeCAD
    assert lesson.controller.run is None and not lesson.controller.area.isVisible()
    assert FreeCAD.ActiveDocument.Name == document and workbench.app().document == document
    assert document_state(document) == before
    assert key in workbench.app().prefs.get("lessons_done", [])


def test_lesson_1_first_cabinet_in_freecad(gui, documents):
    import FreeCAD
    document, before = user_project(gui)
    lesson = Lesson(gui, "first_cabinet")
    app = lesson.app
    lesson_document = app.document
    assert lesson_document != document and FreeCAD.ActiveDocument.Name == lesson_document
    assert FreeCAD.getDocument(lesson_document).Label == tr("Lesson: {title}", title=tr("Your first cabinet"))
    assert lesson.controller.highlight.isVisible() and lesson.controller.highlight.target is app.preset_selector
    lesson.do("template", lambda: pick(app.preset_selector, "kitchen_base"))
    lesson.controller.tick()
    assert lesson.controller.highlight.target is app.form.sections[1].header       # a closed step: its header
    lesson.do("width", lambda: (open_step(app.form.sections[1]), app.inputs["width"].setValue(500)))
    lesson.do("add", lambda: click(app.create_button))
    model = app._selected_model()
    assert model["bbox_mm"][0] == pytest.approx(500) and FreeCAD.getDocument(lesson_document).UndoCount == 1
    lesson.do("change", lambda: app.inputs["width"].setValue(450))
    lesson.do("apply", lambda: click(app.update_button))

    def cut_list():
        FreeCADGui = pytest.importorskip("FreeCADGui")
        FreeCADGui.runCommand("Mobilya_Outputs")
        settle()
        app.tabs.setCurrentWidget(app.cutlist_tab)
    lesson.do("cut_list", cut_list)
    finished(gui, lesson, document, before, "first_cabinet")


def test_lesson_2_fronts_and_one_part_in_freecad(gui, documents):
    document, before = user_project(gui)
    lesson = Lesson(gui, "fronts_and_parts")
    app = lesson.app
    lesson.do("template", lambda: pick(app.preset_selector, "kitchen_combo_base"))
    lesson.do("doors", lambda: (open_step(app.form.sections[1]), app.inputs["width"].setValue(800),
                                open_step(app.form.sections[3]), app.inputs["door_count"].setValue(2)))
    lesson.do("drawers", lambda: (open_step(app.form.step("drawers")), app.inputs["drawer_count"].setValue(2)))
    lesson.do("add", lambda: click(app.create_button))

    def click_shelf():
        import FreeCAD
        import FreeCADGui
        doc = FreeCAD.getDocument(app.document)
        shelf = next(o for o in doc.Objects if getattr(o, "FurnitureRole", "").startswith("shelf")
                     and o.ViewObject.Visibility)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, shelf.Name)      # a click on the shelf in the 3D view
    lesson.do("choose_shelf", click_shelf)
    lesson.do("shelf_up", lambda: click(app.part_page.buttons["up:height"]))
    lesson.do("back", lambda: click(app.part_page.back_button))
    finished(gui, lesson, document, before, "fronts_and_parts")


def test_lesson_3_kitchen_in_freecad(gui, documents, tmp_path):
    document, before = user_project(gui)
    lesson = Lesson(gui, "kitchen")
    app = lesson.app
    file_names(app, tmp_path)
    kitchen = app.kitchen
    lesson.do("room_mode", lambda: choose(app.solid.type_choice, "room"))

    def room():
        open_step(kitchen.sections[1])
        choose(kitchen.shape, "single")
        kitchen.wall_rows[0][0].box.setValue(3000)
        click(kitchen.room_button)
    lesson.do("room", room)
    for kind in ("sink", "dishwasher", "hob"):
        lesson.do(kind, lambda k=kind: (open_step(kitchen.sections[4]), click(kitchen.kind_buttons[k]),
                                        click(kitchen.add_appliance_button)))

    def hood():
        click(kitchen.kind_buttons["hood"])
        choose(kitchen.appliance_wall, 1)
        click(kitchen.appliance_auto)
        assert not kitchen.appliance_auto.isChecked() and kitchen.appliance_offset_field.isVisible()
        kitchen.appliance_offset.setValue(1400)
        click(kitchen.add_appliance_button)
    lesson.do("hood", hood)

    def room_pdf():
        gui.show_outputs()
        settle()
        app.tabs.setCurrentWidget(kitchen.tab)
        click(kitchen.pdf_button)
    lesson.do("room_pdf", room_pdf)
    assert any(path.suffix == ".pdf" for path in tmp_path.iterdir())
    finished(gui, lesson, document, before, "kitchen")
    choose(gui.app().solid.type_choice, "cabinet")


def test_lesson_4_production_in_freecad(gui, documents, tmp_path, monkeypatch):
    import mobilya.ui.app as app_module

    class Folder:
        @staticmethod
        def getExistingDirectory(*args):
            return str(tmp_path)
    monkeypatch.setattr(app_module, "QFileDialog", Folder)
    document, before = user_project(gui)
    lesson = Lesson(gui, "production")
    app = lesson.app
    file_names(app, tmp_path)
    lesson.do("cabinet", lambda: (pick(app.preset_selector, "kitchen_drawer_base"), click(app.create_button)))

    def holes():
        gui.show_outputs()
        settle()
        app.tabs.setCurrentWidget(app.drill_tab)
    lesson.do("holes", holes)
    lesson.do("drilling_pdf", lambda: click(app.drill_pdf_button))
    lesson.do("labels", lambda: (app.tabs.setCurrentWidget(app.production.tab), settle(0.2),
                                 click(app.production.labels_button)))
    lesson.do("sheets", lambda: app.tabs.setCurrentWidget(app.sheet_tab))

    def cnc():
        app.tabs.setCurrentWidget(app.drill_tab)
        settle(0.2)
        if not app.cnc_checks["sheet"].isChecked():
            click(app.cnc_checks["sheet"])
        app.prefs.set("cnc_folder", str(tmp_path))          # November 2026: the CNC window, accepted as it opens
        app._run_dialog = lambda dialog: True
        click(app.cnc_button)
    try:
        lesson.do("cnc", cnc)
    finally:
        app.cnc_checks["sheet"].setChecked(False)
    folders = [path for path in tmp_path.iterdir() if path.is_dir() and path.name.startswith("CNC_")]
    assert folders and any(folders[0].rglob("*.nc"))
    finished(gui, lesson, document, before, "production")


def test_lesson_5_solid_table_in_freecad(gui, documents, tmp_path):
    import FreeCAD
    document, before = user_project(gui)
    lesson = Lesson(gui, "solid_table")
    app = lesson.app
    file_names(app, tmp_path)
    solid = app.solid
    lesson.do("solid_mode", lambda: choose(solid.type_choice, "solid"))
    lesson.do("template", lambda: pick(solid.form.preset_selector, "dining_table_6"))
    lesson.do("joints", lambda: (open_step(solid.form.sections[5]),
                                 choose(solid.form.choices["tenon_style"], "mitred")))
    lesson.do("add", lambda: click(solid.create_button))
    pieces = [o for o in FreeCAD.getDocument(app.document).Objects if getattr(o, "FurnitureKind", "") ==
              "solid_furniture"]
    assert len(pieces) == 1

    def checks():
        gui.show_outputs()
        settle()
        app.tabs.setCurrentWidget(solid.tab)
        solid.details.setCurrentWidget(solid.checks_text)
    lesson.do("checks", checks)
    lesson.do("stock_csv", lambda: (solid.details.setCurrentIndex(0), click(solid.stock_button)))
    finished(gui, lesson, document, before, "solid_table")
    choose(gui.app().solid.type_choice, "cabinet")


def test_lesson_6_hinges_and_inches_in_freecad(gui, documents):
    from mobilya import units
    document, before = user_project(gui)
    lesson = Lesson(gui, "catalogues")
    app = lesson.app
    lesson.do("cabinet", lambda: (pick(app.preset_selector, "kitchen_base"), click(app.create_button)))
    hinge = app.form.system_inputs["hinge"]
    lesson.do("hinge", lambda: (open_step(app.form.sections[3]),
                                hinge.setCurrentIndex(hinge.findData("blum_clip_top_blumotion_110_inserta"))))
    lesson.do("apply", lambda: click(app.update_button))

    def hardware():
        gui.show_outputs()
        settle()
        app.tabs.setCurrentWidget(app.hardware_tab)
    lesson.do("hardware", hardware)

    def unit(code):
        def choose_unit(dialog):
            dialog.unit_buttons[code].setChecked(True)
            dialog.accept()
        current = gui.app()
        current.tabs.setCurrentWidget(current.hardware_tab)
        settle(0.2)
        with_modal(lambda: click(current.catalogue_button), choose_unit)
    try:
        lesson.do("inches", lambda: unit("in"))
        assert units.unit() == "in" and gui.app() is not app          # the panel was built again, the lesson goes on

        def type_inches():
            new = gui.app()
            open_step(new.form.sections[1])
            box = new.inputs["width"]
            box.lineEdit().setText("31 1/2")
            box.interpretText()
            click(new.update_button)
        lesson.do("type_inches", type_inches)
        lesson.do("millimetres", lambda: unit("mm"))
    finally:
        if units.unit() != "mm":
            current = gui.app()
            current.apply_catalogue_choices("mm", list(current.catalog.libraries), {})
    finished(gui, lesson, document, before, "catalogues")


def test_a_lesson_is_left_and_resumed_after_its_project_was_closed(gui, documents):
    import FreeCAD
    document, before = user_project(gui)
    lesson = Lesson(gui, "first_cabinet")
    app = lesson.app
    lesson.do("template", lambda: pick(app.preset_selector, "kitchen_base"))
    lesson.do("width", lambda: (open_step(app.form.sections[1]), app.inputs["width"].setValue(500)))
    lesson.do("add", lambda: click(app.create_button))
    lesson_document = app.document
    click(lesson.controller.box.leave_button)
    settle()
    assert FreeCAD.ActiveDocument.Name == document and document_state(document) == before
    saved = lesson.controller.saved()
    assert (saved.lesson, saved.step) == ("first_cabinet", 3) and Path(saved.file).is_file()
    assert FreeCAD.getDocument(lesson_document).FileName == saved.file
    FreeCAD.closeDocument(lesson_document)          # as after a restart of FreeCAD
    settle()

    def resume(dialog):
        assert dialog.chosen() == "first_cabinet" and dialog.resume_button.isEnabled()
        click(dialog.resume_button)
    with_modal(gui.app().lessons.open_list, resume)
    settle()
    current = gui.app()
    assert current.lessons.run.step.key == "change"          # the saved cabinet is in the reopened file
    assert Path(FreeCAD.ActiveDocument.FileName) == Path(saved.file)
    assert current._selected_model()["bbox_mm"][0] == pytest.approx(500)
    click(current.lessons.box.leave_button)
    settle()
    assert document_state(document) == before


def test_tips_and_shortcuts_in_freecads_qt(gui):
    from mobilya.ui import access, tips
    from mobilya.ui.qt import QAction, QColor, QEvent, QHelpEvent, QApplication, QPoint
    from mobilya.ui.tip_drawings import DRAWINGS, render, themed_palette
    for dark in (False, True):
        palette = themed_palette(dark)
        paper = palette.color(palette.ColorRole.Base)
        for name in DRAWINGS:
            image = render(name, 240, 140, palette)
            inked = sum(1 for x in range(0, 240, 3) for y in range(0, 140, 3) if QColor(image.pixel(x, y)) != paper)
            assert inked > 60, name
    app = gui.app()
    box = app.inputs["front_gap"]
    QApplication.sendEvent(box, QHelpEvent(QEvent.Type.ToolTip, QPoint(4, 4), box.mapToGlobal(QPoint(4, 4))))
    popup = tips.tip_filter().popup
    assert popup.isVisible() and popup.drawing.name == "front_gap"
    assert popup.expert.isVisibleTo(popup) == (not gui.simple_mode_enabled())
    popup.hide()
    # Freeniture's keys never take one of FreeCAD's own.
    taken = {action.shortcut().toString() for action in gui._main_window().findChildren(QAction)
             if not action.shortcut().isEmpty()}
    assert not taken & set(access.SHORTCUTS), taken & set(access.SHORTCUTS)
    assert not access.unnamed_buttons(app.panel)
