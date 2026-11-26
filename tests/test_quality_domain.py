"""Quality round (October 2026), cabinet domain and bound parts: the review's reproductions (D1–D8, B-F1–B-F14 and the
two judgement calls) as regression tests, in plain Python."""
from dataclasses import asdict, replace

import pytest

from mobilya import api
from mobilya.domain.bound.geometry import Frame
from mobilya.domain.bound.joints import BACK_ZONE, EDGE_MARGIN, WALL_CLEAT, placing_of
from mobilya.domain.bound.panel_models import DEFAULT_MODEL
from mobilya.domain.bound.rules import DEFAULT_SET, DEFAULT_SETS, JointRule, Joints, find
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import ERROR, Input, MIN_SAW, solve, solve_all
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span, from_native, native_values
from mobilya.domain.cabinet import SHELF_BACK_PLAY, SHELF_FRONT_SETBACK, SHELF_PLAY, Cabinet
from mobilya.domain.checks import check
from mobilya.domain.drilling import (
    HANDLE_HEAD, HINGE_BOARD_CLEARANCE, SHELF_PIN, Hole, drilling_plan, framed_cup_minimum, hole_data, model_plan,
)
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.domain.room import preset
from mobilya.i18n import tr
from mobilya.services import bound_joints as service
from tests.kitchen_fakes import _model

BOX = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0)


def parts(cabinet: Cabinet) -> dict:
    return {p.role: p for p in cabinet.parts()}


def F(role: str, side: str, obj: str = "Cabinet") -> FaceRef:
    return FaceRef(obj, role, side)


def project(*cabinets) -> dict:
    """(name, cabinet, placement) of every cabinet."""
    return {"cabinets": [_model(name, cabinet, name, placement) for name, cabinet, placement in cabinets],
            "bound": []}


def planned(spec: BoundPart, data: dict):
    plan = service.plan_project(data, {"__new__": spec})
    return plan, {face.face: face for face in plan.face_list("__new__") if face.copy.endswith("_01")}


A_SPAN = Span(Anchor(F("left", "+x")), Anchor(F("right", "-x")))
B_SPAN = Span(Anchor(F("left", "-y"), 20), Anchor(F("back", "-y")))


# ---------------------------------------------------------------------------------------------- cabinets (D1–D8)
def test_d1_under_a_sink_the_hinges_and_the_handle_keep_off_the_rail_standing_on_edge():
    sink = Cabinet(width=800, height=820, depth=560, plinth_height=100, door_count=2, shelf_count=0,
                   worktop_thickness=38, cutout="sink", cutout_width=760, cutout_depth=460)
    rail = parts(sink)["top_rail_front"]
    assert rail.thickness_axis == "Y" and rail.position[1] == 0 and rail.size[2] == 100   # it stands on edge
    plan = drilling_plan(sink)
    door = parts(sink)["door_1"]
    cups = sorted(door.position[2] + h.origin[2] for h in plan.for_role("door_1") if h.purpose == "hinge_cup")
    assert max(cups) <= rail.position[2] - HINGE_BOARD_CLEARANCE + 1e-6             # 685, was 718.5 against the rail
    handle = sorted(door.position[2] + h.origin[2] for h in plan.for_role("door_1") if h.purpose == "handle")
    assert max(handle) + HANDLE_HEAD / 2 < rail.position[2]                          # the heads stay below the rail
    assert not [i for i in plan.issues if i.code in ("hinge_board", "handle_board")]
    # A board that is not at the front edge does not move a hinge: the cabinet with a top keeps its 100 mm hinges.
    plain = Cabinet(width=800, height=820, depth=560, plinth_height=100, door_count=2, shelf_count=0)
    door = parts(plain)["door_1"]
    assert sorted(h.origin[2] for h in drilling_plan(plain).for_role("door_1") if h.purpose == "hinge_cup") == \
        [100.0, door.size[2] - 100.0]


