"""Review round 2: services-layer fixes (band side of mirrored corners, router trim, optimiser CSV,
solid-wood hardware in the quote, material spellings, edge tool loads, translated validator
problems, PDF publishing on file systems without hard links)."""
import csv
from dataclasses import replace
import errno
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from mobilya import i18n
from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from tests.helpers import ROOT_CATALOG, model_at


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("tr")


@pytest.fixture
def qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- 1. the band is on the visible edge
def _cabinets():
    """Every preset, corner presets on both sides, and the reviewer's left-hand L corner."""
    from mobilya.domain.presets import PRESETS
    found = []
    for preset in PRESETS:
        found.append((preset.key, preset.cabinet(), preset.elevation))
        if preset.spec.get("corner_type"):
            other = "left" if preset.spec.get("corner_side", "right") == "right" else "right"
            found.append((f"{preset.key}/{other}", preset.cabinet(corner_side=other), preset.elevation))
    for side in ("right", "left"):
        found.append((f"l_corner/{side}", Cabinet(corner_type="l_shape", corner_side=side, width=1000,
                                                  corner_width=1000, door_count=2, plinth_height=100), 0.0))
        found.append((f"l_corner_cleats/{side}", Cabinet(corner_type="l_shape", corner_side=side, door_count=2,
                                                         corner_cleats=True), 0.0))
    return found


def _banded_physical(part, view) -> set[tuple[str, str]]:
    """(axis, "min"/"max") of every edge ``banded_sides`` bands, in cabinet coordinates."""
    from mobilya.services.machining import banded_sides
    left, bottom, right, top = banded_sides(part, view)
    found = set()
    if left:
        found.add((view.u_axis, "max" if view.flip_u else "min"))
    if right:
        found.add((view.u_axis, "min" if view.flip_u else "max"))
    if bottom:
        found.add((view.v_axis, "min"))
    if top:
        found.add((view.v_axis, "max"))
    return found


def _visible_end(part, parts, axis: str) -> str:
    """The end of ``axis`` facing the room: the top for Z, else the end away from the back panels."""
    if axis == "Z":
        return "max"
    index = "XYZ".index(axis)
    backs = [p for p in parts if p.group == "back" and p.thickness_axis == axis]
    if not backs:
        assert axis == "Y"
        return "min"                      # no back: the front is at Y = 0
    low, high = part.position[index], part.position[index] + part.size[index]
    centres = [b.position[index] + b.size[index] / 2 for b in backs]
    to_low, to_high = min(abs(low - c) for c in centres), min(abs(high - c) for c in centres)
    return "min" if to_low > to_high else "max"


@pytest.mark.parametrize("name, cabinet, elevation", _cabinets(), ids=[c[0] for c in _cabinets()])
def test_a_single_band_is_always_on_the_visible_edge(name, cabinet, elevation):
    from mobilya.domain.drilling import drilling_plan
    parts = cabinet.parts()
    by_role = {p.role: p for p in parts}
    plan = drilling_plan(cabinet, elevation)
    checked = 0
    for role in plan.roles():
        part = by_role[role]
        in_plane = [a for a in "XYZ" if a != part.thickness_axis]
        for view in plan.face_views(role):
            if view.face[0] != part.thickness_axis:
                continue
            banded = _banded_physical(part, view)
            for axis, count in part.band_edges:
                if count != 1 or axis not in in_plane:
                    continue
                other = next(a for a in in_plane if a != axis)
                want = _visible_end(part, parts, other)
                lost = "max" if want == "min" else "min"
                assert (other, want) in banded and (other, lost) not in banded, \
                    (name, role, view.face, part.band_edges, banded)
                checked += 1
    assert checked or not any(count == 1 for p in parts for _, count in p.band_edges)   # an open coffee table


def test_mirrored_l_corner_bands_the_open_edge_of_arm_b():
    from mobilya.domain.drilling import drilling_plan
    from mobilya.services.machining import banded_sides
    sides = {}
    for side in ("right", "left"):
        cabinet = Cabinet(corner_type="l_shape", corner_side=side, width=1000, corner_width=1000, door_count=2)
        parts = {p.role: p for p in cabinet.parts()}
        plan = drilling_plan(cabinet, 0.0)
        for role in ("bottom_b", "top_b", "corner_end"):
            view = next(v for v in plan.face_views(role) if v.face[0] == parts[role].thickness_axis)
            sides[side, role] = banded_sides(parts[role], view)
    # Seen from outside, the mirrored part is the right-hand one turned over: left and right swap.
    for role in ("bottom_b", "top_b", "corner_end"):
        left, bottom, right, top = sides["right", role]
        assert sides["left", role] == (right, bottom, left, top), role


