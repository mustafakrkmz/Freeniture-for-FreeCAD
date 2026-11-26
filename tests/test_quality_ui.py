"""Quality round (October 2026): regressions of the services, command-layer, interface and usability findings.

Each test names its finding (review_services_ui: M, N, P; review_usability: U). Plain pytest with Qt (the
desktop platform on Windows, offscreen elsewhere).
"""
import json
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from pathlib import Path

import pytest

from mobilya import i18n, units
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS
from mobilya.errors import FurnitureError
from mobilya.services.materials import load_catalog, save_catalog
from mobilya.services.project import analyze
from tests.helpers import ROOT_CATALOG, model_at


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("tr")


def preset(key):
    return next(p for p in PRESETS if p.key == key)


def pdf_text(path) -> str:
    qtpdf = pytest.importorskip("PySide6.QtPdf", reason="needs QtPdf to read the PDF text")
    document = qtpdf.QPdfDocument()
    document.load(str(path))
    return "\n=====\n".join(document.getAllText(page).text() for page in range(document.pageCount()))


# --- U1: the printed cut list never breaks a number over two lines ----------------------------------------------
NUMERIC_CELL = re.compile(r"[\d.,×/() ″-]+")


def report_lines(tmp_path):
    """Every text block of the laid-out report (A4 pages as printed) with its number of lines."""
    from mobilya.ui.report import a4_writer, build_document, paginate
    models = [model_at(preset("kitchen_base").cabinet(), 0, label="Mutfak alt dolabı 1"),
              model_at(preset("kitchen_drawer_base").cabinet(), 600, label="Mutfak çekmeceli alt dolap 1")]
    analysis = analyze(models, load_catalog(ROOT_CATALOG), project_code="M1")
    document = build_document(analysis, {"label": "Ayşe Hanım", "file": ""})
    writer = a4_writer(tmp_path / "layout.pdf")
    paginate(document, writer)
    document.pageCount()
    blocks, block = [], document.begin()
    while block.isValid():
        blocks.append((block.text().replace("\u00a0", " "), block.layout().lineCount()))
        block = block.next()
    del writer
    return blocks


def test_u1_report_cut_list_numbers_stay_on_one_line(qt_app, tmp_path):
    blocks = report_lines(tmp_path)
    texts = [text for text, _ in blocks]
    assert "552" in texts and "802" in texts and "551,2" in texts and "Adet" in texts   # the sides, under a top
    broken = [(text, lines) for text, lines in blocks if lines > 1 and NUMERIC_CELL.fullmatch(text)]
    assert not broken, broken
    for header in ("Adet", "Desen", "Kesim boyu", "Kesim eni", "Parça kimliği", "Bant boy/en"):
        assert dict(blocks)[header] == 1, header
    # The material heading is a header row of its table: it comes right before the column headers.
    index = texts.index("Suntalam 18 mm")
    assert texts[index + 1:index + 3] == ["Parça", "Dolap"]


def test_u1_table_cells_do_not_wrap_except_the_text_columns():
    from mobilya.ui.report import _table
    html = _table(["Part", "Qty", "Size"], [["Left side", "2", "820 × 552"]], numeric={1}, wrap={0},
                  caption="Board 18 mm")
    assert "<thead><tr><th class='cap' colspan='3'>Board 18 mm</th></tr><tr><th>Part</th>" in html
    assert "<td>Left side</td><td class='n'>2</td><td class='k'>820 × 552</td>" in html


# --- M1: a broken own catalogue is never overwritten ------------------------------------------------------------
def own_catalogue(tmp_path):
    from mobilya.settings import Settings
    settings = Settings(tmp_path / "out", tmp_path / "data")
    good = load_catalog(settings.catalog_defaults)
    good.band_prices["0.8"] = 7.5
    good.hardware_prices["hinge"] = 99.0
    save_catalog(good, settings.catalog_overrides)
    text = settings.catalog_overrides.read_text(encoding="utf-8")
    broken = text.replace('"hinge": 99.0', '"hinge": 99.0,', 1)          # one stray comma after a hand edit
    settings.catalog_overrides.write_text(broken, encoding="utf-8")
    return settings, broken


