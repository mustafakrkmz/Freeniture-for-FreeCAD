"""Stage E+ (agent B): production follow-ups, pure Python parts.

1 persistent production numbers (the FreeCAD side is in test_stage_eplus_integration.py);
2 sheet programs; 3 edge-hole programs; 4 tool-change optimisation and machine time; 5 quote numbers and history; 6 label field editor; 7 labour calibration; 8 3D views on the drawing sheets.
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace
import math
import re

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import SIDE_WORD
from mobilya.errors import FurnitureError
from mobilya.domain.production import assign_numbers, cabinet_codes
from mobilya.services.drilling_export import DrilledCabinet, export_cnc
from mobilya.services.machining import DEFAULT_PROFILE, MachineProfile, Placement
from mobilya.services.materials import load_catalog
from mobilya.services.sheet_cnc import entry_rows, generate_sheet, part_sources, sheet_plan, validate_sheet
from tests.helpers import ROOT_CATALOG, model_at


@pytest.fixture
def english():
    """Validator problems are translated; these assertions read the English wording."""
    from mobilya import i18n
    i18n.set_language("en")
    yield
    i18n.set_language("tr")


# ------------------------------------------------------------------ 1 persistent production numbers
def test_older_files_keep_the_numbers_their_ids_already_had():
    names = ["Cabinet", "Cabinet002", "Odd"]
    numbers, following = assign_numbers(names, "Cabinet", {}, None)
    assert numbers == {"Cabinet": 1, "Cabinet002": 3, "Odd": 4}
    assert {name: f"D{n}" for name, n in numbers.items()} == cabinet_codes(names)
    assert following == 5
    # An imported project's stored numbers win, exactly as before.
    numbers, following = assign_numbers(["Cabinet", "Cabinet001"], "Cabinet", {"Cabinet001": 3}, None)
    assert numbers == {"Cabinet": 1, "Cabinet001": 3} and following == 4


def test_a_deleted_number_is_never_given_again():
    stored = {"Cabinet": 1, "Cabinet001": 2, "Cabinet002": 3}
    numbers, following = assign_numbers(stored, "Cabinet", stored, 4)
    assert numbers == stored and following == 4
    # Cabinet001 (D2) is deleted; FreeCAD gives the next cabinet the same internal name.
    del stored["Cabinet001"]
    names = ["Cabinet", "Cabinet002", "Cabinet001"]
    numbers, following = assign_numbers(names, "Cabinet", stored, following)
    assert numbers["Cabinet001"] == 4 and following == 5
    assert sorted(numbers.values()) == [1, 3, 4]


def test_the_counter_never_goes_down_and_copies_get_new_numbers():
    # A FreeCAD copy carries the original's number: the first object keeps it, the copy takes the counter.
    numbers, following = assign_numbers(["Cabinet", "Cabinet001", "Cabinet002"], "Cabinet",
                                         {"Cabinet": 1, "Cabinet001": 2, "Cabinet002": 2}, 3)
    assert numbers == {"Cabinet": 1, "Cabinet001": 2, "Cabinet002": 3} and following == 4
    # A number above the counter (pasted from another project) is kept and moves the counter on.
    numbers, following = assign_numbers(["A", "B"], "Cabinet", {"A": 9}, 2)
    assert numbers == {"A": 9, "B": 10} and following == 11
    # Nothing left: the counter stays where it was.
    assert assign_numbers([], "Cabinet", {}, 7) == ({}, 7)
    # Objects without a number in an upgraded file take the counter, never their name's number.
    numbers, _ = assign_numbers(["Cabinet001"], "Cabinet", {}, 5)
    assert numbers == {"Cabinet001": 5}


def test_numbers_from_the_counter_are_the_ids_the_lists_print():
    from mobilya.services.cutlist import unit_ids
    models = [{"name": "Cabinet", "number": 1}, {"name": "Cabinet001", "number": 4}]
    assert unit_ids(models, "M1") == {"Cabinet": "M1-D1", "Cabinet001": "M1-D4"}


# ------------------------------------------------------------------ 2 sheet programs (nesting)
SHEET_PROFILES = {
    "grbl_tabs": DEFAULT_PROFILE,
    "linuxcnc_onion": replace(DEFAULT_PROFILE, dialect="linuxcnc", sheet_hold="onion"),
    "inch_turned": replace(DEFAULT_PROFILE, origin="top_right", mirror=True, long_x=True, units="inch"),
    "table_zero": replace(DEFAULT_PROFILE, z_zero="table", dialect="linuxcnc", origin="top_left"),
}


def kitchen():
    """Every cabinet configuration of the earlier stages as one project, plus a base run with worktops."""
    from mobilya.services.project import analyze
    from tests.test_stage_e1 import CONFIGURATIONS
    models = [model_at(Cabinet(**config), 3000.0 * i, 3000.0, label=f"K{i + 1}")
              for i, config in enumerate(CONFIGURATIONS)]
    base = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)
    run = [Cabinet(width=600, door_count=1, **base), Cabinet(width=800, door_count=2, cutout="sink", **base),
           Cabinet(width=900, drawer_count=3, shelf_count=0, cutout="hob", cutout_width=560, cutout_depth=490, **base)]
    x = 0.0
    for index, spec in enumerate(run):
        models.append(model_at(spec, x, 0.0, label=f"Alt {index + 1}"))
        x += spec.width
    for index, model in enumerate(models):
        model["name"] = "Cabinet" if index == 0 else f"Cabinet{index:03d}"
    catalog = load_catalog(ROOT_CATALOG)
    analysis = analyze(models, catalog, None, "M1")
    entries = [DrilledCabinet.of(m["label"], Cabinet(**m["parameters"]), m["placement"]["z"],
                                 analysis.units[m["name"]]) for m in models]
    return analysis, entries, catalog


@pytest.fixture(scope="module")
def project():
    from mobilya.domain.layout import worktop_joints, worktop_pieces
    from mobilya.services.drilling_export import worktop_stem
    from mobilya.services.machining import worktop_jobs
    analysis, entries, catalog = kitchen()
    pieces = worktop_pieces(analysis.models)
    worktops = worktop_jobs(pieces, worktop_joints(pieces), "M1", lambda p, side: worktop_stem(p, side, "M1"))
    return analysis, entries, catalog, worktops


def _plan(project, profile):
    analysis, entries, catalog, worktops = project
    return sheet_plan(analysis.rows, catalog, profile, part_sources(entries, worktops), "M1")


@pytest.mark.parametrize("key", SHEET_PROFILES)
def test_every_sheet_program_passes_its_checks(project, key):
    profile = SHEET_PROFILES[key]
    plan, warnings = _plan(project, profile)
    assert not warnings and plan.sheets
    placed = [part.part_id for sheet in plan.sheets for part in sheet.parts]
    expected = [bit.strip() for row in project[0].rows for bit in row.part_id.split(",")]
    assert sorted(placed) == sorted(expected) and len(set(placed)) == len(placed)    # every part once
    for sheet in plan.sheets:
        program = generate_sheet(sheet, profile)
        check = validate_sheet(sheet, profile, program.text)
        assert check.ok, (sheet.sheet_id, check.problems[:3])
        assert not program.warnings, program.warnings
        text = program.text
        assert text.isascii() and max(len(line) for line in text.splitlines()) <= 70 and "DRY-RUN" in text
        header = text.split("\nG2")[0]
        assert sheet.sheet_id in header and all(part.part_id in header for part in sheet.parts)
        if profile.sheet_hold == "tabs":
            assert all(held > 0 for held in check.held.values())          # every part held by its tabs
        else:
            assert not any(check.held.values())                             # the last pass cuts the skin


def test_operations_land_on_their_part_turned_not_mirrored(project):
    plan, _ = _plan(project, DEFAULT_PROFILE)
    sources = part_sources(project[1], project[3])
    turned = straight = checked = 0
    for sheet in plan.sheets:
        for part in sheet.parts:
            x0, y0, x1, y1 = part.rect
            for bore in part.bores:
                assert x0 - 1e-6 <= bore.x <= x1 + 1e-6 and y0 - 1e-6 <= bore.y <= y1 + 1e-6, (part.part_id, bore)
            for area in part.areas:
                assert x0 - 1e-6 <= area.x0 <= area.x1 <= x1 + 1e-6 and y0 - 1e-6 <= area.y0 <= area.y1 <= y1 + 1e-6
            source = sources.get(part.part_id)
            if source is None or source.job is None:
                continue
            job = source.job
            face = [(b.x, b.y) for b in job.bores if b.angled is None]
            placed = [(b.x, b.y) for b in part.bores]
            assert len(face) == len(placed)
            # An isometry that keeps the turning sense: distances and signed areas are the same.
            for i in range(2, len(face)):
                a, b, c = face[0], face[1], face[i]
                p, q, r = placed[0], placed[1], placed[i]
                assert math.dist(a, c) == pytest.approx(math.dist(p, r), abs=1e-3)
                signed = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
                moved = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
                assert signed == pytest.approx(moved, abs=1e-2)
                checked += 1
            # The holes keep their distance to the saw edges (band thickness taken off).
            left, bottom, right, _ = job.band
            if face and abs(part.size_x - part.size_y) > 0.05:
                u, v = face[0]
                x, y = placed[0]
                if abs(part.size_x - (job.width - left - right)) < 0.05:
                    straight += 1
                    assert (x - x0, y - y0) == pytest.approx((u - left, v - bottom), abs=1e-3)
                else:
                    turned += 1
                    assert (x - x0, y - y0) == pytest.approx((part.size_x - (v - bottom), u - left), abs=1e-3)
    assert checked > 100 and turned > 3 and straight > 3


def test_every_hole_is_drilled_where_the_sheet_says(project):
    for key, profile in SHEET_PROFILES.items():
        plan, _ = _plan(project, profile)
        for sheet in plan.sheets[:6]:
            job = sheet.face_job()
            place = Placement.of(job, profile)
            check = validate_sheet(sheet, profile, generate_sheet(sheet, profile).text)
            top = sheet.thickness if profile.z_zero == "table" else 0.0
            plunges = {(round(m.end[0], 2), round(m.end[1], 2)) for m in check.moves
                       if m.kind == "feed" and m.start[:2] == m.end[:2] and m.end[2] < m.start[2]
                       and top - m.end[2] > 0.5}
            for bore in job.bores:
                x, y = place.point(bore.x, bore.y)
                if bore.kind == "drill" and any(t.kind == "drill" and abs(t.diameter - bore.diameter) < 0.05
                                                for t in profile.tools):
                    assert (round(x, 2), round(y, 2)) in plunges, (key, sheet.sheet_id, bore)


def test_parts_are_cut_small_first_and_spaced_for_the_router(project):
    from mobilya.services.nesting import nest
    profile = DEFAULT_PROFILE
    plan, _ = _plan(project, profile)
    catalog = project[2]
    assert plan.renested and plan.gap == 7.0 and plan.trim == 10.0      # Ø6 endmill + 1 mm; the saw kerf is 4
    for sheet in plan.sheets:
        rects = [part.rect for part in sheet.parts]
        for i, a in enumerate(rects):
            assert a[0] >= plan.trim - 1e-6 and a[1] >= plan.trim - 1e-6
            assert a[2] <= sheet.length - plan.trim + 1e-6 and a[3] <= sheet.width - plan.trim + 1e-6
            for b in rects[i + 1:]:
                apart = max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3])
                assert apart >= plan.gap - 1e-6
        moves = validate_sheet(sheet, profile, generate_sheet(sheet, profile).text).moves
        first_cut = list(dict.fromkeys(m.part for m in moves if m.op == "CONTOUR"))
        assert first_cut == [p.part_id for p in sheet.cut_order()]
        areas = [p.area for p in sheet.cut_order()]
        assert areas == sorted(areas)
        contour_start = next(i for i, m in enumerate(moves) if m.op == "CONTOUR")
        assert all(m.op == "CONTOUR" or m.kind == "rapid" or m.end[2] >= -1e-9 for m in moves[contour_start:])
    # A saw plan with enough room is used as it is.
    roomy = replace(catalog, kerf=8.0, trim=10.0)
    same, _ = sheet_plan(project[0].rows, roomy, profile, {}, "M1")
    assert not same.renested
    saw = nest(project[0].rows, roomy)
    assert [[(p.key, p.x, p.y) for p in s.placements] for s in saw.layouts] == \
        [[(p.part_id, p.x, p.y) for p in s.parts] for s in same.sheets]


def test_onion_skin_leaves_a_skin_then_a_last_pass_cuts_through(project):
    profile = SHEET_PROFILES["linuxcnc_onion"]
    plan, _ = _plan(project, profile)
    sheet = plan.sheets[0]
    moves = validate_sheet(sheet, profile, generate_sheet(sheet, profile).text).moves
    contour = [m for m in moves if m.op == "CONTOUR" and m.kind == "feed"]
    skin_start = next(i for i, m in enumerate(contour) if -m.end[2] > sheet.thickness)
    assert max(-m.end[2] for m in contour[:skin_start]) == pytest.approx(sheet.thickness - profile.skin, abs=1e-3)
    assert {m.part for m in contour[skin_start:]} == {p.part_id for p in sheet.parts}


def _sheet_with(parts_rects, thickness=18.0):
    from mobilya.services.sheet_cnc import SheetJob, SheetPart
    sheet = SheetJob(1, "T-SH01", "T-SH01__test", "Test", thickness, 1000.0, 600.0, 10.0, 7.0)
    for index, (x, y, w, h) in enumerate(parts_rects):
        sheet.parts.append(SheetPart(f"T-D1-{index + 1:02d}", "part", x, y, w, h))
    return sheet


def test_the_sheet_validator_catches_unsafe_programs(english):
    profile = DEFAULT_PROFILE
    good = _sheet_with([(10, 10, 300, 200), (317, 10, 300, 200)])
    text = generate_sheet(good, profile).text
    assert validate_sheet(good, profile, text).ok
    # Parts too close for the Ø6 endmill: the outline of one cuts into the other.
    tight = _sheet_with([(10, 10, 300, 200), (314, 10, 300, 200)])
    problems = validate_sheet(tight, profile, generate_sheet(tight, profile).text).problems
    assert any("cuts into" in p for p in problems)
    # A part at the sheet edge: the tool would leave the sheet.
    edge = _sheet_with([(1, 10, 300, 200)])
    problems = validate_sheet(edge, profile, generate_sheet(edge, profile).text).problems
    assert any("outside the sheet" in p for p in problems)
    lines = text.splitlines()
    # A part that is never cut out (its outline removed).
    start = next(i for i, line in enumerate(lines) if "CONTOUR PART T-D1-02" in line)
    missing = lines[:start] + ["M5", "M30"]
    assert any("T-D1-02" in p for p in validate_sheet(good, profile, "\n".join(missing)).problems)
    # Tabs that are too long hold the part where it should be free.
    longer = replace(profile, tab_width=60.0)
    problems = validate_sheet(good, profile, generate_sheet(good, longer).text).problems
    assert any("not separated" in p for p in problems)
    # A rapid move below safe Z, and drilling a part after it was cut free.
    first = next(i for i, line in enumerate(lines) if line.startswith("G1 Z"))
    assert not validate_sheet(good, profile, "\n".join(lines[:first] + ["G0 X50 Y50", "G0 Z-2"] + lines[first:])).ok
    late = lines[:-3] + ["(MOBILYA OP DRILL D5 1 holes)", "G0 X100 Y100", "G1 Z-5 F600", "G0 Z5"] + lines[-3:]
    problems = validate_sheet(good, profile, "\n".join(late)).problems
    assert any("before all of its operations" in p for p in problems)


def test_cnc_export_writes_sheet_programs_pictures_and_readme(project, tmp_path):
    analysis, entries, catalog, worktops = project
    chosen = entries[-3:]
    rows = [r for r in analysis.rows if any(r.part_id.startswith(e.code + "-") for e in chosen) or "-WT-" in r.part_id]
    result = export_cnc(chosen, tmp_path / "sheets", DEFAULT_PROFILE, ("sheet",), worktops, catalog, rows, "M1")
    names = os.listdir(tmp_path / "sheets")
    programs = sorted(n for n in names if n.endswith(".nc"))
    assert programs and all(re.fullmatch(r"M1-SH\d\d__\w+_\d+(\.\d+)?mm\.nc", n) for n in programs), programs
    assert len([n for n in names if n.endswith(".svg")]) == len(programs) == len(result.sheets)
    assert "holes.csv" in names and not any(n.endswith(".dxf") for n in names)   # per-face files only when chosen
    readme = (tmp_path / "sheets" / "README.txt").read_text(encoding="utf-8")
    assert "Levha programları" in readme and "M1-SH01" in readme and "yeniden yerleştirildi" in readme
    # Worktops lie on their own sheets with the cut-outs of their top face.
    worktop = [p for s in result.sheets for p in s.parts if "-WT-" in p.part_id]
    assert worktop and any(a.kind == "cutout" for p in worktop for a in p.areas)
    with pytest.raises(Exception):
        export_cnc(entries[:1], tmp_path / "sheets", DEFAULT_PROFILE, ("sheet",), (), catalog)   # never overwrites
    # "The cabinet in the form": the rows come from the drilled cabinets themselves.
    single = export_cnc(entries[:1], tmp_path / "one", DEFAULT_PROFILE, ("dxf", "sheet"), (), catalog, None, "M1")
    assert {p.part_id.rsplit("-", 1)[0] for s in single.sheets for p in s.parts} == {entries[0].code}
    assert sorted(p.part_id for s in single.sheets for p in s.parts) == \
        sorted(r.part_id for r in entry_rows(entries[:1]))


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_sheet_pages_pdf(project, qt_app, tmp_path):
    from mobilya.ui.sheet_pdf import write_sheet_pdf
    from tests.helpers import pdf_page_count
    plan, _ = _plan(project, DEFAULT_PROFILE)
    path = write_sheet_pdf(plan.sheets, DEFAULT_PROFILE, tmp_path / "sheets.pdf", "Mutfak")
    pages, landscape = pdf_page_count(path)
    assert pages >= len(plan.sheets) and landscape
    with pytest.raises(Exception):
        write_sheet_pdf(plan.sheets, DEFAULT_PROFILE, tmp_path / "sheets.pdf")


def test_holes_tab_offers_sheet_programs(qt_app, tmp_path):
    from mobilya.ui.machine_dialog import MachineDialog
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        assert "sheet" in window.cnc_checks and not window.cnc_checks["sheet"].isChecked()
        window.cnc_checks["dxf"].setChecked(False)
        window.cnc_checks["sheet"].setChecked(True)
        assert window.cnc_formats() == ("sheet",) and not window.cnc_hint.isHidden()
        dialog = MachineDialog(window.machine_profile)
        assert dialog.sheet_hold.currentData() == "tabs"
        dialog.sheet_hold.setCurrentIndex(dialog.sheet_hold.findData("onion"))
        dialog.skin.setValue(0.5)
        profile = dialog.collect()
        assert profile.sheet_hold == "onion" and profile.skin == 0.5
        dialog.show_profile(DEFAULT_PROFILE)
        assert dialog.collect() == DEFAULT_PROFILE
        dialog.close()
        window.set_machine_profile(profile)
        load(window)
        window.drill_scope.setCurrentIndex(window.drill_scope.findData("project"))
        window.export_cnc_path(tmp_path / "cnc")
        names = os.listdir(tmp_path / "cnc")
        assert "sheets.pdf" in names and any(n.startswith("AK-SH01__") and n.endswith(".nc") for n in names)
        assert "alt zar" in (tmp_path / "cnc" / "README.txt").read_text(encoding="utf-8")
    finally:
        close(window)


# ------------------------------------------------------------------ 3 edge-hole programs (vertical clamp)
EDGE_PROFILES = {
    "grbl": DEFAULT_PROFILE,
    "linuxcnc_offset": replace(DEFAULT_PROFILE, dialect="linuxcnc", edge_x=120.0, edge_y=-40.0),
    "inch_table": replace(DEFAULT_PROFILE, units="inch", z_zero="table", origin="top_right", mirror=True, long_x=True),
}


@pytest.fixture(scope="module")
def edges(project):
    from mobilya.services.edge_cnc import edge_jobs
    return edge_jobs(project[1])


@pytest.mark.parametrize("key", EDGE_PROFILES)
def test_every_edge_program_passes_its_checks_and_drills_every_hole(edges, key):
    from mobilya.services.edge_cnc import generate_edge, validate_edge
    profile = EDGE_PROFILES[key]
    assert len(edges) > 50
    for edge in edges:
        program = generate_edge(edge, profile)
        check = validate_edge(edge, profile, program.text)
        assert check.ok, (edge.job.title, check.problems[:3])
        text = program.text
        assert text.isascii() and max(len(line) for line in text.splitlines()) <= 70 and "DRY-RUN" in text
        assert "THIS EDGE ON TOP" in text and "end stop [X0]" in text and "fence [Y0]" in text
        # Z0 is the top of the edge whatever the profile says for faces; holes at stop/fence + face position.
        plunges = {(round(m.end[0], 2), round(m.end[1], 2), round(-m.end[2], 2)) for m in check.moves
                   if m.kind == "feed" and m.start[:2] == m.end[:2] and m.end[2] < m.start[2]}
        for bore in edge.job.bores:
            if bore.through:
                continue
            x, y = bore.x + profile.edge_x, bore.y + profile.edge_y
            assert (round(x, 2), round(y, 2), round(bore.depth, 2)) in plunges, (edge.job.title, bore)
            assert 0 < bore.y < edge.job.height and bore.depth < edge.depth_limit


def test_edge_programs_say_how_to_clamp_the_part(edges):
    from mobilya.services.edge_cnc import generate_edge
    side = next(e for e in edges if "-03" in e.job.part_id)        # a bottom panel: its left/right edges
    text = generate_edge(side, DEFAULT_PROFILE).text
    assert f"the {SIDE_WORD[side.fence_face]} face" in text and f"the {SIDE_WORD[side.stop_end]} end" in text
    assert side.fence_face[0] == "Z"                                # the bottom panel lies flat: a large face
    assert side.fence_text() == "alt yüz" and side.stop_text() in ("ön uç", "arka uç")
    # Deep holes are pecked even with a drill that has no peck setting.
    deep = [b for b in side.job.bores if b.depth > 3 * b.diameter]
    if deep:
        assert text.count("G0 Z-") >= len(deep)


def test_the_edge_validator_catches_holes_outside_the_edge(edges, english):
    from mobilya.services.edge_cnc import EdgeJob, generate_edge, validate_edge
    edge = edges[0]
    bore = edge.job.bores[0]
    outside = EdgeJob(replace(edge.job, bores=(replace(bore, y=edge.job.height - 1),)), edge.stop_end,
                      edge.fence_face, edge.depth_limit)
    assert any("breaks out" in p for p in validate_edge(outside, DEFAULT_PROFILE,
                                                         generate_edge(outside, DEFAULT_PROFILE).text).problems)
    deep = EdgeJob(replace(edge.job, bores=(replace(bore, depth=edge.depth_limit + 5),)), edge.stop_end,
                   edge.fence_face, edge.depth_limit)
    assert not validate_edge(deep, DEFAULT_PROFILE, generate_edge(deep, DEFAULT_PROFILE).text).ok


def test_cnc_export_writes_edge_programs_only_when_chosen(project, tmp_path):
    analysis, entries, catalog, worktops = project
    plain = export_cnc(entries[:2], tmp_path / "plain", DEFAULT_PROFILE, ("dxf", "gcode", "svg"))
    edge_dxf = [n for n in os.listdir(tmp_path / "plain") if n.endswith(".dxf") and "kenar" in n]
    assert edge_dxf and not any((tmp_path / "plain" / n.replace(".dxf", ".nc")).exists() for n in edge_dxf)
    result = export_cnc(entries[:2], tmp_path / "edge", DEFAULT_PROFILE, ("dxf", "gcode", "svg", "edge"))
    names = set(os.listdir(tmp_path / "edge"))
    assert all(n.replace(".dxf", ".nc") in names for n in edge_dxf) and not result.warnings
    readme = (tmp_path / "edge" / "README.txt").read_text(encoding="utf-8")
    assert "DİK BAĞLAMA" in readme and "aşağıdaki kenar programlarına bakın" in readme
    assert "yatay delme ünitesi ister" not in readme
    svg = (tmp_path / "edge" / edge_dxf[0].replace(".dxf", ".svg")).read_text(encoding="utf-8")
    assert "<polyline" in svg                                         # the edge picture shows the tool path
    assert plain.files + len(edge_dxf) == result.files                # + the .nc of every edge


def test_machine_dialog_has_the_edge_clamp(qt_app):
    from mobilya.ui.machine_dialog import MachineDialog
    dialog = MachineDialog(DEFAULT_PROFILE)
    dialog.edge_x.setValue(250)
    dialog.edge_y.setValue(-30)
    profile = dialog.collect()
    assert (profile.edge_x, profile.edge_y) == (250, -30)
    assert MachineProfile.from_json(profile.to_json()) == profile
    dialog.close()
    with pytest.raises(FurnitureError):
        replace(DEFAULT_PROFILE, edge_x=float("nan")).check()


# ------------------------------------------------------------------ 4 tool-change optimisation and time
def test_short_path_is_never_longer_than_the_rows_and_usually_shorter():
    import random
    from mobilya.services.gcode import _snake, short_path, travel
    generator = random.Random(7)
    better = 0
    for trial in range(40):
        points = [(round(generator.uniform(0, 800), 1), round(generator.uniform(0, 600), 1), 12.0, False)
                  for _ in range(generator.randint(3, 60))]
        start = (generator.uniform(0, 800), generator.uniform(0, 600))
        order = short_path(points, start)
        assert sorted(order) == sorted(points)                           # every hole once
        assert travel(order, start) <= travel(_snake(points), start) + 1e-6
        better += travel(order, start) < travel(_snake(points), start) - 1
        assert short_path(points, start) == order                        # deterministic
    assert better > 30
    row = [(x, 50.0, 12.0, False) for x in (32, 64, 96, 128)]
    assert short_path(row, (0, 0)) == row                                # a row of holes stays a row


def test_face_programs_group_tools_drills_first_and_the_outline_tool_last(jobs_e3):
    from mobilya.services.gcode import generate
    profile = replace(DEFAULT_PROFILE, contour=True)
    saved = 0
    for job in jobs_e3:
        program = generate(job, profile)
        loads = re.findall(r"\(TOOL T(\d+)", program.text)
        assert len(loads) == len(set(loads)) == program.loads            # every tool once
        kinds = [next(t.kind for t in profile.tools if t.number == int(n)) for n in loads]
        assert kinds == sorted(kinds, key=lambda k: k != "drill")        # drills before endmills
        assert program.loads <= program.naive_loads
        saved += program.naive_loads - program.loads
    assert saved > len(jobs_e3)                                          # at least one change saved per face


@pytest.fixture(scope="module")
def jobs_e3():
    from tests.test_stage_e3 import every_job
    return every_job()[:300]


def test_machine_time_adds_feeds_rapids_and_tool_changes():
    from mobilya.services.gcode import machine_time, simulate
    profile = replace(DEFAULT_PROFILE, rapid_feed=6000.0, tool_change_time=20.0, dwell=2.0)
    moves = simulate("G21\nG0 Z5\nM3 S1000\nG0 X600 Y0\nG1 Z-5 F600\nG1 X1200 F1200\nG0 Z5\nM5\n")
    # rapids: 5 up + 600 across + 10 up = 615 mm at 6000 → 6.15 s; feeds: 10 mm at 600 (1 s) + 600 at 1200 (30 s)
    assert machine_time(moves, profile, 1) == pytest.approx(6.15 + 1 + 30 + 20 + 2, abs=0.01)


def test_sheet_programs_save_tool_changes(project):
    plan, _ = _plan(project, DEFAULT_PROFILE)
    saved = []
    for sheet in plan.sheets:
        program = generate_sheet(sheet, DEFAULT_PROFILE)
        loads = re.findall(r"\(TOOL T(\d+)", program.text)
        assert len(loads) == len(set(loads)) == program.loads
        saved.append(program.naive_loads - program.loads)
    assert all(s >= 0 for s in saved) and sum(saved) > 10 * len(plan.sheets)


def test_export_summary_shows_tool_changes_and_time(project, tmp_path):
    from mobilya.services.drilling_export import duration_text
    analysis, entries, catalog, worktops = project
    result = export_cnc(entries[:3], tmp_path / "cnc", DEFAULT_PROFILE, ("gcode", "sheet", "edge"), (), catalog,
                        None, "M1")
    programs = [n for n in os.listdir(tmp_path / "cnc") if n.endswith(".nc")]
    assert len(result.programs) == len(programs) and {p.file for p in result.programs} == set(programs)
    summary = result.summary()
    assert summary.startswith(f"{len(programs)} program") and "takım değişimi" in summary and "kazanıldı" in summary
    readme = (tmp_path / "cnc" / "README.txt").read_text(encoding="utf-8")
    assert "Makine süresi ve takım değişimleri" in readme and all(p in readme for p in programs)
    assert duration_text(30) == "bir dakikadan az" and duration_text(3900) == "1 sa 5 dk"
    assert duration_text(600) == "10 dk"
    plain = export_cnc(entries[:1], tmp_path / "dxf", DEFAULT_PROFILE)
    assert plain.summary() == "" and "Makine süresi" not in (tmp_path / "dxf" / "README.txt").read_text(encoding="utf-8")


# ------------------------------------------------------------------ 5 quote numbers and history
def _quote():
    from mobilya.services.labour import LabourSettings, build_quote, labour_lines, project_work, quote_items
    from tests.test_stage_e4 import models, priced_catalog
    from mobilya.services.project import analyze
    catalog = priced_catalog()
    analysis = analyze(models(), catalog)
    items, material, unpriced = quote_items(analysis, catalog)
    work = project_work(analysis)
    settings = LabourSettings()
    return build_quote(items, work, settings, material, "TL", unpriced), labour_lines(work, settings)


def test_quote_numbers_count_per_prefix_and_year(tmp_path):
    from datetime import datetime
    from mobilya.services.quote_history import QuoteHistory, clean_prefix, quote_number
    assert clean_prefix(" teklif-ğ ") == "TEKLIF" and clean_prefix("") == "T" and clean_prefix("Ş1") == "S1"
    assert quote_number("t", 2026, 7) == "T-2026-0007"
    history = QuoteHistory(tmp_path / "quotes")
    assert history.quotes() == [] and history.next_number("T", 2026) == "T-2026-0001"
    quote, lines = _quote()
    when = datetime(2026, 3, 14, 10, 30)
    first = history.add(quote, lines, "T", "Ayşe Yılmaz", "Mutfak", "Usta Mobilya", 15, "montaj dahil", False, when)
    second = history.add(quote, lines, "T", "Ali", "Banyo", when=when)
    other = history.add(quote, lines, "MK", "Veli", when=when)
    assert (first.number, second.number, other.number) == ("T-2026-0001", "T-2026-0002", "MK-2026-0001")
    assert history.add(quote, lines, "T", when=datetime(2027, 1, 2)).number == "T-2027-0001"   # a new year
    assert history.next_number("T", 2026) == "T-2026-0003"
    stored = history.get("T-2026-0001")
    assert stored.status == "draft" and stored.customer == "Ayşe Yılmaz" and stored.day.isoformat() == "2026-03-14"
    assert stored.valid_until.isoformat() == "2026-03-29"
    again = stored.to_quote()
    assert again.total == pytest.approx(quote.total) and [i.price for i in again.items] == \
        pytest.approx([i.price for i in quote.items])
    assert [line.amount for line in stored.to_lines()] == pytest.approx([line.amount for line in lines])
    assert [q.number for q in history.quotes()] == ["T-2027-0001", "T-2026-0002", "T-2026-0001", "MK-2026-0001"]


def test_quotes_are_never_overwritten(tmp_path):
    from datetime import datetime
    from mobilya.services.quote_history import QuoteHistory
    history = QuoteHistory(tmp_path)
    quote, lines = _quote()
    when = datetime(2026, 5, 1)
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "T-2026-0001.json").write_text("not a quote", encoding="utf-8")    # e.g. a damaged file
    added = history.add(quote, lines, "T", "Müşteri", when=when)
    assert added.number == "T-2026-0002"
    assert (tmp_path / "T-2026-0001.json").read_text(encoding="utf-8") == "not a quote"   # kept, skipped
    assert [q.number for q in history.quotes()] == ["T-2026-0002"]
    before = (tmp_path / "T-2026-0002.json").read_text(encoding="utf-8")
    copy = history.duplicate("T-2026-0002", "T", datetime(2026, 6, 2))
    assert copy.number == "T-2026-0003" and copy.copied_from == "T-2026-0002" and copy.status == "draft"
    assert copy.day.isoformat() == "2026-06-02" and copy.to_quote().total == pytest.approx(quote.total)
    assert (tmp_path / "T-2026-0002.json").read_text(encoding="utf-8") == before


def test_quote_status_changes_are_kept_and_never_silent(tmp_path, monkeypatch):
    from datetime import datetime
    from pathlib import Path
    from mobilya.services.quote_history import QuoteHistory
    history = QuoteHistory(tmp_path)
    quote, lines = _quote()
    number = history.add(quote, lines, "T", "Müşteri", when=datetime(2026, 1, 5)).number
    sent = history.set_status(number, "sent", datetime(2026, 1, 6))
    accepted = history.set_status(number, "accepted", datetime(2026, 1, 20))
    assert accepted.status == "accepted" and [h["status"] for h in accepted.history] == ["draft", "sent", "accepted"]
    assert history.get(number).history == accepted.history and sent.customer == accepted.customer
    with pytest.raises(FurnitureError):
        history.set_status(number, "lost")
    with pytest.raises(FurnitureError):
        history.set_status("T-2026-0099", "sent")
    # Someone else changed the file between reading and writing: nothing is overwritten.
    path = history.path(number)
    original_write = Path.write_text

    def meddle(self, data, *args, **kwargs):
        result = original_write(self, data, *args, **kwargs)
        if self.name.endswith(".tmp"):
            original_write(path, path.read_text(encoding="utf-8").replace('"customer": "Müşteri"',
                                                                         '"customer": "Başkası"'), encoding="utf-8")
        return result
    monkeypatch.setattr(Path, "write_text", meddle)
    with pytest.raises(FurnitureError, match="başka yerde"):
        history.set_status(number, "rejected")
    monkeypatch.undo()
    assert history.get(number).customer == "Başkası" and history.get(number).status == "accepted"
    assert not list(tmp_path.glob("*.tmp"))


def test_quote_pdf_carries_its_number_and_date():
    from datetime import date
    from mobilya.ui.quote_pdf import quote_html
    quote, lines = _quote()
    html = quote_html(quote, lines, "Ayşe", "Mutfak", today=date(2026, 3, 14), number="T-2026-0001")
    assert "Teklif T-2026-0001" in html and "Teklif no" in html and "14.03.2026" in html and "29.03.2026" in html
    assert "Teklif no" not in quote_html(quote, lines, "Ayşe", "Mutfak")          # as before without a number


def test_cost_tab_numbers_quotes_and_the_history_dialog(qt_app, tmp_path):
    from mobilya.ui.quote_history_dialog import QuoteHistoryDialog
    from tests.helpers import pdf_page_count
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        panel = window.quote_panel
        year = __import__("datetime").date.today().year
        assert f"T-{year}-0001" in panel.number_label.text()
        panel.customer.setText("Ayşe Yılmaz")
        panel.notes.setText("Montaj dahil")
        panel.export_quote_path(tmp_path / "teklif.pdf")
        assert pdf_page_count(tmp_path / "teklif.pdf")[0] >= 1
        assert [q.number for q in panel.history.quotes()] == [f"T-{year}-0001"]
        assert f"T-{year}-0002" in panel.number_label.text()
        panel.export_quote_path(tmp_path / "teklif.pdf")                       # the file exists: no number used
        assert len(panel.history.quotes()) == 1
        dialog = QuoteHistoryDialog(panel)
        assert dialog.table.rowCount() == 1 and dialog.table.item(0, 2).text() == "Ayşe Yılmaz"
        combo = dialog.table.cellWidget(0, 5)
        assert combo.currentText() == "taslak"
        combo.setCurrentIndex(combo.findData("sent"))
        assert panel.history.get(f"T-{year}-0001").status == "sent"
        dialog.table.selectRow(0)
        assert dialog.write_again(tmp_path / "yeniden.pdf")
        number = dialog.copy_selected(tmp_path / "kopya.pdf")
        assert number == f"T-{year}-0002" and (tmp_path / "kopya.pdf").is_file()
        assert dialog.table.rowCount() == 2
        dialog.prefix.setText("mk")
        dialog._prefix_changed()
        assert panel.prefix == "MK" and window.prefs.get("quote_prefix") == "MK"
        assert f"MK-{year}-0001" in dialog.next_label.text()
        panel.customer.setText("")
        row = next(r for r in range(dialog.table.rowCount()) if dialog.table.item(r, 0).text() == f"T-{year}-0001")
        dialog.table.selectRow(row)
        dialog.use_in_form()
        assert panel.customer.text() == "Ayşe Yılmaz" and panel.notes.text() == "Montaj dahil"
        dialog.close()
    finally:
        close(window)


# ------------------------------------------------------------------ 6 label field editor
def legacy_paint_label(painter, rect, label, options, k, logo=None):
    """paint_label exactly as stage E2 drew it (the default design must give the same pixels)."""
    from mobilya.i18n import tr
    from mobilya.ui.labels_pdf import INK, MUTED, _text, paint_band_diagram, paint_code128, paint_qr
    from mobilya.ui.qt import QRectF, Qt
    width, height = rect.width() / k, rect.height() / k
    scale = min(height / 38.1, width / 63.5) ** 0.5
    pad = max(1.5, height * 0.045)
    gap = 1.0
    qr_side = min(height - 2 * pad, width * 0.3) * (0.74 if height < 45 else 0.62)
    left = rect.left() + pad * k
    top = rect.top() + pad * k
    right_column = qr_side * k
    text_width = rect.width() - 2 * pad * k - right_column - gap * k
    bar_height = max(4.5, height * 0.17) * k
    qr_rect = QRectF(rect.right() - pad * k - right_column, top, right_column, right_column)
    paint_qr(painter, qr_rect, label.qr_text)
    company_height = (3.2 * k) if (options.company or logo is not None) else 0
    diagram = QRectF(qr_rect.left(), qr_rect.bottom() + gap * k, right_column,
                     rect.bottom() - pad * k - company_height - qr_rect.bottom() - gap * k)
    paint_band_diagram(painter, diagram, label, k)
    if company_height:
        brand = QRectF(qr_rect.left() - 6 * k, rect.bottom() - pad * k - company_height, right_column + 6 * k,
                       company_height)
        if options.company:
            _text(painter, brand, options.company, 5 * scale, color=MUTED, align=Qt.AlignmentFlag.AlignRight)
    lines = [
        (label.part_id or "—", 10.5 * scale, True, INK),
        (label.name, 7.5 * scale, True, INK),
        (" · ".join(bit for bit in (label.unit, label.project) if bit), 6 * scale, False, MUTED),
        (label.size_text + " mm", 8 * scale, True, INK),
        (label.material_text, 6 * scale, False, INK),
        (tr("{count} holes", count=label.holes) if label.holes else label.note or tr("no holes"), 6 * scale, False,
         MUTED),
    ]
    available = rect.bottom() - pad * k - bar_height - gap * k - top
    weights = sum(size for _, size, _, _ in lines)
    y = top
    for text, size, bold, color in lines:
        line_height = available * size / weights
        _text(painter, QRectF(left, y, text_width, line_height), text, size, bold, color)
        y += line_height
    if label.part_id:
        paint_code128(painter, QRectF(left, rect.bottom() - pad * k - bar_height, text_width, bar_height),
                      label.part_id)


def _labels():
    from mobilya.services.labels import cabinet_labels, solid_labels
    from mobilya.services.cutlist import from_model
    from mobilya.domain.solid.model import SolidFurniture
    from mobilya.domain.solid.stock import stock_rows
    from tests.helpers import fake_model
    rows = from_model(fake_model(Cabinet(door_count=2, back_type="groove")), "M1-D1")
    return cabinet_labels(rows, "Mutfak")[:8] + solid_labels(stock_rows(SolidFurniture(), "Masa", "M1-S1"), "")[:3]


def test_the_standard_design_prints_the_label_of_stage_e2(qt_app, monkeypatch):
    from mobilya.services.labels import LAYOUTS, LabelOptions
    from mobilya.ui import labels_pdf
    for key in ("a4_3x7", "a4_2x7", "roll_100x50", "roll_80x40"):
        for company in ("", "Usta Mobilya"):
            options = LabelOptions(LAYOUTS[key], company)
            for label in _labels():
                new = labels_pdf.label_image(label, options, 6.0)
                with monkeypatch.context() as patch:
                    patch.setattr(labels_pdf, "paint_label", legacy_paint_label)
                    old = labels_pdf.label_image(label, options, 6.0)
                assert new == old, (key, company, label.part_id)


def test_label_design_lines_order_sizes_and_json():
    from mobilya.services.labels import LabelDesign, design_presets
    label = _labels()[0]
    design = LabelDesign()
    assert [text for text, *_ in design.lines(label)][:2] == [label.part_id, label.name]
    changed = design.moved("size", -2).with_field("unit", shown=False).with_field("part_id", size="large")
    lines = changed.lines(label)
    assert [text for text, *_ in lines][:2] == [label.part_id, label.size_text + " mm"]
    assert lines[0][1] == pytest.approx(10.5 * 1.35) and len(lines) == 5
    assert changed.moved("part_id", -1) == changed                                    # already first
    assert LabelDesign.from_json(changed.to_json()) == changed
    assert LabelDesign.from_json(None) == LabelDesign() and LabelDesign.from_json({"fields": "x"}) == LabelDesign()
    odd = LabelDesign.from_json({"fields": [{"key": "size", "size": "huge"}, {"key": "size"}, {"key": "bogus"}],
                                 "qr": False})
    assert [f.key for f in odd.fields][0] == "size" and odd.fields[0].size == "normal" and len(odd.fields) == 6
    assert not odd.qr and odd.barcode
    assert set(design_presets()) == {"standard", "large", "plain"}


def test_designs_change_the_printed_label(qt_app, tmp_path):
    from dataclasses import replace
    from mobilya.services.labels import LAYOUTS, LabelOptions, design_presets
    from mobilya.ui.labels_pdf import label_image, write_labels_pdf
    from tests.helpers import pdf_page_count
    label = _labels()[0]
    standard = label_image(label, LabelOptions(LAYOUTS["a4_3x7"]), 6.0)
    images = {}
    for key, (_, design) in design_presets().items():
        options = LabelOptions(LAYOUTS["a4_3x7"], "Atölye", design=design)
        images[key] = label_image(label, options, 6.0)
        path = write_labels_pdf(_labels(), tmp_path / f"{key}.pdf", options)
        assert pdf_page_count(path)[0] == 1
    assert images["large"] != standard and images["plain"] != standard
    # Nothing at all on the right and no barcode: the text has the whole label.
    bare = replace(LabelOptions(LAYOUTS["a4_3x7"]).design, barcode=False, qr=False, band=False, company=False)
    label = replace(label, name="Sol yan panel, uzun bir adla yazılmış bir parça adı, devamı da var, daha da uzun")
    image = label_image(label, LabelOptions(LAYOUTS["a4_3x7"], design=bare), 6.0)
    dark = [x for x in range(image.width()) for y in range(image.height()) if image.pixelColor(x, y).lightness() < 200]
    assert max(dark) > image.width() * 0.85                      # the long name runs over the empty right column


def test_label_fields_dialog_saves_the_design(qt_app, tmp_path):
    from mobilya.services.labels import LabelDesign
    from mobilya.ui.label_design_dialog import LabelDesignDialog
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        panel = window.production
        assert panel.label_design == LabelDesign() and panel.design_button.text() == "Etiket alanları…"
        dialog = LabelDesignDialog(panel.label_design, panel.label_options())
        before = dialog.preview.pixmap().toImage()
        dialog.field_boxes["holes"].setChecked(False)
        dialog.size_boxes["part_id"].setCurrentIndex(dialog.size_boxes["part_id"].findData("large"))
        dialog.show_design(dialog.design.moved("size", -2))
        dialog.graphics["band"].setChecked(False)
        assert dialog.preview.pixmap().toImage() != before
        design = dialog.design
        assert [f.key for f in design.fields][:3] == ["part_id", "size", "name"]
        assert not design.band and not next(f for f in design.fields if f.key == "holes").shown
        dialog.preset.setCurrentIndex(dialog.preset.findData("plain"))
        assert not dialog.design.barcode and dialog.field_boxes["unit"].isChecked() is False
        dialog.show_design(design)
        dialog.close()
        panel.set_label_design(design)
        assert panel.label_options().design == design
    finally:
        close(window)
    again = make_window(tmp_path)
    try:
        assert again.production.label_design == design                     # kept for next time
    finally:
        close(again)


# ------------------------------------------------------------------ 7 labour calibration
def _work():
    from mobilya.services.labour import project_work
    from mobilya.services.project import analyze
    from tests.test_stage_e4 import models, priced_catalog
    return project_work(analyze(models(), priced_catalog()))


def _filled(rows, measured: dict[str, str]) -> str:
    """A time sheet as the workshop gives it back (semicolons, decimal commas, Excel's BOM)."""
    import csv
    import io
    from mobilya.services.labour_calibration import FIELDS
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=FIELDS, delimiter=";")
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, "measured_min": measured.get(row["operation"], "")})
    return "﻿" + stream.getvalue()


