"""Real FreeCAD acceptance for stage C: partitions, corner units, open modules, worktops, grooved backs, fillers."""
from dataclasses import asdict, replace
import json
import math

import pytest

from mobilya.domain.cabinet import CONNECTORS, Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.fittings import fittings
from mobilya.domain.layout import plan_rectangles, worktop_pieces
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services.cutlist import from_model, from_project
from mobilya.services.materials import load_catalog
from mobilya.services.project import analyze, next_position
from tests.helpers import ROOT_CATALOG, freecad_run
from tests.test_features_integration import assert_matches
from tests.test_fronts_integration import assert_fittings

pytestmark = pytest.mark.integration

BASE = dict(height=820, depth=560, plinth_height=100)
STAGE_C_SPECS = {
    "two bays, two doors each": Cabinet(width=1200, height=2000, depth=580, plinth_height=80, partition_count=1,
                                        door_count=2, shelf_count=4),
    "three bays, given widths": Cabinet(width=1500, partition_count=2, bay_widths=(400, 500), door_count=1,
                                        shelf_count=2, connector="confirmat"),
    "shelves per bay": Cabinet(width=1000, height=2000, partition_count=1, bay_shelves=(1, 5), door_count=1,
                               back_type="groove"),
    "bays with drawers on top": Cabinet(width=1000, partition_count=1, drawer_count=1, drawer_height=170,
                                       drawer_position="top", door_count=1, shelf_count=1, connector="dowel", **BASE),
    "chest with two drawer columns": Cabinet(width=1000, height=800, partition_count=1, drawer_count=3,
                                             shelf_count=0, handle_type="profile"),
    "four partitions, fixed shelves": Cabinet(width=2000, height=900, partition_count=4, shelf_count=1,
                                              shelf_support="fixed", connector="pocket"),
    "grooved back, inset doors": Cabinet(width=800, back_type="groove", door_count=2, door_overlay="inset",
                                         shelf_count=2),
    "open shelving on legs": Cabinet(width=900, height=900, back_type="none", shelf_count=2, shelf_support="fixed",
                                     partition_count=1, plinth_height=100, base_type="legs"),
    "L corner right": PRESETS_BY_KEY["corner_base"].cabinet(),
    "L corner left on levellers": PRESETS_BY_KEY["corner_base"].cabinet(corner_side="left", plinth_height=20,
                                                                        base_type="levellers", handle_spacing=0),
    "open L corner wall unit": Cabinet(width=600, corner_width=650, height=720, depth=320, corner_type="l_shape",
                                       door_count=0, shelf_count=2),
    "blind corner left": PRESETS_BY_KEY["blind_corner_base"].cabinet(),
    "blind corner right, grooved": PRESETS_BY_KEY["blind_corner_base"].cabinet(corner_side="right",
                                                                              back_type="groove", filler_left=40),
    "fillers left, right and top": Cabinet(width=600, door_count=1, filler_left=50, filler_right=30, filler_top=150),
    "wardrobe with partition": PRESETS_BY_KEY["wardrobe_partition"].cabinet(),
    "open bookcase": PRESETS_BY_KEY["open_bookcase"].cabinet(),
}


