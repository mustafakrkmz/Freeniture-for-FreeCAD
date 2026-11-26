"""Stage BP3 (joints per face of a bound part) in plain Python: the rules and rule sets, the planner (cam locks,
dowels, confirmat, shelf pins, grooves, glue, wall fixings) with holes in both boards by the cabinets' conventions,
refusals (holes that would meet, rules that do not fit, a joint another part would lose), the outputs (drilling plan
entries, CNC programs checked, hardware, labels, JSON) and the commands."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya import api
from mobilya.domain.bound import rules as joint_rules
from mobilya.domain.bound.joints import face_words, placing_of, plan_joints
from mobilya.domain.bound.rules import DEFAULT_SET, DEFAULT_SETS, JointRule, Joints, JointSet
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span, from_native, native_values
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import (
    JOINT_END_OFFSET, SYSTEM_LINE, drilling_plan, hole_signature, joint_positions, model_plan,
)
from mobilya.domain.presets import PRESETS
from mobilya.domain.room import preset
from mobilya.i18n import tr
from mobilya.services import bound_joints as service
from mobilya.settings import Settings
from tests.api_fakes import ApiCad
from tests.kitchen_fakes import _model

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0)


def F(role: str, side: str, obj: str = "Cabinet") -> FaceRef:
    return FaceRef(obj, role, side)


def shelf(gap: float = 300.0, joints: Joints | None = None, **values) -> BoundPart:
    return BoundPart(Layout("face", Anchor(F("bottom", "+z"), gap)),
                     Span(Anchor(F("left", "+x")), Anchor(F("right", "-x"))),
                     Span(Anchor(F("left", "-y"), 20), Anchor(F("back", "-y"))), joints=joints, **values)


def partition(gap: float = 382.0, joints: Joints | None = None) -> BoundPart:
    return BoundPart(Layout("face", Anchor(F("left", "+x"), gap)), Span(Anchor(F("bottom", "+z")), Anchor(F("top", "-z"))),
                     Span(Anchor(F("left", "-y"), 20), Anchor(F("back", "-y"))), joints=joints)


def project(cabinet: Cabinet = CABINET, *more) -> dict:
    cabinets = [_model("Cabinet", cabinet, "Dolap 1", {})]
    for index, (other, x) in enumerate(more, 1):
        cabinets.append(_model(f"Cabinet{index:03d}", other, f"Dolap {index + 1}", {"x": x}))
    return {"cabinets": cabinets, "bound": []}


def planned(spec: BoundPart, data: dict | None = None):
    plan = service.plan_project(data or project(), {"__new__": spec})
    return plan, {face.face: face for face in plan.face_list("__new__") if face.copy.endswith("_01")}


# ---------------------------------------------------------------------------------------------- rules
def test_rules_read_and_write_the_way_the_workshop_writes_them():
    rule = JointRule("dowel", end=40, spacing=128)
    assert rule.text() == "dowel end=40 spacing=128" and JointRule.parse(rule.text()) == rule
    assert JointRule("minifix").text() == "minifix" and JointRule("minifix").to_json() == "minifix"
    assert JointRule.from_json({"kind": "shelf_pins", "steps": 0}) == JointRule("shelf_pins", steps=0)
    assert JointRule("dowel").spacing_or_default() == 150 and JointRule("minifix").spacing_or_default() == 600
    assert JointRule("groove", end=60).text() == "groove"        # a setting the kind does not use is not written
    for bad in ("screws", "dowel end=5", "dowel spacing=20", "shelf_pins steps=99", "dowel colour=red", ""):
        with pytest.raises(ValueError):
            JointRule.parse(bad)
    with pytest.raises(ValueError):
        JointSet("Bad Key", "x")
    with pytest.raises(ValueError, match=tr("Joint rule set: a face against a wall takes a wall cleat, angle "
                                            "brackets, glue or nothing.")):
        JointSet("own", "Own", wall=JointRule("minifix"))
    assert [s.key for s in DEFAULT_SETS] == ["standard", "minifix", "dowel", "confirmat", "none"]
    assert DEFAULT_SET.rule_for("shelf", False).kind == "shelf_pins"
    assert DEFAULT_SET.rule_for("partition", False).kind == "minifix"
    assert DEFAULT_SET.rule_for("back", False).kind == "groove"
    assert DEFAULT_SET.rule_for("shelf", True).kind == "wall_cleat"
    assert DEFAULT_SET.rule_for("partition", True).kind == "wall_bracket"
    assert DEFAULT_SET.title == tr("Workshop standard")


def test_the_joints_of_a_part_choose_by_face_then_all_then_the_set():
    joints = Joints(DEFAULT_SET, JointRule("dowel"), (("a2", JointRule("minifix")),))
    assert joints.rule("a2", "shelf", False) == (JointRule("minifix"), "face")
    assert joints.rule("a1", "shelf", False) == (JointRule("dowel"), "all")
    assert Joints(DEFAULT_SET).rule("a1", "shelf", True) == (JointRule("wall_cleat"), "set")
    assert Joints().rule("a1", "shelf", False) == (None, "")
    assert Joints().empty and not joints.empty
    assert joints.lines() == ["all=dowel", "a2=minifix"]
    assert Joints.from_json(json.loads(json.dumps(joints.to_json()))) == joints
    with pytest.raises(ValueError):
        Joints(faces=(("a9", JointRule("dowel")),))
    with pytest.raises(ValueError):
        Joints(faces=(("a1", JointRule("dowel")), ("a1", JointRule("glue"))))
    assert Joints.from_native("", ["all=glue", "b2=none"]) == Joints(None, JointRule("glue"), (("b2", JointRule()),))
    assert Joints.from_native("", []) is None
    with pytest.raises(ValueError):
        Joints.from_native("", ["x1=glue"])


def test_a_bound_part_keeps_its_joints_natively_and_in_json_and_older_parts_stay_as_they_were():
    old = shelf()
    assert "joints" not in old.to_json() and native_values(old)["JointSet"] == "" and \
        native_values(old)["JointRules"] == []
    assert from_native({k: v for k, v in native_values(old).items() if k not in ("JointSet", "JointRules")}) == old
    spec = shelf(joints=Joints(DEFAULT_SET, None, (("a1", JointRule("dowel", end=40)),)))
    values = native_values(spec)
    assert values["JointRules"] == ["a1=dowel end=40"] and json.loads(values["JointSet"])["key"] == "standard"
    assert from_native(values) == spec
    assert BoundPart.from_json(json.loads(json.dumps(spec.to_json()))) == spec
    assert shelf(joints=Joints()).joints is None                 # empty joints are no joints


def test_the_rule_set_library_never_replaces_silently(tmp_path):
    own = JointSet("atolye", "Atölye", JointRule("minifix"), JointRule("dowel", spacing=128))
    assert service.save_set(tmp_path, own) == "added" and service.save_set(tmp_path, own) == "unchanged"
    changed = replace(own, shelf=JointRule("confirmat"))
    with pytest.raises(Exception, match="atolye"):
        service.save_set(tmp_path, changed)
    assert service.save_set(tmp_path, changed, replace_existing=True) == "replaced"
    library = service.library(tmp_path)
    assert joint_rules.find(library, "atolye").shelf.kind == "confirmat" and len(library) == len(DEFAULT_SETS) + 1
    target = tmp_path / "out.json"
    service.write_sets(target, [own])
    with pytest.raises(Exception):
        service.write_sets(target, [own])                        # never overwritten
    result = service.import_sets(tmp_path, target)
    assert result.conflicts == ("atolye",) and not result.added
    assert service.import_sets(tmp_path, target, replace_existing=True).replaced == ("atolye",)
    (tmp_path / "bad.json").write_text(json.dumps({"format": "mobilya-joint-sets", "sets": [own.to_json(),
                                                                                           own.to_json()]}))
    with pytest.raises(Exception, match=tr("The joint rule file names a key twice.")):
        service.import_sets(tmp_path, tmp_path / "bad.json")
    service.delete_set(tmp_path, "atolye")
    with pytest.raises(Exception):
        service.delete_set(tmp_path, "standard")


# ---------------------------------------------------------------------------------------------- the planner
def test_a_shelf_with_cam_locks_drills_both_boards_as_the_cabinets_do():
    plan, faces = planned(shelf(200, Joints(all=JointRule("minifix"))))
    assert {k: f.state for k, f in faces.items()} == {"a1": "made", "a2": "made", "b1": "free", "b2": "unused",
                                                     "t1": "free", "t2": "free"}
    assert "15" in faces["b2"].reason                           # the 8 mm back is too thin for a cam lock
    board = plan.holes("__new__", "bound_1_01")
    housings = [h for h in board if h.purpose == "cam_housing"]
    # Housings in the underside (the hidden face; the good face is the top) 34 mm from each end, 50 mm from the
    # ends of the joint (the shelf is 532 deep), Ø15 as deep as the cabinets' (t/2 + 4.5).
    assert sorted((h.origin[0], h.origin[1]) for h in housings) == [(34, 50), (34, 482), (730, 50), (730, 482)]
    assert {(h.face, h.diameter, h.depth) for h in housings} == {("Z-", 15.0, 13.5)}
    channels = [h for h in board if h.purpose == "cam_channel"]
    assert {(h.face, h.diameter, h.depth) for h in channels} == {("X-", 8.0, 34.0), ("X+", 8.0, 34.0)}
    dowels = sorted(h.origin[1] for h in board if h.purpose == "dowel_edge" and h.face == "X-")
    assert dowels == [82, 450]                                  # 32 mm beside each cam, towards the middle
    left = plan.holes("Cabinet", "left")
    assert sorted((h.purpose, h.origin) for h in left) == [
        ("cam_bolt", (18.0, 70.0, 227.0)), ("cam_bolt", (18.0, 502.0, 227.0)),
        ("dowel_face", (18.0, 102.0, 227.0)), ("dowel_face", (18.0, 470.0, 227.0))]
    assert {(h.face, h.diameter, h.depth) for h in left if h.purpose == "cam_bolt"} == {("X+", 5.0, 11.0)}
    # The cabinet's plan with them: its own holes untouched, no new problem.
    own = drilling_plan(CABINET)
    both = drilling_plan(CABINET, 0.0, plan.extra("Cabinet"))
    assert len(both.holes) == len(own.holes) + len(plan.extra("Cabinet"))
    assert set(own.holes) <= set(both.holes) and both.issues == own.issues
    assert [(i.key, i.quantity) for i in plan.items("__new__")] == [("minifix15", 4), ("minifix_cap", 4),
                                                                   ("dowel_8x30", 4)]


def test_shelf_pins_go_into_the_cabinets_32_mm_rows_with_adjustment_holes():
    plan, faces = planned(shelf(300, Joints(DEFAULT_SET)))
    assert faces["a1"].state == faces["a2"].state == "made" and faces["b2"].state == "none"   # not into the back
    left = plan.holes("Cabinet", "left")
    rows = sorted({h.origin[1] for h in left})
    assert rows == [SYSTEM_LINE, CABINET.interior_depth - SYSTEM_LINE]
    base = [h for h in left if h.purpose == "shelf_pin"]
    assert {h.origin[2] for h in base} == {18 + 300 - 4}       # 4 mm under the shelf, like the cabinets' pins
    adjust = sorted({h.origin[2] for h in left if h.purpose == "shelf_pin_adjust"})
    assert adjust == [314 - 64, 314 - 32, 314 + 32, 314 + 64]
    assert not plan.holes("__new__", "bound_1_01")              # nothing in the shelf itself
    assert [(i.key, i.quantity) for i in plan.items("__new__")] == [("shelf_pin_5", 4)]
    # Close to the cabinet's own shelves the adjustment holes stop before them (10 mm room).
    with_shelves = Cabinet(**{**asdict(CABINET), "shelf_count": 2})
    plan, _ = planned(shelf(300, Joints(DEFAULT_SET)), project(with_shelves))
    heights = sorted({h.origin[2] for h in plan.holes("Cabinet", "left")})
    assert heights == [282.0, 314.0, 346.0, 378.0]


def test_a_partition_with_dowels_top_and_bottom_and_a_bound_part_on_a_bound_part():
    plan, faces = planned(partition(joints=Joints(joint_rules.find(DEFAULT_SETS, "dowel"))))
    assert placing_of(plan_solution(partition())) == "partition"
    assert {k: f.state for k, f in faces.items() if f.state == "made"} == {"a1": "made", "a2": "made"}
    words = face_words(plan_solution(partition()))
    assert (words["a1"], words["a2"], words["b1"], words["b2"]) == (tr("bottom end"), tr("top end"),
                                                                  tr("front edge"), tr("back edge"))
    bottom = plan.holes("Cabinet", "bottom")
    assert sorted(h.origin[1] for h in bottom) == [p + 20 for p in joint_positions("dowel", 532)]
    assert {(h.face, h.purpose, h.depth) for h in bottom} == {("Z+", "dowel_face", 12.0)}
    top = plan.holes("Cabinet", "top")
    assert {(h.face, h.purpose) for h in top} == {("Z-", "dowel_face")}
    # A shelf on the partition's right face, bound to it: the holes go into the bound partition.
    data = project()
    first = BoundPart(partition().layout, partition().a, partition().b, joints=Joints(all=JointRule("dowel")))
    on = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)),
                   Span(Anchor(FaceRef("__first__", "bound_1_01", "+x")), Anchor(F("right", "-x"))),
                   Span(Anchor(F("left", "-y"), 20), Anchor(F("back", "-y"))), role="bound_2",
                   joints=Joints(all=JointRule("minifix")))
    plan = service.plan_project(data, {"__first__": first, "__second__": on})
    assert {f.face: f.state for f in plan.face_list("__second__")}["a1"] == "made"
    received = plan.holes("__first__", "bound_1_01")
    assert {h.purpose for h in received} >= {"cam_bolt", "dowel_face"}
    assert {h.face for h in received if h.purpose == "cam_bolt"} == {"X+"}


def plan_solution(spec: BoundPart, data: dict | None = None):
    _, solutions, _ = service.solved(data or project(), {"__x__": spec})
    return next(s for s in solutions if s.name == "__x__")


def test_copies_spread_evenly_each_get_their_joints():
    spec = BoundPart(Layout("spread", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")), count=3),
                     shelf().a, shelf().b, joints=Joints(all=JointRule("minifix")))
    plan = service.plan_project(project(), {"__new__": spec})
    made = [(f.copy, f.face) for f in plan.face_list("__new__") if f.state == "made"]
    assert made == [(f"bound_1_0{k}", face) for k in (1, 2, 3) for face in ("a1", "a2")]
    heights = sorted({h.origin[2] for h in plan.holes("Cabinet", "left") if h.purpose == "cam_bolt"})
    assert len(heights) == 3


def test_a_joint_that_would_meet_a_hole_moves_half_a_pitch_or_is_refused():
    # A fixed cabinet shelf in bay 1, a bound shelf at the same height in bay 2: cam bolts on both faces of the
    # partition would meet inside it, so the bound shelf's joint moves 16 mm (like the cabinets' right-hand rails).
    cabinet = Cabinet(width=1000, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=1,
                      partition_count=1, bay_shelves=(1, 0), overrides=("shelf_b1_01/support=fixed",))
    fixed = next(p for p in cabinet.parts() if p.role == "shelf_b1_01")
    gap = fixed.position[2] - 18
    spec = BoundPart(Layout("face", Anchor(F("bottom", "+z"), gap)),
                     Span(Anchor(F("partition_1", "+x")), Anchor(F("right", "-x"))),
                     Span(Anchor(F("left", "-y"), 20), Anchor(F("back", "-y"))), joints=Joints(all=JointRule("minifix")))
    plan, faces = planned(spec, project(cabinet))
    assert faces["a1"].state == "made" and faces["a1"].shift != 0
    merged = drilling_plan(cabinet, 0.0, plan.extra("Cabinet"))
    assert not [i for i in merged.issues if i.code in ("collision", "meet")]
    # Shelf pins where a hinge plate is screwed to the side: no move helps, the joint is refused with the reason.
    doors = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=1, shelf_count=0)
    plate = min(h.origin[2] for h in drilling_plan(doors).for_role("left") if h.purpose == "hinge_plate")
    plan, faces = planned(shelf(plate + 4 - 18, Joints(DEFAULT_SET)), project(doors))
    assert faces["a1"].state == "refused" and tr("Hinge plate") in faces["a1"].reason
    assert faces["a2"].state == "made"
    with pytest.raises(ValueError, match=tr("Hinge plate")):
        service.check_part(project(doors), shelf(plate + 4 - 18, Joints(DEFAULT_SET)))


def test_rules_that_do_not_fit_are_left_out_or_refused_when_asked_for():
    # Same for all faces: the faces it does not fit are left out quietly; a face's own rule is refused.
    spec = shelf(joints=Joints(all=JointRule("minifix"), faces=(("b1", JointRule("dowel")),)))
    with pytest.raises(ValueError, match=tr("it touches no face it is bound to.")):
        service.check_part(project(), spec)
    thin = shelf(joints=Joints(all=JointRule("minifix")), thickness=12)
    _, faces = planned(thin)
    assert faces["a1"].state == "unused" and "15" in faces["a1"].reason
    pins = BoundPart(partition().layout, partition().a, partition().b, joints=Joints(all=JointRule("shelf_pins")))
    _, faces = planned(pins)
    assert faces["a1"].state == "unused" and faces["a1"].reason == tr(
        "shelf pins carry a lying board against an upright face.")
    gap = shelf(joints=Joints(all=JointRule("minifix")))
    gap = replace(gap, a=Span(Anchor(F("left", "+x"), 3), Anchor(F("right", "-x"))))
    _, faces = planned(gap)
    assert faces["a1"].state == "unused" and "3" in faces["a1"].reason and faces["a2"].state == "made"


def test_confirmat_screws_need_a_free_face_for_their_heads():
    alone, faces = planned(shelf(joints=Joints(all=JointRule("confirmat"))))
    through = [h for h in alone.holes("Cabinet", "left") if h.purpose == "confirmat_through"]
    assert {(h.face, h.through, h.counter_diameter) for h in through} == {("X-", True, 10.0)}
    # A second cabinet against the right side: the heads would be under its left side.
    plan, faces = planned(shelf(joints=Joints(all=JointRule("confirmat"))), project(CABINET, (CABINET, 800)))
    assert faces["a1"].state == "made" and faces["a2"].state == "unused"
    assert tr("Dolap 2") in faces["a2"].reason or "Dolap 2" in faces["a2"].reason


def test_a_back_in_grooves_and_walls_get_fixings_not_holes():
    open_back = Cabinet(**{**asdict(CABINET), "back_type": "none"})
    back = BoundPart(Layout("face", Anchor(F("left", "+y"), -18), align="below"),         # 18 mm in from the rear
                     Span(Anchor(F("left", "+x"), -7), Anchor(F("right", "-x"), -7)),
                     Span(Anchor(F("bottom", "+z"), -7), Anchor(F("top", "-z"), -7)), thickness=8,
                     joints=Joints(DEFAULT_SET))
    plan, faces = planned(back, project(open_back))
    assert {k for k, f in faces.items() if f.state == "made"} == {"a1", "a2", "b1", "b2"}
    grooves = {g.role: g for g in plan.grooves("Cabinet", "left") + plan.grooves("Cabinet", "bottom")}
    assert grooves["left"].face == "X+" and grooves["left"].depth == 8 and grooves["left"].width == 8.5
    assert grooves["bottom"].face == "Z+" and grooves["bottom"].length == 764     # the bottom's whole width
    room = preset("u", (2400, 3600, 2400), height=2600)
    data = {"cabinets": [], "room": {"name": "Room", "label": "Oda", "spec": room.to_json()}, "bound": []}
    wall = lambda role, side: FaceRef("Room", role, side)  # noqa: E731
    board = BoundPart(Layout("face", Anchor(wall("floor", "+z"), 900)),
                      Span(Anchor(wall("wall_1", "-y")), Anchor(wall("wall_3", "-y"))),
                      Span(Anchor(wall("wall_2", "-y")), None, 300, "out"), joints=Joints(DEFAULT_SET))
    plan, faces = planned(board, data)
    assert faces["a1"].state == faces["a2"].state == faces["b1"].state == "made"
    assert not plan.extra("Room")                                # walls get no holes
    items = {i.key: i.quantity for i in plan.items("__new__")}
    # The two short cleats stop a cleat's thickness short of the long one in the corners (quality round).
    assert items["wall_cleat_280"] == 2 and items["wall_cleat_3600"] == 1 and items["wall_plug_8_screw_5x60"] >= 4
    with pytest.raises(ValueError, match=tr("walls, the floor and the ceiling get no holes: choose a wall cleat or "
                                            "angle brackets.")):
        service.check_part(data, replace(board, joints=Joints(faces=(("a1", JointRule("minifix")),))))


def test_a_change_that_would_take_another_parts_joint_is_refused():
    from mobilya.domain.bound.joints import FaceJoint, JointPlan, refusal
    before, after = JointPlan(), JointPlan()
    for plan, state in ((before, "made"), (after, "refused")):
        plan.parts.append("BoundPart001")
        plan.labels["BoundPart001"] = "Raf"
        plan.faces["BoundPart001"] = [FaceJoint("BoundPart001", "bound_2_01", "a1", tr("left end"), "shelf_pins", "face",
                                                "Dolap 1 ▸ Bölme 1", state, "" if state == "made" else "x")]
        plan.faces["BoundPart"] = []
    message = refusal(before, after, "BoundPart")
    assert message == tr("{part} ▸ {face} would lose its joint: {reason}", part="Raf", face=tr("left end"), reason="x")
    assert refusal(before, before, "BoundPart") is None


def test_two_shelves_on_both_faces_of_a_partition_share_their_pin_holes(tmp_path):
    data = project(Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0,
                           partition_count=1))
    cabinet = Cabinet(**data["cabinets"][0]["parameters"])
    first = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)),
                      Span(Anchor(F("partition_1", "+x")), Anchor(F("right", "-x"))),
                      Span(Anchor(F("left", "-y"), 20), Anchor(F("back", "-y"))), role="bound_1",
                      joints=Joints(faces=(("a1", JointRule("shelf_pins", steps=0)),)))
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "x"})
    session.execute("cabinet_create", {"spec": asdict(cabinet)})
    session.execute("bound_create", {"spec": first.to_json()})
    # A shelf on the other face of the partition at the same height with pins at the same places: the pins of the two
    # faces become one hole through the partition (the cabinets' rule), so both are made.
    second = replace(first, a=Span(Anchor(F("left", "+x")), Anchor(F("partition_1", "-x"))),
                     joints=Joints(faces=(("a2", JointRule("shelf_pins", steps=0)),)))
    session.execute("bound_create", {"spec": second.to_json()})
    joints = session.execute("bound_joints")["bound_parts"]
    made = [(part["name"], f["face"]) for part in joints for f in part["faces"] if f["state"] == "made"]
    assert made == [("BoundPart", "a1"), ("BoundPart001", "a2")]
    plan = model_plan(session.cabinets()[0])
    pins = [h for h in plan.for_role("partition_1") if h.purpose == "shelf_pin"]
    assert len(pins) == 2 and all(h.through for h in pins)      # one hole through the partition for both shelves


# ---------------------------------------------------------------------------------------------- outputs
@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Bağlantı", "code": "BP"})
    session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1"})
    return session


def _create(session, spec: BoundPart, label: str) -> str:
    data = {k: v for k, v in spec.to_json().items() if k not in ("role", "label")}
    return session.execute("bound_create", {"spec": data, "label": label})["name"]


def test_the_outputs_carry_the_joints(session, tmp_path):
    from mobilya.services.drilling_export import export_cnc, hole_rows
    from mobilya.services.machining import DEFAULT_PROFILE
    from mobilya.services.project import analyze
    fixed = _create(session, shelf(200, Joints(all=JointRule("minifix"))), "Sabit raf")
    _create(session, shelf(450, Joints(DEFAULT_SET)), "Raf")
    project_ = session.project()
    cabinet = project_["cabinets"][0]
    assert len(cabinet["joint_holes"]) == 8 + 20     # the cam shelf's bolts and dowels; 2 rows x 5 pin heights
    plan = model_plan(cabinet)
    assert len(plan.holes) == len(drilling_plan(CABINET).holes) + 28
    # Cut list: the hole counts (labels show them), hardware and labour of the bound parts.
    analysis = analyze(session.cabinets(), session.catalog, None, "BP", project_["bound"])
    rows = {r.part_id: r for r in analysis.rows}
    assert rows["BP-B1-01"].holes == 12 and rows["BP-B2-01"].holes == 0
    assert rows["BP-D1-01"].holes > len([h for h in drilling_plan(CABINET).holes if h.role == "left"])
    hardware = {i.key: i.quantity for i in analysis.hardware}
    plain = {i.key: i.quantity for i in analyze(session.cabinets(), session.catalog, None, "BP").hardware}
    assert hardware["minifix15"] == plain["minifix15"] + 4 and hardware["shelf_pin_5"] == plain.get("shelf_pin_5", 0) + 4
    assert hardware["dowel_8x30"] == plain.get("dowel_8x30", 0) + 4
    from mobilya.services.labour import project_work
    work = [w for w in project_work(analysis) if w.item == "BP-B1"]
    assert {w.operation for w in work} >= {"cutting", "drilling", "assembly", "hardware"}
    # The drilling entries: the cabinet with the joints' holes and the drilled bound board.
    entries = [e for e in session_entries(session)]
    assert [e.code for e in entries] == ["BP-D1", "BP-B1"]
    rows = hole_rows(entries)
    assert any(r["part_id"] == "BP-B1-01" and r["purpose"] == tr("Minifix housing") for r in rows)
    # Every program family of the drilled bound board passes its checks.
    folder = tmp_path / "cnc"
    result = export_cnc(entries, folder, DEFAULT_PROFILE, ("dxf", "gcode", "edge", "horizontal", "mpr"), (),
                        session.catalog, None, "BP", [])
    assert not [w for w in result.warnings if "not written" in w or "failed" in w], result.warnings
    names = sorted(p.name for p in folder.rglob("*") if p.name.startswith("BP-B1-01"))
    assert any(n.endswith(".nc") for n in names) and any(n.endswith(".mpr") for n in names)
    # The outline program of a board without holes of its own is still written (stage BP1), not of a drilled one.
    from mobilya.services.bound import face_jobs
    jobs = face_jobs(project_["bound"], "BP")
    assert [j.part_id for j in jobs] == ["BP-B2-01"]
    # JSON: the joints and the holes, valid by its schema.
    session.execute("export_json", {"path": str(tmp_path / "p.json")})
    data = json.loads((tmp_path / "p.json").read_text(encoding="utf-8"))
    from mobilya.services.project_json import validation_errors
    assert not validation_errors(data)
    assert data["bound_parts"][0]["spec"]["joints"] == {"all": "minifix"}
    assert len(data["bound_parts"][0]["parts"][0]["holes"]) == 12 and fixed


def session_entries(session) -> list:
    from mobilya.api.commands.exports import _drilled
    return _drilled(session, None)


def test_projects_without_joints_are_exactly_as_before(session):
    _create(session, shelf(), "Raf")
    project_ = session.project()
    assert "joint_holes" not in project_["cabinets"][0] and "joints" not in project_["bound"][0]
    assert service.attach(dict(project_)) == project_
    assert len(session_entries(session)) == 1
    for item in PRESETS[:6]:
        cabinet = item.cabinet()
        assert hole_signature(drilling_plan(cabinet)) == hole_signature(drilling_plan(cabinet, 0.0, ()))
    assert joint_positions("minifix", 532) == joint_positions("minifix", 532, JOINT_END_OFFSET, 600)


# ---------------------------------------------------------------------------------------------- commands
def test_the_joint_commands(session, tmp_path):
    cad = session.cad
    name = _create(session, shelf(), "Raf")
    before = len(cad.transactions)
    preview = session.execute("bound_joints_set", {"name": name, "set": "standard"}, dry_run=True)
    assert {f["face"]: f["state"] for f in preview["faces"]}["a1"] == "made" and len(cad.transactions) == before
    session.execute("bound_joints_set", {"name": name, "set": "standard", "faces": {"a2": "minifix"}})
    assert cad.transactions[before:] == ["Change bound part"]
    described = session.execute("bound_joints", {"name": name})
    assert {f["face"]: f["rule"] for f in described["faces"] if f["state"] == "made"} == {"a1": "shelf_pins",
                                                                                         "a2": "minifix"}
    assert described["joints"]["faces"] == {"a2": "minifix"} and described["holes"] > 0
    with pytest.raises(api.ApiError) as refused:
        session.execute("bound_joints_set", {"name": name, "faces": {"b1": "dowel"}})
    assert refused.value.code == "refused" and cad.transactions[-1] == "Change bound part"
    session.execute("bound_joints_set", {"name": name, "faces": {"a2": None}})
    assert session.execute("bound_joints", {"name": name})["joints"].get("faces") is None
    assert session.execute("bound_joints_reset", {"name": name, "to": "set"})["changed"] is False
    session.execute("bound_joints_reset", {"name": name, "to": "none"})
    assert session.execute("bound_describe", {"name": name})["spec"].get("joints") is None
    # A specification may name its rule set by key: the part keeps a copy.
    other = shelf(450).to_json()
    other["joints"] = {"set": "minifix"}
    other.pop("role"), other.pop("label")
    created = session.execute("bound_create", {"spec": other, "label": "İkinci"})["name"]
    kept = session.execute("bound_describe", {"name": created})["spec"]["joints"]["set"]
    assert kept["key"] == "minifix" and kept["shelf"] == "minifix"
    sets = session.execute("joint_set_list")
    assert sets["default"] == "standard" and [s["key"] for s in sets["sets"]][:5] == [s.key for s in DEFAULT_SETS]
    own = {"key": "atolye", "name": "Atölye", "shelf": {"kind": "dowel", "spacing": 128}}
    assert session.execute("joint_set_save", {"set": own, "default": True})["result"] == "added"
    assert session.execute("joint_set_list")["default"] == "atolye"
    assert session.execute("joint_set_export", {"path": str(tmp_path / "s.json")})["sets"] == 1
    assert session.execute("joint_set_import", {"path": str(tmp_path / "s.json")}, dry_run=True)["unchanged"] == \
        ["atolye"]
    session.execute("joint_set_delete", {"key": "atolye"})
    with pytest.raises(api.ApiError):
        session.execute("joint_set_delete", {"key": "standard"})
    checks = session.execute("checks_run")
    assert "bound_parts" in checks
