"""Real FreeCAD acceptance for stage BP5 (the workshop's own templates of bound parts): a cabinet with three shelves
spread as bound parts and a bound partition, with their joints, saved as a template and made again at another width
and height — the bound parts follow by their faces (also natively), every drilled board one valid solid, one Undo step
that Undo reverts and Redo restores, save/reopen, STEP, and the cut list, drilling and CNC outputs the same as a
hand-built copy; the template file round-trips identically; a refused save leaves nothing. A box-of-faces template
made at three sizes, its project data imported again; a room niche kept as a box of faces; the panel's dialogs."""
from dataclasses import asdict
import json

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from mobilya.settings import Settings

pytestmark = pytest.mark.integration

CABINET = Cabinet(width=1000, height=2000, depth=600, plinth_height=0, door_count=0, shelf_count=0, model_holes=True)


def F(obj: str, role: str, side: str) -> dict:
    return {"object": obj, "role": role, "side": side}


def partition_spec(cabinet: str) -> dict:
    return {"layout": {"mode": "spread", "start": {"face": F(cabinet, "left", "+x")},
                       "end": {"face": F(cabinet, "right", "-x")}, "count": 1},
            "a": {"first": {"face": F(cabinet, "bottom", "+z")}, "second": {"face": F(cabinet, "top", "-z")}},
            "b": {"first": {"face": F(cabinet, "left", "-y")}, "second": {"face": F(cabinet, "back", "-y")}},
            "joints": {"set": "standard"}}


def shelves_spec(cabinet: str, partition: str, number: int, count: int = 3) -> dict:
    return {"layout": {"mode": "spread", "start": {"face": F(cabinet, "bottom", "+z")},
                       "end": {"face": F(cabinet, "top", "-z")}, "count": count},
            "a": {"first": {"face": F(cabinet, "left", "+x")},
                  "second": {"face": F(partition, f"bound_{number}_01", "-x")}},
            "b": {"first": {"face": F(cabinet, "left", "-y"), "gap": 20}, "second": {"face": F(cabinet, "back", "-y")}},
            "joints": {"set": "standard"}}


@pytest.fixture
def session(cad, tmp_path):
    return api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))


def _doc(session):
    import FreeCAD
    return FreeCAD.getDocument(session.document)


