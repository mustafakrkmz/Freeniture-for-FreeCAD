"""Make the pictures of the start guide (docs/KILAVUZ.md, docs/GUIDE.md) from the real panel.

    python tools/guide_screens.py                 # Turkish pictures into docs/guide/, English into docs/guide/en/
    python tools/guide_screens.py --out DIR       # somewhere else (the tests use a temporary folder)
    python tools/guide_screens.py --lang tr       # one language only

The panel and the "Drawings and lists" view are built offscreen with PySide6, exactly as the tests build
them, and driven through the steps of the guide: an in-memory stand-in plays FreeCAD (tests/kitchen_fakes.py),
so the pictures always show the current interface. One page of the technical drawing, the label sheet and
the room drawing PDFs is rendered too. Pictures of the real 3D model come from FreeCAD itself
(docs/cabinet_preview.png, docs/kitchen_3d.png) and are not made here.

Needs PySide6 with QtPdf (the development environment); FreeCAD is not needed.
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs" / "guide"
PANEL_SIZE = (420, 760)
OUTPUTS_SIZE = (1280, 720)
MAX_BYTES = 150_000
# Names typed in the pictures, per language.
NAMES = {"tr": {"project": "Ayşe Hanım", "customer": "Ayşe Yılmaz"},
         "en": {"project": "Smith kitchen", "customer": "Jane Smith"}}

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.name == "nt" and os.environ["QT_QPA_PLATFORM"] == "offscreen":
    # The offscreen platform finds no fonts on Windows by itself.
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class Shots:
    """Grabs widgets and PDF pages into small PNG files."""

    def __init__(self, out: Path) -> None:
        self.out = out
        self.out.mkdir(parents=True, exist_ok=True)
        self.saved: list[Path] = []

    def save_image(self, image, name: str):
        from mobilya.ui.qt import QImage, Qt
        path = self.out / f"{name}.png"
        image = image.convertToFormat(QImage.Format.Format_RGB32)
        image.save(str(path), "PNG", 9)
        while path.stat().st_size > MAX_BYTES and image.width() > 400:      # too big: a little smaller
            image = image.scaledToWidth(int(image.width() * 0.9), Qt.TransformationMode.SmoothTransformation)
            image.save(str(path), "PNG", 9)
        self.saved.append(path)
        return path

    def widget(self, widget, name: str):
        settle()
        _draw_waiting_previews(widget)
        return self.save_image(widget.grab().toImage(), name)

    def pdf_page(self, pdf: Path, name: str, width: int = 1100, page: int = 0):
        from PySide6.QtCore import QSize
        from PySide6.QtPdf import QPdfDocument
        document = QPdfDocument()
        document.load(str(pdf))
        if document.pageCount() == 0:
            raise RuntimeError(f"{pdf} has no page")
        points = document.pagePointSize(page)
        size = QSize(width, round(width * points.height() / points.width()))
        image = document.render(page, size)
        document.close()
        from mobilya.ui.qt import QColor, QImage, QPainter
        flat = QImage(image.size(), QImage.Format.Format_RGB32)
        flat.fill(QColor("white"))           # the rendered page is transparent where nothing is printed
        painter = QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        return self.save_image(flat, name)


def typed(key: str) -> str:
    from mobilya import i18n
    return NAMES.get(i18n.language(), NAMES["en"])[key]


def _draw_waiting_previews(widget) -> None:
    """The form draws its shelves-and-fronts pictures 150 ms after a change (one build for a burst): a picture taken
    at once would show them empty, so the waiting ones are drawn now."""
    from mobilya.ui.cabinet_form import CabinetForm
    forms = ([widget] if isinstance(widget, CabinetForm) else []) + widget.findChildren(CabinetForm)
    for form in forms:
        timer = getattr(form, "_preview_timer", None)
        if timer is not None and timer.isActive():
            timer.stop()
            form._refresh_previews()
    settle()


def settle() -> None:
    from mobilya.ui.qt import QApplication
    for _ in range(3):
        QApplication.processEvents()


def choose(segmented, data) -> None:
    segmented.setCurrentIndex(segmented.findData(data))


def open_step(sections, index: int) -> None:
    sections[index].set_expanded(True)
    settle()


def new_app(tmp: Path, name: str, cad):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    app = MobilyaApp(Settings(output_dir=tmp / name / "out", data_dir=tmp / name / "data"), cad=cad)
    app.panel.resize(*PANEL_SIZE)
    app.outputs.resize(*OUTPUTS_SIZE)
    app.panel.show()
    settle()
    return app


def close(app) -> None:
    app._catalog_dirty = False
    for widget in (app.panel, app.outputs):
        widget.close()
        widget.deleteLater()
    settle()


def name_project(app, label: str) -> None:
    """Give the in-memory project a name, as "Save" in FreeCAD would."""
    app.cad.documents[app.document]["label"] = label
    app.refresh()


def scroll_top(widget) -> None:
    from mobilya.ui.qt import QScrollArea
    for area in widget.findChildren(QScrollArea):
        area.verticalScrollBar().setValue(0)
    settle()


def scroll_to(app, widget) -> None:
    """Scroll the panel's form so that the widget is in view (as a user would)."""
    from mobilya.ui.qt import QScrollArea
    parent = widget.parentWidget()
    while parent is not None and not isinstance(parent, QScrollArea):
        parent = parent.parentWidget()
    if parent is not None:
        settle()
        parent.ensureWidgetVisible(widget, 0, 40)
        settle()


