"""Stage D in the panel and outputs: the furniture-type choice, the guided solid-wood form, exports."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import asdict, replace
import csv
import json

import pytest
from mobilya.ui.qt import QApplication, QImage, QPainter, QRectF, QTableWidgetItem

from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY, SOLID_PRESETS
from mobilya.settings import Settings
from mobilya.ui.app import MobilyaApp
from mobilya.ui.solid_drawings import paint_piece
from mobilya.ui.solid_pdf import SolidSheet, write_solid_drawing_pdf
from tests.helpers import model_at, pdf_page_count
from mobilya.domain.cabinet import Cabinet


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def choose(segmented, data):
    segmented.setCurrentIndex(segmented.findData(data))


def visible_choices(segmented):
    return {data for data, button in zip(segmented._data, segmented.buttons()) if not button.isHidden()}


def solid_model(spec: SolidFurniture, label: str, name: str, x: float = 0.0) -> dict:
    parts = [{"role": p.role, "label": p.name, "valid": True, "solid_count": 1} for p in spec.parts()]
    return {"name": name, "label": label, "kind": "solid_furniture", "parameters": asdict(spec), "parts": parts,
            "part_count": len(parts), "stale": False, "placement": {"x": x, "y": -1600, "z": 0, "rotation": 0}}


def test_furniture_type_switches_pages_and_keeps_the_cabinet_form(window):
    solid = window.solid
    assert solid.mode == "cabinet" and window.cabinet_page.isVisibleTo(window.panel)
    assert not solid.page.isVisibleTo(window.panel)
    window.inputs["width"].setValue(900)
    choose(solid.type_choice, "solid")
    assert solid.mode == "solid" and solid.page.isVisibleTo(window.panel)
    assert not window.cabinet_page.isVisibleTo(window.panel) and not window.fronts_checkbox.isVisibleTo(window.panel)
    assert window.tabs.currentWidget() is solid.tab
    window.cad = object()   # FreeCAD present: the cabinet commands still wait for cabinet mode
    window._controls()
    assert not window.can("add") and solid.create_button.isEnabled()
    choose(solid.type_choice, "cabinet")
    assert window.can("add")
    window.cad = None
    assert window._spec().width == 900 and window.tabs.currentWidget() is window.drawing_tab
    assert solid.type_choice.buttons()[1].text() == "Masif mobilya"


def test_each_type_starts_from_its_template_and_offers_only_its_options(window):
    form = window.solid.form
    assert form.spec() == PRESETS_BY_KEY["dining_table_4"].furniture()
    assert not form.row_visible("shelf") and not form.row_visible("seat_height")
    choose(form.choices["kind"], "coffee_table")
    spec = form.spec()
    assert spec == PRESETS_BY_KEY["coffee_table_shelf"].furniture()
    assert form.row_visible("shelf") and form.row_visible("shelf_height") and not form.row_visible("stretchers")
    assert {form.preset_selector.itemData(i) for i in range(form.preset_selector.count())} == \
        {p.key for p in SOLID_PRESETS if p.kind == "coffee_table"}
    choose(form.choices["kind"], "bench")
    assert form.spec().kind == "bench" and form.label_input.text() == ""


def test_tapered_legs_take_away_stretchers_and_the_shelf(window):
    form = window.solid.form
    choose(form.choices["kind"], "coffee_table")
    assert form.shelf_toggle.isChecked()
    choose(form.choices["leg_shape"], "tapered")
    spec = form.spec()
    assert spec.leg_shape == "tapered" and spec.shelf_height == 0 and spec.stretchers == "none"
    assert not form.row_visible("shelf") and visible_choices(form.choices["stretchers"]) == {"none"}
    choose(form.choices["leg_shape"], "square")
    assert visible_choices(form.choices["stretchers"]) == {"none", "sides", "h", "box"}
    form.shelf_toggle.setChecked(True)
    assert form.spec().stretchers == "box" and visible_choices(form.choices["leg_shape"]) == {"square", "turned"}


def test_ranges_follow_the_legs_and_buttons_need_thick_aprons(window):
    form = window.solid.form
    form.inputs["leg_size"].setValue(40)
    assert form.inputs["apron_setback"].maximum() == 40 - 22
    choose(form.choices["leg_shape"], "turned")
    assert form.inputs["foot_size"].maximum() == 33
    form.inputs["rail_thickness"].setValue(14)              # a table apron is at least 16 mm (button groove)
    assert form.inputs["rail_thickness"].value() == 16
    assert visible_choices(form.choices["top_fixing"]) == {"buttons"}
    form.inputs["rail_thickness"].setValue(17)              # a figure-8 recess needs 18 mm
    assert visible_choices(form.choices["top_fixing"]) == {"buttons"} and window.solid._spec_error == ""
    form.inputs["rail_thickness"].setValue(20)
    assert visible_choices(form.choices["top_fixing"]) == {"figure8", "buttons"}
    assert window.solid._spec_error == ""


def test_tenon_length_is_automatic_or_limited_to_what_fits(window):
    form = window.solid.form
    assert not form.row_visible("tenon_length")
    form.tenon_auto.setChecked(False)
    assert form.row_visible("tenon_length")
    assert form.inputs["tenon_length"].maximum() == form.spec().max_tenon_length() == 26
    form.inputs["tenon_length"].setValue(40)
    assert form.spec().tenon_length == 26
    choose(form.choices["joint"], "dowel")
    assert not form.row_visible("tenon_auto") and form.spec().tenon_length == 0
    assert "tenon" not in form.joint_note.text().lower()


def test_live_drawing_stock_list_checks_and_hardware(window):
    solid = window.solid
    assert solid.drawing.spec == solid.form.spec()
    assert solid.stock_table.rowCount() == 4          # legs, aprons ×2 sizes, top planks
    assert "Meşe" in solid.totals_label.text() and "board feet" not in solid.totals_label.text()
    text = solid.checks_text.toPlainText()
    assert "zıvana 8 × 70 × 26 mm" in text and "topuk 20 × 9 mm" in text and "⚠" not in text
    names = [solid.hardware_table.item(r, 0).text() for r in range(solid.hardware_table.rowCount())]
    assert any("8 tabla bağlantısı" in n for n in names)
    solid.form.inputs["width"].setValue(1100)
    choose(solid.form.choices["joint"], "dowel")
    assert "Yivli kayın kavela" in " ".join(solid.hardware_table.item(r, 0).text()
                                            for r in range(solid.hardware_table.rowCount()))


def test_invalid_values_block_adding_and_explain(window):
    solid = window.solid
    choose(solid.type_choice, "solid")
    solid.form.inputs["apron_height"].setValue(300)
    solid.form.inputs["height"].setValue(390)   # the range keeps the apron within the legs
    assert solid._spec_error == "" or "⚠" in solid.notice.text()
    assert not solid.create_button.isEnabled()   # no FreeCAD here


def test_wood_prices_are_edited_and_saved_outside_the_add_on(window, tmp_path):
    solid = window.solid
    row = next(r for r in range(solid.price_table.rowCount()) if solid.price_table.item(r, 0).text() == "Ceviz")
    solid.price_table.item(row, 3).setText("42.000,50")
    QApplication.processEvents()
    assert window.catalog.species_for("Ceviz").price == 42000.5 and window._catalog_dirty
    window.save_prices()
    saved = json.loads((tmp_path / "data" / "materials.local.json").read_text(encoding="utf-8"))
    assert next(s for s in saved["species"] if s["name"] == "Ceviz")["price"] == 42000.5
    solid.price_table.item(row, 3).setText("-5")
    QApplication.processEvents()
    assert window.catalog.species_for("Ceviz").price == 42000.5


def test_project_with_pieces_lists_them_and_selects_from_the_model(window):
    table = PRESETS_BY_KEY["dining_table_6"].furniture()
    bench = PRESETS_BY_KEY["dining_bench"].furniture()
    window.document = "Doc"
    window.project = {"document": "Doc", "label": "Ev", "file": "", "cabinets": [], "errors": [], "worktops": [],
                      "worktops_stale": False,
                      "solids": [solid_model(table, "Masa", "SolidPiece"), solid_model(bench, "Bank", "SolidPiece001",
                                                                                       2200)]}
    window._success({"kind": "open", "document": "Doc", "project": window.project, "selected": None})
    solid = window.solid
    assert solid.mode == "solid" and solid.piece_list.count() == 2
    assert window.save_button.isEnabled() is False   # no FreeCAD: model buttons stay off
    assert solid.select_piece("SolidPiece001")
    assert solid.form.spec() == bench and solid.form.label_input.text() == "Bank"
    assert not solid.form_is_dirty()
    solid.form.inputs["length"].setValue(1500)
    assert solid.form_is_dirty() and solid.revert_button.isVisibleTo(solid.page)
    assert not solid.select_piece("SolidPiece")       # unsent edits are never discarded
    solid._load_selected()
    assert not solid.form_is_dirty()
    choose(solid.scope, "project")
    assert "2" in solid.summary.text()
    assert solid.stock_table.rowCount() > 5


def test_drawing_pdf_one_landscape_page_per_piece(window, tmp_path):
    sheets = [SolidSheet(p.title, p.furniture(), window.catalog.species_for("Meşe")) for p in SOLID_PRESETS]
    target = tmp_path / "solid.pdf"
    write_solid_drawing_pdf(sheets, target, "Proje")
    pages, landscape = pdf_page_count(target)
    assert pages == len(SOLID_PRESETS) and landscape
    with pytest.raises(Exception):
        write_solid_drawing_pdf(sheets, target, "Proje")   # never overwritten


def test_chair_outer_size_in_the_title_block_report_and_list(window, tmp_path):
    from mobilya.ui.solid_pdf import drawing_notes, outer_text
    chair = PRESETS_BY_KEY["dining_chair_slats"].furniture()
    assert outer_text(chair) == "460 × 562,1 × 900"
    sheets = [SolidSheet("Sandalye", chair, window.catalog.species_for("Meşe"))]
    from mobilya.ui.report import build_document
    text = build_document(None, {"label": "S", "file": ""}, True, (sheets, "TL", 0.25)).toPlainText()
    assert "460 × 562,1 × 900" in text and "460 × 480 × 900" not in text
    window.project = {"document": "Doc", "label": "S", "file": "", "cabinets": [], "errors": [], "worktops": [],
                      "worktops_stale": False, "solids": [solid_model(chair, "Sandalye", "SolidPiece")]}
    window.solid.refresh()
    assert "460 × 562,1 × 900 mm" in window.solid.piece_list.item(0).text()
    assert drawing_notes(chair, window.catalog.species_for("Meşe"))


def test_drawing_and_stock_exports_from_the_panel(window, tmp_path):
    solid = window.solid
    solid.export_drawing_path(tmp_path / "masa.pdf")
    assert pdf_page_count(tmp_path / "masa.pdf")[0] == 1
    solid.export_stock_path(tmp_path / "kereste")
    rows = list(csv.DictReader((tmp_path / "kereste.csv").open(encoding="utf-8-sig"), delimiter=";"))
    assert len(rows) == 13 and rows[0]["rough_thickness"] == "65" and rows[0]["grain"] == "boy"
    assert "kaydedildi" in window.log.toPlainText()


def test_report_with_cabinets_and_solid_wood(window, tmp_path):
    from mobilya.services.project import analyze
    from mobilya.ui.report import build_document, write_pdf
    cabinet = model_at(Cabinet(door_count=1), label="Dolap 1")
    project = {"label": "Karma", "file": "", "cabinets": [cabinet]}
    analysis = analyze([cabinet], window.catalog)
    sheets = [SolidSheet("Masa", SolidFurniture(), window.catalog.species_for("Meşe"))]
    text = build_document(analysis, project, True, (sheets, "TL", 0.25)).toPlainText()
    assert "Dolap 1" in text and "Kereste listesi (masif ahşap)" in text and "Alınacak kereste" in text
    alone = build_document(None, {"label": "Masif", "file": ""}, True, (sheets, "TL", 0.25)).toPlainText()
    assert "Masif ahşap mobilyalar" in alone and "Kesim listesi" not in alone
    target = tmp_path / "rapor.pdf"
    write_pdf(None, {"label": "Masif", "file": ""}, target, True, (sheets, "TL", 0.25))
    assert pdf_page_count(target)[0] >= 2


def test_every_template_paints(qt_app):
    for preset in SOLID_PRESETS:
        image = QImage(800, 600, QImage.Format.Format_ARGB32)
        painter = QPainter(image)
        paint_piece(painter, QRectF(0, 0, 800, 600), preset.furniture())
        painter.end()
        assert not image.isNull()


def test_help_follows_the_field(window):
    form = window.solid.form
    form.show_help("joint")
    assert "zıvana" in form.help_label.text().lower()
    form.show_help("top_fixing")
    assert "çalışır" in form.help_label.text()


def test_chair_form_offers_only_chair_options(window):
    form = window.solid.form
    choose(form.choices["kind"], "chair")
    spec = form.spec()
    assert spec == PRESETS_BY_KEY["dining_chair_slats"].furniture()
    assert form.row_visible("seat_height") and form.row_visible("back_angle") and form.row_visible("back_leg_depth")
    assert not form.row_visible("top_fixing") and not form.row_visible("shelf")
    assert visible_choices(form.choices["joint"]) == {"mortise_tenon", "dowel"}
    assert form.sections[4].title == "Oturak ve sırt" and form.sections[3].title == "Oturak kayıtları ve alt kayıtlar"
    assert form.inputs["back_slat_thickness"].maximum() == 22 - 12
    choose(form.choices["back_style"], "rails")
    assert not form.row_visible("back_slat_width") and form.inputs["back_count"].maximum() == 4
    assert window.solid._spec_error == ""
    choose(form.choices["kind"], "table")
    assert form.sections[4].title == "Tabla" and form.row_visible("top_fixing")