def test_time_sheet_rows_and_file(tmp_path):
    from mobilya.services.labour import LabourSettings, labour_lines
    from mobilya.services.labour_calibration import timesheet_rows, write_timesheet
    work = _work()
    settings = LabourSettings()
    rows = timesheet_rows(work, settings, "Mutfak")
    lines = {line.operation: line for line in labour_lines(work, settings)}
    assert [r["operation"] for r in rows] == list(lines)
    for row in rows:
        assert float(row["estimated_min"].replace(",", ".")) == pytest.approx(lines[row["operation"]].minutes,
                                                                             abs=0.05)
        assert float(row["setup_min"].replace(",", ".")) == settings.setup[row["operation"]]
        assert row["measured_min"] == ""
    path = write_timesheet(rows, tmp_path / "zaman.csv")
    text = (tmp_path / "zaman.csv").read_text(encoding="utf-8-sig")
    # Quality round (U12): the columns are named in the session's language (Turkish here); both are read back.
    assert text.splitlines()[0] == "proje;işlem;işlem_adı;tahmini_dk;hazırlık_dk;katsayı;ölçülen_dk;not"
    assert "Ebatlama" in text
    with pytest.raises(FurnitureError):
        write_timesheet(rows, tmp_path / "zaman.csv")
    assert path.endswith("zaman.csv")


