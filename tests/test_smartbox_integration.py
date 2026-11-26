"""Real FreeCAD (November 2026): a cabinet with Samet Smartbox drawers: the metal sides are in the model in the
maker's colour, the cut list leaves them out, the drilled boards stay valid, and it all comes back from the file."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services.cutlist import from_model

pytestmark = pytest.mark.integration

SMARTBOX = Cabinet(width=600, height=720, depth=560, drawer_count=3, drawer_height=0, shelf_count=0, door_count=0,
                   runner_system="samet_smartbox", box_height="single", box_load=65, box_colour="grey")


@pytest.mark.parametrize("model_holes", [False, True])
def test_smartbox_drawers_in_freecad(cad, tmp_path, model_holes):
    import FreeCAD
    from dataclasses import replace
    from mobilya.cad import holes
    doc = cad.new_project()
    spec = replace(SMARTBOX, model_holes=model_holes)
    name = cad.create_cabinet(doc, spec, "Smartbox")["name"]
    root = FreeCAD.getDocument(doc).getObject(name)
    panels = holes.panels(root)
    side = panels["drawer_1_side_l"]
    assert side.Shape.isValid() and side.Shape.BoundBox.ZLength == pytest.approx(155)
    if side.ViewObject is not None:             # the maker's grey (#8e9195), not the wood of the drawers
        assert tuple(round(v, 2) for v in tuple(side.ViewObject.ShapeColor)[:3]) == \
            tuple(round(int("8e9195"[i:i + 2], 16) / 255, 2) for i in (0, 2, 4))
    shown = holes.drilled(root)
    for role in ("drawer_1_face", "drawer_1_back", "left", "right"):
        target = shown.get(role, panels[role])
        assert target.Shape.isValid() and len(target.Shape.Solids) == 1
    model = cad.inspect_cabinet(doc, name)
    assert not model["holes"]["stale"]
    roles = {row.role for row in from_model(model)}
    assert {"drawer_1_bottom", "drawer_1_back"} <= roles and not {r for r in roles if r.endswith(("_side_l", "_side_r"))}
    path = tmp_path / "smartbox.FCStd"
    cad.save_document(doc, path)
    again = cad.inspect_cabinet(cad.open_document(path), name)
    assert again["parameters"]["box_height"] == "single" and again["parameters"]["box_load"] == 65
    assert again["parameters"]["box_colour"] == "grey" and not again["holes"]["stale"]
    assert Cabinet(**again["parameters"]).runner_system.key == "samet_smartbox"
