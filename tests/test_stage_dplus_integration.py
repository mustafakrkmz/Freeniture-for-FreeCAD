"""Real FreeCAD acceptance for stage D+: part exceptions of solid-wood pieces, the new joints and templates."""
from dataclasses import asdict, replace
import itertools
from pathlib import Path

import pytest

from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY
from tests.helpers import freecad_run
from tests.test_solid_integration import assert_built, build, parts

pytestmark = pytest.mark.integration


def no_shared_wood(objects: dict) -> None:
    for (role_a, a), (role_b, b) in itertools.combinations(objects.items(), 2):
        if a.Shape.BoundBox.intersect(b.Shape.BoundBox):
            common = a.Shape.common(b.Shape).Volume
            assert common < 1.0, (role_a, role_b, common)


# ---------------------------------------------------------------------------------------------- exceptions
def test_part_exceptions_are_built_in_one_undo_step_and_kept_in_the_file(cad, tmp_path):
    import FreeCAD
    doc = cad.new_project("Masif")
    spec = SolidFurniture(stretchers="box", top_fixing="buttons")
    name = build(cad, doc, spec, "Masa")
    before = {role: obj.Name for role, obj in parts(doc, name).items()}
    changes = [("leg_fl", "length_offset", 6), ("stretcher_front", "elevation", 220), ("apron_left", "height", 80),
               ("top_2", "species", "Ceviz"), ("stretcher_back", "deleted", True)]
    assert cad.change_solid_parts(doc, name, changes)["changed"]
    document = FreeCAD.getDocument(doc)
    assert document.UndoNames[0] == "Parçayı değiştir" and len(document.UndoNames) == 2
    model = cad.inspect_solids(doc)[0]
    changed = SolidFurniture(**model["parameters"])
    objects = assert_built(cad, doc, name, changed)
    assert "stretcher_back" not in objects
    assert all(objects[role].Name == obj for role, obj in before.items() if role != "stretcher_back")
    assert objects["leg_fl"].Shape.BoundBox.ZMin == pytest.approx(-6, abs=1e-6)
    assert objects["top_2"].WoodSpecies == "Ceviz" and objects["top_1"].WoodSpecies == "Meşe"
    params = FreeCAD.getDocument(doc).getObject(name).Parameters
    assert "leg_fl/length_offset=6" in params.Overrides
    no_shared_wood(objects)
    # An impossible change is refused with the reason and leaves no Undo step.
    with pytest.raises(Exception, match="alt kayıt"):
        cad.change_solid_parts(doc, name, [("stretcher_left", "deleted", True)])
    assert len(document.UndoNames) == 2
    document.undo()
    document.recompute()
    assert not cad.inspect_solids(doc)[0]["parameters"]["overrides"]
    assert set(parts(doc, name)) == set(before)
    document.redo()
    document.recompute()
    assert not cad.inspect_solids(doc)[0]["stale"]
    # Save, reopen without Freeniture, STEP with every part.
    path = Path(cad.save_document(doc, tmp_path / "istisna.FCStd"))
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_solids(reopened)[0]
    assert SolidFurniture(**model["parameters"]) == changed and not model["stale"]
    out = freecad_run(
        "doc = FreeCAD.getDocument('%s')\n"
        "root = [o for o in doc.Objects if getattr(o, 'FurnitureKind', '') == 'solid_furniture'][0]\n"
        "print(list(root.Parameters.Overrides))" % reopened)
    assert "top_2/species=Ceviz" in out
    step = Path(cad.export_step(reopened, tmp_path / "istisna.step"))
    assert step.read_text(encoding="utf-8", errors="replace").count("MANIFOLD_SOLID_BREP") == len(changed.parts())


def test_an_orphan_is_kept_across_a_rule_change_and_reattached(cad):
    doc = cad.new_project()
    spec = SolidFurniture(stretchers="h")
    name = build(cad, doc, spec, "Masa")
    cad.change_solid_parts(doc, name, [("stretcher_middle", "species", "Ceviz")])
    without = replace(SolidFurniture(**cad.inspect_solids(doc)[0]["parameters"]), stretchers="none")
    cad.update_solid(doc, name, asdict(without))
    assert_built(cad, doc, name, without)
    kept = SolidFurniture(**cad.inspect_solids(doc)[0]["parameters"])
    assert kept.overrides and "stretcher_middle" not in parts(doc, name)
    back = replace(kept, stretchers="h")
    cad.update_solid(doc, name, asdict(back))
    assert parts(doc, name)["stretcher_middle"].WoodSpecies == "Ceviz"


def test_an_older_rail_back_chair_takes_its_new_roles_once(cad):
    import FreeCAD
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["kitchen_chair_rails"].furniture()
    name = build(cad, doc, spec, "Sandalye")
    objects = parts(doc, name)
    bottom = objects["back_rail_bottom"]
    bottom.FurnitureRole = "back_rail_2"          # as a file made before D+ named it
    document = FreeCAD.getDocument(doc)
    assert cad.inspect_solids(doc)[0]["stale"]
    assert cad.upgrade_numbers(doc)
    assert parts(doc, name)["back_rail_bottom"].Name == bottom.Name
    assert not cad.inspect_solids(doc)[0]["stale"]
    assert document.UndoNames[0] == "Masif mobilyayı güncelle"


