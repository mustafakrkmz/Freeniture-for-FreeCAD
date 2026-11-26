"""Stage E++: production leftovers, CNC part (pure Python).

1 the FANUC-style ISO dialect; 2 programs for a horizontal drilling unit; 3 second-side (flip) programs;
4 free nesting with part-in-part for the router sheets. (Labels and calibration: test_stage_epp_office.py.)
Every program family is generated for every template and checked by the simulator for several machine profiles.
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace
import itertools
import math
import re
from xml.etree import ElementTree

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import AXIS_INDEX
from mobilya.errors import FurnitureError
from mobilya.services.cutlist import CutlistRow
from mobilya.services.drilling_export import DrilledCabinet, export_cnc
from mobilya.services.gcode import fanuc_problems, generate, simulate, validate
from mobilya.services.horizontal_cnc import (
    drilled_holes, generate_horizontal, horizontal_jobs, horizontal_svg, plan_holes, validate_horizontal,
)
from mobilya.services.machining import DEFAULT_PROFILE, HorizontalDrill, MachineProfile, Placement, worktop_jobs
from mobilya.services.materials import load_catalog
from tests.helpers import ROOT_CATALOG, model_at


@pytest.fixture
def english():
    from mobilya import i18n
    i18n.set_language("en")
    yield
    i18n.set_language("tr")


def long_run():
    """A 5.2 m base run (a worktop joint, so bolt pockets under both boards) with a sink and a hob."""
    base = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)
    return [Cabinet(width=900, drawer_count=3, shelf_count=0, **base), Cabinet(width=1000, door_count=2, cutout="sink",
                                                                               **base),
            Cabinet(width=800, door_count=2, **base), Cabinet(width=900, door_count=2, **base),
            Cabinet(width=800, drawer_count=3, shelf_count=0, cutout="hob", cutout_width=560, cutout_depth=490, **base),
            Cabinet(width=800, door_count=1, **base)]


def build(specs_at):
    from mobilya.domain.layout import worktop_joints, worktop_pieces
    from mobilya.services.drilling_export import worktop_stem
    from mobilya.services.project import analyze
    models = [model_at(spec, x, y, label=label) for spec, x, y, label in specs_at]
    for index, model in enumerate(models):
        model["name"] = "Cabinet" if index == 0 else f"Cabinet{index:03d}"
    catalog = load_catalog(ROOT_CATALOG)
    analysis = analyze(models, catalog, None, "M1")
    entries = [DrilledCabinet.of(m["label"], Cabinet(**m["parameters"]), m["placement"]["z"],
                                 analysis.units[m["name"]]) for m in models]
    pieces = worktop_pieces(analysis.models)
    worktops = worktop_jobs(pieces, worktop_joints(pieces), "M1", lambda p, side: worktop_stem(p, side, "M1"))
    return analysis, entries, catalog, worktops


@pytest.fixture(scope="module")
def project():
    """Every cabinet configuration of the earlier stages, a short run and a long run with a worktop joint."""
    from tests.test_stage_e1 import CONFIGURATIONS
    specs = [(Cabinet(**config), 3000.0 * i, 3000.0, f"K{i + 1}") for i, config in enumerate(CONFIGURATIONS)]
    x = 0.0
    for index, spec in enumerate(long_run()):
        specs.append((spec, x, 0.0, f"Alt {index + 1}"))
        x += spec.width
    return build(specs)


def _ascii_program(text: str) -> None:
    assert text.isascii() and max(len(line) for line in text.splitlines()) <= 70 and "DRY-RUN" in text


# ------------------------------------------------------------------ 1 the FANUC-style ISO dialect
FANUC = replace(DEFAULT_PROFILE, dialect="fanuc")
FANUC_PROFILES = {"fanuc": FANUC, "fanuc_inch_contour": replace(FANUC, units="inch", contour=True, origin="top_right"),
                  "fanuc_table_onion": replace(FANUC, z_zero="table", sheet_hold="onion", mirror=True)}


def _fanuc_frame(text: str) -> None:
    lines = text.splitlines()
    assert lines[0] == "%" and re.fullmatch(r"O\d{4}", lines[1]) and lines[-1] == "%" and lines[-2] == "M30"
    assert not fanuc_problems(text)
    code = [re.sub(r"\(.*?\)", "", line) for line in lines]
    assert not any(re.search(r"\bM0\b", line) for line in code)            # tools change with T… M06
    assert "(TOOL T" not in text or any("G43 Z" in line and " H" in line for line in code) and any(re.search(r"G4 P\d+$", line) for line in code)


@pytest.mark.parametrize("key", FANUC_PROFILES)
def test_every_program_family_passes_its_checks_in_the_fanuc_dialect(project, key):
    from tests.test_stage_e3 import every_job
    from mobilya.services.edge_cnc import edge_jobs, generate_edge, validate_edge
    from mobilya.services.sheet_cnc import generate_sheet, part_sources, sheet_plan, validate_sheet
    profile = FANUC_PROFILES[key]
    analysis, entries, catalog, worktops = project
    for job in every_job()[::3]:
        program = generate(job, profile)
        assert validate(job, profile, program.text).ok and not program.warnings, job.title
        _fanuc_frame(program.text)
        _ascii_program(program.text)
    plan, _ = sheet_plan(analysis.rows, catalog, profile, part_sources(entries, worktops), "M1")
    for sheet in plan.sheets[:8]:
        program = generate_sheet(sheet, profile)
        assert validate_sheet(sheet, profile, program.text).ok
        _fanuc_frame(program.text)
    for edge in edge_jobs(entries)[:40]:
        program = generate_edge(edge, profile)
        assert validate_edge(edge, profile, program.text).ok
        _fanuc_frame(program.text)
    for hjob in horizontal_jobs(entries)[:40]:
        program = generate_horizontal(hjob, profile)
        assert validate_horizontal(hjob, profile, program.text).ok
        _fanuc_frame(program.text)


def test_fanuc_programs_drill_with_canned_cycles_and_whole_millisecond_dwells():
    from tests.test_stage_e3 import side_job
    text = generate(side_job(), FANUC).text
    assert re.search(r"^G81 X[\d.]+ Y[\d.]+ Z-[\d.]+ R5\. F[\d.]+$", text, re.M)
    assert "G4 P2000" in text and "G98" in text and "G40 G49 G80" in text
    words = re.findall(r"\b([XYZRQIJF])(-?[\d.]+)", re.sub(r"\(.*?\)", "", text))
    assert words and all("." in number for _, number in words)
    # The same moves as LinuxCNC (only the frame and the number format differ).
    linux = [m.end for m in simulate(generate(side_job(), replace(DEFAULT_PROFILE, dialect="linuxcnc")).text)
             if m.kind != "rapid"]
    fanuc = [m.end for m in simulate(text) if m.kind != "rapid"]
    assert linux == fanuc


def test_the_fanuc_validator_catches_what_the_control_would_misread(english):
    from tests.test_stage_e3 import side_job
    job = side_job()
    text = generate(job, FANUC).text
    assert validate(job, FANUC, text).ok
    plain = text.replace("R5.", "R5", 1)
    assert any("decimal point" in p for p in validate(job, FANUC, plain).problems)
    assert any("must start with %" in p for p in validate(job, FANUC, text.replace("%\n", "", 1)).problems)
    assert any("milliseconds" in p for p in fanuc_problems(text.replace("G4 P2000", "G4 P2.", 1)))
    # A FANUC dwell given in seconds (G04 X2.) is no move for the simulator.
    assert not [m for m in simulate("%\nO0001\nG21\nG0 Z5.\nG04 X2.\nM30\n%\n") if m.end[0]]


def test_export_numbers_the_fanuc_programs_and_explains_the_dialect(project, tmp_path):
    analysis, entries, catalog, worktops = project
    result = export_cnc(entries[:2], tmp_path / "f", FANUC, ("dxf", "gcode", "edge", "horizontal"))
    numbers = []
    for item in result.programs:
        lines = (tmp_path / "f" / item.file).read_text(encoding="ascii").splitlines()
        numbers.append(lines[1])
    assert numbers == [f"O{1000 + i:04d}" for i in range(1, len(numbers) + 1)]
    readme = (tmp_path / "f" / "README.txt").read_text(encoding="utf-8")
    assert "FANUC" in readme and "O1001" in readme and "ondalık nokta" in readme
    # The DXF files are the same whatever the dialect.
    export_cnc(entries[:2], tmp_path / "g", DEFAULT_PROFILE, ("dxf",))
    for name in os.listdir(tmp_path / "g"):
        if name.endswith(".dxf"):
            assert (tmp_path / "g" / name).read_bytes() == (tmp_path / "f" / name).read_bytes()


# ------------------------------------------------------------------ 2 horizontal drilling unit
ANGLE_HEAD = (HorizontalDrill(31, 8.0, 6000, 1000.0, 500.0, 0.0, ("X+", "X-", "Y+", "Y-"), 40.0),
              HorizontalDrill(32, 2.5, 8000, 800.0, 400.0, 6.0, ("Y-", "X+", "Y+", "X-"), 35.0))
HORIZONTAL_PROFILES = {
    "grbl": DEFAULT_PROFILE,
    "linuxcnc_table_mirrored": replace(DEFAULT_PROFILE, dialect="linuxcnc", z_zero="table", origin="top_right",
                                       mirror=True, horizontal_clearance=8.0),
    "fanuc_inch_turned": replace(FANUC, units="inch", long_x=True, origin="top_left"),
    "angle_head_low_body": replace(DEFAULT_PROFILE, horizontal=ANGLE_HEAD, horizontal_low=6.0, safe_z=10.0),
}


@pytest.fixture(scope="module")
def hjobs(project):
    return horizontal_jobs(project[1])


@pytest.mark.parametrize("key", HORIZONTAL_PROFILES)
def test_every_horizontal_program_passes_its_checks(hjobs, key):
    profile = HORIZONTAL_PROFILES[key]
    assert len(hjobs) > 100
    for hjob in hjobs:
        program = generate_horizontal(hjob, profile)
        check = validate_horizontal(hjob, profile, program.text)
        assert check.ok, (hjob.job.title, check.problems[:3])
        assert not program.warnings, (hjob.job.title, program.warnings)
        _ascii_program(program.text)
        assert "HORIZONTAL DRILLING UNIT" in program.text and "TIP" in program.text
        holes, _ = plan_holes(hjob, profile)
        assert len(holes) == len(hjob.bores)                       # every edge hole of the drilling plan


def _seen_from_above(point, axis: str, sign: str) -> tuple[float, float]:
    """A part-local point in a right-handed frame of the face lying up (normal ``sign`` × ``axis``)."""
    t = AXIS_INDEX[axis]
    a, b = (t + 1) % 3, (t + 2) % 3
    return (point[a], point[b]) if sign == "+" else (point[b], point[a])


ROTATIONS = [((1, 0), (0, 1)), ((0, -1), (1, 0)), ((-1, 0), (0, -1)), ((0, 1), (-1, 0))]


def _fit(sources, targets, mirrored=False, tolerance=0.01):
    """The rigid motions (rotation by k·90°, or a reflection when ``mirrored``, and a shift) taking every source point
    onto a target point; [(matrix, shift)]."""
    found = []
    matrices = ROTATIONS if not mirrored else [((a, b), (-c, -d)) for (a, b), (c, d) in ROTATIONS]
    for (a, b), (c, d) in matrices:
        turned = [(a * x + b * y, c * x + d * y) for x, y in sources]
        for target in targets:
            shift = (target[0] - turned[0][0], target[1] - turned[0][1])
            if all(any(math.dist((p[0] + shift[0], p[1] + shift[1]), q) < tolerance for q in targets) for p in turned):
                found.append((((a, b), (c, d)), shift))
    return found


def test_horizontal_holes_land_where_the_drilling_plan_says(project, hjobs):
    """Independent of the program writer: the plan's 3D holes, seen from above, must map onto what the simulated
    program drills by one rotation (a reflection only for a mirrored profile), with the same height and depth."""
    entries = project[1]
    checked = 0
    for key in ("grbl", "linuxcnc_table_mirrored", "fanuc_inch_turned"):
        profile = HORIZONTAL_PROFILES[key]
        for hjob in hjobs[::4]:
            entry = next(e for e in entries if hjob.job.part_id.startswith(e.code + "-"))
            role = next(r for r in entry.plan.roles() if entry.part_id(r) == hjob.job.part_id)
            part = next(p for p in entry.cabinet.parts() if p.role == role)
            program = generate_horizontal(hjob, profile)
            check = validate_horizontal(hjob, profile, program.text)
            panel = Placement.of(hjob.job, profile).panel
            drilled = drilled_holes(check.moves, panel)
            holes = [h for h in entry.plan.for_role(role) if h.face[0] != part.thickness_axis]
            assert len(drilled) == len(holes)
            up = hjob.up[1]
            sources = [_seen_from_above(h.origin, part.thickness_axis, up) for h in holes]
            targets = [(x, y) for _, x, y, _ in drilled]
            t = AXIS_INDEX[part.thickness_axis]
            surface = part.size[t] if profile.z_zero == "table" else 0.0
            heads = {"X+": (1, 0), "X-": (-1, 0), "Y+": (0, 1), "Y-": (0, -1)}

            def agrees(fit) -> bool:
                """Every hole: drilled at the turned point, height, depth and turned direction."""
                ((a, b), (c, d)), shift = fit
                for hole, source in zip(holes, sources):
                    point = (a * source[0] + b * source[1] + shift[0], c * source[0] + d * source[1] + shift[1])
                    du, dv = _seen_from_above(hole.direction, part.thickness_axis, up)
                    below = part.size[t] - hole.origin[t] if up == "+" else hole.origin[t]
                    if not any(math.dist(k[1:3], point) < 0.02 and abs(k[3] - (surface - below)) < 0.02
                               and abs(depth - hole.depth) < 0.02 and heads[k[0]] == (a * du + b * dv, c * du + d * dv)
                               for k, depth in drilled.items()):
                        return False
                return True
            fits = _fit(sources, targets, mirrored=profile.mirror, tolerance=0.01 if profile.units == "mm" else 0.02)
            assert any(agrees(fit) for fit in fits), (key, hjob.job.title)
            checked += len(holes)
    assert checked > 300


def test_an_angle_head_stops_to_be_turned_and_fixed_drills_do_not(hjobs):
    profile = HORIZONTAL_PROFILES["angle_head_low_body"]
    hjob = max(hjobs, key=lambda j: len({(b.dx, b.dy) for b in j.bores}))
    text = generate_horizontal(hjob, profile).text
    turns = text.count("Turn the angle head")
    heads = re.findall(r"\(MOBILYA HEAD ([XY][+-])\)", text)
    assert turns == len(heads) >= 2 and text.count("\nM0\n") >= turns
    assert "Turn the angle head" not in generate_horizontal(hjob, DEFAULT_PROFILE).text
    # The body below the drill keeps the moves over the panel higher.
    assert re.search(r"travel Z 16\b", text)


def test_the_horizontal_validator_catches_unsafe_programs(hjobs, english):
    profile = DEFAULT_PROFILE
    hjob = next(j for j in hjobs if any(b.depth > 30 for b in j.bores)          # deep holes, an angle head turned
                and "(MOBILYA HEAD X+)" in generate_horizontal(j, profile).text)
    text = generate_horizontal(hjob, profile).text
    assert validate_horizontal(hjob, profile, text).ok
    lines = text.splitlines()
    first_in = next(i for i, line in enumerate(lines) if line.startswith("G1 X"))
    first_down = next(i for i, line in enumerate(lines) if line.startswith("G1 Z"))

    def problems(new_lines, other=profile):
        return " | ".join(validate_horizontal(hjob, other, "\n".join(new_lines)).problems)
    # Down over the panel instead of beside it.
    assert "off a hole" in problems(lines[:first_down] + ["G0 X100 Y100"] + lines[first_down:])
    # A rapid move into material not drilled yet.
    assert "rapid move into the panel" in problems(lines[:first_in] + [lines[first_in].replace("G1", "G0")]
                                                   + lines[first_in + 1:])
    # Deeper than the hole: 30 mm further along the way the drill goes in (from where it stood before).
    start = next(line for line in reversed(lines[:first_in]) if line.startswith("G0 X"))

    def at(line, axis):
        return float(re.search(axis + r"(-?[\d.]+)", line).group(1))
    axis = "X" if abs(at(lines[first_in], "X") - at(start, "X")) > 1e-6 else "Y"
    value, before = at(lines[first_in], axis), at(start, axis)
    further = value + 30 if value > before else value - 30
    deeper = re.sub(axis + r"-?[\d.]+", f"{axis}{further:g}", lines[first_in], count=1)
    assert "too deep" in problems(lines[:first_in] + [deeper] + lines[first_in + 1:])
    # A hole left out.
    start = next(i for i, line in enumerate(lines) if "MOBILYA OP HDRILL" in line)
    end = next(i for i, line in enumerate(lines[start:], start) if line == "G0 Z9") + 1
    assert "not drilled" in problems(lines[:start + 1] + lines[end:])
    # The head pointing the wrong way for its drill.
    assert "cannot point" in problems([line.replace("(MOBILYA HEAD X+)", "(MOBILYA HEAD X-)") for line in lines])
    # A unit whose body reaches 12 mm below the drill would touch the table at a 9 mm hole height.
    assert "touch the table" in problems(lines, replace(profile, horizontal_low=12.0))
    # The spindle stopped.
    assert "without the spindle" in problems(["M5" if line.startswith("M3") else line for line in lines])


def test_holes_the_unit_cannot_drill_are_left_out_with_a_reason(hjobs, english):
    hjob = next(j for j in hjobs if any(b.depth > 30 for b in j.bores))
    short = replace(DEFAULT_PROFILE, horizontal=tuple(replace(d, reach=25.0) for d in DEFAULT_PROFILE.horizontal))
    holes, warnings = plan_holes(hjob, short)
    assert len(holes) < len(hjob.bores) and any("deeper than the horizontal drill reaches" in w for w in warnings)
    only_x = replace(DEFAULT_PROFILE, horizontal=DEFAULT_PROFILE.horizontal[:1])
    _, warnings = plan_holes(hjob, only_x)
    assert any("No horizontal drill" in w for w in warnings)
    low = replace(DEFAULT_PROFILE, horizontal_low=12.0)
    holes, warnings = plan_holes(hjob, low)
    assert not holes and any("touch the table" in w for w in warnings)


def test_horizontal_unit_settings_are_checked_and_old_profiles_keep_their_tools():
    with pytest.raises(FurnitureError):
        replace(DEFAULT_PROFILE, horizontal=(replace(DEFAULT_PROFILE.horizontal[0], number=1),)).check()
    with pytest.raises(FurnitureError):
        replace(DEFAULT_PROFILE, horizontal=(replace(DEFAULT_PROFILE.horizontal[0], directions=("Z+",)),)).check()
    with pytest.raises(FurnitureError):
        replace(DEFAULT_PROFILE, horizontal_clearance=0.0).check()
    assert MachineProfile.from_json(HORIZONTAL_PROFILES["angle_head_low_body"].to_json()) == \
        HORIZONTAL_PROFILES["angle_head_low_body"]
    # A profile saved before E++ with its own tool T21: the unit's drills are numbered after it.
    data = replace(DEFAULT_PROFILE, tools=DEFAULT_PROFILE.tools + (replace(DEFAULT_PROFILE.tools[1], number=21),)
                   ).to_json()
    del data["horizontal"]
    profile = MachineProfile.from_json(data)
    assert [d.number for d in profile.horizontal] == list(range(22, 30))


def test_the_horizontal_picture_shows_every_hole_and_the_path(hjobs):
    hjob = hjobs[0]
    check = validate_horizontal(hjob, DEFAULT_PROFILE, generate_horizontal(hjob, DEFAULT_PROFILE).text)
    root = ElementTree.fromstring(horizontal_svg(hjob, DEFAULT_PROFILE, check.moves))
    ns = "{http://www.w3.org/2000/svg}"
    assert len(root.findall(f".//{ns}rect")) == len(hjob.bores) + 2        # background, panel, one per hole
    assert root.findall(f".//{ns}polyline")


def test_cnc_export_writes_horizontal_programs_only_when_chosen(project, tmp_path):
    entries = project[1][:3]
    plain = export_cnc(entries, tmp_path / "plain", DEFAULT_PROFILE, ("dxf", "gcode"))
    readme_plain = (tmp_path / "plain" / "README.txt").read_text(encoding="utf-8")
    assert "yatay delme ünitesi ister" in readme_plain and "Yatay delme programları" not in readme_plain
    result = export_cnc(entries, tmp_path / "h", DEFAULT_PROFILE, ("dxf", "gcode", "svg", "horizontal"))
    names = set(os.listdir(tmp_path / "h"))
    programs = sorted(n for n in names if "__Yatay_delme" in n and n.endswith(".nc"))
    assert len(programs) == len(horizontal_jobs(entries)) and not result.warnings
    assert all(n.replace(".nc", ".svg") in names for n in programs)
    readme = (tmp_path / "h" / "README.txt").read_text(encoding="utf-8")
    assert "Yatay delme programları" in readme and "aşağıdaki yatay delme programlarına bakın" in readme
    assert "T21 Ø8" in readme
    both = export_cnc(entries, tmp_path / "b", DEFAULT_PROFILE, ("dxf", "edge", "horizontal"))
    assert both.files > plain.files
    assert "kenar programlarına ve yatay delme programlarına" in (tmp_path / "b" / "README.txt").read_text(
        encoding="utf-8")


# ------------------------------------------------------------------ 3 second-side (flip) programs
FLIP_PROFILES = {
    "grbl_x": DEFAULT_PROFILE,
    "grbl_y": replace(DEFAULT_PROFILE, flip_axis="y"),
    "linuxcnc_onion_top_right": replace(DEFAULT_PROFILE, dialect="linuxcnc", sheet_hold="onion", origin="top_right"),
    "fanuc_inch_table": replace(FANUC, units="inch", z_zero="table", flip_axis="y"),
    "mirrored_free": replace(DEFAULT_PROFILE, mirror=True, router_nesting="free"),
}


def _flips(project, profile):
    from mobilya.services.flip_cnc import second_sides
    from mobilya.services.sheet_cnc import part_sources, sheet_plan
    analysis, entries, catalog, worktops = project
    sources = part_sources(entries, worktops)
    plan, warnings = sheet_plan(analysis.rows, catalog, profile, sources, "M1")
    assert not warnings
    return plan, sources, second_sides(plan.sheets, sources, profile)


@pytest.mark.parametrize("key", FLIP_PROFILES)
def test_every_second_side_passes_its_checks(project, key):
    from mobilya.services.flip_cnc import generate_flip, validate_flip
    profile = FLIP_PROFILES[key]
    plan, sources, flips = _flips(project, profile)
    expected = {pid for pid, source in sources.items() if source.other is not None}
    placed = {p.part_id for s in plan.sheets for p in s.parts}
    assert {f.part_id for f in flips} == expected & placed and len(flips) >= 9
    assert any("-WT-" in f.part_id for f in flips)                  # bolt pockets under the joined worktops
    for flip in flips:
        program = generate_flip(flip, profile)
        check = validate_flip(flip, profile, program.text)
        assert check.ok, (flip.part_id, check.problems[:3])
        assert not program.warnings
        _ascii_program(program.text)
        assert f"SECOND SIDE of {flip.part_id}" in program.text and "never mirrored" in program.text
        if profile.dialect == "fanuc":
            _fanuc_frame(program.text)


def test_second_sides_land_where_the_drilling_plan_says_after_the_flip(project):
    """Independent of the flip writer: the first face's holes on the sheet fix how the part lies; the second face's
    3D holes, turned over about the profile's axis, must be where the simulated second program drills them."""
    from mobilya.services.flip_cnc import generate_flip, validate_flip
    entries = project[1]
    checked = 0
    for key in ("grbl_x", "grbl_y"):
        profile = FLIP_PROFILES[key]
        plan, _, flips = _flips(project, profile)
        parts = {p.part_id: (sheet, p) for sheet in plan.sheets for p in sheet.parts}
        for flip in flips:
            if "-WT-" in flip.part_id:
                continue
            sheet, placed = parts[flip.part_id]
            entry = next(e for e in entries if flip.part_id.startswith(e.code + "-"))
            role = next(r for r in entry.plan.roles() if entry.part_id(r) == flip.part_id)
            part = next(p for p in entry.cabinet.parts() if p.role == role)
            views = [v for v in entry.plan.face_views(role) if v.face[0] == part.thickness_axis]
            first = next(v for v in views if v.name == placed.face)
            second = next(v for v in views if v is not first)
            a_holes = [h for _, _, h in first.points if not h.angled]
            a_points = [_seen_from_above(h.origin, part.thickness_axis, first.face[1]) for h in a_holes]
            fits = _fit(a_points, [(b.x, b.y) for b in placed.bores])
            predictions = set()
            for (m, shift) in fits:
                (a, b), (c, d) = m
                result = []
                for _, _, hole in second.points:
                    if hole.angled:
                        continue
                    p = _seen_from_above(hole.origin, part.thickness_axis, first.face[1])
                    x = a * p[0] + b * p[1] + shift[0] - placed.x
                    y = c * p[0] + d * p[1] + shift[1] - placed.y
                    result.append((round(x, 2), round(placed.size_y - y, 2)) if flip.axis == "x"
                                  else (round(placed.size_x - x, 2), round(y, 2)))
                predictions.add(tuple(sorted(result)))
            if len(predictions) != 1:      # the first face's holes alone do not fix the part (symmetric pattern)
                continue
            check = validate_flip(flip, profile, generate_flip(flip, profile).text)
            plunges = sorted({(round(m.end[0], 2), round(m.end[1], 2)) for m in check.moves if m.kind == "feed"
                              and m.start[:2] == m.end[:2] and m.end[2] < m.start[2] and -m.end[2] > 0.5})
            drills = [p for p in predictions.pop()]
            for point in drills:
                assert any(math.dist(point, q) < 0.02 for q in plunges), (key, flip.part_id, point)
            # Turned over, never mirrored: the second face as seen from outside maps by a pure rotation.
            b_points = [_seen_from_above(h.origin, part.thickness_axis, second.face[1]) for _, _, h in second.points
                        if not h.angled]
            assert _fit(b_points, drills, tolerance=0.02), (key, flip.part_id)
            checked += 1
    assert checked >= 6