def test_measured_times_are_read_in_any_usual_form():
    from mobilya.services.labour_calibration import read_measurements
    text = ("Operation,Estimated_min,Setup_min,Measured_min\n"
            "ebatlama,\"100,0\",15,\"140,5\"\n"
            "Montaj,200,0,\n"                       # not measured: skipped quietly
            "boyama,50,0,60\n"                      # unknown operation
            "drilling,abc,0,30\n"                   # not a number
            "banding,0,0,30\n")                     # nothing to compare with
    found, problems = read_measurements(text, "a.csv")
    assert [(m.operation, m.base, m.setup, m.measured) for m in found] == [("cutting", 100.0, 15.0, 140.5)]
    assert [p.split(":")[1] for p in problems] == ["4", "5", "6"]
    assert "boyama" in problems[0]
    with pytest.raises(FurnitureError):
        read_measurements("operation;minutes\ncutting;10\n", "b.csv")
    found, _ = read_measurements("operation\testimated_min\tfactor\tmeasured_min\nassembly\t120\t1,5\t1.234,5\n")
    assert found[0].base == pytest.approx(80.0) and found[0].measured == pytest.approx(1234.5)


def test_factors_are_suggested_compared_and_only_applied_when_chosen(tmp_path):
    from mobilya.services.labour import LabourSettings, labour_lines
    from mobilya.services.labour_calibration import read_files, suggest, timesheet_rows, apply
    work = _work()
    settings = LabourSettings()
    rows = {r["operation"]: r for r in timesheet_rows(work, settings, "Mutfak")}
    base = {op: float(r["estimated_min"].replace(",", ".")) for op, r in rows.items()}
    setup = {op: float(r["setup_min"].replace(",", ".")) for op, r in rows.items()}
    # Job 1: cutting takes 30 % longer than estimated; assembly as estimated.
    first = {"cutting": f"{base['cutting'] * 1.3 + setup['cutting']:.1f}".replace(".", ","),
             "assembly": f"{base['assembly'] + setup['assembly']:.1f}"}
    (tmp_path / "is1.csv").write_text(_filled(timesheet_rows(work, settings, "İş 1"), first), encoding="utf-8")
    # Job 2, after a first calibration (cutting × 1.2): the factor in the sheet is taken into account.
    earlier = apply(settings, {"cutting": 1.2})
    second = {"cutting": f"{base['cutting'] * 1.3 + setup['cutting']:.1f}"}
    (tmp_path / "is2.csv").write_text(_filled(timesheet_rows(work, earlier, "İş 2"), second).lstrip("﻿"),
                                      encoding="cp1254")                # an older Turkish Excel
    measurements, problems = read_files([tmp_path / "is1.csv", tmp_path / "is2.csv"])
    assert not problems and len(measurements) == 3
    calibration = suggest(measurements, settings)
    by_op = {s.operation: s for s in calibration.suggestions}
    assert set(by_op) == {"cutting", "assembly"}
    assert by_op["cutting"].factor == pytest.approx(1.3, abs=0.01) and by_op["cutting"].rows == 2
    assert by_op["assembly"].factor == pytest.approx(1.0, abs=0.01)
    assert abs(by_op["cutting"].error_after) < abs(by_op["cutting"].error_before)
    assert calibration.total_error(after=True) < calibration.total_error(after=False)
    # Nothing changes until the user accepts, and only what was accepted.
    assert settings.factors["cutting"] == 1.0
    accepted = apply(settings, {"cutting": by_op["cutting"].factor})
    assert accepted.factors["cutting"] == pytest.approx(1.3, abs=0.01) and accepted.factors["assembly"] == 1.0
    lines = {line.operation: line for line in labour_lines(work, accepted)}
    plain = {line.operation: line for line in labour_lines(work, settings)}
    assert lines["cutting"].minutes == pytest.approx(plain["cutting"].minutes * accepted.factors["cutting"])
    assert lines["assembly"].minutes == plain["assembly"].minutes
    # Stored with the prices; a settings file without factors stays as it was.
    assert LabourSettings.from_json(accepted.to_json()) == accepted and "factors" not in settings.to_json()
    assert LabourSettings.from_json({"factors": {"cutting": 50, "banding": -1}}).factors["cutting"] == 1.0
    wild = suggest([replace(measurements[0], measured=measurements[0].base * 40)], settings)
    assert wild.suggestions[0].factor == 5.0 and wild.suggestions[0].clamped


