"""Stage BP4 (bound parts between faces at an angle) in plain Python: convex board solids and tilted frames, sloped
ceilings in the room, the solver (trapezoids, triangles, bevels, square and bisector corners, refusals, orphans,
expressions), joints on angled edges, and the outputs (cut list with its note and true band lengths, labels, sheet
notes, outline programs, JSON, notes) and the commands."""
from dataclasses import asdict, replace
import json
import math

import pytest

from mobilya import api
from mobilya.domain.bound.geometry import Frame, Lin
from mobilya.domain.bound.outline import EmptyBoard, Half, OpenBoard, Shape, build, hull, kind, offcuts, sides, square
from mobilya.domain.bound.rules import Joints, JointRule
from mobilya.domain.bound.scene import candidate_faces, scene_of
from mobilya.domain.bound.shaped import ShapedBoard, inset
from mobilya.domain.bound.solver import ERROR, OK, ORPHAN, Input, solve, solve_all
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span, from_native, native_values
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import Opening, Room, Slope, preset
from mobilya.i18n import tr
from mobilya.settings import Settings
from tests.api_fakes import ApiCad
from tests.kitchen_fakes import _model

C = Lin.constant
KNEE, ANGLE = 1000.0, 45.0


def attic(angle: float = ANGLE, knee: float = KNEE, **extra) -> Room:
    return replace(preset("closed", (3600, 2400, 3600, 2400), height=2600), slopes=(Slope(1, knee, angle),), **extra)


def R(role: str, side: str) -> FaceRef:
    return FaceRef("Room", role, side)


def room_scene(room: Room | None = None, **project):
    return scene_of({"cabinets": [], "room": {"name": "Room", "spec": (room or attic()).to_json()}, **project})


def partition(depth: float = 600.0, **values) -> BoundPart:
    """Square to the knee wall, 800 mm from wall 4: from wall 1 into the room, from the floor up to the slope."""
    return BoundPart(Layout("face", Anchor(R("wall_4", "-y"), 800)), Span(Anchor(R("wall_1", "-y")), None, depth, "out"),
                     Span(Anchor(R("floor", "+z")), Anchor(R("slope_1", "-z"))), label="Bölme", **values)


def trapezoid_volume(angle: float = ANGLE, depth: float = 600.0, knee: float = KNEE) -> float:
    return 18 * depth * (2 * knee + depth * math.tan(math.radians(angle))) / 2


# ---------------------------------------------------------------------------------------------- geometry
def test_a_convex_board_from_half_spaces_open_and_empty_ones_refused():
    box = [square(0, 1, C(0), "t1"), square(0, -1, C(18), "t2"), square(1, 1, C(0), "a1"), square(1, -1, C(600), "a2"),
           square(2, 1, C(0), "b1")]
    slope = Half((0.0, -math.sin(math.radians(45)), -math.cos(math.radians(45))), C(-math.cos(math.radians(45)) * 1000),
                 "b2")
    solid = build(box + [slope])
    assert solid.volume == pytest.approx(18 * 600 * (1000 + 400) / 2)
    assert solid.bounds() == ((0, 0, 0), pytest.approx((18, 600, 1000)))
    shape = solid.shape((0, 0, 0))
    assert Shape.from_json(json.loads(json.dumps(shape.to_json()))) == shape
    assert kind(shape.projected(1, 2)) == "trapezoid" and shape.edge_length("b2", 0) == pytest.approx(600 * 2 ** 0.5)
    assert sides(shape) == ("+x", "-x", "+y", "-y", "-z")          # the slope is no side of the box
    pieces = offcuts(solid, (0, 0, 0), (18, 600, 1000))
    assert len(pieces) == 1 and pieces[0].volume > 18 * 600 * 600 / 2
    with pytest.raises(OpenBoard):
        build(box)
    with pytest.raises(EmptyBoard):
        build(box + [square(2, -1, C(-10), "b2")])
    assert kind([(0, 0), (10, 0), (0, 5)]) == "triangle" and kind([(0, 0), (10, 0), (10, 5), (0, 5)]) == "rectangle"
    assert kind([(0, 0), (10, 0), (12, 5), (1, 7)]) == "quadrilateral"
    assert hull([(0, 0), (1, 1), (2, 0), (1, 0.5), (1, -1)]) == [(0, 0), (1, -1), (2, 0), (1, 1)]
    assert inset([(0, 0), (100, 0), (100, 50), (0, 50)], [1, 0, 0, 0]) == [(0, 1), (100, 1), (100, 50), (0, 50)]


