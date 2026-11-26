"""Real FreeCAD: a cabinet on angle connectors with 10×40 dowels named, a board with its own connector and a door
with its own hinge, its holes cut into the 3D model; kept through save and reopen."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import overrides as ov

pytestmark = pytest.mark.integration


def test_angle_connectors_own_connector_and_own_hinge_in_freecad(cad, tmp_path):
    doc = cad.new_project()
    spec = Cabinet(connector="angle", angle_type="zamak", dowel_size="10x40", minifix_size="12", plinth_height=100, door_count=2,
                   shelf_count=1, model_holes=True)
    spec = ov.change(spec, [("bottom", "connector", "minifix"), ("door_1", "hinge_angle", 165)], 0.0)
    name = cad.create_cabinet(doc, spec)["name"]
    model = cad.inspect_cabinet(doc, name)
    assert all(p["valid"] and p["solid_count"] == 1 for p in model["parts"])
    path = tmp_path / "connectors.FCStd"
    cad.save_document(doc, path)
    again = Cabinet(**cad.inspect_cabinet(cad.reopen_document(doc, path), name)["parameters"])
    assert (again.connector, again.dowel_size, again.minifix_size, again.model_holes) == ("angle", "10x40", "12", True)
    assert again.angle_type == "zamak" and again.connector_of("bottom") == "minifix" and again.door_hinge("door_1")[0] == 165
