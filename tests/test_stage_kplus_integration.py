"""Real FreeCAD acceptance for stage K+: islands and peninsulas, mitred worktops on walls at any angle, decor
panels, corner wall units, hood cabinets with their duct, the room's TechDraw page, the panel flow."""
from dataclasses import asdict, replace
import json
import math
import os
import shutil

import pytest

from mobilya.domain.appliances import DEFAULT_APPLIANCES
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import attachment, free_runs
from mobilya.domain.layout import worktop_pieces
from mobilya.domain.room import preset
from mobilya.i18n import tr
from mobilya.services.kitchen import RunStyle, findings, kitchen_template, peninsula_units, placement_for, unit_for
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches
from tests.test_stage_k_integration import undo_names

pytestmark = pytest.mark.integration
TYPES = {a.key: a for a in DEFAULT_APPLIANCES}
STYLE = RunStyle()


def units_on(room, walls, elevation=0.0, make=None, models=None):
    """Kitchen units (spec, label, placement) placed one after the other on the given walls."""
    models = [] if models is None else models
    units = []
    for wall, widths in walls.items():
        for width in widths:
            spec = make(width) if make else STYLE.base(width=width, door_count=1, shelf_count=1)
            placement = placement_for(room, models, spec, elevation, wall)
            label = f"Dolap {len(models) + 1}"
            units.append({"spec": asdict(spec), "label": label, "placement": placement})
            models.append({"name": f"T{len(models)}", "label": label, "parameters": asdict(spec),
                           "placement": placement})
    return units, models


def worktop_report(doc: str) -> dict:
    """role -> (box rotation in degrees, shown object's type, valid, solids, volume) of every worktop."""
    return json.loads(freecad_run(
        f"import json, math\nd = FreeCAD.getDocument({doc!r})\n"
        "root = next(o for o in d.Objects if getattr(o, 'FurnitureKind', '') == 'worktops')\n"
        "out = {}\n"
        "boxes = {o.FurnitureRole: o for o in root.Group if '::' not in o.FurnitureRole}\n"
        "cuts = {o.FurnitureRole[:-5]: o for o in root.Group if o.FurnitureRole.endswith('::cut')}\n"
        "for role, box in boxes.items():\n"
        "    r = box.Placement.Rotation\n"
        "    shown = cuts.get(role, box)\n"
        "    s = shown.Shape\n"
        "    out[role] = [round(math.degrees(r.Angle) * (1 if r.Axis.z >= 0 else -1) % 360, 6), shown.TypeId,\n"
        "                 s.isValid(), len(s.Solids), s.Volume, shown.Name]\n"
        "print(json.dumps(out))"))


def _area(points):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


def step_solids(path) -> int:
    return int(freecad_run(f"import Part\nprint(len(Part.read({str(path)!r}).Solids))"))


def test_a_kitchen_with_an_island_is_one_undo_step_and_reopens(cad, tmp_path):
    doc = cad.new_project()
    room, units = kitchen_template("island_42")
    names = cad.create_kitchen(doc, room.to_json(), units)["names"]
    assert undo_names(doc) == [tr("Create kitchen")]
    project = cad.inspect_project(doc)
    assert project["errors"] == [] and project["worktops_stale"] is False
    for model, unit in zip(project["cabinets"], units):
        assert_matches(model, Cabinet(**unit["spec"]))
    (island,) = free_runs(room, project["cabinets"])
    assert [u.name for u in island.units] == names[-3:]
    roles = {p["role"] for u in island.units for p in next(m for m in project["cabinets"]
                                                           if m["name"] == u.name)["parts"]}
    assert {"end_panel_left", "end_panel_right", "end_panel_back"} <= roles
    assert findings(room, project["cabinets"]) == []
    assert len(project["worktops"]) == 2
    path = tmp_path / "ada.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    again = cad.inspect_project(reopened)
    assert again["errors"] == [] and again["worktops_stale"] is False
    assert [m["parameters"] for m in again["cabinets"]] == [m["parameters"] for m in project["cabinets"]]
    step = tmp_path / "ada.step"
    cad.export_step(reopened, step)
    expected = sum(len(Cabinet(**m["parameters"]).parts()) + m["fittings"]["count"] for m in again["cabinets"]) + 2
    assert step_solids(step) == expected


