"""December 2026: one DXF per sheet of the router plan, every part in its place."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services.drilling_export import DrilledCabinet, export_cnc
from mobilya.services.machining import DEFAULT_PROFILE
from mobilya.services.materials import load_catalog
from mobilya.services.overrides import change
from mobilya.services.sheet_cnc import entry_rows, part_sources, sheet_plan
from tests.helpers import ROOT_CATALOG

NOTCH = "notch corner=S1L2 length=100 width=60"


def _outlines(path):
    """The closed outlines of a drawing, each a list of points."""
    lines = path.read_text(encoding="ascii").split("\n")
    pairs = list(zip(lines[::2], lines[1::2]))
    found, current, kind, layer = [], None, "", ""
    for code, value in pairs:
        if code == "0":
            kind = value
            if value == "SEQEND" and current is not None:
                found.append(current)
                current = None
        elif code == "8":
            layer = value
            if kind == "POLYLINE":
                current = [] if layer == "OUTLINE" else None
        elif kind == "VERTEX" and current is not None and code in ("10", "20"):
            current.append(float(value))
    return [list(zip(o[::2], o[1::2])) for o in found]


def _entities(path):
    """[(type, {code: value}), …] of the drawing's entities."""
    lines = path.read_text(encoding="ascii").split("\n")
    found = []
    for code, value in zip(lines[::2], lines[1::2]):
        if code == "0":
            found.append((value, {}))
        elif found:
            found[-1][1][code] = value
    return found


def _area(points):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


def _box(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _entry():
    cabinet = change(P["kitchen_base"].cabinet(), [("left", "shape", NOTCH)])
    return DrilledCabinet.of("Dolap 1", cabinet, code="M1-D1")


def test_every_sheet_has_a_drawing_with_every_part_in_its_place(tmp_path):
    entry, catalog = _entry(), load_catalog(ROOT_CATALOG)
    result = export_cnc([entry], tmp_path / "cnc", None, ("sheet_dxf",), catalog=catalog, project_code="M1")
    plan, _ = sheet_plan(entry_rows([entry]), catalog, DEFAULT_PROFILE, part_sources([entry]), "M1")
    files = sorted((tmp_path / "cnc").glob("*.dxf"))
    assert [f.stem for f in files] == sorted(s.stem for s in plan.sheets) and result.files == len(files) >= 2
    seen = 0
    for sheet in plan.sheets:
        path = tmp_path / "cnc" / f"{sheet.stem}.dxf"
        outlines = _outlines(path)
        assert len(outlines) == len(sheet.parts)
        entities = _entities(path)
        for part, points in zip(sheet.parts, outlines):
            assert _box(points) == pytest.approx(part.rect, abs=0.01)
            notch = 100 * 60 if part.part_id.endswith("-01") else 0
            assert _area(points) == pytest.approx(part.area - notch, abs=120)      # the band is off the notch's sides
            seen += bool(notch)
        boxes = [_box(points) for points in outlines]
        for i, a in enumerate(boxes):                                              # the cutter fits between them
            assert a[0] > 0 and a[1] > 0 and a[2] < sheet.length and a[3] < sheet.width
            for b in boxes[i + 1:]:
                assert max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3]) >= plan.gap - 0.01
        bores = [b for part in sheet.parts for b in part.bores]
        circles = [e for kind, e in entities if kind == "CIRCLE"]
        assert len(circles) == len(bores) + sum(bool(b.counter_diameter) for b in bores)
        layers = {e.get("8") for _, e in entities}
        assert {"SHEET", "OUTLINE", "LABEL"} <= layers
        assert {e["1"] for kind, e in entities if kind == "TEXT"} >= {part.part_id for part in sheet.parts}
    assert seen == 1
    text = (tmp_path / "cnc" / "README.txt").read_text(encoding="utf-8")
    assert all(f"{s.stem}.dxf" in text for s in plan.sheets) and "SHEET" in text


def test_the_programs_and_the_drawings_are_of_the_same_sheets(tmp_path):
    catalog = load_catalog(ROOT_CATALOG)
    result = export_cnc([_entry()], tmp_path / "cnc", None, ("sheet", "sheet_dxf"), catalog=catalog, project_code="M1")
    programs = {p.stem for p in (tmp_path / "cnc").glob("*.nc")}
    assert programs == {s.stem for s in result.sheets} == {p.stem for p in (tmp_path / "cnc").glob("*.dxf")}


def test_a_sheet_is_drawn_as_the_machine_profile_places_it(tmp_path):
    from dataclasses import replace
    catalog = load_catalog(ROOT_CATALOG)
    export_cnc([_entry()], tmp_path / "mm", None, ("sheet_dxf",), catalog=catalog, project_code="M1")
    export_cnc([_entry()], tmp_path / "inch", replace(DEFAULT_PROFILE, units="inch", origin="top_right"),
               ("sheet_dxf",), catalog=catalog, project_code="M1")
    for path in (tmp_path / "mm").glob("*.dxf"):
        ours, theirs = _outlines(path), _outlines(tmp_path / "inch" / path.name)
        assert [_area(o) / 25.4 ** 2 for o in ours] == pytest.approx([_area(o) for o in theirs], rel=1e-3)


def test_a_design_on_the_face_lying_up_is_drawn_and_one_underneath_is_named(tmp_path):
    from dataclasses import replace
    from mobilya.domain.formniture_link import DesignCut
    from mobilya.services.machining import FaceJob, Profile
    from mobilya.services.sheet_cnc import LeftOut, SheetPart, _Source
    from mobilya.services.sheet_dxf import drawn_part
    cut = DesignCut("line", ((100.0, 50.0, 0.5), (300.0, 50.0, 0.0)), False, "V90", 3.0)
    job = FaceJob("", "D1", "", 400, 200, 18, "MDF", True, band=(1, 1, 1, 1), designs=(cut,),
                  profiles=(Profile("chamfer", 0, 0, 400, 3, 3),))
    source = _Source("", True, job, ())
    notes = (LeftOut("design", 2), LeftOut("profile", 1))
    flat = drawn_part(SheetPart("D1", "Door", 10, 20, 398, 198, left_out=notes), source)
    assert [v[:2] for v in flat.designs[0].vertices] == [(109, 69), (309, 69)] and flat.designs[0].vertices[0][2] == 0.5
    assert [(n.kind, n.count) for n in flat.left_out] == [("design", 1)]             # the other one is underneath
    turned = drawn_part(SheetPart("D1", "Door", 10, 20, 198, 398, rotated=True), source)
    (ax, ay, _), (bx, by, _) = turned.designs[0].vertices
    assert ax == bx and by - ay == 200                                               # turned with its part
    p = turned.profiles[0]
    assert (p.x0, p.x1, p.y0, p.y1) == (206, 208, 20, 418)                           # along its edge, at the saw size
    missing = drawn_part(SheetPart("D1", "Door", 10, 20, 300, 198), replace(source))  # another size: only cut out
    assert not missing.designs and len(missing.outline) == 4


def test_every_output_has_its_words():
    from mobilya.ui.cnc_dialog import MAIN, main_texts
    from mobilya.ui.output_summary import FORMAT_ORDER, format_names, format_texts
    from mobilya.services.drilling_export import FORMATS
    assert set(MAIN) == set(main_texts()) and "sheet_dxf" in MAIN
    assert set(FORMAT_ORDER) == set(FORMATS) == set(format_names()) == set(format_texts())
