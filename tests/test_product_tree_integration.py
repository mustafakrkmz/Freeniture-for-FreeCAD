"""Real FreeCAD 1.0 (November 2026): a part clicked in the product tree opens "This part" and is selected in the 3D
view; a board picked in the 3D view is shown in the tree."""
import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_o2_integration import gui, settle, shown  # noqa: F401 - fixtures

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=800, height=1200, depth=560, plinth_height=80, door_count=2, shelf_count=2)


def test_the_product_tree_and_the_3d_view_select_the_same_part(gui):
    FreeCADGui, workbench = gui
    import FreeCAD
    controller = workbench.app()
    controller.new_project()
    controller.form.set_spec(SPEC)
    controller.label_input.setText("Ağaç")
    controller.create_cabinet()
    name = controller.selected
    assert name, controller.log.toPlainText()
    doc = FreeCAD.getDocument(controller.document)
    tree = controller.product_tree
    try:
        controller.show_product_tree(True)
        settle(0.3)
        cabinet = tree.topLevelItem(0)
        assert tree.node_of(cabinet).owner == name and cabinet.childCount() >= 3
        carcass = cabinet.child(0)
        left = next(carcass.child(i) for i in range(carcass.childCount())
                    if tree.node_of(carcass.child(i)).roles == ("left",))
        tree.itemClicked.emit(left, 0)
        settle(0.3)
        assert controller.part_page_open() and controller._part_roles == ("left",)
        picked = {obj.FurnitureRole for obj in FreeCADGui.Selection.getSelection(doc.Name)
                  if hasattr(obj, "FurnitureRole")}
        assert picked == {"left"}
        controller.close_part_page()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, shown(doc, name, "shelf_02").Name)      # picked in 3D
        settle(0.4)
        assert controller.part_page_open() and tree.node_of(tree.currentItem()).roles == ("shelf_02",)
    finally:
        controller.close_part_page()
        controller.show_product_tree(False)
        FreeCAD.closeDocument(doc.Name)
