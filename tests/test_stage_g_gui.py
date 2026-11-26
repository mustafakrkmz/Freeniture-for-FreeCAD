"""Stage G in the panel (in-memory model): lessons clicked through, illustrated tips, keyboard, names, text size."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")
from pathlib import Path

import pytest

from mobilya.i18n import tr
from mobilya.settings import Settings
from mobilya.ui import access, tips
from mobilya.ui.app import MobilyaApp
from mobilya.ui import lesson_box
from mobilya.ui.qt import QApplication, QColor, QEvent, QHelpEvent, QPoint, QTest, Qt, QWidget
from mobilya.ui.tip_drawings import DRAWINGS, render, themed_palette
from tests.api_fakes import ApiCad

# A 1366 × 768 screen: the dock at most 520 px wide (846 px stay for the 3D view), at most 620 px high (FreeCAD's
# title, menu, one toolbar row, status bar and the dock's title take the rest).
PANEL_LIMIT = (520, 620)
MODES = ("cabinet", "solid", "room", "bound")     # the furniture types, bound parts of stage BP1 included


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def make_window(tmp_path, cad=None):
    window = MobilyaApp(Settings(output_dir=tmp_path / "out", data_dir=tmp_path / "data"), cad=cad or ApiCad())
    window.panel.resize(420, 760)
    window.panel.show()
    window.outputs.show()
    return window


@pytest.fixture
def window(qt_app, tmp_path):
    window = make_window(tmp_path)
    yield window
    close(window)


def close(window):
    window.lessons._stop()
    window._catalog_dirty = False
    for widget in (window.panel, window.outputs):
        widget.close()
        widget.deleteLater()
    QApplication.processEvents()


def click(button):
    assert button.isVisible() and button.isEnabled(), button.text()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def pick(combo, data):
    index = combo.findData(data)
    assert index >= 0, data
    combo.setCurrentIndex(index)
    combo.activated.emit(index)            # what a user's choice in the list sends


def choose(segmented, data):
    for row, value in getattr(segmented, "shown_as", lambda d: [(segmented, d)])(data):   # the types: two rows
        click(row.buttons()[row.findData(value)])


class Lesson:
    """Drives the lesson box like a user: the step's action, then Next (which must be off before the action)."""

    def __init__(self, window, key):
        self.window = window
        self.controller = window.lessons
        assert self.controller.start(key)
        self.steps = []

    @property
    def step(self):
        return self.controller.run.step.key if self.controller.run else None

    def ready(self):
        self.controller.tick()
        return self.controller.box.next_button.isEnabled()

    def do(self, key, action):
        assert self.step == key
        assert not self.ready(), f"{key}: done before the action"
        action()
        QApplication.processEvents()
        assert self.ready(), f"{key}: not done after the action"
        self.steps.append(key)
        click(self.controller.box.next_button)


def user_project(window):
    window.new_project()
    pick(window.preset_selector, "bookcase")
    window.create_cabinet()
    return window.document, dict(window.cad._doc(window.document)["cabinets"]), list(window.cad.transactions)


def save_names(window, tmp_path):
    counter = iter(range(1, 100))
    window._save_name = lambda title, stem, suffix, filters: tmp_path / f"file_{next(counter)}{suffix}"

    class Folder:
        @staticmethod
        def getExistingDirectory(*args):
            return str(tmp_path)
    import mobilya.ui.app as app_module
    return Folder, app_module


def test_lesson_1_first_cabinet_by_clicking(window, tmp_path):
    document, cabinets, _ = user_project(window)
    lesson = Lesson(window, "first_cabinet")
    assert window.document != document and window.project["label"] == tr("Lesson: {title}",
                                                                         title=tr("Your first cabinet"))
    assert window.lessons.highlight.isVisible() and window.lessons.highlight.target is window.form.preset_button
    lesson.do("template", lambda: pick(window.preset_selector, "kitchen_base"))
    # The width is in a closed step: its header is outlined until the step is opened.
    window.lessons.tick()
    assert window.lessons.highlight.target is window.form.sections[1].header
    lesson.do("width", lambda: (click(window.form.sections[1].header), window.inputs["width"].setValue(500)))
    lesson.do("add", lambda: click(window.create_button))
    lesson.do("change", lambda: window.inputs["width"].setValue(450))
    lesson.do("apply", lambda: click(window.update_button))
    lesson.do("cut_list", lambda: window.tabs.setCurrentWidget(window.cutlist_tab))
    assert window.lessons.run is None and not window.lessons.area.isVisible()
    assert "first_cabinet" in window.prefs.get("lessons_done")
    assert window.document == document                       # back on the user's project, untouched
    assert window.cad._doc(document)["cabinets"].keys() == cabinets.keys()


