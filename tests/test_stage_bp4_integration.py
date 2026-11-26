"""Real FreeCAD acceptance for stage BP4 (bound parts between faces at an angle): an attic room with a sloped ceiling
(its walls cut by it), a trapezoid partition touching the slope with shelves between it and a wall, a triangle filler,
a bisector (mitre) corner of two boards; the slope changed in one Undo step, Undo and Redo, save and reopen, STEP, the
cut list, the outline programs and the JSON."""
import json
import math
from pathlib import Path

import pytest

from mobilya import api
from mobilya.domain.room import Slope, preset
from mobilya.i18n import tr
from mobilya.settings import Settings

pytestmark = pytest.mark.integration

KNEE, ANGLE = 1000.0, 45.0


def face(obj: str, role: str, side: str, gap: float = 0.0) -> dict:
    return {"face": {"object": obj, "role": role, "side": side}, "gap": gap}


@pytest.fixture
def session(cad, tmp_path):
    return api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))


def _doc(session):
    import FreeCAD
    return FreeCAD.getDocument(session.document)


def attic(angle: float = ANGLE, knee: float = KNEE):
    room = preset("closed", (3600, 2400, 3600, 2400), height=2600)
    return room.__class__(**{**{f: getattr(room, f) for f in room.__dataclass_fields__},
                             "slopes": (Slope(1, knee, angle),)})


def partition_spec(room: str) -> dict:
    """A partition square to the knee wall (wall 1), 800 mm from wall 4: from wall 1 600 mm into the room, from the
    floor up to the slope."""
    return {"layout": {"mode": "face", "start": face(room, "wall_4", "-y", 800)},
            "a": {"first": face(room, "wall_1", "-y"), "size": 600, "sense": "out"},
            "b": {"first": face(room, "floor", "+z"), "second": face(room, "slope_1", "-z")}}


def _shown(doc, name: str, role: str):
    from mobilya.cad import bound
    from mobilya.cad.bound_joints import shown
    root = doc.getObject(name)
    return shown(root, role, bound.boards(root)[role])


def _trapezoid(angle: float, knee: float = KNEE, depth: float = 600.0) -> float:
    return 18 * depth * (2 * knee + depth * math.tan(math.radians(angle))) / 2


def test_an_attic_partition_and_shelves_follow_the_slope_in_one_step(session, tmp_path):
    session.execute("project_new", {"label": "Çatı katı", "code": "CK"})
    session.execute("room_create", {"room": attic().to_json()})
    doc = _doc(session)
    room = session.project()["room"]["name"]
    inspected = session.project()["room"]
    walls = {part["role"]: part for part in inspected["parts"]}
    assert "slope_1" in walls and walls["slope_1"]["valid"]
    from mobilya.cad.room import expected_volume
    for number in range(1, 5):
        assert walls[f"wall_{number}"]["valid"]
        assert walls[f"wall_{number}"]["volume"] == pytest.approx(expected_volume(attic(), number), rel=1e-4)
    # The knee wall is cut on its top: lower than the room.
    knee_wall = doc.getObject(walls["wall_1"]["name"]).Shape.BoundBox
    assert knee_wall.ZMax < 1000.0 + 1e-6
    steps = len(doc.UndoNames)
    partition = session.execute("bound_create", {"spec": partition_spec(room), "label": "Bölme"})["name"]
    assert len(doc.UndoNames) == steps + 1
    shape = _shown(doc, partition, "bound_1_01").Shape
    assert shape.isValid() and len(shape.Solids) == 1
    assert shape.Volume == pytest.approx(_trapezoid(ANGLE), rel=1e-6)
    assert shape.BoundBox.ZMax == pytest.approx(KNEE + 600)       # the board touches the slope
    described = session.execute("bound_describe", {"name": partition})
    assert described["state"] == "ok" and not described["stale"] and not described["problems"]
    # Natively: the size in the property editor moves the box (its expressions); the shape is renewed by Freeniture's
    # next change, the part is stale meanwhile.
    from mobilya.cad import bound
    params = doc.getObject(partition).Parameters
    params.SizeA = 800
    doc.recompute()
    box = bound.boards(doc.getObject(partition))["bound_1_01"]
    assert box.Length.Value == pytest.approx(800) and box.Height.Value == pytest.approx(KNEE + 800)
    assert session.execute("bound_describe", {"name": partition})["stale"]
    session.execute("bound_rebuild")
    assert _shown(doc, partition, "bound_1_01").Shape.Volume == pytest.approx(_trapezoid(ANGLE, depth=800), rel=1e-6)
    assert not session.execute("bound_describe", {"name": partition})["stale"]
    session.execute("bound_update", {"name": partition, "spec": {"a": partition_spec(room)["a"]}})
    assert _shown(doc, partition, "bound_1_01").Shape.Volume == pytest.approx(_trapezoid(ANGLE), rel=1e-6)
    # Shelves between the partition and wall 2, under the slope: bevelled back edges against it.
    shelves = {"layout": {"mode": "spread", "start": face(room, "floor", "+z", 300),
                          "end": face(room, "ceiling", "-z", 900), "count": 2},
               "a": {"first": {"face": {"object": partition, "role": "bound_1_01", "side": "-y"}, "gap": 0},
                     "second": face(room, "wall_2", "-y")},
               "b": {"first": face(room, "slope_1", "-z"), "size": 400, "sense": "out"}}
    shelf = session.execute("bound_create", {"spec": shelves, "label": "Raf"})["name"]
    for role in ("bound_2_01", "bound_2_02"):
        solid = _shown(doc, shelf, role).Shape
        assert solid.isValid() and len(solid.Solids) == 1
    # Change the slope: everything follows in one step; Undo and Redo.
    steps = len(doc.UndoNames)
    session.execute("room_update", {"slopes": [{"wall": 1, "knee": KNEE, "angle": 40}]})
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Change room")
    assert _shown(doc, partition, "bound_1_01").Shape.Volume == pytest.approx(_trapezoid(40), rel=1e-6)
    session.execute("model_undo")
    assert _shown(doc, partition, "bound_1_01").Shape.Volume == pytest.approx(_trapezoid(ANGLE), rel=1e-6)
    session.execute("model_redo")
    assert _shown(doc, partition, "bound_1_01").Shape.Volume == pytest.approx(_trapezoid(40), rel=1e-6)
    # Save and reopen: the same shapes.
    path = tmp_path / "attic.FCStd"
    session.execute("project_save", {"path": str(path)})
    volume = _shown(doc, partition, "bound_1_01").Shape.Volume
    session.document = session.cad.reopen_document(session.document, path)
    session.changed()
    doc = _doc(session)
    names = [m["name"] for m in session.project()["bound"]]
    assert _shown(doc, names[0], "bound_1_01").Shape.Volume == pytest.approx(volume, rel=1e-9)
    assert not any(m["stale"] for m in session.project()["bound"])