def _design(session, cabinet: Cabinet = CABINET, count: int = 3, label: str = "Atölye") -> dict:
    session.execute("project_new", {"label": label, "code": "AT"})
    name = session.execute("cabinet_create", {"spec": asdict(cabinet), "label": "Dolap 1",
                                              "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})["name"]
    made = session.execute("bound_create", {"spec": partition_spec(name), "label": "Bölme"})
    number = int(made["role"].split("_")[1])
    shelves = session.execute("bound_create", {"spec": shelves_spec(name, made["name"], number, count),
                                               "label": "Raf"})
    return {"cabinet": name, "partition": made["name"], "shelves": shelves["name"]}


def _shown(session, name: str) -> dict:
    """Copy role -> the shown object of a bound part's copy (its drilled cut when it has holes)."""
    from mobilya.cad import bound, bound_joints
    root = _doc(session).getObject(name)
    return {role: bound_joints.shown(root, role, obj) for role, obj in sorted(bound.boards(root).items())}


def _valid(obj) -> None:
    shape = obj.Shape
    assert not shape.isNull() and shape.isValid() and len(shape.Solids) == 1, obj.Label


def _rows(session, cabinet: str) -> list:
    """The cut list rows of one cabinet and its bound parts, IDs left out: (name, sizes, material, bands, grain,
    holes)."""
    from mobilya.services.project import analyze
    project = session.project()
    analysis = analyze(project["cabinets"], session.catalog, project.get("worktops"), session.code(),
                       [m for m in project.get("bound", []) if "error" not in m])
    import re
    plain = lambda name: re.sub(r"\d{3}(?= \(|$)", "", name)       # noqa: E731 - FreeCAD's "Raf001" for a second "Raf"
    return sorted((plain(r.part_name), round(r.length, 3), round(r.width, 3), r.thickness, r.material, r.band_length,
                   r.band_width, r.grain, r.holes) for r in analysis.rows if r.cabinet == cabinet)


def _holes(text: str) -> dict:
    """A cabinet's holes and grooves from bound parts, without the joint ids (they name the parts)."""
    return {key: sorted(json.dumps({k: v for k, v in item.items() if k != "joint"}, sort_keys=True) for item in items)
            for key, items in json.loads(text).items()}


def _joint_faces(session, name: str) -> list:
    part = session.execute("bound_joints", {"name": name})
    return sorted((f["copy"].rsplit("_", 1)[1], f["face"], f["rule"], f["state"], f["holes"])
                  for f in part["every_copy"])


def test_a_cabinet_template_made_at_another_size_follows_and_matches_a_hand_built_copy(session, tmp_path):
    import FreeCAD
    names = _design(session)
    doc = _doc(session)
    data = tmp_path / "data"
    # A refused save (a face outside the template) leaves nothing: no file, no Undo step.
    steps = len(doc.UndoNames)
    with pytest.raises(api.ApiError) as refused:
        session.execute("own_template_save", {"name": "Raflar", "objects": [names["shelves"]]})
    assert "Dolap 1" in str(refused.value)
    assert not (data / "own_templates.json").exists() and len(doc.UndoNames) == steps
    # Saved: the template rebuilt identically in plain Python first (every board and joint compared).
    saved = session.execute("own_template_save", {"name": "Bölmeli dolap", "objects": [names["cabinet"]],
                                                  "category": "wardrobe",
                                                  "parameters": [{"key": "p2_count", "label": "Raf sayısı",
                                                                  "max": 8}]})
    assert saved["result"] == "added" and len(doc.UndoNames) == steps
    library = (data / "own_templates.json").read_bytes()
    # The template file round-trips identically (export, import elsewhere, export again).
    first = tmp_path / "out" / "paylas.json"
    session.execute("own_template_export", {"path": str(first)})
    other = api.Session(session.cad, None, Settings(tmp_path / "out2", tmp_path / "data2"))
    assert other.execute("own_template_import", {"path": str(first)})["added"] == ["bolmeli_dolap"]
    second = tmp_path / "out" / "geri.json"
    other.execute("own_template_export", {"path": str(second)})
    assert second.read_bytes() == first.read_bytes()
    # Made again 1400 wide and 2200 high with four shelves: one Undo step.
    result = session.execute("own_template_create", {"key": "bolmeli_dolap",
                                                     "values": {"width": 1400, "height": 2200, "p2_count": 4}})
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Create from own template")
    cabinet = result["cabinets"][0]
    partition, shelves = result["bound"]
    assert doc.getObject(cabinet).Parameters.Width.Value == 1400
    assert doc.getObject(cabinet).Placement.Base.x == 1000                  # next to the first cabinet
    describe = {m["name"]: m for m in session.execute("bound_describe")["bound_parts"]}
    assert describe[partition]["state"] == "ok" and describe[shelves]["state"] == "ok"
    assert not describe[partition]["stale"] and not describe[shelves]["stale"]
    board = _doc(session).getObject(partition).Group[0]
    assert [board.Length.Value, board.Width.Value, board.Height.Value] == [18, 592, 2164]
    assert board.Placement.Base.x == 691                                    # in the middle of 1400
    copies = _shown(session, shelves)
    assert len(copies) == 4
    for shown in list(copies.values()) + list(_shown(session, partition).values()):
        _valid(shown)
    from mobilya.cad import holes
    for role, cut in holes.drilled(doc.getObject(cabinet)).items():
        _valid(cut)
    assert json.loads(doc.getObject(cabinet).JointHoles)["holes"]            # the bolts and pins in the cabinet
    status = holes.status(doc.getObject(cabinet), Cabinet(**next(c for c in session.cabinets()
                                                                  if c["name"] == cabinet)["parameters"]))
    assert status["modelled"] and not status["stale"]
    # Natively: the new cabinet made wider in the property editor; the partition stays in the middle.
    doc.getObject(cabinet).Parameters.Width = 1600
    doc.recompute()
    assert board.Placement.Base.x == 791
    doc.getObject(cabinet).Parameters.Width = 1400
    doc.recompute()
    session.changed()
    # The outputs are those of the same design built by hand at that size.
    hand = api.Session(session.cad, None, Settings(tmp_path / "out3", tmp_path / "data3"))
    hand_names = _design(hand, Cabinet(**{**asdict(CABINET), "width": 1400, "height": 2200}), 4, "Elle")
    template_doc = _doc(session)
    hand_doc = _doc(hand)
    assert template_doc.Name != hand_doc.Name
    mine = _rows(session, "Bölmeli dolap 1")
    theirs = _rows(hand, "Dolap 1")
    assert len(theirs) == len(CABINET.parts()) + 1 + 4 and mine == theirs     # sizes, bands, grain, holes alike
    assert _holes(hand_doc.getObject(hand_names["cabinet"]).JointHoles) == \
        _holes(template_doc.getObject(cabinet).JointHoles)                  # the same holes in the cabinet
    for mine_name, hand_name in ((partition, hand_names["partition"]), (shelves, hand_names["shelves"])):
        assert _joint_faces(session, mine_name) == _joint_faces(hand, hand_name)
    out = tmp_path / "out"
    session.execute("export_drilling_pdf", {"path": str(out / "drilling.pdf")})
    assert (out / "drilling.pdf").stat().st_size > 10000
    session.execute("export_hole_csv", {"path": str(out / "holes.csv")})
    hand.execute("export_hole_csv", {"path": str(tmp_path / "out3" / "holes.csv")})
    template_holes = [line for line in (out / "holes.csv").read_text(encoding="utf-8-sig").splitlines()
                      if "AT-D2" in line or "AT-B3" in line or "AT-B4" in line]
    hand_holes = (tmp_path / "out3" / "holes.csv").read_text(encoding="utf-8-sig").splitlines()[1:]
    assert len(template_holes) == len(hand_holes) > 50
    session.execute("export_cnc", {"folder": str(out / "cnc"), "formats": ["dxf", "gcode", "edge", "sheet"]})
    readme = (out / "cnc" / "README.txt").read_text(encoding="utf-8")
    assert "failed its" not in readme and "not written" not in readme, readme[-2000:]
    assert any(p.name.startswith("AT-B4-04__") for p in (out / "cnc").rglob("*"))
    # Undo takes the cabinet, its bound parts and their holes away in one step; Redo brings them back.
    FreeCAD.closeDocument(hand_doc.Name)
    session.execute("model_undo")
    assert doc.getObject(cabinet) is None and doc.getObject(partition) is None and doc.getObject(shelves) is None
    assert {m["name"] for m in session.execute("bound_describe")["bound_parts"]} == {names["partition"],
                                                                                    names["shelves"]}
    session.execute("model_redo")
    assert doc.getObject(shelves) is not None and len(_shown(session, shelves)) == 4
    # Save and reopen: the parts, their expressions and their state stay.
    path = tmp_path / "template.FCStd"
    session.execute("project_save", {"path": str(path)})
    document = session.cad.reopen_document(session.document, path)
    session.document = document
    session.changed()
    described = {m["name"]: m for m in session.execute("bound_describe")["bound_parts"]}
    assert all(described[n]["state"] == "ok" and not described[n]["stale"] for n in (partition, shelves))
    for shown in _shown(session, shelves).values():
        _valid(shown)
    # STEP holds every board of both cabinets and their bound parts.
    import Part
    target = tmp_path / "template.step"
    session.execute("export_step", {"path": str(target)})
    solids = Part.read(str(target)).Solids
    assert len(solids) == 2 * len(CABINET.parts()) + 2 + 3 + 4
    assert (data / "own_templates.json").read_bytes() == library          # making it never touched the library


def test_a_box_of_faces_template_made_at_three_sizes_and_its_project_data(session, tmp_path):
    import FreeCAD
    session.execute("project_new", {"label": "Kutu", "code": "KT"})
    box = session.execute("face_box_create", {"size": {"width": 900, "height": 2000, "depth": 550}})["name"]
    doc = _doc(session)
    sides = []
    for side in ("-x", "+x"):
        sides.append(session.execute("bound_create", {"spec": {
            "layout": {"mode": "face", "start": {"face": F(box, "inside", side)}},
            "a": {"first": {"face": F(box, "inside", "-z")}, "second": {"face": F(box, "inside", "+z")}},
            "b": {"first": {"face": F(box, "inside", "-y")}, "second": {"face": F(box, "inside", "+y")}},
            "joints": {"set": "standard"}}, "label": "Yan"}))
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "spread", "start": {"face": F(box, "inside", "-z")}, "end": {"face": F(box, "inside", "+z")},
                   "count": 4},
        "a": {"first": {"face": F(sides[0]["name"], "bound_1_01", "+x")},
              "second": {"face": F(sides[1]["name"], "bound_2_01", "-x")}},
        "b": {"first": {"face": F(box, "inside", "-y")}, "second": {"face": F(box, "inside", "+y")}},
        "joints": {"set": "standard"}}, "label": "Raf"})
    assert doc.getObject(box).isDerivedFrom("Part::Box") and doc.getObject(box).FurnitureKind == "face_box"
    saved = session.execute("own_template_save", {"name": "Kutu dolap", "objects": [box],
                                                  "parameters": [{"key": "p3_count"}]})
    assert saved["template"]["host"] == "box"
    made = []
    for width in (600, 900, 1500):
        steps = len(doc.UndoNames)
        result = session.execute("own_template_create", {"key": "kutu_dolap",
                                                         "values": {"width": width, "height": 2100, "p3_count": 3}})
        assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Create from own template")
        made.append(result)
        new_box = doc.getObject(result["box"])
        assert [new_box.Length.Value, new_box.Height.Value, new_box.Width.Value] == [width, 2100, 550]
        shelves = _shown(session, result["bound"][2])
        assert len(shelves) == 3
        for shown in shelves.values():
            _valid(shown)
            assert shown.Shape.BoundBox.XLength == pytest.approx(width - 36)
        for name in result["bound"][:2]:
            for shown in _shown(session, name).values():
                _valid(shown)
                assert shown.Shape.BoundBox.ZLength == pytest.approx(2100)
    pins = [f for f in session.execute("bound_joints", {"name": made[0]["bound"][2]})["faces"] if f["state"] == "made"]
    assert {f["rule"] for f in pins} == {"shelf_pins"} and all(f["holes"] for f in pins)
    # Natively: the last box made deeper in the property editor; its boards follow at the recompute.
    last = doc.getObject(made[-1]["box"])
    last.Width = 600
    doc.recompute()
    side = doc.getObject(made[-1]["bound"][0]).Group[0]
    assert side.Width.Value == 600 or side.Length.Value == 600 or side.Height.Value == 600
    last.Width = 550
    doc.recompute()
    session.changed()
    # Undo the last one: its box and its parts go together.
    session.execute("model_undo")
    assert doc.getObject(made[-1]["box"]) is None and doc.getObject(made[-1]["bound"][2]) is None
    session.execute("model_redo")
    # The project data carry the boxes; an import builds them again with their bound parts.
    out = tmp_path / "out"
    session.execute("export_json", {"path": str(out / "kutu.json")})
    data = json.loads((out / "kutu.json").read_text(encoding="utf-8"))
    from mobilya.services.project_json import validation_errors
    assert not validation_errors(data) and len(data["face_boxes"]) == 4
    from mobilya.ui.tasks import run_task
    imported = run_task("import_json", {"path": str(out / "kutu.json")}, session.cad)
    try:
        project = imported["project"]
        assert len(project["face_boxes"]) == 4 and all(m["state"] == "ok" for m in project["bound"])
        assert len(project["bound"]) == len(data["bound_parts"])
    finally:
        FreeCAD.closeDocument(imported["document"])
    # Save and reopen.
    path = tmp_path / "kutu.FCStd"
    session.execute("project_save", {"path": str(path)})
    session.document = session.cad.reopen_document(session.document, path)
    session.changed()
    assert all(m["state"] == "ok" and not m["stale"] for m in session.execute("bound_describe")["bound_parts"])