def test_lesson_2_fronts_and_one_part(window):
    lesson = Lesson(window, "fronts_and_parts")
    lesson.do("template", lambda: pick(window.preset_selector, "kitchen_combo_base"))
    lesson.do("doors", lambda: (window.inputs["width"].setValue(800), click(window.form.sections[3].header),
                                window.inputs["door_count"].setValue(2)))
    lesson.do("drawers", lambda: window.inputs["drawer_count"].setValue(2))
    lesson.do("add", lambda: click(window.create_button))
    shelf = next(label for _, items in window.part_choices() for label, roles in items if roles[0].startswith("shelf"))
    lesson.do("choose_shelf", lambda: next(a for a in window.build_part_menu().actions() if a.text() == shelf).trigger())
    lesson.do("shelf_up", lambda: click(window.part_page.buttons["up:height"]))
    lesson.do("back", lambda: click(window.part_page.back_button))
    assert window.lessons.run is None


def test_lesson_3_kitchen(window, tmp_path):
    save_names(window, tmp_path)
    kitchen = window.kitchen
    lesson = Lesson(window, "kitchen")
    lesson.do("room_mode", lambda: choose(window.solid.type_choice, "room"))

    def room():
        click(kitchen.sections[1].header)
        choose(kitchen.shape, "single")
        kitchen.wall_rows[0][0].box.setValue(3000)
        click(kitchen.room_button)
    lesson.do("room", room)
    for kind in ("sink", "dishwasher", "hob"):
        if not kitchen.sections[4].is_expanded():           # the appliances, after the smart kitchen
            click(kitchen.sections[4].header)
        lesson.do(kind, lambda k=kind: (click(kitchen.kind_buttons[k]), click(kitchen.add_appliance_button)))

    def hood():
        click(kitchen.kind_buttons["hood"])
        choose(kitchen.appliance_wall, 1)
        kitchen.appliance_auto.setChecked(False)
        kitchen.appliance_offset.setValue(1400)
        click(kitchen.add_appliance_button)
    lesson.do("hood", hood)
    lesson.do("room_pdf", lambda: (window.tabs.setCurrentWidget(kitchen.tab), click(kitchen.pdf_button)))
    assert window.lessons.run is None


def test_lesson_4_production(window, tmp_path):
    folder, app_module = save_names(window, tmp_path)
    original = app_module.QFileDialog
    app_module.QFileDialog = folder
    try:
        lesson = Lesson(window, "production")
        lesson.do("cabinet", lambda: (pick(window.preset_selector, "kitchen_drawer_base"),
                                      click(window.create_button)))
        lesson.do("holes", lambda: window.tabs.setCurrentWidget(window.drill_tab))
        lesson.do("drilling_pdf", lambda: click(window.drill_pdf_button))
        lesson.do("labels", lambda: (window.tabs.setCurrentWidget(window.production.tab),
                                     click(window.production.labels_button)))
        lesson.do("sheets", lambda: window.tabs.setCurrentWidget(window.sheet_tab))

        def cnc():
            window.tabs.setCurrentWidget(window.drill_tab)
            window.cnc_checks["sheet"].setChecked(True)
            click(window.cnc_button)
        lesson.do("cnc", cnc)
    finally:
        app_module.QFileDialog = original
    assert window.lessons.run is None
    assert any(path.suffix == ".pdf" for path in tmp_path.iterdir())


def test_lesson_5_solid_table(window, tmp_path):
    save_names(window, tmp_path)
    solid = window.solid
    lesson = Lesson(window, "solid_table")
    lesson.do("solid_mode", lambda: choose(solid.type_choice, "solid"))
    lesson.do("template", lambda: pick(solid.form.preset_selector, "dining_table_6"))
    lesson.do("joints", lambda: (click(solid.form.sections[5].header),
                                 choose(solid.form.choices["tenon_style"], "mitred")))
    lesson.do("add", lambda: click(solid.create_button))
    lesson.do("checks", lambda: (window.tabs.setCurrentWidget(solid.tab), solid.details.setCurrentWidget(solid.checks_text)))
    lesson.do("stock_csv", lambda: (solid.details.setCurrentIndex(0), click(solid.stock_button)))
    assert window.lessons.run is None


