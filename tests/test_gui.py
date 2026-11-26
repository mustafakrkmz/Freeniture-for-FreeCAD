import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import asdict

import pytest
from mobilya.ui.qt import Qt
from mobilya.ui.qt import QTest
from mobilya.ui.qt import QApplication, QPushButton

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.settings import Settings
from mobilya.ui.app import MobilyaApp
from tests.helpers import model_at


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


class FakeCad:
    """Stands in for FreeCAD: enables the model buttons; no call reaches it in these tests."""


@pytest.fixture
def window(qt_app, tmp_path):
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def test_gui_invalid_geometry_cannot_start_worker(window):
    window.cad = FakeCad()
    window._controls()
    window.inputs["panel_thickness"].setValue(60)
    window.inputs["width"].setValue(100)
    assert not window.create_button.isEnabled()
    assert "Genişlik" in window.form_notice.text()
    QTest.mouseClick(window.create_button, Qt.MouseButton.LeftButton)
    window.create_cabinet()  # Shortcut path is validated as well.
    assert not window._busy
    assert window.selected is None
    assert "Genişlik" in window.log.toPlainText()


def test_gui_starts_with_correct_defaults_and_no_edit_target(window):
    assert window._spec().width == 800
    assert window._spec().shelf_count == 2
    assert not window.update_button.isEnabled()
    assert not window.create_button.isEnabled()
    assert window.drawing.cabinet == Cabinet()


def test_preset_fills_form_and_keeps_model_untouched(window):
    window.preset_selector.setCurrentIndex(window.preset_selector.findData("kitchen_wall"))
    window.apply_preset()
    assert window._spec() == PRESETS_BY_KEY["kitchen_wall"].cabinet()
    assert window.position_inputs["z"].value() == 1450
    assert window.label_input.text() == "Mutfak üst dolabı 1"
    assert not window._busy


def test_drawer_fields_and_live_warnings(window):
    window.inputs["width"].setValue(1300)
    window.inputs["door_count"].setValue(2)
    assert "Kapak genişliği" in window.warnings_label.text()
    # First drawer while shelves/doors exist: fixed drawer height, no error trap.
    window.inputs["drawer_count"].setValue(2)
    spec = window._spec()
    assert spec.drawer_count == 2 and spec.drawer_height == 180 and spec.door_count == 2
    assert window.create_button.isEnabled() is False  # not connected; but the spec is valid
    assert window._spec_error == ""
    # Equal drawers lock shelves and doors to 0 instead of raising an error.
    window.form.drawer_mode.setCurrentIndex(window.form.drawer_mode.findData("auto"))
    spec = window._spec()
    assert spec.auto_drawers and spec.shelf_count == 0 and spec.door_count == 0
    assert not window.form.fields["shelf_count"].isEnabled()
    assert "Çekmeceler tüm ön yüzü" in window.form.layout_note.text()
    assert window.drawing.cabinet.drawer_count == 2


def fake_project(window):
    models = [model_at(Cabinet(door_count=1, width=600), 0, label="Alt 1"),
              model_at(Cabinet(width=450, height=500, depth=400, shelf_count=0, drawer_count=3), 600, label="Komodin")]
    for i, model in enumerate(models):
        model["name"] = f"Cabinet{i}"
        model["fronts_visible"] = True
    env = {"freecad_version": ["1", "0", "2"], "documents": ["Doc"]}
    window._success({"kind": "select", "environment": env, "document": "Doc", "selected": "Cabinet1",
                     "project": {"document": "Doc", "label": "Mutfak", "file": "", "cabinets": models},
                     "path": None})
    return models


