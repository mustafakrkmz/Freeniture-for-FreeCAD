"""The render without Blender: the looks a material gets, the camera that frames the furniture, the light presets'
stages, the scene file, the service with a stand-in Blender, the commands and the Render tab."""
import json
import math
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya import api
from mobilya.domain import render as model
from mobilya.services import render as service
from mobilya.settings import Settings
from tests.api_fakes import ApiCad


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.ui.app import MobilyaApp
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.panel.resize(420, 900)
    w.new_project()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _board(name, x0, x1, y0, y1, z0, z1, kind="board", material="Suntalam", owner="C1", banded=(True, False)):
    vertices, triangles = model._box_mesh(x0, x1, y0, y1, z0, z1)
    return model.Part(name, kind, material, vertices, triangles,
                      {"t": (1, 0, 0), "l": (0, 0, 1), "w": (0, 1, 0)}, "l", banded, owner)


def _cabinet(z0=0.0, owner="C1"):
    return [_board(f"{owner}_side", 0, 18, 0, 560, z0, z0 + 720, owner=owner),
            _board(f"{owner}_door", 0, 600, -20, -2, z0, z0 + 720, "front", "MDF Lake", owner, (True, True))]


def test_a_material_gets_its_look_from_its_name_or_the_users_choice():
    assert model.guess_look("Suntalam Ceviz") == "walnut"
    assert model.guess_look("Kastamonu Glossmax") == "white_gloss"
    assert model.guess_look("Suntalam") == "white"
    assert model.guess_look("Meşe", "solid") == "oak" and model.guess_look("", "handle") == "steel"
    assert model.guess_look("Siyah Granit Tezgah", "worktop") == "stone_dark"
    assert model.look_of("Suntalam", "board", {"Suntalam": "anthracite"}) == "anthracite"


def test_the_camera_frames_the_whole_furniture_and_two_point_stays_level():
    box = (0.0, 1600.0, 0.0, 600.0, 0.0, 2200.0)
    for preset in ("front", "three_quarter", "three_quarter_right", "top", "two_point"):
        shot = model.camera(preset, box)
        location, target = shot["location"], shot["target"]
        forward = model._unit([t - l for t, l in zip(target, location)])
        right = model._unit(model._cross(forward, (0, 0, 1)))
        up = model._cross(right, forward)
        half = math.tan(math.radians(shot["angle"]) / 2)
        for corner in [(x, y, z) for x in box[:2] for y in box[2:4] for z in box[4:]]:
            v = [c - l for c, l in zip(corner, location)]
            depth = model._dot(v, forward)
            x = model._dot(v, right) / depth / (2 * half) - shot["shift_x"]
            y = model._dot(v, up) / depth / (2 * half) - shot["shift_y"]
            assert abs(x) <= 0.5 and abs(y) <= 0.5 * model.ASPECT + 1e-6, (preset, corner)
    level = model.camera("two_point", box)
    assert level["location"][2] == level["target"][2]            # the uprights stay vertical


def test_the_light_presets_build_their_stage():
    parts = _cabinet() + _cabinet(1500.0, "W1")
    box = model.bounds(parts)
    studio = model.stage("studio", box, parts)
    assert [e["name"] for e in studio["extra"]] == ["backdrop"] and studio["world"]["type"] == "hdri"
    day = model.stage("daylight", box, parts)
    assert {e["name"] for e in day["extra"]} == {"floor", "wall_behind"} and day["world"]["type"] == "sky"
    evening = model.stage("evening", box, parts)
    assert [e["name"] for e in evening["extra"] if e["look"] == "led"] == ["led_W1"]      # under the wall unit


def test_the_scene_file_carries_looks_edges_shots_and_cuts_away_walls():
    wall = model.Part("wall_1", "wall", "", *model._box_mesh(-3000, 3000, -900, -800, 0, 2600))       # in front
    parts = _cabinet() + [wall]
    data = model.scene(parts, model.Options("daylight", "batch", "draft"), ["a.png", "b.png", "c.png"], "t", "h")
    items = {i["name"]: i for i in data["items"]}
    assert "wall_1" not in items                                   # between the cameras and the furniture
    assert items["C1_side"]["edges"] == {"l": "white", "w": model.CORE}        # the unbanded edge: the core
    assert items["C1_door"]["look"] == "white_gloss" and items["C1_door"]["bevel"] == model.BEVEL
    assert len(data["shots"]) == 3 and data["samples"] == 16 and data["width"] == 960
    assert {"white", "white_gloss", model.CORE, "floor"} <= set(data["looks"])


def test_the_service_writes_the_scene_and_reads_blenders_progress(tmp_path, monkeypatch):
    blender = tmp_path / "blender.exe"
    blender.write_text("", encoding="utf-8")
    monkeypatch.setattr(service, "version", lambda path: (5, 2))
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Salon", "code": "S1"})
    session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1"})
    session.prefs.set("render_blender", str(blender))
    job = service.prepare(session.require_cad(), session.document, session.project(),
                          model.Options(camera="batch", quality="draft"), session.prefs, session.settings.output_dir,
                          "Salon")
    data = json.loads(job.scene.read_text(encoding="utf-8"))
    assert job.command[0] == str(blender) and len(job.outputs) == 3 and len(data["shots"]) == 3
    assert job.outputs[0].parent == tmp_path / "out" / "Render" / "Salon"
    assert service.progress("FRN SHOT 2/3", job)[0] == pytest.approx(0.05 + 0.95 / 3)
    assert service.progress("FRN SAMPLE 8/16", job)[0] == pytest.approx(0.05 + 0.95 * 1.5 / 3)
    assert service.progress("Fra:1 Mem:12M", job) == (None, "")
    session.prefs.set("render_blender", str(tmp_path / "none.exe"))
    with pytest.raises(Exception, match="blender.org"):
        service.prepare(session.require_cad(), session.document, session.project(), model.Options(), session.prefs,
                        session.settings.output_dir, "Salon")


def test_the_commands_and_the_render_tab(window, monkeypatch):
    monkeypatch.setattr(service, "find_blender", lambda chosen="": "")
    session = api.Session(ApiCad(), None, Settings(window.settings.output_dir, window.settings.data_dir))
    options = session.execute("render_options", {})
    assert options["blender_problem"] and "studio" in options["lights"] and "walnut" in options["looks"]
    assert window.tabs.indexOf(window.render.tab) == window.tabs.count() - 1     # November 2026: the last tab
    window.render.start()                                          # no Blender: said, nothing started
    assert "blender.org" in window.render.status.text() and not window.render.running()


def test_the_quote_takes_the_projects_last_render(qt_app, tmp_path):
    from mobilya.ui.qt import QImage, Qt
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Salon", "code": "S1"})
    session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1"})
    folder = service.output_folder(session.settings.output_dir, "Salon")
    folder.mkdir(parents=True)
    picture = QImage(320, 200, QImage.Format.Format_RGB32)
    picture.fill(Qt.GlobalColor.darkGray)
    picture.save(str(folder / "20261102-120000_front.png"))
    assert service.last_render(session.settings.output_dir, "Salon").name == "20261102-120000_front.png"
    with_picture = session.execute("export_quote_pdf", {"path": str(tmp_path / "a.pdf"), "customer": "Ali"})
    without = session.execute("export_quote_pdf", {"path": str(tmp_path / "b.pdf"), "customer": "Ali",
                                                   "render": False})
    assert (tmp_path / "a.pdf").stat().st_size > (tmp_path / "b.pdf").stat().st_size + 1000
    assert with_picture and without
