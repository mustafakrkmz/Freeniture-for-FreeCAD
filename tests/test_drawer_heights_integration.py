"""Real FreeCAD (November 2026): graded drawers (every drawer its own front height) and one drawer of its own depth in
the native model, following a new cabinet height through the expressions, through save and reopen."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import overrides as ov
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=0, shelf_count=0, drawer_count=3,
               drawer_heights=(140, 0, 0))


def _faces(model):
    return {p["role"]: p for p in model["parts"] if p["role"].endswith("_face")}


def test_graded_drawers_and_one_deeper_drawer_live_in_the_native_model(cad, tmp_path):
    doc = cad.new_project()
    spec = ov.change(SPEC, [("drawer_2_face", "depth", 400)])
    name = cad.create_cabinet(doc, spec, "Kademeli")["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    faces = _faces(model)
    assert [round(faces[f"drawer_{k}_face"]["size_mm"][2], 1) for k in (1, 2, 3)] == [137.0, 237.0, 237.0]
    sides = {p["role"]: p["size_mm"][1] for p in model["parts"] if p["role"].endswith("_side_l")}
    assert sides == {"drawer_1_side_l": 500, "drawer_2_side_l": 400, "drawer_3_side_l": 500}
    assert tuple(model["parameters"]["drawer_heights"]) == (140, 0, 0)
    # Taller: the shares follow through the expressions, the 140 mm drawer stays.
    taller = replace(spec, height=820)
    cad.resize_cabinet(doc, name, taller)
    faces = _faces(cad.inspect_cabinet(doc, name))
    assert [round(faces[f"drawer_{k}_face"]["size_mm"][2], 1) for k in (1, 2, 3)] == [137.0, 287.0, 287.0]
    path = tmp_path / "kademeli.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, taller)
    assert tuple(model["parameters"]["drawer_heights"]) == (140, 0, 0)
