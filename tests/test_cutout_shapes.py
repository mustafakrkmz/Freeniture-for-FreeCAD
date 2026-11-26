"""November 2026: round and elliptic worktop cut-outs (a round sink, an oval one, a round hob).

A curved cut-out lies in the box a rectangular one would take (every edge, joint and partition check measures that
box); the 3D tool, the plan drawings, the CNC outputs (G-code, sheet programs, woodWOP MPR, DXF, SVG) and the notes
follow its shape. The default stays the rectangle and every output of a rectangular cut-out is unchanged.
"""
import math
import re
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet, ellipse_points
from mobilya.domain.hardware import drilling_notes
from mobilya.domain.layout import worktop_joints, worktop_pieces
from mobilya.i18n import tr
from mobilya.services.drilling_export import job_dxf, read_dxf_entities
from mobilya.services.gcode import generate, validate
from mobilya.services.machining import DEFAULT_PROFILE, worktop_jobs
from mobilya.services.project import next_position
from mobilya.services.svg_preview import job_svg
from mobilya.services.woodwop import part_sides, write_mpr
from mobilya.services.woodwop_check import check_part, operations, read_mpr, syntax_problems, truths
from tests.helpers import model_at
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)
from tests.test_stage_e3 import PROFILES

BASE = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)


def _models(*specs):
    models = []
    for index, spec in enumerate(specs):
        model = model_at(spec, 0, label=f"Alt {index + 1}")
        model["placement"] = next_position(models, spec, 0.0)
        model["name"] = "Cabinet" + (f"{index:03d}" if index else "")
        models.append(model)
    return models


def _kitchen():
    return _models(Cabinet(width=600, door_count=1, **BASE),
                   Cabinet(width=800, door_count=2, cutout="sink", cutout_shape="round", cutout_width=450, **BASE),
                   Cabinet(width=900, door_count=2, cutout="sink", cutout_shape="ellipse", cutout_width=620,
                           cutout_depth=440, **BASE),
                   Cabinet(width=900, door_count=2, cutout="hob", cutout_width=560, cutout_depth=490, **BASE))


def _jobs():
    pieces = worktop_pieces(_kitchen())
    return pieces, worktop_jobs(pieces, worktop_joints(pieces), "M1")


# ---------------------------------------------------------------------- the cabinet
def test_round_cutout_is_as_deep_as_wide_and_no_cutout_is_a_rectangle():
    spec = Cabinet(width=800, cutout="sink", cutout_shape="round", cutout_width=450, cutout_depth=300, **BASE)
    assert spec.cutout_depth == 450 and spec.cutout_curved
    x0, x1, y0, y1 = spec.cutout_outline()
    assert x1 - x0 == pytest.approx(450) and y1 - y0 == pytest.approx(450)
    assert Cabinet(cutout_shape="round").cutout_shape == "rect"          # without a cut-out
    assert not Cabinet(width=800, cutout="sink", **BASE).cutout_curved    # the default


def test_shape_and_ellipse_proportion_are_checked():
    with pytest.raises(ValueError):
        Cabinet(width=800, cutout="sink", cutout_shape="star", **BASE)
    with pytest.raises(ValueError):
        Cabinet(width=1000, cutout="sink", cutout_shape="ellipse", cutout_width=900, cutout_depth=200, **BASE)
    Cabinet(width=1000, cutout="sink", cutout_shape="ellipse", cutout_width=800, cutout_depth=200, **BASE)


def test_the_edge_distance_is_measured_to_the_box_round_the_curve():
    with pytest.raises(ValueError):     # 560 + 18 + 20 = 598 deep worktop: at most 498 deep, round or not
        Cabinet(width=800, cutout="sink", cutout_shape="round", cutout_width=500, **BASE)
    Cabinet(width=800, cutout="sink", cutout_shape="round", cutout_width=490, **BASE)


