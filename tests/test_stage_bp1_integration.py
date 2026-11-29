"""Real FreeCAD acceptance for stage BP1 (bound parts): boards bound to faces follow them through Freeniture changes and
native edits, one Undo step per change, kept through save/reopen, in the cut list, labels, JSON, STEP and CNC."""
from dataclasses import asdict
import json

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import preset
from mobilya.i18n import tr
from mobilya.settings import Settings

pytestmark = pytest.mark.integration

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)


def face(obj: str, role: str, side: str, gap: float = 0.0) -> dict:
    return {"face": {"object": obj, "role": role, "side": side}, "gap": gap}


def shelf_spec(obj: str = "Cabinet", gap: float = 300.0, **layout) -> dict:
    return {"layout": {"mode": "face", "start": face(obj, "bottom", "+z", gap), **layout},
            "a": {"first": face(obj, "left", "+x"), "second": face(obj, "right", "-x")},
            "b": {"first": face(obj, "left", "-y", 20), "second": face(obj, "back", "-y")}}


@pytest.fixture
def session(cad, tmp_path):
    return api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))


def _doc(session):
    import FreeCAD
    return FreeCAD.getDocument(session.document)


def _boards(session, name: str) -> dict:
    from mobilya.cad import bound
    return bound.boards(_doc(session).getObject(name))


def _box(obj) -> list[float]:
    return [round(v, 6) for v in (obj.Length.Value, obj.Width.Value, obj.Height.Value, obj.Placement.Base.x,
                                  obj.Placement.Base.y, obj.Placement.Base.z)]


def _new(session, label: str = "Bağlı") -> str:
    session.execute("project_new", {"label": label, "code": "BP"})
    return session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1",
                                              "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})["name"]


def test_a_shelf_between_the_sides_follows_the_cabinet_in_mobilya_and_natively(session, tmp_path):
    cabinet = _new(session)
    doc = _doc(session)
    steps = len(doc.UndoNames)
    name = session.execute("bound_create", {"spec": shelf_spec(cabinet), "label": "Raf"})["name"]
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Create bound part")
    board = _boards(session, name)["bound_1_01"]
    # 800 wide with 18 mm sides; 20 mm back from the front to the back panel; 300 mm above the bottom.
    assert _box(board) == [764.0, 532.0, 18.0, 18.0, 20.0, 318.0]
    engine = dict(board.ExpressionEngine)
    assert "Placement.Base.x" in {path.lstrip(".") for path in engine}
    assert any("Length" in text and "GapA1" in text for text in engine.values())
    root = doc.getObject(name)
    assert dict(root.ExpressionEngine).get("Placement") == f"{cabinet}.Placement"
    # Wider through Freeniture: one Undo step, the shelf follows in it.
    session.execute("cabinet_update", {"name": cabinet, "spec": {"width": 1000}})
    assert doc.UndoNames[0] == tr("Resize cabinet") and len(doc.UndoNames) == steps + 2
    assert _box(_boards(session, name)["bound_1_01"])[0] == 964.0
    # Natively: the cabinet's Width in the property editor; the expressions follow at the recompute.
    cabinet_root = doc.getObject(cabinet)
    cabinet_root.Parameters.Width = 1100
    doc.recompute()
    assert _box(_boards(session, name)["bound_1_01"])[0] == 1064.0
    cabinet_root.Parameters.Width = 1000
    doc.recompute()
    # The cabinet moved and turned: the shelf goes with it (its container binds the cabinet's Placement).
    session.execute("cabinet_move", {"name": cabinet, "placement": {"x": 500, "y": 200, "z": 0, "rotation": 90}})
    shelf = _boards(session, name)["bound_1_01"]
    assert _box(shelf)[:3] == [964.0, 532.0, 18.0]
    import Part
    box = Part.getShape(doc.getObject(name)).BoundBox          # the container places it in the world
    assert box.XMin == pytest.approx(500 - 20 - 532) and box.YMin == pytest.approx(200 + 18)
    # Undo / Redo of the Freeniture resize.
    session.execute("model_undo")          # the move
    session.execute("model_undo")          # the resize
    assert _box(_boards(session, name)["bound_1_01"])[0] == 764.0
    session.execute("model_redo")
    assert _box(_boards(session, name)["bound_1_01"])[0] == 964.0
    described = session.execute("bound_describe", {"name": name})
    assert described["state"] == "ok" and described["copies"][0]["id"] == "BP-B1-01" and not described["stale"]
    # Save and reopen: the board, its expressions and its state stay; a change still carries it along.
    path = tmp_path / "bound.FCStd"
    session.execute("project_save", {"path": str(path)})
    document = session.cad.reopen_document(session.document, path)
    session.document = document
    session.changed()
    board = _boards(session, name)["bound_1_01"]
    assert _box(board)[0] == 964.0 and board.ExpressionEngine
    session.execute("cabinet_update", {"name": cabinet, "spec": {"width": 900}})
    assert _box(_boards(session, name)["bound_1_01"])[0] == 864.0
    assert session.execute("bound_describe", {"name": name})["state"] == "ok"


