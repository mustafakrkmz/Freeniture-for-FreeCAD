"""Stage F in the panel: hinge and runner systems in the form, the catalogues dialog, sizes in inches."""
from dataclasses import replace
import csv
import json

import pytest

from mobilya import units
from mobilya.domain import suppliers
from mobilya.domain.cabinet import Cabinet


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def millimetres():
    units.set_unit("mm")
    yield
    units.set_unit("mm")


def _window(tmp_path, prefs=None):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.kitchen_fakes import MemoryCad
    data = tmp_path / "data"
    if prefs:
        data.mkdir(parents=True, exist_ok=True)
        (data / "preferences.json").write_text(json.dumps(prefs), encoding="utf-8")
    return MobilyaApp(Settings(output_dir=tmp_path, data_dir=data), cad=MemoryCad())


@pytest.fixture
def window(qt_app, tmp_path):
    w = _window(tmp_path)
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _pick(combo, key):
    index = combo.findData(key)
    assert index >= 0, key
    combo.setCurrentIndex(index)


def test_the_form_offers_the_systems_and_builds_the_cabinet_with_them(window):
    form = window.form
    form.set_spec(Cabinet(door_count=2, drawer_count=1, drawer_height=180, drawer_position="top"))
    hinges = form.system_inputs["hinge"]
    assert hinges.itemText(0) == "Freeniture standardı (üreticisiz)" and hinges.count() == 1 + 9
    assert form.spec().hinge_system is None                        # the default is unchanged
    _pick(hinges, "blum_clip_top_blumotion_110_inserta")
    _pick(form.system_inputs["runner"], "blum_tandem_plus_blumotion_560h")
    spec = form.spec()
    assert spec.hinge_system.key == "blum_clip_top_blumotion_110_inserta"
    assert spec.runner_system.key == "blum_tandem_plus_blumotion_560h"
    assert "71B3590" in form.system_notes["hinge"].text() and "5,5" in form.system_notes["hinge"].text()
    assert "560H" in form.system_notes["runner"].text()
    window.create_cabinet()
    model = window._selected_model()
    assert Cabinet(**model["parameters"]) == spec and not window.form_is_dirty()
    names = [window.hardware_table.item(r, 0).text() for r in range(window.hardware_table.rowCount())]
    assert any("71B3590" in n for n in names) and any("560H" in n for n in names)


def test_the_angles_follow_the_chosen_hinge(window):
    form = window.form
    form.set_spec(Cabinet(door_count=1))
    angles = form.choices["hinge_angle"]
    visible = lambda: {b.text() for b in angles.buttons() if not b.isHidden()}   # noqa: E731
    assert visible() == {"95°", "110°", "165°"}
    _pick(form.system_inputs["hinge"], "blum_clip_top_blumotion_105_screw")
    assert visible() == {"105°"} and form.spec().hinge_angle == 105


def test_a_cabinet_keeps_its_copy_when_the_library_changes(window):
    form = window.form
    system = suppliers.shipped("hinge")["grass_tiomos_110_screw"]
    old = replace(system, cup_depth=11.5)                # an older copy saved in a file
    form.set_spec(Cabinet(door_count=1, hinge_system=old))
    assert form.spec().hinge_system == old                 # never updated behind the user's back
    foreign = replace(system, key="baska_own_hinge_1", brand="Başka")
    form.set_spec(Cabinet(door_count=1, hinge_system=foreign))
    combo = form.system_inputs["hinge"]
    assert "dosyadan korunan" in combo.currentText() and form.spec().hinge_system == foreign


def test_a_template_keeps_the_chosen_systems(window):
    _pick(window.form.system_inputs["hinge"], "hettich_sensys_8645i_tb45_press")
    index = window.preset_selector.findData("kitchen_base")
    window.preset_selector.setCurrentIndex(index)
    window.apply_preset()
    assert window.form.spec().hinge_system.key == "hettich_sensys_8645i_tb45_press"


def test_defaults_for_new_cabinets_come_from_the_preferences(qt_app, tmp_path):
    w = _window(tmp_path, {"hinge_system": "samet_master_110_48", "runner_system": "samet_so_class_46_soft"})
    try:
        assert w.form.system_key("hinge") == "samet_master_110_48"
        assert w.form.system_key("runner") == "samet_so_class_46_soft"
    finally:
        for widget in (w.panel, w.outputs):
            widget.deleteLater()


