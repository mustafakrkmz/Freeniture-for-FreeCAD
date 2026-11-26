"""Real FreeCAD checks for the quality round of the cabinet domain and the bound parts (run by
tools/run_freecad_tests.py): loose shelves with play built and following natively, the sink base's hinges and handle
drilled clear of its rail in 3D, an orphaned bound part moving with its cabinet, the default band and the cam housings
of bound boards."""
from dataclasses import asdict

import pytest

from mobilya import api
from mobilya.domain.cabinet import SHELF_BACK_PLAY, SHELF_PLAY, Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.settings import Settings

pytestmark = pytest.mark.integration

WALL = Cabinet(width=600, height=720, depth=330, plinth_height=0, door_count=2, shelf_count=2, model_holes=True)
SINK = Cabinet(width=800, height=820, depth=560, plinth_height=100, door_count=2, shelf_count=0, worktop_thickness=38,
               cutout="sink", cutout_width=760, cutout_depth=460, handle_spacing=128, model_holes=True)
BOX = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)


@pytest.fixture
def session(cad, tmp_path):
    return api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))


def _doc(session):
    import FreeCAD
    return FreeCAD.getDocument(session.document)


def _new(session, spec: Cabinet, label: str = "Dolap 1", placement: dict | None = None) -> str:
    session.execute("project_new", {"label": "Kalite", "code": "Q"})
    return session.execute("cabinet_create", {"spec": asdict(spec), "label": label,
                                              "placement": placement or {"x": 0, "y": 0, "z": 0,
                                                                         "rotation": 0}})["name"]


def _parts(session, name: str) -> dict:
    return {p["role"]: p for p in session.cad.inspect_cabinet(session.document, name)["parts"]}


def face(obj: str, role: str, side: str, gap: float = 0.0) -> dict:
    return {"face": {"object": obj, "role": role, "side": side}, "gap": gap}


def test_loose_shelves_have_play_in_3d_and_follow_a_native_edit(session, tmp_path):
    name = _new(session, WALL)
    doc = _doc(session)
    clear = WALL.width - 2 * WALL.panel_thickness
    shelf = _parts(session, name)["shelf_01"]
    assert shelf["size_mm"][0] == pytest.approx(clear - 2 * SHELF_PLAY)
    # Flush with the front by default (October 2026), SHELF_BACK_PLAY short of the back.
    assert shelf["size_mm"][1] == pytest.approx(WALL.interior_depth - WALL.shelf_inset - SHELF_BACK_PLAY)
    assert shelf["position_mm"][:2] == pytest.approx([WALL.panel_thickness + SHELF_PLAY, WALL.shelf_inset])
    assert all(p["valid"] and p["solid_count"] == 1 for p in _parts(session, name).values())
    # The shelf's native expressions keep the play: the cabinet's Width edited in the property editor.
    obj = doc.getObject(shelf["name"])
    assert any("1 mm" in text or "2 mm" in text for text in dict(obj.ExpressionEngine).values())
    doc.getObject(name).Parameters.Width = 700
    doc.recompute()
    assert obj.Length.Value == pytest.approx(700 - 2 * WALL.panel_thickness - 2 * SHELF_PLAY)
    doc.getObject(name).Parameters.Width = 600
    doc.recompute()
    # Through Freeniture: one Undo step; Undo and Redo.
    steps = len(doc.UndoNames)
    session.execute("cabinet_update", {"name": name, "spec": {"width": 900}})
    assert len(doc.UndoNames) == steps + 1
    assert _parts(session, name)["shelf_01"]["size_mm"][0] == pytest.approx(900 - 36 - 2 * SHELF_PLAY)
    session.execute("model_undo")
    assert _parts(session, name)["shelf_01"]["size_mm"][0] == pytest.approx(clear - 2 * SHELF_PLAY)
    session.execute("model_redo")
    assert _parts(session, name)["shelf_01"]["size_mm"][0] == pytest.approx(900 - 36 - 2 * SHELF_PLAY)
    # Saved and reopened: the same shelf, still following.
    path = tmp_path / "shelves.FCStd"
    session.execute("project_save", {"path": str(path)})
    session.document = session.cad.reopen_document(session.document, path)
    session.changed()
    assert _parts(session, name)["shelf_01"]["size_mm"][0] == pytest.approx(900 - 36 - 2 * SHELF_PLAY)
    session.execute("cabinet_update", {"name": name, "spec": {"width": 800}})
    assert _parts(session, name)["shelf_01"]["size_mm"][0] == pytest.approx(800 - 36 - 2 * SHELF_PLAY)


