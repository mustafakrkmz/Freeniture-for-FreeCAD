"""Real FreeCAD acceptance for stage F: a cabinet drilled in 3D for a maker's hinges and runners where its datasheet
says, the hardware list with article numbers, the system's copy kept through save/reopen, one Undo step to choose
hardware for the whole project, and inch mode in the real panel."""
from dataclasses import asdict
import json

import pytest

from mobilya import units
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, hole_signature
from mobilya.i18n import tr
from mobilya.services.materials import Catalog
from mobilya.services.project import analyze
from tests.helpers import freecad_run
from tests.test_features_integration import assert_matches

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=600, height=720, depth=560, door_count=1, drawer_count=1, drawer_height=180,
               drawer_position="top", shelf_count=1, model_holes=True,
               hinge_system="blum_clip_top_blumotion_110_inserta", runner_system="blum_tandem_plus_blumotion_560h")


def _empty_at(doc: str, name: str, points: list[tuple[str, list[float]]]) -> list[list[bool]]:
    """For each (role, cabinet point): [inside the plain board, inside the drilled board]."""
    code = (f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\nout = []\n"
            f"for role, p in {points!r}:\n"
            "    box = next(c for c in r.Group if c.FurnitureRole == role)\n"
            "    cut = next(c for c in r.Group if c.FurnitureRole == role + '::drilled')\n"
            "    v = FreeCAD.Vector(*p)\n"
            "    out.append([box.Shape.isInside(v, 1e-6, True), cut.Shape.isInside(v, 1e-6, True),\n"
            "                cut.Shape.isValid(), len(cut.Shape.Solids)])\n"
            "print(json.dumps(out))")
    return json.loads(freecad_run(code))


def FreeCAD_undo(doc: str) -> int:   # noqa: N802 - how many steps FreeCAD's Undo holds
    return int(freecad_run(f"print(len(FreeCAD.getDocument({doc!r}).UndoNames))"))


def _hole_points(spec: Cabinet, purposes: set[str]) -> list[tuple[str, list[float]]]:
    """A point half way down every hole of these purposes, in cabinet coordinates."""
    parts = {p.role: p for p in spec.parts()}
    result = []
    for hole in drilling_plan(spec).holes:
        if hole.purpose in purposes:
            part = parts[hole.role]
            point = [part.position[i] + hole.origin[i] + hole.direction[i] * hole.depth / 2 for i in range(3)]
            result.append((hole.role, point))
    return result


def test_a_cabinet_is_built_and_drilled_in_3d_where_the_datasheets_say(cad, tmp_path):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Blum")["name"]
    model = cad.inspect_cabinet(doc, name)
    assert_matches(model, SPEC)
    assert model["holes"]["modelled"] and not model["holes"]["stale"]
    native = json.loads(freecad_run(f"import json\nr = FreeCAD.getDocument({doc!r}).getObject({name!r})\n"
                                    "print(json.dumps([r.HoleSignature, r.Parameters.HingeSystem, "
                                    "r.Parameters.RunnerSystem]))"))
    assert native[0] == hole_signature(drilling_plan(SPEC))
    assert json.loads(native[1])["key"] == "blum_clip_top_blumotion_110_inserta"
    assert json.loads(native[2])["key"] == "blum_tandem_plus_blumotion_560h"
    # Cup Ø35 × 13 at 17.5 + 5.5 mm from the edge, its two Ø8 dowels, the plate's Ø5 holes, the runners' rear holes:
    # every one is material in the plain board and empty in the drilled one.
    points = _hole_points(SPEC, {"hinge_cup", "hinge_fixing", "hinge_plate", "slide_rear"})
    assert {role for role, _ in points} >= {"door_1", "left", "drawer_1_side_l", "drawer_1_side_r"}
    found = _empty_at(doc, name, points)
    assert all(plain and not drilled and valid and solids == 1 for plain, drilled, valid, solids in found), found
    # The drawer box is the TANDEM box: inside width − 42, NL − 10 long, the bottom 13 mm up between the walls.
    parts = {p["role"]: p for p in model["parts"]}
    assert parts["drawer_1_front"]["size_mm"][0] == pytest.approx(600 - 36 - 42)
    assert parts["drawer_1_side_l"]["size_mm"][1] == pytest.approx(SPEC.drawer_slide_length_resolved - 10)
    # The hardware list and the cost carry the article numbers.
    project = cad.inspect_project(doc)
    keys = {item.key for item in analyze(project["cabinets"], Catalog()).hardware}
    assert {"blum:71B3590", "blum:173H7100", f"blum:560H{int(SPEC.drawer_slide_length_resolved) // 10:02d}00B"} <= keys
    # Saved and opened again: the cabinet keeps its own copy of the systems and drills the same.
    path = tmp_path / "blum.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    restored = cad.inspect_cabinet(reopened, name)
    assert Cabinet(**restored["parameters"]) == SPEC and not restored["holes"]["stale"]


