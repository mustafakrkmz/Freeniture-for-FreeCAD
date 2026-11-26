"""Real FreeCAD, the render: a base unit and a canvas read from the document as the render's parts (fronts, handles,
boards with their grain and bands), then rendered by Blender — a draft in the studio and three views at once in the
evening — when a Blender is found on this computer."""
import pytest

from mobilya import api
from mobilya.services import render as service
from mobilya.settings import Settings

pytestmark = pytest.mark.integration


@pytest.fixture
def session(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Render", "code": "RN"})
    session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1",
                                       "spec": {"front_material": "MDF Lake", "material": "Suntalam Ceviz"}})
    session.execute("canvas_create", {"size": {"width": 900, "height": 600, "depth": 400}, "panels": ["left", "right",
                                      "bottom", "top"], "placement": {"x": 1200, "y": 0, "z": 0, "rotation": 0}})
    return session


def test_the_scene_is_read_from_the_document(session):
    parts, view = service.parts(session.require_cad(), session.document, session.project())
    kinds = {p.kind for p in parts}
    assert {"board", "front", "handle"} <= kinds
    fronts = [p for p in parts if p.kind == "front"]
    assert fronts and all(p.axes and p.material == "MDF Lake" for p in fronts)
    carcass = [p for p in parts if p.kind == "board" and p.material == "Suntalam Ceviz"]
    assert carcass and any(p.banded[0] for p in carcass)                  # the front edges are banded
    canvas = [p for p in parts if p.owner and p.owner.startswith("Canvas") or p.vertices and p.box()[0] >= 1199]
    assert canvas                                                          # the canvas's boards too
    assert view is None or "direction" in view


@pytest.mark.skipif(not service.find_blender(), reason="no Blender on this computer")
def test_a_draft_and_three_views_are_rendered(session):
    result = session.execute("render_image", {"light": "studio", "camera": "three_quarter", "quality": "draft"})
    image = result["images"][0]
    assert image.endswith(".png") and service.last_render(session.settings.output_dir, "Render").name in image
    batch = session.execute("render_image", {"light": "evening", "camera": "batch", "quality": "draft"})
    assert len(batch["images"]) == 3


def test_the_3d_views_camera_is_read_as_it_looks(session):
    import FreeCAD
    FreeCADGui = pytest.importorskip("FreeCADGui")
    if not FreeCAD.GuiUp or FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    from mobilya.cad.render import view_camera
    from mobilya.domain import render as model
    doc = FreeCAD.getDocument(session.document)
    views = FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")
    if not views:
        pytest.skip("no 3D view")
    view = views[0]
    view.viewIsometric()
    view.setCameraType("Perspective")
    view.fitAll()
    found = view_camera(doc)
    assert found["perspective"] and 5 < found["angle"] < 120
    assert found["direction"][2] < -0.3                                   # isometric: looking down
    parts, _ = service.parts(session.require_cad(), session.document, session.project())
    shot = model.camera("view", model.bounds(parts), found)
    assert shot["location"] == [round(v, 2) for v in found["position"]]
    view.setCameraType("Orthographic")
    framed = model.camera("view", model.bounds(parts), view_camera(doc))  # parallel: framed from that direction
    assert framed["location"][2] > model.bounds(parts)[5]


@pytest.mark.skipif(not service.find_blender(), reason="no Blender on this computer")
def test_the_render_tab_renders_while_freecad_stays_usable(tmp_path):
    FreeCADGui = pytest.importorskip("FreeCADGui")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    import time
    from tests.test_gui_integration import settle
    FreeCADGui.activateWorkbench("MobilyaWorkbench")
    from mobilya.ui import workbench
    app = workbench.app()
    app.new_project()
    app.create_cabinet()
    tab = app.render
    tab.quality.setCurrentIndex(tab.quality.findData("draft"))
    tab.camera.setCurrentIndex(tab.camera.findData("front"))
    tab.start()
    assert tab.running()                                   # Blender works in the background
    deadline = time.time() + 240
    while tab.running() and time.time() < deadline:
        settle(0.5)
    assert tab.picture.original is not None, tab.status.text()
    app._catalog_dirty = False


def test_a_part_said_gets_its_material_and_the_render_its_colour(session):
    from mobilya.domain import render as model
    name = next(c["name"] for c in session.project()["cabinets"])
    done = session.execute("part_material", {"name": name, "part": "sağ dikmeyi", "material": "meşe rengi suntalam"})
    assert done["parts"] == ["right"] and done["material"] == "Suntalam Meşe"
    parts, _ = service.parts(session.require_cad(), session.document, session.project())
    right = [p for p in parts if p.material == "Suntalam Meşe"]
    assert len(right) == 1 and right[0].owner == name
    decors = service.decors_of(session.catalog, session.settings.data_dir)
    key, look = model.material_look("Suntalam Meşe", "board", {}, decors)
    assert key == "material:Suntalam Meşe" and look.texture == "oak.jpg" and look.tint