def test_lesson_6_supplier_hinges_and_inches(window):
    from mobilya import units
    lesson = Lesson(window, "catalogues")
    lesson.do("cabinet", lambda: (pick(window.preset_selector, "kitchen_base"), click(window.create_button)))
    hinge = window.form.system_inputs["hinge"]
    lesson.do("hinge", lambda: hinge.setCurrentIndex(hinge.findData("blum_clip_top_blumotion_110_inserta")))
    lesson.do("apply", lambda: click(window.update_button))
    lesson.do("hardware", lambda: window.tabs.setCurrentWidget(window.hardware_tab))
    libraries = list(window.catalog.libraries)
    try:
        lesson.do("inches", lambda: window.apply_catalogue_choices("in", libraries, {}))

        def type_inches():
            box = window.inputs["width"]
            box.lineEdit().setText("31 1/2")
            box.interpretText()
            click(window.update_button)
        lesson.do("type_inches", type_inches)
        lesson.do("millimetres", lambda: window.apply_catalogue_choices("mm", libraries, {}))
    finally:
        units.set_unit("mm")
    assert window.lessons.run is None


def test_a_lesson_is_left_saved_and_resumed(qt_app, tmp_path):
    window = make_window(tmp_path)
    try:
        document, cabinets, _ = user_project(window)
        lesson = Lesson(window, "first_cabinet")
        lesson.do("template", lambda: pick(window.preset_selector, "kitchen_base"))
        lesson.do("width", lambda: window.inputs["width"].setValue(500))
        lesson.do("add", lambda: click(window.create_button))
        lessons_doc = window.document
        click(window.lessons.box.leave_button)
        assert window.document == document and not window.lessons.area.isVisible()
        saved = window.lessons.saved()
        assert (saved.lesson, saved.step, saved.document) == ("first_cabinet", 3, lessons_doc)
        assert Path(saved.file).is_file() and Path(saved.file).parent == tmp_path / "data" / "lessons"
        assert window.cad._doc(document)["cabinets"].keys() == cabinets.keys()
        # Resume in the same session: back on the lesson's project at the step it was left.
        dialog = lesson_box.LessonList(window.lessons)
        dialog.show()
        assert dialog.chosen() == "first_cabinet" and dialog.resume_button.isEnabled()
        click(dialog.resume_button)
        assert window.document == lessons_doc and window.lessons.run.step.key == "change"
        click(window.lessons.box.leave_button)
    finally:
        close(window)
    # FreeCAD restarted: the lesson's file is opened again; its cabinet is not in it (the fake opens it empty), so the
    # lesson goes back to the step that adds it.
    again = make_window(tmp_path)
    try:
        assert again.lessons.start("first_cabinet", resume=True)
        assert again.lessons.run.step.key == "add"
        assert again.project["file"].endswith("first_cabinet.FCStd")
    finally:
        close(again)


def test_a_running_lesson_survives_a_rebuilt_panel(qt_app, tmp_path):
    """A new language or unit builds the panel again (workbench.rebuild): the lesson carries on in the new one."""
    window = make_window(tmp_path)
    rebuilt = None
    try:
        lesson = Lesson(window, "first_cabinet")
        lesson.do("template", lambda: pick(window.preset_selector, "kitchen_base"))
        rebuilt = make_window(tmp_path, window.cad)
        assert rebuilt.lessons.run.step.key == "width" and rebuilt.lessons.area.isVisible()
    finally:
        if rebuilt is not None:
            close(rebuilt)
        close(window)


# ---------------------------------------------------------------------------------------------- illustrated tips
@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_every_drawing_renders_and_reads_in_both_themes(qt_app, dark):
    palette = themed_palette(dark)
    paper = palette.color(palette.ColorRole.Base)
    for name in DRAWINGS:
        image = render(name, 240, 140, palette)
        inked = sum(1 for x in range(0, 240, 2) for y in range(0, 140, 2) if QColor(image.pixel(x, y)) != paper)
        assert inked > 150, name                      # not empty
        contrast = abs(palette.color(palette.ColorRole.Text).lightness() - paper.lightness())
        assert contrast > 150


