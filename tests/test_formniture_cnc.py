"""Formniture designs in the machine outputs (November 2026): the cutters of the machine profile, the tool paths of the
G-code (checked by its own validator), the DXF layers, the woodWOP MPR routes (read back against the 3D plan), the
sheet programs' note and the drawings."""
from dataclasses import replace
import math

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.formniture_link import face_cuts
from mobilya.errors import FurnitureError
from mobilya.services import overrides as ov
from mobilya.services.design_cnc import cutter, design_jobs, missing
from mobilya.services.drilling_export import DrilledCabinet, cabinet_jobs, export_cnc, job_dxf
from mobilya.services.gcode import generate, simulate, validate
from mobilya.services.machining import DEFAULT_PROFILE, MachineProfile, Tool
from formniture.domain import catalog, paths as P
from formniture.domain.build import build
from formniture.domain.design import parse

CABINET = Cabinet(door_count=2)


@pytest.fixture(autouse=True)
def english():
    from mobilya import i18n
    before = i18n.language()
    i18n.set_language("en")
    yield
    i18n.set_language(before)


def _jobs(text: str, profile=DEFAULT_PROFILE) -> list:
    cabinet = ov.change(CABINET, [("door_1", "design", text)])
    return [j for j in cabinet_jobs([DrilledCabinet.of("K", cabinet, code="M1")]) if j.designs]


def _front(text: str):
    return next(j for j in _jobs(text) if "Front" in j.title)


# ------------------------------------------------------------------------------------------------ the cutters
def test_the_machine_profile_knows_v_cutters_and_ball_noses():
    kinds = {t.shape: t.number for t in DEFAULT_PROFILE.tools if t.shape}
    assert kinds["V90"] == 7 and kinds["B12"] == 8 and kinds["E6"] == 1
    assert "V cutter 90" in DEFAULT_PROFILE.tools[6].label
    data = DEFAULT_PROFILE.to_json()
    data["tools"] = [t for t in data["tools"] if t["kind"] in ("endmill", "drill")]
    for tool in data["tools"]:
        tool.pop("angle")                               # a profile saved before the V cutters
    assert MachineProfile.from_json(data).tools[0] == DEFAULT_PROFILE.tools[0]
    with pytest.raises(FurnitureError):
        replace(DEFAULT_PROFILE, tools=DEFAULT_PROFILE.tools + (Tool(9, "vbit", 20, 18000, 3000, 900, 5),)).check()


def test_a_cutter_is_matched_by_its_shape_and_a_pocket_may_take_a_smaller_end_mill():
    assert cutter(DEFAULT_PROFILE, "V90", 5).number == 7
    assert cutter(DEFAULT_PROFILE, "V60", 5) is None
    assert cutter(DEFAULT_PROFILE, "V90", 17) is None              # the Ø32 V cutter reaches 16 mm
    assert cutter(DEFAULT_PROFILE, "B12").number == 8
    assert cutter(DEFAULT_PROFILE, "E12") is None
    assert cutter(DEFAULT_PROFILE, "E12", smaller=True).number == 1
    machining = build(parse("design frame=70; line tool=V60 depth=3; pocket tool=E12 depth=4"), 400, 700, 19)
    cuts = face_cuts(machining, "Y-")
    assert missing(cuts, DEFAULT_PROFILE) == ["V60"]


# ------------------------------------------------------------------------------------------------ G-code
@pytest.mark.parametrize("name", list(catalog.SHIPPED))
def test_every_shipped_design_is_milled_and_passes_the_programs_own_checks(name):
    for job in _jobs(catalog.SHIPPED[name]):
        for profile in (DEFAULT_PROFILE, replace(DEFAULT_PROFILE, mirror=True, long_x=True, origin="top_right"),
                        replace(DEFAULT_PROFILE, dialect="fanuc")):
            program = generate(job, profile)
            check = validate(job, profile, program.text)
            assert check.ok, (name, job.title, check.problems[:3])
            assert not program.warnings
            assert "MOBILYA OP DESIGN" in program.text