def test_the_catalogue_dialog_imports_exports_removes_and_sets_the_project(window, tmp_path):
    from mobilya.ui.catalogue_dialog import CatalogueDialog
    window.form.set_spec(Cabinet(door_count=2))
    window.create_cabinet()
    dialog = CatalogueDialog(window)
    assert dialog.system_table.rowCount() == 16 and dialog.unit() == "mm" and dialog.libraries() == []
    own = replace(suppliers.shipped("hinge")["samet_master_110_48"], key="usta_own_hinge_1", brand="Usta")
    changed = replace(suppliers.shipped("hinge")["grass_tiomos_110_screw"], cup_depth=12.0)
    path = tmp_path / "usta.json"
    path.write_text(json.dumps(suppliers.Library("Usta", (own, changed)).to_json()), encoding="utf-8")
    result = dialog.import_path(path, replace_existing=False)
    assert result.added == ("usta_own_hinge_1",) and result.conflicts == ("grass_tiomos_110_screw",)
    assert window.catalog.system("hinge", "grass_tiomos_110_screw").cup_depth == 12.6     # left as it was
    assert window.settings.catalog_overrides.exists() and dialog.system_table.rowCount() == 17
    assert window.form.system_inputs["hinge"].findData("usta_own_hinge_1") > 0
    written = dialog.export_path(tmp_path / "mine.json")
    assert written and {h["key"] for h in json.loads(written.read_text(encoding="utf-8"))["hinges"]} == \
        {"usta_own_hinge_1"}
    assert dialog.export_path(tmp_path / "mine.json") is None                              # never overwritten
    _pick(dialog.default_inputs["hinge"], "hettich_sensys_8645i_th52_screw")
    dialog.use_for_project()
    assert window.cad.transactions[-1] == "Change hardware"
    assert Cabinet(**window._selected_model()["parameters"]).hinge_system.key == "hettich_sensys_8645i_th52_screw"
    window.apply_catalogue_choices("mm", ["tr"], dialog.defaults())
    assert "Kastamonu Glossmax" in window.catalog.material_names()
    assert window.form.material_inputs["material"].findText("Kastamonu Glossmax") >= 0
    assert window.prefs.get("hinge_system") == "hettich_sensys_8645i_th52_screw"
    assert window.prefs.get("material_libraries") == ["tr"]
    row = next(r for r in range(dialog.system_table.rowCount())
               if dialog.system_table.item(r, 0).data(256) == "usta_own_hinge_1")      # Qt.UserRole
    dialog.system_table.selectRow(row)
    assert dialog.remove_button.isEnabled()
    dialog.deleteLater()


def test_sizes_in_inches_in_the_panel_and_the_outputs(qt_app, tmp_path):
    w = _window(tmp_path, {"unit": "in"})
    try:
        assert units.unit() == "in"
        width = w.form.inputs["width"]
        width.setValue(600)
        assert width.text() == "23 5/8″"
        width.lineEdit().setText("31 1/2")
        width.interpretText()
        assert width.value() == pytest.approx(800.1, abs=0.01)
        width.lineEdit().setText("600 mm")
        width.interpretText()
        assert width.value() == 600
        thickness = w.form.inputs["panel_thickness"]
        assert thickness.text().endswith("mm")                        # board thicknesses stay in mm
        w.form.set_spec(Cabinet(width=600, door_count=1))
        w.create_cabinet()
        cells = [w.parts_table.item(0, c).text() for c in range(w.parts_table.columnCount())]
        assert any("″" in c for c in cells) and "18" in cells
    finally:
        units.set_unit("mm")
        for widget in (w.panel, w.outputs):
            widget.deleteLater()


def test_lists_and_labels_in_inches(tmp_path):
    from mobilya.services.cutlist import export_csv, spec_rows
    from mobilya.services.labels import Label, LabelDesign
    rows = spec_rows(Cabinet(width=600, door_count=1), "K1")
    units.set_unit("in_dec")
    target = export_csv(rows, tmp_path / "cut.csv")
    with open(target, encoding="utf-8-sig") as stream:
        data = list(csv.DictReader(stream, delimiter=";"))
    side, row = data[0], rows[0]
    assert side["length_unit"] == "in" and float(side["length"]) == pytest.approx(row.length / 25.4, abs=0.001)
    assert side["thickness"] == f"{row.thickness:g}"
    label = Label("K1-D1-01", "Sol yan", "Dolap", "", (720, 560, 18), "Suntalam")
    units.set_unit("in")
    assert LabelDesign.texts(label)["size"] == "28 11/32″ × 22 1/16″ × 18 mm"
    units.set_unit("mm")
    assert LabelDesign.texts(label)["size"] == "720 × 560 × 18 mm"


def test_drawing_pdf_and_report_in_inches(qt_app, tmp_path):
    from mobilya.ui.drawing_pdf import DrawingSheet, _notes, write_drawing_pdf
    spec = Cabinet(width=600, door_count=1, worktop_thickness=38)
    units.set_unit("in")
    notes = _notes(spec)
    assert any("″" in n for n in notes) and not any("″ mm" in n for n in notes)
    write_drawing_pdf([DrawingSheet("İnç", spec, 0.0)], tmp_path / "inch.pdf")
    assert (tmp_path / "inch.pdf").stat().st_size > 10_000
