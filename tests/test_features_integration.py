"""Real FreeCAD acceptance for fronts, drawers, plinth, projects and migration."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS, PRESETS_BY_KEY
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.cutlist import from_project
from mobilya.services.project import next_position
from tests.helpers import expected_bbox, freecad_run

pytestmark = pytest.mark.integration


def run(cad, code):
    return freecad_run(code)


def assert_matches(model, spec):
    assert model["parameters"] == asdict(spec)
    assert model["part_count"] == len(spec.parts())
    assert model["bbox_mm"] == pytest.approx(expected_bbox(spec), abs=1e-6)
    assert all(p["valid"] and p["solid_count"] == 1 and p["type"] == "Part::Box" for p in model["parts"])
    expected = {p.role: p for p in spec.parts()}
    for part in model["parts"]:
        assert part["size_mm"] == pytest.approx(list(expected[part["role"]].size), abs=1e-6)
        assert part["position_mm"] == pytest.approx(list(expected[part["role"]].position), abs=1e-6)


def test_every_preset_side_by_side_in_one_project(cad, tmp_path):
    doc = cad.new_project()
    models = []
    for preset in PRESETS:
        spec = preset.cabinet()
        placement = next_position(models, spec, preset.elevation)
        name = cad.create_cabinet(doc, spec, preset.title, placement)["name"]
        model = cad.inspect_cabinet(doc, name)
        assert_matches(model, spec)
        assert model["label"] == preset.title
        assert model["placement"] == pytest.approx(placement)
        models.append(model)
    project = cad.inspect_project(doc)
    assert [c["name"] for c in project["cabinets"]] == [m["name"] for m in models]
    rows = from_project(project["cabinets"])
    assert len(rows) == sum(len(p.cabinet().parts()) for p in PRESETS)
    path = cad.export_step(doc, tmp_path / "proje.step")
    assert (tmp_path / "proje.step").stat().st_size > 10000 and path.endswith("proje.step")
    with pytest.raises(FurnitureError, match="zaten var"):
        cad.export_step(doc, tmp_path / "proje.step")


def test_topology_transitions_keep_carcass_identity(cad):
    doc = cad.new_project()
    spec = Cabinet(width=600, height=820)
    name = cad.create_cabinet(doc, spec, "Geçiş")["name"]
    identities = {p["role"]: p["name"] for p in cad.inspect_cabinet(doc, name)["parts"]}
    steps = [
        replace(spec, plinth_height=100, door_count=1, shelf_count=1),
        replace(spec, plinth_height=100, door_count=2, shelf_count=1, drawer_count=1, drawer_height=170,
                drawer_position="top"),
        replace(spec, plinth_height=100, door_count=0, shelf_count=0, drawer_count=4),
        replace(spec, plinth_height=100, door_count=1, shelf_count=2, drawer_count=2, drawer_height=200),
        spec,
    ]
    for step in steps:
        cad.resize_cabinet(doc, name, step)
        model = cad.inspect_cabinet(doc, name)
        assert_matches(model, step)
        for part in model["parts"]:
            if part["role"] in ("left", "right", "bottom", "top", "back"):
                assert part["name"] == identities[part["role"]]
    # Only application transactions are undoable from the app.
    assert cad.history(doc)["can_undo"]
    assert cad.undo(doc) == tr("Resize cabinet") == "Dolabı boyutlandır"
    assert_matches(cad.inspect_cabinet(doc, name), steps[-2])
    assert cad.redo(doc) == tr("Resize cabinet")
    assert_matches(cad.inspect_cabinet(doc, name), spec)
    run(cad, f"d = FreeCAD.getDocument({doc!r})\nd.openTransaction('Kullanıcı düzenlemesi')\n"
             f"d.getObject({name!r}).Label = 'Elle'\nd.commitTransaction()")
    assert not cad.history(doc)["can_undo"]
    with pytest.raises(FurnitureError, match="uygulamaya ait değil"):
        cad.undo(doc)


def test_native_parameters_drive_fronts_and_drawers_without_the_app(cad, tmp_path):
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["kitchen_combo_base"].cabinet(width=800, door_count=2)
    name = cad.create_cabinet(doc, spec, "Parametrik")["name"]
    path = tmp_path / "parametrik.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    restored = cad.inspect_cabinet(reopened, name)
    assert_matches(restored, spec)
    # Edit native properties in FreeCAD: expressions recompute every front and drawer part.
    run(cad, f"d = FreeCAD.getDocument({reopened!r})\np = d.getObject({name!r}).Parameters\n"
             "p.Width = 900\np.DrawerHeight = 200\np.FrontGap = 2\nd.recompute()")
    changed = replace(spec, width=900, drawer_height=200, front_gap=2)
    assert_matches(cad.inspect_cabinet(reopened, name), changed)
    # Save in place goes to the document's own file.
    assert cad.save_in_place(reopened) == str(path)


def test_older_cabinet_without_feature_properties_is_migrated(cad):
    doc = cad.new_project()
    spec = Cabinet()
    name = cad.create_cabinet(doc, spec, "Eski")["name"]
    new_properties = ["PlinthHeight", "PlinthSetback", "DoorCount", "HingeSide", "FrontGap", "FrontThickness",
                      "FrontMaterial", "DrawerCount", "DrawerHeight", "DrawerPosition", "DrawerBoxThickness",
                      "DrawerSlideSetting", "DrawerSlideLength"]
    mirrors = [p for p in new_properties if p not in ("HingeSide", "FrontMaterial", "DrawerPosition",
                                                     "DrawerSlideLength")]
    # Recreate the v0.2 layout: only the original six native properties exist.
    run(cad, f"d = FreeCAD.getDocument({doc!r})\nr = d.getObject({name!r})\n"
             f"for prop in {mirrors!r}:\n    r.setExpression(prop, None)\n    r.removeProperty(prop)\n"
             f"for prop in {new_properties!r}:\n    r.Parameters.removeProperty(prop)\n"
             "for o in r.Group:\n    o.removeProperty('FurnitureGroup')\nd.recompute()")
    assert json.loads(run(cad, f"import json\nprint(json.dumps(len(FreeCAD.getDocument({doc!r})"
                               f".getObject({name!r}).Parameters.PropertiesList)))")) > 0
    assert_matches(cad.inspect_cabinet(doc, name), spec)
    upgraded = replace(spec, plinth_height=80, door_count=2, drawer_count=1, drawer_height=180)
    cad.resize_cabinet(doc, name, upgraded)
    assert_matches(cad.inspect_cabinet(doc, name), upgraded)


def test_delete_cabinet_removes_everything_and_undo_restores(cad):
    doc = cad.new_project()
    keep = cad.create_cabinet(doc, Cabinet(), "Kalan")["name"]
    count = lambda: int(run(cad, f"print(len(FreeCAD.getDocument({doc!r}).Objects))"))
    before = count()
    spec = PRESETS_BY_KEY["nightstand"].cabinet()
    name = cad.create_cabinet(doc, spec, "Silinecek", {"x": 900, "y": 0, "z": 0, "rotation": 90})["name"]
    assert cad.inspect_cabinet(doc, name)["placement"]["rotation"] == pytest.approx(90)
    assert count() > before
    cad.delete_cabinet(doc, name)
    assert count() == before
    assert [c["name"] for c in cad.inspect_project(doc)["cabinets"]] == [keep]
    assert cad.undo(doc) == tr("Delete cabinet")
    assert_matches(cad.inspect_cabinet(doc, name), spec)


def test_fronts_visibility_is_view_only(cad):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, PRESETS_BY_KEY["kitchen_base"].cabinet(), "Görünüm")["name"]
    undo_before = cad.history(doc)
    assert cad.set_fronts_visible(doc, False) == 1
    assert cad.inspect_cabinet(doc, name)["fronts_visible"] is False
    assert cad.history(doc) == undo_before
    cad.set_fronts_visible(doc, True)
    assert cad.inspect_cabinet(doc, name)["fronts_visible"] is True


def test_invalid_spec_is_rejected_before_any_change(cad):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, Cabinet(), "Doğrulama")["name"]
    before = cad.inspect_cabinet(doc, name)
    from mobilya.ui.tasks import run_task
    with pytest.raises((FurnitureError, ValueError), match="otomatik"):
        run_task("update", {"document": doc, "name": name, "spec": {**asdict(Cabinet()), "drawer_count": 2}}, cad)
    assert cad.inspect_cabinet(doc, name) == before


def test_inconsistent_cabinet_does_not_hide_the_project_and_can_be_repaired(cad):
    doc = cad.new_project()
    good = cad.create_cabinet(doc, Cabinet(), "Sağlam")["name"]
    bad = cad.create_cabinet(doc, Cabinet(), "Bozuk", {"x": 800, "y": 0, "z": 0, "rotation": 0})["name"]
    # Topology counts edited natively are not applied by FreeCAD alone.
    run(cad, f"d = FreeCAD.getDocument({doc!r})\nd.getObject({bad!r}).Parameters.ShelfCount = 4\nd.recompute()")
    project = cad.inspect_project(doc)
    assert [c["name"] for c in project["cabinets"]] == [good]
    assert project["errors"][0]["name"] == bad and "Değişiklikleri uygula" in project["errors"][0]["error"]
    cad.resize_cabinet(doc, bad, Cabinet(shelf_count=4), placement={"x": 800, "y": 0, "z": 0, "rotation": 0})
    assert [c["part_count"] for c in cad.inspect_project(doc)["cabinets"]] == [7, 9]


def test_closed_project_document_recovers_in_gui_tasks(cad):
    from mobilya.ui.tasks import run_task
    result = run_task("refresh", {"document": "Mobilya_closed_doc", "name": "Cabinet"}, cad)
    assert result["document"] is None and result["project"] is None
    with pytest.raises(FurnitureError, match="kapatılmış"):
        run_task("update", {"document": "Mobilya_closed_doc", "name": "Cabinet", "spec": asdict(Cabinet())}, cad)


def test_holes_are_cut_into_the_3d_model_without_breaking_parametrics(cad, tmp_path):
    import math
    from mobilya.domain.drilling import drilling_plan
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["kitchen_combo_base"].cabinet(model_holes=True)
    name = cad.create_cabinet(doc, spec, "Delikli")["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, spec)
    plan = drilling_plan(spec)
    assert model["holes"] == {"modelled": True, "expected": True, "stale": False, "drilled_parts": len(plan.roles()),
                              "strays": 0}
    # Door holes never overlap: the removed volume is exactly the drilled cylinders.
    door_holes = plan.for_role("door_1")
    expected = sum(math.pi * (h.diameter / 2) ** 2 * h.depth for h in door_holes)
    volumes = json.loads(run(cad, f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\n"
                              "box = next(c for c in r.Group if c.FurnitureRole == 'door_1')\n"
                              "cut = next(c for c in r.Group if c.FurnitureRole == 'door_1::drilled')\n"
                              "print(json.dumps([box.Shape.Volume, cut.Shape.Volume, box.ViewObject.Visibility, "
                              "cut.ViewObject.Visibility]))"))
    assert volumes[0] - volumes[1] == pytest.approx(expected, rel=1e-6)
    assert volumes[2:] == [False, True]
    # Fronts toggle switches the drilled cut, the hidden panel stays hidden.
    cad.set_fronts_visible(doc, False)
    assert cad.inspect_cabinet(doc, name)["fronts_visible"] is False
    cad.set_fronts_visible(doc, True)
    # STEP holds what is shown: one solid per panel, drilled where drilled.
    path = tmp_path / "delikli.step"
    cad.export_step(doc, path)
    solids = json.loads(run(cad, "import json, Import\nd = FreeCAD.newDocument('StepCheck')\n"
                             f"Import.insert({str(path)!r}, d.Name)\n"
                             "n = sum(len(o.Shape.Solids) for o in d.Objects if o.isDerivedFrom('Part::Feature'))\n"
                             "FreeCAD.closeDocument(d.Name)\nprint(json.dumps(n))"))
    # …plus one solid per fitting (the two bar handles).
    assert model["fittings"]["count"] == 2
    assert solids == model["part_count"] + model["fittings"]["count"]
    # Native edit: panels follow, static holes are reported stale until the app updates them.
    run(cad, f"d = FreeCAD.getDocument({doc!r})\nd.getObject({name!r}).Parameters.Width = 700\nd.recompute()")
    assert cad.inspect_cabinet(doc, name)["holes"]["stale"] is True
    wider = replace(spec, width=700)
    cad.resize_cabinet(doc, name, wider)
    assert cad.inspect_cabinet(doc, name)["holes"]["stale"] is False
    # Switching holes off restores every panel; undo brings the holes back.
    cad.resize_cabinet(doc, name, replace(wider, model_holes=False))
    off = cad.inspect_cabinet(doc, name)
    assert off["holes"]["modelled"] is False and off["part_count"] == model["part_count"]
    visible = json.loads(run(cad, f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\n"
                              "print(json.dumps([len(r.Group), sum(1 for c in r.Group if c.ViewObject.Visibility)]))"))
    assert visible == [model["part_count"] + model["fittings"]["count"]] * 2
    assert cad.undo(doc) == tr("Resize cabinet")
    assert cad.inspect_cabinet(doc, name)["holes"]["modelled"] is True


def test_drilling_options_round_trip_through_freecad(cad, tmp_path):
    doc = cad.new_project()
    spec = Cabinet(connector="confirmat", shelf_support="fixed", shelf_pin_steps=0, handle_spacing=0,
                   door_count=1, model_holes=True)
    name = cad.create_cabinet(doc, spec, "Konfirmat")["name"]
    path = tmp_path / "konfirmat.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    restored = cad.inspect_cabinet(reopened, name)
    assert_matches(restored, spec)
    assert restored["holes"]["modelled"] and not restored["holes"]["stale"]


def test_every_preset_and_connector_drills_cleanly_in_3d(cad):
    """Strict check on create: each drilled panel stays ONE valid solid and loses material."""
    from mobilya.domain.drilling import CONNECTORS, drilling_plan
    doc = cad.new_project()
    for row, preset in enumerate(PRESETS):          # a row each: one long row would pass the ±100 m of a position
        x = 0.0
        for connector in CONNECTORS:
            spec = preset.cabinet(connector=connector, model_holes=True)
            name = cad.create_cabinet(doc, spec, f"{preset.key}-{connector}",
                                      {"x": x, "y": 1500.0 * row, "z": preset.elevation, "rotation": 0})["name"]
            x += spec.width + 50
            status = cad.inspect_cabinet(doc, name)["holes"]
            assert status["modelled"] and not status["stale"], (preset.key, connector)
            assert status["drilled_parts"] == len(drilling_plan(spec, preset.elevation).roles())


def test_undo_names_are_shown_in_the_interface_language(cad):
    doc = cad.new_project()
    cad.create_cabinet(doc, Cabinet(), "Dil")
    assert run(cad, f"print(FreeCAD.getDocument({doc!r}).UndoNames[0])") == "Dolap oluştur"
    assert cad.history(doc)["can_undo"]