def test_d1_a_tall_door_knob_keeps_off_a_fixed_shelf_and_an_offset_onto_it_is_reported():
    tall = Cabinet(width=600, height=1900, depth=560, plinth_height=100, door_count=1, shelf_count=1,
                   shelf_support="fixed", handle_spacing=0)
    shelf = parts(tall)["shelf_01"]
    assert shelf.position[2] < 1000 < shelf.position[2] + shelf.size[2]          # the rule's knob height (1 m)
    leaf = tall.door_leaves()[0]
    plan = drilling_plan(tall)
    (z,) = [leaf.position[2] + h.origin[2] for h in plan.for_role(leaf.role) if h.purpose == "handle"]
    assert z == pytest.approx(shelf.position[2] - HANDLE_HEAD / 2 - 1)            # just below the shelf's front edge
    assert not [i for i in plan.issues if i.code == "handle_board"]
    # A handle exception that puts it back against the shelf is drilled where asked and reported.
    moved = replace(tall, overrides=({"role": leaf.role, "key": "handle_offset", "value": 14.0},))
    assert [i for i in drilling_plan(moved).issues if i.code == "handle_board"]


def test_d2_a_framed_door_needs_room_for_the_cup_beside_the_panel_groove():
    assert framed_cup_minimum(110) == 53                                  # 22.5 + 17.5 + 3 + 10
    for frame, reported in ((45, True), (52, True), (53, False), (60, False)):
        cabinet = Cabinet(width=600, height=820, depth=560, plinth_height=100, door_count=1, shelf_count=1,
                          door_style="framed", frame_width=frame, handle_type="push")
        issues = [i for i in drilling_plan(cabinet).issues if i.code == "cup_stile"]
        assert bool(issues) == reported, frame


def test_d3_shelves_on_pins_have_play_and_stand_back_fixed_shelves_do_not():
    wall = PRESETS_BY_KEY["kitchen_wall"].cabinet()
    shelf = parts(wall)["shelf_01"]
    clear = wall.width - 2 * wall.panel_thickness
    assert shelf.size[0] == clear - 2 * SHELF_PLAY and shelf.position[0] == wall.panel_thickness + SHELF_PLAY
    # Flush with the front by default (October 2026); the cabinets made before stand SHELF_FRONT_SETBACK back.
    assert shelf.size[1] == wall.interior_depth - SHELF_BACK_PLAY
    assert shelf.position[1] == 0 and shelf.cut_dimensions[0] == clear - 2 * SHELF_PLAY
    older = parts(replace(wall, shelf_inset=SHELF_FRONT_SETBACK))["shelf_01"]
    assert older.size[1] == wall.interior_depth - SHELF_FRONT_SETBACK - SHELF_BACK_PLAY
    assert older.position[1] == SHELF_FRONT_SETBACK
    fixed = parts(replace(wall, shelf_support="fixed"))["shelf_01"]
    assert fixed.size[0] == clear and fixed.size[1] == wall.interior_depth and fixed.position[1] == 0
    # A single shelf fixed by its own exception is jointed and takes the full width again.
    own = replace(wall, overrides=({"role": "shelf_02", "key": "support", "value": "fixed"},))
    assert parts(own)["shelf_02"].size[0] == clear and parts(own)["shelf_01"].size[0] == clear - 2 * SHELF_PLAY
    # The loose shelves still count as boards on the sides (hinges, filler and end-panel screws keep off them).
    assert not [i for i in drilling_plan(wall).issues if i.code == "hinge_board"]


def test_d4_end_panel_screws_keep_off_the_plinth_end():
    base = PRESETS_BY_KEY["kitchen_base"].cabinet(end_panel_right=True)
    plinth = parts(base)["plinth"]
    for hole in drilling_plan(base).for_role("right"):
        if hole.purpose == "end_panel_screw":
            covered = plinth.position[1] <= hole.origin[1] <= plinth.position[1] + plinth.size[1] \
                and hole.origin[2] < plinth.size[2] + 4
            assert not covered, hole


