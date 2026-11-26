"""Real FreeCAD 1.0 (November 2026): a bottom under the sides reaching past the carcass, drilled in the native model;
drawers split equally stay equal when the top's overhang comes after them, through the expressions and a reopen."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=600, height=720, depth=560, plinth_height=100, base_type="legs", door_count=0, shelf_count=0,
               drawer_count=3, model_holes=True)


def _faces(model):
    return [round(p["size_mm"][2], 2) for p in model["parts"] if p["role"].endswith("_face")]


def test_a_bottom_under_the_sides_and_equal_drawers_under_an_overhanging_top(cad, tmp_path):
    import FreeCAD
    from mobilya.cad import holes
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Alt tabla")["name"]
    equal = _faces(cad.inspect_cabinet(doc, name))
    assert len(set(equal)) == 1
    # The drawers first, then the top and the bottom reaching past the front: the drawers stay equal.
    spec = replace(SPEC, top_front_overhang=30, bottom_mount="under", bottom_front_overhang=20, bottom_left_overhang=10)
    cad.resize_cabinet(doc, name, spec)
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    faces = _faces(model)
    assert len(set(faces)) == 1 and faces[0] == pytest.approx(equal[0] - 2 * 18 / 3, abs=0.01)
    parts = {p["role"]: p for p in model["parts"]}
    assert parts["bottom"]["size_mm"][0] == 610 and parts["left"]["size_mm"][2] == 720 - 100 - 2 * 18
    root = FreeCAD.getDocument(doc).getObject(name)
    for role in ("bottom", "left", "right"):
        shape = holes.drilled(root)[role].Shape
        assert shape.isValid() and len(shape.Solids) == 1
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    # A taller cabinet: the equal split follows through the expressions.
    taller = replace(spec, height=820)
    cad.resize_cabinet(doc, name, taller)
    assert len(set(_faces(cad.inspect_cabinet(doc, name)))) == 1
    path = tmp_path / "alt_tabla.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, taller)
    assert model["parameters"]["bottom_mount"] == "under"