def test_a_room_niche_is_kept_as_a_box_of_faces_and_made_again(session):
    session.execute("project_new", {"label": "Niş"})
    session.execute("room_create", {"shape": "u", "wall_lengths": [2400, 3600, 2400]})
    room = session.project()["room"]["name"]
    doc = _doc(session)
    face = lambda role, side, gap=0: {"face": F(room, role, side), "gap": gap}       # noqa: E731
    session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": face("wall_2", "-y", 600)},
        "a": {"first": face("wall_1", "-y"), "second": face("wall_3", "-y")},
        "b": {"first": face("floor", "+z"), "second": face("ceiling", "-z")}}, "label": "Niş bölmesi"})
    with pytest.raises(api.ApiError):
        session.execute("own_template_save", {"name": "Niş bölmesi"})
    saved = session.execute("own_template_save", {"name": "Niş bölmesi", "outside": "box"})
    template = saved["template"]
    assert template["host"] == "box" and template["box"]["depth"] == 618
    steps = len(doc.UndoNames)
    result = session.execute("own_template_create", {"key": "nis_bolmesi", "values": {"width": 3000},
                                                     "placement": {"x": 6000, "y": 0, "z": 0, "rotation": 0}})
    assert len(doc.UndoNames) == steps + 1
    board = _shown(session, result["bound"][0])
    shown = next(iter(board.values()))
    _valid(shown)
    assert sorted(round(v) for v in (shown.Shape.BoundBox.XLength, shown.Shape.BoundBox.YLength,
                                     shown.Shape.BoundBox.ZLength)) == [18, 2600, 3000]
    part = session.execute("bound_describe", {"name": result["bound"][0]})
    assert part["state"] == "ok" and template["box"]["width"] == 3600 and template["box"]["height"] == 2600


