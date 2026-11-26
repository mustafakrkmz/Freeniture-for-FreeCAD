"""Interlocking panel joints for the CNC router (bound parts): cross-halving slots where two boards cross and tabs
through slots where an edge reaches through another board; through slots in both boards with dog-bones at their inner
corners, checked against the other holes, and carried to CNC (through pockets no wider a cutter than the dog-bones),
the cut list (the rectangle stays, the slots are noted), the labels and the board sheets."""
from dataclasses import asdict
import math

import pytest

from mobilya.domain.bound.rules import KINDS, JointRule, Joints
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span
from mobilya.domain.drilling import checked_plan
from mobilya.i18n import tr
from mobilya.services import bound_joints as service
from tests.test_stage_bp3 import CABINET, F, partition, project, shelf

BONE = 8.0 / 2 / math.sqrt(2)          # a dog-bone's centre from the corner it relieves, along both sides


def upright(joints: Joints | None = None) -> BoundPart:
    """A partition 400 mm from the left side's inner face (x 400…418 of the cabinet), bottom to top."""
    return BoundPart(partition().layout, partition().a, partition().b, joints=joints)


def crossing_shelf(joints: Joints, gap: float = 300.0) -> BoundPart:
    """A shelf from side to side, through the upright."""
    return BoundPart(Layout("face", Anchor(F("bottom", "+z"), gap)), shelf().a, shelf().b, role="bound_2",
                     joints=joints)


def tabbed_shelf(joints: Joints, reach: float = -18.0) -> BoundPart:
    """A shelf from the left side to the upright, reaching ``-reach`` into it."""
    return BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)),
                     Span(Anchor(F("left", "+x")), Anchor(FaceRef("__up__", "bound_1_01", "-x"), reach)), shelf().b,
                     role="bound_2", joints=joints)


def plan_of(*parts: tuple[str, BoundPart]):
    return service.plan_project(project(), dict(parts))


def faces(plan, name: str) -> dict:
    return {f.face: f for f in plan.face_list(name)}


def slots(plan, owner: str, role: str) -> list:
    return [g for g in plan.grooves(owner, role) if g.through]


def bones(plan, owner: str, role: str) -> list:
    return [h for h in plan.holes(owner, role) if h.purpose == "dog_bone"]


# ---------------------------------------------------------------------------------------------- rules
def test_the_new_kinds_are_rules_with_their_settings():
    assert {"halving", "tab"} <= set(KINDS)
    rule = JointRule.parse("tab tab=80 cutter=6 play=0.2 spacing=250")
    assert (rule.tab, rule.cutter, rule.play, rule.spacing) == (80, 6, 0.2, 250) and rule.slotted
    assert JointRule.parse(rule.text()) == rule and JointRule.from_json(rule.to_json()) == rule
    assert JointRule("halving").text() == "halving" and JointRule("halving", cutter=10).text() == "halving cutter=10"
    with pytest.raises(ValueError):
        JointRule("tab", cutter=30)
    with pytest.raises(ValueError):
        JointRule("tab", tab=10)


# ---------------------------------------------------------------------------------------------- cross-halving
def test_two_crossing_boards_get_matching_half_slots_with_dog_bones():
    up = upright(Joints(all=JointRule("dowel")))
    plan = plan_of(("__up__", up), ("__shelf__", crossing_shelf(Joints(faces=(("b1", JointRule("halving")),)))))
    face = faces(plan, "__shelf__")["b1"]
    assert face.state == "made" and face.holes == 6, face
    # The shelf: from its front edge to the middle of its 532 mm depth, the upright's 18 mm and the play wide.
    (mine,) = slots(plan, "__shelf__", "bound_2_01")
    assert mine.kind == "halving" and mine.face[0] == "Z" and mine.cutter == 8
    assert (mine.low[1], mine.high[1], mine.high[0] - mine.low[0], mine.high[2] - mine.low[2]) == (0, 266, 18.5, 18)
    # The upright: from its back edge to the same middle, the shelf's thickness and the play high.
    (theirs,) = slots(plan, "__up__", "bound_1_01")
    assert (theirs.low[1], theirs.high[1], theirs.high[2] - theirs.low[2], theirs.high[0] - theirs.low[0]) == \
        (266, 532, 18.5, 18)
    assert theirs.face[0] == "X"
    # A dog-bone at both inner corners of each slot (the slot's bottom), the size of the cutter, through.
    shelf_bones = bones(plan, "__shelf__", "bound_2_01")
    assert sorted(round(h.origin[1], 3) for h in shelf_bones) == [round(266 - BONE, 3)] * 2
    assert sorted(round(h.origin[0], 3) for h in shelf_bones) == [round(mine.low[0] + BONE, 3),
                                                                   round(mine.high[0] - BONE, 3)]
    assert all(h.through and h.diameter == 8 for h in shelf_bones)
    assert sorted(round(h.origin[1], 3) for h in bones(plan, "__up__", "bound_1_01")) == [round(266 + BONE, 3)] * 2
    # Each board's plan is clean: the dog-bones belong to their slot.
    part = service.Boards([service.board_part("bound_1_01", "", (0, 0, 0), (18, 532, 684), 0)])
    assert not checked_plan(part, plan.holes("__up__", "bound_1_01"), plan.grooves("__up__", "bound_1_01")).issues