# ---------------------------------------------------------------------------------------------- joints
JOINT_CASES = {
    "mitred": dict(tenon_style="mitred", stretchers="box"),
    "mitred_turned": dict(tenon_style="mitred", leg_shape="turned", foot_size=34, top_fixing="buttons"),
    "through": dict(stretchers="sides", stretcher_tenon="through"),
    "wedged_h": dict(stretchers="h", stretcher_tenon="wedged", tenon_style="mitred"),
    "wedged_bridle": dict(stretchers="sides", stretcher_tenon="wedged", joint="bridle"),
}


@pytest.mark.parametrize("case", sorted(JOINT_CASES))
def test_new_joints_are_cut_in_3d_without_shared_wood(cad, case, tmp_path):
    doc = cad.new_project()
    spec = SolidFurniture(**JOINT_CASES[case])
    name = build(cad, doc, spec, case)
    objects = parts(doc, name)
    no_shared_wood(objects)
    if spec.stretcher_tenon == "wedged":
        wedges = [role for role in objects if role.startswith("wedge_")]
        assert len(wedges) == 8 and all(objects[w].Shape.isValid() for w in wedges)
    step = Path(cad.export_step(doc, tmp_path / f"{case}.step"))
    assert step.read_text(encoding="utf-8", errors="replace").count("MANIFOLD_SOLID_BREP") == len(spec.parts())


def test_a_wedged_chair_and_a_mitred_chair(cad):
    doc = cad.new_project()
    for index, changes in enumerate(({"stretcher_tenon": "wedged", "stretcher_height": 40},
                                     {"tenon_style": "mitred", "joint": "mortise_tenon"})):
        spec = PRESETS_BY_KEY["dining_chair_slats"].furniture(**changes)
        name = build(cad, doc, spec, f"Sandalye {index}", index * 800)
        no_shared_wood(parts(doc, name))


# ---------------------------------------------------------------------------------------------- templates
@pytest.mark.parametrize("key", ["trestle_wedged", "trestle_knockdown", "trestle_bench"])
def test_trestle_tables_are_built_with_their_joints_and_kept(cad, key, tmp_path):
    import FreeCAD
    doc = cad.new_project()
    spec = PRESETS_BY_KEY[key].furniture()
    name = build(cad, doc, spec, key)
    objects = parts(doc, name)
    no_shared_wood(objects)
    keys = [role for role in objects if role.startswith("key_")]
    assert len(keys) == (2 if spec.stretcher_tenon == "tusk" else 0)
    # A change in one step that Undo reverts.
    cad.change_solid_parts(doc, name, [("stretcher_middle", "species", "Ceviz")])
    document = FreeCAD.getDocument(doc)
    document.undo()
    document.recompute()
    assert not cad.inspect_solids(doc)[0]["parameters"]["overrides"]
    path = Path(cad.save_document(doc, tmp_path / f"{key}.FCStd"))
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_solids(reopened)[0]
    assert SolidFurniture(**model["parameters"]) == spec and not model["stale"]
    step = Path(cad.export_step(reopened, tmp_path / f"{key}.step"))
    assert step.read_text(encoding="utf-8", errors="replace").count("MANIFOLD_SOLID_BREP") == len(spec.parts())


@pytest.mark.parametrize("key", ["armchair_slats", "armchair_turned"])
def test_arm_chairs_are_built_without_shared_wood(cad, key, tmp_path):
    doc = cad.new_project()
    spec = PRESETS_BY_KEY[key].furniture()
    name = build(cad, doc, spec, key)
    objects = parts(doc, name)
    no_shared_wood(objects)
    # The seat is notched round the front legs: they rise through it.
    seat = objects["seat_1"].Shape
    assert seat.common(objects["leg_fl"].Shape).Volume < 1.0
    step = Path(cad.export_step(doc, tmp_path / f"{key}.step"))
    assert step.read_text(encoding="utf-8", errors="replace").count("MANIFOLD_SOLID_BREP") == len(spec.parts())


@pytest.mark.parametrize("values", [dict(splay_x=6, splay_y=6), dict(splay_x=5, splay_y=5, stretchers="box"),
                                    dict(splay_x=6, splay_y=4, leg_shape="tapered", foot_size=30),
                                    dict(splay_x=5, splay_y=3, stretchers="h")])
def test_splayed_legs_are_built_at_their_compound_angle(cad, values, tmp_path):
    doc = cad.new_project()
    spec = SolidFurniture(**values)
    name = build(cad, doc, spec, "Masa")
    objects = parts(doc, name)
    no_shared_wood(objects)
    foot = objects["leg_fl"].Shape.BoundBox
    assert foot.XMin == pytest.approx(spec.leg_box[0] - spec.lean(0.0)[0], abs=1e-6)
    step = Path(cad.export_step(doc, tmp_path / "splay.step"))
    assert step.read_text(encoding="utf-8", errors="replace").count("MANIFOLD_SOLID_BREP") == len(spec.parts())
