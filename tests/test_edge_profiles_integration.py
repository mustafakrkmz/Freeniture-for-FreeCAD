"""Real FreeCAD (November 2026): chamfers, roundovers and coves cut into the native boards as exact single solids
(with the holes modelled or not), and a rule's hole left out on one part, through save and reopen."""
import math

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.services import overrides as ov
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)


def _root(doc, name):
    import FreeCAD
    return FreeCAD.getDocument(doc).getObject(name)


def test_profiles_are_exact_solids_in_the_native_boards(cad, tmp_path):
    from dataclasses import replace
    from mobilya.cad import holes
    doc = cad.new_project()
    spec = ov.change(SPEC, [("left", "ops", "chamfer face=A edge=L1 width=3; roundover face=B edge=L1 width=6"),
                            ("shelf_01", "ops", "cove face=B edge=L1 width=8"),
                            ("shelf_02", "ops", "roundover face=B edge=L1 width=5; roundover face=B edge=S1 width=5")])
    name = cad.create_cabinet(doc, spec, "Profiller")["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    with pytest.raises(ValueError, match="radius"):          # the top's edge carries the cam lock bolts
        ov.change(spec, [("top", "ops", "roundover face=B edge=S1 width=9")])
    cuts = holes.drilled(_root(doc, name))
    assert set(cuts) == {"left", "shelf_01", "shelf_02"}
    quarter = 1 - math.pi / 4
    expected = {"left": (3 * 3 / 2 + 36 * quarter) * 702, "shelf_01": (math.pi * 64 / 4) * 762}
    for role, removed in expected.items():
        base = holes.panels(_root(doc, name))[role]
        shape = cuts[role].Shape
        assert shape.isValid() and len(shape.Solids) == 1
        assert base.Shape.Volume - shape.Volume == pytest.approx(removed, rel=1e-4)
    corner = cuts["shelf_02"].Shape             # two roundovers meeting at a corner: one valid solid
    assert corner.isValid() and len(corner.Solids) == 1
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    # The front edge of the left side is profiled: no band there (the cut list reads the model).
    left = next(p for p in model["parts"] if p["role"] == "left")
    assert left["valid"]
    # With the holes modelled: the profiles and the holes in one cut; a shelf pin hole left out on the left side.
    pin = sorted((h for h in drilling_plan(spec).holes if h.role == "left" and h.purpose == "shelf_pin"),
                 key=lambda h: h.origin)[0]
    from mobilya.services import part_editor as pe
    point = tuple(next(p for p in spec.parts() if p.role == "left").position[i] + pin.origin[i]
                  + (-5.0 if i == 0 else 2.5 if i == 1 else 0.0) for i in range(3))
    spot = pe.feature_at(spec, "left", point).spot
    drilled = replace(spec, model_holes=True)
    cad.resize_cabinet(doc, name, drilled)
    with_pin = holes.drilled(_root(doc, name))["left"].Shape.Volume
    without = ov.change(drilled, pe.hole_change(drilled, spot, off=True))
    cad.resize_cabinet(doc, name, without)
    left_cut = holes.drilled(_root(doc, name))["left"].Shape
    assert left_cut.isValid() and len(left_cut.Solids) == 1
    assert left_cut.Volume - with_pin == pytest.approx(math.pi * 2.5 ** 2 * 12, rel=0.02)
    path = tmp_path / "profiller.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, without)
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    overrides = {(o["role"], o["key"]): o["value"] for o in model["parameters"]["overrides"]}
    assert overrides[("left", "holes")].endswith(" off")
    assert overrides[("shelf_01", "ops")] == "cove face=B edge=L1 width=8"


def test_copies_left_outside_the_cabinet_are_found_and_removed_by_the_next_rebuild(cad):
    """November 2026: drilled cuts and fittings left outside the cabinet's group (seen after Undo in FreeCAD) were
    never replaced, and every change added another copy beside them (_Drilled001, 002 …)."""
    from mobilya.cad import holes
    doc = cad.new_project()
    spec = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=2, shelf_count=1, model_holes=True)
    name = cad.create_cabinet(doc, spec, "Kopyalar")["name"]
    root = _root(doc, name)
    count = len(root.Document.Objects)
    cuts = holes.drilled(root)
    lost = [cuts["door_1"], cuts["left"]] + [o for o in root.Group if getattr(o, "FittingKind", "")][:1]
    for obj in lost:                    # what Undo left: the objects without their place in the group
        root.removeObject(obj)
    left = {o.Name for o in holes.strays(root)}             # FreeCAD takes a cut's board and tool out with it
    assert {o.Name for o in lost} <= left and holes.strays(root)[0].FurnitureRole.endswith("::drilled")
    status = holes.status(root, spec)       # (the boards gone from the group: inspecting says "Apply changes")
    assert status["strays"] == len(left) and status["stale"]
    cad.change_parts(doc, name, [("door_1", "ops", "chamfer face=A edge=L1 width=3")])
    root = _root(doc, name)
    assert holes.strays(root) == [] and len(root.Document.Objects) == count
    assert not any(o.Name.endswith("001") for o in root.Document.Objects if "_Drilled" in o.Name)
    model = cad.inspect_cabinet(doc, name)
    assert model["holes"]["strays"] == 0 and not model["holes"]["stale"]