def test_right_hand_and_plain_parts_keep_their_band():
    for cabinet in (Cabinet(), Cabinet(corner_type="l_shape", corner_side="right", door_count=2),
                    Cabinet(corner_type="blind", corner_side="left", width=1000, door_count=1)):
        assert {p.band_x_end for p in cabinet.parts()} == {"min"}


# ---------------------------------------------------------------- 2. router trim keeps the tool on the sheet
def _router_profile(diameter: float):
    from mobilya.services.machining import DEFAULT_PROFILE, DEFAULT_TOOLS, Tool
    if diameter == 6.0:
        return DEFAULT_PROFILE
    return replace(DEFAULT_PROFILE, tools=DEFAULT_TOOLS + (Tool(9, "endmill", diameter, 18000, 6000.0, 1000.0,
                                                                   9.0),)).check()


@pytest.fixture(scope="module")
def door_cabinet():
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    model = model_at(Cabinet(door_count=1), label="D")
    model["name"] = "Cabinet"
    catalog = load_catalog(ROOT_CATALOG)
    analysis = analyze([model], catalog, None, "M1")
    return model, analysis


@pytest.mark.parametrize("diameter", [6.0, 8.0, 10.0, 12.0])
@pytest.mark.parametrize("trim", [0.0, 10.0, 15.0])
def test_sheet_programs_pass_their_own_check_for_every_tool_and_trim(door_cabinet, diameter, trim):
    from mobilya.services.drilling_export import DrilledCabinet
    from mobilya.services.materials import load_catalog
    from mobilya.services.sheet_cnc import contour_tool, generate_sheet, part_sources, sheet_plan, validate_sheet
    model, analysis = door_cabinet
    profile = _router_profile(diameter)
    assert contour_tool(profile).diameter == diameter
    catalog = replace(load_catalog(ROOT_CATALOG), trim=trim)
    entries = [DrilledCabinet.of("D", Cabinet(**model["parameters"]), 0.0, analysis.units["Cabinet"])]
    plan, _ = sheet_plan(analysis.rows, catalog, profile, part_sources(entries), "M1")
    assert plan.trim >= diameter + profile.part_gap and plan.trim >= trim
    assert plan.sheets
    for sheet in plan.sheets:
        check = validate_sheet(sheet, profile, generate_sheet(sheet, profile).text)
        assert check.ok, (sheet.sheet_id, check.problems[:3])


def test_a_12mm_outline_tool_with_the_shipped_trim_writes_sheet_programs(door_cabinet, tmp_path):
    from mobilya.services.drilling_export import DrilledCabinet, export_cnc
    from mobilya.services.materials import load_catalog
    model, analysis = door_cabinet
    catalog = load_catalog(ROOT_CATALOG)
    assert catalog.trim == 10.0
    entries = [DrilledCabinet.of("D", Cabinet(**model["parameters"]), 0.0, analysis.units["Cabinet"])]
    result = export_cnc(entries, tmp_path / "cnc", _router_profile(12.0), ("sheet",), (), catalog, analysis.rows,
                        "M1")
    assert result.sheets
    assert not [w for w in result.warnings if "SH0" in w], result.warnings


def test_router_spacing_keeps_a_wide_enough_shipped_trim():
    from mobilya.services.machining import DEFAULT_PROFILE
    from mobilya.services.sheet_cnc import router_spacing
    assert router_spacing(DEFAULT_PROFILE, 4.0, 10.0) == (7.0, 10.0)   # Ø6 + 1: the shipped trim is kept
    assert router_spacing(DEFAULT_PROFILE, 4.0, 0.0) == (7.0, 7.0)


# ---------------------------------------------------------------- 3. optimiser CSV: plain board may turn
def _optimizer(tmp_path, name, rows, **kwargs):
    from mobilya.services.cutlist import export_csv
    target = tmp_path / name
    export_csv(rows, target, "optimizer", **kwargs)
    return list(csv.DictReader(target.open(encoding="utf-8")))