# ---------------------------------------------------------------------------------------- the steps
def first_cabinet(shots: Shots, tmp: Path) -> None:
    from tests.kitchen_fakes import MemoryCad
    app = new_app(tmp, "cabinet", MemoryCad())
    shots.widget(app.panel, "01_panel_start")

    app.new_project()
    name_project(app, typed("project"))
    app.preset_selector.setCurrentIndex(app.preset_selector.findData("kitchen_base"))
    app.apply_preset()            # what picking a template in the list does
    shots.widget(app.panel, "02_template")

    open_step(app.form.sections, 1)
    app.inputs["width"].setValue(800)
    app.inputs["door_count"].setValue(2)
    app.form.show_help("width")
    shots.widget(app.panel, "03_dimensions")

    open_step(app.form.sections, 2)
    app.inputs["shelf_count"].setValue(2)
    app.form.show_help("shelf_count")
    shots.widget(app.panel, "04_shelves")

    app.create_cabinet()
    scroll_top(app.panel)
    shots.widget(app.panel, "05_added")

    open_step(app.form.sections, 1)
    app.inputs["width"].setValue(900)
    app.form.show_help("width")
    shots.widget(app.panel, "06_change")

    app.update_cabinet()
    # A few more cabinets, so the lists and the drawings have something to show.
    for key in ("kitchen_drawer_base", "kitchen_wall"):
        app._enter_create_mode()
        app.preset_selector.setCurrentIndex(app.preset_selector.findData(key))
        app.apply_preset()
        app.create_cabinet()
    app._enter_create_mode()
    app.preset_selector.setCurrentIndex(app.preset_selector.findData("kitchen_wall"))
    app.apply_preset()
    app.create_cabinet()
    app.select_cabinet(app.project["cabinets"][0]["name"])
    settle()

    outputs = app.outputs
    outputs.show()
    app.tabs.setCurrentWidget(app.drawing_tab)
    shots.widget(outputs, "07_outputs_drawing")
    app.tabs.setCurrentWidget(app.cutlist_tab)
    shots.widget(outputs, "08_cut_list")
    app.tabs.setCurrentWidget(app.sheet_tab)
    shots.widget(outputs, "09_sheet_plan")
    app.tabs.setCurrentWidget(app.drill_tab)
    app.cnc_checks["gcode"].setChecked(True)      # shows the dry-run warning
    shots.widget(outputs, "10_holes_cnc")
    app.cnc_checks["gcode"].setChecked(False)
    app.tabs.setCurrentWidget(app.production.tab)
    shots.widget(outputs, "11_production_labels")
    app.tabs.setCurrentWidget(app.cost_tab)
    app.quote_panel.customer.setText(typed("customer"))
    shots.widget(outputs, "12_cost_quote")

    pdfs = tmp / "cabinet" / "pdf"
    pdfs.mkdir(parents=True, exist_ok=True)
    app.drawing_scope.setCurrentIndex(app.drawing_scope.findData("form"))
    app.export_drawing_path(pdfs / "drawing.pdf")
    shots.pdf_page(pdfs / "drawing.pdf", "13_drawing_pdf")
    app.production.export_labels_path(pdfs / "labels.pdf")
    shots.pdf_page(pdfs / "labels.pdf", "14_labels_pdf", width=760)

    # Sık karşılaşılan sorunlar: values that cannot make a cabinet keep "Add cabinet" grey and say why.
    app._enter_create_mode()
    app.preset_selector.setCurrentIndex(app.preset_selector.findData("kitchen_base"))
    app.apply_preset()
    open_step(app.form.sections, 1)
    app.inputs["height"].setValue(150)
    app.message_label.hide()
    app.form.show_help("height")
    shots.widget(app.panel, "20_grey_button")
    close(app)


