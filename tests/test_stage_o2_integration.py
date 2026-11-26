"""Real FreeCAD acceptance for stage O2 "click to adjust": a part selected with FreeCADGui.Selection opens "This part"
with the actions of its kind; ▲ moves a shelf one pin row with its holes, one Undo step; several shelves change in one
step; changed parts carry their marks in the tree and in 3D; a native Placement or material edit is offered as a part
exception; everything survives save and reopen."""
from pathlib import Path
from uuid import uuid4

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, hole_signature
from mobilya.domain.overrides import Override
from mobilya.i18n import tr
from mobilya.services import overrides as ov

pytestmark = pytest.mark.integration

TALL = Cabinet(width=800, height=2000, depth=560, plinth_height=80, door_count=2, shelf_count=4, model_holes=True)


def z(spec: Cabinet, role: str) -> float:
    return next(p for p in spec.parts() if p.role == role).position[2]


def objects(doc, name: str) -> dict:
    """Role -> object of a cabinet (boards, drilled cuts '::drilled', fittings '<role>::handle')."""
    return {o.FurnitureRole: o for o in doc.getObject(name).Group}


def shown(doc, name: str, role: str):
    """What the user sees and clicks: the drilled cut of a board, or the board itself (shelves on pins)."""
    found = objects(doc, name)
    return found.get(role + "::drilled", found[role])


# ------------------------------------------------------------------------------------------- CAD layer
def test_native_edits_are_read_from_the_model_and_a_rebuild_puts_them_back_in_one_step(cad):
    import FreeCAD
    doc_name = cad.new_project()
    name = cad.create_cabinet(doc_name, TALL, "Yerinde")["name"]
    doc = FreeCAD.getDocument(doc_name)
    assert cad.inspect_cabinet(doc_name, name)["native_edits"] == []
    parts = objects(doc, name)
    shelf = parts["shelf_02"]
    shelf.setExpression("Placement.Base.z", None)            # what the Placement dialog's "remove expression" does
    shelf.Placement = FreeCAD.Placement(FreeCAD.Vector(shelf.Placement.Base.x, shelf.Placement.Base.y,
                                                       z(TALL, "shelf_02") + 64), FreeCAD.Rotation())
    parts["left"].PanelMaterial = "Meşe"
    handle = parts["door_1::handle"]
    handle.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 40), FreeCAD.Rotation())
    doc.removeObject(parts["door_2::handle"].Name)
    doc.recompute()
    model = cad.inspect_cabinet(doc_name, name)             # reported, no longer an error that hides the cabinet
    edits = {(e["role"], e["what"], e.get("axis", "")): e for e in model["native_edits"]}
    assert edits[("shelf_02", "position", "z")]["value"] == pytest.approx(z(TALL, "shelf_02") + 64, abs=0.1)
    assert edits[("left", "material", "")]["value"] == "Meşe"
    assert edits[("door_1::handle", "position", "z")]["value"] == pytest.approx(40)
    assert ("door_2::handle", "missing", "") in edits
    assert name in [c["name"] for c in cad.inspect_project(doc_name)["cabinets"]]
    undo = len(doc.UndoNames)
    cad.rebuild_cabinet(doc_name, name)
    assert doc.UndoNames[0] == tr("Rebuild cabinet by its rules") and len(doc.UndoNames) == undo + 1
    model = cad.inspect_cabinet(doc_name, name)
    assert model["native_edits"] == [] and not model["holes"]["stale"] and not model["fittings"]["stale"]
    expression = dict(objects(doc, name)["shelf_02"].ExpressionEngine)
    assert any(path.endswith("Placement.Base.z") for path in expression)


def test_marks_in_the_tree_and_in_3d_follow_the_exceptions(cad):
    import FreeCAD
    from mobilya.cad import marks
    doc_name = cad.new_project()
    name = cad.create_cabinet(doc_name, TALL, "İşaret")["name"]
    doc = FreeCAD.getDocument(doc_name)
    plain = {role: o.Label for role, o in objects(doc, name).items()}
    cad.change_parts(doc_name, name, [("shelf_02", "rows", 1), ("door_1", "style", "glass")])
    parts = objects(doc, name)
    assert parts["shelf_02"].Label == plain["shelf_02"] + " ✎"
    assert "shelf_02::drilled" not in parts            # a shelf on pins has no holes of its own
    assert not shown(doc, name, "left").Label.endswith(" ✎") and "✎" not in parts["shelf_03"].Label
    assert shown(doc, name, "door_1_stile_l").Label.endswith(" ✎")
    assert parts["door_1_stile_l"].Label.endswith(" ✎") and not parts["door_2"].Label.endswith(" ✎")
    if FreeCAD.GuiUp:
        assert cad.show_marks(doc_name, True) >= 2
        view = parts["shelf_02"].ViewObject
        assert tuple(view.LineColor)[:3] == pytest.approx(marks.COLOR, abs=0.01)
        assert tuple(parts["shelf_03"].ViewObject.LineColor)[:3] != pytest.approx(marks.COLOR, abs=0.01)
        assert tuple(shown(doc, name, "door_1_stile_l").ViewObject.LineColor)[:3] == pytest.approx(marks.COLOR, abs=0.01)
        assert cad.show_marks(doc_name, False) == 0
        assert tuple(view.LineColor)[:3] != pytest.approx(marks.COLOR, abs=0.01)
    cad.undo(doc_name)                                      # the label mark is part of the change's Undo step
    assert objects(doc, name)["shelf_02"].Label == plain["shelf_02"]