def build(cad, doc: str, spec: Cabinet, label: str, placement: dict | None = None) -> tuple[str, dict]:
    name = cad.create_cabinet(doc, spec, label, placement)["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    assert model["holes"]["stale"] is False and model["fittings"]["stale"] is False
    assert model["fittings"]["count"] == len(fittings(spec, (placement or {}).get("z", 0.0)))
    assert_fittings(doc, name, spec, (placement or {}).get("z", 0.0))
    # The cut list reads the native model: one row per panel, worktops and fittings are not panels.
    assert len(from_model(model)) == len(spec.parts())
    return name, model


def test_every_stage_c_option_builds_in_freecad(cad):
    doc = cad.new_project()
    x = 0.0
    for label, spec in STAGE_C_SPECS.items():
        x += spec.filler_left
        build(cad, doc, spec, label, {"x": x, "y": 0, "z": 0, "rotation": 0})
        x += spec.width + spec.filler_right + 400
    project = cad.inspect_project(doc)
    assert not project["errors"] and len(project["cabinets"]) == len(STAGE_C_SPECS)
    assert project["worktops"] == [] and project["worktops_stale"] is False


@pytest.mark.parametrize("connector", CONNECTORS)
def test_partitions_grooves_and_fillers_are_drilled_in_3d(cad, connector, tmp_path):
    doc = cad.new_project()
    spec = Cabinet(width=1200, height=2000, depth=580, plinth_height=80, partition_count=2, door_count=2,
                   shelf_count=3, back_type="groove", filler_left=40, filler_top=100, connector=connector,
                   model_holes=True)
    name, model = build(cad, doc, spec, f"Delikli {connector}")
    plan = drilling_plan(spec)
    assert model["holes"]["modelled"] and model["holes"]["drilled_parts"] == len(plan.roles())
    assert {"partition_1", "partition_2", "left", "bottom", "top", "filler_left_cleat"} <= set(plan.roles())
    # The grooves take their material out of the sides, bottom and top; every drilled part stays one solid.
    for role in ("left", "right", "bottom", "top"):
        groove = plan.grooves_for(role)[0]
        removed = math.prod(groove.high[i] - groove.low[i] for i in range(3))
        volumes = json.loads(freecad_run(
            f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\n"
            f"box = next(c for c in r.Group if c.FurnitureRole == {role!r})\n"
            f"cut = next(c for c in r.Group if c.FurnitureRole == {role + '::drilled'!r})\n"
            "print(json.dumps([box.Shape.Volume - cut.Shape.Volume, len(cut.Shape.Solids), cut.Shape.isValid()]))"))
        assert volumes[1] == 1 and volumes[2] and volumes[0] >= removed - 1e-3, role
    path = tmp_path / "bolmeli.step"
    cad.export_step(doc, path)
    solids = json.loads(freecad_run("import json, Import\nd = FreeCAD.newDocument('StepCheckC')\n"
                                    f"Import.insert({str(path)!r}, d.Name)\n"
                                    "n = sum(len(o.Shape.Solids) for o in d.Objects "
                                    "if o.isDerivedFrom('Part::Feature'))\n"
                                    "FreeCAD.closeDocument(d.Name)\nprint(json.dumps(n))"))
    assert solids == model["part_count"] + model["fittings"]["count"]


def overlaps(a: tuple, b: tuple) -> bool:
    return min(a[1], b[1]) - max(a[0], b[0]) > 1e-6 and min(a[3], b[3]) - max(a[2], b[2]) > 1e-6


def test_kitchen_run_turns_the_corner_under_one_worktop(cad, tmp_path):
    doc = cad.new_project()
    worktop = dict(worktop_thickness=38, worktop_overhang=20)
    specs = [Cabinet(width=600, door_count=1, shelf_count=1, filler_left=50, **BASE, **worktop),
             Cabinet(width=600, drawer_count=3, shelf_count=0, **BASE, **worktop),
             PRESETS_BY_KEY["corner_base"].cabinet(**worktop),
             Cabinet(width=600, door_count=1, shelf_count=1, **BASE, **worktop),
             Cabinet(width=450, drawer_count=2, shelf_count=0, filler_right=30, **BASE, **worktop)]
    models = []
    for index, spec in enumerate(specs):
        placement = next_position(models, spec, 0.0)
        name, model = build(cad, doc, spec, f"Mutfak {index + 1}", placement)
        assert model["placement"] == pytest.approx(placement)
        models.append(model)
    # Along the back wall first, then rotated along the right-hand wall after the L corner.
    assert [round(m["placement"]["rotation"]) for m in models] == [0, 0, 0, 270, 270]
    assert models[0]["placement"]["x"] == 50 and models[1]["placement"]["x"] == 650
    rectangles = [plan_rectangles(m) for m in models]
    for i, a in enumerate(rectangles):
        for b in rectangles[i + 1:]:
            assert not any(overlaps(r, s) for r in a for s in b)
    project = cad.inspect_project(doc)
    assert project["worktops_stale"] is False
    pieces = worktop_pieces(project["cabinets"])
    assert len(pieces) == 2 and {p.axis for p in pieces} == {"X", "Y"}
    assert [w["role"] for w in project["worktops"]] == [p.role for p in pieces]
    for found, piece in zip(project["worktops"], pieces):
        assert found["valid"] and found["solid_count"] == 1
        assert found["size_mm"] == pytest.approx(list(piece.size), abs=1e-6)
        assert found["position_mm"] == pytest.approx(list(piece.position), abs=1e-6)
    # Back wall: from the wall on the left (filler) to the right-hand wall, 38 mm on top of the carcasses.
    along_x = next(p for p in pieces if p.axis == "X")
    assert along_x.x0 == pytest.approx(0) and along_x.x1 == pytest.approx(50 + 600 + 600 + 900)
    assert along_x.z == pytest.approx(820) and along_x.size[2] == 38
    rows = from_project(project["cabinets"], project["worktops"])
    assert sum(1 for r in rows if r.group == "worktop") == 2
    analysis = analyze(project["cabinets"], load_catalog(ROOT_CATALOG), project["worktops"])
    assert ("Laminat Tezgah", 38.0) in analysis.nesting.sheet_counts()
    path = tmp_path / "mutfak.step"
    cad.export_step(doc, path)
    solids = json.loads(freecad_run("import json, Import\nd = FreeCAD.newDocument('StepKitchen')\n"
                                    f"Import.insert({str(path)!r}, d.Name)\n"
                                    "n = sum(len(o.Shape.Solids) for o in d.Objects "
                                    "if o.isDerivedFrom('Part::Feature'))\n"
                                    "FreeCAD.closeDocument(d.Name)\nprint(json.dumps(n))"))
    assert solids == sum(m["part_count"] + m["fittings"]["count"] for m in project["cabinets"]) + 2
    # Deleting the last cabinet shortens the worktop in the same transaction; Undo brings both back.
    along_y = next(w for w in project["worktops"] if w["role"] == next(p.role for p in pieces if p.axis == "Y"))
    cad.delete_cabinet(doc, models[-1]["name"])
    shorter = cad.inspect_project(doc)
    assert len(shorter["worktops"]) == 2 and shorter["worktops_stale"] is False
    assert next(w for w in shorter["worktops"] if w["role"] == along_y["role"])["size_mm"][1] < along_y["size_mm"][1]
    cad.undo(doc)
    restored = cad.inspect_project(doc)
    assert len(restored["cabinets"]) == 5
    assert [v for w in restored["worktops"] for v in w["size_mm"]] == \
        pytest.approx([v for w in project["worktops"] for v in w["size_mm"]])
    # An edit made directly in FreeCAD leaves the worktop behind until Freeniture updates the cabinet.
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\np = d.getObject({models[1]['name']!r}).Parameters\n"
                "p.Depth = 600\nd.recompute()")
    assert cad.inspect_project(doc)["worktops_stale"] is True
    cad.resize_cabinet(doc, models[1]["name"], specs[1], placement=models[1]["placement"])
    after = cad.inspect_project(doc)
    assert after["worktops_stale"] is False and len(after["worktops"]) == 2


