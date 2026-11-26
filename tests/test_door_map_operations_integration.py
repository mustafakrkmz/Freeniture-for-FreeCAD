"""Real FreeCAD (October 2026): doors of the door map in the native model (merged, inset, a flap with its hinge plates
in the top), a board's own groove and rabbet cut in 3D even without the holes, through save and reopen."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import overrides as ov
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration

code = Cabinet.gap_door_code
TALL = dict(width=1200, height=2000, depth=560, plinth_height=0, partition_count=1, shelf_count=3, door_count=0,
            shelf_support="fixed")


def _root(doc, name):
    import FreeCAD
    return FreeCAD.getDocument(doc).getObject(name)


def test_door_map_doors_and_own_operations_live_in_the_native_model(cad, tmp_path):
    from mobilya.cad import holes
    doc = cad.new_project()
    spec = Cabinet(**TALL, gap_doors=(code(0, 0, 1, 2), code(1, 1, 1, 1), code(0, 1, 4, 4)))
    spec = ov.change(spec, [("door_b1_14", "hinge_side", "top"), ("door_b2_11", "fit", "inset"),
                            ("left", "ops", "groove face=B edge=L1 at=150 width=15 depth=8"),
                            ("shelf_b1_02", "ops", "rabbet face=A edge=L2 width=10 depth=9")])
    name = cad.create_cabinet(doc, spec, "Kapak haritası")["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    assert tuple(model["parameters"]["gap_doors"]) == (code(0, 0, 1, 2), code(0, 1, 4, 4), code(1, 1, 1, 1))
    native = freecad_run(f"print(FreeCAD.getDocument({doc!r}).getObject({name!r}).Parameters.GapDoors)")
    assert native == "1010102;1020404;2020101"                  # whole codes, never 1.0101e+06
    # The own groove and rabbet are cut although the holes are not modelled.
    cuts = holes.drilled(_root(doc, name))
    assert set(cuts) == {"left", "shelf_b1_02"}
    for role, section, axis in (("left", 15 * 8, "ZLength"), ("shelf_b1_02", 10 * 9, "XLength")):
        base = holes.panels(_root(doc, name))[role]
        removed = section * getattr(base.Shape.BoundBox, axis)
        assert base.Shape.Volume - cuts[role].Shape.Volume == pytest.approx(removed, rel=0.02)
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    # With the holes: the flap's plates in the top's underside.
    from dataclasses import replace
    drilled = replace(spec, model_holes=True)
    cad.resize_cabinet(doc, name, drilled)
    top = holes.drilled(_root(doc, name))["top"]
    assert top.Shape.Volume < holes.panels(_root(doc, name))["top"].Shape.Volume
    path = tmp_path / "kapak.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, drilled)
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    fronts = {p["role"]: p for p in model["parts"] if p["role"].startswith("door_")}
    assert set(fronts) == {"door_b1_11", "door_b1_14", "door_b2_11"}
    assert fronts["door_b2_11"]["position_mm"][1] == 0                    # inset: inside the opening


def test_a_model_made_before_the_door_map_opens_without_it(cad, tmp_path):
    doc = cad.new_project()
    spec = Cabinet(width=600, door_count=1, shelf_count=1)
    name = cad.create_cabinet(doc, spec, "Eski")["name"]
    freecad_run(f"r = FreeCAD.getDocument({doc!r}).getObject({name!r})\nr.Parameters.removeProperty('GapDoors')\n"
                f"FreeCAD.getDocument({doc!r}).recompute()")
    path = tmp_path / "eski.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert tuple(model["parameters"]["gap_doors"]) == () and model["parameters"]["door_count"] == 1
    assert_matches(model, spec)


def test_a_merged_pair_of_doors_and_the_hinges_by_length(cad, tmp_path):
    """A merged door made two leaves in FreeCAD: both doors built and drilled on the outer uprights, the code kept
    whole natively (and after save and reopen); a hinge count the door's length does not take is refused."""
    from mobilya.domain.drilling import drilling_plan
    doc = cad.new_project()
    spec = Cabinet(width=800, height=1720, depth=560, plinth_height=0, shelf_count=2, door_count=0,
                   gap_doors=(code(0, 0, 1, 2, pair=True), code(0, 0, 3, 3)))
    spec = ov.change(spec, [("door_11", "hinges", 4), ("door_51", "hinges", 4)])
    with pytest.raises(ValueError):
        ov.change(spec, [("door_13", "hinges", 3)])              # a 570 mm door takes two
    name = cad.create_cabinet(doc, spec, "Çift kapak")["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    doors = {p["role"] for p in model["parts"] if p["role"].startswith("door_")}
    assert doors == {"door_11", "door_51", "door_13"}
    native = freecad_run(f"print(FreeCAD.getDocument({doc!r}).getObject({name!r}).Parameters.GapDoors)")
    assert native == "1010303;101010102"                         # the pair keeps its whole code
    plan = drilling_plan(spec)
    cups = [h for h in plan.holes if h.purpose == "hinge_cup"]
    assert sum(h.role == "door_11" for h in cups) == 4 and sum(h.role == "door_51" for h in cups) == 4
    assert {h.role for h in plan.holes if h.purpose == "hinge_plate"} == {"left", "right"}
    path = tmp_path / "cift.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    assert tuple(cad.inspect_cabinet(reopened, name)["parameters"]["gap_doors"]) == spec.gap_doors