def test_d6_an_edge_hole_meeting_a_hole_of_another_joint_is_reported():
    cabinet = Cabinet(width=800, height=500, depth=560, panel_thickness=19, back_thickness=8, base_type="levellers",
                      back_type="groove", partition_count=1, shelf_count=2, shelf_support="fixed", drawer_count=2,
                      drawer_position="top", drawer_height=200)
    plan = drilling_plan(cabinet)
    assert [i for i in plan.issues if i.code == "meet" and i.role == "partition_1"]
    assert "drill_meet" in {w.code for w in check(cabinet)}
    # Every preset with every connector stays clean: the holes of one joint (housing and channel) meet on purpose.
    for preset_cabinet in PRESETS_BY_KEY.values():
        for connector in ("minifix", "confirmat", "dowel", "pocket"):
            try:
                spec = preset_cabinet.cabinet(connector=connector)
            except ValueError:
                continue
            assert not [i for i in drilling_plan(spec).issues if i.code == "meet"], (preset_cabinet.key, connector)


def test_d7_mpr_through_holes_are_on_the_machine_check_list():
    from mobilya.services.machining import DEFAULT_PROFILE
    from mobilya.services.woodwop import CHECK_ON_MACHINE, PartSide, VHole, write_mpr
    side = PartSide("p__1", "P1", "Part", 1, "top", 600.0, 400.0, 18.0, "Suntalam",
                    (VHole(50.0, 37.0, 7.0, 18.0, True, "confirmat"), VHole(80.0, 37.0, 5.0, 12.0)), (), (), (), 0)
    text = write_mpr(side, DEFAULT_PROFILE)
    # As woodWOP's own files (TI = D for BM="LSL"); whether the machine adds its allowance is to be checked on it.
    assert 'BM="LSL"' in text and 'TI="18"' in text and 'TI="12"' in text
    assert any("through holes" in item and "allowance" in item for item in CHECK_ON_MACHINE)


def test_d8_no_adjustment_hole_behind_another_shelf():
    wall = replace(PRESETS_BY_KEY["kitchen_wall"].cabinet(), shelf_count=3, shelf_pin_steps=6)
    shelves = [p for p in wall.parts() if p.group == "shelf"]
    for hole in drilling_plan(wall).for_role("left"):
        if hole.purpose == "shelf_pin_adjust":
            assert not any(s.position[2] - SHELF_PIN / 2 < hole.origin[2] + parts(wall)["left"].position[2]
                           < s.position[2] + s.size[2] + SHELF_PIN / 2 for s in shelves)


# ---------------------------------------------------------------------------------------------- bound parts (B-F)
def test_bf1_a_groove_is_checked_against_the_holes_of_every_face():
    open_back = replace(BOX, back_type="none")
    data = project(("Cabinet", open_back, {}))
    # An 8 mm board in grooves of the bottom and the top right over their edge dowels: refused with the reason.
    over_dowels = BoundPart(Layout("face", Anchor(F("left", "+y"), -78), align="below"),
                            Span(Anchor(F("left", "+x"), 1), Anchor(F("right", "-x"), 1)),
                            Span(Anchor(F("bottom", "+z"), -7), Anchor(F("top", "-z"), -7)), thickness=8,
                            joints=Joints(DEFAULT_SET))
    plan, faces = planned(over_dowels, data)
    assert faces["b1"].state == "refused" and tr("Dowel (edge)") in faces["b1"].reason
    with pytest.raises(ValueError):
        service.check_part(data, over_dowels)
    # A filler shelf's connectors on the outer face of a side behind a bound back's groove move off it.
    two = project(("Cabinet", open_back, {"x": 0}), ("CabinetB", open_back, {"x": 1100}))
    back = BoundPart(Layout("face", Anchor(F("left", "+y"), -106), align="below"),
                     Span(Anchor(F("left", "+x"), -7), Anchor(F("right", "-x"), -7)),
                     Span(Anchor(F("bottom", "+z"), -7), Anchor(F("top", "-z"), -7)), thickness=8, role="bound_1",
                     joints=Joints(DEFAULT_SET))
    filler = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)),
                       Span(Anchor(F("right", "+x")), Anchor(F("left", "-x", "CabinetB"))),
                       Span(Anchor(F("right", "-y")), None, 500, "in"), role="bound_2",
                       joints=Joints(find(DEFAULT_SETS, "minifix")))
    plan = service.plan_project(two, {"BPA": back, "BPF": filler})
    groove = plan.grooves("Cabinet", "right")[0]
    for hole in plan.holes("Cabinet", "right"):
        if hole.face == "X+":
            r = hole.diameter / 2
            assert not (groove.low[1] - r < hole.origin[1] < groove.high[1] + r
                        and 18 - hole.depth < groove.high[0] + 1), hole


