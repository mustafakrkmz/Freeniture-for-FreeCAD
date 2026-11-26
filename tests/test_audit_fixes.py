"""Regressions of the 19 October 2026 audit (Output2026-10-19/02_KRITIK_YAZILIM_HATALARI.md): F01-F04, F07."""
from types import SimpleNamespace

import pytest

from mobilya.cad import worktops


# --- F03: the worktop group never takes a user's object with it ---------------------------------------
class _Doc:
    def __init__(self, root):
        self.Objects, self.removed = [root, *root.Group], []

    def getObject(self, name):
        return next((o for o in self.Objects if o.Name == name), None)

    def removeObject(self, name):
        self.removed.append(name)


def _group(*children):
    root = SimpleNamespace(Name="Worktops", FurnitureKind=worktops.KIND, Group=list(children), Origin=None,
                           isDerivedFrom=lambda kind: kind == "App::Part")
    return root


def test_removing_the_last_worktop_stops_at_a_users_object_and_deletes_nothing():
    ours = SimpleNamespace(Name="Worktop", FurnitureOwner="Worktops", FurnitureRole="worktop_1",
                           isDerivedFrom=lambda kind: False)
    users = SimpleNamespace(Name="UserFixture", isDerivedFrom=lambda kind: False)
    root = _group(ours, users)
    doc = _Doc(root)
    with pytest.raises(RuntimeError, match="Tezgâh grubunda"):
        worktops.remove(doc)
    assert doc.removed == [] and root.Group == [ours, users]


@pytest.mark.parametrize("owner", ["", "Worktops001", None])
def test_a_child_with_a_broken_owner_is_not_ours_either(owner):
    stray = SimpleNamespace(Name="Worktop", FurnitureOwner=owner, isDerivedFrom=lambda kind: False)
    doc = _Doc(_group(stray))
    with pytest.raises(RuntimeError):
        worktops.remove(doc)
    assert doc.removed == []


def test_an_own_group_is_still_removed_whole():
    ours = SimpleNamespace(Name="Worktop", FurnitureOwner="Worktops", isDerivedFrom=lambda kind: False)
    root = _group(ours)
    doc = _Doc(root)
    worktops.remove(doc)
    assert doc.removed == ["Worktop", "Worktops"]
    empty = _Doc(_group())
    worktops.remove(empty)
    assert empty.removed == ["Worktops"]


# --- F01: splitting a worktop always moves on, or says why it cannot ---------------------------------
from mobilya.domain import layout
from mobilya.domain.cabinet import MAX_CUTOUT_WIDTH, Cabinet


def test_a_cut_out_wider_than_a_slab_allows_is_refused_by_the_cabinet():
    assert MAX_CUTOUT_WIDTH == layout.MAX_WORKTOP_LENGTH - 2 * layout.MIN_CUTOUT_JOINT
    with pytest.raises(ValueError, match="en fazla 3880 mm"):
        Cabinet(width=6000, height=820, depth=560, shelf_count=0, worktop_thickness=38, cutout="sink",
                cutout_width=5000, cutout_depth=460)
    Cabinet(width=6000, height=820, depth=560, shelf_count=0, worktop_thickness=38, cutout="sink",
            cutout_width=MAX_CUTOUT_WIDTH, cutout_depth=460)


def _cut_out_piece(width):
    piece = layout._Piece(0, 6000, 0, 600, "X", ["Base"])
    piece.cutouts = [SimpleNamespace(x0=400 + layout.MIN_CUTOUT_JOINT, x1=400 + layout.MIN_CUTOUT_JOINT + width,
                                     y0=70, y1=530)]
    return piece


def test_a_cut_out_longer_than_a_slab_stops_the_split_with_an_error_instead_of_looping():
    calls = []
    original = layout._Piece.cut

    def counted(self, low, high):
        calls.append((low, high))
        assert len(calls) < 50, "the split does not move on"
        return original(self, low, high)

    layout._Piece.cut = counted
    try:
        with pytest.raises(ValueError, match="kesiti küçültün"):
            layout._split(_cut_out_piece(5000), layout.MAX_WORKTOP_LENGTH)
    finally:
        layout._Piece.cut = original
    assert all(high > low for low, high in calls)


@pytest.mark.parametrize("length", [0, -100, float("nan"), float("inf")])
def test_the_slab_length_must_be_a_positive_finite_number(length):
    with pytest.raises(ValueError, match="pozitif"):
        layout._split(_cut_out_piece(500), length)