def test_the_flip_check_refuses_a_mirrored_second_side(project, english):
    from mobilya.services.flip_cnc import generate_flip, validate_flip
    _, _, flips = _flips(project, DEFAULT_PROFILE)
    flip = flips[0]
    (a, pa), (b, pb), (c, pc) = flip.mapping
    mirrored = replace(flip, mapping=((a, (flip.job.width - pa[0], pa[1])), (b, (flip.job.width - pb[0], pb[1])),
                                      (c, (flip.job.width - pc[0], pc[1]))))
    text = generate_flip(flip, DEFAULT_PROFILE).text
    assert validate_flip(flip, DEFAULT_PROFILE, text).ok
    assert any("mirrored" in p for p in validate_flip(mirrored, DEFAULT_PROFILE, text).problems)


def test_cnc_export_writes_second_sides_with_the_sheet_pages(project, tmp_path, qt_app):
    from mobilya.ui.sheet_pdf import part_notes, write_sheet_pdf
    analysis, entries, catalog, worktops = project
    sheet_only = export_cnc(entries, tmp_path / "s", DEFAULT_PROFILE, ("sheet",), worktops, catalog, analysis.rows,
                            "M1")
    assert not sheet_only.second_sides and "İkinci yüz programları" not in (tmp_path / "s" / "README.txt").read_text(
        encoding="utf-8")
    result = export_cnc(entries, tmp_path / "f", DEFAULT_PROFILE, ("sheet", "flip"), worktops, catalog, analysis.rows,
                        "M1")
    names = set(os.listdir(tmp_path / "f"))
    assert result.second_sides and all(f"{f.job.stem}.nc" in names and f"{f.job.stem}.svg" in names
                                       for f in result.second_sides)
    assert all(re.fullmatch(r"M1-SH\d\d__M1-(D\d+|WT)-\d[0-9A-Z]*__ikinci_yuz", f.job.stem) for f in result.second_sides)
    assert result.files == sheet_only.files + 2 * len(result.second_sides)
    readme = (tmp_path / "f" / "README.txt").read_text(encoding="utf-8")
    assert "İkinci yüz programları" in readme and all(f.job.stem in readme for f in result.second_sides)
    sheet = next(s for s in result.sheets if any(f.sheet_id == s.sheet_id for f in result.second_sides))
    notes = part_notes(sheet, result.second_sides)
    assert any("ikinci yüz" in text for texts in notes.values() for text in texts)
    path = write_sheet_pdf(list(result.sheets), DEFAULT_PROFILE, tmp_path / "f" / "sheets.pdf", "", result.second_sides)
    assert os.path.getsize(path) > 1000