@pytest.mark.parametrize("angle", [120, 135, 240])
def test_worktops_on_walls_at_an_angle_are_mitred_solids(cad, tmp_path, angle):
    doc = cad.new_project()
    room = preset("l", [3000, 2400])
    room = replace(room, walls=(room.walls[0], replace(room.walls[1], angle=angle)))
    units, models = units_on(room, {1: [600] * 4, 2: [600] * 3})
    cad.create_kitchen(doc, room.to_json(), units)
    project = cad.inspect_project(doc)
    assert project["errors"] == [] and project["worktops_stale"] is False
    pieces = worktop_pieces(project["cabinets"])
    assert len(pieces) == 2 and all(p.framed and p.outline for p in pieces)
    report = worktop_report(doc)
    for piece in pieces:
        rotation, type_id, valid, solids, volume, _ = report[piece.role]
        assert rotation == pytest.approx(piece.angle % 360, abs=1e-6)
        assert type_id == "Part::Cut" and valid and solids == 1
        assert volume == pytest.approx(_area(list(piece.shape())) * piece.thickness, rel=1e-6)
    first, second = (report[p.role][5] for p in pieces)
    touching = freecad_run(f"d = FreeCAD.getDocument({doc!r})\na, b = d.getObject({first!r}).Shape, "
                           f"d.getObject({second!r}).Shape\nprint(round(a.common(b).Volume, 3), "
                           "round(a.distToShape(b)[0], 3))")
    assert touching == "0.0 0.0"                  # the mitre: the two boards meet, they never overlap
    path = tmp_path / "aci.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    assert cad.inspect_project(reopened)["worktops_stale"] is False
    step = tmp_path / "aci.step"
    cad.export_step(reopened, step)
    cabinets = cad.inspect_project(reopened)["cabinets"]
    expected = sum(len(Cabinet(**m["parameters"]).parts()) + m["fittings"]["count"] for m in cabinets) + 2
    assert step_solids(step) == expected


def test_a_peninsula_is_added_in_one_undo_step(cad):
    doc = cad.new_project()
    room = preset("l", [4000, 3000])
    units, models = units_on(room, {1: [600, 600, 600]})
    cad.create_kitchen(doc, room.to_json(), units)
    before = cad.inspect_project(doc)
    added = peninsula_units(room, before["cabinets"], STYLE, 1, 1800)
    cad.create_kitchen(doc, None, added, "Add peninsula")
    assert undo_names(doc)[0] == tr("Add peninsula")
    project = cad.inspect_project(doc)
    assert project["errors"] == [] and project["worktops_stale"] is False
    (run,) = free_runs(room, project["cabinets"])
    assert run.kind == "peninsula" and len(run.units) == 3
    sizes = [v for w in project["worktops"] for v in w["size_mm"][:2]]
    assert sizes == pytest.approx([3118, 598, 916, 1848])
    assert findings(room, project["cabinets"]) == []
    freecad_run(f"FreeCAD.getDocument({doc!r}).undo()")
    undone = cad.inspect_project(doc)
    assert len(undone["cabinets"]) == 3 and len(undone["worktops"]) == 1 and undone["worktops_stale"] is False


@pytest.mark.parametrize("connector", ["minifix", "confirmat", "dowel", "pocket"])
def test_decor_panels_and_the_hood_duct_are_drilled_in_3d(cad, connector):
    doc = cad.new_project()
    specs = [(STYLE.base(width=600, door_count=1, shelf_count=1, end_panel_left=True, end_panel_right=True,
                         end_panel_back=True, worktop_back_overhang=300, connector=connector, model_holes=True), 0.0)]
    hood = unit_for(TYPES["hood_integrated_60"], STYLE, "wall")
    specs.append((replace(hood.spec, connector=connector, model_holes=True), hood.elevation))
    x = 0.0
    for index, (spec, z) in enumerate(specs):
        name = cad.create_cabinet(doc, spec, f"K+ {index + 1}", {"x": x, "y": 0, "z": z, "rotation": 0})["name"]
        x += spec.width + 400
        model = cad.inspect_cabinet(doc, name)
        assert_matches(model, spec)
        assert model["holes"]["stale"] is False
        parts = {p["role"]: p for p in model["parts"]}
        if spec.duct_diameter:
            volume = float(freecad_run(
                f"d = FreeCAD.getDocument({doc!r})\nr = d.getObject({name!r})\n"
                "top = next(o for o in r.Group if getattr(o, 'FurnitureRole', '') == 'top::drilled')\n"
                "print(top.Shape.Volume)"))
            top = next(p for p in Cabinet(**model["parameters"]).parts() if p.role == "top")
            full = top.size[0] * top.size[1] * top.size[2]
            hole = math.pi * ((spec.duct_diameter + 10) / 2) ** 2 * top.size[2]
            assert volume < full - hole * 0.99           # the duct hole (and the connector holes) are cut
        else:
            assert {"end_panel_left", "end_panel_right", "end_panel_back"} <= set(parts)
    assert cad.inspect_project(doc)["errors"] == []


def test_corner_wall_units_turn_the_wall_run_in_freecad(cad):
    doc = cad.new_project()
    room = preset("l", [2400, 2400])
    wall = lambda width: STYLE.wall_unit(width=width, door_count=1, shelf_count=2)   # noqa: E731
    units, models = units_on(room, {1: [600, 600, 600]}, STYLE.wall_elevation, make=wall)
    more, models = units_on(room, {1: [0]}, STYLE.wall_elevation, make=lambda _: STYLE.wall_corner("l_shape"),
                            models=models)
    rest, models = units_on(room, {2: [600, 600]}, STYLE.wall_elevation, make=wall, models=models)
    cad.create_kitchen(doc, room.to_json(), units + more + rest)
    project = cad.inspect_project(doc)
    assert project["errors"] == []
    walls = [attachment(room, m) for m in project["cabinets"]]
    assert [w.wall for w in walls] == [1, 1, 1, 1, 2, 2]
    assert walls[3].end == pytest.approx(2400) and walls[4].offset == pytest.approx(600)


