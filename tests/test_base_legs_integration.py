"""Real FreeCAD for the base and the legs (November 2026): every leg model is one valid solid in its colour, a plinth
at the back and supports are parts of the cut list, hidden legs stand behind a clip-on plinth."""
import json

import pytest

from mobilya.domain import legs
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.fittings import fittings
from mobilya.services.cutlist import from_model
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration


def _feet(doc: str, name: str) -> dict:
    return json.loads(freecad_run(
        f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\nout = {{}}\n"
        "for o in r.Group:\n"
        "    if 'FittingKind' in o.PropertiesList and o.FurnitureGroup == 'base':\n"
        "        b = o.Shape.BoundBox\n"
        "        out[o.FurnitureRole] = [o.Shape.isValid(), len(o.Shape.Solids), b.ZMin, b.ZMax,\n"
        "                                getattr(o, 'FittingFinish', ''), list(o.ViewObject.ShapeColor)[:3]]\n"
        "print(json.dumps(out))"))


def test_every_leg_model_is_one_valid_solid_in_its_colour(cad):
    doc = cad.new_project()
    for index, (key, model) in enumerate(legs.MODELS.items()):
        colour = model.colours[-1]
        spec = Cabinet(width=600, height=720, depth=450, plinth_height=model.heights[2], base_type="legs",
                       leg_model=key, leg_colour="" if colour == model.colours[0] else colour, door_count=1)
        name = cad.create_cabinet(doc, spec, key, {"x": index * 700, "y": 0, "z": 0, "rotation": 0})["name"]
        model_data = cad.inspect_cabinet(doc, name)
        assert_matches(model_data, spec)
        expected = {f.key: f for f in fittings(spec) if f.group == "base"}
        found = _feet(doc, name)
        assert set(found) == set(expected), key
        for role, (valid, solids, z_min, z_max, finish, rgb) in found.items():
            assert valid and solids == 1, (key, role)
            low, high = expected[role].bounds()
            assert z_min == pytest.approx(low[2], abs=0.5) and z_max == pytest.approx(high[2], abs=0.5), role
            assert finish == expected[role].finish
            assert rgb == pytest.approx(legs.FINISHES[finish].rgb, abs=0.01)


def test_hairpin_legs_of_three_and_four_rods_are_one_solid(cad):
    doc = cad.new_project()
    for rods in (3, 4):
        spec = Cabinet(width=600, height=720, depth=450, plinth_height=300, base_type="legs", leg_model="hairpin",
                       leg_rods=rods)
        place = {"x": rods * 700, "y": 0, "z": 0, "rotation": 0}
        name = cad.create_cabinet(doc, spec, f"hairpin {rods}", place)["name"]
        assert all(valid and solids == 1 for valid, solids, *_ in _feet(doc, name).values()), rods


def test_back_plinth_supports_and_a_clip_on_plinth_in_freecad(cad):
    doc = cad.new_project()
    wide = Cabinet(width=1800, height=820, depth=560, plinth_height=100, plinth_back=True, plinth_back_setback=20,
                   plinth_supports=2, door_count=2)
    hidden = Cabinet(width=800, height=820, depth=560, plinth_height=120, base_type="plinth_legs",
                     leg_model="metal_round", leg_colour="gold", plinth_back=True, door_count=2)
    for x, spec, label in ((0, wide, "wide"), (2000, hidden, "hidden")):
        name = cad.create_cabinet(doc, spec, label, {"x": x, "y": 0, "z": 0, "rotation": 0})["name"]
        model = cad.inspect_cabinet(doc, name)
        assert_matches(model, spec)
        roles = {row.role for row in from_model(model)}
        assert {"plinth", "plinth_back"} <= roles
        if spec is wide:
            assert {"plinth_support_1", "plinth_support_2"} <= roles
        assert model["fittings"]["stale"] is False