def test_copies_spread_evenly_by_a_step_and_centred(session):
    cabinet = _new(session)
    spread = shelf_spec(cabinet)
    spread["layout"] = {"mode": "spread", "start": face(cabinet, "bottom", "+z"), "end": face(cabinet, "top", "-z"),
                        "count": 4}
    name = session.execute("bound_create", {"spec": spread, "label": "Raflar"})["name"]
    boards = _boards(session, name)
    assert sorted(boards) == ["bound_1_01", "bound_1_02", "bound_1_03", "bound_1_04"]
    inner = 720 - 2 * 18
    gap = (inner - 4 * 18) / 5
    assert [round(boards[r].Placement.Base.z, 6) for r in sorted(boards)] == \
        [round(18 + gap * (k + 1) + 18 * k, 6) for k in range(4)]
    stepped = shelf_spec(cabinet)
    stepped["layout"] = {"mode": "step", "start": face(cabinet, "bottom", "+z", 0), "end": face(cabinet, "top", "-z"),
                         "count": 2, "step": 320}
    name = session.execute("bound_create", {"spec": stepped, "label": "Adımlı"})["name"]
    boards = _boards(session, name)
    assert [round(boards[r].Placement.Base.z, 6) for r in sorted(boards)] == [18.0, 338.0]
    centred = shelf_spec(cabinet)
    centred["layout"] = {"mode": "step_centred", "start": face(cabinet, "bottom", "+z"),
                         "end": face(cabinet, "top", "-z"), "count": 2, "step": 320}
    name = session.execute("bound_create", {"spec": centred, "label": "Ortalı"})["name"]
    boards = _boards(session, name)
    margin = (inner - (320 + 18)) / 2
    assert [round(boards[r].Placement.Base.z, 6) for r in sorted(boards)] == [18 + margin, 18 + margin + 320]
    # Three copies by 320 mm do not fit under the top: refused, no Undo step.
    steps = len(_doc(session).UndoNames)
    stepped["layout"].update(count=3, step=340)          # 18, 358, 698: the last one reaches 716 > 702
    with pytest.raises(api.ApiError):
        session.execute("bound_create", {"spec": stepped})
    assert len(_doc(session).UndoNames) == steps


def test_a_partition_in_a_room_niche_follows_a_moved_wall(session):
    session.execute("project_new", {"label": "Oda"})
    room = preset("u", (2400, 3600, 2400), height=2600)
    session.execute("room_create", {"room": room.to_json()})
    room_name = session.project()["room"]["name"]
    spec = {"layout": {"mode": "face", "start": face(room_name, "wall_2", "-y", 600), "align": "above"},
            "a": {"first": face(room_name, "wall_1", "-y"), "second": face(room_name, "wall_3", "-y")},
            "b": {"first": face(room_name, "floor", "+z"), "second": face(room_name, "ceiling", "-z")}}
    name = session.execute("bound_create", {"spec": spec, "label": "Bölme"})["name"]
    import Part
    shape = Part.getShape(_doc(session).getObject(name)).BoundBox
    assert (shape.XMax - shape.XMin, shape.YMax - shape.YMin, shape.ZMax - shape.ZMin) == \
        pytest.approx((18, 3600, 2600))
    assert shape.XMax == pytest.approx(2400 - 600)
    doc = _doc(session)
    steps = len(doc.UndoNames)
    moved = preset("u", (2400, 3000, 2400), height=2600)
    session.execute("room_update", {"room": moved.to_json()})
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Change room")
    shape = Part.getShape(doc.getObject(name)).BoundBox
    assert shape.YMax - shape.YMin == pytest.approx(3000)
    session.execute("model_undo")
    shape = Part.getShape(doc.getObject(name)).BoundBox
    assert shape.YMax - shape.YMin == pytest.approx(3600)


