"""Stage E++: production leftovers, office part (pure Python and widgets).

5 free placement of label fields (the standard design still paints the stage E2 label); 6 labour calibration per
cabinet type and per material from many time sheets (factors only used when accepted).
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import csv
from dataclasses import replace
import io
import random

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services.labels import (
    ELEMENTS, LAYOUTS, LabelDesign, LabelOptions, auto_boxes, design_presets, design_warnings, snap,
)
from mobilya.services.labour import KINDS, LabourSettings, Work, cabinet_kind, kind_name
from mobilya.services.labour_calibration import (
    FIELDS_DETAIL, MIN_RECORDS, Measurement, apply, read_measurements, suggest, timesheet_rows,
)


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def english():
    from mobilya import i18n
    i18n.set_language("en")
    yield
    i18n.set_language("tr")


def _labels():
    from tests.test_stage_eplus import _labels as labels
    return labels()


def _differing(a, b) -> list[tuple[int, int]]:
    return [(x, y) for x in range(a.width()) for y in range(a.height()) if a.pixel(x, y) != b.pixel(x, y)]


# ------------------------------------------------------------------ 5 free placement of label fields
def test_the_automatic_layout_is_still_the_default_and_keeps_its_json():
    design = LabelDesign()
    assert not design.free and not design.boxes
    assert set(design.to_json()) == {"fields", "barcode", "qr", "band", "company"}       # as saved before E++
    assert LabelDesign.from_json(design.to_json()) == design


def test_free_placement_starts_where_the_automatic_layout_put_every_field(qt_app):
    from mobilya.ui.labels_pdf import label_image
    for key in ("a4_3x7", "a4_2x7", "a4_3x8", "roll_100x50", "roll_80x40"):
        layout = LAYOUTS[key]
        for company in ("", "Usta Mobilya"):
            for _, design in design_presets().values():
                auto = LabelOptions(layout, company, design=design)
                free = replace(auto, design=design.placed(layout.label, design.company and bool(company)))
                assert free.design.free and {b[0] for b in free.design.boxes} == set(ELEMENTS)
                for label in _labels()[:4]:
                    a, b = label_image(label, auto, 6.0), label_image(label, free, 6.0)
                    # the same boxes; at most a text line a sub-pixel off (rounding of the same numbers)
                    assert len(_differing(a, b)) <= 0.005 * a.width() * a.height(), (key, company)


def test_a_moved_field_changes_the_label_only_where_it_was_and_where_it_goes(qt_app):
    from mobilya.ui.labels_pdf import label_image
    layout = LAYOUTS["roll_100x50"]
    options = LabelOptions(layout)
    placed = LabelDesign().placed(layout.label, False)
    x, y, w, h = placed.box("size", layout.label)
    moved = placed.with_box("size", 50.0, 41.0, 30.0, 6.0, layout.label)
    assert moved.box("size", layout.label) == (50.0, 41.0, 30.0, 6.0)
    assert all(moved.box(k, layout.label) == placed.box(k, layout.label) for k in ELEMENTS if k != "size")
    k = 6.0
    a = label_image(_labels()[0], replace(options, design=placed), k)
    b = label_image(_labels()[0], replace(options, design=moved), k)
    changed = _differing(a, b)
    assert changed

    def inside(px, py, box):
        bx, by, bw, bh = box
        return bx * k - 2 <= px - 1 <= (bx + bw) * k + 2 and by * k - 2 <= py - 1 <= (by + bh) * k + 2
    assert all(inside(px, py, (x, y, w, h)) or inside(px, py, (50.0, 41.0, 30.0, 6.0)) for px, py in changed)


def test_boxes_stay_on_the_label_scale_with_its_size_and_survive_saving():
    size = LAYOUTS["a4_3x7"].label
    design = LabelDesign().placed(size)
    clamped = design.with_box("qr", 60.0, -5.0, 30.0, 1.0, size)
    x, y, w, h = clamped.box("qr", size)
    assert (y, h) == (0.0, 2.0) and x + w <= size[0] + 1e-9                  # inside the label, at least 2 mm
    bigger = (127.0, 76.2)                                                    # twice the size
    assert clamped.box("qr", bigger) == pytest.approx((2 * x, 2 * y, 2 * w, 2 * h))
    again = LabelDesign.from_json(clamped.to_json())
    assert again == clamped and again.free
    broken = clamped.to_json()
    broken["boxes"][0]["x"] = "left"
    assert LabelDesign.from_json(broken) == LabelDesign(clamped.fields)       # unreadable: the automatic layout
    assert snap(7.26, 1.0) == 7.0 and snap(7.26, 0.5) == 7.5 and snap(7.26, 0.0) == 7.26 and snap(3.0, 2.0) == 4.0


def test_free_designs_warn_about_codes_too_small_to_scan_and_overlaps(english):
    size = LAYOUTS["a4_3x7"].label
    label = _labels()[0]
    design = LabelDesign().placed(size)
    assert design_warnings(design, label, size) == []
    assert design_warnings(LabelDesign(), label, size) == []                 # the automatic layout: no warnings
    narrow = design.with_box("barcode", 2.0, 30.0, 18.0, 6.0, size)
    assert any("barcode is too narrow" in w for w in design_warnings(narrow, label, size))
    small = design.with_box("qr", 50.0, 2.0, 6.0, 6.0, size)
    assert any("QR code is too small" in w for w in design_warnings(small, label, size))
    on_top = design.with_box("name", *design.box("part_id", size), size)
    assert any("overlap" in w for w in design_warnings(on_top, label, size))


def test_free_labels_print_to_pdf(qt_app, tmp_path):
    from mobilya.ui.labels_pdf import write_labels_pdf
    from tests.helpers import pdf_page_count
    layout = LAYOUTS["a4_3x7"]
    design = LabelDesign().placed(layout.label).with_box("part_id", 2.0, 20.0, 40.0, 8.0, layout.label)
    path = write_labels_pdf(_labels(), tmp_path / "free.pdf", LabelOptions(layout, "Atölye", design=design))
    assert pdf_page_count(path)[0] == 1


def _mouse(widget, kind: str, point) -> None:
    """A mouse event sent straight to the widget (QTest.mouseMove sends none under PySide2/Qt5)."""
    from mobilya.ui.qt import QApplication, QEvent, QMouseEvent, QPointF, Qt
    types = {"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove,
             "release": QEvent.Type.MouseButtonRelease}
    button = Qt.MouseButton.NoButton if kind == "move" else Qt.MouseButton.LeftButton
    buttons = Qt.MouseButton.NoButton if kind == "release" else Qt.MouseButton.LeftButton
    local = QPointF(point)
    event = QMouseEvent(types[kind], local, QPointF(widget.mapToGlobal(point)), button, buttons,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


def test_the_label_editor_drags_snaps_and_takes_exact_values(qt_app, tmp_path):
    from mobilya.ui.label_design_dialog import LabelDesignDialog
    from mobilya.ui.qt import QPoint, QTest, Qt
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        panel = window.production
        dialog = LabelDesignDialog(panel.label_design, panel.label_options())
        dialog.resize(900, 720)
        dialog.show()
        size = dialog.label_size()
        assert not dialog.canvas.isVisible() and dialog.preview.isVisible()
        dialog.free_box.setChecked(True)
        qt_app.processEvents()
        assert dialog.design.free and dialog.canvas.isVisible() and not dialog.preview.isVisible()
        assert dialog.design.box("part_id", size) == pytest.approx(auto_boxes(LabelDesign(), size, False)["part_id"])
        canvas = dialog.canvas
        x, y, w, h = dialog.design.box("part_id", size)
        k = canvas.pixels_per_mm()
        ox, oy = canvas.origin()
        start = QPoint(int(ox + (x + w / 2) * k), int(oy + (y + h / 2) * k))
        _mouse(canvas, "press", start)
        assert canvas.selected == "part_id" and dialog.element.currentData() == "part_id"
        _mouse(canvas, "move", QPoint(start.x() + int(round(5.3 * k)), start.y() + int(round(9.6 * k))))
        _mouse(canvas, "release", QPoint(start.x() + int(round(5.3 * k)), start.y() + int(round(9.6 * k))))
        nx, ny, nw, nh = dialog.design.box("part_id", size)
        assert (nx, ny) == (snap(x + 5.3, 1.0), snap(y + 9.6, 1.0)) and (nw, nh) == pytest.approx((w, h), abs=0.01)
        assert dialog.box_inputs["x"].value() == pytest.approx(nx)
        # The corner sizes the box.
        corner = QPoint(int(ox + (nx + nw) * k), int(oy + (ny + nh) * k))
        _mouse(canvas, "press", corner)
        _mouse(canvas, "move", QPoint(corner.x() - int(10 * k), corner.y() + int(2 * k)))
        _mouse(canvas, "release", QPoint(corner.x() - int(10 * k), corner.y() + int(2 * k)))
        sx, sy, sw, sh = dialog.design.box("part_id", size)
        assert (sx, sy) == (nx, ny) and sw == pytest.approx(snap(nx + nw - 10, 1.0) - nx, abs=0.01)
        # Exact values for experts are kept as typed; arrow keys move one grid step.
        dialog.box_inputs["x"].setValue(3.37)
        dialog.box_inputs["x"].editingFinished.emit()
        assert dialog.design.box("part_id", size)[0] == 3.37
        QTest.keyClick(canvas, Qt.Key.Key_Right)
        assert dialog.design.box("part_id", size)[0] == pytest.approx(4.37)
        dialog.grid_choice.setCurrentIndex(dialog.grid_choice.findData(0.0))
        QTest.keyClick(canvas, Qt.Key.Key_Left)
        assert dialog.design.box("part_id", size)[0] == pytest.approx(4.27) and dialog.design.grid == 0.0
        # Back to the automatic layout and again: the boxes are kept.
        design = dialog.design
        dialog.free_box.setChecked(False)
        assert not dialog.design.free and dialog.design.boxes == design.boxes
        dialog.free_box.setChecked(True)
        assert dialog.design.box("part_id", size) == design.box("part_id", size)
        dialog.close()
        panel.set_label_design(dialog.design)
        saved = dialog.design
    finally:
        close(window)
    again = make_window(tmp_path)
    try:
        assert again.production.label_design == saved
    finally:
        close(again)


# ------------------------------------------------------------------ 6 calibration per cabinet type and material
def test_cabinets_have_a_type_for_the_time_factors():
    from mobilya.domain.presets import PRESETS_BY_KEY
    kinds = {key: cabinet_kind(PRESETS_BY_KEY[key].cabinet()) for key in PRESETS_BY_KEY}
    assert kinds["corner_base"] == "corner" and kinds["blind_corner_base"] == "corner"
    assert kinds["kitchen_drawer_base"] == "drawer" and kinds["kitchen_base"] == "base"
    assert kinds["open_bookcase"] == "tall" and kinds["wardrobe"] == "tall"          # standing, 1.5 m and higher
    assert cabinet_kind(Cabinet(door_count=0, drawer_count=0)) == "open"
    assert cabinet_kind(PRESETS_BY_KEY["kitchen_wall"].cabinet(), 1400.0) == "wall"
    assert cabinet_kind(Cabinet(unit_type="gap", door_count=0)) == "appliance"
    assert all(kind_name(k) != k for k in KINDS)


def _project():
    from mobilya.services.labour import project_work
    from mobilya.services.project import analyze
    from tests.test_stage_e4 import priced_catalog
    from tests.helpers import model_at
    specs = [(Cabinet(door_count=2), 0, 0), (Cabinet(width=450, drawer_count=3, shelf_count=0), 800, 0),
             (Cabinet(width=600, height=720, door_count=1, material="MDF Lam"), 1250, 0),
             (Cabinet(width=600, height=600, depth=320, door_count=1), 0, 1400)]
    models = [dict(model_at(spec, x, z, label=f"D{i}"), name="Cabinet" if i == 0 else f"Cabinet{i:03d}")
              for i, (spec, x, z) in enumerate(specs)]
    return project_work(analyze(models, priced_catalog(), None, "M1"))


def _filled(rows, truth) -> str:
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=FIELDS_DETAIL, delimiter=";")
    writer.writeheader()
    for row in rows:
        row = dict(row)
        row["measured_min"] = f"{float(row['estimated_min'].replace(',', '.')) * truth(row):.1f}".replace(".", ",")
        writer.writerow(row)
    return "﻿" + stream.getvalue()


def test_time_sheets_per_cabinet_carry_type_and_material(english):
    work = _project()
    rows = timesheet_rows(work, LabourSettings(), "Mutfak", detail=True)
    assert rows and set(rows[0]) == set(FIELDS_DETAIL)
    kinds = {row["item"]: row["kind"] for row in rows}
    assert kinds["M1-D2"] == "drawer" and kinds["M1-D4"] == "wall" and kinds["M1-D1"] == "base"
    assert {row["material"] for row in rows if row["item"] == "M1-D3"} == {"MDF Lam"}
    assert all(row["setup_min"] == "0.0" for row in rows)
    settings = LabourSettings(kind_factors={"drilling": {"drawer": 1.5}}, material_factors={"assembly": {"mdf lam": 2.0}},
                              factors={**LabourSettings().factors, "drilling": 1.2})
    weighted = {(row["item"], row["operation"]): row for row in timesheet_rows(work, settings, "Mutfak", detail=True)}
    assert weighted[("M1-D2", "drilling")]["factor"] == "1.8" and weighted[("M1-D3", "assembly")]["factor"] == "2"
    assert weighted[("M1-D1", "drilling")]["factor"] == "1.2"
    # A sheet per operation stays as it was before.
    assert set(timesheet_rows(work, settings, "Mutfak")[0]) == {"project", "operation", "operation_name",
                                                                 "estimated_min", "setup_min", "factor",
                                                                 "measured_min", "note"}


def test_type_and_material_factors_are_found_from_many_sheets(english):
    generator = random.Random(11)
    truth_kind = {"base": 1.0, "drawer": 1.6, "wall": 0.9}
    truth_material = {"Suntalam": 1.0, "MDF Lam": 1.35}
    measurements = []
    for job in range(30):
        for operation in ("drilling", "assembly"):
            kind, material = generator.choice(list(truth_kind)), generator.choice(list(truth_material))
            base = generator.uniform(15, 50)
            measured = base * 1.2 * truth_kind[kind] * truth_material[material] * generator.uniform(0.97, 1.03)
            measurements.append(Measurement(operation, base, 0.0, measured, f"job{job}", kind, material, f"D{job}"))
    measurements.append(Measurement("cutting", 30.0, 0.0, 36.0, "x", "corner", "Suntalam"))   # too few records
    calibration = suggest(measurements, LabourSettings())
    groups = {(g.operation, g.dimension, g.value): g for g in calibration.groups}
    assert not any(op == "cutting" for op, *_ in groups)
    for operation in ("drilling", "assembly"):
        drawer = groups[(operation, "kind", "drawer")].factor / groups[(operation, "kind", "base")].factor
        wall = groups[(operation, "kind", "wall")].factor / groups[(operation, "kind", "base")].factor
        mdf = groups[(operation, "material", "MDF Lam")].factor / groups[(operation, "material", "Suntalam")].factor
        assert drawer == pytest.approx(1.6, rel=0.06) and wall == pytest.approx(0.9, rel=0.06)
        assert mdf == pytest.approx(1.35, rel=0.06)
        assert all(g.rows >= MIN_RECORDS for g in groups.values())
    only_operations = apply(LabourSettings(), {s.operation: s.factor for s in calibration.suggestions})
    everything = apply(LabourSettings(), {s.operation: s.factor for s in calibration.suggestions}, calibration.groups)
    assert calibration.error(everything) < 5 < calibration.error(only_operations) < calibration.error(LabourSettings())
    # Nothing is used before it is accepted, and the accepted factors survive saving.
    assert not LabourSettings().kind_factors and "kind_factors" not in LabourSettings().to_json()
    assert LabourSettings.from_json(everything.to_json()) == everything
    assert LabourSettings.from_json({"kind_factors": {"drilling": {"rocket": 2.0, "drawer": 9.0, "base": "x"}},
                                     "material_factors": {"nope": {"MDF": 2.0}}}) == LabourSettings()


def test_the_quote_follows_only_accepted_type_and_material_factors():
    from mobilya.services.labour import build_quote, labour_lines
    work = _project()
    plain = LabourSettings()
    lines = labour_lines(work, plain)
    reference = {}
    for entry in work:
        reference[entry.operation] = reference.get(entry.operation, 0.0) + entry.minutes
    assert {line.operation: line.minutes for line in lines} == reference          # exactly as before E++
    drawer = LabourSettings(kind_factors={"assembly": {"drawer": 2.0}})
    items = [(unit, unit, "", 100.0) for unit in ("M1-D1", "M1-D2", "M1-D3", "M1-D4", "WT")]
    before = build_quote(items, work, plain, 500.0, "TL")
    after = build_quote(items, work, drawer, 500.0, "TL")
    changed = {a.name for a, b in zip(before.items, after.items) if abs(a.labour - b.labour) > 1e-9}
    assert after.labour > before.labour and "M1-D2" in changed
    drawer_minutes = sum(e.minutes for e in work if e.item == "M1-D2" and e.operation == "assembly")
    extra = drawer_minutes / 60 * plain.rates["assembly"]
    assert after.labour - before.labour == pytest.approx(extra)
    assert sum(item.price for item in after.items) == pytest.approx(after.net)


def test_measured_sheets_name_types_in_any_language(english):
    text = "operation;kind_name;material;estimated_min;measured_min\ndrilling;Drawer unit;MDF;10;15\n" \
           "drilling;Çekmeceli dolap;MDF;10;15\nassembly;wall;Suntalam;20;18\n"
    found, problems = read_measurements(text, "x.csv")
    assert [m.kind for m in found] == ["drawer", "", "wall"] and not problems
    from mobilya import i18n
    i18n.set_language("tr")
    found, _ = read_measurements(text, "x.csv")
    assert found[1].kind == "drawer"


def test_cost_tab_writes_sheets_per_cabinet_and_applies_type_factors(qt_app, tmp_path):
    from mobilya.ui.calibration_dialog import CalibrationDialog
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        panel = window.quote_panel
        panel.timesheet_detail.setChecked(True)
        panel.export_timesheet_path(tmp_path / "zaman.csv")
        rows = list(csv.DictReader(io.StringIO((tmp_path / "zaman.csv").read_text(encoding="utf-8-sig")),
                                   delimiter=";"))
        # Quality round (U12): the panel names the columns in the session's language (Turkish here).
        from mobilya.services.labour_calibration import sheet_headers
        keys = {name: key for key, name in sheet_headers().items()}
        assert rows and set(rows[0]) == set(keys)
        rows = [{keys[name]: value for name, value in row.items()} for row in rows]
        assert set(rows[0]) == set(FIELDS_DETAIL)
        kinds = {row["kind"] for row in rows}
        assert len(kinds) >= 2
        slow = sorted(kinds)[0]
        paths = []
        for job in range(MIN_RECORDS):         # three jobs measured: one type takes twice as long to assemble
            path = tmp_path / f"is{job}.csv"
            path.write_text(_filled(rows, lambda r: 2.0 if r["kind"] == slow and r["operation"] == "assembly"
                                    else 1.0), encoding="utf-8")
            paths.append(path)
        seen = {}

        def accept(calibration, settings):
            dialog = CalibrationDialog(calibration, settings)
            seen["dialog"] = dialog
            return dialog.result_settings()
        assert panel.calibrate(paths, accept)
        dialog = seen["dialog"]
        assert dialog.groups is not None and dialog.groups.rowCount() >= 1
        group = next(g for g in dialog.calibration.groups if g.dimension == "kind" and g.value == slow)
        tick = dialog.group_ticks[(group.operation, group.dimension, group.value)]
        assert tick.isChecked() and dialog.ticks["assembly"].isChecked()
        dialog.ticks["assembly"].setChecked(False)               # a type factor needs its operation's factor
        assert not tick.isChecked()
        tick.setChecked(True)
        assert dialog.ticks["assembly"].isChecked()
        assert panel.settings.kind_factors["assembly"][slow] > 1.0
        assert "dolap türü" in panel.factor_label.text()
        dialog.close()
    finally:
        close(window)
