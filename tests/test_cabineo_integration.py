"""Real FreeCAD (November 2026): a cabinet joined with Lamello Cabineo, its pockets and screw holes cut into the 3D
boards: every drilled board stays one valid solid and the model knows its holes, also after save and reopen."""
from dataclasses import replace

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("kind", ["12", "8_m6"])
def test_cabineo_holes_in_freecad(cad, tmp_path, kind):
    import FreeCAD
    from mobilya.cad import holes
    doc = cad.new_project()
    spec = replace(P["kitchen_base"].cabinet(), connector="cabineo", cabineo_type=kind, model_holes=True)
    name = cad.create_cabinet(doc, spec, "Cabineo")["name"]
    root = FreeCAD.getDocument(doc).getObject(name)
    drilled = holes.drilled(root)
    panels = holes.panels(root)
    for role in ("bottom", "left", "right", "top_rail_front" if "top_rail_front" in drilled else "bottom"):
        shape = drilled[role].Shape
        assert shape.isValid() and len(shape.Solids) == 1, role
        assert shape.Volume < panels[role].Shape.Volume - 1.0, role     # the pockets and holes are cut out
    # The first pocket hole's centre lies 3.6 mm in from the bottom's end: it opens into the end face (half round).
    def end_area(shape):
        low = shape.BoundBox.XMin
        return sum(f.Area for f in shape.Faces if f.BoundBox.XLength < 1e-6 and abs(f.BoundBox.XMin - low) < 1e-6)
    assert end_area(drilled["bottom"].Shape) < end_area(panels["bottom"].Shape) - 50.0
    model = cad.inspect_cabinet(doc, name)
    assert not model["holes"]["stale"]
    path = tmp_path / "cabineo.FCStd"
    cad.save_document(doc, path)
    again = cad.inspect_cabinet(cad.open_document(path), name)
    assert again["parameters"]["connector"] == "cabineo" and again["parameters"]["cabineo_type"] == kind
    assert not again["holes"]["stale"]