def test_a_cut_out_that_fits_still_splits_into_boards_that_move_on():
    pieces = layout._split(_cut_out_piece(3000), layout.MAX_WORKTOP_LENGTH)
    spans = [p.along() for p in pieces]
    assert spans[0][0] == 0 and spans[-1][1] == 6000
    assert all(high > low for low, high in spans)
    assert all(a[1] == b[0] for a, b in zip(spans, spans[1:]))


# --- F02: slanted bolt channels keep their direction on the second side; MPR refuses them -----------------
from dataclasses import replace as _replace

from mobilya.services.machining import DEFAULT_PROFILE, Area, moved_area, square_area


@pytest.fixture(scope="module", params=[120, 75])
def angled_worktops(request):
    from mobilya.domain.layout import worktop_joints, worktop_pieces
    from mobilya.services.drilling_export import worktop_stem
    from mobilya.services.machining import worktop_jobs
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze
    from tests.helpers import ROOT_CATALOG
    from tests.test_stage_kplus import angled_run, with_parts
    _, models = angled_run(request.param, (600,) * (3 if request.param < 90 else 4))
    catalog = load_catalog(ROOT_CATALOG)
    analysis = analyze(with_parts(models), catalog, None, "M1")
    pieces = worktop_pieces(analysis.models)
    jobs = worktop_jobs(pieces, worktop_joints(pieces), "M1", lambda p, side: worktop_stem(p, side, "M1"))
    rows = [row for row in analysis.rows if "-WT-" in (row.part_id or "")]
    assert any(area.angle % 90 for job in jobs for area in job.areas)     # the case of the audit
    return catalog, jobs, rows


def _second_sides(angled_worktops, axis):
    from mobilya.services.flip_cnc import second_sides
    from mobilya.services.sheet_cnc import part_sources, sheet_plan
    catalog, jobs, rows = angled_worktops
    profile = _replace(DEFAULT_PROFILE, flip_axis=axis)
    sources = part_sources([], jobs)
    plan, warnings = sheet_plan(rows, catalog, profile, sources, "M1")
    assert not warnings
    return profile, second_sides(plan.sheets, sources, profile), jobs


@pytest.mark.parametrize("axis, turn", [("x", 180.0), ("y", 0.0)])
def test_slanted_bolt_channels_turn_with_the_board_on_its_second_side(angled_worktops, axis, turn):
    from mobilya.services.flip_cnc import generate_flip, validate_flip
    profile, flips, jobs = _second_sides(angled_worktops, axis)
    assert len(flips) == 2
    for flip in flips:
        source = next(j for j in jobs if j.part_id == flip.part_id and j.stem.endswith("__bottom"))
        want = sorted(round((a.angle + turn + 180) % 180, 3) for a in source.areas)
        got = sorted(round((a.angle + 180) % 180, 3) for a in flip.job.areas)
        assert got == want and all(want)                      # never flattened to 0°
        check = validate_flip(flip, profile, generate_flip(flip, profile).text)
        assert check.ok, check.problems[:3]


def test_the_flip_check_follows_the_face_not_the_writer(angled_worktops):
    """A second side whose channels lost their direction (the audit's output) fails its own check."""
    from mobilya.services.flip_cnc import generate_flip, validate_flip
    profile, flips, _ = _second_sides(angled_worktops, "x")
    flip = flips[0]
    flattened = tuple(_replace(a, angle=0.0) for a in flip.job.areas)
    broken = _replace(flip, job=_replace(flip.job, areas=flattened))
    check = validate_flip(broken, profile, generate_flip(broken, profile).text)
    assert not check.ok and any("yön" in p for p in check.problems)


def test_mpr_refuses_a_slanted_channel_instead_of_writing_it_flat(angled_worktops):
    from mobilya.services.woodwop import part_sides, write_mpr
    from mobilya.services.woodwop_check import check_part, truths
    _, jobs, _ = angled_worktops
    plans = truths([], jobs)
    groups = {}
    for side in part_sides([], jobs, DEFAULT_PROFILE):
        groups.setdefault(side.key, []).append(side)
    assert groups
    for key, group in groups.items():
        texts = [write_mpr(side, DEFAULT_PROFILE) for side in sorted(group, key=lambda s: s.side)]
        problems = check_part(plans[key], texts, DEFAULT_PROFILE.flip_axis)
        assert problems and "slanted" in problems[0], problems


def test_an_area_turned_by_a_right_angle_is_written_square():
    area = Area("pocket", 10, 20, 70, 30, 5, angle=90.0)
    square = square_area(area)
    assert (square.x0, square.y0, square.x1, square.y1, square.angle) == (35, -5, 45, 55, 0.0)
    assert square_area(_replace(area, angle=180.0)) == _replace(area, angle=0.0)
    assert square_area(_replace(area, angle=30.0)) is None