def test_the_required_fields_carry_their_tip(window):
    attached = {}
    for widget, key in window.form._help_of.items():
        if widget.property(tips.PROPERTY):
            attached.setdefault(key, widget.property(tips.PROPERTY))
    for value, button in zip(window.form.choices["connector"]._data, window.form.choices["connector"].buttons()):
        if button.property(tips.PROPERTY):
            attached[f"connector:{value}"] = button.property(tips.PROPERTY)
    window.create_cabinet()
    window.show_part_page(["left"])
    if "board" in window.part_page.folded:          # the Board group starts shut: its settings are built when open
        window.part_page.groups["board"].click()
    page = tips.attach_part_page(window.part_page)
    assert page >= 3
    for name, widget in window.part_page.buttons.items():
        if widget.property(tips.PROPERTY):
            attached[name.split(":")[1] if ":" in name else name] = widget.property(tips.PROPERTY)
    missing = [key for key in tips.REQUIRED if key not in attached]
    assert not missing, missing
    assert attached["front_gap"] == "front_gap" and attached["connector:confirmat"] == "pilot"
    assert attached["bands"] == "edge_band" and attached["grain"] == "grain"          # bands: the window


def test_a_tip_shows_drawing_plain_words_and_the_expert_line(window, monkeypatch):
    box = window.inputs["front_gap"]
    event = QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), box.mapToGlobal(QPoint(5, 5)))
    monkeypatch.setattr(tips, "simple_mode", lambda: False)
    QApplication.sendEvent(box, event)
    popup = tips.tip_filter().popup
    assert popup.isVisible() and popup.drawing.name == "front_gap"
    assert popup.plain.text() == tr("The gap around and between the doors, so they open without rubbing.")
    assert "3 mm" in popup.expert.text() and "1,5 mm" in popup.expert.text() and popup.expert.isVisibleTo(popup)
    popup.hide()
    monkeypatch.setattr(tips, "simple_mode", lambda: True)          # the simple interface: no expert line
    QApplication.sendEvent(box, QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), box.mapToGlobal(QPoint(5, 5))))
    assert popup.isVisible() and not popup.expert.isVisibleTo(popup)
    QApplication.sendEvent(box, QEvent(QEvent.Type.Leave))
    assert not popup.isVisible()


def test_tip_numbers_come_from_the_domain():
    from mobilya.domain import drilling
    assert f"{drilling.MINIFIX_A:g}" in tips.TIPS["cam_lock"].expert_text()
    assert f"Ø{drilling.CONFIRMAT_PILOT:g}" in tips.TIPS["pilot"].expert_text()
    assert "37" in tips.TIPS["shelf_pins"].expert_text() and "32" in tips.TIPS["shelf_pins"].expert_text()
    assert set(tips.FIELD_TIPS.values()) | set(tips.PART_TIPS.values()) <= set(tips.TIPS)
    assert {tip.drawing for tip in tips.TIPS.values()} <= set(DRAWINGS)


# ---------------------------------------------------------------------------------------------- accessibility
def test_no_button_is_read_as_a_bare_sign(window):
    for mode in MODES:
        choose(window.solid.type_choice, mode)
        for root in (window.panel, window.outputs):
            assert not access.unnamed_buttons(root), [b.text() for b in access.unnamed_buttons(root)]
    choose(window.solid.type_choice, "cabinet")
    plus = window.form.fields["width"].plus
    assert plus.accessibleName() == f"{tr('Width')}: {tr('Increase')}"
    window.create_cabinet()
    window.show_part_page(["shelf_01"])
    assert not access.unnamed_buttons(window.part_page)