def test_a_tilted_frame_and_an_untilted_one_as_before():
    plain = Frame(100, 50, 0, 30)
    assert plain.to_json() == {"x": 100, "y": 50, "z": 0, "angle": 30} and Frame.from_json(plain.to_json()) == plain
    tilted = Frame(100, 50, 1000, 90, -45)
    assert Frame.from_json(tilted.to_json()) == tilted
    point = (120.0, -340.0, 25.0)
    assert tilted.local(tilted.world(point)) == pytest.approx(point)
    assert tilted.axis(2) == pytest.approx((math.sin(math.radians(45)) * -1, 0.0, math.cos(math.radians(45))))


# ---------------------------------------------------------------------------------------------- the room
def test_sloped_ceilings_in_the_room():
    room = attic()
    assert room.ceiling_at(1800, -100) == pytest.approx(KNEE + 100) and room.ceiling_at(1800, -2000) == 2600
    assert room.slope_reach(room.slopes[0]) == pytest.approx(1600)
    assert Room.from_json(json.loads(json.dumps(room.to_json()))) == room
    assert "slopes" not in preset("closed").to_json()                  # rooms without slopes keep their form
    two = Slope(2, 900, height=1900, run=1000)
    assert two.angle == pytest.approx(45.0)
    for bad in ({"angle": 2}, {"angle": 85}, {"knee": -5}, {"height": 500, "run": 100, "knee": 900}):
        with pytest.raises(ValueError):
            Slope(1, **{"knee": 1000, **bad})
    with pytest.raises(ValueError, match=tr("A wall has one sloped ceiling at most.")):
        replace(preset("closed"), slopes=(Slope(1), Slope(1, 1200)))
    with pytest.raises(ValueError):
        replace(preset("closed"), slopes=(Slope(1, 2700),))           # above the flat ceiling
    with pytest.raises(ValueError):
        replace(preset("single"), slopes=(Slope(3),))                  # no wall 3
    window = Opening(1, "window", 1, 1000, 1000, 1000, 900)            # 1900 high on the knee wall (1000)
    with pytest.raises(ValueError) as above:
        attic(openings=(window,))
    assert str(above.value) == tr("{name} reaches above the sloped ceiling: the ceiling is {height} mm high there.",
                                  name=window.name, height="1000")
    assert attic(openings=(replace(window, height=100),)).openings
    labels = [row["label"] for row in candidate_faces(room_scene()) if row["role"] == "slope_1"]
    assert labels == [f"{tr('Room')} ▸ {tr('Sloped ceiling {number}', number=1)}"]


# ---------------------------------------------------------------------------------------------- solving
def test_a_partition_under_the_slope_is_a_trapezoid_that_follows_it():
    solution = solve(room_scene(), partition(), "BoundPart", params="P")
    assert solution.state == OK and solution.axes == {"t": 1, "a": 0, "b": 2}
    copy = solution.copies[0]
    assert copy.shaped and copy.size == pytest.approx((600, 18, 1600))
    assert copy.outline.volume == pytest.approx(trapezoid_volume())
    board = ShapedBoard(solution.board(copy), copy.outline.shape(copy.position))
    assert board.kind == "trapezoid" and board.text() == tr("{shape} {length} × {width} × {thickness} mm",
                                                            shape=tr("trapezoid"), length="1600/1000", width="600",
                                                            thickness="18")
    assert board.angles() == {"b2": 45.0} and not board.bevels()
    # The box is still the native expressions of the faces (the room's walls and slope are constants).
    assert copy.low[0].expression() == "-P.GapA1 - P.SizeA + 2400 mm"
    assert "P.SizeA" in copy.high[2].expression()                      # the higher end follows the size
    steeper = solve(room_scene(attic(50)), partition(), "BoundPart")
    assert steeper.copies[0].outline.volume == pytest.approx(trapezoid_volume(50))
    # The size natively: SizeA 800 in FreeCAD's property editor gives what the solver gives for 800.
    values = {"P.GapA1": 0, "P.SizeA": 800, "P.GapB1": 0, "P.GapB2": 0, "P.StartGap": 800, "P.Thickness": 18}
    deeper = solve(room_scene(), partition(800))
    assert [(hi - lo).evaluate(values) for lo, hi in zip(copy.low, copy.high)] == pytest.approx(deeper.copies[0].size)