def test_wall_corner_run_turns_without_worktop(cad):
    doc = cad.new_project()
    wall = PRESETS_BY_KEY["kitchen_wall"]
    corner = Cabinet(width=600, corner_width=600, height=720, depth=320, corner_type="l_shape", door_count=2,
                     shelf_count=2)
    models = []
    for index, spec in enumerate([wall.cabinet(), corner, wall.cabinet(), wall.cabinet()]):
        placement = next_position(models, spec, wall.elevation)
        name, model = build(cad, doc, spec, f"Üst {index + 1}", placement)
        models.append(model)
    assert [round(m["placement"]["rotation"]) for m in models] == [0, 0, 270, 270]
    assert all(m["placement"]["z"] == wall.elevation for m in models)
    # Along the right-hand wall the wall cabinets keep their 320 mm depth against the wall line.
    assert models[2]["placement"]["x"] == pytest.approx(600 + 600 - 320)
    assert models[3]["placement"]["y"] == pytest.approx(models[2]["placement"]["y"] - 600)
    assert cad.inspect_project(doc)["worktops"] == []


def test_stage_c_transitions_keep_identities_and_undo(cad):
    doc = cad.new_project()
    spec = Cabinet(width=1000, door_count=1, shelf_count=2, **BASE)
    name = cad.create_cabinet(doc, spec, "Geçişler C")["name"]
    identities = {p["role"]: p["name"] for p in cad.inspect_cabinet(doc, name)["parts"]}
    steps = [replace(spec, partition_count=1),
             replace(spec, partition_count=2, bay_widths=(300, 300), door_count=2),
             replace(spec, partition_count=1, back_type="groove", bay_shelves=(1, 3)),
             replace(spec, back_type="none", shelf_support="fixed", filler_left=40, filler_top=100),
             replace(spec, corner_type="blind", corner_side="left", blind_width=578),
             replace(spec, worktop_thickness=38)]
    for step in steps:
        cad.resize_cabinet(doc, name, step)
        model = cad.inspect_cabinet(doc, name)
        assert_matches(model, step)
        now = {p["role"]: p["name"] for p in model["parts"]}
        for role in ("left", "right", "bottom", "top", "shelf_01", "door_1"):
            if role in now and role in identities:
                assert now[role] == identities[role], role
    assert len(cad.inspect_project(doc)["worktops"]) == 1
    for _ in steps:
        cad.undo(doc)
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    assert cad.inspect_project(doc)["worktops"] == []