def test_the_other_boards_rule_decides_with_it_and_the_same_edge_is_refused():
    shelf_rule = Joints(faces=(("b1", JointRule("halving")),))
    # The upright slotted from its back edge by its own rule: one pair of slots, made once.
    plan = plan_of(("__up__", upright(Joints(faces=(("b2", JointRule("halving")),)))),
                   ("__shelf__", crossing_shelf(shelf_rule)))
    assert faces(plan, "__up__")["b2"].state == faces(plan, "__shelf__")["b1"].state == "made"
    assert len(slots(plan, "__up__", "bound_1_01")) == len(slots(plan, "__shelf__", "bound_2_01")) == 1
    # Both from the front: refused, nothing cut.
    plan = plan_of(("__up__", upright(Joints(faces=(("b1", JointRule("halving")),)))),
                   ("__shelf__", crossing_shelf(shelf_rule)))
    face = faces(plan, "__shelf__")["b1"]
    assert face.state == "unused" and face.problem
    assert face.reason == tr("{other} is slotted from the same edge: two boards that cross are slotted from opposite "
                             "edges.", other=face.other)
    assert not slots(plan, "__shelf__", "bound_2_01") and not slots(plan, "__up__", "bound_1_01")


def test_an_edge_that_crosses_nothing_and_a_large_face_are_not_slotted():
    plan = plan_of(("__shelf__", crossing_shelf(Joints(faces=(("b1", JointRule("halving")),
                                                              ("t1", JointRule("halving")))))))
    assert faces(plan, "__shelf__")["b1"].state == "free"
    assert faces(plan, "__shelf__")["b1"].reason == tr("it crosses no board along this edge.")
    assert faces(plan, "__shelf__")["t1"].state == "unused"


def test_a_slot_that_would_meet_a_hole_is_refused():
    # A shelf on cam locks against the upright's right face at the crossing height: its bolts are in the slot.
    beside = BoundPart(Layout("face", Anchor(F("bottom", "+z"), 300)),
                       Span(Anchor(FaceRef("__up__", "bound_1_01", "+x")), Anchor(F("right", "-x"))), shelf().b,
                       role="bound_3", joints=Joints(all=JointRule("minifix")))
    plan = plan_of(("__up__", upright()), ("__beside__", beside),
                   ("__shelf__", crossing_shelf(Joints(faces=(("b1", JointRule("halving")),)))))
    # The slot is planned first: the cam bolt that would go into it is refused (no shift gets it out of 266 mm).
    assert faces(plan, "__shelf__")["b1"].state == "made"
    cams = faces(plan, "__beside__")["a1"]
    assert cams.state == "refused" and tr("Cross-halving slot").lower() in cams.reason, cams.reason
    # Planned after the cam locks (it depends on that shelf here): the slot is refused and nothing of it is left.
    late = BoundPart(Layout("face", Anchor(FaceRef("__beside__", "bound_3_01", "+z"), -18)), shelf().a, shelf().b,
                     role="bound_2", joints=Joints(faces=(("b1", JointRule("halving")),)))
    plan = plan_of(("__up__", upright()), ("__beside__", beside), ("__shelf__", late))
    halving = faces(plan, "__shelf__")["b1"]
    assert faces(plan, "__beside__")["a1"].state == "made" and halving.state == "refused" and halving.problem
    assert not slots(plan, "__up__", "bound_1_01") and not slots(plan, "__shelf__", "bound_2_01")
    assert not bones(plan, "__shelf__", "bound_2_01") and not bones(plan, "__up__", "bound_1_01")


# ---------------------------------------------------------------------------------------------- tabs
def test_tabs_reach_through_the_other_board_with_notches_between_and_slots_for_them():
    plan = plan_of(("__up__", upright()), ("__shelf__", tabbed_shelf(Joints(faces=(("a2", JointRule("tab")),)))))
    face = faces(plan, "__shelf__")["a2"]
    assert face.state == "made", face
    notches = slots(plan, "__shelf__", "bound_2_01")
    mortises = slots(plan, "__up__", "bound_1_01")
    assert {g.kind for g in notches} == {"notch"} and {g.kind for g in mortises} == {"mortise"}
    assert len(mortises) == 3 and len(notches) == 4         # 532 mm: three tabs, the edge cut back around them
    # The notches are the upright's thickness deep at the end of the shelf (400 mm long, its last 18 mm in it).
    assert {(g.low[0], g.high[0]) for g in notches} == {(382, 400)}
    tabs = [(a.high[1], b.low[1]) for a, b in zip(sorted(notches, key=lambda g: g.low[1]),
                                                  sorted(notches, key=lambda g: g.low[1])[1:])]
    assert [round(b - a, 3) for a, b in tabs] == [60.0] * 3
    # Every tab's slot is the play larger and goes through the upright; four dog-bones each; two per tab on the
    # shelf (the notches' inner corners).
    for (begin, end), slot in zip(tabs, sorted(mortises, key=lambda g: g.low[1])):
        assert (slot.low[1], slot.high[1]) == (begin - 0.25, end + 0.25)
        assert (slot.low[0], slot.high[0]) == (0, 18) and slot.high[2] - slot.low[2] == 18.5
    assert len(bones(plan, "__up__", "bound_1_01")) == 12 and len(bones(plan, "__shelf__", "bound_2_01")) == 6