def test_shelves_under_the_slope_get_bevelled_backs_and_square_corners():
    shelves = BoundPart(Layout("spread", Anchor(R("floor", "+z"), 300), Anchor(R("ceiling", "-z"), 900), count=2),
                        Span(Anchor(R("wall_4", "-y")), Anchor(R("wall_2", "-y"))),
                        Span(Anchor(R("slope_1", "-z")), None, 400, "out"), label="Raf")
    solution = solve(room_scene(), shelves, "Raf")
    assert solution.state == OK and [c.size for c in solution.copies] == [pytest.approx((3600, 400, 18))] * 2
    shape = solution.copies[0].outline.shape(solution.copies[0].position)
    board = ShapedBoard(solution.board(solution.copies[0]), shape)
    assert board.bevels() == {"b1": 45.0} and board.kind == "rectangle"
    assert tr("bevel {angle}°", angle="45") in board.text()
    square_back = solve(room_scene(), replace(shelves, corners={"b1": "square"}), "Raf")
    assert square_back.state == OK and not square_back.copies[0].shaped      # a plain box again
    assert square_back.copies[0].size == pytest.approx((3600, 400, 18))
    # The square end stays clear of the slope: its top back corner is under it.
    copy = square_back.copies[0]
    top_back = (copy.low[0].value, copy.low[1].value, copy.high[2].value)
    world = square_back.host.frame.world(top_back)
    assert world[2] <= attic().ceiling_at(world[0], world[1]) + 1e-6


def test_a_triangle_filler_between_a_wall_and_the_slope():
    filler = BoundPart(Layout("face", Anchor(R("wall_4", "-y"), 300)), Span(Anchor(R("wall_1", "-y")), None, 1500, "out"),
                       Span(Anchor(R("floor", "+z"), 1800), Anchor(R("slope_1", "-z"))), label="Dolgu")
    solution = solve(room_scene(), filler, "Dolgu")
    copy = solution.copies[0]
    board = ShapedBoard(solution.board(copy), copy.outline.shape(copy.position))
    assert board.kind == "triangle" and copy.size == pytest.approx((700, 18, 700))
    assert copy.outline.volume == pytest.approx(18 * 700 * 700 / 2)
    # Up to the point: a direction without its own end, closed where the other two faces meet.
    point = replace(filler, a=Span(Anchor(R("wall_1", "-y"), 800), None, 0, "point"),
                    b=Span(Anchor(R("floor", "+z"), 1800), Anchor(R("slope_1", "-z"))))
    open_board = solve(room_scene(), point, "Dolgu")
    assert open_board.state == ERROR and tr("The faces do not close the board on every side: give the open direction "
                                            "a second face or a fixed size.") in open_board.problems
    spec = BoundPart.from_json(point.to_json())
    assert spec.a.sense == "point" and from_native(native_values(spec), "Dolgu") == spec


def test_a_bisector_corner_mitres_both_boards():
    room = preset("closed", (3600, 2400, 3600, 2400), height=2600)
    side = BoundPart(Layout("face", Anchor(R("wall_4", "-y"), 800)), Span(Anchor(R("wall_1", "-y")), None, 600, "out"),
                     Span(Anchor(R("floor", "+z")), None, 1000, "out"), role="bound_1", label="Yan")
    top = BoundPart(Layout("face", Anchor(R("floor", "+z"), 982)),
                    Span(Anchor(R("wall_2", "-y")), Anchor(FaceRef("BoundPart", "bound_1_01", "-y"))),
                    Span(Anchor(R("wall_1", "-y")), None, 600, "out"), role="bound_2", label="Üst",
                    corners={"a2": "bisector"})
    results, _ = solve_all(room_scene(room), [Input("BoundPart", side), Input("BoundPart001", top)])
    mitre = 18 * 18 * 600 / 2
    assert results["BoundPart001"].state == OK and not results["BoundPart001"].warnings
    assert results["BoundPart001"].copies[0].outline.volume == pytest.approx(2800 * 600 * 18 - mitre)
    assert results["BoundPart"].copies[0].outline.volume == pytest.approx(600 * 18 * 1000 - mitre)
    shape = results["BoundPart"].copies[0].outline.shape(results["BoundPart"].copies[0].position)
    assert shape.bevel("cut:BoundPart001", 1) == pytest.approx(45.0)
    # Refused: a bisector against a cabinet's part, and with several copies.
    cabinet = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0)
    scene = scene_of({"cabinets": [_model("Cabinet", cabinet, "Dolap 1", {})]})
    shelf = BoundPart(Layout("face", Anchor(FaceRef("Cabinet", "bottom", "+z"), 300)),
                      Span(Anchor(FaceRef("Cabinet", "left", "+x")), Anchor(FaceRef("Cabinet", "right", "-x"))),
                      Span(Anchor(FaceRef("Cabinet", "left", "-y")), Anchor(FaceRef("Cabinet", "back", "-y"))),
                      corners={"a2": "bisector"})
    refused = solve(scene, shelf)
    assert refused.state == ERROR and refused.problems[0].startswith(tr(
        "A bisector corner cuts both boards: {face} must be a face of another bound part (cut along it or square "
        "instead).", face="").split(":")[0])
    # The other board gone: the board stays, ending at the face's last place (an orphan; no partner, no mitre).
    first = results["BoundPart001"]
    alone, _ = solve_all(room_scene(room), [Input("BoundPart001", top, first.memory)])
    assert alone["BoundPart001"].state == ORPHAN and not alone["BoundPart001"].copies[0].shaped
    assert alone["BoundPart001"].copies[0].size == pytest.approx((3600 - 818, 600, 18))
    many = replace(top, layout=Layout("spread", Anchor(R("floor", "+z")), Anchor(R("ceiling", "-z")), count=2))
    results, _ = solve_all(room_scene(room), [Input("BoundPart", side), Input("BoundPart001", many)])
    assert results["BoundPart001"].state == ERROR