def kitchen(shots: Shots, tmp: Path) -> None:
    from tests.kitchen_fakes import MemoryCad
    app = new_app(tmp, "kitchen", MemoryCad())
    choose(app.solid.type_choice, "room")
    settle()
    shots.widget(app.panel, "15_kitchen_templates")

    kitchen = app.kitchen
    kitchen.use_template("l_30_23")
    settle()
    open_step(kitchen.sections, 1)
    shots.widget(app.panel, "16_kitchen_room")

    open_step(kitchen.sections, 2)
    if kitchen.opening_list.count():
        kitchen.opening_list.setCurrentRow(0)
    scroll_to(app, kitchen.opening_list)
    shots.widget(app.panel, "17_kitchen_window")

    open_step(kitchen.sections, 4)                  # November 2026: after the smart kitchen step
    kitchen.kind_buttons["microwave"].click()
    settle()
    scroll_to(app, kitchen.add_appliance_button)
    shots.widget(app.panel, "18_kitchen_appliances")

    # Wall 1 measured 40 mm longer on site: the checks find the gap and offer to fill it.
    open_step(kitchen.sections, 1)
    kitchen.wall_rows[0][0].box.setValue(3040)
    kitchen.apply_room()
    open_step(kitchen.sections, kitchen.checks_section)
    if kitchen.check_list.count():
        kitchen.check_list.setCurrentRow(0)
    scroll_to(app, kitchen.fix_all_button)
    shots.widget(app.panel, "19_kitchen_checks")

    app.outputs.show()
    app.tabs.setCurrentWidget(kitchen.tab)
    shots.widget(app.outputs, "21_room_tab")
    pdfs = tmp / "kitchen" / "pdf"
    pdfs.mkdir(parents=True, exist_ok=True)
    kitchen.export_pdf_path(pdfs / "room.pdf")
    shots.pdf_page(pdfs / "room.pdf", "22_room_pdf")
    close(app)

    # K+: an island in front of a straight kitchen; the island step offers only what fits the room.
    app = new_app(tmp, "island", MemoryCad())
    choose(app.solid.type_choice, "room")
    kitchen = app.kitchen
    kitchen.use_template("straight_36")
    settle()
    open_step(kitchen.sections, kitchen.island_section)
    settle()
    scroll_to(app, kitchen.free_button)
    shots.widget(app.panel, "27_kitchen_island")
    kitchen.add_free_run()
    settle()
    app.outputs.show()
    app.tabs.setCurrentWidget(kitchen.tab)
    pdfs = tmp / "island" / "pdf"
    pdfs.mkdir(parents=True, exist_ok=True)
    kitchen.export_pdf_path(pdfs / "island.pdf")
    shots.pdf_page(pdfs / "island.pdf", "28_island_plan")
    close(app)


