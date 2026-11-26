"""Real FreeCAD 1.0 (November 2026): with the holes in the 3D model every board is a drilled cut; the render still
reads each board's own material, front or board and its grain and bands (they were lost: the boards came out white)."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import decors

pytestmark = pytest.mark.integration


def test_drilled_boards_keep_their_material_in_the_render(cad):
    from mobilya.services import render as service
    decor = next(d for d in decors.decors() if d.brand == "Kastamonu Entegre")
    spec = Cabinet(width=600, height=720, depth=560, plinth_height=100, base_type="legs", door_count=0,
                   shelf_count=0, drawer_count=2, model_holes=True, material=decor.material,
                   front_material=decor.material)
    doc = cad.new_project()
    name = cad.create_cabinet(doc, spec, "Render")["name"]
    read = cad.render_parts(doc)
    boards = {p["key"]: p for p in read["parts"] if p["owner"] == name and p["kind"] in ("board", "front")}
    assert boards["left"]["name"].endswith("Drilled")                         # the holes are in the model
    for role in ("left", "right", "top", "bottom", "drawer_1_face"):
        assert boards[role]["material"] == decor.material, role
    assert boards["back"]["material"] == spec.back_material
    assert boards["drawer_1_face"]["kind"] == "front"
    project = cad.inspect_project(doc)
    found, _ = service.parts(cad, doc, project)
    left = next(p for p in found if p.name == boards["left"]["name"])
    assert left.material == decor.material and left.grain in ("l", "w")


@pytest.mark.skipif(not __import__("mobilya.services.render", fromlist=["x"]).find_blender(),
                    reason="no Blender on this computer")
def test_an_orange_decor_cabinet_with_holes_renders_orange(cad, tmp_path):
    from mobilya import api
    from mobilya.cad.edge_colors import rgb
    from mobilya.settings import Settings
    from mobilya.ui.qt import QImage
    decor = next(d for d in decors.decors() if "Turuncu" in d.name)
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Turuncu", "code": "TR"})
    session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1", "spec": {
        "material": decor.material, "front_material": decor.material, "model_holes": True}})
    image = QImage(session.execute("render_image", {"light": "studio", "camera": "three_quarter",
                                                    "quality": "draft"})["images"][0])
    target = [c * 255 for c in rgb(decor.hex)]
    orange = total = 0
    for y in range(0, image.height(), 4):
        for x in range(0, image.width(), 4):
            colour = image.pixelColor(x, y)
            total += 1
            r, g, b = colour.red(), colour.green(), colour.blue()
            if r > g + 40 and r > b + 60:              # warm and saturated: the decor, lit or in shade
                orange += 1
    assert orange / total > 0.05, (orange, total, target)
