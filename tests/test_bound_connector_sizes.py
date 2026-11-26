"""The sizes of the connectors of bound parts (October 2026), in plain Python: the cabinets' dowels (8×30 … 10×40) and
cam locks (Minifix 15 with the 34 or the 24 mm bolt, Minifix 12) kept by a bound part's joints, only when they are not
the defaults (older parts read and drill the same); the
holes, the board checks and the hardware lines follow them; the commands and the outputs."""
import json

import pytest

from mobilya import api
from mobilya.domain.bound.rules import DEFAULT_SET, JointRule, Joints
from mobilya.domain.bound.spec import Anchor, BoundPart, Layout, Span, from_native, native_values
from mobilya.i18n import tr
from mobilya.settings import Settings
from tests.api_fakes import ApiCad
from tests.test_stage_bp3 import F, partition, planned, shelf


def _holes(plan, owner: str, role: str) -> set:
    return {(h.purpose, h.face, h.diameter, h.depth) for h in plan.holes(owner, role)}


def _items(plan) -> list:
    return [(i.key, i.quantity) for i in plan.items("__new__")]


# ---------------------------------------------------------------------------------------------- the setting
def test_a_bound_part_keeps_its_sizes_only_when_they_are_not_the_defaults():
    plain = Joints(DEFAULT_SET)
    assert (plain.dowel_size, plain.minifix_size) == ("8x30", "15") and plain.sizes() == {}
    assert set(plain.to_json()) == {"set"} and plain.lines() == []
    old = shelf(joints=plain)
    assert native_values(old)["JointRules"] == [] and from_native(native_values(old)) == old
    sized = Joints(None, JointRule("minifix"), (("a2", JointRule("dowel")),), "10x40", "15_24")
    assert sized.lines() == ["all=minifix", "a2=dowel", "dowel=10x40", "minifix=15_24"]
    assert sized.to_json() == {"all": "minifix", "faces": {"a2": "dowel"}, "dowel_size": "10x40",
                               "minifix_size": "15_24"}
    assert Joints.from_json(json.loads(json.dumps(sized.to_json()))) == sized
    assert Joints.from_native("", sized.lines()) == sized
    spec = shelf(joints=sized)
    assert from_native(native_values(spec)) == spec and BoundPart.from_json(spec.to_json()) == spec
    with pytest.raises(ValueError, match=tr("A dowel is {sizes}.", sizes="8x30, 8x35, 8x40, 10x35, 10x40")):
        Joints(dowel_size="6x30")
    with pytest.raises(ValueError, match=tr("A cam lock is Minifix {sizes}.", sizes="15, 15_24, 12")):
        Joints.from_native("", ["all=minifix", "minifix=20"])
    with pytest.raises(ValueError):
        Joints.from_json({"all": "dowel", "screw_size": "4x30"})
    # The kinds a part's faces may take (the panel shows the sizes for them).
    assert Joints(DEFAULT_SET).kinds() >= {"shelf_pins", "minifix", "groove"}
    assert Joints(DEFAULT_SET, JointRule("dowel")).kinds() == {"dowel"}
    assert Joints(None, JointRule("glue"), (("a1", JointRule("minifix")),)).kinds() == {"glue", "minifix"}


# ---------------------------------------------------------------------------------------------- the holes
def test_cam_locks_and_their_dowels_take_the_parts_sizes_as_a_cabinets_do():
    plan, faces = planned(shelf(200, Joints(all=JointRule("minifix"))))
    assert _holes(plan, "__new__", "bound_1_01") == {
        ("cam_housing", "Z-", 15.0, 13.5), ("cam_channel", "X-", 8.0, 34.0), ("cam_channel", "X+", 8.0, 34.0),
        ("dowel_edge", "X-", 8.0, 19.0), ("dowel_edge", "X+", 8.0, 19.0)}
    assert _items(plan) == [("minifix15", 4), ("minifix_cap", 4), ("dowel_8x30", 4)]
    # Minifix 15 with the 24 mm bolt and 8×35 dowels: the housings 24 mm from the ends, longer dowel holes.
    plan, faces = planned(shelf(200, Joints(all=JointRule("minifix"), dowel_size="8x35", minifix_size="15_24")))
    assert faces["a1"].state == faces["a2"].state == "made"
    board = plan.holes("__new__", "bound_1_01")
    assert sorted((h.origin[0], h.origin[1]) for h in board if h.purpose == "cam_housing") == [
        (24, 50), (24, 482), (740, 50), (740, 482)]
    assert {(h.purpose, h.depth) for h in board if h.purpose != "cam_housing"} == {("cam_channel", 24.0),
                                                                                   ("dowel_edge", 24.0)}
    assert _items(plan) == [("minifix15_24", 4), ("minifix_cap", 4), ("dowel_8x35", 4)]
    assert plan.items("__new__")[0].note == tr("Housing centre {distance} mm from the edge", distance="24")
    # Minifix 12 and 10×40 dowels: a Ø12 housing, Ø10 dowels 15 mm into the side.
    plan, _ = planned(shelf(200, Joints(all=JointRule("minifix"), dowel_size="10x40", minifix_size="12")))
    assert ("cam_housing", "Z-", 12.0, 13.5) in _holes(plan, "__new__", "bound_1_01")
    assert ("dowel_edge", "X-", 10.0, 26.0) in _holes(plan, "__new__", "bound_1_01")
    assert _holes(plan, "Cabinet", "left") == {("cam_bolt", "X+", 5.0, 11.0), ("dowel_face", "X+", 10.0, 15.0)}
    assert _items(plan) == [("minifix12", 4), ("minifix_cap", 4), ("dowel_10x40", 4)]
    assert plan.items("__new__")[0].name == tr("Minifix {size} (cam housing + bolt)", size="12")