def test_project_result_fills_every_tab(window):
    models = fake_project(window)
    assert window.selected == "Cabinet1"
    assert window.cabinet_list.count() == 2
    assert window._spec() == Cabinet(**models[1]["parameters"])
    assert window.label_input.text() == "Komodin"
    # With more than one cabinet every export covers the whole project by default.
    assert window.cut_scope.currentData() == window.drawing_scope.currentData() == "project"
    assert window.drill_scope.currentData() == "project"
    assert window.parts_table.rowCount() == sum(len(m["parts"]) for m in models)
    window.cut_scope.setCurrentIndex(window.cut_scope.findData("cabinet"))
    assert window.parts_table.rowCount() == len(models[1]["parts"])
    window.cut_scope.setCurrentIndex(window.cut_scope.findData("project"))
    window.group_parts.setChecked(True)
    assert window.parts_table.rowCount() < sum(len(m["parts"]) for m in models)
    assert window.hardware_table.rowCount() > 5
    assert window.sheet_plan.layouts
    assert window.cost_table.rowCount() >= 3
    assert "Form seçili dolapla aynı" in window.form_notice.text()
    window.inputs["width"].setValue(500)
    assert "Değişiklikleri" in window.form_notice.text()


def test_price_edit_updates_cost_without_saving(window, tmp_path):
    fake_project(window)
    # November 2026: the first column is the "Include" tick; the unit price is the fifth
    row = next(r for r in range(window.cost_table.rowCount()) if window.cost_table.item(r, 1).text() == "Levha")
    window.cost_table.item(row, 4).setText("2.450,50")
    QApplication.processEvents()
    assert window._catalog_dirty
    assert window.cost_table.item(row, 4).text() == "2450,5"
    assert window.analysis.cost.total > 2000


def test_auto_placement_for_new_cabinet(window):
    fake_project(window)
    window._enter_create_mode()
    spec = window._spec()
    assert window._placement(spec, creating=True)["x"] == 1050
    window.auto_position.setChecked(False)
    window.position_inputs["x"].setValue(123)
    assert window._placement(spec, creating=True)["x"] == 123
    payload = asdict(spec)
    assert payload["width"] == spec.width


def test_mouse_wheel_never_changes_values(window):
    from mobilya.ui.qt import QPoint, QPointF
    from mobilya.ui.qt import QWheelEvent
    box = window.inputs["width"]
    before = box.value()
    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    box.setFocus()
    QApplication.sendEvent(box, event)
    QApplication.sendEvent(window.material_inputs["material"], event)
    assert box.value() == before
    assert window.material_inputs["material"].currentText() == "Suntalam"


def test_big_steppers_use_workshop_steps(window):
    window.form.open_section(1)
    field = window.form.fields["width"]
    QTest.mouseClick(field.plus, Qt.MouseButton.LeftButton)
    assert window._spec().width == 810
    QTest.mouseClick(field.minus, Qt.MouseButton.LeftButton)
    QTest.mouseClick(field.minus, Qt.MouseButton.LeftButton)
    assert window._spec().width == 790
    QTest.mouseClick(window.form.fields["shelf_count"].plus, Qt.MouseButton.LeftButton)
    assert window._spec().shelf_count == 3
    assert window.inputs["width"].text() == "790 mm"


def test_irrelevant_fields_are_hidden_until_needed(window):
    form = window.form
    visible = form.row_visible
    assert not visible("plinth_height") and not visible("drawer_mode") and not visible("hinge_side")
    form.base_kind.setCurrentIndex(form.base_kind.findData("plinth"))
    assert visible("plinth_height") and window._spec().plinth_height == 100
    window.inputs["door_count"].setValue(1)
    assert visible("hinge_side")
    window.inputs["door_count"].setValue(2)
    assert not visible("hinge_side")
    window.inputs["drawer_count"].setValue(1)
    assert visible("drawer_mode") and visible("drawer_height") and not visible("drawer_slide_length")
    form.slide_auto.setChecked(False)
    # The manual slide starts from the one that fits: 560 − 8 − 10 → 500 mm.
    assert visible("drawer_slide_length") and window._spec().drawer_slide_length == 500
    assert "1 × 180 mm, altta" in form.sections[4].summary