def test_stage_b_cabinet_without_stage_c_properties_opens_and_upgrades(cad, tmp_path):
    doc = cad.new_project()
    spec = Cabinet(door_count=1, shelf_count=2, plinth_height=100)
    name = cad.create_cabinet(doc, spec, "Aşama B")["name"]
    new = ["PartitionCount", "BayWidths", "BayShelves", "BackType", "CornerType", "CornerSide", "CornerWidth",
           "BlindWidth", "CornerFiller", "FillerLeft", "FillerRight", "FillerTop", "WorktopThickness",
           "WorktopOverhang", "WorktopMaterial"]
    mirrors = ["PartitionCount", "CornerWidth", "BlindWidth", "CornerFiller", "FillerLeft", "FillerRight",
               "FillerTop", "WorktopThickness", "WorktopOverhang"]
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nr = d.getObject({name!r})\n"
                f"for prop in {mirrors!r}:\n    r.setExpression(prop, None)\n    r.removeProperty(prop)\n"
                f"for prop in {new!r}:\n    r.Parameters.removeProperty(prop)\nd.recompute()")
    path = tmp_path / "asama_b.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert model["parameters"] == asdict(spec)
    assert_matches(model, spec)
    upgraded = replace(spec, partition_count=1, door_count=2, back_type="groove", filler_right=40,
                       worktop_thickness=38)
    cad.resize_cabinet(reopened, name, upgraded)
    after = cad.inspect_cabinet(reopened, name)
    assert_matches(after, upgraded)
    properties = json.loads(freecad_run(f"import json\nr = FreeCAD.getDocument({reopened!r}).getObject({name!r})\n"
                                        "print(json.dumps(r.Parameters.PropertiesList))"))
    assert set(new) <= set(properties)
    assert len(cad.inspect_project(reopened)["worktops"]) == 1