# ------------------------------------------------------------------ 4 free nesting with part-in-part
@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("key", ["grbl_tabs", "linuxcnc_onion", "inch_turned", "table_zero"])
def test_free_router_nesting_never_overlaps_and_needs_no_more_sheets(project, key):
    from tests.test_stage_eplus import SHEET_PROFILES
    from mobilya.services.nesting import layout_problems, nest
    from mobilya.services.sheet_cnc import drop_holes, generate_sheet, part_sources, sheet_plan, validate_sheet
    analysis, entries, catalog, worktops = project
    sources = part_sources(entries, worktops)
    saw, _ = sheet_plan(analysis.rows, catalog, SHEET_PROFILES[key], sources, "M1")
    profile = replace(SHEET_PROFILES[key], router_nesting="free")
    free, warnings = sheet_plan(analysis.rows, catalog, profile, sources, "M1")
    assert not warnings and free.method == "free" and free.renested
    assert len(free.sheets) <= len(saw.sheets)
    placed = sorted(p.part_id for s in free.sheets for p in s.parts)
    assert placed == sorted(p.part_id for s in saw.sheets for p in s.parts) and len(set(placed)) == len(placed)
    router = replace(catalog, kerf=free.gap, trim=free.trim)
    for layout in nest(analysis.rows, router, "free", drop_holes(sources, profile)).layouts:
        assert not layout_problems(layout, free.gap, drop_holes(sources, profile))
    for sheet in free.sheets:
        for part in sheet.parts:       # grain: a part with grain on a grained sheet lies along the sheet length
            row = next(r for r in analysis.rows if part.part_id in [b.strip() for b in r.part_id.split(",")])
            sheet_material = catalog.sheet_for(row.material, row.thickness)
            if sheet_material.grain and row.grain:
                assert part.rotated == (row.grain == "width")
        program = generate_sheet(sheet, profile)
        check = validate_sheet(sheet, profile, program.text)
        assert check.ok, (sheet.sheet_id, check.problems[:3])