def _room(session, room=None) -> str:
    session.execute("project_new", {"label": "Çatı katı", "code": "CK"})
    session.execute("room_create", {"room": (room or attic()).to_json()})
    return session.project()["room"]["name"]


def test_a_triangle_filler_and_a_bisector_corner(session):
    room = _room(session)
    doc = _doc(session)
    filler = {"layout": {"mode": "face", "start": face(room, "wall_4", "-y", 300)},
              "a": {"first": face(room, "wall_1", "-y"), "size": 1500, "sense": "out"},
              "b": {"first": face(room, "floor", "+z", 1800), "second": face(room, "slope_1", "-z")}}
    name = session.execute("bound_create", {"spec": filler, "label": "Dolgu"})["name"]
    shape = _shown(doc, name, "bound_1_01").Shape
    assert shape.isValid() and len(shape.Solids) == 1 and len(shape.Faces) == 5       # a triangular prism
    assert shape.Volume == pytest.approx(18 * 700 * 700 / 2, rel=1e-6)
    # A side and a top meeting in a mitre: both boards cut to the bisecting plane, in one step.
    side = {"layout": {"mode": "face", "start": face(room, "wall_4", "-y", 1200)},
            "a": {"first": face(room, "wall_1", "-y", 700), "size": 600, "sense": "out"},
            "b": {"first": face(room, "floor", "+z"), "size": 800, "sense": "out"}}
    side_name = session.execute("bound_create", {"spec": side, "label": "Yan"})["name"]
    assert _shown(doc, side_name, "bound_2_01").TypeId == "Part::Box"                 # a plain box so far
    top = {"layout": {"mode": "face", "start": face(room, "floor", "+z", 782)},
           "a": {"first": face(room, "wall_2", "-y"),
                 "second": {"face": {"object": side_name, "role": "bound_2_01", "side": "-y"}, "gap": 0}},
           "b": {"first": face(room, "wall_1", "-y", 700), "size": 600, "sense": "out"},
           "corners": {"a2": "bisector"}}
    steps = len(doc.UndoNames)
    top_name = session.execute("bound_create", {"spec": top, "label": "Üst"})["name"]
    assert len(doc.UndoNames) == steps + 1
    mitre = 18 * 18 * 600 / 2
    top_shape = _shown(doc, top_name, "bound_3_01").Shape
    side_shape = _shown(doc, side_name, "bound_2_01").Shape
    assert top_shape.isValid() and side_shape.isValid()
    assert side_shape.Volume == pytest.approx(600 * 18 * 800 - mitre, rel=1e-6)
    assert top_shape.Volume == pytest.approx((3600 - 1218) * 600 * 18 + 600 * 18 * 18 - mitre, rel=1e-6)
    placed = []
    for obj in (_shown(doc, top_name, "bound_3_01"), _shown(doc, side_name, "bound_2_01")):
        solid = obj.Shape.copy()
        solid.Placement = obj.getGlobalPlacement()
        placed.append(solid)
    assert placed[0].common(placed[1]).Volume < 1e-3                                   # they meet, they do not cross
    assert placed[0].distToShape(placed[1])[0] < 1e-6
    session.execute("model_undo")
    assert _shown(doc, side_name, "bound_2_01").TypeId == "Part::Box"                 # Undo takes the mitre away
    session.execute("model_redo")
    assert _shown(doc, side_name, "bound_2_01").Shape.Volume == pytest.approx(600 * 18 * 800 - mitre, rel=1e-6)