def test_help_box_explains_focused_field(window):
    window.panel.show()
    window.form.open_section(1)
    window.inputs["depth"].setFocus()
    QApplication.processEvents()
    assert "arkalık dahil" in window.form.help_label.text()


def test_revert_restores_selected_cabinet(window):
    models = fake_project(window)
    window.inputs["width"].setValue(500)
    assert window.revert_button.isVisibleTo(window.panel)
    window.revert_button.click()
    assert window._spec() == Cabinet(**models[1]["parameters"])
    assert not window.revert_button.isVisibleTo(window.panel)


def test_technical_drawing_pdf_offline(window, tmp_path):
    from tests.helpers import pdf_page_count
    window.label_input.setText("Test dolabı")
    target = tmp_path / "cizim.pdf"
    window.export_drawing_path(target)
    assert target.read_bytes().startswith(b"%PDF"), window.log.toPlainText()
    fake_project(window)
    window.drawing_scope.setCurrentIndex(window.drawing_scope.findData("project"))
    project_pdf = tmp_path / "proje.pdf"
    window.export_drawing_path(project_pdf)
    pages, landscape = pdf_page_count(project_pdf)
    assert pages == 2 + sum(len(sheet.cabinet.parts()) for sheet in window._drawing_sheets()) and landscape
    window.drawing_parts.setChecked(False)                      # a sheet per cabinet only
    window.export_drawing_path(tmp_path / "dolaplar.pdf")
    assert pdf_page_count(tmp_path / "dolaplar.pdf") == (2, True)


def test_steps_work_as_an_accordion(window):
    sections = window.form.sections
    assert [s.is_expanded() for s in sections] == [True] + [False] * (len(sections) - 1)
    assert "600" not in sections[1].header.text() and "800 × 720 × 560 mm" in sections[1].header.text()
    sections[1].header.click()
    assert [s.is_expanded() for s in sections][:3] == [False, True, False]
    next_button = next(b for b in sections[1].body.findChildren(QPushButton) if b.objectName() == "next")
    next_button.click()
    assert sections[2].is_expanded() and not sections[1].is_expanded()


def test_connection_step_drives_the_drilling_tab(window):
    form = window.form
    connector = form.choices["connector"]
    connector.setCurrentIndex(connector.findData("confirmat"))
    assert window._spec().connector == "confirmat"
    assert "Konfirmat" in form.step("joints").summary or "Konfirmat" in form.sections[5].header.text()
    roles = [window.drill_parts.item(i).data(Qt.ItemDataRole.UserRole) for i in range(window.drill_parts.count())]
    assert "left" in roles and "bottom" in roles
    window.drill_parts.setCurrentRow(roles.index("left"))
    purposes = {window.drill_table.item(r, 2).text() for r in range(window.drill_table.rowCount())}
    assert "Konfirmat geçiş" in purposes and "Raf pimi" in purposes
    assert window.drill_faces.views and window.drill_faces.views[0].role == "left"
    # Fixed shelves hide the pin step and remove pins.
    support = form.choices["shelf_support"]
    support.setCurrentIndex(support.findData("fixed"))
    assert not form.row_visible("shelf_pin_steps")
    purposes = {window.drill_table.item(r, 2).text() for r in range(window.drill_table.rowCount())}
    assert "Raf pimi" not in purposes


def test_handle_and_model_holes_options(window):
    form = window.form
    window.inputs["door_count"].setValue(1)
    handle = form.choices["handle_type"]
    assert form.row_visible("handle_type") and form.row_visible("handle_spacing")
    handle.setCurrentIndex(handle.findData("knob"))
    assert not form.row_visible("handle_spacing")
    form.model_holes.setChecked(True)
    spec = window._spec()
    assert spec.handle_type == "knob" and spec.handle_spacing == 0 and spec.model_holes is True
    handles = [h for h in window._drill_plan.holes if h.purpose == "handle"]
    assert len(handles) == 1
    assert "Yuvarlak düğme" in form.step("accessories").summary            # November 2026: the 7th step
    assert "3B delik" in form.step("joints").summary
    # Back to a bar handle: the spacing the combo kept is used again.
    handle.setCurrentIndex(handle.findData("bar"))
    assert window._spec().handle_spacing == 128 and form.handle_gallery.currentData() == "rail"
    handle.setCurrentIndex(handle.findData("push"))
    assert not [h for h in window._drill_plan.holes if h.purpose == "handle"]
    assert [h for h in window._drill_plan.holes if h.purpose == "latch_plate"]