def test_bf2_a_bound_joint_moves_before_it_takes_a_runner_pilot_away():
    drawers = Cabinet(width=600, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0, drawer_count=3)
    data = project(("Cabinet", drawers, {"x": 0}), ("CabinetB", BOX, {"x": 900}))
    own = drilling_plan(drawers)
    for kind in ("minifix", "dowel", "confirmat"):
        spec = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 258)),
                         Span(Anchor(F("right", "+x")), Anchor(F("left", "-x", "CabinetB"))),
                         Span(Anchor(F("right", "-y")), None, 400, "in"), joints=Joints(all=JointRule(kind, end=37)))
        plan, faces = planned(spec, data)
        merged = model_plan({**data["cabinets"][0],
                             "joint_holes": [hole_data(h) for h in plan.extra("Cabinet") if isinstance(h, Hole)]})
        assert faces["a1"].state == "made" and faces["a1"].shift
        assert [h for h in merged.for_role("right") if h.purpose == "slide_carcass"] == \
            [h for h in own.for_role("right") if h.purpose == "slide_carcass"]
        assert not [i for i in merged.issues if i.code == "skipped"]


def test_bf3_the_default_band_goes_on_the_edge_away_from_the_wall():
    room = preset("u", (2400, 3600, 2400), height=2600)
    data = {"cabinets": [], "room": {"name": "Room", "label": "Oda", "spec": room.to_json()}, "bound": []}
    scene = scene_of(data)
    wall = lambda role, side: FaceRef("Room", role, side)  # noqa: E731
    for name in ("wall_1", "wall_2", "wall_3"):
        spec = BoundPart(Layout("face", Anchor(wall("floor", "+z"), 900)),
                         Span(Anchor(wall("wall_2" if name != "wall_2" else "wall_1", "-y"), 200), None, 1000, "out"),
                         Span(Anchor(wall(name, "-y")), None, 300, "out"))
        board = solve(scene, spec, "BP").board()
        assert board.edges()["L1"] == "b2" and board.bands() == ("b2",), name      # b1 lies against the wall
    # In a cabinet the visible edge is still the front one.
    cabinet = solve(scene_of(project(("Cabinet", BOX, {}))), BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)),
                                                                        A_SPAN, B_SPAN), "BP")
    assert cabinet.board().edges()["L1"] == "b1"


def test_bf4_cam_housings_go_in_the_hidden_face_however_the_board_was_placed():
    data = project(("Cabinet", BOX, {}))
    faces = set()
    for start in (Anchor(F("bottom", "+z"), 300), Anchor(F("top", "-z"), 702 - 336)):
        spec = BoundPart(Layout("face", start), A_SPAN, B_SPAN, joints=Joints(all=JointRule("minifix")))
        plan, _ = planned(spec, data)
        faces |= {h.face for h in plan.holes("__new__", "bound_1_01") if h.purpose == "cam_housing"}
    assert faces == {"Z-"}                                           # the underside, from below or from above
    # Above eye level the underside is seen: the housings go on top.
    high = project(("Cabinet", BOX, {"z": 1400}))
    plan, _ = planned(BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), A_SPAN, B_SPAN,
                                joints=Joints(all=JointRule("minifix"))), high)
    assert {h.face for h in plan.holes("__new__", "bound_1_01") if h.purpose == "cam_housing"} == {"Z+"}
    # A partition placed from the left or from the right side gets its housings in the same face.
    wide = Cabinet(width=1000, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0)
    data = project(("Cabinet", wide, {}))
    found = set()
    for start in (Anchor(F("left", "+x"), 482), Anchor(F("right", "-x"), 482)):
        spec = BoundPart(Layout("face", start), Span(Anchor(F("bottom", "+z")), Anchor(F("top", "-z"))), B_SPAN,
                         joints=Joints(all=JointRule("minifix")))
        plan, _ = planned(spec, data)
        found |= {h.face for h in plan.holes("__new__", "bound_1_01") if h.purpose == "cam_housing"}
    assert found == {"X+"}
    # The part's own choice of good face still decides.
    own = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), A_SPAN, B_SPAN, reference="t1",
                    joints=Joints(all=JointRule("minifix")))
    plan, _ = planned(own, project(("Cabinet", BOX, {})))
    assert {h.face for h in plan.holes("__new__", "bound_1_01") if h.purpose == "cam_housing"} == {"Z+"}