def test_the_sink_base_hinge_and_handle_are_drilled_clear_of_its_rail(session):
    import FreeCAD
    from mobilya.cad import holes
    name = _new(session, SINK, "Evye")
    doc = _doc(session)
    parts = _parts(session, name)
    assert all(p["valid"] and p["solid_count"] == 1 for p in parts.values())
    rail = parts["top_rail_front"]
    rail_low = rail["position_mm"][2]
    plan = drilling_plan(SINK)
    door = next(p for p in SINK.parts() if p.role == "door_1")
    handle = sorted(door.position[2] + h.origin[2] for h in plan.for_role("door_1") if h.purpose == "handle")
    cups = sorted(door.position[2] + h.origin[2] for h in plan.for_role("door_1") if h.purpose == "hinge_cup")
    assert handle[-1] < rail_low and cups[-1] <= rail_low - 35 + 1e-6
    cut = holes.drilled(doc.getObject(name))["door_1"]
    assert cut.Shape.isValid() and len(cut.Shape.Solids) == 1
    x = door.position[0] + door.size[0] - 40.0
    y = door.position[1] + door.size[1] / 2
    # The handle hole goes through the door below the rail; where the rule used to drill it (60 mm under the door's
    # top), the door is whole now.
    assert not cut.Shape.isInside(FreeCAD.Vector(x, y, handle[-1]), 0.01, True)
    assert cut.Shape.isInside(FreeCAD.Vector(x, y, door.position[2] + door.size[2] - 60), 0.01, True)
    assert not [i for i in plan.issues if i.code in ("hinge_board", "handle_board")]
    assert len(doc.UndoNames) >= 1


def test_an_orphan_on_a_gone_shelf_moves_with_its_cabinet(session):
    cabinet = _new(session, BOX)
    doc = _doc(session)
    spec = {"layout": {"mode": "face", "start": face(cabinet, "shelf_02", "+z", 100)},
            "a": {"first": face(cabinet, "left", "+x"), "second": face(cabinet, "right", "-x")},
            "b": {"first": face(cabinet, "left", "-y", 20), "second": face(cabinet, "back", "-y")}}
    name = session.execute("bound_create", {"spec": spec, "label": "Raf üstü"})["name"]
    from mobilya.cad import bound
    board = bound.boards(doc.getObject(name))["bound_1_01"]
    local = (board.Placement.Base.x, board.Placement.Base.y, board.Placement.Base.z)
    session.execute("part_change", {"name": cabinet, "changes": [{"role": "shelf_02", "key": "deleted",
                                                                  "value": True}]})
    assert session.execute("bound_describe", {"name": name})["state"] == "orphan"
    steps = len(doc.UndoNames)
    session.execute("cabinet_move", {"name": cabinet, "placement": {"x": 0, "y": 0, "z": 300, "rotation": 0}})
    assert len(doc.UndoNames) == steps + 1
    import Part
    board = bound.boards(doc.getObject(name))["bound_1_01"]
    assert (board.Placement.Base.x, board.Placement.Base.y, board.Placement.Base.z) == pytest.approx(local)
    box = Part.getShape(doc.getObject(name)).BoundBox
    assert box.ZMin == pytest.approx(300 + local[2])           # in the world: raised with the cabinet
    session.execute("model_undo")
    box = Part.getShape(doc.getObject(name)).BoundBox
    assert box.ZMin == pytest.approx(local[2])


def test_bound_cam_housings_go_under_the_board_however_it_was_placed(session):
    cabinet = _new(session, Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0))
    doc = _doc(session)
    a = {"first": face(cabinet, "left", "+x"), "second": face(cabinet, "right", "-x")}
    b = {"first": face(cabinet, "left", "-y", 20), "second": face(cabinet, "back", "-y")}
    hung = {"layout": {"mode": "face", "start": face(cabinet, "top", "-z", 702 - 336)}, "a": a, "b": b,
            "joints": {"all": "minifix"}}
    name = session.execute("bound_create", {"spec": hung, "label": "Asma raf"})["name"]
    import FreeCAD
    from mobilya.cad import bound, bound_joints
    model = next(m for m in session.project()["bound"] if m["name"] == name)
    housings = [h for h in model["joints"]["holes"]["bound_1_01"] if h["purpose"] == "cam_housing"]
    assert housings and {h["face"] for h in housings} == {"Z-"}       # hung from the top, still under the board
    board = bound.boards(doc.getObject(name))["bound_1_01"]
    cut = bound_joints.drilled(doc.getObject(name))["bound_1_01"]
    assert cut.Shape.isValid() and len(cut.Shape.Solids) == 1
    base = board.Placement.Base
    for hole in housings:                   # drilled from the underside: open there, the top over it whole
        x, y = base.x + hole["origin"][0], base.y + hole["origin"][1]
        assert not cut.Shape.isInside(FreeCAD.Vector(x, y, base.z + 1.0), 0.01, True)
        assert cut.Shape.isInside(FreeCAD.Vector(x, y, base.z + board.Height.Value - 1.0), 0.01, True)
    assert session.execute("bound_describe", {"name": name})["state"] == "ok"