def _pip_project():
    run = [Cabinet(width=600, door_count=1, height=820, depth=560, plinth_height=100, worktop_thickness=38),
           Cabinet(width=1000, door_count=2, cutout="sink", cutout_width=860, cutout_depth=480, height=820, depth=560,
                   plinth_height=100, worktop_thickness=38)]
    analysis, entries, catalog, worktops = build([(run[0], 0.0, 0.0, "Alt 1"), (run[1], 600.0, 0.0, "Alt 2")])
    rows = [r for r in analysis.rows if r.group == "worktop"]
    rows += [CutlistRow("Kesme tahtası", 1, 450, 300, 38, "Laminat Tezgah", "Ek", part_id="M1-D9-01"),
             CutlistRow("Pervaz", 1, 700, 80, 38, "Laminat Tezgah", "Ek", part_id="M1-D9-02")]
    return rows, entries, catalog, worktops


@pytest.mark.parametrize("hold", ["tabs", "onion"])
def test_small_parts_are_nested_in_a_worktop_cut_out_and_cut_out_before_it(hold, english):
    from mobilya.services.sheet_cnc import drops, generate_sheet, part_sources, sheet_plan, validate_sheet
    rows, entries, catalog, worktops = _pip_project()
    profile = replace(DEFAULT_PROFILE, router_nesting="free", sheet_hold=hold)
    plan, warnings = sheet_plan(rows, catalog, profile, part_sources(entries, worktops), "M1")
    assert not warnings and len(plan.sheets) == 1
    assert plan.inner == {"M1-D9-01": "M1-WT-01", "M1-D9-02": "M1-WT-01"}
    sheet = plan.sheets[0]
    (area, guests), = drops(sheet)["M1-WT-01"]
    for guest in guests:                            # the gap all round inside the cut-out
        part = next(p for p in sheet.parts if p.part_id == guest)
        assert min(part.x - area.x0, part.y - area.y0, area.x1 - part.x - part.size_x,
                   area.y1 - part.y - part.size_y) >= plan.gap - 1e-6
    text = generate_sheet(sheet, profile).text
    check = validate_sheet(sheet, profile, text)
    assert check.ok, check.problems[:3]
    ops = [line for line in text.splitlines() if "MOBILYA OP" in line]
    cutout = next(i for i, line in enumerate(ops) if "CUTOUT PART M1-WT-01" in line)
    assert all(i < cutout for i, line in enumerate(ops) if "CONTOUR PART M1-D9" in line)
    assert all(i > cutout for i, line in enumerate(ops) if "CONTOUR PART M1-WT-01" in line and "THROUGH" in line)
    # The other order frees the drop with the small parts still in it: refused.
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if "CUTOUT PART M1-WT-01" in line)
    end = next(i for i, line in enumerate(lines[start + 1:], start + 1) if "MOBILYA OP" in line)
    first = next(i for i, line in enumerate(lines) if "CONTOUR PART M1-D9" in line)
    moved = lines[:first] + lines[start:end] + lines[first:start] + lines[end:]
    assert any("comes free before" in p for p in validate_sheet(sheet, profile, "\n".join(moved)).problems)
    # The saw plan never nests in a cut-out (a saw cannot reach it).
    saw, _ = sheet_plan(rows, catalog, DEFAULT_PROFILE, part_sources(entries, worktops), "M1")
    assert not saw.inner and not any(drops(s) for s in saw.sheets)