def test_bf5_a_thickness_the_panel_model_is_not_is_switched_refused_or_reported(session_with_shelf):
    session, name = session_with_shelf
    session.execute("bound_update", {"name": name, "spec": {"thickness": 16}})
    described = session.execute("bound_describe", {"name": name})
    assert described["copies"][0]["size"][2] == 16
    with pytest.raises(api.ApiError) as refused:
        session.execute("bound_update", {"name": name, "spec": {"thickness": 25}})
    assert refused.value.code == "refused" and "25" in str(refused.value)
    # A part whose thickness was edited in FreeCAD itself is reported.
    scene = scene_of(project(("Cabinet", BOX, {})))
    solution = solve(scene, BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), A_SPAN, B_SPAN, thickness=25),
                     "BP")
    assert any("25" in warning and DEFAULT_MODEL.name in warning for warning in solution.warnings)


@pytest.fixture
def session_with_shelf(tmp_path):
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    from tests.test_stage_bp1 import CABINET as BP1_CABINET, shelf as bp1_shelf
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Kalite", "code": "Q"})
    session.execute("cabinet_create", {"spec": asdict(BP1_CABINET), "label": "Dolap 1",
                                       "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})
    spec = {k: v for k, v in bp1_shelf().to_json().items() if k not in ("panel", "role", "label")}
    name = session.execute("bound_create", {"spec": spec, "label": "Raf"})["name"]
    return session, name


def test_bf6_slivers_and_negative_saw_sizes_are_refused():
    scene = scene_of(project(("Cabinet", BOX, {})))
    cases = (BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)),
                       Span(Anchor(F("left", "+x"), 382), Anchor(F("right", "-x"), 381.99)), B_SPAN),
             BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), A_SPAN, Span(Anchor(F("left", "-y")), None,
                                                                                     0.001, "in")),
             BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), A_SPAN,
                       Span(Anchor(F("left", "-y")), None, 12.0, "in"), bands=("b1", "b2"),
                       panel=replace(DEFAULT_MODEL, band=2.0)))
    for spec in cases:
        solution = solve(scene, spec, "BP")
        assert solution.state == ERROR and str(int(MIN_SAW)) in solution.problems[0]
    narrow = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), A_SPAN,
                       Span(Anchor(F("left", "-y")), None, MIN_SAW + DEFAULT_MODEL.band, "in"))
    assert solve(scene, narrow, "BP").ok                                 # 10 mm to saw, its front edge banded
    assert not solve(scene, replace(narrow, b=Span(Anchor(F("left", "-y")), None, MIN_SAW, "in")), "BP").ok


def test_bf7_cam_locks_on_short_joints_stay_symmetric_and_never_collide():
    data = project(("Cabinet", BOX, {}))
    for depth in range(100, 242, 2):
        spec = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), A_SPAN,
                         Span(Anchor(F("left", "-y"), 0), None, depth, "in"), joints=Joints(all=JointRule("minifix")))
        plan, faces = planned(spec, data)
        assert faces["a1"].state == "made" and faces["a1"].shift == 0, depth
        ys = sorted(h.origin[1] for h in plan.holes("Cabinet", "left"))
        assert [round(depth - y, 3) for y in reversed(ys)] == [round(y, 3) for y in ys], depth    # symmetric