def test_keyboard_main_button_and_steps(window):
    window.panel.activateWindow()
    window.inputs["width"].setFocus()
    access.open_step(window, 3)
    assert window.form.sections[2].is_expanded()
    assert window.form.sections[2].body.isAncestorOf(window.panel.focusWidget())
    window.new_project()
    assert access.press_primary(window)                # Ctrl+Enter: "Add cabinet"
    assert len(window.project["cabinets"]) == 1
    assert {s.key().toString() for s in window.shortcuts} >= {"Ctrl+Return", "Alt+1", "Alt+9", "Ctrl+F1"}
    assert all(s.context() == Qt.ShortcutContext.WidgetWithChildrenShortcut for s in window.shortcuts)
    # November 2026: Alt+N opens the step whose header shows N, after the hidden drawers' step and in the user's order.
    form = window.form
    for number in range(1, 10):
        assert access.open_step(window, number)
        opened = next(s for s in form.sections if s.is_expanded() and not s.isHidden())
        assert opened.number == number, (number, opened.key)
        opened.set_expanded(False)
    keys = [s.key for s in form._order]
    form.apply_layout([keys[0], "joints", *[k for k in keys[1:] if k != "joints"]], ["size"])
    assert access.open_step(window, 2) and form.step("joints").is_expanded()
    form.apply_layout()
    window.inputs["front_gap"].setFocus()
    assert access.show_tip(window) and tips.tip_filter().popup.isVisible()
    tips.tip_filter().hide()


def test_tab_moves_through_the_form_from_top_to_bottom(window):
    form = window.form
    sections = form.sections

    def section_of(widget):
        return next((i for i, s in enumerate(sections) if s.isAncestorOf(widget)), None)
    first = sections[0].header
    seen, widget = [0], first
    for _ in range(2000):
        widget = widget.nextInFocusChain()
        if widget is first:
            break
        if form.isAncestorOf(widget) and widget.focusPolicy() & Qt.FocusPolicy.TabFocus:
            index = section_of(widget)
            if index is not None:
                seen.append(index)
    assert seen == sorted(seen) and set(seen) == set(range(len(sections)))
    # Each step: its header first, its "Next step" button last.
    chain = access.tab_order(form)
    for index, section in enumerate(sections[:-1]):
        own = [w for w in chain if section.isAncestorOf(w)]
        assert own[0] is section.header and own[-1] is form._next_buttons[index]


@pytest.mark.parametrize("scale", access.SCALES)
def test_larger_text_keeps_the_panel_on_a_small_screen(qt_app, tmp_path, scale):
    window = make_window(tmp_path)
    try:
        access.apply_text_scale(window, scale)
        assert window.prefs.get(access.PREFERENCE) == scale
        assert ("%.1fpt" % (10 * scale) if scale != 1.0 else "10pt") in window.panel.styleSheet()
        widths = {}
        for mode in MODES:
            choose(window.solid.type_choice, mode)
            QApplication.processEvents()
            widths[mode] = window.panel.minimumSizeHint().width()
        window.lessons.start("first_cabinet")
        for mode in MODES:
            choose(window.solid.type_choice, mode)
            QApplication.processEvents()
            size = window.panel.minimumSizeHint()
            assert size.width() <= max(widths[mode], 420), (mode, size)      # the lesson box never widens it
            assert size.width() <= PANEL_LIMIT[0] and size.height() <= PANEL_LIMIT[1], (mode, size)
    finally:
        close(window)


def test_new_commands_are_registered_translated_and_have_icons():
    from mobilya.ui import commands
    names = {c.name: c for c in commands.COMMANDS}
    for name in ("Mobilya_Lessons", "Mobilya_TextSize"):
        command = names[name]
        assert command.active is None and Path(commands._icon(command.icon)).name == f"{command.icon}.svg"
        assert tr(command.text) != command.text
    assert "Mobilya_Lessons" in commands.TOOLBAR and commands.TOOLBAR[-1] == "Mobilya_Guide"
    assert "Mobilya_TextSize" in commands.MENU and "Mobilya_Lessons" in commands.MENU
    assert commands.language_choices()[:2] == [("en", "English"), ("tr", "Türkçe")]


def test_the_lessons_are_in_the_toolbar_and_their_icon_says_when_all_are_done(window):
    # November 2026: no link in the panel; the toolbar's icon shows unfinished lessons, then every one finished.
    from mobilya.services import lessons as engine
    from mobilya.ui import commands
    from mobilya.ui.qt import QPushButton
    assert window.lessons.buttons == []
    assert not any("🎓" in b.text() for b in window.panel.findChildren(QPushButton))
    assert not window.lessons.all_done() and Path(commands.lessons_icon(False)).name == "lessons.svg"
    window.prefs.set("lessons_done", [lesson.key for lesson in engine.lessons()])
    assert window.lessons.all_done() and Path(commands.lessons_icon(True)).name == "lessons_done.svg"