def test_m1_save_keeps_the_previous_file_as_bak(tmp_path):
    target = tmp_path / "materials.local.json"
    catalog = load_catalog(ROOT_CATALOG)
    save_catalog(catalog, target)
    first = target.read_text(encoding="utf-8")
    catalog.hardware_prices["hinge"] = 12.0
    save_catalog(catalog, target)
    assert (tmp_path / "materials.local.json.bak").read_text(encoding="utf-8") == first
    assert '"hinge": 12.0' in target.read_text(encoding="utf-8")


def test_m1_unreadable_own_file_is_never_saved_over(tmp_path):
    from mobilya.services.materials import stand_in_catalog
    settings, broken = own_catalogue(tmp_path)
    with pytest.raises(FurnitureError):
        load_catalog(settings.catalog_defaults, settings.catalog_overrides)
    stand_in = stand_in_catalog(settings.catalog_defaults, settings.catalog_overrides, [], "bozuk")
    assert stand_in.sheets, "the shipped boards are still there"
    stand_in.hardware_prices["x"] = 1.0
    with pytest.raises(FurnitureError, match="okunamıyor"):
        save_catalog(stand_in, settings.catalog_overrides)
    # A catalogue that was read before the file broke is not written over the user's newer hand edit either.
    with pytest.raises(FurnitureError, match="okunamıyor"):
        save_catalog(load_catalog(settings.catalog_defaults), settings.catalog_overrides)
    assert settings.catalog_overrides.read_text(encoding="utf-8") == broken
    assert "override_error" not in json.dumps(stand_in.to_json())


def test_m1_api_hardware_import_refuses_and_keeps_the_file(tmp_path):
    from mobilya import api
    from tests.api_fakes import ApiCad
    from tests.test_api import library_file
    settings, broken = own_catalogue(tmp_path)
    session = api.Session(ApiCad(), None, settings)
    result = session.run("hardware_import", {"path": str(library_file(tmp_path))})
    assert not result["ok"] and "okunamıyor" in str(result["error"])
    assert settings.catalog_overrides.read_text(encoding="utf-8") == broken


def test_m1_panel_save_prices_refuses_and_says_why(qt_app, tmp_path):
    from mobilya.ui import fields
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    settings, broken = own_catalogue(tmp_path)
    told = []
    original = fields.tell
    fields.tell = lambda parent, title, text: told.append(text)
    try:
        panel = MobilyaApp(settings, cad=ApiCad())
        assert "okunamıyor" in panel.log.toPlainText()
        panel.catalog.band_prices["2"] = 12.0
        panel.save_prices()
        assert settings.catalog_overrides.read_text(encoding="utf-8") == broken
        assert "okunamıyor" in panel.log.toPlainText().splitlines()[-1]
        panel._catalog_dirty = False
    finally:
        fields.tell = original


# --- U5: one decimal sign on Turkish screens and printouts ---------------------------------------------------------
def test_u5_numbers_follow_the_language(english):
    assert i18n.number(551.2) == "551.2" and i18n.money(1500) == "1,500.00" and units.size(551.2) == "551.2"
    i18n.set_language("tr")
    assert i18n.number(551.2) == "551,2" and i18n.money(1500) == "1.500,00" and units.size(551.2) == "551,2"
    assert i18n.number(1234567.891, ",.2f") == "1.234.567,89"
    assert units.size(600) == "600"


def test_u5_tr_writes_placeholder_numbers_with_the_decimal_comma():
    assert i18n.tr("{area} m²", area=f"{12.55:.2f}") == "12,55 m²"
    assert i18n.tr("{value} mm", value=920.8) == "920,8 mm"
    assert i18n.tr("{value:.1f} mm", value=216.0) == "216,0 mm"
    assert i18n.tr("{a}", a="820 × 551.2") == "820 × 551,2"
    # The user's own text, dates, versions, file names and amounts already written are left alone.
    for text in ("Dolap 1.2", "17.10.2026", "teklif v1.2", "C:/iş 1.5/a.pdf", "1.500,00", "609.1500 vida"):
        assert i18n.tr("{a}", a=text) == text


