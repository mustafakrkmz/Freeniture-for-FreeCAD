"""Real FreeCAD acceptance of the solid-wood quality fixes (October 2026)."""
from pathlib import Path
import re

import pytest

from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY
from tests.test_solid_integration import assert_built, build, parts
from tests.test_stage_dplus_integration import no_shared_wood

pytestmark = pytest.mark.integration


def _step_solids(cad, doc: str, path: Path) -> int:
    step = Path(cad.export_step(doc, path))
    return step.read_text(encoding="utf-8", errors="replace").count("MANIFOLD_SOLID_BREP")


@pytest.mark.parametrize("key, values", [("dining_chair_slats", {}), ("kitchen_chair_rails", {}),
                                         ("armchair_slats", {}), ("armchair_turned", {}),
                                         ("dining_chair_slats", {"joint": "dowel"})])
def test_chair_seats_run_round_the_back_legs_without_shared_wood(cad, key, values, tmp_path):
    """S-F12, S-F2, S-F1: the seat is notched round the back legs and rests on the back seat rail (no open slot), an
    arm chair's seat stops short of the back legs, a dowelled chair has two dowels in its stretchers; every part a
    valid solid of the domain's volume, no two sharing wood, after saving and reopening, in STEP."""
    doc = cad.new_project()
    spec = PRESETS_BY_KEY[key].furniture(**values)
    name = build(cad, doc, spec, key)
    objects = parts(doc, name)
    no_shared_wood(objects)
    seat = [obj.Shape for role, obj in objects.items() if re.fullmatch(r"seat_\d+", role)]
    assert len(seat) == spec.plank_count
    rail = objects["seat_rail_back"].Shape.BoundBox
    assert max(s.BoundBox.YMax for s in seat) == pytest.approx(rail.YMax, abs=1e-6)
    assert min(s.BoundBox.ZMin for s in seat) == pytest.approx(rail.ZMax, abs=1e-6)
    # Between the back legs the seat covers the back seat rail's top: a thin slab above the rail meets the seat over
    # the rail's whole length between the legs.
    import Part
    import FreeCAD
    left, right = objects["back_leg_l"].Shape.BoundBox, objects["back_leg_r"].Shape.BoundBox
    slab = Part.makeBox(right.XMin - left.XMax - 4, rail.YLength, 1.0,
                        FreeCAD.Vector(left.XMax + 2, rail.YMin, rail.ZMax))
    covered = sum(s.common(slab).Volume for s in seat)
    assert covered == pytest.approx(slab.Volume, rel=1e-6)
    if spec.arm_height:
        legs = [objects["back_leg_l"].Shape, objects["back_leg_r"].Shape]
        assert min(s.distToShape(leg)[0] for s in seat for leg in legs) >= 1.0 - 1e-6
    if spec.joint == "dowel":
        assert all(j.count >= 2 for j in spec.joints() if j.kind == "dowel")
    path = Path(cad.save_document(doc, tmp_path / f"{key}.FCStd"))
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_solids(reopened)[0]
    assert SolidFurniture(**model["parameters"]) == spec and not model["stale"]
    assert _step_solids(cad, reopened, tmp_path / f"{key}.step") == len(spec.parts())


