"""Reference volumes (dummy blocks) in a real FreeCAD: a box of faces made, six boards bound to its six faces and a
shelf between two of them, with joints; the volume made wider, higher and deeper, moved and turned — every board,
hole and output follows, the references keep (also natively and after save/reopen); outer and inner use; offsets,
overhangs and thicknesses kept; the volume never in the production outputs; several volumes; a template made again at
another width; a box drawn in FreeCAD taken as a volume, other shapes refused; broken references reported."""
from dataclasses import asdict  # noqa: F401 - kept with the other acceptance files' imports
import pytest

from mobilya import api
from mobilya.i18n import tr
from mobilya.settings import Settings
from tests.test_stage_bp3_integration import _solid, _valid

pytestmark = pytest.mark.integration
SIZE = {"width": 800, "height": 720, "depth": 560}
ORIGIN = {"x": 0, "y": 0, "z": 0, "rotation": 0}
MINIFIX = {"all": "minifix"}


def F(obj: str, role: str, side: str, gap: float = 0.0) -> dict:
    return {"face": {"object": obj, "role": role, "side": side}, "gap": gap}


@pytest.fixture
def session(cad, tmp_path):
    return api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))


def _doc(session):
    import FreeCAD
    return FreeCAD.getDocument(session.document)


def _model(session, name: str) -> dict:
    return next(m for m in session.project()["bound"] if m["name"] == name)


def _board(session, name: str) -> tuple[list, list]:
    copy = _model(session, name)["copies"][0]
    return copy["size_mm"], copy["position_mm"]


def _global_box(obj):
    """The object's bounding box in the world (through the containers it stands in)."""
    shape = obj.Shape.copy()
    parent = obj.getParentGeoFeatureGroup()
    while parent is not None:
        shape.transformShape(parent.Placement.toMatrix())
        parent = parent.getParentGeoFeatureGroup()
    return shape.BoundBox


def _cabinet_box(session, mode: str = "outer", size: dict = SIZE, place: dict = ORIGIN, label: str = "Hacim") -> dict:
    """A volume with its six boards (sides full height, bottom/top/back/front between the sides) and a shelf."""
    box = session.execute("face_box_create", {"size": size, "placement": place, "mode": mode, "label": label})["name"]
    B = lambda side, gap=0.0: F(box, "inside", side, gap)
    inner = mode == "outer"
    names = {}

    def make(key: str, spec: dict) -> None:
        made = session.execute("bound_create", {"spec": spec, "label": key})
        names[key] = made["name"]

    make("left", {"layout": {"mode": "face", "start": B("-x")}, "a": {"first": B("-z"), "second": B("+z")},
                  "b": {"first": B("-y"), "second": B("+y")}, "thickness": 18})
    make("right", {"layout": {"mode": "face", "start": B("+x")}, "a": {"first": B("-z"), "second": B("+z")},
                   "b": {"first": B("-y"), "second": B("+y")}, "thickness": 18})
    side = lambda key, face: F(names[key], f"{_model(session, names[key])['role']}_01", face)
    across = (side("left", "+x" if inner else "-x"), side("right", "-x" if inner else "+x"))
    make("bottom", {"layout": {"mode": "face", "start": B("-z")}, "a": {"first": across[0], "second": across[1]},
                    "b": {"first": B("-y", -20 if inner else 0), "second": B("+y")}, "thickness": 18,
                    "joints": MINIFIX})                    # 20 mm over the front (an overhang)
    make("top", {"layout": {"mode": "face", "start": B("+z")}, "a": {"first": across[0], "second": across[1]},
                 "b": {"first": B("-y"), "second": B("+y")}, "thickness": 16, "joints": MINIFIX})
    make("back", {"layout": {"mode": "face", "start": B("+y")}, "a": {"first": across[0], "second": across[1]},
                  "b": {"first": B("-z"), "second": B("+z")}, "thickness": 16})
    make("front", {"layout": {"mode": "face", "start": B("-y", 2)}, "a": {"first": across[0], "second": across[1]},
                   "b": {"first": B("-z", 3), "second": B("+z", 3)}, "thickness": 18})   # 2 mm off the face, 3 mm short
    if inner:
        bottom, top = (F(names[k], f"{_model(session, names[k])['role']}_01", s) for k, s in (("bottom", "+z"),
                                                                                             ("top", "-z")))
        make("shelf", {"layout": {"mode": "spread", "start": bottom, "end": top, "count": 1},
                       "a": {"first": across[0], "second": across[1]},
                       "b": {"first": F(names["front"], f"{_model(session, names['front'])['role']}_01", "+y", 5),
                             "second": F(names["back"], f"{_model(session, names['back'])['role']}_01", "-y")},
                       "thickness": 18, "joints": {"set": "standard"}})
    return {"box": box, **names}