def test_refusals_of_boards_between_faces_at_an_angle():
    # BP6: a board on a sloped face lies along it (its frame tilted with the slope) — no longer refused.
    along = solve(room_scene(), BoundPart(Layout("face", Anchor(R("slope_1", "-z"), 10)),
                                          Span(Anchor(R("wall_4", "-y")), None, 600),
                                          Span(Anchor(R("wall_1", "-y")), None, 300)))
    assert along.state != ERROR and along.host.frame.tilted and along.copies[0].size[2] == pytest.approx(18)
    cases = [
        (replace(partition(), corners={"a2": "square"}), "fixed size"),
        (replace(partition(), b=Span(Anchor(R("floor", "+z"), 2700), Anchor(R("slope_1", "-z")))), "no room"),
        (replace(partition(), a=Span(Anchor(R("wall_1", "-y")), None, 0, "point")), "do not close"),
        (replace(partition(), b=Span(Anchor(R("floor", "+z")), Anchor(FaceRef(point=(0, 0, 2000),
                                                                                normal=(0, -1, -0.04))))),
         "less than 5°"),
    ]
    from mobilya import i18n
    i18n.set_language("en")
    try:
        for spec, words in cases:
            solution = solve(room_scene(), spec)
            assert solution.state == ERROR and solution.copies == []
            assert any(words in problem for problem in solution.problems), (words, solution.problems)
    finally:
        i18n.set_language("tr")


def test_an_orphaned_slope_keeps_the_board_and_reattaches():
    first = solve(room_scene(), partition(), "BoundPart")
    flat = solve(room_scene(preset("closed", (3600, 2400, 3600, 2400), height=2600)), partition(), "BoundPart",
                 first.memory)
    assert flat.state == ORPHAN and flat.copies[0].outline.volume == pytest.approx(trapezoid_volume())
    back = solve(room_scene(), partition(), "BoundPart", flat.memory)
    assert back.state == OK and not back.orphans


def test_a_shelf_in_a_cabinet_turned_to_an_angled_wall():
    room = preset("single", (3000,))
    cabinet = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0)
    scene = scene_of({"cabinets": [_model("Cabinet", cabinet, "Dolap 1", {"x": 500, "y": -800, "z": 0,
                                                                            "rotation": 30})],
                      "room": {"name": "Room", "spec": room.to_json()}})
    spec = BoundPart(Layout("face", Anchor(FaceRef("Cabinet", "bottom", "+z"), 300)),
                     Span(Anchor(FaceRef("Cabinet", "left", "+x")), Anchor(FaceRef("Cabinet", "right", "-x"))),
                     Span(Anchor(FaceRef("Cabinet", "left", "-y")), Anchor(R("wall_1", "-y"))))
    solution = solve(scene, spec, "BoundPart")
    copy = solution.copies[0]
    board = ShapedBoard(solution.board(copy), copy.outline.shape(copy.position))
    assert solution.state == OK and board.kind == "trapezoid" and board.angles() == {"b2": 30.0}
    # Every corner of the back edge lies on the wall's inner face.
    for point in copy.outline.polygon("b2"):
        world = solution.host.frame.world(point)
        assert world[1] == pytest.approx(0.0, abs=1e-6)


