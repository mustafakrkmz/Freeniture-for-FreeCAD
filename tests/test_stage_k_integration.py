"""Real FreeCAD acceptance for stage K: the room, appliance units, kitchens in one step, the panel flow."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya.domain.appliances import DEFAULT_APPLIANCES, appliance_fittings
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import apply_changes, attachment, fit_suggestions
from mobilya.domain.layout import worktop_pieces
from mobilya.domain.room import new_opening, preset
from mobilya.i18n import tr
from mobilya.services.cutlist import from_model, from_project, unit_ids
from mobilya.services.kitchen import RunStyle, findings, kitchen_template, placement_for, room_moves, unit_for
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches
from tests.test_fronts_integration import assert_fittings

pytestmark = pytest.mark.integration
TYPES = {a.key: a for a in DEFAULT_APPLIANCES}


def room_report(doc: str) -> dict:
    return json.loads(freecad_run(
        f"import json\nd = FreeCAD.getDocument({doc!r})\n"
        "r = next(o for o in d.Objects if getattr(o, 'FurnitureKind', '') == 'room')\n"
        "out = {}\n"
        "for o in r.Group:\n"
        "    v = o.ViewObject\n"
        "    out[o.FurnitureRole] = [o.TypeId, o.Shape.isValid(), len(o.Shape.Solids), o.Shape.Volume,\n"
        "                            v.Transparency if v else None, o.FurnitureGroup]\n"
        "print(json.dumps(out))"))


def undo_names(doc: str) -> list[str]:
    return json.loads(freecad_run(f"import json\nprint(json.dumps(list(FreeCAD.getDocument({doc!r}).UndoNames)))"))


def test_walls_are_native_see_through_solids_with_real_openings(cad, tmp_path):
    from mobilya.cad.room import expected_volume
    doc = cad.new_project()
    room = preset("l", [3000, 2400])
    for kind, wall, values in (("window", 2, {}), ("door", 1, {"position": 100, "width": 800}),
                               ("niche", 1, {"position": 1500}), ("column", 2, {"position": 0, "width": 300}),
                               ("boxout", 1, {"position": 2600, "width": 300, "height": 400, "elevation": 0}),
                               ("socket", 1, {"position": 1200, "elevation": 1100}), ("gas", 2, {})):
        room = room.with_opening(new_opening(room, kind, wall, **values))
    cad.create_room(doc, room.to_json())
    report = room_report(doc)
    assert set(report) == {"wall_1", "wall_2", "opening_4", "opening_5", "opening_6", "opening_7"}
    for number in (1, 2):
        type_id, valid, solids, volume, transparency, group = report[f"wall_{number}"]
        assert type_id == "Part::Feature" and valid and solids == 1 and group == "wall"
        assert volume == pytest.approx(expected_volume(room, number), rel=1e-6)
        assert transparency == 60
    assert report["opening_4"][3] == pytest.approx(300 * 300 * 2600, rel=1e-6)     # column to the ceiling
    assert undo_names(doc)[0] == tr("Create room")
    # Saved and opened again it is the same room, readable without the add-on (plain solids and JSON).
    path = tmp_path / "oda.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    info = cad.inspect_room(reopened)
    assert info["stale"] is False and info["spec"] == room.to_json()
    # A change is one Undo step; deleting keeps nothing behind; Undo brings it back.
    changed = room.without_opening(1)
    cad.update_room(reopened, changed.to_json())
    assert undo_names(reopened)[0] == tr("Change room")
    freecad_run(f"FreeCAD.getDocument({reopened!r}).undo()")
    assert cad.inspect_room(reopened)["spec"] == room.to_json()
    cad.delete_room(reopened)
    assert cad.inspect_room(reopened) is None
    assert freecad_run(f"print(len(FreeCAD.getDocument({reopened!r}).Objects))") == "0"
    freecad_run(f"FreeCAD.getDocument({reopened!r}).undo()")
    assert cad.inspect_room(reopened)["stale"] is False


def test_editing_the_room_json_in_freecad_marks_it_stale(cad):
    doc = cad.new_project()
    cad.create_room(doc, preset("single").to_json())
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\n"
                "p = next(o for o in d.Objects if getattr(o, 'FurnitureKind', '') == 'room_parameters')\n"
                "p.RoomSpec = p.RoomSpec.replace('3600.0', '3700.0')\nd.recompute()")
    assert cad.inspect_room(doc)["stale"] is True


@pytest.mark.parametrize("connector", ["minifix", "confirmat", "dowel", "pocket"])
def test_appliance_cabinets_and_slots_build_and_drill_in_3d(cad, connector):
    doc = cad.new_project()
    style = RunStyle()
    units = [unit_for(TYPES["oven_60"], style, "base"), unit_for(TYPES["oven_60"], style, "tall"),
             unit_for(TYPES["fridge_builtin_178"], style), unit_for(TYPES["hood_integrated_60"], style),
             unit_for(TYPES["dishwasher_60_integrated"], style), unit_for(TYPES["washer_60"], style),
             unit_for(TYPES["fridge_free_60"], style), unit_for(TYPES["hood_chimney_90"], style)]
    two = replace(units[1].spec, niche_heights=(600, 380), niche_appliances="oven_60;microwave_38", shelf_count=0)
    fridge_freezer = replace(units[2].spec, niche_split=700, handle_spacing=96)
    specs = [(u.spec, u.elevation) for u in units] + [(two, 0.0), (fridge_freezer, 0.0)]
    x = 0.0
    for index, (spec, z) in enumerate(specs):
        spec = replace(spec, connector=connector, model_holes=not spec.is_gap)
        name = cad.create_cabinet(doc, spec, f"Cihaz {index + 1}", {"x": x, "y": 0, "z": z, "rotation": 0})["name"]
        x += spec.width + 200
        model = cad.inspect_cabinet(doc, name)
        assert_matches(model, spec)
        assert model["holes"]["stale"] is False and model["fittings"]["stale"] is False
        found = assert_fittings(doc, name, spec, z)
        stand_ins = [key for key in found if key.endswith("::appliance")]
        assert len(stand_ins) == len(appliance_fittings(spec)) >= 1
        # The appliances are not panels: the cut list has exactly the unit's panels.
        assert len(from_model(model)) == len(spec.parts())
    project = cad.inspect_project(doc)
    assert project["errors"] == []


def test_a_whole_kitchen_is_one_undo_step_with_the_worktop_over_the_dishwasher(cad, tmp_path):
    doc = cad.new_project()
    room, units = kitchen_template("straight_36")
    names = cad.create_kitchen(doc, room.to_json(), units)["names"]
    assert len(names) == len(units) == 10
    assert undo_names(doc) == [tr("Create kitchen")]
    project = cad.inspect_project(doc)
    assert project["errors"] == [] and project["worktops_stale"] is False
    for model, unit in zip(project["cabinets"], units):
        assert model["parameters"] == unit["spec"] and model["placement"] == pytest.approx(unit["placement"])
    (piece,) = worktop_pieces(project["cabinets"])
    assert piece.length == 3000 and any("Bulaşık" in c for c in piece.cabinets) and len(piece.cutouts) == 2
    assert [w["role"] for w in project["worktops"]] == ["worktop_1"]
    assert findings(cad.inspect_room(doc) and room, project["cabinets"]) == []
    # The decor panel of the dishwasher is a cut-list part with its own ID; the appliances are not.
    rows = from_project(project["cabinets"], project["worktops"], "M1")
    units_ = unit_ids(project["cabinets"], "M1")
    dishwasher = next(m for m in project["cabinets"] if Cabinet(**m["parameters"]).appliance)
    panel = next(r for r in rows if r.role == "appliance_front")
    assert panel.part_id == f"{units_[dishwasher['name']]}-86" and panel.length == 717
    assert all("stand-in" not in r.part_name and "yer tutucu" not in r.part_name for r in rows)
    # STEP has the grey stand-ins: every shown object of every cabinet plus the worktop.
    path = tmp_path / "mutfak.step"
    cad.export_step(doc, path)
    solids = freecad_run(f"import Part\nprint(len(Part.read({str(path)!r}).Solids))")
    expected = sum(len(Cabinet(**m["parameters"]).parts()) + m["fittings"]["count"] for m in project["cabinets"]) + 1
    assert int(solids) == expected
    freecad_run(f"FreeCAD.getDocument({doc!r}).undo()")
    after = cad.inspect_project(doc)
    assert after["cabinets"] == [] and cad.inspect_room(doc) is None and after["worktops"] == []


def test_changing_the_room_moves_its_cabinets_in_the_same_undo_step(cad):
    doc = cad.new_project()
    room, units = kitchen_template("l_30_23")
    cad.create_kitchen(doc, room.to_json(), units)
    before = cad.inspect_project(doc)["cabinets"]
    longer = replace(room, walls=(replace(room.walls[0], length=3300), room.walls[1]))
    moves = room_moves(room, longer, before)
    # Quality round (U4): the L corner unit keeps its corner, so wall 1's run moves with it (the 300 mm open at the
    # fridge, against the wall); the sink, the dishwasher and the wall cabinets of wall 2 follow the corner.
    assert len(moves) == len(before) == 13
    cad.update_room(doc, longer.to_json(), moves)
    after = cad.inspect_project(doc)
    assert all(attachment(longer, m) is not None for m in after["cabinets"])
    assert after["worktops_stale"] is False
    assert undo_names(doc)[0] == tr("Change room")
    freecad_run(f"FreeCAD.getDocument({doc!r}).undo()")
    undone = cad.inspect_project(doc)["cabinets"]
    assert [m["placement"] for m in undone] == pytest.approx([m["placement"] for m in before])


def test_fit_to_wall_changes_fillers_in_one_transaction(cad):
    doc = cad.new_project()
    room = preset("single", [1837])
    cad.create_room(doc, room.to_json())
    style = RunStyle()
    models = []
    for index in range(3):
        spec = style.base(width=600, door_count=1, shelf_count=1)
        placement = placement_for(room, models, spec, 0.0)
        name = cad.create_cabinet(doc, spec, f"Alt {index + 1}", placement)["name"]
        models.append(cad.inspect_cabinet(doc, name))
    (finding,) = fit_suggestions(room, models)
    changed = apply_changes(models, finding.changes)
    cad.change_units(doc, [{"name": m["name"], "spec": p, "placement": pl} for m, p, pl in changed])
    assert undo_names(doc)[0] == tr("Fit run to wall")
    model = cad.inspect_cabinet(doc, models[2]["name"])
    assert model["parameters"]["filler_right"] == 37
    assert fit_suggestions(room, cad.inspect_project(doc)["cabinets"]) == []


def test_cabinets_of_older_files_open_without_the_kitchen_properties(cad, tmp_path):
    doc = cad.new_project()
    spec = Cabinet(width=800, height=820, depth=560, plinth_height=100, door_count=2, worktop_thickness=38,
                   cutout="sink")
    name = cad.create_cabinet(doc, spec, "Aşama E dolabı")["name"]
    kitchen = ("UnitType", "Appliance", "ApplianceSize", "NicheHeights", "NicheBottom", "NicheFront", "NicheSplit",
               "NicheAppliances", "CutoutAppliance")
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nr = d.getObject({name!r})\n"
                f"for prop in {kitchen!r}:\n"
                "    if prop in r.PropertiesList:\n        r.setExpression(prop, None)\n        r.removeProperty(prop)\n"
                "    r.Parameters.removeProperty(prop)\nd.recompute()")
    path = tmp_path / "asama_e.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert model["parameters"] == asdict(spec) and model["fittings"]["stale"] is False
    assert cad.inspect_room(reopened) is None
    upgraded = replace(spec, cutout_appliance="sink_single", cutout_width=560, cutout_depth=460)
    cad.resize_cabinet(reopened, name, upgraded)
    assert_matches(cad.inspect_cabinet(reopened, name), upgraded)
    assert "CutoutAppliance" in freecad_run(f"print(FreeCAD.getDocument({reopened!r}).getObject({name!r})"
                                            ".Parameters.PropertiesList)")


def test_a_beginner_plans_a_kitchen_in_the_real_panel(cad, tmp_path):
    FreeCADGui = pytest.importorskip("FreeCADGui", reason="runs inside the FreeCAD GUI")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from mobilya.ui.qt import QTest, Qt
    app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=cad)
    try:
        choice = app.solid.type_choice
        choice.setCurrentIndex(choice.findData("room"))
        kitchen = app.kitchen
        kitchen.shape.setCurrentIndex(kitchen.shape.findData("l"))
        kitchen.wall_rows[0][0].box.setValue(3000)
        kitchen.wall_rows[1][0].box.setValue(2400)
        QTest.mouseClick(kitchen.room_button, Qt.MouseButton.LeftButton)
        assert kitchen.room() is not None, app.log.toPlainText()
        kitchen.opening_wall.setCurrentIndex(kitchen.opening_wall.findData(2))
        QTest.mouseClick(kitchen.add_buttons["window"], Qt.MouseButton.LeftButton)
        for kind in ("fridge", "dishwasher", "oven", "hob", "sink"):
            kitchen.kind_buttons[kind].click()
            if kind == "fridge":
                kitchen.type_choice.setCurrentIndex(kitchen.type_choice.findData("fridge_builtin_178"))
            QTest.mouseClick(kitchen.add_appliance_button, Qt.MouseButton.LeftButton)
            assert " ✓ " in app.log.toPlainText().splitlines()[-1], app.log.toPlainText()
        project = cad.inspect_project(app.document)
        assert len(project["cabinets"]) == 4 and project["errors"] == []
        room = kitchen.room()
        assert all(attachment(room, m) is not None for m in project["cabinets"])
        names = undo_names(app.document)
        assert names[:4] == [tr("Create cabinet"), tr("Resize cabinet"), tr("Create cabinet"), tr("Create cabinet")]
        kitchen.export_pdf_path(tmp_path / "oda.pdf")
        assert (tmp_path / "oda.pdf").stat().st_size > 1000
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()