# ------------------------------------------------------------------------------------------- the panel
@pytest.fixture(scope="module")
def gui():
    FreeCADGui = pytest.importorskip("FreeCADGui", reason="runs inside the FreeCAD GUI")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    FreeCADGui.activateWorkbench("MobilyaWorkbench")
    from mobilya.ui import workbench
    yield FreeCADGui, workbench
    controller = workbench._state["app"]
    if controller is not None:
        controller._catalog_dirty = False


def settle(seconds: float = 0.4) -> None:
    from mobilya.ui.qt import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    (loop.exec if hasattr(loop, "exec") else loop.exec_)()


def _project(gui):
    FreeCADGui, workbench = gui
    import FreeCAD
    controller = workbench.app()
    controller.new_project()
    controller.form.set_spec(TALL)
    controller.label_input.setText("Dolap O2")
    controller.create_cabinet()
    assert controller.selected, controller.log.toPlainText()
    return controller, FreeCAD.getDocument(controller.document), controller.selected


def _select(FreeCADGui, doc, *objects_) -> None:
    FreeCADGui.Selection.clearSelection()
    for obj in objects_:
        FreeCADGui.Selection.addSelection(doc.Name, obj.Name)
    settle(0.3)


def test_a_selected_shelf_opens_this_part_and_moves_one_pin_row_with_its_holes(gui):
    FreeCADGui, _ = gui
    controller, doc, name = _project(gui)
    assert not controller.part_hint.isHidden()
    _select(FreeCADGui, doc, shown(doc, name, "shelf_02"))
    assert controller.part_page_open() and controller.part_page.page.roles == ("shelf_02",)
    assert controller.part_page.page.setting("height").step == 32
    undo = len(doc.UndoNames)
    controller.part_page.buttons["up:height"].click()
    assert doc.UndoNames[0] == tr("Change part") and len(doc.UndoNames) == undo + 1
    expected = ov.change(TALL, [("shelf_02", "rows", 1)])
    model = controller._selected_model()
    assert Cabinet(**model["parameters"]).overrides == expected.overrides
    shelf = next(p for p in model["parts"] if p["role"] == "shelf_02")
    assert shelf["position_mm"][2] == pytest.approx(z(TALL, "shelf_02") + 32)
    root = doc.getObject(name)
    assert root.HoleSignature == hole_signature(drilling_plan(expected)) and not model["holes"]["stale"]
    # The pins under the shelf moved with it: the left side's drilled holes are those of the new plan.
    pins = [h for h in drilling_plan(expected).for_role("left") if h.purpose == "shelf_pin"]
    assert pins and pins != [h for h in drilling_plan(TALL).for_role("left") if h.purpose == "shelf_pin"]
    assert controller.part_page_open() and "reset:height" in controller.part_page.buttons
    # The part is selected again in 3D after the change (its drilled cut was made anew).
    assert [o.FurnitureRole for o in FreeCADGui.Selection.getSelection(doc.Name)] == ["shelf_02"]
    FreeCADGui.runCommand("Std_Undo")
    settle(0.6)
    assert Cabinet(**controller._selected_model()["parameters"]).overrides == ()
    assert controller.part_page_open() and "reset:height" not in controller.part_page.buttons
    # A click in the 3D view selects the cabinet's App::Part with the board in its path.
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, name, shown(doc, name, "door_1").Name + ".")
    settle(0.3)
    assert controller.part_page.page.roles == ("door_1",) and controller.part_page.page.kind == "door"
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, name)       # the cabinet itself: back to its steps
    settle(0.3)
    assert not controller.part_page_open()