# ---------------------------------------------------------------------------------------------- joints
def test_joints_on_angled_edges_follow_the_edge_or_are_refused_with_the_reason():
    from mobilya.domain.bound.joints import WALL_CLEAT, plan_joints
    scene = room_scene()
    cleat = partition(joints=Joints(all=JointRule("wall_cleat")))
    solution = solve(scene, cleat, "BoundPart")
    plan = plan_joints(scene, [solution])
    faces = {face.face: face for face in plan.face_list("BoundPart")}
    assert faces["b2"].state == "made"                                 # a cleat along the slope, its true length
    # (quality round: less a cleat's thickness where it meets the knee wall's cleat in the corner)
    assert round(600 * 2 ** 0.5) - WALL_CLEAT in plan.cleats["BoundPart"]
    assert faces["a1"].state == "made" and 1000.0 in plan.cleats["BoundPart"]    # the knee wall edge: 1000, not 1600
    dowels = partition(joints=Joints(faces={"b2": JointRule("dowel")}))
    plan = plan_joints(scene, [solve(scene, dowels, "BoundPart")])
    b2 = next(face for face in plan.face_list("BoundPart") if face.face == "b2")
    assert b2.state == "unused" and b2.problem
    assert b2.reason == tr("walls, the floor and the ceiling get no holes: choose a wall cleat or angle brackets.")


def test_no_hole_comes_out_of_a_shaped_boards_angled_edge():
    from mobilya.domain.bound.joints import plan_joints
    from mobilya.domain.bound.scene import bound_owner
    from mobilya.domain.bound.solver import solution_boxes
    scene = room_scene()
    shelves = BoundPart(Layout("distances", Anchor(R("floor", "+z"), 300), distances=(0, 600, 1200)),
                        Span(Anchor(FaceRef("BoundPart", "bound_1_01", "-y")), Anchor(R("wall_2", "-y"))),
                        Span(Anchor(R("wall_1", "-y")), None, 850, "out"), role="bound_2", label="Raf",
                        joints=Joints(faces={"a1": JointRule("shelf_pins")}))
    results, order = solve_all(scene, [Input("BoundPart", partition(900)), Input("Raf", shelves)])
    full = scene.copy()
    for name, result in results.items():
        full.add(bound_owner(name, result.spec.label, result.host.frame), solution_boxes(result))
    plan = plan_joints(full, [results[name] for name in order])
    states = [face.state for face in plan.face_list("Raf") if face.face == "a1"]
    assert states == ["made", "made", "refused"]          # the third shelf's pins would be above the slope
    reason = next(face.reason for face in plan.face_list("Raf") if face.state == "refused")
    assert reason.endswith(tr("{part}: the {hole} hole would come out of the board's angled edge.", part="X",
                              hole="Y").split("Y")[-1])
    partition_holes = plan.holes("BoundPart", "bound_1_01")
    solid = results["BoundPart"].copies[0]
    from mobilya.domain.bound.joints import _comes_out
    assert partition_holes and not any(_comes_out(solid.outline, [v.value for v in solid.low], hole)
                                       for hole in partition_holes)


# ---------------------------------------------------------------------------------------------- outputs
@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Çatı", "code": "CK"})
    session.execute("room_create", {"room": attic().to_json()})
    return session


def _create(session, spec: BoundPart, label: str) -> str:
    return session.execute("bound_create", {"spec": {k: v for k, v in spec.to_json().items() if k != "panel"},
                                            "label": label})["name"]


def _spec(spec: BoundPart, room: str) -> BoundPart:
    return spec.with_faces({"Room": room})