def test_choosing_hardware_for_the_project_is_one_undo_step(cad):
    from mobilya import api
    doc = cad.new_project()
    plain = Cabinet(width=600, door_count=2, shelf_count=1, model_holes=True)
    first = cad.create_cabinet(doc, plain, "Bir")["name"]
    second = cad.create_cabinet(doc, plain, "İki", {"x": 600, "y": 0, "z": 0, "rotation": 0})["name"]
    session = api.Session(cad, doc)
    before = FreeCAD_undo(doc)
    result = session.execute("hardware_choose", {"all": True, "hinge": "hettich_sensys_8645i_tb45_press"})
    assert sorted(result["changed"]) == sorted([first, second])
    assert cad.history(doc)["undo"] == [tr("Change hardware")] and FreeCAD_undo(doc) == before + 1
    for name in (first, second):
        model = cad.inspect_cabinet(doc, name)
        spec = Cabinet(**model["parameters"])
        assert spec.hinge_system.key == "hettich_sensys_8645i_tb45_press" and not model["holes"]["stale"]
        found = _empty_at(doc, name, _hole_points(spec, {"hinge_fixing"}))
        assert found and all(plain_ and not drilled for plain_, drilled, *_ in found)
    cad.undo(doc)
    assert all(Cabinet(**cad.inspect_cabinet(doc, n)["parameters"]).hinge_system is None for n in (first, second))
    cad.redo(doc)
    assert Cabinet(**cad.inspect_cabinet(doc, first)["parameters"]).hinge_system is not None


@pytest.fixture(scope="module")
def gui():
    FreeCADGui = pytest.importorskip("FreeCADGui", reason="runs inside the FreeCAD GUI")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    FreeCADGui.activateWorkbench("MobilyaWorkbench")
    from mobilya.ui import workbench
    yield workbench
    controller = workbench._state["app"]
    if controller is not None:
        controller._catalog_dirty = False


def test_inch_mode_in_the_real_panel(gui):
    import FreeCAD
    from tests.test_gui_integration import ok, settle
    workbench = gui
    controller = workbench.app()
    try:
        controller.apply_catalogue_choices("in", list(controller.catalog.libraries),
                                           {"hinge": "samet_master_110_48", "runner": ""})
        inches = workbench.app()
        assert inches is not controller and units.unit() == "in"
        assert workbench._state["dock"].widget() is inches.panel
        width = inches.form.inputs["width"]
        width.lineEdit().setText("23 5/8")
        width.interpretText()
        assert width.value() == pytest.approx(600.075, abs=0.02) and width.text() == "23 5/8″"
        assert inches.form.system_key("hinge") == "samet_master_110_48"
        ok(inches, inches.new_project)
        ok(inches, inches.create_cabinet)
        settle()
        spec = Cabinet(**inches._selected_model()["parameters"])
        assert spec.width == pytest.approx(600.075, abs=0.02) and spec.hinge_system.key == "samet_master_110_48"
        cells = [inches.parts_table.item(0, c).text() for c in range(inches.parts_table.columnCount())]
        assert any(c.endswith("″") for c in cells)
        document = inches.document
    finally:
        current = workbench.app()
        current.apply_catalogue_choices("mm", list(current.catalog.libraries), {"hinge": "", "runner": ""})
    assert units.unit() == "mm" and workbench.app().form.inputs["width"].text().endswith("mm")
    FreeCAD.closeDocument(document)
    settle()


@pytest.mark.parametrize("runner", ["hettich_actro_5d_l", "grass_dynapro_40_soft"])
def test_catalogue_runner_holes_are_cut_in_the_carcass_and_the_drawer_back(cad, runner):
    """October 2026: the carcass screws at the catalogue's places and height, and the rear hook hole in the drawer
    back (Hettich, Grass), cut in the 3D boards; every drilled board one valid solid."""
    spec = Cabinet(width=600, height=720, depth=560, door_count=0, drawer_count=2, shelf_count=0, model_holes=True,
                   runner_system=runner)
    doc = cad.new_project()
    name = cad.create_cabinet(doc, spec, "Ray")["name"]
    plan = drilling_plan(spec)
    assert any(h.purpose == "slide_carcass" for h in plan.holes)
    assert {h.role.split("_")[-1] for h in plan.holes if h.purpose == "slide_rear"} == {"back"}
    points = _hole_points(spec, {"slide_carcass", "slide_rear"})
    found = _empty_at(doc, name, points)
    assert found and all(plain and not drilled and valid and solids == 1
                         for plain, drilled, valid, solids in found)