def test_cabinets_of_older_files_open_without_the_kplus_properties(cad, tmp_path):
    doc = cad.new_project()
    spec = STYLE.base(width=800, door_count=2, shelf_count=1)
    name = cad.create_cabinet(doc, spec, "Aşama K dolabı")["name"]
    new = ("EndPanelLeft", "EndPanelRight", "EndPanelBack", "WorktopBackOverhang", "WorktopEndOverhang",
           "DuctDiameter")
    freecad_run(f"d = FreeCAD.getDocument({doc!r})\nr = d.getObject({name!r})\n"
                f"for prop in {new!r}:\n"
                "    if prop in r.PropertiesList:\n        r.setExpression(prop, None)\n        r.removeProperty(prop)\n"
                "    r.Parameters.removeProperty(prop)\nd.recompute()")
    path = tmp_path / "asama_k.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    model = cad.inspect_cabinet(reopened, name)
    assert model["parameters"] == asdict(spec)
    upgraded = replace(spec, end_panel_right=True, end_panel_back=True, worktop_back_overhang=300)
    cad.resize_cabinet(reopened, name, upgraded)
    assert_matches(cad.inspect_cabinet(reopened, name), upgraded)
    assert "EndPanelBack" in freecad_run(f"print(FreeCAD.getDocument({reopened!r}).getObject({name!r})"
                                         ".Parameters.PropertiesList)")


def test_the_room_gets_a_native_techdraw_page(cad, tmp_path):
    pytest.importorskip("TechDraw")
    doc = cad.new_project()
    room, units = kitchen_template("island_42")
    cad.create_kitchen(doc, room.to_json(), units)
    result = cad.create_techdraw(doc, "room", None, "Adalı mutfak", "M1")
    assert result["views"] == 4 and result["scale"] == 50            # plan, walls 1 and 3, the island
    assert undo_names(doc)[0] == tr("Create drawing page")
    values = result["values"]
    assert 4200.0 in values                                           # wall 1 and wall 3 inside lengths
    assert any(abs(v - 1836.0) < 0.5 for v in values)                 # the island with its end panels
    views = json.loads(freecad_run(
        f"import json\nd = FreeCAD.getDocument({doc!r})\np = d.getObject({result['page']!r})\n"
        "print(json.dumps([[v.TypeId, v.Label] for v in p.Views]))"))
    assert sum(1 for t, _ in views if t == "TechDraw::DrawViewPart") == 4
    target = os.environ.get("MOBILYA_RENDER_DIR")
    try:
        import FreeCADGui
        import TechDrawGui
        if FreeCADGui.getMainWindow() is not None:
            pdf = tmp_path / "oda_techdraw.pdf"
            page = freecad_run(f"print(FreeCAD.getDocument({doc!r}).getObject({result['page']!r}).Name)")
            import FreeCAD
            TechDrawGui.exportPageAsPdf(FreeCAD.getDocument(doc).getObject(page), str(pdf))
            assert pdf.stat().st_size > 5000
            if target:
                shutil.copy(pdf, os.path.join(target, "oda_techdraw.pdf"))
    except ImportError:
        pass
    freecad_run(f"FreeCAD.getDocument({doc!r}).undo()")
    assert freecad_run(f"print(FreeCAD.getDocument({doc!r}).getObject({result['page']!r}) is None)") == "True"


def test_a_beginner_builds_the_island_kitchen_in_the_real_panel(cad, tmp_path):
    FreeCADGui = pytest.importorskip("FreeCADGui", reason="runs inside the FreeCAD GUI")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from mobilya.ui.qt import QTest, Qt
    app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=cad)
    try:
        choice = app.types.type_choice
        choice.setCurrentIndex(choice.findData("room"))
        kitchen = app.kitchen
        QTest.mouseClick(kitchen.template_buttons["island_42"], Qt.MouseButton.LeftButton)
        assert " ✓ " in app.log.toPlainText().splitlines()[-1], app.log.toPlainText()
        project = cad.inspect_project(app.document)
        assert project["errors"] == [] and len(project["cabinets"]) == 15
        assert undo_names(app.document) == [tr("Create kitchen")]
        assert kitchen.check_list.item(0).text().startswith("✓"), [f.message for f in kitchen.findings]
        if kitchen.techdraw_button.isEnabled():
            QTest.mouseClick(kitchen.techdraw_button, Qt.MouseButton.LeftButton)
            assert undo_names(app.document)[0] == tr("Create drawing page"), app.log.toPlainText()
        kitchen.export_pdf_path(tmp_path / "ada.pdf")
        assert (tmp_path / "ada.pdf").stat().st_size > 1000
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()