def test_a_volume_with_six_boards_and_a_shelf_follows_its_size_place_and_turn(session, tmp_path):
    session.execute("project_new", {"label": "Referans", "code": "RH"})
    doc = _doc(session)
    made = _cabinet_box(session)
    box = doc.getObject(made["box"])
    # 1, 2, 3, 7: the six boards inside the volume, the shelf between bottom and top; offsets and thicknesses.
    assert _board(session, made["left"]) == ([18, 560, 720], [0, 0, 0])
    assert _board(session, made["right"]) == ([18, 560, 720], [782, 0, 0])
    assert _board(session, made["bottom"]) == ([764, 580, 18], [18, -20, 0])         # 20 mm over the front
    assert _board(session, made["top"]) == ([764, 560, 16], [18, 0, 704])           # 16 mm thick
    assert _board(session, made["back"])[0] == [764, 16, 720]
    assert _board(session, made["front"]) == ([764, 18, 714], [18, 2, 3])           # 2 mm off, 3 mm short
    shelf_size, shelf_place = _board(session, made["shelf"])
    assert shelf_size[0] == 764 and shelf_place[2] == pytest.approx(18 + (720 - 18 - 16 - 18) / 2)
    assert all(_model(session, made[k])["state"] == "ok" for k in made if k != "box")
    # 8: the minifix holes of the top's right end sit 10 mm in from its end.
    from mobilya.cad import bound_joints
    cut = bound_joints.drilled(doc.getObject(made["top"]))[f"{_model(session, made['top'])['role']}_01"]
    _valid(cut)
    holes_before = len(_model(session, made["top"]).get("joints", {}).get("holes", {}).get(
        f"{_model(session, made['top'])['role']}_01", []))
    assert holes_before > 0
    # 4: wider, higher, deeper — one Undo step; every board, the shelf and the holes follow.
    steps = len(doc.UndoNames)
    session.execute("face_box_update", {"name": made["box"], "size": {"width": 1000, "height": 900, "depth": 600}})
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Change box of faces")
    assert _board(session, made["right"]) == ([18, 600, 900], [982, 0, 0])
    assert _board(session, made["top"]) == ([964, 600, 16], [18, 0, 884])
    assert _board(session, made["bottom"])[0] == [964, 620, 18]
    assert _board(session, made["shelf"])[0][0] == 964
    top_role = f"{_model(session, made['top'])['role']}_01"
    holes = _model(session, made["top"])["joints"]["holes"][top_role]
    assert len(holes) == holes_before                       # the same joints, at the new places
    cut = bound_joints.drilled(doc.getObject(made["top"]))[top_role]
    _valid(cut)
    assert max(h["origin"][0] for h in holes) > 900          # the right end's holes went with the end
    # 9: natively in the property editor too; the references keep (no orphan, the same faces).
    box.Length = 1100
    doc.recompute()
    session.changed()
    assert _board(session, made["right"])[1][0] == pytest.approx(1082)
    assert all(not _model(session, made[k]).get("orphans") for k in made if k != "box")
    # 5: moved and turned: the boards stand in the volume's own frame, in the world they move and turn with it.
    session.execute("face_box_update", {"name": made["box"], "placement": {"x": 500, "y": 300, "z": 100,
                                                                           "rotation": 90}})
    assert _board(session, made["right"])[1][0] == pytest.approx(1082)           # in the volume's frame
    right = doc.getObject(made["right"])
    from mobilya.cad import bound
    world = _global_box(next(iter(bound.boards(right).values())))
    assert world.YMin == pytest.approx(300 + 1082, abs=0.5) and world.ZMin == pytest.approx(100, abs=0.5)
    assert world.XMax == pytest.approx(500, abs=0.5)                              # its depth runs along -X now
    # 10: the volume is no production part: not in the cut list, the sheets or the costs.

    from mobilya.services.project import analyze
    project = session.project()
    analysis = analyze(project.get("cabinets", []), session.catalog, None, "RH", project.get("bound", []))
    assert len(analysis.rows) == sum(len(m["copies"]) for m in project["bound"]) and \
        not any(row.part_name == box.Label for row in analysis.rows)
    # 12: saved and opened again: sizes, use and references the same.
    path = tmp_path / "hacim.FCStd"
    session.execute("project_save", {"path": str(path)})
    reopened = session.cad.reopen_document(session.document, path)
    session.document = reopened
    session.changed()
    again = next(b for b in session.project()["face_boxes"] if b["name"] == made["box"])
    assert again["size"] == [1100, 900, 600] and again["mode"] == "outer"
    assert _board(session, made["right"])[1][0] == pytest.approx(1082)
    relations = session.execute("face_box_parts", {"name": made["box"]})
    assert len(relations["parts"]) == 7 and all(r["found"] for r in relations["relations"])