def test_the_layout_check_finds_parts_too_close_or_off_the_sheet():
    from mobilya.services.nesting import Placement as Placed, SheetLayout, layout_problems
    layout = SheetLayout("Suntalam", 18, 2800, 2100, 10, 7, placements=[
        Placed("a", 10, 10, 500, 300, False, "A"), Placed("b", 515, 10, 500, 300, False, "B"),
        Placed("c", 2400, 1900, 400, 300, False, "C")])
    problems = layout_problems(layout, 7.0)
    assert any("A and B" in p for p in problems) and any("C leaves" in p for p in problems)
    inside = SheetLayout("Tezgah", 38, 4100, 650, 10, 7, placements=[
        Placed("w", 10, 10, 2000, 600, False, "W"), Placed("s", 700, 100, 300, 200, False, "S")])
    assert layout_problems(inside, 7.0)
    assert not layout_problems(inside, 7.0, lambda key, *_: [(600, 80, 1100, 400)] if key == "W" else [])


def test_free_nesting_never_needs_more_sheets_than_the_saw_plan():
    from mobilya.services.nesting import layout_problems, nest
    catalog = replace(load_catalog(ROOT_CATALOG), kerf=7.0, trim=10.0)
    rows = [CutlistRow("Yan", 1, 2000, 1000, 18, "Suntalam", "A", part_id="M1-D1-01"),
            CutlistRow("Yan", 1, 1000, 760, 18, "Suntalam", "A", part_id="M1-D1-02"),
            CutlistRow("Raf", 1, 760, 1053, 18, "Suntalam", "A", part_id="M1-D1-03"),
            CutlistRow("Raf", 1, 1753, 1053, 18, "Suntalam", "A", part_id="M1-D1-04")]
    saw = nest(rows, catalog)
    free = nest(rows, catalog, "free")
    assert len(free.layouts) <= len(saw.layouts)
    for layout in free.layouts:
        assert not layout_problems(layout, 7.0)


