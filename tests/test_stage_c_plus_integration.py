"""Real FreeCAD acceptance for stage C+: drawer bays, worktop cut-outs and joints, L shelf cleats, left-corner runs."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.layout import worktop_joints, worktop_pieces
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services.cutlist import from_project
from mobilya.services.project import next_position
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches
from tests.test_stage_c_integration import build

pytestmark = pytest.mark.integration

BASE = dict(height=820, depth=560, plinth_height=100)
WORKTOP = dict(BASE, worktop_thickness=38)


def test_drawers_in_chosen_bays_build_and_drill_in_freecad(cad):
    doc = cad.new_project()
    specs = [Cabinet(width=1500, partition_count=2, drawer_count=3, shelf_count=1, door_count=1, drawer_bays=(2,),
                     model_holes=True, **BASE),
             Cabinet(width=1500, partition_count=2, drawer_count=1, drawer_height=170, drawer_position="top",
                     shelf_count=1, door_count=2, drawer_bays=(1, 3), handle_type="push", connector="dowel", **BASE)]
    x = 0.0
    for index, spec in enumerate(specs):
        name, model = build(cad, doc, spec, f"Bölmeli {index + 1}", {"x": x, "y": 0, "z": 0, "rotation": 0})
        x += spec.width + 300
        if spec.model_holes:
            assert model["holes"]["modelled"] and model["holes"]["drilled_parts"] == len(drilling_plan(spec).roles())
    # Changing the drawer bays keeps the carcass objects and undoes in one step.
    first = cad.inspect_project(doc)["cabinets"][0]
    identities = {p["role"]: p["name"] for p in first["parts"]}
    changed = replace(specs[0], drawer_bays=(1, 2))
    cad.resize_cabinet(doc, first["name"], changed, placement=first["placement"])
    model = cad.inspect_cabinet(doc, first["name"])
    assert_matches(model, changed)
    assert all(identities[p["role"]] == p["name"] for p in model["parts"] if p["role"] in ("left", "partition_1"))
    cad.undo(doc)
    assert_matches(cad.inspect_cabinet(doc, first["name"]), specs[0])


def test_long_kitchen_run_with_sink_and_hob_is_split_and_cut_in_3d(cad, tmp_path):
    doc = cad.new_project()
    specs = [Cabinet(width=600, door_count=1, **WORKTOP),
             Cabinet(width=800, door_count=2, cutout="sink", **WORKTOP),
             Cabinet(width=900, drawer_count=3, shelf_count=0, cutout="hob", cutout_width=560, cutout_depth=490,
                     **WORKTOP),
             Cabinet(width=1200, door_count=2, partition_count=1, **WORKTOP),
             Cabinet(width=900, door_count=2, **WORKTOP), Cabinet(width=900, door_count=2, **WORKTOP)]
    models = []
    for index, spec in enumerate(specs):
        placement = next_position(models, spec, 0.0)
        name, model = build(cad, doc, spec, f"Tezgâh {index + 1}", placement)
        models.append(model)
    project = cad.inspect_project(doc)
    pieces = worktop_pieces(project["cabinets"])
    assert len(pieces) == 2 and all(p.length <= 4080 for p in pieces)
    assert project["worktops_stale"] is False
    found = {w["role"]: w for w in project["worktops"]}
    for piece in pieces:
        report = found[piece.role]
        assert report["size_mm"] == pytest.approx(list(piece.size), abs=1e-6)
        assert report["cut"] == bool(piece.cutouts) and report["cut_valid"]
    # The cut-outs take exactly their boxes out of the board.
    with_cuts = next(p for p in pieces if p.cutouts)
    removed = sum((c.x1 - c.x0) * (c.y1 - c.y0) * with_cuts.thickness for c in with_cuts.cutouts)
    volumes = json.loads(freecad_run(
        f"import json\nd = FreeCAD.getDocument({doc!r})\n"
        f"box = next(o for o in d.Objects if getattr(o, 'FurnitureRole', '') == {with_cuts.role!r})\n"
        f"cut = next(o for o in d.Objects if getattr(o, 'FurnitureRole', '') == {with_cuts.role + '::cut'!r})\n"
        "print(json.dumps([box.Shape.Volume - cut.Shape.Volume, len(cut.Shape.Solids), box.ViewObject.Visibility,\n"
        "                  cut.ViewObject.Visibility]))"))
    assert volumes[0] == pytest.approx(removed, rel=1e-6) and volumes[1] == 1 and volumes[2:] == [False, True]
    rows = [r for r in from_project(project["cabinets"], project["worktops"]) if r.group == "worktop"]
    assert sorted(r.length for r in rows) == sorted(p.length for p in pieces)
    assert len(worktop_joints(pieces)) == 1
    path = tmp_path / "uzun.step"
    cad.export_step(doc, path)
    solids = json.loads(freecad_run("import json, Import\nd = FreeCAD.newDocument('StepCplus')\n"
                                    f"Import.insert({str(path)!r}, d.Name)\n"
                                    "n = sum(len(o.Shape.Solids) for o in d.Objects "
                                    "if o.isDerivedFrom('Part::Feature'))\n"
                                    "FreeCAD.closeDocument(d.Name)\nprint(json.dumps(n))"))
    assert solids == sum(m["part_count"] + m["fittings"]["count"] for m in project["cabinets"]) + len(pieces)
    # Moving the hob changes only the cut-outs; Undo restores them.
    hob = project["cabinets"][2]
    cad.resize_cabinet(doc, hob["name"], replace(specs[2], cutout="none"), placement=hob["placement"])
    assert sum(w["cut"] for w in cad.inspect_project(doc)["worktops"]) == 1
    cad.undo(doc)
    assert [w["cut"] for w in cad.inspect_project(doc)["worktops"]] == [w["cut"] for w in project["worktops"]]


def test_l_corner_cleats_and_bi_fold_pilots_in_freecad(cad):
    doc = cad.new_project()
    for index, side in enumerate(("right", "left")):
        spec = PRESETS_BY_KEY["corner_base"].cabinet(corner_side=side, shelf_count=2, model_holes=True)
        name, model = build(cad, doc, spec, f"L {side}", {"x": index * 1500.0, "y": 0, "z": 0, "rotation": 0})
        roles = {p["role"] for p in model["parts"]}
        assert {"shelf_01_cleat", "shelf_02_cleat"} <= roles
        assert "door_1" in drilling_plan(spec).roles() and model["holes"]["stale"] is False


def test_runs_start_on_the_other_wall_of_a_left_corner_in_freecad(cad):
    doc = cad.new_project()
    corner = PRESETS_BY_KEY["corner_base"].cabinet(corner_side="left", worktop_thickness=38)
    specs = [corner, Cabinet(width=600, door_count=1, **WORKTOP), Cabinet(width=600, door_count=1, **WORKTOP),
             Cabinet(width=600, door_count=1, **WORKTOP)]
    models = []
    for index, spec in enumerate(specs):
        placement = next_position(models, spec, 0.0, other_wall=index in (1, 2))
        name, model = build(cad, doc, spec, f"Sol köşe {index + 1}", placement)
        assert model["placement"] == pytest.approx(placement)
        models.append(model)
    assert [round(m["placement"]["rotation"]) for m in models] == [0, 90, 90, 0]
    project = cad.inspect_project(doc)
    assert len(project["worktops"]) == 2 and project["worktops_stale"] is False


def test_stage_c_l_corner_opens_without_cleats_and_upgrades(cad, tmp_path):
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["corner_base"].cabinet(corner_cleats=False)
    name = cad.create_cabinet(doc, spec, "Aşama C köşe")["name"]
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nr = d.getObject({name!r})\n"
                "for prop in ('CornerCleats', 'DrawerBays', 'Cutout', 'CutoutWidth', 'CutoutDepth', "
                "'CutoutPosition'):\n"
                "    if prop in r.PropertiesList:\n        r.setExpression(prop, None)\n        r.removeProperty(prop)\n"
                "    r.Parameters.removeProperty(prop)\nd.recompute()")
    path = tmp_path / "asama_c.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert model["parameters"] == asdict(spec)
    assert_matches(model, spec)
    upgraded = replace(spec, corner_cleats=True)
    cad.resize_cabinet(reopened, name, upgraded)
    assert_matches(cad.inspect_cabinet(reopened, name), upgraded)