def test_u5_tr_keeps_the_point_in_english(english):
    assert i18n.tr("{area} m²", area="12.55") == "12.55 m²"
    assert i18n.tr("{value} mm", value=920.8) == "920.8 mm"


def test_u5_turkish_catalogue_has_no_decimal_point():
    catalog = json.loads((Path(i18n.__file__).parent / "translations/tr.json").read_text(encoding="utf-8"))
    point = re.compile(r"(?<![\w.,])\d+\.\d+(?![.,]?\d)")
    found = {key: value for key, value in catalog.items() if point.search(value.replace("609.1500", "")
                                                                         .replace("609.1700", "")
                                                                         .replace("FreeCAD 1.1", ""))}  # a version
    assert not found, found


def test_u5_a_list_of_decimals_is_separated_by_semicolons():
    assert i18n.tr("{a} mm", a="100, 634.7, 1169.3, 1704") == "100; 634,7; 1169,3; 1704 mm"
    assert i18n.tr("{a}", a="100, 200") == "100, 200" and i18n.tr("{a}", a="1.500,00") == "1.500,00"


# --- U2: the Holes tab names the joints in Turkish --------------------------------------------------------------------
def test_u2_holes_summary_names_the_joint_in_the_language(window):
    from tests.test_gui import fake_project
    fake_project(window)
    text = window.drill_summary.text()
    assert "Minifix + kavela" in text and "dowel" not in text, text


# --- U4: a corner unit keeps its corner when the wall is measured longer --------------------------------------------
def l_kitchen():
    from tests.test_stage_k import model
    from mobilya.services.kitchen import kitchen_template
    room, units = kitchen_template("l_30_23")
    models = [model(Cabinet(**u["spec"]), u["placement"], f"Cabinet{i:03d}" if i else "Cabinet", u["label"])
              for i, u in enumerate(units)]
    return room, models


def test_u4_a_longer_wall_keeps_the_corner_unit_in_its_corner_and_opens_the_gap_at_the_wall():
    from dataclasses import replace
    from mobilya.domain.kitchen import attachment
    from mobilya.services.kitchen import findings, room_moves
    room, models = l_kitchen()
    longer = replace(room, walls=(replace(room.walls[0], length=3040), room.walls[1]))
    moved = {m["name"]: m["placement"] for m in room_moves(room, longer, models)}
    after = [dict(m, placement=moved.get(m["name"], m["placement"])) for m in models]
    corner = next(m for m in after if m["parameters"]["corner_type"] == "l_shape")
    assert attachment(longer, corner).end == pytest.approx(3040)
    (finding,) = findings(longer, after)
    assert finding.code == "fit_filler" and "Buzdolabı" in finding.message and "40 mm" in finding.message
    # Nothing is moved when the run does not reach the corner (an unchanged behaviour of stage K).
    shorter = replace(room, walls=(replace(room.walls[0], length=2950), room.walls[1]))
    names = {m["name"] for m in room_moves(room, shorter, models)}
    assert corner["name"] in names and "Cabinet" not in names     # the fridge stays: the run cannot leave the wall


def test_u4_never_suggests_a_cabinet_narrower_than_the_narrowest():
    from dataclasses import replace
    from mobilya.domain.kitchen import MIN_CABINET_WIDTH
    from mobilya.services.kitchen import findings
    from mobilya.domain.kitchen import attachment, place_on_wall
    room, models = l_kitchen()
    longer = replace(room, walls=(replace(room.walls[0], length=3040), room.walls[1]))
    # The state the old room update left: every unit at its old offset, the corner unit 40 mm out of its corner.
    old = []
    for m in models:
        found = attachment(room, m, Cabinet(**m["parameters"]))
        z = m["placement"]["z"]
        old.append(dict(m, placement=place_on_wall(longer, Cabinet(**m["parameters"]), found.wall, found.offset, z)))
    messages = [f.message for f in findings(longer, old)]
    assert messages and not any("40 mm bir dolap" in m for m in messages), messages
    assert any("dolgu alabilen" in m for m in messages) and MIN_CABINET_WIDTH == 150