def test_quote_follows_the_accepted_factors():
    from mobilya.services.labour import LabourSettings, build_quote, quote_items
    from mobilya.services.labour_calibration import apply
    from mobilya.services.project import analyze
    from tests.test_stage_e4 import models, priced_catalog
    catalog = priced_catalog()
    analysis = analyze(models(), catalog)
    items, material, unpriced = quote_items(analysis, catalog)
    work = _work()
    plain = build_quote(items, work, LabourSettings(), material, "TL", unpriced)
    slower = build_quote(items, work, apply(LabourSettings(), {"assembly": 1.5}), material, "TL", unpriced)
    assert slower.labour > plain.labour and sum(i.price for i in slower.items) == pytest.approx(slower.net)


def test_cost_tab_time_sheet_and_calibration(qt_app, tmp_path):
    from mobilya.services.labour import LabourSettings
    from mobilya.ui.calibration_dialog import CalibrationDialog
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        panel = window.quote_panel
        assert panel.timesheet_button.isEnabled() and "zaman çizelgesine" in panel.factor_label.text()
        panel.export_timesheet_path(tmp_path / "zaman.csv")
        text = (tmp_path / "zaman.csv").read_text(encoding="utf-8-sig")
        lines = text.splitlines()
        cutting = next(i for i, line in enumerate(lines) if line.split(";")[1] == "cutting")
        bits = lines[cutting].split(";")
        bits[6] = str(round(float(bits[3].replace(",", ".")) * 2 + float(bits[4].replace(",", "."))))
        lines[cutting] = ";".join(bits)
        (tmp_path / "dolu.csv").write_text("\n".join(lines), encoding="utf-8")
        seen = {}

        def refuse(calibration, settings):
            seen["dialog"] = CalibrationDialog(calibration, settings)
            return None
        assert not panel.calibrate([tmp_path / "dolu.csv"], refuse)
        dialog = seen["dialog"]
        assert dialog.table.rowCount() == 1 and dialog.ticks["cutting"].isChecked()
        assert "Ebatlama" == dialog.table.item(0, 1).text() and "× 2" in dialog.table.item(0, 6).text()
        assert panel.settings.factors["cutting"] == 1.0                      # refused: nothing changed
        before = panel.quote.labour
        assert panel.calibrate([tmp_path / "dolu.csv"], lambda c, s: CalibrationDialog(c, s).result_settings())
        assert panel.settings.factors["cutting"] == pytest.approx(2.0, abs=0.01)
        assert panel.quote.labour > before and "Ebatlama × 2" in panel.factor_label.text()
        dialog.ticks["cutting"].setChecked(False)
        assert not dialog.apply_button.isEnabled()
        window.save_prices()
        dialog.close()
    finally:
        close(window)
    again = make_window(tmp_path)
    try:
        assert LabourSettings.from_json(again.catalog.labour).factors["cutting"] == pytest.approx(2.0, abs=0.01)
    finally:
        close(again)