def test_ellipse_points_lie_on_the_curve_anticlockwise():
    points = ellipse_points(10.0, 20.0, 300.0, 200.0, 0.0, 0.05)
    assert len(points) % 4 == 0 and points[0] == (310.0, 20.0)
    assert all(abs(((x - 10) / 300) ** 2 + ((y - 20) / 200) ** 2 - 1) < 1e-4 for x, y in points)
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2
    assert area > 0 and area == pytest.approx(math.pi * 300 * 200, rel=1e-3)
    inner = ellipse_points(0.0, 0.0, 300.0, 200.0, 6.0, 0.05)        # a 12 mm cutter's centre inside it
    assert inner[0] == (294.0, 0.0) and inner[len(inner) // 4] == pytest.approx((0.0, 194.0), abs=1e-3)


def test_notes_name_the_shape():
    spec = Cabinet(width=800, cutout="sink", cutout_shape="round", cutout_width=450, **BASE)
    text = " ".join(drilling_notes(spec))
    assert tr("{shape} {kind}", shape=tr("Round"), kind=tr("Sink").lower()).lower() in text


# ---------------------------------------------------------------------- the worktop and its outputs
def test_worktop_pieces_and_face_jobs_carry_the_shape():
    pieces, jobs = _jobs()
    shapes = sorted(c.shape for p in pieces for c in p.cutouts)
    assert shapes == ["ellipse", "rect", "round"]
    areas = [a for j in jobs if j.stem.endswith("__top") for a in j.areas if a.kind == "cutout"]
    assert sorted(a.shape for a in areas) == ["ellipse", "rect", "round"]
    round_ = next(a for a in areas if a.shape == "round")
    assert round_.x1 - round_.x0 == pytest.approx(450) and round_.y1 - round_.y0 == pytest.approx(450)
    ellipse = next(a for a in areas if a.shape == "ellipse")
    assert ellipse.mill_width == pytest.approx(2 * 220 ** 2 / 310, abs=0.01)    # its tightest curve


@pytest.mark.parametrize("key", PROFILES)
def test_gcode_cuts_round_and_elliptic_cutouts_and_passes_its_checks(key):
    profile = PROFILES[key]
    _, jobs = _jobs()
    tops = [j for j in jobs if j.stem.endswith("__top")]
    for job in tops:
        program = generate(job, profile)
        check = validate(job, profile, program.text)
        assert check.ok, (job.title, check.problems[:3])
        assert not program.warnings, program.warnings
    text = "\n".join(generate(j, profile).text for j in tops)
    assert re.search(r"^G3 X.* I-?\d", text, re.M)              # the round sink: full circles


def test_gcode_ellipse_runs_inside_the_ellipse():
    _, jobs = _jobs()
    job = next(j for j in jobs if j.stem.endswith("__top") and any(a.shape == "ellipse" for a in j.areas))
    area = next(a for a in job.areas if a.shape == "ellipse")
    program = generate(job, DEFAULT_PROFILE)
    lines = program.text.splitlines()
    from mobilya.i18n import tr
    word = tr("Ellipse").upper()                # the job's name is in the user's language
    start = next(i for i, line in enumerate(lines) if "CUTOUT" in line and word in line.upper())
    moves = []
    for line in lines[start:]:
        if line.startswith("(MOBILYA OP") and moves:
            break
        found = re.match(r"G1 X(-?[\d.]+) Y(-?[\d.]+)", line)
        if found:
            moves.append((float(found.group(1)), float(found.group(2))))
    assert len(moves) > 40
    xs, ys = zip(*moves)
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    # The job's face and the default machine frame share their axes: the path keeps the tool radius from the edge.
    rx, ry = (area.x1 - area.x0) / 2, (area.y1 - area.y0) / 2
    assert all(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1.0 for x, y in moves)
    assert max(xs) - min(xs) < 2 * rx and max(xs) - min(xs) > 2 * rx - 30


def test_dxf_has_a_circle_and_a_closed_polyline():
    _, jobs = _jobs()
    texts = [job_dxf(j) for j in jobs if j.stem.endswith("__top")]
    entities = [e for text in texts for e in read_dxf_entities(text) if e.get("8") == "CUTOUT_THROUGH"]
    kinds = [e["type"] for e in entities]
    assert kinds.count("CIRCLE") == 1 and kinds.count("LINE") == 4      # the hob stays four lines
    circle = next(e for e in entities if e["type"] == "CIRCLE")
    assert float(circle["40"]) == pytest.approx(225)
    polyline = "".join(texts).split("\nPOLYLINE\n8\nCUTOUT_THROUGH\n")
    assert len(polyline) == 2                                           # the ellipse: one closed polyline
    body = polyline[1].split("\nSEQEND\n")[0]
    assert "\n70\n1\n" in body and body.count("\nVERTEX\n") > 40


def test_svg_draws_ellipses():
    _, jobs = _jobs()
    text = "".join(job_svg(j) for j in jobs if j.stem.endswith("__top"))
    assert text.count("<ellipse") == 2


def test_mpr_round_cutout_in_two_arcs_and_the_files_read_back():
    pieces, jobs = _jobs()
    sides = part_sides((), jobs)
    plan = truths((), jobs)
    texts = {}
    for side in sides:
        text = write_mpr(side)
        assert not syntax_problems(text.encode("ascii")), syntax_problems(text.encode("ascii"))
        size, ops, problems = operations(read_mpr(text.encode("ascii")))
        assert not problems, problems
        texts.setdefault(side.key, []).append(text.encode("ascii"))
    for key, programs in texts.items():
        assert not check_part(plan[key], programs), check_part(plan[key], programs)
    joined = "".join(t.decode() for programs in texts.values() for t in programs)
    assert joined.count("\r\nKA\r\n") == 2 and "DS=1" in joined


def test_rectangular_outputs_are_unchanged_by_default():
    models = _models(Cabinet(width=800, door_count=2, cutout="sink", **BASE))
    pieces = worktop_pieces(models)
    jobs = worktop_jobs(pieces, worktop_joints(pieces), "M1")
    top = next(j for j in jobs if j.stem.endswith("__top"))
    area = top.areas[0]
    assert area.shape == "rect" and area.name == tr("{kind} cut-out", kind=tr("Sink"))
    assert "CIRCLE" not in [e["type"] for e in read_dxf_entities(job_dxf(top))]
    text = write_mpr(part_sides((), jobs)[0])
    assert 'EE="1:4"' in text and "KA" not in text.split()


def test_sheet_drop_of_an_oval_is_the_rectangle_inside_it():
    from mobilya.services.machining import Area
    from mobilya.services.sheet_cnc import contour_tool, drop_holes

    class Source:
        def __init__(self, job):
            self.job = job
    _, jobs = _jobs()
    tool = contour_tool(DEFAULT_PROFILE)
    job = next(j for j in jobs if j.stem.endswith("__top") and any(a.shape == "round" for a in j.areas))
    area = next(a for a in job.areas if a.shape == "round")
    one = replace(job, areas=(area,))
    holes = drop_holes({"A": Source(one)}, DEFAULT_PROFILE)
    from mobilya.services import sheet_cnc
    original = sheet_cnc.face_to_sheet
    try:
        sheet_cnc.face_to_sheet = lambda part, source: (lambda u, v: (u, v))
        (x0, y0, x1, y1), = holes("A", 0.0, 0.0, job.width, job.height, False)
    finally:
        sheet_cnc.face_to_sheet = original
    half = 225 / math.sqrt(2) - tool.diameter
    assert x1 - x0 == pytest.approx(2 * half) and y1 - y0 == pytest.approx(2 * half)
    assert isinstance(area, Area)


# ---------------------------------------------------------------------- the form
def test_the_form_offers_the_shape_with_pictures_and_round_sizes(qt_app):  # noqa: F811
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm([])
    form.set_spec(Cabinet(width=800, door_count=2, cutout="sink", **BASE))
    shape = form.choices["cutout_shape"]
    assert form.row_visible("cutout_shape") and shape.currentData() == "rect"
    assert all(not shape.buttons()[i].icon().isNull() for i in range(3))
    shape.setCurrentIndex(shape.findData("round"))
    sizes = [form.cutout_size.itemText(i) for i in range(form.cutout_size.count())]
    assert sizes[0] == "Ø450 mm" and not form.row_visible("cutout_depth")
    spec = form.spec()
    assert spec.cutout_shape == "round" and spec.cutout_width == spec.cutout_depth == 450
    form.set_spec(spec)
    assert form.choices["cutout_shape"].currentData() == "round" and form.spec() == spec
    form.choices["cutout"].setCurrentIndex(form.choices["cutout"].findData("none"))
    assert not form.row_visible("cutout_shape") and form.spec().cutout_shape == "rect"


def test_project_json_writes_the_shape_and_matches_the_schema():
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    from mobilya.services.project_json import export_data, validation_errors
    from tests.helpers import ROOT_CATALOG
    models = _kitchen()
    project = {"label": "Mutfak", "code": "AK", "cabinets": models, "solids": []}
    catalog = load_catalog(ROOT_CATALOG)
    data = export_data(project, analyze(models, catalog, project_code="AK"), catalog, [])
    assert validation_errors(data) == []
    shapes = sorted(c.get("shape", "rect") for w in data["worktops"] for c in w["cutouts"])
    assert shapes == ["ellipse", "rect", "round"]
    sink = next(c for c in data["cabinets"] if c["parameters"].get("cutout_shape") == "round")
    assert "end_panel_thickness" not in sink["parameters"]          # written only when used