# ------------------------------------------------------------------ interface
def test_machine_dialog_has_the_new_settings(qt_app):
    from mobilya.ui.machine_dialog import MachineDialog
    dialog = MachineDialog(DEFAULT_PROFILE)
    assert dialog.collect() == DEFAULT_PROFILE
    assert dialog.dialect.findData("fanuc") >= 0 and dialog.horizontal.rowCount() == len(DEFAULT_PROFILE.horizontal)
    dialog.dialect.setCurrentIndex(dialog.dialect.findData("fanuc"))
    dialog.router_nesting.setCurrentIndex(dialog.router_nesting.findData("free"))
    dialog.flip_axis.setCurrentIndex(dialog.flip_axis.findData("y"))
    dialog.horizontal_low.setValue(4)
    dialog.horizontal.item(0, 7).setText("x+ y-")                  # an angle head; lower case accepted
    profile = dialog.collect()
    assert (profile.dialect, profile.router_nesting, profile.flip_axis, profile.horizontal_low) == \
        ("fanuc", "free", "y", 4.0)
    assert profile.horizontal[0].directions == ("X+", "Y-")
    assert MachineProfile.from_json(profile.to_json()) == profile
    dialog.horizontal.item(1, 7).setText("Z+")
    with pytest.raises(FurnitureError):
        dialog.collect()
    dialog.show_profile(DEFAULT_PROFILE)
    assert dialog.collect() == DEFAULT_PROFILE
    dialog.close()


def test_holes_tab_offers_horizontal_and_second_side_programs(qt_app, tmp_path):
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        checks = window.cnc_checks
        assert {"horizontal", "flip"} <= set(checks) and not checks["horizontal"].isChecked()
        assert not checks["flip"].isEnabled()                        # second sides need the sheet programs
        checks["flip"].setChecked(True)
        assert "flip" not in window.cnc_formats()
        checks["sheet"].setChecked(True)
        assert checks["flip"].isEnabled() and "flip" in window.cnc_formats()
        checks["horizontal"].setChecked(True)
        load(window)
        window.drill_scope.setCurrentIndex(window.drill_scope.findData("project"))
        window.export_cnc_path(tmp_path / "cnc")
        names = os.listdir(tmp_path / "cnc")
        assert "sheets.pdf" in names and any("__Yatay_delme" in n for n in names)
        window.outputs.resize(1000, 700)
        assert window.outputs.minimumSizeHint().width() <= 1000
    finally:
        close(window)
