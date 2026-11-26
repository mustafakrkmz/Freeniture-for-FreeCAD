"""Real FreeCAD: a bottom whose cam lock housings are drilled into its other face is built and kept."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import overrides as ov

pytestmark = pytest.mark.integration


def test_a_flipped_bottom_in_freecad(cad, tmp_path):
    doc = cad.new_project()
    spec = ov.change(Cabinet(shelf_count=1, door_count=1, model_holes=True), [("bottom", "flip_holes", True)], 0.0)
    name = cad.create_cabinet(doc, spec)["name"]
    model = cad.inspect_cabinet(doc, name)
    assert all(p["valid"] and p["solid_count"] == 1 for p in model["parts"])
    path = tmp_path / "flip.FCStd"
    cad.save_document(doc, path)
    again = Cabinet(**cad.inspect_cabinet(cad.reopen_document(doc, path), name)["parameters"])
    assert again.overrides_by_role()["bottom"]["flip_holes"] is True