# ------------------------------------------------------------------ 8 3D views on the drawing sheets
def test_a_box_shows_three_shaded_faces_and_nearer_boxes_are_painted_later():
    from mobilya.services.pictorial import box, picture
    single = picture([box((0, 0, 0), (100, 50, 30), (0.8, 0.6, 0.4))])
    assert len(single.polygons) == 3                           # top, front and right side
    fills = sorted({p.fill for p in single.polygons}, key=sum, reverse=True)
    assert fills[0] == pytest.approx((0.8, 0.6, 0.4)) and sum(fills[1]) > sum(fills[2])   # top, front, side
    assert all(all(p.edges) for p in single.polygons)            # sharp edges are drawn
    back = box((0, 100, 0), (100, 150, 30), (0.1, 0.1, 0.9), key="back")
    front = box((0, 0, 0), (100, 50, 30), (0.9, 0.1, 0.1), key="front")
    for order in ([back, front], [front, back]):
        polygons = picture(order).polygons
        reds = [i for i, p in enumerate(polygons) if p.fill[0] > p.fill[2]]
        blues = [i for i, p in enumerate(polygons) if p.fill[2] > p.fill[0]]
        assert min(reds) > max(blues)                          # the front box is painted over the back box


def test_every_template_is_painted_in_a_correct_order():
    from mobilya.domain.presets import PRESETS
    from mobilya.domain.solid.presets import SOLID_PRESETS
    from mobilya.services.pictorial import (
        cabinet_direction, cabinet_solids, ordering_problems, picture, solid_solids,
    )
    from tests.test_stage_e1 import CONFIGURATIONS
    configs = CONFIGURATIONS + [dict(width=900, height=820, depth=560, worktop_thickness=38, cutout="sink",
                                     door_count=2, base_type="legs", plinth_height=100),
                                dict(corner_type="l_shape", corner_side="left", width=900, corner_width=900,
                                     door_count=2, shelf_count=2, height=820, depth=560)]
    assert len(configs) > len(PRESETS)
    for config in configs:
        cabinet = Cabinet(**config)
        for fronts in (True, False):
            solids = cabinet_solids(cabinet, fronts)
            assert not ordering_problems(solids, cabinet_direction(cabinet)), (config, fronts)
            assert picture(solids, cabinet_direction(cabinet)).polygons
    for preset in SOLID_PRESETS:
        solids = solid_solids(preset.furniture())
        assert not ordering_problems(solids), preset.key
    # An L corner unit is seen from its open side: from the other side its panels overlap in a ring.
    corner = Cabinet(**CONFIGURATIONS[13])
    assert corner.corner_type == "l_shape" and cabinet_direction(corner)[0] < 0
    assert ordering_problems(cabinet_solids(corner), (1, -1, 1))