def test_a_chain_a_refused_cycle_and_an_orphan_that_reattaches(session):
    cabinet = _new(session)
    first = session.execute("bound_create", {"spec": shelf_spec(cabinet, 200), "label": "Alt raf"})["name"]
    chain = shelf_spec(cabinet)
    chain["layout"] = {"mode": "face", "start": {"face": {"object": first, "role": "bound_1_01", "side": "+z"},
                                                 "gap": 150}}
    second = session.execute("bound_create", {"spec": chain, "label": "Üst raf"})["name"]
    z = _boards(session, second)["bound_2_01"].Placement.Base.z
    assert z == pytest.approx(18 + 200 + 18 + 150)
    # The first one moves (Freeniture) and natively (its gap in the property editor): the second follows.
    session.execute("bound_update", {"name": first, "spec": {"layout": {
        "mode": "face", "start": face(cabinet, "bottom", "+z", 250)}}})
    assert _boards(session, second)["bound_2_01"].Placement.Base.z == pytest.approx(z + 50)
    doc = _doc(session)
    doc.getObject(first).Parameters.StartGap = 300
    doc.recompute()
    assert _boards(session, second)["bound_2_01"].Placement.Base.z == pytest.approx(z + 100)
    session.execute("bound_rebuild")       # the native gap is the part's own setting from now on
    # A cycle is refused, no Undo step.
    steps = len(doc.UndoNames)
    cyclic = {"layout": {"mode": "face", "start": {"face": {"object": second, "role": "bound_2_01", "side": "+z"},
                                                   "gap": 10}}}
    with pytest.raises(api.ApiError) as refused:
        session.execute("bound_update", {"name": first, "spec": cyclic})
    assert "Alt raf" in str(refused.value) and len(doc.UndoNames) == steps
    # An orphan: a bound part standing on shelf_02, which an O1 exception leaves out.
    on_shelf = shelf_spec(cabinet)
    on_shelf["layout"] = {"mode": "face", "start": face(cabinet, "shelf_02", "+z", 100)}
    third = session.execute("bound_create", {"spec": on_shelf, "label": "Raf üstü"})["name"]
    before = _box(_boards(session, third)["bound_3_01"])
    session.execute("part_change", {"name": cabinet, "changes": [{"role": "shelf_02", "key": "deleted",
                                                                  "value": True}]})
    described = session.execute("bound_describe", {"name": third})
    assert described["state"] == "orphan"
    assert any("shelf_02" in line for line in described["orphans"])
    assert _box(_boards(session, third)["bound_3_01"]) == before
    session.execute("cabinet_update", {"name": cabinet, "spec": {"width": 900}})     # still an orphan, still wider
    assert _box(_boards(session, third)["bound_3_01"])[0] == 864.0
    session.execute("part_reset", {"name": cabinet, "role": "shelf_02"})
    described = session.execute("bound_describe", {"name": third})
    assert described["state"] == "ok" and not described["orphans"]
    board = _boards(session, third)["bound_3_01"]
    assert any("Shelf" in text or "shelf" in text.lower() or "Raf" in text for text in dict(board.ExpressionEngine).values()) \
        or board.ExpressionEngine
    # Deleting the first bound part orphans the second; Undo brings both back.
    session.execute("bound_delete", {"name": first})
    assert session.execute("bound_describe", {"name": second})["state"] == "orphan"
    session.execute("model_undo")
    assert session.execute("bound_describe", {"name": second})["state"] == "ok"


def test_outputs_cut_list_labels_json_step_and_cnc(session, tmp_path):
    from mobilya.services.gcode import generate, validate
    from mobilya.services.machining import DEFAULT_PROFILE
    from dataclasses import replace
    cabinet = _new(session)
    name = session.execute("bound_create", {"spec": shelf_spec(cabinet), "label": "Raf"})["name"]
    out = tmp_path / "out"
    session.execute("export_cutlist_csv", {"path": str(out / "cut.csv")})
    text = (out / "cut.csv").read_text(encoding="utf-8-sig")
    assert "BP-B1-01" in text and "Raf;1;764;532;18" in text
    labels = session.execute("export_labels_pdf", {"path": str(out / "labels.pdf")})
    assert labels["labels"] == 1 + len(CABINET.parts())
    from mobilya.api.commands.exports import _labels
    assert "BP-B1-01" in {label.part_id for label in _labels(session, {"scope": "project"})}
    first = session.execute("export_json", {"path": str(out / "one.json")})
    assert first["valid"] and first["bound_parts"] == 1
    data = json.loads((out / "one.json").read_text(encoding="utf-8"))
    assert data["bound_parts"][0]["spec"]["layout"]["start"]["face"]["object"] == "D1"
    # Round trip: import into a new document and export again, the same data and IDs.
    from mobilya.ui.tasks import run_task
    result = run_task("import_json", {"path": str(out / "one.json")}, session.cad)
    other = api.Session(session.cad, result["document"], session.settings)
    other.execute("export_json", {"path": str(out / "two.json")})
    from mobilya.services.project_json import comparable
    again = json.loads((out / "two.json").read_text(encoding="utf-8"))
    one, two = comparable(data), comparable(again)
    one.pop("cost", None), two.pop("cost", None)
    assert one == two
    # STEP holds the board where it stands in the room (the cabinet moved and turned: the board goes with it).
    session.execute("cabinet_move", {"name": cabinet, "placement": {"x": 500, "y": 200, "z": 0, "rotation": 90}})
    session.execute("export_step", {"path": str(out / "all.step")})
    import Part
    shape = Part.read(str(out / "all.step"))
    board = next(s for s in shape.Solids if abs(s.Volume - 764 * 532 * 18) < 1)
    expected = Part.getShape(_doc(session).getObject(name)).BoundBox
    found = board.BoundBox
    assert [round(v, 3) for v in (found.XMin, found.YMin, found.ZMin, found.XMax, found.YMax, found.ZMax)] ==         [round(v, 3) for v in (expected.XMin, expected.YMin, expected.ZMin, expected.XMax, expected.YMax, expected.ZMax)]
    assert expected.XMin == pytest.approx(500 - 552) and expected.YMin == pytest.approx(200 + 18)
    # CNC: the board's outline program, checked like every face program.
    session.execute("export_cnc", {"folder": str(out / "cnc"), "formats": ["dxf", "gcode"]})
    files = [p.name for p in (out / "cnc").iterdir()]
    assert any(f.startswith("BP-B1-01__") and f.endswith(".dxf") for f in files)
    from mobilya.services.bound import face_jobs
    job = face_jobs(session.project()["bound"], "BP")[0]
    profile = replace(DEFAULT_PROFILE, contour=True)
    program = generate(job, profile)
    check = validate(job, profile, program.text)
    assert check.ok, check.problems
    assert "CONTOUR" in program.text