def test_bf8_a_moved_connector_keeps_its_board_beside_the_housing():
    wide = Cabinet(width=1000, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0, partition_count=1)
    data = project(("Cabinet", wide, {}))
    for end in (20, 50):
        first = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)),
                          Span(Anchor(F("left", "+x")), Anchor(F("partition_1", "-x"))),
                          Span(Anchor(F("left", "-y"), 0), Anchor(F("back", "-y"))), role="bound_1",
                          joints=Joints(all=JointRule("minifix", end=end)))
        second = replace(first, a=Span(Anchor(F("partition_1", "+x")), Anchor(F("right", "-x"))), role="bound_2")
        plan = service.plan_project(data, {"BP1": first, "BP2": second})
        faces = {f.face: f for f in plan.face_list("BP2")}
        assert faces["a1"].state == "made" and faces["a1"].shift
        depth = 552.0
        for hole in plan.holes("BP2", "bound_2_01"):
            if hole.purpose == "cam_housing":
                assert min(hole.origin[1], depth - hole.origin[1]) >= min(end, EDGE_MARGIN) - 1e-6


def test_bf9_no_shelf_pins_behind_the_board_below():
    data = project(("Cabinet", BOX, {}))
    for gap, made in ((0.5, False), (6, False), (6.5, True), (14, True)):
        spec = BoundPart(Layout("face", Anchor(F("bottom", "+z"), gap)), A_SPAN, B_SPAN,
                         joints=Joints(all=JointRule("shelf_pins", steps=0)))
        plan, faces = planned(spec, data)
        assert (faces["a1"].state == "made") == made, gap
        if not made:
            assert faces["a1"].state == "unused" and not plan.holes("Cabinet", "left")


def test_bf10_confirmat_7x50_through_boards_up_to_25_mm():
    for thickness, made in ((18, True), (25, True), (30, False), (40, False)):
        cabinet = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0,
                          panel_thickness=thickness)
        plan, faces = planned(BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)), A_SPAN, B_SPAN,
                                        joints=Joints(all=JointRule("confirmat"))), project(("Cabinet", cabinet, {})))
        assert (faces["a1"].state == "made") == made, thickness


def test_bf11_faces_looking_away_from_the_space_are_reported():
    scene = scene_of(project(("Cabinet", BOX, {})))
    wrong = solve(scene, BoundPart(Layout("spread", Anchor(F("bottom", "-z")), Anchor(F("top", "+z")), count=4),
                                   A_SPAN, B_SPAN), "BP")
    assert wrong.ok and len(wrong.warnings) == 2
    right = solve(scene, BoundPart(Layout("spread", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")), count=4),
                                   A_SPAN, B_SPAN), "BP")
    assert right.ok and not right.warnings


def test_bf12_an_orphan_whose_placing_face_is_gone_moves_with_its_cabinet():
    cabinet = replace(BOX, shelf_count=2)
    gone = replace(cabinet, overrides=({"role": "shelf_02", "key": "deleted", "value": True},))
    spec = BoundPart(Layout("face", Anchor(F("shelf_02", "+z"), 100)), A_SPAN, B_SPAN)
    first = solve(scene_of(project(("Cabinet", cabinet, {}))), spec, "BP")
    for placement in ({"z": 300}, {"x": 1000, "rotation": 90}):
        moved = solve(scene_of(project(("Cabinet", gone, placement))), spec, "BP", first.memory)
        assert moved.state == "orphan"
        frame = Frame.of_placement({"x": 0, "y": 0, "z": 0, "rotation": 0, **placement})
        local = frame.local(moved.host.frame.world(moved.copies[0].position))
        assert all(abs(a - b) < 1e-6 for a, b in zip(local, first.copies[0].position)), placement


def test_bf13_a_chain_says_which_part_cannot_be_built():
    scene = scene_of(project(("Cabinet", BOX, {})))
    a = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 200)), A_SPAN, B_SPAN, role="bound_1", label="A")
    b = BoundPart(Layout("face", Anchor(FaceRef("BPA", "bound_1_01", "+z"), 100)), A_SPAN, B_SPAN, role="bound_2",
                  label="B")
    results, _ = solve_all(scene, [Input("BPB", b), Input("BPA", a)])
    memory = {k: v.memory for k, v in results.items()}
    bad = replace(a, a=Span(Anchor(F("left", "+x"), 500), Anchor(F("right", "-x"), 300)))
    results, _ = solve_all(scene, [Input("BPB", b, memory["BPB"]), Input("BPA", bad, memory["BPA"])])
    assert results["BPA"].state == ERROR
    reason = dict(results["BPB"].orphans)["start"]
    assert reason.startswith(tr("{part} cannot be built: {reason}", part="A", reason="")[:5])
    assert results["BPA"].problems[0] in reason