def test_the_tool_paths_of_a_cathedral_door():
    job = _front(catalog.SHIPPED["Cathedral"])
    program = generate(job, DEFAULT_PROFILE)
    moves = simulate(program.text)
    assert {m.tool for m in moves if m.kind != "rapid" and "DESIGN" in m.op} == {1, 7}
    assert any(m.kind == "arc" and m.clockwise for m in moves) and any(m.kind == "arc" and not m.clockwise
                                                                       for m in moves)
    # the V line's corners: the tip rises out of each corner to the surface on the last pass
    lifts = [m for m in moves if m.tool == 7 and m.kind == "feed" and m.start[2] < -4.9 and abs(m.end[2]) < 1e-6]
    assert len(lifts) == 6                       # four frame corners and the two shoulders of the arch
    turned = simulate(generate(job, replace(DEFAULT_PROFILE, mirror=True)).text)
    assert [m.clockwise for m in turned if m.kind == "arc"] == [not m.clockwise for m in moves if m.kind == "arc"]


def test_a_pocket_milled_with_a_smaller_end_mill_keeps_its_wall_and_leaves_nothing_standing():
    text = "design frame=70 top=arch rise=60; pocket tool=E12 depth=4"
    job = _front(text)
    moves = [m for m in simulate(generate(job, DEFAULT_PROFILE).text) if m.kind != "rapid" and m.tool == 1]
    path = []                                            # the floor's moves, cut into 1 mm steps
    for m in moves:
        points = m.points(1.0)
        for a, b in zip(points, points[1:]):
            if abs(a[2] + 4) < 1e-6 and abs(b[2] + 4) < 1e-6:
                steps = max(1, math.ceil(math.dist(a, b)))
                path += [(a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps) for k in range(steps + 1)]
    region = P.Path(tuple(next(c for c in job.designs if c.kind == "floor").vertices))
    wall = P.offset(region, -6.0, sharp=False)           # the E12's own edge: the pocket's wall
    x0, y0, x1, y1 = P.bounds(wall)
    grid = [(x, y) for x in range(int(x0), int(x1) + 1, 7) for y in range(int(y0), int(y1) + 1, 7)
            if P.contains(wall, (x, y)) and P.distance(wall, (x, y)) > 0.3]
    for point in grid:                                   # every point of the floor under the Ø6 end mill once
        assert min(math.dist(point, p) for p in path) <= 3.0 + 0.6, point
    for p in path[::5]:                                  # and never past the wall
        assert P.contains(wall, p) and P.distance(wall, p) > 3.0 - 1e-3


def test_a_missing_cutter_leaves_its_pass_out_and_says_so():
    profile = replace(DEFAULT_PROFILE, tools=tuple(t for t in DEFAULT_PROFILE.tools if t.kind != "vbit"))
    job = _front(catalog.SHIPPED["V Shaker"])
    program = generate(job, profile)
    assert validate(job, profile, program.text).ok
    assert any("V cutter 90°" in w and "left out" in w for w in program.warnings)
    assert "V90" not in "".join(line for line in program.text.splitlines() if line.startswith("(MOBILYA OP"))


def test_a_glass_door_is_cut_through_from_the_front_and_its_back_has_the_bead_pocket():
    jobs = _jobs(catalog.SHIPPED["Glass"])
    front = next(j for j in jobs if "Front" in j.title)
    back = next(j for j in jobs if "Back" in j.title)
    assert [c.kind for c in front.designs] == ["line", "cutout"]
    assert {c.kind for c in back.designs} == {"pocket", "floor"}
    check = validate(front, DEFAULT_PROFILE, generate(front, DEFAULT_PROFILE).text)
    assert check.ok and check.deepest == pytest.approx(front.thickness + DEFAULT_PROFILE.overcut)
    # the back is seen from behind: the design's left is the face's right
    machining = build(parse(catalog.SHIPPED["Glass"]), front.width, front.height, front.thickness)
    seen = P.bounds(P.Path(tuple(next(c for c in back.designs if c.kind == "pocket").vertices)))
    made = P.bounds(next(s for s in machining.sweeps if s.face == "B").path)
    assert seen[0] == pytest.approx(front.width - made[2]) and seen[2] == pytest.approx(front.width - made[0])


def test_grooves_off_the_edges_leave_the_board_by_their_own_half_width():
    job = _front(catalog.SHIPPED["Grooved"])
    check = validate(job, DEFAULT_PROFILE, generate(job, DEFAULT_PROFILE).text)
    assert check.ok
    ends = [p for m in check.moves if m.op == "DESIGN_EDGE" and m.kind == "feed" for p in (m.start, m.end)]
    assert min(p[1] for p in ends) == pytest.approx(-3.5) and max(p[1] for p in ends) == pytest.approx(job.height + 3.5)