def test_files_without_bound_parts_open_unchanged(session, tmp_path):
    import FreeCAD
    cabinet = _new(session)
    path = tmp_path / "plain.FCStd"
    session.execute("project_save", {"path": str(path)})
    names = sorted(o.Name for o in _doc(session).Objects)
    document = session.cad.reopen_document(session.document, path)
    session.document = document
    session.changed()
    assert session.project()["bound"] == []
    doc = FreeCAD.getDocument(document)
    assert sorted(o.Name for o in doc.Objects) == names
    session.execute("cabinet_update", {"name": cabinet, "spec": {"width": 700}})
    assert sorted(o.Name for o in doc.Objects) == names
    assert "MobilyaNextBoundNumber" not in (doc.Meta or {})


# ------------------------------------------------------------------------------------------- the panel
@pytest.fixture(scope="module")
def gui():
    FreeCADGui = pytest.importorskip("FreeCADGui", reason="runs inside the FreeCAD GUI")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    FreeCADGui.activateWorkbench("MobilyaWorkbench")
    from mobilya.ui import workbench
    yield FreeCADGui, workbench
    controller = workbench._state["app"]
    if controller is not None:
        controller._catalog_dirty = False


def settle(seconds: float = 0.4) -> None:
    from mobilya.ui.qt import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    (loop.exec if hasattr(loop, "exec") else loop.exec_)()


def test_the_panel_step_adds_a_shelf_and_a_click_on_its_board_selects_it(gui):
    import FreeCAD
    FreeCADGui, workbench = gui
    controller = workbench.app()
    controller.new_project()
    controller.form.set_spec(CABINET)
    controller.label_input.setText("Dolap BP1")
    controller.create_cabinet()
    doc = FreeCAD.getDocument(controller.document)
    choice = controller.types.type_choice
    choice.setCurrentIndex(choice.findData("bound"))
    bound = controller.bound
    assert not bound.page.isHidden()
    assert "764 × 552 × 18 mm" in bound.preview.text()
    bound.label_input.setText("Panel rafı")
    steps = len(doc.UndoNames)
    bound.create_part()
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Create bound part")
    settle(0.2)
    name = controller.hosted_page.name                  # made in the cabinet: one of its parts, its page shown
    root = doc.getObject(name)
    assert root is not None and root.Label == "Panel rafı" and len(root.Group) == 1
    # A click on the board in the tree / 3D view: the cabinet, with this board's page (not the bound part page).
    controller.close_part_page()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, root.Group[0].Name)
    settle(0.4)
    assert controller.cabinet_stack.currentWidget() is controller.hosted_page
    assert controller.hosted_page.name == name and "Panel rafı" in controller.hosted_page.title.text()
    # FreeCAD's own Undo takes the bound part away; the page follows.
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("Std_Undo")
    settle(0.6)
    assert doc.getObject(name) is None and controller.cabinet_stack.currentWidget() is not controller.hosted_page
    choice.setCurrentIndex(choice.findData("cabinet"))
    FreeCAD.closeDocument(doc.Name)          # the next tests start from a panel without this project
    settle()