def test_optimizer_csv_lets_plain_board_turn_with_the_catalogue(tmp_path):
    from mobilya.services.cutlist import spec_rows
    from mobilya.services.materials import load_catalog
    catalog = load_catalog(ROOT_CATALOG)
    rows = spec_rows(Cabinet(), "Dolap", "M1-D1")
    assert not catalog.sheet_for("Suntalam", 18).grain and any(r.grain for r in rows if r.material == "Suntalam")
    data = _optimizer(tmp_path, "plain.csv", rows, catalog=catalog)
    plain = [r for r in data if r["Material"] == "Suntalam"]
    assert plain and all(r["CanRotate"] == "1" and r["Grain"] == "" for r in plain)
    # Without a catalogue: the old export, every grain part locked.
    old = _optimizer(tmp_path, "old.csv", rows)
    assert [r for r in old if r["Material"] == "Suntalam" and r["CanRotate"] == "0" and r["Grain"] in ("L", "W")]
    # Board with a decor direction stays locked.
    decor = catalog.with_sheet(replace(catalog.sheet_for("Suntalam", 18), grain=True))
    locked = _optimizer(tmp_path, "decor.csv", rows, catalog=decor)
    assert {(r["Grain"], r["CanRotate"]) for r in locked if r["Material"] == "Suntalam"} == \
        {(r["Grain"], r["CanRotate"]) for r in old if r["Material"] == "Suntalam"}


def test_the_panel_task_passes_the_catalogue_to_the_optimizer_export(tmp_path):
    from mobilya.services.materials import load_catalog
    from mobilya.ui.tasks import run_task
    model = model_at(Cabinet(), label="Dolap")

    class Cad:
        def inspect_environment(self):
            return {"documents": ["Doc"]}

        def inspect_project(self, document):
            return {"document": document, "label": "P", "file": "", "code": "M1", "cabinets": [model]}

    target = tmp_path / "opt.csv"
    run_task("export_csv", {"document": "Doc", "name": "Dolap", "path": str(target), "profile": "optimizer",
                            "catalog": load_catalog(ROOT_CATALOG)}, Cad())
    data = list(csv.DictReader(target.open(encoding="utf-8")))
    assert all(r["CanRotate"] == "1" for r in data if r["Material"] == "Suntalam")


# ---------------------------------------------------------------- 4. solid-wood hardware in the quote
def _solid_sheet(catalog, spec=None):
    from mobilya.domain.solid.model import SolidFurniture
    spec = spec or SolidFurniture()
    return SimpleNamespace(label="Masa", spec=spec, species=catalog.species_for(spec.species), code="M1-S1")


def test_solid_hardware_is_priced_in_the_quote():
    from mobilya.domain.solid.stock import solid_hardware
    from mobilya.services.labour import quote_items
    from mobilya.services.materials import load_catalog
    catalog = load_catalog(ROOT_CATALOG)
    sheet = _solid_sheet(catalog)
    hardware = solid_hardware(sheet.spec)
    assert hardware
    items, material, unpriced = quote_items(None, catalog, [sheet])
    catalog.hardware_prices.update({h.key: 100.0 for h in hardware})
    priced, priced_material, priced_unpriced = quote_items(None, catalog, [sheet])
    extra = sum(100.0 * h.quantity for h in hardware)
    assert priced[0][3] == pytest.approx(items[0][3] + extra)
    assert priced_material == pytest.approx(material + extra)
    assert unpriced - priced_unpriced == len({h.key for h in hardware})     # unpriced hardware is reported


def test_solid_hardware_fitting_time_is_counted():
    from mobilya.domain.solid.stock import solid_hardware
    from mobilya.services.labour import HARDWARE_TIME, _hardware_minutes, project_work
    from mobilya.services.materials import load_catalog
    sheet = _solid_sheet(load_catalog(ROOT_CATALOG))
    hardware = solid_hardware(sheet.spec)
    work = [w for w in project_work(None, [sheet]) if w.operation == "hardware"]
    assert len(work) == 1 and work[0].item == "M1-S1"
    assert work[0].minutes == pytest.approx(sum(_hardware_minutes(h.key) * h.quantity for h in hardware))
    assert dict(work[0].values)["count"] == sum(h.quantity for h in hardware)
    figure8 = [h for h in hardware if h.key == "solid_figure8"]
    if figure8:
        assert _hardware_minutes("solid_figure8") == HARDWARE_TIME["solid_figure8"]
    assert {w.operation for w in project_work(None, [sheet])} == {"solid", "hardware"}


