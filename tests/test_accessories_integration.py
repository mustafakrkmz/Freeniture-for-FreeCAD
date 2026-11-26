"""Real FreeCAD for the accessories (November 2026): every handle model is valid solids in its colour on its front, the
drawers' own handle too; Rafix and hidden shelf supports drill their holes into the 3D model."""
import json

import pytest

from mobilya.domain import handles, legs
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.fittings import fittings
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration


def _handles(doc: str, name: str) -> dict:
    return json.loads(freecad_run(
        f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\nout = {{}}\n"
        "for o in r.Group:\n"
        "    if 'FittingKind' in o.PropertiesList and o.FurnitureRole.endswith('::handle'):\n"
        "        out[o.FurnitureRole] = [o.Shape.isValid(), getattr(o, 'FittingFinish', ''),\n"
        "                                list(o.ViewObject.ShapeColor)[:3]]\n"
        "print(json.dumps(out))"))


def test_every_handle_model_is_valid_in_its_colour_and_the_drawers_have_their_own(cad):
    doc = cad.new_project()
    keys = list(handles.MODELS)
    for index, key in enumerate(keys):
        model = handles.MODELS[key]
        own = keys[(index + 1) % len(keys)]
        spec = Cabinet(width=600, height=720, depth=560, door_count=1, drawer_count=1, drawer_height=180,
                       handle_type=model.kind, handle_model=key, handle_finish=model.finishes[-1],
                       drawer_handles="own", drawer_handle_model=own,
                       drawer_handle_spacing=handles.MODELS[own].spacings[0] if handles.MODELS[own].spacings else 0)
        name = cad.create_cabinet(doc, spec, key, {"x": index * 700, "y": 0, "z": 0, "rotation": 0})["name"]
        assert_matches(cad.inspect_cabinet(doc, name), spec)
        expected = {f.key: f for f in fittings(spec) if f.key.endswith("::handle")}
        found = _handles(doc, name)
        assert set(found) == set(expected) and len(found) == 2, key
        for role, (valid, finish, rgb) in found.items():
            assert valid and finish == expected[role].finish, (key, role)
            assert rgb == pytest.approx(legs.FINISHES[finish].rgb, abs=0.01)


@pytest.mark.parametrize("support", ["rafix", "hidden"])
def test_shelf_supports_are_drilled_into_the_3d_model(cad, support):
    doc = cad.new_project()
    spec = Cabinet(width=800, height=720, depth=560, shelf_count=1, shelf_support=support, model_holes=True)
    name = cad.create_cabinet(doc, spec, support, {"x": 0, "y": 0, "z": 0, "rotation": 0})["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    shelf = json.loads(freecad_run(
        f"import json\nfrom mobilya.cad.holes import drilled\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\n"
        "o = drilled(r)['shelf_01']\n"
        "print(json.dumps([o.Shape.isValid(), o.Shape.Volume, o.Shape.BoundBox.XLength * o.Shape.BoundBox.YLength"
        " * o.Shape.BoundBox.ZLength]))"))
    valid, volume, box = shelf
    assert valid and volume < box - 1000          # the housings or the rod holes are cut out of the shelf