def test_the_outputs_of_a_shaped_board(session, tmp_path):
    from mobilya.services.cutlist import band_totals
    from mobilya.services.labels import cabinet_labels
    from mobilya.services.project import analyze
    room = session.project()["room"]["name"]
    _create(session, _spec(partition(bands=("a2", "b2")), room), "Bölme")
    bound = session.project()["bound"]
    analysis = analyze([], session.catalog, None, "CK", bound)
    row = next(r for r in analysis.rows if r.group == "bound")
    assert row.part_name == f"Bölme ({tr('cut: {shape}', shape=tr('trapezoid'))})"
    assert (row.length, row.width, row.shape) == (pytest.approx(1600), pytest.approx(600), "trapezoid")
    assert row.band_mm == pytest.approx(1600 + 600 * 2 ** 0.5)       # the sloped edge is banded along its length
    assert band_totals([row]) == {0.8: pytest.approx((1600 + 600 * 2 ** 0.5) / 1000)}
    assert any(tr("cut to a {shape} from the {length} × {width} mm rectangle (the DXF has the outline)",
                  shape=tr("trapezoid"), length="1600", width="600") in note for note in analysis.drilling)
    label = next(item for item in cabinet_labels(analysis.rows, "Çatı") if item.part_id == "CK-B1-01")
    assert len(label.outline) == 4 and label.outline_bands.count(True) == 2
    # The outline program: the true outline at the saw size, passing its checks in three dialects.
    from mobilya.services.bound import face_jobs
    from mobilya.services.drilling_export import job_dxf
    from mobilya.services.gcode import generate, validate
    from mobilya.services.machining import DEFAULT_PROFILE
    job = face_jobs(bound, "CK")[0]
    assert len(job.outline) == 4 and (job.width, job.height) == (pytest.approx(1600), pytest.approx(600))
    assert all(-1e-6 <= u <= 1600 and -1e-6 <= v <= 600 for u, v in job.outline)
    assert sum(1 for u, v in job.outline if v == pytest.approx(0.8) or v == pytest.approx(0)) == 2   # a band taken off
    for dialect in ("grbl", "linuxcnc", "fanuc"):
        profile = replace(DEFAULT_PROFILE, contour=True, dialect=dialect)
        check = validate(job, profile, generate(job, profile).text)
        assert check.ok, (dialect, check.problems)
    assert job_dxf(job).count("LINE") >= 4
    # The project JSON: the shape and its outline, valid by the schema.
    session.execute("export_json", {"path": str(tmp_path / "p.json")})
    data = json.loads((tmp_path / "p.json").read_text(encoding="utf-8"))
    from mobilya.services.project_json import validation_errors
    assert not validation_errors(data)
    part = data["bound_parts"][0]["parts"][0]
    assert part["shape"] == "trapezoid" and len(part["outline"]) == 4
    assert part["edge_lengths"]["b2"] == pytest.approx(848.528, abs=1e-3)
    assert data["room"]["slopes"][0]["angle"] == ANGLE


def test_the_sheet_programs_note_the_shaped_board(session, tmp_path):
    from mobilya.services.drilling_export import export_cnc
    from mobilya.services.machining import DEFAULT_PROFILE
    from mobilya.services.project import analyze
    from mobilya.services.bound import face_jobs
    room = session.project()["room"]["name"]
    _create(session, _spec(partition(), room), "Bölme")
    bound = session.project()["bound"]
    analysis = analyze([], session.catalog, None, "CK", bound)
    profile = replace(DEFAULT_PROFILE, contour=True)
    result = export_cnc([], tmp_path / "cnc", profile, ("dxf", "gcode", "sheet"), (), session.catalog, analysis.rows,
                        "CK", face_jobs(bound, "CK"))
    assert not [w for w in result.warnings if "not written" in w or "failed" in w], result.warnings
    notes = [note for sheet in result.sheets for part in sheet.parts for note in part.left_out]
    assert any(note.kind == "shape" for note in notes)


def test_the_commands_take_slopes_corners_and_the_point(session):
    room = session.project()["room"]["name"]
    spec = {k: v for k, v in _spec(partition(), room).to_json().items() if k not in ("panel", "role", "label")}
    preview = session.execute("bound_create", {"spec": spec}, dry_run=True)
    assert preview["board"]["shape"] == "trapezoid" and tr("trapezoid") in preview["text"]
    name = session.execute("bound_create", {"spec": spec, "label": "Bölme"})["name"]
    session.execute("room_update", {"slopes": [{"wall": 1, "knee": 900, "angle": 40}]})
    copy = session.project()["bound"][0]["copies"][0]
    assert copy["size_mm"][2] == pytest.approx(900 + 600 * math.tan(math.radians(40)))
    described = session.execute("bound_describe", {"name": name})
    assert described["summary"].startswith(tr("trapezoid"))
    with pytest.raises(api.ApiError):
        session.execute("bound_update", {"name": name, "spec": {"corners": {"a2": "bisector"}}})
    session.execute("room_update", {"slopes": []})
    assert "slopes" not in session.project()["room"]["spec"]
    assert session.project()["bound"][0]["state"] == ORPHAN