def test_the_pictures_show_what_the_workshop_needs():
    from mobilya.domain.solid.presets import PRESETS_BY_KEY
    from mobilya.services.pictorial import cabinet_solids, picture, solid_solids
    cabinet = Cabinet(width=800, door_count=2, drawer_count=1, drawer_height=150, drawer_position="top", base_type="legs",
                      plinth_height=100, worktop_thickness=38, cutout="hob")
    closed = {s.key for s in cabinet_solids(cabinet)}
    opened = {s.key for s in cabinet_solids(cabinet, fronts=False)}
    fronts = {p.role for p in cabinet.parts() if p.group == "front"}
    assert fronts <= closed and not fronts & opened
    assert any(k.startswith("door_1::") for k in closed) and not any(k.startswith("door_1::") for k in opened)
    assert {"worktop", "cutout"} <= closed and any(k.startswith("base::leg") for k in opened)
    # Solid wood: tenons stay hidden in their mortises; turned legs are smooth, tapered legs taper.
    table = PRESETS_BY_KEY["dining_table_4"].furniture()
    aprons = [s for s in solid_solids(table) if s.key.startswith("apron_front:")]
    assert len(aprons) == 1 and aprons[0].high[0] - aprons[0].low[0] < table.length
    turned = PRESETS_BY_KEY["farmhouse_table"].furniture()
    leg = [s for s in solid_solids(turned) if s.key.startswith("leg_fl:")]
    polygons = picture(leg).polygons
    assert any(not all(p.edges) for p in polygons)             # no lines between the facets of a round leg
    tapered = PRESETS_BY_KEY["work_table"].furniture()
    leg = [s for s in solid_solids(tapered) if s.key.startswith("leg_fl:")]
    faces = [f for s in leg for f in s.faces if f.normal[2] < -0.99]
    foot = min(faces, key=lambda f: f.points[0][2])
    assert max(p[0] for p in foot.points) - min(p[0] for p in foot.points) == pytest.approx(tapered.foot_size)
    assert tapered.foot_size < tapered.leg_size                   # narrower at the foot


