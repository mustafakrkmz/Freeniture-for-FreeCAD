"""Real FreeCAD acceptance for stage BP3 (joints per face of the bound parts): cam locks, shelf pins and dowels drilled
in 3D in both boards (the cabinet's and the bound part's), each board one valid solid, the drilling plan and every CNC
program checked, one Undo step per change, kept through save/reopen; a rule that would hit an existing hole refused
without an Undo step; the holes following a cabinet widened through Freeniture and natively."""
from dataclasses import asdict
import json

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.i18n import tr
from mobilya.settings import Settings

pytestmark = pytest.mark.integration

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0, model_holes=True)
STANDARD = {"set": "standard"}


def face(obj: str, role: str, side: str, gap: float = 0.0) -> dict:
    return {"face": {"object": obj, "role": role, "side": side}, "gap": gap}


def shelf_spec(obj: str, gap: float, joints: dict | None = None) -> dict:
    spec = {"layout": {"mode": "face", "start": face(obj, "bottom", "+z", gap)},
            "a": {"first": face(obj, "left", "+x"), "second": face(obj, "right", "-x")},
            "b": {"first": face(obj, "left", "-y", 20), "second": face(obj, "back", "-y")}}
    if joints is not None:
        spec["joints"] = joints
    return spec


@pytest.fixture
def session(cad, tmp_path):
    return api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))


def _doc(session):
    import FreeCAD
    return FreeCAD.getDocument(session.document)