# --- M2: the documented check-only batch checks every step, building on a throw-away copy -----------------------------
ORDER_42 = {"format": "mobilya-batch", "steps": [
    {"command": "project_new", "args": {"label": "Order 42", "code": "S42"}},
    {"command": "cabinet_create", "args": {"preset": "kitchen_base", "spec": {"width": 450}}, "repeat": 3},
    {"command": "cabinet_create", "args": {"preset": "kitchen_drawer_base"}},
    {"command": "checks_run"},
    {"command": "export_cutlist_csv", "args": {"path": "order42_cut_list.csv"}},
    {"command": "project_save", "args": {"path": "order42.FCStd"}}]}


def test_m2_check_only_batch_builds_on_a_throw_away_copy(tmp_path):
    from mobilya import api
    from mobilya.api.runner import run_batch
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    report = run_batch(ORDER_42, session, dry_run=True)
    assert report["ok"], report
    steps = [r for r in report["results"] if r["command"] == "cabinet_create"]
    assert len(steps) == 4 and all(r["ok"] for r in steps)
    # The second and third kitchen_base stand beside the first (the steps build on each other).
    xs = [r["result"]["placement"]["x"] for r in steps]
    assert xs == sorted(xs) and len(set(xs)) == 4, xs
    assert report["results"][0]["result"]["would"] == "create a new project"
    assert all(r["dry_run"] for r in report["results"] if r["command"] != "checks_run")
    # Nothing is left: no document, no file, the session still has no project.
    assert cad.documents == {} and cad.scratch == [] and session.document is None
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())


def test_m2_check_only_batch_never_touches_the_open_project(tmp_path):
    from mobilya import api
    from mobilya.api.runner import run_batch
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Mutfak"})
    session.execute("cabinet_create", {"preset": "kitchen_base"})
    before = json.dumps(cad.documents, sort_keys=True, default=str)
    steps = [{"command": "cabinet_create", "args": {"preset": "kitchen_wall"}, "repeat": 2},
             {"command": "export_cutlist_csv", "args": {"path": "kesim.csv"}}]
    report = run_batch(steps, session, dry_run=True)
    assert report["ok"] and [r["result"]["placement"]["x"] for r in report["results"][:2]] == [0.0, 600.0]
    assert json.dumps(cad.documents, sort_keys=True, default=str) == before
    assert report["document"] == session.document and not (tmp_path / "out" / "kesim.csv").exists()


def test_m2_without_freecad_the_document_steps_are_reported_not_refused():
    from mobilya.api.runner import run_batch
    from mobilya.api.session import Session
    report = run_batch(ORDER_42, Session(), dry_run=True)
    assert report["ok"] and report["results"][0]["result"]["would"] == "create a new project"
    assert report["not_checked"] == 3 and all(r.get("skipped") for r in report["results"][-3:])


# --- N1 / N2: the form and the documents FreeCAD shows ------------------------------------------------------------
@pytest.fixture
def panel(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    cad = ApiCad()
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=cad)
    yield w, cad
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def test_n1_a_new_project_starts_from_the_fresh_form_on_the_floor(panel):
    window, cad = panel
    fresh = window._spec()
    other = cad.new_project("other")
    cad.create_cabinet(other, preset("kitchen_wall").cabinet(), "Üst", {"x": 0, "y": 0, "z": 1450, "rotation": 0})
    window.follow_document(other)                 # another document with a wall cabinet became active
    assert window._spec().depth == 320 and window.position_inputs["z"].value() == 1450
    del cad.documents[other]
    window.follow_document(None)
    assert window._spec() == fresh and window.position_inputs["z"].value() == 0
    window.follow_document(cad.new_project("again"))
    window.new_project()
    assert window._spec() == fresh and window.position_inputs["z"].value() == 0
    window.create_cabinet()
    model = window._selected_model()
    assert model["placement"]["z"] == 0 and model["parameters"]["depth"] == Cabinet().depth