# ---------------------------------------------------------------- 5. material spellings share sheets
def test_material_spellings_share_one_sheet():
    from mobilya.services.cutlist import CutlistRow
    from mobilya.services.materials import load_catalog
    from mobilya.services.nesting import nest
    catalog = load_catalog(ROOT_CATALOG)
    rows = [CutlistRow("A", 1, 500, 400, 18, "Suntalam"), CutlistRow("B", 1, 500, 400, 18, "suntalam ")]
    result = nest(rows, catalog)
    assert result.sheet_counts() == {("Suntalam", 18): 1}
    assert [p.label for p in result.layouts[0].placements] == ["A", "B"]


def test_material_spellings_share_the_sheet_cost_in_the_quote():
    from mobilya.services.labour import quote_items
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    catalog = load_catalog(ROOT_CATALOG)
    catalog = catalog.with_sheet(replace(catalog.sheet_for("Suntalam", 18), price=1000.0))
    models = [model_at(Cabinet(width=400), 0, label="A"), model_at(Cabinet(width=400, material="suntalam "), 500,
                                                                   label="B")]
    analysis = analyze(models, catalog, None, "M1")
    assert sum(n for (m, t), n in analysis.nesting.sheet_counts().items() if m.strip().casefold() == "suntalam") == 1
    items, material, _ = quote_items(analysis, catalog)
    assert sum(cost for *_, cost in items) == pytest.approx(material)
    assert all(cost > 100 for *_, cost in items)       # both cabinets carry their share of the one sheet


# ---------------------------------------------------------------- 6. edge programs count their tool loads
def test_edge_programs_report_their_tool_loads():
    from mobilya.services.drilling_export import DrilledCabinet
    from mobilya.services.edge_cnc import edge_jobs, generate_edge
    from mobilya.services.machining import DEFAULT_PROFILE
    entry = DrilledCabinet.of("D", Cabinet(connector="dowel"), 0.0, "M1-D1")
    program = generate_edge(edge_jobs([entry])[0], DEFAULT_PROFILE)
    assert program.tools
    assert program.loads == len(program.tools)
    assert program.naive_loads >= program.loads


# ---------------------------------------------------------------- 7. validator problems are translated
NEW_TEMPLATES = (
    "cutting without the spindle at X{x} Y{y}", "too deep: {depth} mm at X{x} Y{y} ({op})",
    "outside the panel: X{x} Y{y} ({op})", "rapid move below safe Z at X{x} Y{y} Z{z}",
    "rapid plunge below safe Z at X{x} Y{y} Z{z}", "unknown tool T{tool}",
    "outside the sheet: X{x} Y{y} ({op})", "the outline of {part} cuts into {parts} at X{x} Y{y}",
    "a cut crosses parts {parts} at X{x} Y{y} ({op})", "{part} is never cut out",
    "{part} is not cut free all round ({length} mm left)",
    "{part} is not separated except its tabs ({length} mm uncut)",
    "{part} is cut free before all of its operations",
    "hole at X{x} breaks out of the {height} mm edge", "hole at X{x} is deeper than the part",
    "{path}: expected {kinds}", "schema|or", "{path}: not one of {values}", "{path}: must be {value}",
    "{path}: below {limit}", "{path}: above {limit}", "{path}: must be above {limit}", "{path}: too short",
    "{path}: too long", "{path}: does not match {pattern}", "{path}: needs at least {count} items",
    "{path}: missing '{key}'", "{path}: unexpected '{key}'",
)


def test_validator_problems_are_translation_keys():
    from mobilya.translations.keys import literal_keys
    missing = [key for key in NEW_TEMPLATES if key not in literal_keys()]
    assert not missing, missing


def _sheet_with(parts_rects):
    from mobilya.services.sheet_cnc import SheetJob, SheetPart
    sheet = SheetJob(1, "T-SH01", "T-SH01__test", "Test", 18.0, 1000.0, 600.0, 10.0, 7.0)
    for index, (x, y, w, h) in enumerate(parts_rects):
        sheet.parts.append(SheetPart(f"T-D1-{index + 1:02d}", "part", x, y, w, h))
    return sheet