def test_several_shelves_change_together_and_the_handle_has_its_own_page(gui):
    FreeCADGui, _ = gui
    controller, doc, name = _project(gui)
    _select(FreeCADGui, doc, shown(doc, name, "shelf_01"), shown(doc, name, "shelf_03"))
    assert controller.part_page.page.roles == ("shelf_01", "shelf_03") and controller.part_page.title.text() == "2 raf"
    undo = len(doc.UndoNames)
    controller.part_page.buttons["up:height"].click()
    assert len(doc.UndoNames) == undo + 1
    assert Cabinet(**controller._selected_model()["parameters"]).overrides == (
        Override("shelf_01", "rows", 1), Override("shelf_03", "rows", 1))
    _select(FreeCADGui, doc, objects(doc, name)["door_2::handle"])
    assert controller.part_page.page.kind == "handle"
    controller.part_page.buttons["down:handle_offset"].click()
    assert doc.UndoNames[0] == tr("Change part") and len(doc.UndoNames) == undo + 2
    knob = objects(doc, name)["door_2::handle"]
    assert knob.Label.endswith(" ✎")
    # A hinge on a side that has no upright: refused with the reason, no Undo step.
    _select(FreeCADGui, doc, shown(doc, name, "door_1"))
    controller.part_page.buttons["choice:hinge_side:right"].click()
    assert len(doc.UndoNames) == undo + 2 and "menteşe" in controller.part_page.status.text()


def test_a_native_placement_edit_is_offered_as_an_exception_and_kept_in_one_step(gui, tmp_path):
    FreeCADGui, workbench = gui
    import FreeCAD
    controller, doc, name = _project(gui)
    shelf = objects(doc, name)["shelf_02"]
    rule = z(TALL, "shelf_02")
    # The Placement dialog with the expression removed: the shelf stays where the user put it.
    shelf.setExpression("Placement.Base.z", None)
    base = shelf.Placement.Base
    shelf.Placement = FreeCAD.Placement(FreeCAD.Vector(base.x, base.y, rule + 64), FreeCAD.Rotation())
    doc.recompute()
    settle(0.6)
    box = controller.native_box
    assert not box.isHidden() and box.buttons, controller.log.toPlainText()
    undo = len(doc.UndoNames)
    box.buttons[0].click()
    assert doc.UndoNames[0] == tr("Change part") and len(doc.UndoNames) == undo + 1
    model = controller._selected_model()
    assert Cabinet(**model["parameters"]).overrides == (Override("shelf_02", "rows", 2),)
    assert model["native_edits"] == [] and box.isHidden()
    expression = dict(objects(doc, name)["shelf_02"].ExpressionEngine)
    assert "64" in next(e for p, e in expression.items() if p.endswith("Placement.Base.z")).replace(" ", "")
    # Moved while the expression is still bound: FreeCAD puts it back, the attempt is offered (once).
    shelf = objects(doc, name)["shelf_04"]
    base = shelf.Placement.Base
    shelf.Placement = FreeCAD.Placement(FreeCAD.Vector(base.x, base.y, base.z - 32), FreeCAD.Rotation())
    doc.recompute()
    settle(0.6)
    assert shelf.Placement.Base.z == pytest.approx(z(TALL, "shelf_04"))
    assert not box.isHidden() and box.rebuild_button.isHidden()
    box.buttons[0].click()
    assert Override("shelf_04", "rows", -1) in Cabinet(**controller._selected_model()["parameters"]).overrides
    # A board given another material in the property view.
    objects(doc, name)["left"].PanelMaterial = "Meşe Kaplama"
    doc.recompute()
    settle(0.6)
    assert not box.isHidden()
    box.buttons[0].click()
    assert next(p for p in Cabinet(**controller._selected_model()["parameters"]).parts()
                if p.role == "left").material == "Meşe Kaplama"
    # Everything survives save and reopen: exceptions, marks, the page.
    path = tmp_path / f"o2_{uuid4().hex[:6]}.FCStd"
    controller.save_path(path)
    assert Path(path).is_file()
    reopened = controller.cad.reopen_document(controller.document, path)
    controller.follow_document(reopened)
    settle(0.6)
    doc = FreeCAD.getDocument(reopened)
    assert objects(doc, name)["shelf_02"].Label.endswith(" ✎")
    model = next(c for c in controller.project["cabinets"] if c["name"] == name)
    assert {o.role for o in Cabinet(**model["parameters"]).overrides} == {"left", "shelf_02", "shelf_04"}
    assert model["native_edits"] == []
    _select(FreeCADGui, doc, shown(doc, name, "shelf_02"))
    assert controller.part_page_open() and controller.part_page.page.setting("height").changed
    FreeCAD.closeDocument(reopened)
    settle(0.4)