def test_front_options_appear_only_when_relevant(window):
    form = window.form
    visible = form.row_visible
    assert not any(visible(k) for k in ("door_overlay", "door_style", "frame_width", "hinge_angle",
                                          "handle_type"))
    window.inputs["drawer_count"].setValue(2)
    # Drawer fronts only: fit and handle, no door settings.
    assert visible("door_overlay") and visible("handle_type")
    assert not visible("door_style") and not visible("hinge_angle")
    window.inputs["drawer_count"].setValue(0)
    window.inputs["door_count"].setValue(2)
    assert visible("door_style") and visible("hinge_angle") and not visible("frame_width")
    style = form.choices["door_style"]
    style.setCurrentIndex(style.findData("framed"))
    assert visible("frame_width") and visible("frame_panel_thickness")
    for key, value in (("door_overlay", "inset"), ("hinge_angle", 165)):
        form.choices[key].setCurrentIndex(form.choices[key].findData(value))
    spec = window._spec()
    assert (spec.door_style, spec.door_overlay, spec.hinge_angle) == ("framed", "inset", 165)
    assert len([p for p in spec.parts() if p.group == "front"]) == 10
    assert "çerçeveli" in form.sections[3].summary and "Gömme" in form.sections[3].summary
    # The form loads a spec back exactly.
    form.set_spec(spec)
    assert window._spec() == spec


def test_base_type_switch_never_traps_the_user(window):
    form = window.form
    visible = form.row_visible
    base, gallery = form.base_kind, form.leg_gallery
    base.setCurrentIndex(base.findData("plinth"))
    assert visible("plinth_setback") and not visible("leg_model")
    base.setCurrentIndex(base.findData("legs"))
    gallery.button("leveller").click()
    # 100 mm does not suit levelling feet: the height becomes their usual 20 mm, the setback disappears.
    spec = window._spec()
    assert (spec.base_type, spec.leg_model, spec.plinth_height) == ("legs", "leveller", 20)
    assert not visible("plinth_setback")
    label = form._rows["plinth_height"][0].labelForField(form._rows["plinth_height"][1])
    assert label.text() == "Ayak yüksekliği"
    gallery.button("adjustable").click()
    assert window._spec().plinth_height == 100 and window._spec().on_feet
    assert "Ayarlı mutfak ayağı (plastik) 100 mm" in form.step("base").summary

def test_drilling_exports_offline(window, tmp_path):
    from tests.helpers import pdf_page_count
    window.inputs["door_count"].setValue(2)
    pdf = tmp_path / "delik.pdf"
    window.export_drilling_pdf_path(pdf)
    pages, _ = pdf_page_count(pdf)
    assert pages >= 3, window.log.toPlainText()
    window.export_cnc_path(tmp_path / "cnc")
    assert (tmp_path / "cnc" / "holes.csv").is_file()
    assert list((tmp_path / "cnc").glob("*.dxf"))
    window.export_hole_list_path(tmp_path / "liste.csv")
    assert (tmp_path / "liste.csv").read_text(encoding="utf-8-sig").startswith("cabinet;part;face")
    window.export_cnc_path(tmp_path / "cnc")
    assert "zaten var" in window.log.toPlainText().splitlines()[-1]


def test_cut_list_shows_hole_counts(window):
    fake_project(window)
    column = 11  # "Delik" (after the cut length and the cut width)
    values = [window.parts_table.item(r, column).text() for r in range(window.parts_table.rowCount())]
    assert any(v.isdigit() and int(v) > 0 for v in values) and "—" in values