def test_validator_problems_follow_the_catalogue(monkeypatch):
    from mobilya.services import json_schema
    from mobilya.services.machining import DEFAULT_PROFILE
    from mobilya.services.sheet_cnc import generate_sheet, validate_sheet
    monkeypatch.setitem(i18n._catalog, "outside the sheet: X{x} Y{y} ({op})", "TAŞTI X{x} Y{y} ({op})")
    monkeypatch.setitem(i18n._catalog, "outside the panel: X{x} Y{y} ({op})", "PANEL DIŞI X{x} Y{y} ({op})")
    monkeypatch.setitem(i18n._catalog, "{path}: missing '{key}'", "{path}: '{key}' eksik")
    edge = _sheet_with([(1, 10, 300, 200)])
    problems = validate_sheet(edge, DEFAULT_PROFILE, generate_sheet(edge, DEFAULT_PROFILE).text).problems
    assert any(p.startswith("TAŞTI X") and p.endswith("(CONTOUR)") for p in problems), problems
    assert not any(p.startswith("outside the") for p in problems)
    assert json_schema.errors({}, {"type": "object", "required": ["a"]}) == ["$: 'a' eksik"]


def test_validator_problems_read_as_before_in_english(english):
    from mobilya.services import json_schema
    from mobilya.services.machining import DEFAULT_PROFILE
    from mobilya.services.sheet_cnc import generate_sheet, validate_sheet
    schema = {"type": "object", "required": ["a"], "additionalProperties": False,
              "properties": {"a": {}, "n": {"type": ["integer", "null"], "minimum": 1},
                             "s": {"enum": ["x", "y"]}}}
    assert json_schema.errors({"n": 0, "s": "z", "q": 1}, schema) == [
        "$: missing 'a'", "$.n: below 1", "$.s: not one of ['x', 'y']", "$: unexpected 'q'"]
    assert json_schema.errors({"a": 1, "n": "x"}, schema) == ["$.n: expected integer or null"]
    edge = _sheet_with([(1, 10, 300, 200)])
    problems = validate_sheet(edge, DEFAULT_PROFILE, generate_sheet(edge, DEFAULT_PROFILE).text).problems
    assert any(p.startswith("outside the sheet: X") and p.endswith(" (CONTOUR)") for p in problems)


# ---------------------------------------------------------------- 8. PDF files: copy fallback and cleanup
def _labels():
    from mobilya.services.cutlist import spec_rows
    from mobilya.services.labels import cabinet_labels
    return cabinet_labels(spec_rows(Cabinet(), "D", "M1-D1"), "P")