def test_n2_switching_documents_keeps_unapplied_edits_with_their_project(panel, monkeypatch):
    window, cad = panel
    window.new_project()
    window.create_cabinet()
    first = window.document
    window.inputs["width"].setValue(950)
    monkeypatch.setattr(window, "ask_unapplied", lambda *a: pytest.fail("no question from a document switch"))
    other = cad.new_project("B")
    window.follow_document(other)                 # FreeCAD (or a lesson, a script) shows another project
    assert window.document == other and "saklandı" in window.log.toPlainText()
    window.follow_document(first)                 # ... and comes back: the edits are there again
    assert window.document == first and window.inputs["width"].value() == 950 and window.form_is_dirty()


# --- N3: the "made differently" mark stays on the cabinet that is ---------------------------------------------------
def test_n3_the_mark_does_not_spread_to_a_cabinet_with_the_same_name():
    from mobilya.services import overrides as ov
    from mobilya.services.cutlist import exception_marks, from_project, is_marked, unit_ids
    tall = Cabinet(width=600, height=2000, depth=560, shelf_count=4, door_count=0)
    changed = ov.change(tall, [("shelf_02", "rows", 1)])
    models = [model_at(changed, 0, label="Alt 1"), model_at(tall, 600, label="Alt 1")]
    models[1]["name"] = "Alt 1 (2)"
    rows = from_project(models, (), "T1")
    marks = exception_marks(models, rows, unit_ids(models, "T1"))
    marked = [(r.part_id, r.role) for r in rows if is_marked(r, marks)]
    assert marked == [("T1-D1-102", "shelf_02")], marked
    # Without unit IDs a shared name marks nothing rather than the wrong cabinet; a unique name still works.
    assert not any(is_marked(r, exception_marks(models, rows)) for r in rows)
    models[1]["label"] = "Alt 2"
    assert [r.role for r in rows[:len(list(changed.parts()))] if is_marked(r, exception_marks(models, rows))] \
        == ["shelf_02"]


# --- N4: a failed write leaves the old file under its name ------------------------------------------------------------
def test_n4_a_failed_folder_export_puts_the_old_folder_back(tmp_path):
    from mobilya.api import files
    target = tmp_path / "cnc"
    target.mkdir()
    (target / "old.dxf").write_text("old", encoding="utf-8")

    def writer(path):
        path.mkdir()
        (path / "half.dxf").write_text("half", encoding="utf-8")
        raise RuntimeError("sheet PDF failed")
    with pytest.raises(RuntimeError):
        files.write(target, True, writer)
    assert sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*")) == ["cnc", "cnc/old.dxf"]


def test_n4_a_failed_save_over_an_existing_project_puts_it_back(panel, monkeypatch, tmp_path):
    from mobilya.ui import fields
    from mobilya.ui.qt import QApplication
    window, cad = panel
    window.new_project()
    window.create_cabinet()
    old = tmp_path / "mutfak.FCStd"
    old.write_text("yesterday's project", encoding="utf-8")
    monkeypatch.setattr(fields, "ask", lambda *a, **k: True)          # the user answers "Replace"

    def failing(document, path):
        raise FurnitureError("disk full")
    monkeypatch.setattr(cad, "save_document", failing)
    assert window.make_room(old)
    window.save_path(old)
    QApplication.processEvents()
    assert old.read_text(encoding="utf-8") == "yesterday's project"
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".bak")]
    assert "eski dosya" in window.log.toPlainText()