def solid_wood(shots: Shots, tmp: Path) -> None:
    from tests.kitchen_fakes import MemoryCad
    app = new_app(tmp, "solid", MemoryCad())
    app.new_project()
    solid = app.solid
    choose(solid.type_choice, "solid")
    settle()
    shots.widget(app.panel, "23_solid_table")
    choose(solid.form.choices["kind"], "chair")
    open_step(solid.form.sections, 1)
    settle()
    shots.widget(app.panel, "24_solid_chair")
    app.outputs.show()
    app.tabs.setCurrentWidget(solid.tab)
    shots.widget(app.outputs, "25_solid_tab")
    close(app)


def part_exceptions(shots: Shots, tmp: Path) -> None:
    """Stage O1: the list of a cabinet's part exceptions under the form (unfolded), with one exception left without
    its part."""
    from tests.kitchen_fakes import MemoryCad
    from mobilya.domain.presets import PRESETS_BY_KEY
    from mobilya.services import overrides
    app = new_app(tmp, "exceptions", MemoryCad())
    app.new_project()
    name_project(app, typed("project"))
    spec = PRESETS_BY_KEY["wardrobe"].cabinet(shelf_count=4)
    spec = overrides.change(spec, [("shelf_02", "rows", 2), ("door_1", "style", "glass"),
                                   ("door_2", "handle_offset", -300), ("shelf_04", "deleted", True)])
    app.form.set_spec(spec)
    app.create_cabinet()
    app.inputs["shelf_count"].setValue(3)          # the rule takes shelf 4 away: its exception waits for it
    app.update_cabinet()
    app.exceptions_box.title.setChecked(True)
    scroll_top(app.panel)
    scroll_to(app, app.exceptions_box)            # the folding box at the bottom of the form
    shots.widget(app.panel, "27_exceptions")
    close(app)


def this_part(shots: Shots, tmp: Path) -> None:
    """Stage O2: "This part" for a shelf and a door, a part moved in FreeCAD itself, the marks on the drawing."""
    from tests.kitchen_fakes import MemoryCad
    from mobilya.domain.presets import PRESETS_BY_KEY
    app = new_app(tmp, "this_part", MemoryCad())
    app.new_project()
    name_project(app, typed("project"))
    app.form.set_spec(PRESETS_BY_KEY["wardrobe"].cabinet(shelf_count=4))
    app.create_cabinet()
    app.select_parts(app.selected, ["shelf_02::drilled"])       # as a click on the shelf in the 3D view does
    app.part_page.buttons["up:height"].click()
    app.message_label.hide()
    scroll_top(app.panel)
    shots.widget(app.panel, "29_this_part_shelf")
    app.select_parts(app.selected, ["door_1"])
    app.part_page.buttons["choice:style:glass"].click()
    scroll_top(app.panel)
    shots.widget(app.panel, "30_this_part_door")
    app.close_part_page()
    model = app.cad.documents[app.document]["cabinets"][app.selected]
    shelf = next(p for p in model["parts"] if p["role"] == "shelf_03")
    model["native_edits"] = [{"role": "shelf_03", "what": "position", "axis": "z",
                              "value": round(shelf["position_mm"][2] + 50, 1), "rule": shelf["position_mm"][2]}]
    app.refresh()
    app.message_label.hide()
    scroll_top(app.panel)
    shots.widget(app.panel, "31_native_edit")
    app.native_box.buttons[0].click()
    outputs = app.outputs
    outputs.show()
    app.tabs.setCurrentWidget(app.drawing_tab)
    app.draw_fronts.setChecked(False)              # the inside: the moved shelves carry their mark too
    shots.widget(outputs, "32_marks_drawing")
    close(app)


