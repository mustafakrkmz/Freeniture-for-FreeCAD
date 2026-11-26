"""Stage C in the guided form: options appear only when relevant, impossible ones are not offered."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest
from mobilya.ui.qt import QApplication, QImage, QPainter, QRectF

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.settings import Settings
from mobilya.ui.app import MobilyaApp
from mobilya.ui.drawings import paint_cabinet
from tests.helpers import model_at, pdf_page_count

NEW_TEMPLATES = ("corner_base", "blind_corner_base", "open_bookcase", "wardrobe_partition")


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


def test_straight_cabinet_shows_no_corner_fields(window):
    visible = window.form.row_visible
    assert not any(visible(key) for key in ("corner_side", "corner_width", "blind_width", "corner_filler",
                                            "corner_doors", "bay_mode", "bay_widths", "shelf_mode", "bay_shelves"))
    assert visible("corner_type") and visible("partition_count") and visible("back_type")
    assert window._spec() == Cabinet()


def test_l_corner_offers_only_what_it_can_build(window):
    form = window.form
    choose(window.choices["door_overlay"], "inset")
    choose(window.choices["handle_type"], "push")
    window.inputs["door_count"].setValue(1)
    choose(window.choices["corner_type"], "l_shape")
    visible = form.row_visible
    assert visible("corner_side") and visible("corner_width") and visible("corner_doors")
    assert not visible("door_count") and not visible("partition_count") and not visible("back_type")
    assert not visible("drawer_count") and not visible("door_style") and not visible("filler_left_toggle")
    assert visible_choices(window.choices["door_overlay"]) == {"full", "half"}
    assert visible_choices(window.choices["handle_type"]) == {"bar", "knob"}
    spec = window._spec()
    assert spec.corner_type == "l_shape" and spec.door_count == 2
    assert spec.door_overlay == "full" and spec.handle_type == "bar" and spec.back_type == "surface"
    assert spec.width >= spec.depth + spec.front_thickness + 100 and window._spec_error == ""
    choose(form.corner_doors, 0)
    assert window._spec().door_count == 0 and not visible("hinge_angle")
    # Back to a straight cabinet: every choice is offered again.
    choose(window.choices["corner_type"], "none")
    assert visible_choices(window.choices["door_overlay"]) == {"full", "half", "inset"}
    assert visible("door_count") and visible("back_type")


def test_blind_corner_has_one_door_opening_away_from_the_corner(window):
    form = window.form
    window.inputs["door_count"].setValue(2)
    window.form.toggles["filler_left"].setChecked(True)
    choose(window.choices["corner_type"], "blind")
    choose(window.choices["corner_side"], "left")
    assert window.inputs["door_count"].maximum() == 1 and window.inputs["door_count"].value() == 1
    assert form.row_visible("blind_width") and form.row_visible("corner_filler")
    assert not form.row_visible("hinge_side")
    assert not form.row_visible("filler_left_toggle") and form.row_visible("filler_right_toggle")
    spec = window._spec()
    assert spec.corner_type == "blind" and spec.filler_left == 0 and spec.hinge_side == "right"
    assert window._spec_error == ""


def test_partitions_open_the_bay_rows_and_limit_doors_per_bay(window):
    form = window.form
    window.inputs["width"].setValue(1500)
    window.inputs["door_count"].setValue(3)
    window.inputs["partition_count"].setValue(2)
    assert window.inputs["door_count"].maximum() == 2 and window.inputs["door_count"].value() == 2
    assert form.row_visible("bay_mode") and not form.row_visible("bay_widths")
    assert "her bölmede" in form._rows["door_count"][0].labelForField(form._rows["door_count"][1]).text().lower()
    choose(form.bay_mode, "given")
    assert form.row_visible("bay_widths") and form.bay_widths.count() == 2
    form.bay_widths.boxes[0].setValue(400)
    form.bay_widths.boxes[1].setValue(500)
    assert "528" in form.bay_note.text()                       # 1500 − 4×18 − 900
    choose(form.shelf_mode, "different")
    assert form.row_visible("bay_shelves") and form.bay_shelves.count() == 3
    form.bay_shelves.boxes[2].setValue(5)
    spec = window._spec()
    assert spec.partition_count == 2 and spec.bay_widths == (400, 500) and spec.bay_shelves == (2, 2, 5)
    assert spec.door_count == 2 and window._spec_error == ""
    assert "3 bölme" in form.sections[2].summary
    window.inputs["partition_count"].setValue(0)
    assert not form.row_visible("bay_mode") and window._spec().bay_widths == ()
    assert window.inputs["door_count"].maximum() == 2       # every door needs a side or a partition to hinge on


def test_fillers_and_worktop_rows_follow_their_toggles_and_the_height(window):
    form = window.form
    assert not form.row_visible("filler_left") and not form.row_visible("worktop_thickness")
    form.toggles["filler_left"].setChecked(True)
    form.toggles["filler_top"].setChecked(True)
    assert form.row_visible("filler_left") and form.row_visible("filler_top")
    assert (window._spec().filler_left, window._spec().filler_top) == (50, 50)
    # The worktop takes the place of the top filler: that filler is no longer offered.
    form.toggles["worktop"].setChecked(True)
    assert form.row_visible("worktop_thickness") and not form.row_visible("filler_top_toggle")
    spec = window._spec()
    assert (spec.filler_left, spec.filler_top, spec.worktop_thickness) == (50, 0, 38)
    assert "50" in form.step("fillers").summary and "38" in form.step("fillers").summary
    # A wall cabinet hangs: no worktop is offered and none is built.
    window.position_inputs["z"].setValue(1450)
    assert not form.row_visible("worktop") and window._spec().worktop_thickness == 0
    assert not form.worktop_note.isHidden()           # explained in the (collapsed) step


@pytest.mark.parametrize("key", NEW_TEMPLATES)
def test_new_templates_fill_the_form_exactly(window, key):
    from mobilya.domain.presets import HIDDEN
    if key in HIDDEN:           # November 2026: kept out of the list (a few settings away from another); still built
        assert window.preset_selector.findData(key) < 0
        window.form.set_spec(PRESETS_BY_KEY[key].cabinet())
        assert window._spec() == PRESETS_BY_KEY[key].cabinet()
        return
    window.preset_selector.setCurrentIndex(window.preset_selector.findData(key))
    window.apply_preset()
    assert window._spec() == PRESETS_BY_KEY[key].cabinet()
    assert window._spec_error == ""
    window.form.set_spec(Cabinet())
    window.form.set_spec(PRESETS_BY_KEY[key].cabinet())
    assert window._spec() == PRESETS_BY_KEY[key].cabinet()


def test_auto_position_turns_after_a_corner(window):
    corner = model_at(PRESETS_BY_KEY["corner_base"].cabinet(), 600, label="Köşe")
    models = [model_at(Cabinet(width=600, door_count=1, height=820, plinth_height=100), 0, label="Alt"), corner]
    for i, model in enumerate(models):
        model["name"] = f"Cabinet{i}"
        model["fronts_visible"] = True
    env = {"freecad_version": ["1", "0", "2"], "documents": ["Doc"]}
    window._success({"kind": "select", "environment": env, "document": "Doc", "selected": None,
                     "project": {"document": "Doc", "label": "Mutfak", "file": "", "cabinets": models,
                                 "worktops": [], "worktops_stale": False}, "path": None})
    window._enter_create_mode()
    spec = Cabinet(width=600, door_count=1, height=820, plinth_height=100)
    placement = window._placement(spec, creating=True)
    assert placement == {"x": 600 + 900 - 560, "y": 560 - 900, "z": 0.0, "rotation": 270.0}
    window.auto_position.setChecked(False)
    assert window._placement(spec, creating=True)["rotation"] == 0


@pytest.mark.parametrize("key", NEW_TEMPLATES)
def test_drawings_of_new_units_paint_and_print(window, key, tmp_path):
    cabinet = PRESETS_BY_KEY[key].cabinet(worktop_thickness=38) if key != "open_bookcase" else \
        PRESETS_BY_KEY[key].cabinet(filler_left=40, filler_top=100)
    image = QImage(900, 400, QImage.Format.Format_ARGB32)
    image.fill(0xFFFFFFFF)
    painter = QPainter(image)
    paint_cabinet(painter, QRectF(0, 0, 900, 400), cabinet)
    painter.end()
    window.form.set_spec(cabinet)
    window._form_changed()
    assert window._spec_error == ""
    # The cabinet's sheet, then a sheet for every part (the "parts" switch of the drawing tab); one sheet without.
    assert window.drawing_parts.isChecked()
    target = tmp_path / f"{key}.pdf"
    window.export_drawing_path(target)
    pages, landscape = pdf_page_count(target)
    assert pages == 1 + len(cabinet.parts()) and landscape, window.log.toPlainText()
    window.drawing_parts.setChecked(False)
    target = tmp_path / f"{key}_cabinet.pdf"
    window.export_drawing_path(target)
    pages, landscape = pdf_page_count(target)
    assert pages == 1 and landscape, window.log.toPlainText()


def test_drilling_plan_pdf_lists_the_back_grooves(qt_app, tmp_path):
    from mobilya.services.drilling_export import DrilledCabinet
    from mobilya.ui.drilling_pdf import write_drilling_pdf
    entry = DrilledCabinet.of("Gardrop", PRESETS_BY_KEY["wardrobe_partition"].cabinet())
    assert entry.plan.grooves
    target = tmp_path / "delik.pdf"
    write_drilling_pdf([entry], target, "Proje")
    pages, landscape = pdf_page_count(target)
    assert pages > 3 and not landscape


def test_drilling_plan_pdf_starts_the_first_cabinet_on_the_first_page(qt_app, tmp_path, monkeypatch):
    """The first page held only the title and the legend: every cabinet, the first too, began a new page."""
    from mobilya.services.drilling_export import DrilledCabinet
    from mobilya.ui import drilling_pdf
    made, faces = [], []
    start = drilling_pdf._Pages.__init__
    paint = drilling_pdf.paint_face

    def init(self, *args):
        made.append(self)
        start(self, *args)

    monkeypatch.setattr(drilling_pdf._Pages, "__init__", init)
    monkeypatch.setattr(drilling_pdf, "paint_face", lambda *args: (faces.append(made[0].page), paint(*args)))
    entries = [DrilledCabinet.of("Alt 1", Cabinet(width=600, door_count=1)),
               DrilledCabinet.of("Alt 2", Cabinet(width=400, door_count=1))]
    drilling_pdf.write_drilling_pdf(entries, tmp_path / "delik.pdf", "Proje")
    assert faces[0] == 1
    per_cabinet = sum(len(entries[0].plan.face_views(role)) for role in entries[0].plan.roles())
    assert faces[per_cabinet] > faces[per_cabinet - 1]     # the second cabinet still starts on a page of its own


def test_report_of_a_kitchen_around_a_corner_with_a_worktop(qt_app, tmp_path):
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze, next_position
    from mobilya.ui.report import write_pdf
    from tests.helpers import ROOT_CATALOG
    worktop = dict(worktop_thickness=38, height=820, plinth_height=100)
    specs = [Cabinet(width=600, door_count=1, **worktop), PRESETS_BY_KEY["corner_base"].cabinet(worktop_thickness=38),
             Cabinet(width=600, drawer_count=3, shelf_count=0, **worktop)]
    models = []
    for index, spec in enumerate(specs):
        model = model_at(spec, label=f"Mutfak {index + 1}")
        model["placement"] = next_position(models, spec)
        model["name"] = f"Cabinet{index}"
        models.append(model)
    analysis = analyze(models, load_catalog(ROOT_CATALOG))
    assert sum(1 for row in analysis.rows if row.group == "worktop") == 2
    target = tmp_path / "rapor.pdf"
    write_pdf(analysis, {"label": "Mutfak", "file": "", "cabinets": models}, target)
    assert target.read_bytes().startswith(b"%PDF")