# ---------------------------------------------------------------------------------------------- the panel
@pytest.fixture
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


def test_the_panel_saves_and_makes_a_template_in_one_step(gui):
    import FreeCAD
    FreeCADGui, workbench = gui
    controller = workbench.app()
    shown = []
    controller.own_templates._show = lambda dialog: shown.append(dialog) or setattr(controller.own_templates,
                                                                                     "dialog", dialog)
    controller.new_project()
    controller.form.set_spec(Cabinet(**{**asdict(CABINET), "model_holes": False}))
    controller.label_input.setText("Dolap BP5")
    controller.create_cabinet()
    doc = FreeCAD.getDocument(controller.document)
    session = api.Session(controller.cad, controller.document, controller.settings, controller.catalog)
    made = session.execute("bound_create", {"spec": partition_spec("Cabinet"), "label": "Bölme"})
    session.execute("bound_create", {"spec": shelves_spec("Cabinet", made["name"], int(made["role"].split("_")[1])),
                                     "label": "Raf"})
    controller.refresh()
    name = f"Panel şablonu {doc.Name}"
    controller.own_templates.open_save()
    dialog = controller.own_templates.dialog
    dialog.name_input.setText(name)
    dialog.rows["p2_count"]["check"].setChecked(True)
    assert dialog.check_label.text().startswith("✓"), dialog.check_label.text()
    assert dialog.save()
    key = dialog.saved_key
    selector = controller.preset_selector
    assert selector.findData(f"own:{key}") >= 0
    selector.setCurrentIndex(selector.findData(f"own:{key}"))
    controller.apply_preset()
    use = controller.own_templates.dialog
    assert use.template.key == key
    use.fields["width"].setValue(1200)
    use.fields["p2_count"].setValue(5)
    use.refresh()
    steps = len(doc.UndoNames)
    assert use.create(), use.preview.text()
    assert len(doc.UndoNames) == steps + 1 and doc.UndoNames[0] == tr("Create from own template")
    cabinet = controller.selected
    assert doc.getObject(cabinet).Parameters.Width.Value == 1200
    shelves = [m for m in controller.project["bound"] if m["label"].startswith("Raf")]
    assert sorted(len(m["copies"]) for m in shelves) == [3, 5]
    # FreeCAD's own Undo takes the whole template away.
    FreeCADGui.runCommand("Std_Undo")
    settle(0.6)
    assert doc.getObject(cabinet) is None
    controller.own_templates.open_manage()
    manage = controller.own_templates.dialog
    manage.fill(key)
    manage.delete(confirm=False)
    FreeCAD.closeDocument(doc.Name)
    settle()
