"""Real FreeCAD 1.0 (November 2026): the hinges' distance from the door ends reaches the native model (the drilled
door, its cups), survives a reopen, and a Quick fix of the shelf count leaves no hinge at a shelf."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, hinge_clash_fixes, hinge_shelf_clashes
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=1, shelf_count=6, model_holes=True)


def test_the_hinge_distance_in_the_model_and_a_quick_fix(cad, tmp_path):
    import FreeCAD
    from mobilya.cad import holes
    from mobilya.cad.cabinets import _spec
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Menteşe")["name"]
    assert hinge_shelf_clashes(_spec(FreeCAD.getDocument(doc).getObject(name)))
    fix = next(f for f in hinge_clash_fixes(SPEC) if f.key == "shelf_count")
    spec = replace(SPEC, hinge_end=150, **{fix.key: fix.value})
    cad.resize_cabinet(doc, name, spec)
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    root = FreeCAD.getDocument(doc).getObject(name)
    built = _spec(root)
    assert built.hinge_end == 150 and not hinge_shelf_clashes(built)
    cups = sorted(round(h.origin[2], 1) for h in drilling_plan(built).holes if h.purpose == "hinge_cup")
    assert 150.0 <= cups[0] < 150.0 + 32    # from 150 mm (a hinge at a shelf moves a little off it), not 100
    door = holes.drilled(root)["door_1"].Shape
    assert door.isValid() and len(door.Solids) == 1
    path = tmp_path / "menteşe.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    assert cad.inspect_cabinet(reopened, name)["parameters"]["hinge_end"] == 150