def test_bf14_native_text_keeps_every_digit():
    spec = BoundPart(Layout("distances", Anchor(FaceRef(point=(10345.25, 2000.125, 1250.75), normal=(0, 0, 1))),
                            distances=(0, 1234.5678, 2345.125)), A_SPAN, Span(Anchor(F("left", "-y")), None, 300, "in"))
    assert from_native(native_values(spec)) == spec
    assert native_values(spec)["Distances"] == "0;1234.5678;2345.125"
    assert FaceRef(point=(0, 0, 300), normal=(0, 0, 1)).text() == "plane/0,0,300/0,0,1"      # short values as before


# ---------------------------------------------------------------------------------------------- judgement calls
def test_wall_cleats_meeting_in_a_corner_do_not_overlap():
    room = preset("u", (2400, 3600, 2400), height=2600)
    data = {"cabinets": [], "room": {"name": "Room", "label": "Oda", "spec": room.to_json()}, "bound": []}
    wall = lambda role, side: FaceRef("Room", role, side)  # noqa: E731
    board = BoundPart(Layout("face", Anchor(wall("floor", "+z"), 900)),
                      Span(Anchor(wall("wall_1", "-y")), Anchor(wall("wall_3", "-y"))),
                      Span(Anchor(wall("wall_2", "-y")), None, 300, "out"), joints=Joints(DEFAULT_SET))
    plan, _ = planned(board, data)
    assert sorted(plan.cleats["__new__"]) == [300 - WALL_CLEAT, 300 - WALL_CLEAT, 3600]


def test_a_board_across_the_depth_is_a_back_only_at_the_rear_of_a_cabinet():
    data = project(("Cabinet", replace(BOX, back_type="none"), {}))
    scene = scene_of(data)
    across = lambda gap: BoundPart(Layout("face", Anchor(F("left", "+y"), gap), align="below"),  # noqa: E731
                                   Span(Anchor(F("left", "+x")), Anchor(F("right", "-x"))),
                                   Span(Anchor(F("bottom", "+z")), Anchor(F("top", "-z"))), thickness=8)
    assert placing_of(solve(scene, across(-18), "BP"), scene) == "back"
    assert placing_of(solve(scene, across(-18 - BACK_ZONE - 100), "BP"), scene) == "partition"
    assert placing_of(solve(scene, across(-300), "BP")) == "back"            # without the scene: stage BP3's rule
    grooved = replace(across(-300), a=Span(Anchor(F("left", "+x"), -7), Anchor(F("right", "-x"), -7)))
    assert placing_of(solve(scene, grooved, "BP"), scene) == "back"         # a panel in grooves
    room = preset("u", (2400, 3600, 2400), height=2600)
    rooms = {"cabinets": [], "room": {"name": "Room", "label": "Oda", "spec": room.to_json()}, "bound": []}
    scene = scene_of(rooms)
    wall = lambda role, side: FaceRef("Room", role, side)  # noqa: E731
    divider = BoundPart(Layout("face", Anchor(wall("wall_2", "-y"), 1000), align="above"),
                        Span(Anchor(wall("floor", "+z")), Anchor(wall("ceiling", "-z"))),
                        Span(Anchor(wall("wall_1", "-y")), None, 600, "out"))
    solution = solve(scene, divider, "BP")
    assert solution.ok and placing_of(solution, scene) == "partition"