def bound_parts(shots: Shots, tmp: Path) -> None:
    """Stage BP1: the "Bound part" step — four shelves spread between a cabinet's bottom and top."""
    from tests.api_fakes import ApiCad
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.bound.spec import FaceRef
    app = new_app(tmp, "bound", ApiCad())
    app.new_project()
    name_project(app, typed("project"))
    app.form.set_spec(Cabinet(width=800, height=1200, depth=400, plinth_height=0, door_count=0, shelf_count=0))
    app.create_cabinet()
    bound = app.bound
    choose(app.solid.type_choice, "bound")
    bound.place_section.set_expanded(True)          # stage BP2 closes the face lists on the simple page
    choose(bound.placing, "spread")
    bound.end.set_face(FaceRef(app.selected, "top", "-z"))
    bound.count.setValue(4)
    bound.label_input.setText("Raflar" if typed("project") == NAMES["tr"]["project"] else "Shelves")
    app.message_label.hide()
    scroll_top(app.panel)
    scroll_to(app, bound.place_section)            # the face lists, below the click box; before "Add": after it
    shots.widget(app.panel, "37_bound_part")       # the board's own page opens
    bound.create_part()
    close(app)


def own_templates(shots: Shots, tmp: Path) -> None:
    """Stage BP5: saving a cabinet with its bound shelves as an own template, making it again, the library, and a
    room niche kept as a box of faces (pictures 45–48)."""
    from dataclasses import asdict
    from tests.api_fakes import ApiCad
    from mobilya.api import Session
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.room import preset
    turkish = typed("project") == NAMES["tr"]["project"]
    app = new_app(tmp, "own", ApiCad())
    app.own_templates._show = lambda dialog: setattr(app.own_templates, "dialog", dialog)
    app.new_project()
    name_project(app, typed("project"))
    app.form.set_spec(Cabinet(width=1000, height=2000, depth=600, plinth_height=60, door_count=0, shelf_count=0))
    app.create_cabinet()
    session = Session(app.cad, app.document, app.settings, app.catalog)
    face = lambda obj, role, side, gap=0: {"face": {"object": obj, "role": role, "side": side}, "gap": gap}  # noqa
    made = session.execute("bound_create", {"spec": {
        "layout": {"mode": "spread", "start": face("Cabinet", "left", "+x"), "end": face("Cabinet", "right", "-x"),
                   "count": 1},
        "a": {"first": face("Cabinet", "bottom", "+z"), "second": face("Cabinet", "top", "-z")},
        "b": {"first": face("Cabinet", "left", "-y"), "second": face("Cabinet", "back", "-y")},
        "joints": {"set": "standard"}}, "label": "Bölme" if turkish else "Partition"})
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "spread", "start": face("Cabinet", "bottom", "+z"), "end": face("Cabinet", "top", "-z"),
                   "count": 3},
        "a": {"first": face("Cabinet", "left", "+x"), "second": face(made["name"], "bound_1_01", "-x")},
        "b": {"first": face("Cabinet", "left", "-y", 20), "second": face("Cabinet", "back", "-y")},
        "joints": {"set": "standard"}}, "label": "Raf" if turkish else "Shelf"})
    app.refresh()
    from mobilya.ui.app import _root
    app.own_templates.open_save()
    save = _root(app.own_templates.dialog)
    save.name_input.setText("Bölmeli dolap" if turkish else "Cabinet with partition")
    save.rows["p2_count"]["check"].setChecked(True)
    save.rows["p2_count"]["label"].setText("Raf sayısı" if turkish else "Number of shelves")
    save.rows["p2_count"]["max"].setValue(8)
    save.resize(640, 600)
    save.show()
    shots.widget(save, "45_own_template_save")
    save.save()
    save.close()
    key = save.saved_key
    app.own_templates.open_use(key)
    use = _root(app.own_templates.dialog)
    use.fields["width"].setValue(1400)
    use.fields["height"].setValue(2200)
    use.fields["p2_count"].setValue(4)
    use.refresh()
    use.resize(560, 640)
    use.show()
    shots.widget(use, "46_own_template_make")
    use.create()
    use.close()
    session.execute("own_template_duplicate", {"key": key, "name": "Gardırop" if turkish else "Wardrobe"})
    app.own_templates.open_manage()
    manage = _root(app.own_templates.dialog)
    manage.fill(key)
    manage.resize(720, 460)
    manage.show()
    shots.widget(manage, "47_own_templates")
    manage.close()
    # A partition in a niche of the room: its faces become a box of faces.
    app.new_project()
    name_project(app, typed("project"))
    app.cad.create_room(app.document, preset("u", (2400, 3600, 2400), height=2600).to_json())
    session = Session(app.cad, app.document, app.settings, app.catalog)
    wall = lambda role, side, gap=0: face("Room", role, side, gap)          # noqa: E731
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": wall("wall_2", "-y", 600)},
        "a": {"first": wall("wall_1", "-y"), "second": wall("wall_3", "-y")},
        "b": {"first": wall("floor", "+z"), "second": wall("ceiling", "-z")}},
        "label": "Niş bölmesi" if turkish else "Niche partition"})
    app.refresh()
    choose(app.solid.type_choice, "bound")
    app.bound.selected = app.project["bound"][0]["name"]
    app.own_templates.open_save()
    niche = _root(app.own_templates.dialog)
    niche.scope.setCurrentIndex(niche.scope.findData([app.bound.selected]))
    niche.name_input.setText("Niş bölmesi" if turkish else "Niche partition")
    niche.box_check.setChecked(True)
    niche.resize(640, 560)
    niche.show()
    shots.widget(niche, "48_own_template_box")
    niche.close()
    close(app)