def test_n4_a_replaced_file_that_was_written_keeps_its_backup(panel, monkeypatch, tmp_path):
    from mobilya.ui import fields
    from mobilya.ui.qt import QApplication
    window, _ = panel
    target = tmp_path / "kesim.csv"
    target.write_text("old", encoding="utf-8")
    monkeypatch.setattr(fields, "ask", lambda *a, **k: True)
    assert window.make_room(target)
    target.write_text("new", encoding="utf-8")
    QApplication.processEvents()
    assert target.read_text(encoding="utf-8") == "new"
    assert (tmp_path / "kesim.csv.bak").read_text(encoding="utf-8") == "old"


# --- N5: every field has a label and a unit in the catalogue --------------------------------------------------------
def test_n5_every_domain_field_is_described_in_the_schema_tables():
    from dataclasses import fields as dataclass_fields
    from mobilya.api import schemas
    from mobilya.domain.solid.model import SolidFurniture
    assert not [f.name for f in dataclass_fields(Cabinet) if f.name not in schemas.CABINET_FIELDS]
    assert not [f.name for f in dataclass_fields(SolidFurniture) if f.name not in schemas.SOLID_FIELDS]
    spec = schemas.cabinet_spec_schema()["properties"]
    assert spec["duct_diameter"]["x-unit"] == "mm" and spec["end_panel_left"]["description"] != "end_panel_left"


def test_n5_the_turkish_catalogue_has_no_english_schema_texts():
    from mobilya.api.registry import catalogue
    from mobilya.translations.keys import literal_keys
    keys = literal_keys()
    assert "Cabinet parameters; the fields given override the template or the current values." in keys
    data = catalogue(("tr", "en"))
    turkish = json.dumps([{k: v for k, v in c.items() if k != "translations"} for c in data["commands"]],
                         ensure_ascii=False)
    assert "the fields given override the template" not in turkish and "verilen alanlar" in turkish


# --- N6: NaN and huge numbers are refused by the check and the dry run --------------------------------------------
def test_n6_non_finite_and_huge_elevations_are_refused_like_the_real_run(tmp_path):
    from mobilya import api
    from mobilya.services import json_schema
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Mutfak"})
    for value in (float("nan"), float("inf"), 1e300):
        for key in ("elevation", "offset"):
            result = session.run("cabinet_create", {"preset": "kitchen_base", key: value}, dry_run=True)
            assert not result["ok"] and result["code"] in ("refused", "invalid_arguments"), (key, value, result)
    assert json_schema.errors(float("nan"), {"type": "number"})


def test_n6_the_stdio_adapter_never_writes_nan(tmp_path):
    import io
    from mobilya.api.stdio import Permissions, serve
    out = io.StringIO()
    serve(None, Permissions(), io.StringIO('{"command": "templates_list", "args": {"kind": NaN}}\n'), out)
    answer = json.loads(out.getvalue())
    assert answer["ok"] is False and "NaN" not in out.getvalue()


# --- P1: the batch report and the catalogue never overwrite a file -------------------------------------------------
def test_p1_report_and_catalogue_keep_an_existing_file(tmp_path):
    from mobilya.api.runner import write_catalogue, write_new
    notes = tmp_path / "notes.json"
    notes.write_text("my notes", encoding="utf-8")
    write_catalogue(notes)
    assert (tmp_path / "notes.json.bak").read_text(encoding="utf-8") == "my notes"
    assert notes.read_text(encoding="utf-8").startswith("{")
    assert write_new(tmp_path / "report.json", "{}") is None