def test_a_turned_placement_turns_a_slanted_area_with_it():
    """Sheet placement turned by 90° (x, y) -> (500 - y, x): centre and direction move together."""
    area = Area("pocket", 100, 40, 160, 50, 5, angle=-30.0)
    moved = moved_area(area, lambda u, v: (500 - v, u))
    assert (moved.x0 + moved.x1) / 2 == pytest.approx(455) and (moved.y0 + moved.y1) / 2 == pytest.approx(130)
    assert moved.angle == pytest.approx(60.0)
    turned = sorted((round(x, 6), round(y, 6)) for x, y in moved.corners())
    expected = sorted((round(500 - y, 6), round(x, 6)) for x, y in area.corners())
    assert turned == expected


# --- F04: a bound part broken by a native edit is not reported by its older "ok" ----------------------------
def test_a_bound_part_that_no_longer_solves_is_reported_by_its_current_error():
    from mobilya.cad.bound import health
    from mobilya.domain.bound.scene import scene_of
    from mobilya.domain.bound.solver import ERROR, OK, ORPHAN, solve
    from mobilya.domain.bound.spec import Anchor, Span
    from tests.test_stage_bp1 import F, project, shelf
    scene = scene_of(project())
    good = solve(scene, shelf())
    assert good.state == OK
    stored = SimpleNamespace(BoundState=OK, BoundProblems=[], BoundOrphans=[])
    assert health(stored, good) == (OK, [], [])
    edited = shelf()
    edited = _replace(edited, a=Span(Anchor(F("left", "+x"), 800), Anchor(F("right", "-x"))))   # GapA1 = 800
    broken = solve(scene, edited)
    assert broken.state == ERROR and broken.problems
    state, problems, _ = health(stored, broken)
    assert state == ERROR and problems == broken.problems
    # no solution at all is never taken for a healthy part
    assert health(stored, None)[0] == ERROR
    # what the model was last written with still counts when it is the worse one
    written = SimpleNamespace(BoundState=ORPHAN, BoundProblems=["x"], BoundOrphans=["a1: gone"])
    assert health(written, good) == (ORPHAN, ["x"], ["a1: gone"])


# --- F07: no NaN or infinite tool value reaches a program; a broken word fails the check ---------------
import math

from mobilya.errors import FurnitureError
from mobilya.services import gcode
from mobilya.services.machining import FaceJob, MachineProfile


def _pocket_job():
    return FaceJob("p", "", "Test — top", 100, 100, 18, "MDF", True, (),
                   (Area("pocket", 20, 20, 60, 40, 5, name="pocket"),))


@pytest.mark.parametrize("field", ["feed", "plunge", "diameter", "stepdown", "rpm"])
@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_a_profile_with_a_non_finite_tool_value_is_refused(field, value):
    tools = list(DEFAULT_PROFILE.tools)
    tools[0] = _replace(tools[0], **{field: value})
    data = _replace(DEFAULT_PROFILE, tools=tuple(tools)).to_json()
    with pytest.raises(FurnitureError):
        MachineProfile.from_json(data)
    with pytest.raises(gcode.GcodeError):
        gcode.generate(_pocket_job(), _replace(DEFAULT_PROFILE, tools=tuple(tools)))


def test_a_horizontal_drill_with_a_non_finite_speed_is_refused():
    drills = list(DEFAULT_PROFILE.horizontal)
    drills[0] = _replace(drills[0], stepdown=float("nan"))
    with pytest.raises(FurnitureError):
        _replace(DEFAULT_PROFILE, horizontal=tuple(drills)).check()


def test_the_check_refuses_a_broken_number_word_and_a_cut_without_a_feed():
    job = _pocket_job()
    text = gcode.generate(job, DEFAULT_PROFILE).text
    assert gcode.validate(job, DEFAULT_PROFILE, text).ok
    feeds = [line for line in text.splitlines() if line.startswith("G1") and " F" in line]
    assert feeds
    broken = text.replace(feeds[0], feeds[0].split(" F")[0] + " Fnan", 1)
    check = gcode.validate(job, DEFAULT_PROFILE, broken)
    assert not check.ok and any("okunamayan" in p and "Fnan" in p for p in check.problems)
    no_feed = "\n".join(line.split(" F")[0] if line.startswith(("G1", "G2", "G3")) else line
                        for line in text.splitlines())
    check = gcode.validate(job, DEFAULT_PROFILE, no_feed)
    assert not check.ok and any("ilerleme" in p for p in check.problems)
    assert gcode.word_problems("G1 X1e5 Y2\nG0 Xinf\n(comment Fnan)\n%\nO1001\n") == [
        "satır 1: okunamayan sözcük 'e5'", "satır 2: okunamayan sözcük 'Xinf'"]
