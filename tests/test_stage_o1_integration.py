"""Real FreeCAD acceptance for stage O1: part exceptions built in 3D with their holes, one Undo step each, kept in
the file, orphans waiting for their part, STEP and the cut list following them."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, hole_signature
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import overrides as ov
from mobilya.services.cutlist import from_project
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches
from tests.test_fronts_integration import assert_fittings

pytestmark = pytest.mark.integration

TALL = Cabinet(width=800, height=2000, depth=560, plinth_height=80, door_count=2, shelf_count=4, model_holes=True)


def _shelf_z(spec: Cabinet, role: str) -> float:
    return next(p for p in spec.parts() if p.role == role).position[2]


def _native(doc: str, name: str, code: str) -> object:
    return json.loads(freecad_run(f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\n{code}"))


def test_an_exception_is_built_in_3d_with_its_holes_in_one_undo_step(cad):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, TALL, "İstisna")["name"]
    changes = [("shelf_02", "height", _shelf_z(TALL, "shelf_02") + 64), ("left", "material", "Meşe Kaplama"),
               ("door_2", "handle_offset", -250)]
    expected = ov.change(TALL, changes)
    result = cad.change_parts(doc, name, changes)
    assert result["changed"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, expected)
    assert model["holes"]["modelled"] and not model["holes"]["stale"] and not model["fittings"]["stale"]
    assert _native(doc, name, "print(json.dumps(r.HoleSignature))") == hole_signature(drilling_plan(expected))
    assert_fittings(doc, name, expected)
    native = _native(doc, name, "s = next(c for c in r.Group if c.FurnitureRole == 'shelf_02')\n"
                                "l = next(c for c in r.Group if c.FurnitureRole == 'left')\n"
                                "print(json.dumps([s.Placement.Base.z, s.ExpressionEngine, l.PanelMaterial, "
                                "list(r.Parameters.Overrides)]))")
    assert native[0] == pytest.approx(_shelf_z(TALL, "shelf_02") + 64)
    # The native box stays expression-driven: the rule's height plus the two pin rows (FreeCAD writes it its way).
    z_expression = next(expression for path, expression in native[1] if path.endswith("Placement.Base.z"))
    assert "64" in z_expression.replace(" ", "") and "PanelThickness" in z_expression
    assert native[2] == "Meşe Kaplama"
    assert native[3] == ["door_2/handle_offset=-250", "left/material=Meşe Kaplama", "shelf_02/rows=2"]
    assert cad.history(doc)["undo"] == [tr("Change part")]
    cad.undo(doc)                                         # one step back to the rule
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, TALL)
    assert not model["holes"]["stale"]
    cad.redo(doc)
    assert_matches(cad.inspect_cabinet(doc, name), expected)


def test_a_glass_door_and_left_out_parts_in_3d_and_in_step(cad, tmp_path):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, TALL, "Camlı")["name"]
    changes = [("door_1", "style", "glass"), ("shelf_03", "deleted", True), ("door_2", "handle", "knob"),
               ("shelf_01", "support", "fixed")]
    expected = ov.change(TALL, changes)
    cad.change_parts(doc, name, changes)
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, expected)
    roles = {p["role"] for p in model["parts"]}
    assert "door_1_panel" not in roles and "shelf_03" not in roles and "door_1_stile_l" in roles
    found = assert_fittings(doc, name, expected)
    assert found["door_1::glass"][0] == "glass" and found["door_1::glass"][1]
    assert _native(doc, name, "g = next(c for c in r.Group if c.FurnitureRole == 'door_1::glass')\n"
                              "print(json.dumps(g.ViewObject.Transparency))") == 60
    # The fixed shelf is jointed in 3D: its cut removes the minifix housings.
    removed = _native(doc, name, "b = next(c for c in r.Group if c.FurnitureRole == 'shelf_01')\n"
                                 "c = next(c for c in r.Group if c.FurnitureRole == 'shelf_01::drilled')\n"
                                 "print(json.dumps(b.Shape.Volume - c.Shape.Volume))")
    assert removed > 0
    path = tmp_path / "camli.step"
    cad.export_step(doc, path)
    solids = json.loads(freecad_run("import json, Import\nd = FreeCAD.newDocument('StepCheckO1')\n"
                                    f"Import.insert({str(path)!r}, d.Name)\n"
                                    "n = sum(len(o.Shape.Solids) for o in d.Objects "
                                    "if o.isDerivedFrom('Part::Feature'))\n"
                                    "FreeCAD.closeDocument(d.Name)\nprint(json.dumps(n))"))
    assert solids == model["part_count"] + model["fittings"]["count"]


def test_exceptions_are_kept_in_the_file_and_orphans_wait_for_their_part(cad, tmp_path):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, TALL, "Yetim")["name"]
    cad.change_parts(doc, name, [("shelf_04", "height", _shelf_z(TALL, "shelf_04") - 64),
                                 ("door_1", "handle", "knob"), ("shelf_04", "material", "Cam Raf")])
    spec = Cabinet(**cad.inspect_cabinet(doc, name)["parameters"])
    path = tmp_path / "yetim.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    restored = cad.inspect_cabinet(reopened, name)
    assert Cabinet(**restored["parameters"]) == spec and not restored["holes"]["stale"]
    # Three shelves by the rule: shelf 4 is gone, its exceptions stay (orphans) and nothing breaks.
    fewer = replace(spec, shelf_count=3)
    cad.resize_cabinet(reopened, name, fewer)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, fewer)
    rows = ov.exceptions(Cabinet(**model["parameters"]))
    assert {(r.role, r.key): r.state for r in rows} == {("shelf_04", "rows"): "orphan",
                                                        ("shelf_04", "material"): "orphan",
                                                        ("door_1", "handle"): "applied"}
    # Four again: shelf 4 comes back where its exception puts it, in its own material.
    again = replace(fewer, shelf_count=4)
    cad.resize_cabinet(reopened, name, again)
    model = cad.inspect_cabinet(reopened, name)
    assert_matches(model, again)
    shelf = next(p for p in model["parts"] if p["role"] == "shelf_04")
    assert shelf["position_mm"][2] == pytest.approx(_shelf_z(TALL, "shelf_04") - 64)
    assert shelf["material"] == "Cam Raf"
    # Removing the orphans is the user's choice, one Undo step.
    cad.resize_cabinet(reopened, name, fewer)
    cad.change_parts(reopened, name, [("shelf_04", "rows", None), ("shelf_04", "material", None)],
                     "Remove part exception")
    left = Cabinet(**cad.inspect_cabinet(reopened, name)["parameters"]).overrides
    assert [o.text() for o in left] == ["door_1/handle=knob"]
    assert cad.history(reopened)["undo"] == [tr("Remove part exception")]


def test_the_cut_list_from_the_model_follows_the_exceptions_and_keeps_every_id(cad):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, TALL, "Liste")["name"]
    before = {r.role: r for r in from_project(cad.inspect_project(doc)["cabinets"], [], "M1")}
    cad.change_parts(doc, name, [("left", "material", "Meşe"), ("shelf_02", "band_short", 2),
                                 ("shelf_03", "deleted", True)])
    after = {r.role: r for r in from_project(cad.inspect_project(doc)["cabinets"], [], "M1")}
    assert after["left"].material == "Meşe" and after["shelf_02"].band_width == 2 and "shelf_03" not in after
    assert {role: row.part_id for role, row in after.items()} == \
        {role: row.part_id for role, row in before.items() if role != "shelf_03"}


def test_an_impossible_exception_is_refused_and_changes_nothing(cad):
    from mobilya.ui.tasks import run_task
    doc = cad.new_project()
    name = cad.create_cabinet(doc, TALL, "Ret")["name"]
    before = cad.inspect_cabinet(doc, name)
    undo = cad.history(doc)["undo"]
    with pytest.raises(FurnitureError, match="menteşe için yan ya da ara bölme yok"):
        run_task("part_change", {"document": doc, "name": name, "changes": [("door_1", "hinge_side", "right")]}, cad)
    with pytest.raises(FurnitureError, match="32 mm"):
        cad.change_parts(doc, name, [("shelf_02", "height", _shelf_z(TALL, "shelf_02") + 10)])
    assert cad.inspect_cabinet(doc, name)["parameters"] == before["parameters"]
    assert cad.history(doc)["undo"] == undo
    # Through the panel's task: a valid change, the project read back.
    result = run_task("part_change", {"document": doc, "name": name, "changes": [("door_2", "deleted", True)],
                                      "title": "Change part"}, cad)
    model = next(c for c in result["project"]["cabinets"] if c["name"] == name)
    assert "door_2" not in {p["role"] for p in model["parts"]}
    assert asdict(ov.set_value(TALL, "door_2", "deleted", True)) == model["parameters"]
