"""Real FreeCAD 1.0 interface (November 2026): FreeCAD's own selection with a picked point on a chamfer opens it in
"This part" to change; the operation being set is drawn over the model and never into the document; a click on a
shelf pin hole opens its card."""
import pytest

from tests.test_stage_bp2_integration import (  # noqa: F401 (fixtures)
    click, click_in_view, documents, gui, new_cabinet, settle, shown, state, world,
)

pytestmark = pytest.mark.integration


def test_a_click_on_a_chamfer_opens_it_and_the_preview_stays_out_of_the_document(gui, documents):
    from mobilya.ui import operation_view
    app = gui.app()
    doc, root = new_cabinet(app)
    assert app.show_part_page(["left"])
    assert app.change_parts([("left", "ops", "chamfer face=A edge=L1 width=4")])
    settle()
    before = state(doc)
    # The left side's chamfer: its outer face (X-) at the front edge (Y-), 300 mm up.
    click_in_view(doc, root, shown(root, "left"), world(1.5, 1.5, 300))
    settle()
    page = app.part_page
    assert app.part_page_open() and page.operations_box is not None and page.operations_box.editing == 0
    page.operations_box.boxes["width"].setValue(6)
    settle(0.2)
    assert operation_view.info() == {"faces": 5, "drawn": True}
    import FreeCADGui
    graph = FreeCADGui.getDocument(doc.Name).activeView().getSceneGraph()
    assert graph.findChild(operation_view._state["node"]) >= 0
    assert state(doc) == before                                       # the preview made nothing, no Undo step
    click(page.operations_box.add_button)                             # "Apply the change": one Undo step
    settle()
    assert doc.UndoCount == before[1] + 1
    model = next(c for c in app.project["cabinets"] if c["name"] == root.Name)
    assert {(o["role"], o["key"]): o["value"] for o in model["parameters"]["overrides"]}[("left", "ops")] == \
        "chamfer face=A edge=L1 width=6"
    assert not operation_view.info()["drawn"]                         # the page was built again: no preview
    # A shelf pin hole of the left side's inner face (X+, 37 mm from the front): its card.
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.drilling import drilling_plan
    spec = Cabinet(**model["parameters"])
    pin = sorted((h for h in drilling_plan(spec).holes if h.role == "left" and h.purpose == "shelf_pin"),
                 key=lambda h: h.origin)[0]
    part = next(p for p in spec.parts() if p.role == "left")
    click_in_view(doc, root, shown(root, "left"), world(part.position[0] + 18 - 5, part.position[1] + 37 + 2.5,
                                                        part.position[2] + pin.origin[2]))
    settle()
    assert page.hole_card is not None and page.hole_card.spot.purpose == "shelf_pin"
    click(page.hole_card.close_button)
    settle(0.2)
    assert page.hole_card is None
    # A click on the plain inner face by the back edge: the machining form takes that face and edge.
    click_in_view(doc, root, shown(root, "left"), world(part.position[0] + 18, part.position[1] + 540,
                                                        part.position[2] + 400))
    settle()
    box = page.operations_box
    assert (box.face.currentData(), box.edge.currentData()) == ("B", "L2") and not box.spot_label.isHidden()
    app.close_part_page()
    operation_view.clear()
