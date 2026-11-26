"""Real FreeCAD (November 2026): a dining table on legs and a double bed are built like any cabinet - valid single
solids, their legs as fittings, their holes cut into the model - and kept through save and reopen."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("key", ["dining_table", "bed_double"])
def test_tables_and_beds_are_cabinets_in_freecad(cad, tmp_path, key):
    doc = cad.new_project()
    spec = PRESETS_BY_KEY[key].cabinet(model_holes=True)
    name = cad.create_cabinet(doc, spec, key, {"x": 0, "y": 0, "z": 0, "rotation": 0})["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    assert all(p["valid"] and p["solid_count"] == 1 for p in model["parts"])
    path = tmp_path / f"{key}.FCStd"
    cad.save_document(doc, path)
    again = Cabinet(**cad.inspect_cabinet(cad.reopen_document(doc, path), name)["parameters"])
    assert again == spec