def test_the_board_checks_follow_the_cam_lock_and_the_dowel():
    # A 12 mm shelf is too thin for a Minifix 15, not for a Minifix 12.
    _, faces = planned(shelf(200, Joints(all=JointRule("minifix")), thickness=12))
    assert faces["a1"].state == "unused" and "15" in faces["a1"].reason
    _, faces = planned(shelf(200, Joints(all=JointRule("minifix"), minifix_size="12"), thickness=12))
    assert faces["a1"].state == faces["a2"].state == "made"
    # Dowels into the cabinet's bottom and top: their diameter and face hole.
    plan, faces = planned(partition(joints=Joints(all=JointRule("dowel"), dowel_size="10x40")))
    assert faces["a1"].state == faces["a2"].state == "made"
    assert _holes(plan, "Cabinet", "bottom") == {("dowel_face", "Z+", 10.0, 15.0)}
    assert _holes(plan, "__new__", "bound_1_01") == {("dowel_edge", "Z-", 10.0, 26.0), ("dowel_edge", "Z+", 10.0, 26.0)}
    assert _items(plan) == [("dowel_10x40", 2 * len([h for h in plan.holes("Cabinet", "bottom")]))]


def test_two_edges_in_one_plane_take_half_the_dowel_each():
    def beside(size: str) -> BoundPart:     # a board in the left side's plane, standing out in front of it
        return BoundPart(Layout("face", Anchor(F("left", "-x"), -18.0)),
                         Span(Anchor(F("left", "-y")), size=200, sense="out"),
                         Span(Anchor(F("bottom", "-z")), Anchor(F("top", "+z"))),
                         joints=Joints(all=JointRule("dowel"), dowel_size=size))
    plan, faces = planned(beside("8x30"))
    assert faces["a1"].state == "made" and _holes(plan, "Cabinet", "left") == {("dowel_edge", "Y-", 8.0, 15.0)}
    plan, faces = planned(beside("10x40"))
    assert faces["a1"].state == "made" and _holes(plan, "Cabinet", "left") == {("dowel_edge", "Y-", 10.0, 20.0)}
    assert {h[2:] for h in _holes(plan, "__new__", "bound_1_01")} == {(10.0, 20.0)}


@pytest.fixture
def cabinet_session(tmp_path):
    """A project with the stage BP3 tests' cabinet."""
    from dataclasses import asdict
    from tests.test_stage_bp3 import CABINET
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Bağlantı", "code": "BP"})
    session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1"})
    return session


def test_the_bound_part_commands_and_outputs_take_the_sizes(cabinet_session, tmp_path):
    from mobilya.services.drilling_export import export_cnc, hole_rows
    from mobilya.services.machining import DEFAULT_PROFILE
    from tests.test_stage_bp3 import _create, session_entries
    session = cabinet_session
    # The sizes given alone change only the sizes; a reset to the part's set keeps them.
    part = _create(session, shelf(200, Joints(all=JointRule("minifix"))), "Raf")
    preview = session.execute("bound_joints_set", {"name": part, "minifix_size": "12"}, dry_run=True)
    assert ("minifix12", 4) in [(i["key"], i["quantity"]) for i in preview["hardware"]]
    session.execute("bound_joints_set", {"name": part, "minifix_size": "12", "dowel_size": "10x35"})
    joints = session.execute("bound_joints", {"name": part})["joints"]
    assert joints == {"all": "minifix", "dowel_size": "10x35", "minifix_size": "12"}
    session.execute("bound_joints_set", {"name": part, "set": "standard"})
    session.execute("bound_joints_reset", {"name": part, "to": "set"})
    assert session.execute("bound_joints", {"name": part})["joints"]["minifix_size"] == "12"
    with pytest.raises(api.ApiError):
        session.execute("bound_joints_set", {"name": part, "dowel_size": "7x30"})
    # The drilled boards and every program family carry the Ø12 housings and the Ø10 dowels.
    session.execute("bound_joints_set", {"name": part, "all": "minifix"})
    entries = session_entries(session)
    rows = [r for r in hole_rows(entries) if r["part_id"] == "BP-B1-01"]
    assert {r["purpose"] for r in rows} >= {tr("Minifix housing")}
    assert {float(r["diameter"]) for r in rows} >= {12.0, 10.0}
    folder = tmp_path / "cnc"
    result = export_cnc(entries, folder, DEFAULT_PROFILE, ("dxf", "gcode", "edge", "horizontal", "mpr"), (),
                        session.catalog, None, "BP", [])
    assert not [w for w in result.warnings if "not written" in w or "failed" in w], result.warnings
    assert any(p.name.startswith("BP-B1-01") and p.suffix == ".mpr" for p in folder.rglob("*"))
    # JSON: the sizes in the specification, valid by its schema.
    from mobilya.services.project_json import validation_errors
    session.execute("export_json", {"path": str(tmp_path / "p.json")})
    data = json.loads((tmp_path / "p.json").read_text(encoding="utf-8"))
    assert not validation_errors(data)
    assert data["bound_parts"][0]["spec"]["joints"]["minifix_size"] == "12"
