"""Real FreeCAD 1.0 acceptance for Formniture (November 2026): "This part" of a door opens the Formniture workbench
on it, the design is previewed in the 3D view without touching the document, "Apply" cuts it into the door in one
Undo step and comes back to Freeniture; "Back to Freeniture" changes nothing; a loose door is added in one step."""
import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_bp2_integration import (  # noqa: F401 (fixtures)
    choose, click, documents, gui, settle, state,
)

pytestmark = pytest.mark.integration

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=2, shelf_count=1)


def _cabinet(app):
    import FreeCAD
    choose(app.types.type_choice, "cabinet")
    app.new_project()
    app.form.set_spec(CABINET)
    app.label_input.setText("Formniture")
    app.create_cabinet()
    settle()
    doc = FreeCAD.getDocument(app.document)
    return doc, doc.getObject(app.selected)


def _overrides(app) -> dict:
    model = next(c for c in app.project["cabinets"] if c["name"] == app.selected)
    return {(o["role"], o["key"]): o["value"] for o in model["parameters"]["overrides"]}


def _pick(panel, key: str) -> None:
    from mobilya.ui.qt import Qt
    item = next(panel.catalogue.item(i) for i in range(panel.catalogue.count())
                if panel.catalogue.item(i).data(Qt.ItemDataRole.UserRole + 2) == key)
    panel._picked(item)


def test_edit_in_formniture_apply_and_back(gui, documents):
    import FreeCADGui
    from mobilya.cad import holes
    from formniture.ui import view3d, workbench as formniture
    app = gui.app()
    doc, root = _cabinet(app)
    assert app.show_part_page(["door_1"])
    before = state(doc)
    box = holes.panels(root)["door_1"]
    click(app.part_page.buttons["formniture"])
    settle(0.8)
    assert FreeCADGui.activeWorkbench().name() == "FormnitureWorkbench"
    panel = formniture.panel()
    assert panel.target.role == "door_1" and panel.target.cabinet == root.Name
    _pick(panel, "Arched")
    settle(1.2)                                                     # the debounced 3D preview
    drawn = view3d.info()
    assert drawn["drawn"] and drawn["triangles"] > 100 and drawn["hidden"] == (doc.Name, box.Name)
    assert not box.ViewObject.Visibility                            # the door is hidden under its preview
    assert state(doc) == before                                     # the preview made nothing, no Undo step
    click(panel.apply_button)
    settle(1.0)
    assert FreeCADGui.activeWorkbench().name() == "MobilyaWorkbench"
    assert app.part_page_open() and app.part_page.page.roles == ("door_1",)
    assert "formniture:remove" in app.part_page.buttons
    assert _overrides(app)[("door_1", "design")].startswith("design name=Arched")
    assert doc.UndoCount == before[1] + 1 and not view3d.info()["drawn"]
    cut = holes.drilled(root)["door_1"]
    box = holes.panels(root)["door_1"]
    assert cut.Shape.isValid() and len(cut.Shape.Solids) == 1
    assert cut.Shape.Volume < box.Shape.Volume - 500000             # the panel lowered 5 mm and the V line
    assert cut.ViewObject.Visibility
    # Opened again: the design comes with it; "Back to Freeniture" leaves everything as it was.
    after = state(doc)
    click(app.part_page.buttons["formniture"])
    settle(0.8)
    assert panel.target.text.startswith("design name=Arched") and panel.design.top == "arch"
    click(panel.back_button)
    settle(0.6)
    assert FreeCADGui.activeWorkbench().name() == "MobilyaWorkbench" and state(doc) == after
    assert holes.drilled(root)["door_1"].ViewObject.Visibility
    # Edit ▸ Undo takes the design off in one step.
    doc.undo()
    settle(1.0)
    assert ("door_1", "design") not in _overrides(app)


def test_every_front_and_a_refusal_come_back_with_the_reason(gui, documents):
    import FreeCADGui
    from formniture.ui import workbench as formniture
    app = gui.app()
    doc, root = _cabinet(app)
    assert app.edit_in_formniture("door_2")
    settle(0.8)
    panel = formniture.panel()
    _pick(panel, "Shaker")
    before = state(doc)
    click(panel.all_button)                                         # both doors, one Undo step
    settle(1.0)
    assert FreeCADGui.activeWorkbench().name() == "MobilyaWorkbench"
    overrides = _overrides(app)
    assert overrides[("door_1", "design")] == overrides[("door_2", "design")]
    assert doc.UndoCount == before[1] + 1
    # A pocket over the hinge cups is refused by Freeniture; Formniture stays open with the reason.
    assert app.edit_in_formniture("door_1")
    settle(0.8)
    panel.fields["frame"].setValue(20)
    panel.pass_list.setCurrentRow(0)
    panel.pass_fields["depth"].setValue(8)
    settle(0.3)
    after = state(doc)
    click(panel.apply_button)
    settle(0.8)
    assert FreeCADGui.activeWorkbench().name() == "FormnitureWorkbench"
    assert "Formniture" in panel.status.text() and state(doc) == after
    click(panel.back_button)
    settle(0.5)


def test_a_loose_door_is_added_in_one_step(gui, documents):
    import FreeCAD
    import FreeCADGui
    from formniture.services.session import Target
    from formniture.ui import workbench as formniture
    doc = FreeCAD.newDocument("FormnitureLoose")
    FreeCADGui.activateWorkbench("FormnitureWorkbench")
    settle(0.5)
    panel = formniture.panel()
    panel.set_target(Target())
    _pick(panel, "Cathedral")
    click(panel.loose_button)
    settle(0.8)
    doors = [o for o in doc.Objects if getattr(o, "FormnitureKind", "") == "door"]
    assert len(doors) == 1 and doors[0].Shape.isValid() and len(doors[0].Shape.Solids) == 1
    assert doors[0].Shape.Volume < 446 * 716 * 18 - 300000 and doc.UndoCount == 1
    assert panel.target.loose == doors[0].Name and panel.loose_button.text() != ""
    panel.size_fields[0].setValue(500)
    click(panel.loose_button)                                       # the same door, made anew: one more step
    settle(0.8)
    assert doc.UndoCount == 2 and doors[0].Shape.BoundBox.XLength == pytest.approx(500)
    FreeCADGui.activateWorkbench("MobilyaWorkbench")
    settle(0.4)
