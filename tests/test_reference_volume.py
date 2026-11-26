"""Reference volumes (dummy blocks) without FreeCAD: outer and inner use, the bound parts and relations of a volume,
the use kept by templates and the project data, a volume that cannot be read safely, and the menu of the bound part
page."""
from pathlib import Path

import pytest

from mobilya import api
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.templates import TemplateBox
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

SIZE = {"width": 800, "height": 720, "depth": 560}


def F(obj, role, side, gap=0.0):
    return {"face": {"object": obj, "role": role, "side": side}, "gap": gap}


@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Hacim", "code": "RH"})
    return session


def _design(session, mode="outer"):
    box = session.execute("face_box_create", {"size": SIZE, "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0},
                                              "mode": mode})["name"]
    B = lambda side: F(box, "inside", side)
    left = session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": B("-x")}, "a": {"first": B("-z"), "second": B("+z")},
        "b": {"first": B("-y"), "second": B("+y")}, "thickness": 18}, "label": "Sol"})
    right = session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": B("+x")}, "a": {"first": B("-z"), "second": B("+z")},
        "b": {"first": B("-y"), "second": B("+y")}, "thickness": 18}, "label": "Sağ"})
    inner = mode == "outer"
    top = session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": B("+z")},
        "a": {"first": F(left["name"], f"{left['role']}_01", "+x" if inner else "-x"),
              "second": F(right["name"], f"{right['role']}_01", "-x" if inner else "+x")},
        "b": {"first": B("-y"), "second": B("+y")}, "thickness": 18}, "label": "Üst"})
    return box, left["name"], right["name"], top["name"]


def _board(session, name):
    copy = next(m for m in session.project()["bound"] if m["name"] == name)["copies"][0]
    return copy["size_mm"], copy["position_mm"]


@pytest.mark.parametrize("mode, top", [("outer", ([764, 560, 18], [18, 0, 702])),
                                       ("inner", ([836, 560, 18], [-18, 0, 720]))])
def test_outer_and_inner_use_and_the_parts_following_a_wider_volume(session, mode, top):
    box, left, right, top_name = _design(session, mode)
    assert _board(session, top_name) == top
    session.execute("face_box_update", {"name": box, "size": {**SIZE, "width": 1000}})
    assert _board(session, top_name)[0][0] == top[0][0] + 200
    parts = session.execute("face_box_parts", {"name": box})
    assert [p["name"] for p in parts["parts"]] == [left, right, top_name] and parts["mode"] == mode
    direct = {(r["part"], r["direct"]) for r in parts["relations"]}
    assert (top_name, False) in direct and (left, True) in direct      # the top follows the volume through the sides
    assert all(r["found"] for r in parts["relations"])


def test_the_mode_travels_in_templates_and_the_project_data(session, tmp_path):
    assert TemplateBox(800, 720, 560).to_json() == {"width": 800.0, "height": 720.0, "depth": 560.0}   # older files
    assert TemplateBox.from_json({**TemplateBox(800, 720, 560, mode="inner").to_json()}).mode == "inner"
    with pytest.raises(ValueError):
        TemplateBox(800, 720, 560, mode="sideways")
    box, *_ = _design(session, "inner")
    data = session.execute("export_json", {"path": str(tmp_path / "p.json")})
    import json
    exported = json.loads(Path(data["path"]).read_text(encoding="utf-8"))
    assert exported["face_boxes"][0]["mode"] == "inner"
    saved = session.execute("own_template_save", {"name": "Boşluk", "objects": [box]})
    assert saved["template"]["box"]["mode"] == "inner"


def test_a_volume_that_cannot_be_read_safely_gives_no_faces():
    model = {"name": "FaceBox", "label": "Hacim", "size": [800, 720, 560],
             "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}}
    assert ("FaceBox", "inside") in scene_of({"face_boxes": [model]}).boxes
    assert ("FaceBox", "inside") not in scene_of({"face_boxes": [{**model, "problem": "tilted"}]}).boxes
    assert scene_of({"face_boxes": [{**model, "mode": "inner"}]}).boxes[("FaceBox", "inside")].kind == "solid"
    assert scene_of({"face_boxes": [model]}).boxes[("FaceBox", "inside")].kind == "cavity"


def test_refusals_and_adopting_a_box(session):
    with pytest.raises(Exception):
        session.execute("face_box_create", {"size": {**SIZE, "width": 0}})
    with pytest.raises(Exception):
        session.execute("face_box_create", {"size": SIZE, "mode": "sideways"})
    session.cad.user_boxes = {"Box": (500, 300, 400)}
    session.execute("face_box_adopt", {"object": "Box", "mode": "inner"})
    adopted = next(b for b in session.project()["face_boxes"] if b["name"] == "Box")
    assert adopted["mode"] == "inner" and session.cad.transactions[-1] == "Use as reference volume"
    with pytest.raises(Exception):
        session.execute("face_box_adopt", {"object": "Cylinder"})


def test_the_menu_of_the_bound_part_page(tmp_path):
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.app import MobilyaApp
    from mobilya.ui.reference_volume import VolumeDialog
    window = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    try:
        volumes = window.reference_volumes
        assert volumes.menu_button is None                         # in "Template ▾": the page keeps its width
        assert set(volumes.actions) == {"create", "adopt", "add", "toggle", "edit", "select", "inspect"}
        assert not window.own_templates.box_action.isVisible()
        sent = []
        window._dispatch = lambda kind, payload: sent.append((kind, payload)) or True
        dialog = VolumeDialog(window)
        dialog.size["width"].setValue(1200)
        dialog.mode.setCurrentIndex(dialog.mode.findData("inner"))
        assert dialog.apply()
        kind, payload = sent[-1]
        assert kind == "face_box_create" and payload["args"]["size"]["width"] == 1200
        assert payload["args"]["mode"] == "inner"
        window.document = "Doc"
        window.view_hooks["selection"] = lambda document: ["Box"]
        assert volumes.adopt()
        assert sent[-1] == ("face_box_adopt", {**window._context(), "args": {"object": "Box", "mode": "outer"}})
        window.project = {"face_boxes": [{"name": "FaceBox", "label": "H", "size": [800, 720, 560],
                                          "placement": {}, "mode": "outer", "visible": True}], "bound": []}
        assert volumes.run("toggle")
        assert sent[-1][1]["args"] == {"name": "FaceBox", "visible": False}
    finally:
        window.panel.close()
        window.outputs.close()