def test_a_stretcher_moved_on_a_splayed_table_stays_in_its_legs_in_one_undo_step(cad, tmp_path):
    """S-F6: a stretcher exception on splayed legs is applied before the splay, so its tenons sit in the legs where
    they lean at the new height; one Undo step, Undo and Redo, save and reopen, STEP."""
    import FreeCAD
    from mobilya.cad.solid.shapes import primitive
    from mobilya.domain.solid.hull import intersection_volume
    doc = cad.new_project("Masif")
    spec = SolidFurniture(stretchers="sides", splay_x=8, splay_y=8, leg_size=60, end_overhang=120, overhang=100)
    name = build(cad, doc, spec, "Masa")
    assert cad.change_solid_parts(doc, name, [("stretcher_left", "elevation", 400)])["changed"]
    document = FreeCAD.getDocument(doc)
    assert document.UndoNames[0] == "Parçayı değiştir" and len(document.UndoNames) == 2
    changed = SolidFurniture(**cad.inspect_solids(doc)[0]["parameters"])
    assert [(o.role, o.key, o.value) for o in changed.overrides] == [("stretcher_left", "elevation", 400)]
    objects = assert_built(cad, doc, name, changed)
    no_shared_wood(objects)
    assembly = changed.assembly()
    stretcher = objects["stretcher_left"].Shape
    for host in ("leg_fl", "leg_bl"):
        leg = assembly.part(host)
        solid = primitive(leg.body[0])
        for item in leg.body[1:]:
            solid = solid.fuse(primitive(item))
        joint = next(j for j in assembly.joints if j.rail == "stretcher_left" and j.host == host)
        expected = sum(intersection_volume(t, b) for t in joint.tenons for b in leg.body)
        inside = stretcher.common(solid).Volume              # the stretcher's wood inside the uncut leg: its tenon
        assert inside == pytest.approx(expected, rel=0.01) and inside > 0.8 * sum(t.volume() for t in joint.tenons)
    document.undo()
    document.recompute()
    assert not cad.inspect_solids(doc)[0]["parameters"]["overrides"]
    document.redo()
    document.recompute()
    assert not cad.inspect_solids(doc)[0]["stale"]
    path = Path(cad.save_document(doc, tmp_path / "splay.FCStd"))
    reopened = cad.reopen_document(doc, path)
    assert SolidFurniture(**cad.inspect_solids(reopened)[0]["parameters"]) == changed
    assert _step_solids(cad, reopened, tmp_path / "splay.step") == len(changed.parts())


def test_a_trestle_of_a_wood_the_model_does_not_know_gets_longer_slots(cad, tmp_path):
    """S-F5: the slots in the bearers are cut for the wood of the top; a wood the built-in table does not know gets
    the most mobile one's slots, longer than oak's."""
    doc = cad.new_project()
    oak = PRESETS_BY_KEY["trestle_wedged"].furniture()
    other = PRESETS_BY_KEY["trestle_wedged"].furniture(species="Okaliptüs")
    first = parts(doc, build(cad, doc, oak, "Meşe"))
    second = parts(doc, build(cad, doc, other, "Okaliptüs", 3000))
    assert second["bearer_l"].Shape.Volume < first["bearer_l"].Shape.Volume - 1.0
    assert _step_solids(cad, doc, tmp_path / "trestles.step") == len(oak.parts()) + len(other.parts())


def test_a_chair_built_by_the_earlier_rules_is_rebuilt_once_on_opening(cad, tmp_path):
    """Older files open and upgrade: a chair whose seat was built by the earlier rules (it stopped at the back legs)
    is rebuilt by the current ones in one Undo step when the file is opened; its parts keep their objects."""
    import FreeCAD
    import Part
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["armchair_slats"].furniture()
    name = build(cad, doc, spec, "Sandalye")
    objects = parts(doc, name)
    names = {role: obj.Name for role, obj in objects.items()}
    old = objects["seat_4"]
    box = old.Shape.BoundBox
    old.Shape = Part.makeBox(box.XLength, box.YLength - 45, box.ZLength, FreeCAD.Vector(box.XMin, box.YMin, box.ZMin))
    path = Path(cad.save_document(doc, tmp_path / "eski.FCStd"))
    reopened = cad.reopen_document(doc, path)
    assert cad.upgrade_numbers(reopened)
    document = FreeCAD.getDocument(reopened)
    assert document.UndoNames[0] == "Masif mobilyayı güncelle"
    objects = assert_built(cad, reopened, name, spec)
    assert {role: obj.Name for role, obj in objects.items()} == names
    assert not cad.upgrade_numbers(reopened)              # once: an up-to-date piece is left alone
    document.undo()
    document.recompute()
    assert parts(reopened, name)["seat_4"].Shape.Volume < spec.assembly().part("seat_4").volume() * 0.99