# --- P2: a cabinet named like a formula stays text in a spreadsheet -----------------------------------------------
def test_p2_csv_cells_cannot_start_a_formula(tmp_path):
    from mobilya.services.cutlist import export_csv, formula_safe, from_model
    assert formula_safe('=HYPERLINK("http://x";"Alt")') == '\'=HYPERLINK("http://x";"Alt")'
    assert formula_safe("-12,5") == "-12,5" and formula_safe(12) == 12 and formula_safe("Alt 1") == "Alt 1"
    rows = from_model(model_at(Cabinet(), 0, label='=HYPERLINK("http://x";"Alt")'), "M1-D1")
    for profile in ("generic", "excel"):
        target = tmp_path / f"{profile}.csv"
        export_csv(rows, target, profile)
        assert ";\"=HYPERLINK" not in target.read_text(encoding="utf-8-sig") and "'=HYPERLINK" in \
            target.read_text(encoding="utf-8-sig")
    target = tmp_path / "optimizer.csv"
    export_csv(rows, target, "optimizer")
    assert "'=" not in target.read_text(encoding="utf-8")       # read by programs: left as it is


# --- P3: Turkish refusals name types and settings in Turkish ----------------------------------------------------------
def test_p3_refusals_translate_types_and_name_the_setting():
    from mobilya.api.session import Session
    from mobilya.services import overrides as ov
    result = Session().run("templates_list", {"kind": 3})
    assert "beklenen metin" in result["error"] and "string" not in result["error"]
    with pytest.raises(ValueError, match=r"Raf 2: .*Kulp \(handle\)"):
        ov.change(Cabinet(shelf_count=2, door_count=0), [("shelf_02", "handle", "bar")])


# --- P4: the catalogue request takes only the languages it has ---------------------------------------------------------
def test_p4_catalogue_language_is_checked():
    from mobilya.api.session import Session
    from mobilya.api.stdio import Permissions, handle
    for code in ("de", 5, None):
        answer = handle({"command": "catalogue", "language": code}, Session(), Permissions())
        assert answer["ok"] and answer["result"]["languages"] == ["en", "tr"]


# --- P5: a dotted name keeps its name ----------------------------------------------------------------------------------
def test_p5_a_dotted_name_gets_the_suffix_added(tmp_path):
    from mobilya.api import files
    from mobilya.api.session import Session
    from mobilya.settings import Settings
    session = Session(None, None, Settings(tmp_path, tmp_path / "data"))
    assert files.resolve(session, "teklif v1.2", (".pdf",)).name == "teklif v1.2.pdf"
    assert files.resolve(session, "Mutfak.2024", (".csv",)).name == "Mutfak.2024.csv"
    assert files.resolve(session, "kesim.txt", (".csv",)).name == "kesim.csv"
    assert files.resolve(session, "kesim.CSV", (".csv",)).name == "kesim.CSV"


# --- U6: refusals say what to do -----------------------------------------------------------------------------------
def test_u6_refusals_name_the_way_out():
    advice = {"There is no room for the chosen number of shelves at this height.": "raf sayısını azaltın",
              "The plinth is too high for the height of the cabinet.": "bazayı alçaltın",
              "The carcass is too narrow for a drawer box.": "dolabı genişletin",
              "The chosen drawer slide does not fit the inside depth of the carcass.": "'otomatik'",
              "The cabinet is too shallow for a back in a groove.": "yüzeye vidalı",
              "{name}: a positive, finite value in mm is required.": "0'dan büyük"}
    for key, words in advice.items():
        assert words in i18n.tr(key), key
    with pytest.raises(ValueError, match="raf sayısını azaltın"):
        Cabinet(height=120, depth=300, shelf_count=20, plinth_height=0)


# --- U7: "inç" is read, and an unreadable size says so ----------------------------------------------------------------
def test_u7_turkish_inch_words_are_read():
    for text in ("19 3/4 inç", "19 3/4 inc", "19 3/4 in", '19 3/4"'):
        assert units.parse(text) == pytest.approx(501.65)
    assert units.parse("2 ft 3 inç") == pytest.approx(685.8)


def test_u7_an_unreadable_size_is_said_not_dropped(window):
    box = window.inputs["width"]
    before = box.value()
    box.lineEdit().setText("19 3/4 xyz")
    box.interpretText()
    assert box.value() == before and box.last_unreadable == "19 3/4 xyz"
    box.lineEdit().setText("19 3/4 inç")
    box.interpretText()
    assert box.value() == pytest.approx(501.6, abs=0.1)


