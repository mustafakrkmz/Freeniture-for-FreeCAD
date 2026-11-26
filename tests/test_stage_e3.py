"""Stage E3: complete per-face DXF, machine profiles, G-code checked by simulation, SVG previews."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace
import math
import re
from xml.etree import ElementTree

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import AXIS_INDEX, drilling_plan
from mobilya.domain.layout import worktop_joints, worktop_pieces
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.errors import FurnitureError
from mobilya.services.drilling_export import (
    DrilledCabinet, ascii_name, cabinet_jobs, export_cnc, face_dxf, job_dxf, read_dxf_entities, worktop_stem,
)
from mobilya.services.gcode import GcodeError, generate, simulate, validate
from mobilya.services.machining import (
    BOLT_POCKET_CENTRE, DEFAULT_PROFILE, MachineProfile, Placement, Tool, worktop_jobs,
)
from mobilya.services.project import next_position
from mobilya.services.svg_preview import job_svg
from tests.helpers import model_at
from tests.test_stage_e1 import CONFIGURATIONS


# ---------------------------------------------------------------------- the DXF of stages A–D, kept as reference
def _legacy_number(value):
    return format(round(value, 3), "g")


def legacy_face_dxf(view):
    """face_dxf exactly as it was before stage E3 (the default profile must give the same bytes)."""
    entities, layers = [], {"OUTLINE"}

    def line(x1, y1, x2, y2, layer):
        entities.extend(["0", "LINE", "8", layer, "10", _legacy_number(x1), "20", _legacy_number(y1), "30", "0",
                         "11", _legacy_number(x2), "21", _legacy_number(y2), "31", "0"])

    def circle(x, y, radius, layer):
        entities.extend(["0", "CIRCLE", "8", layer, "10", _legacy_number(x), "20", _legacy_number(y), "30", "0",
                         "40", _legacy_number(radius)])
    w, h = view.width, view.height
    for x1, y1, x2, y2 in ((0, 0, w, 0), (w, 0, w, h), (w, h, 0, h), (0, h, 0, 0)):
        line(x1, y1, x2, y2, "OUTLINE")
    u_index, v_index = AXIS_INDEX[view.u_axis], AXIS_INDEX[view.v_axis]
    for u, v, hole in view.points:
        if hole.angled:
            layer = "POCKET_15DEG"
        else:
            depth = "THROUGH" if hole.through else f"Z{_legacy_number(hole.depth)}"
            layer = ascii_name(f"DRILL_D{_legacy_number(hole.diameter)}_{depth}")
        layers.add(layer)
        if hole.angled:
            du = hole.direction[u_index] * (-1 if view.flip_u else 1)
            dv = hole.direction[v_index]
            line(u, v, u + du * hole.depth, v + dv * hole.depth, layer)
            continue
        circle(u, v, hole.diameter / 2, layer)
        if hole.counter_diameter:
            counter = ascii_name(f"COUNTERSINK_D{_legacy_number(hole.counter_diameter)}_Z"
                                 f"{_legacy_number(hole.counter_depth)}")
            layers.add(counter)
            circle(u, v, hole.counter_diameter / 2, counter)
    for u0, v0, u1, v1, groove in view.grooves:
        layer = ascii_name(f"GROOVE_W{_legacy_number(groove.width)}_Z{_legacy_number(groove.depth)}")
        layers.add(layer)
        for x1, y1, x2, y2 in ((u0, v0, u1, v0), (u1, v0, u1, v1), (u1, v1, u0, v1), (u0, v1, u0, v0)):
            line(x1, y1, x2, y2, layer)
    table = ["0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(layers))]
    for index, layer in enumerate(sorted(layers), 1):
        table.extend(["0", "LAYER", "2", layer, "70", "0", "62", str(index % 7 + 1), "6", "CONTINUOUS"])
    table.extend(["0", "ENDTAB", "0", "ENDSEC"])
    header = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4",
              "9", "$EXTMIN", "10", "0", "20", "0", "30", "0",
              "9", "$EXTMAX", "10", _legacy_number(w), "20", _legacy_number(h), "30", "0", "0", "ENDSEC"]
    body = ["0", "SECTION", "2", "ENTITIES", *entities, "0", "ENDSEC", "0", "EOF"]
    return "\n".join(header + table + body) + "\n"


def all_specs():
    for connector in ("minifix", "confirmat", "dowel", "pocket"):
        for config in CONFIGURATIONS:
            try:
                yield Cabinet(**{**config, "connector": connector})
            except ValueError:
                continue


def test_default_profile_keeps_every_dxf_byte_identical():
    faces = 0
    for cabinet in all_specs():
        plan = drilling_plan(cabinet)
        for role in plan.roles():
            for view in plan.face_views(role):
                if any(groove.through for *_, groove in view.grooves):
                    continue        # October 2026: a Gola notch is milled through; the legacy writer had no slots
                assert face_dxf(view) == legacy_face_dxf(view), (role, view.name)
                faces += 1
    assert faces > 1000


# ---------------------------------------------------------------------- profiles in the DXF
def side_job():
    entry = DrilledCabinet.of("Alt", PRESETS_BY_KEY["kitchen_base"].cabinet(), code="M1-D1")
    return next(job for job in cabinet_jobs([entry]) if job.part_id == "M1-D1-01" and job.main)


def coordinates(text):
    entities = read_dxf_entities(text)
    xs = [float(e[k]) for e in entities for k in ("10", "11") if k in e]
    ys = [float(e[k]) for e in entities for k in ("20", "21") if k in e]
    return entities, xs, ys


def test_profile_moves_the_origin_mirrors_turns_and_converts_units():
    job = side_job()
    _, xs, ys = coordinates(job_dxf(job))
    assert min(xs) == 0 and max(xs) == pytest.approx(job.width) and max(ys) == pytest.approx(job.height)
    _, xs, ys = coordinates(job_dxf(job, replace(DEFAULT_PROFILE, origin="top_right")))
    assert max(xs) == pytest.approx(0) and min(xs) == pytest.approx(-job.width) and min(ys) == pytest.approx(-job.height)
    plain = {(round(float(e["10"]), 3), round(float(e["20"]), 3)) for e in read_dxf_entities(job_dxf(job))
             if e["type"] == "CIRCLE"}
    mirrored = {(round(float(e["10"]), 3), round(float(e["20"]), 3)) for e in read_dxf_entities(
        job_dxf(job, replace(DEFAULT_PROFILE, mirror=True))) if e["type"] == "CIRCLE"}
    assert mirrored == {(round(job.width - x, 3), y) for x, y in plain}
    _, xs, ys = coordinates(job_dxf(job, replace(DEFAULT_PROFILE, long_x=True)))
    assert max(xs) == pytest.approx(max(job.width, job.height))           # the long side along X
    inch = job_dxf(job, replace(DEFAULT_PROFILE, units="inch"))
    assert "$INSUNITS\n70\n1\n" in inch
    _, xs, _ = coordinates(inch)
    assert max(xs) == pytest.approx(job.width / 25.4, abs=1e-3)


def test_layer_names_come_from_the_profile():
    profile = replace(DEFAULT_PROFILE, layers={**DEFAULT_PROFILE.layers, "drill": "BOHRUNG {d}x{z}",
                                               "outline": "KONTUR"})
    layers = {e["8"] for e in read_dxf_entities(job_dxf(side_job(), profile))}
    assert "KONTUR" in layers and "BOHRUNG_5x12" in layers and "OUTLINE" not in layers


def test_profile_json_round_trip_and_checks():
    profile = replace(DEFAULT_PROFILE, name="Atölye", dialect="linuxcnc", units="inch", contour=True,
                      material_feed={"*": 100.0, "MDF": 120.0})
    assert MachineProfile.from_json(profile.to_json()) == profile
    with pytest.raises(FurnitureError):
        MachineProfile.from_json({"origin": "middle"})
    with pytest.raises(FurnitureError):
        replace(DEFAULT_PROFILE, safe_z=0.2).check()
    with pytest.raises(FurnitureError):
        replace(DEFAULT_PROFILE, tools=(Tool(1, "drill", 5, 6000, 0, 1000, 0), Tool(1, "endmill", 6, 18000, 3000, 600,
                                                                                    6))).check()
    assert profile.feed_factor("mdf") == 1.2 and profile.feed_factor("Suntalam") == 1.0


# ---------------------------------------------------------------------- worktops
def kitchen_models():
    base = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)
    specs = [Cabinet(width=600, door_count=1, **base), Cabinet(width=800, door_count=2, cutout="sink", **base),
             Cabinet(width=900, door_count=2, cutout="hob", cutout_width=560, cutout_depth=490, **base),
             Cabinet(width=1200, door_count=2, **base), Cabinet(width=900, door_count=2, **base),
             Cabinet(width=900, door_count=2, **base)]
    models = []
    for index, spec in enumerate(specs):
        model = model_at(spec, 0, label=f"Alt {index + 1}")
        model["placement"] = next_position(models, spec, 0.0)
        model["name"] = "Cabinet" + (f"{index:03d}" if index else "")
        models.append(model)
    return models


def test_worktop_faces_have_cutouts_on_top_and_bolt_pockets_below():
    pieces = worktop_pieces(kitchen_models())
    joints = worktop_joints(pieces)
    assert len(pieces) == 2 and len(joints) == 1
    jobs = worktop_jobs(pieces, joints, "M1", lambda piece, side: worktop_stem(piece, side, "M1"))
    tops = [j for j in jobs if j.stem.endswith("__top")]
    bottoms = [j for j in jobs if j.stem.endswith("__bottom")]
    assert [j.part_id for j in tops] == ["M1-WT-01", "M1-WT-02"] and len(bottoms) == 2
    first = pieces[0]
    cutouts = sorted((a.x0, a.y0, a.x1, a.y1) for a in tops[0].areas)
    expected = sorted((round(c.x0 - first.x0, 3), round(c.y0 - first.y0, 3), round(c.x1 - first.x0, 3),
                       round(c.y1 - first.y0, 3)) for c in first.cutouts)
    assert cutouts == expected and all(a.through and a.kind == "cutout" for a in tops[0].areas)
    for job in bottoms:
        assert len(job.bores) == joints[0].bolts and all(b.kind == "pocket" and b.diameter == 35 for b in job.bores)
        # Seen from below the joint at the end of the first board is on its left.
        xs = {round(b.x, 3) for b in job.bores}
        assert len(xs) == 1
        x = xs.pop()
        assert min(x, job.width - x) == pytest.approx(BOLT_POCKET_CENTRE)
        assert all(0 < b.depth < job.thickness for b in job.bores)
        assert len(job.areas) == joints[0].bolts and all(a.kind == "pocket" for a in job.areas)
    layers = {e["8"] for e in read_dxf_entities(job_dxf(tops[0]))} | {e["8"] for e in read_dxf_entities(
        job_dxf(bottoms[0]))}
    assert {"CUTOUT_THROUGH", "POCKET_D35_Z20", "POCKET_W12_Z20"} <= layers


# ---------------------------------------------------------------------- G-code
PROFILES = {
    "grbl": DEFAULT_PROFILE,
    "linuxcnc_contour": replace(DEFAULT_PROFILE, dialect="linuxcnc", contour=True),
    "inch_turned": replace(DEFAULT_PROFILE, origin="top_right", mirror=True, long_x=True, units="inch", contour=True),
    "table_zero": replace(DEFAULT_PROFILE, z_zero="table", dialect="linuxcnc", origin="top_left"),
}


def every_job():
    jobs = []
    for cabinet in all_specs():
        jobs += [j for j in cabinet_jobs([DrilledCabinet.of("C", cabinet, code="M1-D1")]) if j.main]
    pieces = worktop_pieces(kitchen_models())
    return jobs + worktop_jobs(pieces, worktop_joints(pieces), "M1")


@pytest.fixture(scope="module")
def jobs():
    return every_job()


@pytest.mark.parametrize("key", PROFILES)
def test_every_face_program_passes_its_simulated_checks(jobs, key):
    profile = PROFILES[key]
    for job in jobs:
        program = generate(job, profile)
        check = validate(job, profile, program.text)
        assert check.ok, (job.title, check.problems[:3])
        assert not program.warnings, program.warnings
        assert program.text.isascii() and max(len(line) for line in program.text.splitlines()) <= 70
        assert "DRY-RUN" in program.text
        if profile.dialect == "grbl":
            assert not re.search(r"\bG8[13]\b|\bM6\b", program.text)
        expected = job.thickness + profile.overcut if (profile.contour or any(b.through for b in job.bores)
                                                       or any(a.through for a in job.areas)) else 0
        if expected:
            assert check.deepest == pytest.approx(expected, abs=0.002)


def surface(profile, job):
    return job.thickness if profile.z_zero == "table" else 0.0


def test_the_simulated_toolpath_makes_every_hole_and_groove(jobs):
    for key, profile in PROFILES.items():
        for job in jobs[:400]:
            place = Placement.of(job, profile)
            moves = validate(job, profile, generate(job, profile).text).moves
            top = surface(profile, job)
            plunges = [(round(m.end[0], 2), round(m.end[1], 2), round(top - m.end[2], 2)) for m in moves
                       if m.kind == "feed" and m.start[:2] == m.end[:2] and m.end[2] < m.start[2]]
            for bore in job.bores:
                if bore.angled is not None:
                    continue
                x, y = place.point(bore.x, bore.y)
                depth = job.thickness + profile.overcut if bore.through else bore.depth
                if bore.kind == "drill" and any(t.kind == "drill" and abs(t.diameter - bore.diameter) < 0.05
                                                for t in profile.tools):
                    assert (round(x, 2), round(y, 2), round(depth, 2)) in plunges, (key, job.title, bore)
                    continue
                # Milled: the tool reaches the hole's edge, never beyond it, at the full depth.
                tool = max((t for t in profile.tools if t.kind == "endmill" and t.diameter <= bore.diameter),
                           key=lambda t: t.diameter)
                reach = [math.dist(p[:2], (x, y)) for m in moves if m.kind != "rapid" and m.op == "BORE"
                         for p in m.points() if abs(top - p[2] - depth) < 0.01 and math.dist(p[:2], (x, y)) < bore.diameter]
                assert max(reach) + tool.diameter / 2 == pytest.approx(bore.diameter / 2, abs=0.01)
            for area in job.areas:
                x0, y0, x1, y1 = place.rect(area.x0, area.y0, area.x1, area.y1)
                depth = job.thickness + profile.overcut if area.through else area.depth
                tool = max((t for t in profile.tools if t.kind == "endmill" and t.diameter <= area.width),
                           key=lambda t: t.diameter)
                r = tool.diameter / 2
                inside = [p for m in moves if m.kind != "rapid" and m.op in ("GROOVE", "POCKET", "CUTOUT")
                          for p in m.points() if abs(top - p[2] - depth) < 0.01
                          and x0 - 0.01 <= p[0] <= x1 + 0.01 and y0 - 0.01 <= p[1] <= y1 + 0.01]
                assert inside, (key, job.title, area)
                assert min(p[0] for p in inside) - r <= x0 + 0.01 or min(p[0] for p in inside) <= x0 + 0.01
                assert max(p[0] for p in inside) + r >= x1 - 0.01 or max(p[0] for p in inside) >= x1 - 0.01
                assert min(p[1] for p in inside) - r <= y0 + 0.01 or min(p[1] for p in inside) <= y0 + 0.01
                assert max(p[1] for p in inside) + r >= y1 - 0.01 or max(p[1] for p in inside) >= y1 - 0.01


def test_contour_cuts_the_saw_size_with_tabs():
    job = side_job()
    profile = PROFILES["linuxcnc_contour"]
    moves = validate(job, profile, generate(job, profile).text).moves
    contour = [m for m in moves if m.op == "CONTOUR" and m.kind == "feed"]
    xs = [p[0] for m in contour for p in m.points()]
    left, bottom, right, top = Placement.of(job, profile).sides(job.band)
    assert job.band != (0.0, 0.0, 0.0, 0.0)
    r = 3.0
    assert min(xs) == pytest.approx(left - r) and max(xs) == pytest.approx(job.width - right + r)
    depths = sorted({round(-m.end[2], 3) for m in contour})
    assert depths[-1] == pytest.approx(job.thickness + profile.overcut)
    assert round(job.thickness - profile.tab_height, 3) in depths       # the tool rises over the tabs


def test_edge_faces_get_no_program_and_missing_tools_are_reported():
    entry = DrilledCabinet.of("Alt", Cabinet(), code="M1-D1")
    edge = next(job for job in cabinet_jobs([entry]) if not job.main)
    with pytest.raises(GcodeError):
        generate(edge, DEFAULT_PROFILE)
    drills_only = replace(DEFAULT_PROFILE, tools=(Tool(2, "drill", 5.0, 6000, 0.0, 1200.0, 0.0),))
    program = generate(side_job(), drills_only)
    assert program.warnings and "WARNING" in program.text
    assert validate(side_job(), drills_only, program.text).ok


def test_the_validator_catches_unsafe_programs():
    job = side_job()
    text = generate(job, DEFAULT_PROFILE).text
    assert validate(job, DEFAULT_PROFILE, text).ok
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("G1 Z"))
    bad = {
        "rapid": lines[:start] + ["G0 X100 Y100", "G0 Z-2"] + lines[start:],
        "deep": lines[:start] + ["G0 X100 Y100", "G1 Z-19 F600"] + lines[start:],
        "outside": lines[:start] + ["G0 X-20 Y100", "G1 Z-2 F600"] + lines[start:],
        "spindle": ["G21", "G0 Z5", "G0 X50 Y50", "G1 Z-2 F600"],
        "sideways": lines[:start] + ["G1 Z-1 F600", "G0 X200 Y200"] + lines[start:],
    }
    for name, program in bad.items():
        assert not validate(job, DEFAULT_PROFILE, "\n".join(program)).ok, name


def test_simulator_expands_canned_cycles_like_linuxcnc():
    moves = simulate("G21\nG0 Z5\nM3 S6000\nG98\nG81 X10 Y20 Z-12 R5 F1000\nX30\nG80\n"
                     "G83 X50 Y20 Z-18.3 R5 Q6 F800\nG80\nM5\n")
    plunges = [m.end for m in moves if m.kind == "feed"]
    assert plunges[:2] == [(10.0, 20.0, -12.0), (30.0, 20.0, -12.0)]
    assert [round(z, 3) for _, _, z in plunges[2:]] == [-1.0, -7.0, -13.0, -18.3]
    assert moves[-1].end[2] == 5.0
    arc = simulate("G21\nM3\nG0 X10 Y0 Z5\nG1 Z-1\nG3 X10 Y0 I-10 J0\n")[-1]
    assert max(math.dist(p[:2], (0, 0)) for p in arc.points()) == pytest.approx(10)


# ---------------------------------------------------------------------- SVG and the export folder
def test_svg_preview_is_valid_and_shows_every_hole():
    job = side_job()
    moves = validate(job, DEFAULT_PROFILE, generate(job, DEFAULT_PROFILE).text).moves
    svg = job_svg(job, DEFAULT_PROFILE, moves)
    root = ElementTree.fromstring(svg)
    circles = root.findall(".//{http://www.w3.org/2000/svg}circle")
    counters = sum(1 for b in job.bores if b.counter_diameter)
    assert len(circles) == sum(1 for b in job.bores if b.angled is None) + counters + 1   # + the origin
    assert root.findall(".//{http://www.w3.org/2000/svg}polyline")


def test_cnc_export_writes_the_chosen_formats_and_never_overwrites(tmp_path):
    entries = [DrilledCabinet.of("Alt", PRESETS_BY_KEY["kitchen_base"].cabinet(), code="M1-D1")]
    pieces = worktop_pieces(kitchen_models())
    worktops = worktop_jobs(pieces, worktop_joints(pieces), "M1", lambda piece, side: worktop_stem(piece, side, "M1"))
    result = export_cnc(entries, tmp_path / "cnc", PROFILES["linuxcnc_contour"], ("dxf", "gcode", "svg"), worktops)
    names = sorted(p.name for p in (tmp_path / "cnc").iterdir())
    dxf = [n for n in names if n.endswith(".dxf")]
    nc = [n for n in names if n.endswith(".nc")]
    assert len([n for n in names if n.endswith(".svg")]) == len(dxf) and nc and len(nc) < len(dxf)
    assert "M1-WT-01__Tezgah_1__top.nc" in names and "M1-WT-02__Tezgah_2__bottom.dxf" in names
    assert all(n.isascii() for n in names)
    readme = (tmp_path / "cnc" / "README.txt").read_text(encoding="utf-8")
    assert "BOŞTA DENEYİN" in readme and "linuxcnc" in readme
    assert result.files == len(names) - 2 and tuple(result)[1] == result.files
    with pytest.raises(FurnitureError, match="zaten var"):
        export_cnc(entries, tmp_path / "cnc", formats=("dxf",))
    folder, files = export_cnc(entries, tmp_path / "plain")
    assert all(n.endswith((".dxf", ".csv", ".txt")) for n in os.listdir(folder))
    assert "Makine profili" not in (tmp_path / "plain" / "README.txt").read_text(encoding="utf-8")


# ---------------------------------------------------------------------- interface
@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_holes_tab_cnc_options_and_machine_dialog(qt_app, tmp_path):
    from mobilya.ui.machine_dialog import MachineDialog
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        assert window.cnc_formats() == ("dxf",) and window.cnc_hint.isHidden()
        window.cnc_checks["gcode"].setChecked(True)
        window.cnc_checks["svg"].setChecked(True)
        assert not window.cnc_hint.isHidden()
        dialog = MachineDialog(window.machine_profile)
        dialog.dialect.setCurrentIndex(dialog.dialect.findData("linuxcnc"))
        dialog.contour.setChecked(True)
        dialog.origin.setCurrentIndex(dialog.origin.findData("top_left"))
        profile = dialog.collect()
        assert profile.dialect == "linuxcnc" and profile.contour and profile.origin == "top_left"
        assert profile.tools == DEFAULT_PROFILE.tools and profile.layers == DEFAULT_PROFILE.layers
        dialog.show_profile(DEFAULT_PROFILE)
        assert dialog.collect() == DEFAULT_PROFILE
        dialog.close()
        window.set_machine_profile(profile)
        load(window)
        window.drill_scope.setCurrentIndex(window.drill_scope.findData("project"))
        window.export_cnc_path(tmp_path / "cnc")
        names = os.listdir(tmp_path / "cnc")
        assert any(n.endswith(".nc") for n in names) and any(n.endswith(".svg") for n in names)
        assert all(n.startswith(("AK-D", "holes", "README")) for n in names)
    finally:
        close(window)
    again = make_window(tmp_path)
    try:
        assert again.cnc_formats() == ("dxf", "gcode", "svg")
        assert again.machine_profile.dialect == "linuxcnc" and again.machine_profile.origin == "top_left"
    finally:
        close(again)