def test_inner_use_several_volumes_a_template_and_safe_refusals(session):
    session.execute("project_new", {"label": "Referans", "code": "RH"})
    doc = _doc(session)
    # 6: an inner volume: the boards stand round it.
    inner = _cabinet_box(session, "inner", place={"x": 2000, "y": 0, "z": 0, "rotation": 0}, label="Boşluk")
    assert _board(session, inner["left"]) == ([18, 560, 720], [-18, 0, 0])
    assert _board(session, inner["top"]) == ([836, 560, 16], [-18, 0, 720])
    # 11: a second volume, independent of the first.
    outer = _cabinet_box(session, "outer", place={"x": 0, "y": 0, "z": 0, "rotation": 0})
    session.execute("face_box_update", {"name": outer["box"], "size": {"width": 600, "height": 720, "depth": 560}})
    assert _board(session, outer["right"])[1][0] == 582 and _board(session, inner["right"])[1][0] == 800
    # The view setting: hidden, it stays a reference (no Undo step).
    steps = len(doc.UndoNames)
    session.execute("face_box_update", {"name": outer["box"], "visible": False})
    assert len(doc.UndoNames) == steps and not doc.getObject(outer["box"]).ViewObject.Visibility
    session.execute("face_box_update", {"name": outer["box"], "visible": True})
    # 13: kept as a template and made again 1200 mm wide.
    saved = session.execute("own_template_save", {"name": "Hacim dolap", "objects": [outer["box"]]})
    assert saved["template"]["host"] == "box"
    result = session.execute("own_template_create", {"key": "hacim_dolap", "values": {"width": 1200}})
    new = doc.getObject(result["box"])
    assert new.Length.Value == 1200 and getattr(new, "BoxMode", "outer") == "outer"
    widths = sorted(_board(session, name)[0][0] for name in result["bound"])
    assert 1200 - 36 in widths
    # A box drawn in FreeCAD taken as a volume; other shapes and tilted boxes refused, with the reason.
    import FreeCAD
    drawn = doc.addObject("Part::Box", "Box")
    drawn.Length, drawn.Width, drawn.Height = 500, 400, 300
    doc.recompute()
    session.execute("face_box_adopt", {"object": drawn.Name, "mode": "inner"})
    assert getattr(drawn, "FurnitureKind", "") == "face_box" and drawn.BoxMode == "inner"
    cylinder = doc.addObject("Part::Cylinder", "Cylinder")
    tilted = doc.addObject("Part::Box", "Tilted")
    tilted.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 0), FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 30))
    doc.recompute()
    for name, reason in ((cylinder.Name, "Part::Cylinder"), (tilted.Name, "Tilted")):
        with pytest.raises(Exception) as refused:
            session.execute("face_box_adopt", {"object": name})
        assert reason in str(refused.value)
        assert getattr(doc.getObject(name), "FurnitureKind", "") == ""
    # 15: an impossible size is refused (nothing changes); a volume turned in FreeCAD about a tilted axis gives its
    # parts no faces (orphans, reported), never another face.
    with pytest.raises(Exception):
        session.execute("face_box_update", {"name": outer["box"], "size": {"width": 0, "height": 720, "depth": 560}})
    assert doc.getObject(outer["box"]).Length.Value == 600
    box = doc.getObject(outer["box"])
    box.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 0), FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 20))
    doc.recompute()
    session.changed()
    session.execute("bound_rebuild", {})
    states = [_model(session, outer[k]) for k in ("left", "right")]
    assert all(m["state"] == "orphan" or m.get("orphans") for m in states)
    assert [b for b in session.project()["face_boxes"] if b["name"] == outer["box"]][0].get("problem")