def _paint_sheets(kind):
    from mobilya.ui.qt import QColor, QImage, QPainter
    image = QImage(1123, 794, QImage.Format.Format_ARGB32)        # A4 landscape at 96 dpi
    image.fill(QColor("white"))
    painter = QPainter(image)
    try:
        if kind == "cabinet":
            from mobilya.ui.drawing_pdf import DrawingSheet, _paint_sheet
            from tests.test_stage_e1 import CONFIGURATIONS
            for index, config in enumerate(CONFIGURATIONS, 1):
                for inside in (True, False):
                    yield config, _paint_sheet(painter, DrawingSheet(f"Dolap {index}", Cabinet(**config), 0.0,
                                                                     f"M1-D{index}"), "Mutfak", index, 9, inside)
        else:
            from mobilya.domain.solid.presets import SOLID_PRESETS
            from mobilya.domain.solid.species import DEFAULT_SPECIES, find_species
            from mobilya.ui.solid_pdf import SolidSheet, _paint_sheet
            for index, preset in enumerate(SOLID_PRESETS, 1):
                spec = preset.furniture()
                yield preset.key, _paint_sheet(painter, SolidSheet(preset.key, spec,
                                                                   find_species(DEFAULT_SPECIES, spec.species),
                                                                   f"M1-S{index}"), "Proje", index, 9)
    finally:
        painter.end()