def _new(session, cabinet: Cabinet = CABINET) -> str:
    session.execute("project_new", {"label": "Bağlantı", "code": "BP"})
    return session.execute("cabinet_create", {"spec": asdict(cabinet), "label": "Dolap 1",
                                              "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})["name"]


def _cuts(session, name: str) -> dict:
    from mobilya.cad import bound_joints
    return bound_joints.drilled(_doc(session).getObject(name))


def _cabinet_cut(session, cabinet: str, role: str):
    from mobilya.cad import holes
    return holes.drilled(_doc(session).getObject(cabinet))[role]


def _solid(obj, point) -> bool:
    import FreeCAD
    return obj.Shape.isInside(FreeCAD.Vector(*point), 0.01, True)


def _valid(obj) -> None:
    shape = obj.Shape
    assert not shape.isNull() and shape.isValid() and len(shape.Solids) == 1, obj.Label


def test_cam_locks_pins_and_dowels_in_both_boards(session, tmp_path):
    from mobilya.cad import holes
    cabinet = _new(session)
    doc = _doc(session)
    steps = len(doc.UndoNames)
    # A fixed shelf with cam locks at both ends, 200 mm above the bottom.
    fixed = session.execute("bound_create", {"spec": shelf_spec(cabinet, 200, {"all": "minifix"}),
                                             "label": "Sabit raf"})["name"]
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Create bound part")
    # A loose shelf on pins (the workshop standard), 450 mm above the bottom.
    loose = session.execute("bound_create", {"spec": shelf_spec(cabinet, 450, STANDARD), "label": "Raf"})["name"]
    # A partition from the bottom to the fixed shelf, doweled top and bottom (it stands on a bound part).
    partition = {"layout": {"mode": "face", "start": face(cabinet, "left", "+x", 382)},
                 "a": {"first": face(cabinet, "bottom", "+z"), "second": face(fixed, "bound_1_01", "-z")},
                 "b": {"first": face(cabinet, "left", "-y", 20), "second": face(cabinet, "back", "-y")},
                 "joints": {"set": "dowel"}}
    middle = session.execute("bound_create", {"spec": partition, "label": "Bölme"})["name"]
    assert len(doc.UndoNames) == steps + 3
    joints = {m["name"]: m for m in session.execute("bound_joints")["bound_parts"]}
    made = {name: {f["face"]: f["rule"] for f in joints[name]["faces"] if f["state"] == "made"}
            for name in (fixed, loose, middle)}
    assert made[fixed] == {"a1": "minifix", "a2": "minifix"}
    assert made[loose] == {"a1": "shelf_pins", "a2": "shelf_pins"}
    assert made[middle] == {"a1": "dowel", "a2": "dowel"}
    assert not any(joints[name]["problems"] for name in joints)
    # 3D: the fixed shelf is drilled (its housings, channels, dowels and the partition's dowel holes from below), the
    # loose one rests on pins in the sides (nothing in itself), the partition is drilled in both edges.
    cuts = _cuts(session, fixed)
    assert set(cuts) == {"bound_1_01"} and not _cuts(session, loose) and set(_cuts(session, middle)) == {"bound_3_01"}
    for cut in (cuts["bound_1_01"], _cuts(session, middle)["bound_3_01"]):
        _valid(cut)
        assert cut.Shape.Volume < cut.Base.Shape.Volume - 100
    board = cuts["bound_1_01"]
    x0, y0, z0 = (board.Base.Placement.Base.x, board.Base.Placement.Base.y, board.Base.Placement.Base.z)
    assert (x0, y0, z0) == (18.0, 20.0, 218.0)
    assert not _solid(board, (x0 + 34, y0 + 50, z0 + 5))            # in the cam housing (underside, 34 mm in)
    assert _solid(board, (x0 + 34, y0 + 75, z0 + 5))                # wood beside it
    assert not _solid(board, (x0 + 10, y0 + 50, z0 + 9))            # in the channel of the left end
    assert not _solid(board, (x0 + 382 + 9, y0 + 50, z0 + 5))       # the partition's dowel hole from below
    # The cabinet's boards: bolts and pins in the sides, the partition's dowels in the bottom, by the same rules.
    left = _cabinet_cut(session, cabinet, "left")
    _valid(left)
    assert not _solid(left, (18 - 5, 20 + 50, 218 + 9))             # the Ø5 cam bolt hole
    assert not _solid(left, (18 - 5, 37, 450 + 18 - 4))             # the shelf pin of the loose shelf, row 37
    assert _solid(left, (18 - 5, 37 + 20, 450 + 18 - 4))
    bottom = _cabinet_cut(session, cabinet, "bottom")
    assert not _solid(bottom, (400 + 9, 20 + 50, 18 - 5))
    extra = json.loads(doc.getObject(cabinet).JointHoles)
    purposes = sorted({h["purpose"] for h in extra["holes"]})
    assert purposes == ["cam_bolt", "dowel_face", "shelf_pin", "shelf_pin_adjust"]
    status = holes.status(doc.getObject(cabinet), Cabinet(**session.cabinets()[0]["parameters"]))
    assert status["modelled"] and not status["stale"]
    # Hardware and the cut list.
    hardware = {h["key"]: h["quantity"] for h in session.execute("bound_joints", {"name": fixed})["hardware"]}
    assert hardware == {"minifix15": 4, "minifix_cap": 4, "dowel_8x30": 4}
    assert {h["key"]: h["quantity"] for h in joints[loose]["hardware"]} == {"shelf_pin_5": 4}
    # Drilling plan PDF, hole list and every CNC program family, each checked before it is written.
    out = tmp_path / "out"
    session.execute("export_drilling_pdf", {"path": str(out / "drilling.pdf")})
    assert (out / "drilling.pdf").stat().st_size > 10000
    session.execute("export_hole_csv", {"path": str(out / "holes.csv")})
    text = (out / "holes.csv").read_text(encoding="utf-8-sig")
    assert "BP-B1-01" in text and "BP-B3-01" in text
    result = session.execute("export_cnc", {"folder": str(out / "cnc"),
                                            "formats": ["dxf", "gcode", "edge", "horizontal", "sheet", "mpr"]})
    readme = (out / "cnc" / "README.txt").read_text(encoding="utf-8")
    assert "failed its" not in readme and "not written" not in readme, readme[-2000:]
    files = [p.name for p in (out / "cnc").rglob("*")]
    assert any(f.startswith("BP-B1-01__") and f.endswith(".nc") for f in files)
    assert any(f.startswith("BP-B1-01__") and f.endswith(".mpr") for f in files)
    assert result["files"] > 10
    # JSON: valid by its schema, the joints in the specification and the holes of every drilled board.
    session.execute("export_json", {"path": str(out / "p.json")})
    data = json.loads((out / "p.json").read_text(encoding="utf-8"))
    from mobilya.services.project_json import validation_errors
    assert not validation_errors(data)
    parts = {b["id"]: b for part in data["bound_parts"] for b in part["parts"]}
    assert parts["BP-B1-01"]["holes"] and "holes" not in parts["BP-B2-01"]
    assert data["bound_parts"][0]["spec"]["joints"] == {"all": "minifix"}
    # Save and reopen: the holes and their state stay; a change still carries them.
    path = tmp_path / "joints.FCStd"
    session.execute("project_save", {"path": str(path)})
    document = session.cad.reopen_document(session.document, path)
    session.document = document
    session.changed()
    assert set(_cuts(session, fixed)) == {"bound_1_01"}
    assert not any(m["stale"] for m in session.execute("bound_describe")["bound_parts"])
    _valid(_cabinet_cut(session, cabinet, "left"))


def test_a_rule_that_would_hit_a_hole_is_refused_without_an_undo_step(session):
    cabinet = _new(session, Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=1, shelf_count=0,
                                    model_holes=True))
    plan = drilling_plan(Cabinet(**session.cabinets()[0]["parameters"]))
    plate = min(h.origin[2] for h in plan.for_role("left") if h.purpose == "hinge_plate")
    doc = _doc(session)
    steps = len(doc.UndoNames)
    # Shelf pins exactly where the hinge plate is screwed to the side: refused with the reason, nothing changed.
    with pytest.raises(api.ApiError) as refused:
        session.execute("bound_create", {"spec": shelf_spec(cabinet, plate + 4 - 18, STANDARD), "label": "Raf"})
    assert tr("Hinge plate") in str(refused.value) and len(doc.UndoNames) == steps
    assert not session.project()["bound"]
    # A bound part already there: a face rule that would hit the plate is refused as well.
    name = session.execute("bound_create", {"spec": shelf_spec(cabinet, 300, {"all": "minifix"}),
                                            "label": "Raf"})["name"]
    steps = len(doc.UndoNames)
    with pytest.raises(api.ApiError):
        session.execute("bound_update", {"name": name, "spec": shelf_spec(cabinet, plate + 4 - 18, STANDARD)})
    assert len(doc.UndoNames) == steps
    with pytest.raises(api.ApiError):
        session.execute("bound_joints_set", {"name": name, "faces": {"b1": "dowel"}})   # its front edge is free
    assert len(doc.UndoNames) == steps


def test_the_holes_follow_a_wider_cabinet_in_mobilya_and_natively(session):
    cabinet = _new(session)
    doc = _doc(session)
    name = session.execute("bound_create", {"spec": shelf_spec(cabinet, 200, {"all": "minifix"}),
                                            "label": "Raf"})["name"]
    steps = len(doc.UndoNames)
    session.execute("cabinet_update", {"name": cabinet, "spec": {"width": 1000}})
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Resize cabinet")
    cut = _cuts(session, name)["bound_1_01"]
    _valid(cut)
    assert cut.Base.Length.Value == 964
    assert not _solid(cut, (18 + 964 - 10, 70, 218 + 9))            # the channel of the right-hand end, at 1000 mm
    right = _cabinet_cut(session, cabinet, "right")
    _valid(right)
    assert not _solid(right, (1000 - 18 + 5, 70, 218 + 9))          # its bolt in the right side, moved with it
    assert not session.execute("bound_describe", {"name": name})["stale"]
    # Undo: the cabinet, the shelf and its holes go back in one step.
    session.execute("model_undo")
    cut = _cuts(session, name)["bound_1_01"]
    assert cut.Base.Length.Value == 764 and not _solid(cut, (18 + 764 - 10, 70, 218 + 9))
    session.execute("model_redo")
    # Natively: the cabinet's Width in the property editor; the board and the holes of its ends follow at once.
    doc.getObject(cabinet).Parameters.Width = 1100
    doc.recompute()
    cut = _cuts(session, name)["bound_1_01"]
    _valid(cut)
    assert cut.Base.Length.Value == 1064
    assert not _solid(cut, (18 + 1064 - 10, 70, 218 + 9))           # the right-hand end's holes went along
    assert _solid(cut, (18 + 964 - 10, 70, 218 + 9))                # nothing left behind at the old end
    # The cabinet's own drilling follows at the next Freeniture change (as before stage BP3): it says so.
    session.changed()
    assert session.execute("bound_describe", {"name": name})["stale"]
    session.execute("cabinet_update", {"name": cabinet, "spec": {"width": 1100}})
    assert not session.execute("bound_describe", {"name": name})["stale"]
    right = _cabinet_cut(session, cabinet, "right")
    assert not _solid(right, (1100 - 18 + 5, 70, 218 + 9))


def test_joint_commands_delete_and_undo(session, tmp_path):
    cabinet = _new(session)
    doc = _doc(session)
    name = session.execute("bound_create", {"spec": shelf_spec(cabinet, 250), "label": "Raf"})["name"]
    root = doc.getObject(cabinet)
    assert "JointHoles" not in root.PropertiesList          # no joints: nothing new in the cabinet
    assert not _cuts(session, name)
    steps = len(doc.UndoNames)
    preview = session.execute("bound_joints_set", {"name": name, "set": "standard", "faces": {"a2": "minifix"}},
                              dry_run=True)
    assert {f["face"]: f["rule"] for f in preview["faces"] if f["state"] == "made"} == {"a1": "shelf_pins",
                                                                                       "a2": "minifix"}
    assert len(doc.UndoNames) == steps
    session.execute("bound_joints_set", {"name": name, "set": "standard", "faces": {"a2": "minifix"}})
    assert len(doc.UndoNames) == steps + 1 and set(_cuts(session, name)) == {"bound_1_01"}
    assert json.loads(root.JointHoles)["holes"]
    session.execute("bound_joints_reset", {"name": name, "to": "set"})
    assert len(doc.UndoNames) == steps + 2 and not _cuts(session, name)     # pins only: nothing in the shelf
    session.execute("model_undo")
    assert set(_cuts(session, name)) == {"bound_1_01"}
    # Deleting the bound part takes its holes out of the cabinet in the same step; Undo brings both back.
    session.execute("bound_delete", {"name": name})
    assert not root.JointHoles and doc.getObject(name) is None
    left = _cabinet_cut(session, cabinet, "left")
    assert _solid(left, (18 - 5, 20 + 50, 18 + 250 + 9))
    session.execute("model_undo")
    assert json.loads(doc.getObject(cabinet).JointHoles)["holes"] and set(_cuts(session, name)) == {"bound_1_01"}
    # STEP exports the drilled board.
    import Part
    target = tmp_path / "joints.step"
    session.execute("export_step", {"path": str(target)})
    shape = Part.read(str(target))
    assert any(abs(s.Volume - 764 * 532 * 18) > 1 and abs(s.Volume - 764 * 532 * 18) < 20000 for s in shape.Solids)