def bound_click(shots: Shots, tmp: Path) -> None:
    """Stage BP2: a click into the space above the top shelf of an open cabinet — the faces found, the big button."""
    from tests.api_fakes import ApiCad
    from mobilya.domain.cabinet import Cabinet
    app = new_app(tmp, "bound_click", ApiCad())
    app.new_project()
    name_project(app, typed("project"))
    app.form.set_spec(Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2))
    app.create_cabinet()
    choose(app.solid.type_choice, "bound")
    back = next(p for p in app.project["cabinets"][0]["parts"] if p["role"] == "back")
    app.bound.clicks.view_clicked([(app.selected, "back")],
                                  (app.selected, "back.Face1", (400.0, back["position_mm"][1], 600.0)))
    app.message_label.hide()
    scroll_top(app.panel)
    shots.widget(app.panel, "38_bound_click")
    close(app)


def teaching(shots: Shots, tmp: Path) -> None:
    """Stage G: the list of lessons, a lesson step with its outline, two illustrated tips (simple and expert)."""
    from tests.api_fakes import ApiCad
    from mobilya.ui import lesson_box, tips
    from mobilya.ui.qt import QPoint
    app = new_app(tmp, "lessons", ApiCad())
    dialog = lesson_box.LessonList(app.lessons)
    from mobilya.ui.app import _root
    _root(dialog)
    dialog.resize(520, 520)
    dialog.show()
    shots.widget(dialog, "33_lessons")
    dialog.close()
    app.lessons.start("first_cabinet")
    app.preset_selector.setCurrentIndex(app.preset_selector.findData("kitchen_base"))
    app.apply_preset()
    app.lessons.next()
    app.message_label.hide()
    app.lessons.tick()
    shots.widget(app.panel, "34_lesson_step")
    for name, key, simple in (("35_tip_gap", "front_gap", True), ("36_tip_cam_lock", "connector", False)):
        previous = tips.simple_mode
        tips.simple_mode = (lambda: True) if simple else (lambda: False)
        try:
            widget = app.inputs["front_gap"] if key == "front_gap" else app.form.choices["connector"].buttons()[0]
            popup = tips.show_for(widget) and tips.tip_filter().popup
            shots.widget(popup, name)
            popup.hide()
        finally:
            tips.simple_mode = previous
    app.lessons._stop()
    close(app)