def _no_hard_links(monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError(errno.EPERM, "hard links are not supported here")
    monkeypatch.setattr(os, "link", refuse)


def test_pdf_is_copied_where_hard_links_fail(qt_app, tmp_path, monkeypatch):
    from mobilya.services.labels import LabelOptions
    from mobilya.ui.labels_pdf import write_labels_pdf
    _no_hard_links(monkeypatch)
    target = tmp_path / "labels.pdf"
    assert write_labels_pdf(_labels(), target, LabelOptions()) == str(target)
    assert target.read_bytes().startswith(b"%PDF")
    assert [p.name for p in tmp_path.iterdir()] == ["labels.pdf"]


def test_the_copy_never_overwrites(tmp_path, monkeypatch):
    from mobilya.ui.pdf_files import publish
    _no_hard_links(monkeypatch)
    temporary, target = tmp_path / ".new.pdf", tmp_path / "plan.pdf"
    temporary.write_bytes(b"%PDF new")
    target.write_bytes(b"old")
    with pytest.raises(FurnitureError):
        publish(temporary, target)
    assert target.read_bytes() == b"old"


def test_a_failed_copy_leaves_no_half_file(tmp_path, monkeypatch):
    import shutil
    from mobilya.ui.pdf_files import publish
    _no_hard_links(monkeypatch)

    def broken(*args, **kwargs):
        raise OSError(errno.ENOSPC, "disk full")
    monkeypatch.setattr(shutil, "copyfileobj", broken)
    temporary, target = tmp_path / ".new.pdf", tmp_path / "plan.pdf"
    temporary.write_bytes(b"%PDF new")
    with pytest.raises(OSError):
        publish(temporary, target)
    assert not target.exists()


def test_hard_link_still_used_and_existing_files_refused(tmp_path):
    from mobilya.ui.pdf_files import publish, temporary_pdf
    target = tmp_path / "plan.pdf"
    with temporary_pdf(target) as temporary:
        assert temporary.parent == tmp_path and temporary.name.startswith(".plan_")
        temporary.write_bytes(b"%PDF one")
        publish(temporary, target)
    assert target.read_bytes() == b"%PDF one" and [p.name for p in tmp_path.iterdir()] == ["plan.pdf"]
    with temporary_pdf(target) as temporary:
        temporary.write_bytes(b"%PDF two")
        with pytest.raises(FurnitureError):
            publish(temporary, target)
    assert target.read_bytes() == b"%PDF one" and [p.name for p in tmp_path.iterdir()] == ["plan.pdf"]


def _broken(*args, **kwargs):
    raise ValueError("painting failed")


class _BrokenDocument:
    """Lays out one page, then fails while it is painted."""

    def setPageSize(self, size):
        pass

    def pageCount(self):
        return 1

    def documentLayout(self):
        return SimpleNamespace(draw=_broken)


def _writers():
    from mobilya.services.labels import LabelOptions

    def labels(target, monkeypatch):
        from mobilya.ui import labels_pdf
        monkeypatch.setattr(labels_pdf, "paint_label", _broken)
        labels_pdf.write_labels_pdf(_labels(), target, LabelOptions())

    def drawing(target, monkeypatch):
        from mobilya.ui import drawing_pdf
        from mobilya.domain.cabinet import Cabinet
        monkeypatch.setattr(drawing_pdf, "_paint_sheet", _broken)
        drawing_pdf.write_drawing_pdf([drawing_pdf.DrawingSheet("A", Cabinet())], target)    # pages are counted first

    def drilling(target, monkeypatch):
        from mobilya.ui import drilling_pdf
        monkeypatch.setattr(drilling_pdf, "paint_legend", _broken)
        drilling_pdf.write_drilling_pdf([SimpleNamespace(plan=SimpleNamespace(holes=[1]))], target)

    def report(target, monkeypatch):
        from mobilya.ui import report as report_module
        monkeypatch.setattr(report_module, "build_document", lambda *args: _BrokenDocument())
        report_module.write_pdf(None, {"label": "P"}, target, solid=("piece",))

    def sheet(target, monkeypatch):
        from mobilya.ui import sheet_pdf
        monkeypatch.setattr(sheet_pdf, "_page", _broken)
        sheet_pdf.write_sheet_pdf([SimpleNamespace(cut_order=lambda: [])], None, target)

    def room(target, monkeypatch):
        from mobilya.ui import room_pdf
        monkeypatch.setattr(room_pdf, "plan_extent", _broken)
        room_pdf.write_room_pdf(None, [{}], target)

    def solid(target, monkeypatch):
        from mobilya.ui import solid_pdf
        monkeypatch.setattr(solid_pdf, "_paint_sheet", _broken)
        solid_pdf.write_solid_drawing_pdf([object()], target)
    return {"labels": labels, "drawing": drawing, "drilling": drilling, "report": report, "sheet": sheet,
            "room": room, "solid": solid}


@pytest.mark.parametrize("writer", sorted(_writers()))
def test_a_failed_pdf_leaves_no_temporary_file(qt_app, tmp_path, monkeypatch, writer):
    target = tmp_path / "out.pdf"
    with pytest.raises(ValueError, match="painting failed"):
        _writers()[writer](target, monkeypatch)
    assert sorted(p.name for p in tmp_path.iterdir()) == []


@pytest.mark.parametrize("module", ["labels_pdf", "drawing_pdf", "drilling_pdf", "report", "sheet_pdf",
                                    "room_pdf", "solid_pdf"])
def test_every_pdf_writer_publishes_through_the_shared_helper(module):
    source = (Path(__file__).resolve().parents[1] / "mobilya" / "ui" / f"{module}.py").read_text(encoding="utf-8")
    assert "os.link" not in source and "publish(temporary, target)" in source and "temporary_pdf(target)" in source