def _overlap(a, b) -> bool:
    return a.intersected(b).width() > 0.5 and a.intersected(b).height() > 0.5


@pytest.mark.parametrize("kind", ["cabinet", "solid"])
def test_nothing_overlaps_on_any_drawing_sheet(qt_app, kind):
    from mobilya.ui.drawing_pdf import _border
    border = _border()
    sheets = 0
    for name, drawn in _paint_sheets(kind):
        sheets += 1
        boxes = [("view", r) for r in drawn["views"]] + [("pictorial", drawn["pictorial"]), ("block", drawn["block"]),
                                                         ("notes", drawn["notes"])]
        boxes += [(key, drawn[key]) for key in ("inside", "detail") if key in drawn]
        for index, (first, a) in enumerate(boxes):
            assert border.contains(a), (name, first)
            for second, b in boxes[index + 1:]:
                assert not _overlap(a, b), (name, first, second)
        assert drawn["pictorial"].contains(drawn["picture"]) and drawn["picture"].width() > 50
    assert sheets >= 13


def test_drawing_pdfs_have_the_3d_view_and_keep_their_scale(qt_app, tmp_path):
    from mobilya.domain.presets import PRESETS
    from mobilya.ui.drawing_pdf import DrawingSheet, sheet_layout, view_area, choose_scale, write_drawing_pdf
    from tests.helpers import pdf_page_count
    path = write_drawing_pdf([DrawingSheet("A", Cabinet(door_count=1)), DrawingSheet("B", Cabinet())],
                             tmp_path / "cizim.pdf", "Mutfak", inside_view=False, part_sheets=False)
    assert pdf_page_count(path) == (2, True)
    # The views keep the largest scale that leaves the 3D column at least 55 mm wide.
    for preset in PRESETS:
        cabinet = preset.cabinet()
        layout = sheet_layout(cabinet)
        full = view_area()
        denominator = choose_scale(cabinet, layout["views"].width(), layout["views"].height())
        assert denominator == choose_scale(cabinet, full.width(), full.height(), 55 * 96 / 25.4 + 16)
        assert layout["pictorial"].width() >= 55 * 96 / 25.4 - 0.5
        assert ("inside" in layout) == any(p.group == "front" for p in cabinet.parts())


def test_drawing_pdf_has_a_sheet_for_every_part(qt_app, tmp_path):
    """After the cabinet's sheet, one per part: three views that fit apart, the 3D view, barcode and QR code."""
    from mobilya.ui.drawing_pdf import DrawingSheet, _paint_part_sheet, part_ids, write_drawing_pdf
    from mobilya.ui.qt import QImage, QPainter
    from tests.helpers import pdf_page_count
    cabinet = Cabinet(door_count=2, shelf_count=2)
    sheet = DrawingSheet("A", cabinet, code="M1-D1")
    parts = cabinet.parts()
    path = write_drawing_pdf([sheet], tmp_path / "parcalar.pdf", "Mutfak")
    assert pdf_page_count(path) == (1 + len(parts), True)
    ids = part_ids(sheet)
    assert len(set(ids.values())) == len(parts) and all(i.startswith("M1-D1-") for i in ids.values())
    image = QImage(1123, 794, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    try:
        for part in parts:
            drawn = _paint_part_sheet(painter, sheet, part, ids[part.role], None, "Mutfak", 2, 9)
            front, side, top = drawn["views"]
            assert not front.intersects(side) and not front.intersects(top), part.role
            assert all(drawn["border"].contains(v) for v in drawn["views"]) and drawn["coded"]
            assert drawn["qr"].top() > drawn["barcode"].bottom() and drawn["pictorial"].bottom() < drawn["barcode"].top()
            assert not drawn["pictorial"].intersects(side)
    finally:
        painter.end()


def test_part_sheet_front_is_the_large_face_and_shows_the_holes(qt_app):
    """Whatever way a board sits in the cabinet, its front view is the face (never the edge); its holes are drawn."""
    from mobilya.domain.drilling import drilling_plan
    from mobilya.ui.drawing_pdf import DrawingSheet, _paint_part_sheet, _part_spans
    from mobilya.ui.qt import QImage, QPainter
    cabinet = Cabinet(door_count=2, shelf_count=2)
    plan = drilling_plan(cabinet)
    sheet = DrawingSheet("A", cabinet, code="M1-D1")
    image = QImage(1123, 794, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    try:
        for part in cabinet.parts():
            front, side, top = _part_spans(part)
            thickness = part.cut_dimensions[2]
            assert sorted(front) == sorted(part.cut_dimensions[:2]), part.role
            assert side[0] == thickness and top[1] == thickness, part.role
            drawn = _paint_part_sheet(painter, sheet, part, "M1-D1-01", None, "", 2, 9, plan)
            assert sum(drawn["holes"]) == 3 * len(plan.for_role(part.role)), part.role
        assert len(plan.for_role("left")) > 0
    finally:
        painter.end()


def test_drawing_tab_option_for_the_view_without_fronts(qt_app, tmp_path):
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        load(window)
        assert window.drawing_inside.isChecked()
        window.drawing_inside.setChecked(False)
        window.export_drawing_path(tmp_path / "cizim.pdf")
        assert (tmp_path / "cizim.pdf").is_file()
    finally:
        close(window)
    again = make_window(tmp_path)
    try:
        assert not again.drawing_inside.isChecked()               # remembered
    finally:
        close(again)


def test_techdraw_page_layout_keeps_the_views_apart():
    import itertools
    from mobilya.cad.techdraw import TITLE_BLOCK, choose_scale, page_layout

    def hit(a, b) -> bool:
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
    for width, height, depth in itertools.product((300, 600, 1200, 2400, 4000), (300, 820, 2200), (300, 560, 900, 3000)):
        layout = page_layout(width, height, depth)
        rects = {key: layout[key] for key in ("front", "top", "side", "isometric")}
        for (a, ra), (b, rb) in itertools.combinations(list(rects.items()) + [("title", TITLE_BLOCK)], 2):
            assert not hit(ra, rb), (width, height, depth, a, b)
        for key, (x0, y0, x1, y1) in rects.items():
            assert 10 <= x0 and 10 <= y0 and x1 <= 410 and y1 <= 287, (width, height, depth, key)
        assert layout["scale"][0] == choose_scale(width, height, depth)


def test_notes_shrink_then_shorten_to_fit_their_box(qt_app):
    from mobilya.ui.drawing_pdf import paint_notes
    from mobilya.ui.qt import QColor, QImage, QPainter, QRectF
    image = QImage(500, 160, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    try:
        box = QRectF(10, 10, 480, 70)
        few = paint_notes(painter, box, ["Gövde Suntalam 18 mm."])
        many = paint_notes(painter, box, ["Uzun bir not satırı, bir de devamı var. " * 2] * 12)
    finally:
        painter.end()
    assert box.contains(few) and box.adjusted(-1, -1, 1, 1).contains(many)