def new_steps(shots: Shots, tmp: Path) -> None:
    """November 2026: the Base and legs, Accessories and Shelves and uprights steps, the smart kitchen, the two
    Lessons icons."""
    from tests.kitchen_fakes import MemoryCad
    from mobilya.domain.cabinet import Cabinet
    app = new_app(tmp, "steps", MemoryCad())
    app.panel.resize(PANEL_SIZE[0], 1500)          # the whole step in one picture
    form = app.form
    form.set_spec(Cabinet(width=800, door_count=2, drawer_count=1, drawer_height=180, shelf_count=2,
                          plinth_height=150, base_type="legs", leg_model="cone_tip", leg_colour="walnut",
                          leg_accent="gold", handle_model="bow", handle_finish="gold", drawer_handles="own",
                          drawer_handle_model="cup", drawer_handle_spacing=96, shelf_support="rafix"))
    for key, name in (("base", "50_base_legs"), ("accessories", "51_accessories"), ("inside", "52_shelves")):
        form.step(key).set_expanded(True)
        settle()
        shots.widget(form.step(key), name)
    close(app)
    app = new_app(tmp, "smart", MemoryCad())
    choose(app.solid.type_choice, "room")
    kitchen = app.kitchen
    from mobilya.domain.room import new_opening, preset
    room = preset("single", [3600])
    room = room.with_opening(new_opening(room, "window", 1, position=2200, width=800, height=1100, elevation=1100))
    app.new_project()
    app.cad.create_kitchen(app.document, room.to_json(), [])
    app.refresh()
    settle()
    open_step(kitchen.sections, 3)
    kitchen.refresh()
    settle()
    shots.widget(kitchen.sections[3], "53_smart_kitchen")
    close(app)
    from mobilya.ui import commands
    from mobilya.ui.qt import QColor, QIcon, QImage, QPainter
    image = QImage(150, 72, QImage.Format.Format_RGB32)
    image.fill(QColor("#f2f4f7"))
    painter = QPainter(image)
    for index, done in enumerate((False, True)):
        painter.drawPixmap(12 + index * 76, 6, QIcon(commands.lessons_icon(done)).pixmap(60, 60))
    painter.end()
    shots.save_image(image, "54_lessons_icon")


def interior(shots: Shots) -> None:
    """November 2026: the shelves-and-uprights window, its two tabs, on the bookcase with drawers and doors whose
    top gap is split once more (an upright, a shelf beside it)."""
    from mobilya.domain.presets import PRESETS_BY_KEY
    from mobilya.services import interior_editor as editor
    from mobilya.ui.interior_window import InteriorWindow
    cabinet = PRESETS_BY_KEY["bookcase_split"].cabinet()
    cabinet = editor.split(cabinet, ["B1G4"], "x", confirm=True).cabinet
    cabinet = editor.split(cabinet, ["B1G4.2"], "z", 2).cabinet
    window = InteriorWindow(cabinet, ask=lambda _text: True)
    window.resize(1000, 640)
    window.map.select(["B1G4.2.2"])
    window.show()
    shots.widget(window, "55_interior_shelves")
    window.tabs.setCurrentIndex(1)
    window.map.select(["B1G2.1"])
    shots.widget(window, "56_interior_fronts")
    window.close()