# ------------------------------------------------------------------------------------------------ files
def test_the_dxf_draws_every_pass_on_its_layer_with_true_arcs():
    text = job_dxf(_front(catalog.SHIPPED["Arched"]))
    assert "DESIGN_V90_Z5" in text and "DESIGN_E12_Z5" in text and "DESIGN_FLOOR_E12_Z5" in text
    lines = text.splitlines()
    bulges = [float(lines[i + 1]) for i, line in enumerate(lines) if line == "42"]
    assert any(abs(b) > 0.05 for b in bulges) and lines.count("SEQEND") == 3


def test_an_export_writes_the_programs_mpr_routes_and_names_the_fronts_in_the_sheet_notes(tmp_path):
    from mobilya.services.sheet_cnc import part_sources
    from mobilya.services.woodwop import part_sides
    entries = [DrilledCabinet.of(f"K{i}", ov.change(CABINET, [("door_1", "design", text)]), code=f"M{i}")
               for i, text in enumerate(catalog.SHIPPED.values())]
    result = export_cnc(entries, tmp_path / "cnc", DEFAULT_PROFILE, ("dxf", "gcode", "svg", "mpr"))
    assert not any("failed its check" in w for w in result.warnings), result.warnings
    readme = (tmp_path / "cnc" / "README.txt").read_text(encoding="utf-8")
    assert "Formniture door designs" in readme and "not in these programs" not in readme
    fronts = list((tmp_path / "cnc").glob("M3-501__*Front*.nc"))
    assert len(fronts) == 1 and "G2" in fronts[0].read_text()
    mpr = [p for p in (tmp_path / "cnc" / "MPR").glob("M3-501__*.mpr")]
    texts = b"".join(p.read_bytes() for p in mpr)
    assert b"\r\nKA\r\n" in texts and b'RK="NOWRK"' in texts
    sides = [s for s in part_sides(entries[3:4], (), DEFAULT_PROFILE) if s.routes]
    assert len(sides) == 1 and sides[0].routes[0].tool in (1, 7)
    notes = part_sources(entries[3:4])["M3-501"].left_out
    assert any(n.kind == "design" and n.count == 3 for n in notes)


def test_the_woodwop_check_finds_a_design_route_at_the_wrong_depth():
    from mobilya.services.woodwop import part_sides, write_mpr
    from mobilya.services.woodwop_check import check_part, truths
    entries = [DrilledCabinet.of("K", ov.change(CABINET, [("door_1", "design", catalog.SHIPPED["Bead"])]))]
    sides = [s for s in part_sides(entries, (), DEFAULT_PROFILE) if s.key[1] == "door_1"]
    plans = truths(entries, (), DEFAULT_PROFILE)
    texts = [write_mpr(s).encode("ascii") for s in sorted(sides, key=lambda s: s.side)]
    assert check_part(plans[sides[0].key], texts) == []
    shallow = [t.replace(b'ZA="14"', b'ZA="15"') for t in texts]
    assert shallow != texts and check_part(plans[sides[0].key], shallow)
    assert check_part(truths(entries)[sides[0].key], texts)           # without the profile: no routes planned


# ------------------------------------------------------------------------------------------------ drawings
def test_the_drawings_show_the_design(tmp_path):
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from mobilya.ui.qt import QApplication, QColor, QImage, QPainter, QRectF
    from mobilya.ui.drill_view import paint_face
    from mobilya.ui.drilling_pdf import write_drilling_pdf
    _app = QApplication.instance() or QApplication([])
    entry = DrilledCabinet.of("K", ov.change(CABINET, [("door_1", "design", catalog.SHIPPED["Cathedral"])]))
    view = next(v for v in entry.plan.face_views("door_1") if v.designs)
    image = QImage(600, 900, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    paint_face(painter, QRectF(0, 0, 600, 900), view)
    painter.end()
    purple = sum(1 for x in range(0, 600, 2) for y in range(0, 900, 2)
                 if (lambda c: c.red() > 100 and c.blue() > 140 and c.green() < 110)(image.pixelColor(x, y)))
    assert purple > 100
    target = tmp_path / "plan.pdf"
    write_drilling_pdf([entry], target, "Test")
    assert target.stat().st_size > 3000