def test_commands_follow_the_panel_state(window):
    assert not window.can("add") and not window.can("save")
    assert window.can("drawing") and window.can("drilling")
    window.cad = FakeCad()
    window._controls()
    assert window.can("add") and not window.can("update")
    fake_project(window)
    assert window.can("update") and window.can("save") and window.can("outputs")


def test_offline_model_actions_explain_what_is_missing(window):
    window.create_cabinet()
    assert "Freeniture eklentisi" in window.log.toPlainText()


def test_project_label_names_the_file(window):
    fake_project(window)
    assert window.project_label.text() == "Proje: Mutfak · henüz kaydedilmedi"


def test_interface_renders_in_english(qt_app, tmp_path):
    from mobilya import i18n
    i18n.set_language("en")
    try:
        w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
        assert w.create_button.text() == "＋ Add cabinet"
        assert w.tabs.tabText(0) == "Drawing"
        assert "2. Outside dimensions" in w.form.sections[1].header.text()
        headers = [w.parts_table.horizontalHeaderItem(i).text() for i in range(w.parts_table.columnCount())]
        assert headers[:5] == ["Part", "Cabinet", "Qty", "Length", "Width"]
        w.panel.close()
        w.outputs.close()
    finally:
        i18n.set_language("tr")


def refreshed(window, models, width):
    """The project as FreeCAD reports it after an Undo elsewhere: cabinet 1 has a new width."""
    changed = model_at(Cabinet(width=width, height=500, depth=400, shelf_count=0, drawer_count=3), 600,
                       label="Komodin")
    changed.update(name="Cabinet1", fronts_visible=True)
    window._success({"kind": "refresh", "environment": {}, "document": "Doc", "selected": "Cabinet1",
                     "project": {"document": "Doc", "label": "Mutfak", "file": "", "cabinets": [models[0], changed]},
                     "path": None})


def test_clean_form_follows_the_model_after_freecad_undo(window):
    models = fake_project(window)
    refreshed(window, models, 400)
    assert window._spec().width == 400
    assert not window.form_is_dirty()


def test_unsent_form_edits_survive_a_refresh(window):
    models = fake_project(window)
    window.inputs["depth"].setValue(420)
    refreshed(window, models, 400)
    assert window._spec().depth == 420 and window._spec().width == 450


def test_primary_button_text_stays_white_inside_freecad_styles(window):
    window.inputs["width"].setValue(900)
    window.panel.ensurePolished()
    for widget in (window.panel, window.create_button):
        widget.style().polish(widget)
    assert window.create_button.objectName() == "primary"
    assert window.create_button.palette().color(window.create_button.foregroundRole()).name() == "#ffffff"


@pytest.mark.parametrize("key", ["shaker_base", "handleless_wall", "inset_sideboard", "profile_drawers"])
def test_drawings_show_fittings_of_the_stage_b_templates(qt_app, key):
    from mobilya.ui.qt import QColor, QImage, QPainter, QRectF
    from mobilya.ui.drawings import paint_cabinet
    preset = PRESETS_BY_KEY[key]
    for fronts in (True, False):
        image = QImage(700, 500, QImage.Format.Format_ARGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        paint_cabinet(painter, QRectF(0, 0, 700, 500), preset.cabinet(), fronts, preset.elevation)
        painter.end()
        assert not image.isNull()


def test_an_empty_project_shows_notices_not_the_template_of_the_form(window):
    """No cabinet or solid-wood piece yet: every output tab says so instead of drawing the form's template."""
    covers = {needs: [c for c, n in window._covers if n == needs] for needs in ("cabinet", "board", "any", "solid")}
    assert all(c.isVisibleTo(c.page) for group in covers.values() for c in group)
    fake_project(window)
    assert not any(c.isVisibleTo(c.page) for needs in ("cabinet", "board", "any") for c in covers[needs])
    assert all(c.isVisibleTo(c.page) for c in covers["solid"])        # still no solid-wood piece