def test_tabs_need_the_board_through_the_other_one_and_room_for_the_cutter():
    plan = plan_of(("__up__", upright()),
                   ("__shelf__", tabbed_shelf(Joints(faces=(("a2", JointRule("tab")),)), reach=0.0)))
    face = faces(plan, "__shelf__")["a2"]
    assert face.state == "unused" and face.reason == tr(
        "tabs go through {other}: let the board reach through it (a gap of −{thickness} mm).", other=face.other,
        thickness="18")
    plan = plan_of(("__up__", upright()),
                   ("__shelf__", tabbed_shelf(Joints(faces=(("a2", JointRule("tab", cutter=20)),)))))
    assert faces(plan, "__shelf__")["a2"].reason == tr("the Ø{cutter} mm cutter is wider than the {width} mm slot.",
                                                       cutter="20", width="18.5")


# ---------------------------------------------------------------------------------------------- outputs
@pytest.fixture
def session(tmp_path):
    from mobilya import api
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Geçme", "code": "BP"})
    session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1"})
    return session


def _create(session, spec: BoundPart, label: str) -> str:
    data = {k: v for k, v in spec.to_json().items() if k not in ("role", "label")}
    return session.execute("bound_create", {"spec": data, "label": label})["name"]


def test_the_slots_reach_cnc_the_cut_list_labels_and_the_board_sheet(session, tmp_path):
    from dataclasses import replace
    from mobilya.services.bound import rows, shape_notes
    from mobilya.services.drilling_export import export_cnc
    from mobilya.services.gcode import generate, validate
    from mobilya.services.labels import LabelDesign, cabinet_labels
    from mobilya.services.machining import DEFAULT_PROFILE, Tool, view_job
    from tests.test_stage_bp3 import session_entries
    up = _create(session, upright(), "Dikme")
    shelf_spec = crossing_shelf(Joints(faces=(("b1", JointRule("halving")),)))
    _create(session, shelf_spec, "Raf")
    models = session.project()["bound"]
    # The cut list: the rectangle stays the saw size; the slot and its dog-bones are on the row and in the notes.
    found = {r.part_name: r for r in rows(models, "BP")}
    row, other = found["Raf"], found["Dikme"]
    assert (row.length, row.width) == (764, 532) and len(row.slots) == 1 and len(row.reliefs) == 2
    (u0, v0, u1, v1), = row.slots
    assert (round(u1 - u0, 3), round(v1 - v0, 3)) == (18.5, 266) and len(other.slots) == 1
    notes = " ".join(shape_notes(models, "BP"))
    assert tr("{count} × {slot} {width} × {length} mm through", count=1, slot=tr("Cross-halving slot").lower(),
              width="18.5", length="266") in notes
    label = cabinet_labels([row], "BP")[0]
    assert tr("{count} slots (CNC)", count=1) in LabelDesign.texts(label)["holes"]
    # The face program: a through pocket, milled by no wider a cutter than the dog-bones (a 16 mm endmill is left
    # alone), the dog-bones drilled through; the program passes its own check.
    entry = next(e for e in session_entries(session) if e.code.startswith("BP-B") and "Raf" in e.label)
    part = next(p for p in entry.cabinet.parts())
    (view,) = [v for v in entry.plan.face_views(part.role) if v.face[0] == part.thickness_axis]
    job = view_job(view, part)
    (area,) = job.areas
    assert (area.kind, area.through, area.depth, area.tool, area.mill_width) == ("pocket", True, 18, 8, 8)
    assert sum(1 for b in job.bores if b.through and b.diameter == 8) == 2
    profile = replace(DEFAULT_PROFILE, tools=DEFAULT_PROFILE.tools + (Tool(9, "endmill", 16.0, 18000, 1000, 3000, 6),))
    program = generate(job, profile)
    assert "T9 " not in program.text and "W18.5" in program.text and not program.warnings, program.warnings
    assert validate(job, profile, program.text).ok
    # Every program family is written without a failure.
    result = export_cnc(session_entries(session), tmp_path / "cnc", DEFAULT_PROFILE,
                        ("dxf", "gcode", "edge", "horizontal", "mpr"), (), session.catalog, None, "BP", [])
    assert not [w for w in result.warnings if "not written" in w or "failed" in w], result.warnings
    assert up