def materials(shots: Shots, tmp: Path) -> None:
    """The material management's My boards tab (a board being entered) and its Edge bands tab (changes waiting)."""
    from mobilya.domain.cabinet import Cabinet
    from mobilya.services import stock as st
    from mobilya.ui.material_manager import MaterialManager
    from tests.kitchen_fakes import MemoryCad
    app = new_app(tmp, "materials", MemoryCad())
    app.new_project()
    app.form.set_spec(Cabinet(width=800, height=720, depth=560, door_count=0, shelf_count=2))
    app.create_cabinet()
    st.save(app.settings.data_dir, st.add_sheets(st.Stock(), "MDF Lam Beyaz", 18, 2800, 2100, 5)[0])
    dialog = MaterialManager(app, app._dialog_parent())
    dialog.resize(1100, 720)
    dialog.show()
    boards = dialog.boards
    boards.material.setEditText("MDF Lam Antrasit")
    boards.set_thicknesses([8, 18])
    boards.set_size(3660, 1830)
    boards.price.setValue(2450)
    boards.rack_count.setValue(4)
    boards.save()
    boards.new_board()
    boards.material.setEditText("Kontrplak Huş")
    boards.set_size(2440, 1220)
    boards.price.setValue(1800)
    dialog.show_tab("boards")
    shots.widget(dialog, "57_my_boards")
    bands = dialog.bands
    dialog.show_tab("bands")
    bands.select_roles(["shelf_01", "shelf_02"])
    bands.choose_band("EB3")
    bands.set_counts(2, 2)
    shots.widget(dialog, "58_edge_bands")
    bands.pending.clear()
    dialog.close()
    close(app)


def replace_question(shots: Shots) -> None:
    """The question shown when a file with the same name already exists (Sık karşılaşılan sorunlar)."""
    from mobilya.i18n import tr
    from mobilya.ui.qt import QMessageBox
    box = QMessageBox(QMessageBox.Icon.Question, tr("Replace file"),
                      tr("'{name}' already exists. Replace it? The old file is kept as '{backup}'.",
                         name="kesim_listesi_Mutfak.csv", backup="kesim_listesi_Mutfak.csv.bak"),
                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.button(QMessageBox.StandardButton.Yes).setText(tr("Yes"))
    box.button(QMessageBox.StandardButton.No).setText(tr("button|No"))
    box.show()
    shots.widget(box, "26_replace_file")
    box.close()


def make(out: Path, language: str) -> list[Path]:
    """Every picture of the guide in one language; returns the files written."""
    from mobilya import i18n
    from mobilya.ui.qt import QApplication, QFont
    qt = QApplication.instance() or QApplication([])
    if os.name == "nt":        # symbols such as ✎ and 🔧 come from these fonts, as on a normal Windows desktop
        font = QFont("Segoe UI", 9)
        font.setFamilies(["Segoe UI", "Segoe UI Symbol", "Segoe UI Emoji"])
        qt.setFont(font)
    previous = i18n.language()
    i18n.set_language(language)
    shots = Shots(out)
    try:
        with tempfile.TemporaryDirectory(prefix="mobilya_guide_") as folder:
            tmp = Path(folder)
            first_cabinet(shots, tmp)
            kitchen(shots, tmp)
            solid_wood(shots, tmp)
            part_exceptions(shots, tmp)
            this_part(shots, tmp)
            bound_parts(shots, tmp)
            own_templates(shots, tmp)
            bound_click(shots, tmp)
            teaching(shots, tmp)
            new_steps(shots, tmp)
            interior(shots)
            materials(shots, tmp)
            replace_question(shots)
    finally:
        i18n.set_language(previous)
    return shots.saved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(os.environ.get("MOBILYA_GUIDE_OUT", DEFAULT_OUT)),
                        help="folder for the pictures (default docs/guide; English goes into its 'en' folder)")
    parser.add_argument("--lang", choices=("tr", "en", "all"), default="all")
    args = parser.parse_args(argv)
    languages = ("tr", "en") if args.lang == "all" else (args.lang,)
    for language in languages:
        folder = args.out if language == "tr" else args.out / "en"
        saved = make(folder, language)
        big = [p for p in saved if p.stat().st_size > MAX_BYTES]
        print(f"{language}: {len(saved)} pictures in {folder}")
        for path in big:
            print(f"  larger than {MAX_BYTES // 1000} KB: {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