def test_the_outputs_of_shaped_boards(session, tmp_path):
    from dataclasses import replace
    from mobilya.services.gcode import generate, validate
    from mobilya.services.machining import DEFAULT_PROFILE
    room = _room(session)
    name = session.execute("bound_create", {"spec": partition_spec(room), "label": "Bölme"})["name"]
    out = tmp_path / "out"
    session.execute("export_cutlist_csv", {"path": str(out / "cut.csv")})
    text = (out / "cut.csv").read_text(encoding="utf-8-sig")
    assert "CK-B1-01" in text and tr("cut: {shape}", shape=tr("trapezoid")) in text and ";1600;600;18" in text
    labels = session.execute("export_labels_pdf", {"path": str(out / "labels.pdf")})
    assert labels["labels"] == 1
    from mobilya.api.commands.exports import _labels
    label = next(item for item in _labels(session, {"scope": "project"}) if item.part_id == "CK-B1-01")
    assert len(label.outline) == 4
    first = session.execute("export_json", {"path": str(out / "one.json")})
    assert first["valid"]
    data = json.loads((out / "one.json").read_text(encoding="utf-8"))
    assert data["bound_parts"][0]["parts"][0]["shape"] == "trapezoid" and data["room"]["slopes"]
    from mobilya.ui.tasks import run_task
    result = run_task("import_json", {"path": str(out / "one.json")}, session.cad)
    other = api.Session(session.cad, result["document"], session.settings)
    other.execute("export_json", {"path": str(out / "two.json")})
    from mobilya.services.project_json import comparable
    again = json.loads((out / "two.json").read_text(encoding="utf-8"))
    one, two = comparable(data), comparable(again)
    one.pop("cost", None), two.pop("cost", None)
    assert one == two
    # STEP: the trapezoid with its true volume, where it stands.
    session.execute("export_step", {"path": str(out / "all.step")})
    import Part
    solids = Part.read(str(out / "all.step")).Solids
    board = next(s for s in solids if abs(s.Volume - _trapezoid(ANGLE)) < 1)
    expected = _shown(_doc(session), name, "bound_1_01").Shape.BoundBox
    assert board.BoundBox.ZMax == pytest.approx(expected.ZMax) and board.BoundBox.XMin == pytest.approx(expected.XMin)
    # CNC: the outline program with the true outline, checked like every face program.
    session.execute("export_cnc", {"folder": str(out / "cnc"), "formats": ["dxf", "gcode", "svg"]})
    files = [p.name for p in (out / "cnc").iterdir()]
    assert any(f.startswith("CK-B1-01__") and f.endswith(".nc") for f in files)
    from mobilya.services.bound import face_jobs
    job = face_jobs(session.project()["bound"], "CK")[0]
    assert len(job.outline) == 4
    profile = replace(DEFAULT_PROFILE, contour=True)
    check = validate(job, profile, generate(job, profile).text)
    assert check.ok, check.problems


def test_older_files_open_and_change_as_before(session, tmp_path):
    """A room without slopes and a bound part saved before stage BP4 (no Corners, no BoardShape) open unchanged and
    upgrade at the next change."""
    from mobilya.cad import bound, room as room_model
    plain = preset("closed", (3600, 2400, 3600, 2400), height=2600)
    room = _room(session, plain)
    doc = _doc(session)
    root = room_model.container(doc)
    signature = root.RoomSignature
    assert "slopes" not in json.loads(root.Parameters.RoomSpec)
    spec = {"layout": {"mode": "face", "start": face(room, "wall_4", "-y", 800)},
            "a": {"first": face(room, "wall_1", "-y"), "size": 600, "sense": "out"},
            "b": {"first": face(room, "floor", "+z"), "second": face(room, "ceiling", "-z")}}
    name = session.execute("bound_create", {"spec": spec, "label": "Bölme"})["name"]
    params = doc.getObject(name).Parameters
    params.removeProperty("Corners")                    # as a file of stage BP1/BP3 has it
    box = bound.boards(doc.getObject(name))["bound_1_01"]
    assert "BoardShape" not in box.PropertiesList and box.TypeId == "Part::Box"
    path = tmp_path / "old.FCStd"
    session.execute("project_save", {"path": str(path)})
    session.document = session.cad.reopen_document(session.document, path)
    session.changed()
    doc = _doc(session)
    assert room_model.container(doc).RoomSignature == signature
    described = session.execute("bound_describe", {"name": name})
    assert described["state"] == "ok" and not described["stale"]
    session.execute("room_update", {"slopes": [{"wall": 1, "knee": KNEE, "angle": ANGLE}]})
    session.execute("bound_update", {"name": name, "spec": {"b": {"first": face(room, "floor", "+z"),
                                                                   "second": face(room, "slope_1", "-z")}}})
    assert "Corners" in doc.getObject(name).Parameters.PropertiesList
    assert _shown(doc, name, "bound_1_01").Shape.Volume == pytest.approx(_trapezoid(ANGLE), rel=1e-6)