# --- U9: the outputs' choices show their longest text ------------------------------------------------------------------
def test_u9_scope_and_format_choices_are_not_cut(window):
    for combo in (window.drill_scope, window.drawing_scope, window.cut_scope, window.csv_profile):
        longest = max(combo.fontMetrics().horizontalAdvance(combo.itemText(i)) for i in range(combo.count()))
        assert combo.sizeHint().width() >= longest, combo.itemText(0)


# --- U10: the room plan dimensions every unit along its wall ---------------------------------------------------------
def test_u10_the_plan_has_a_dimension_chain_per_wall(qt_app, monkeypatch):
    from mobilya.ui import room_drawings
    from mobilya.ui.qt import QColor, QImage, QPainter, QRectF
    room, models = l_kitchen()
    texts = []
    original = room_drawings._dimension
    monkeypatch.setattr(room_drawings, "_dimension", lambda painter, a, b, text, offset: (texts.append(text),
                                                                                         original(painter, a, b, text,
                                                                                                  offset)))
    image = QImage(1200, 900, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    room_drawings.paint_room_plan(painter, QRectF(0, 0, 1200, 900), room, models)
    painter.end()
    # Wall 1: the fridge 600, base 600, oven 600, base 300, the L corner unit 900; wall 2 starts after the corner.
    assert texts.count("3000") == 1 and texts.count("2300") == 1               # the walls' totals as before
    assert texts.count("600") >= 3 and "300" in texts and "900" in texts and "800" in texts


# --- U11 / U13: one word for a solid-wood piece; no board feet in Turkish ---------------------------------------------
def test_u11_a_solid_wood_piece_is_masif_mobilya():
    assert i18n.tr("Selected solid-wood piece") == "Seçili masif mobilya"
    assert i18n.tr("Solid-wood furniture · {count} pieces in the project", count=2) == "Masif mobilya · projede 2 adet"
    assert "masif mobilya" in i18n.tr("Add a cabinet or a solid-wood piece to get a quote.")


def test_u13_board_feet_are_left_out_in_turkish(qt_app):
    from mobilya.domain.solid.presets import PRESETS_BY_KEY
    from mobilya.ui.solid_pdf import SolidSheet
    from mobilya.ui.report import build_document
    catalog = load_catalog(ROOT_CATALOG)
    chair = PRESETS_BY_KEY["dining_chair_slats"].furniture()
    sheets = [SolidSheet("Sandalye", chair, catalog.species_for("Meşe"))]
    text = build_document(None, {"label": "S", "file": ""}, True, (sheets, "TL", 0.25)).toPlainText()
    assert "Board feet" not in text and "board feet" not in text
    assert i18n.tr("Banding and grain drawing") == "Bant ve desen çizimi"


# --- U12: the time sheet speaks the master's language and reads both -------------------------------------------------
def test_u12_time_sheet_headers_follow_the_language_and_both_are_read(tmp_path):
    from mobilya.services.labour_calibration import read_measurements, sheet_headers
    assert sheet_headers()["measured_min"] == "ölçülen_dk"
    turkish = "proje;işlem;işlem_adı;tahmini_dk;hazırlık_dk;katsayı;ölçülen_dk;not\nM1;cutting;Ebatlama;48,7;10;1;70;\n"
    english = "project;operation;operation_name;estimated_min;setup_min;factor;measured_min;note\n" \
              "M1;cutting;Cutting;48.7;10;1;70;\n"
    for text in (turkish, english):
        found, problems = read_measurements(text, "zaman.csv")
        assert not problems and len(found) == 1 and found[0].measured == 70 and found[0].base == pytest.approx(48.7)


def test_n1_a_form_prepared_for_the_new_project_stays(panel):
    window, _ = panel
    window.inputs["width"].setValue(950)                # typed before pressing "New project"
    window.new_project()
    assert window._spec().width == 950
