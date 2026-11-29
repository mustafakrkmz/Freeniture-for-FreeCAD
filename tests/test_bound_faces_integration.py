"""Real FreeCAD 1.0: the face-to-face redesign of bound parts (November 2026) — a shoe shelf on the cabinet's bottom
turned 15° about its front edge (a sloping board in its own tilted frame, following the cabinet when it gets wider),
the mouse over the 3D view drawing the board a click would make (Coin nodes, nothing in the document), and binding a
face by clicking the board's own face, then the face below — no button first."""
import math

import pytest

from mobilya.i18n import tr
from tests.test_stage_bp2_integration import (  # noqa: F401 - fixtures
    boards, choose, click, click_in_view, documents, gui, new_cabinet, settle, shown, world,
)

pytestmark = pytest.mark.integration


def _turned_spec(root) -> dict:
    face = {"object": root.Name, "role": "bottom", "side": "+z", "turn": {"edge": "-y", "angle": 15}}
    return {"layout": {"mode": "face", "start": {"face": face, "gap": 100}},
            "a": {"first": {"face": {"object": root.Name, "role": "left", "side": "+x"}},
                  "second": {"face": {"object": root.Name, "role": "right", "side": "-x"}}},
            "b": {"first": {"face": {"object": root.Name, "role": "left", "side": "-y"}, "gap": 20},
                  "second": {"face": {"object": root.Name, "role": "back", "side": "-y"}}},
            "label": "Ayakkabılık rafı"}


def test_a_shelf_on_a_turned_bottom_slopes_and_follows_the_cabinet(gui, documents):
    app = gui.app()
    doc, root = new_cabinet(app)
    choose(app.types.type_choice, "bound")
    steps = doc.UndoCount
    assert app._dispatch("bound_create", {**app._context(), "spec": _turned_spec(root), "label": "Ayakkabılık rafı"})
    settle()
    assert doc.UndoCount == steps + 1
    name = next(m["name"] for m in app.project["bound"] if m.get("label") == "Ayakkabılık rafı")
    part = doc.getObject(name)
    board = boards(doc, name)["bound_1_01"]
    axis = part.Placement.Rotation.multVec(__import__("FreeCAD").Vector(0, 0, 1))
    assert math.degrees(math.acos(axis.z)) == pytest.approx(15.0, abs=1e-6)        # tilted about the front edge
    left, right = shown(root, "left").Shape.BoundBox, shown(root, "right").Shape.BoundBox
    assert board.Length.Value == pytest.approx(right.XMin - left.XMax, abs=1e-6)
    placed = board.Shape.copy()
    placed.Placement = board.getGlobalPlacement()
    bbox = placed.BoundBox
    assert bbox.ZMax - bbox.ZMin > 100                                             # its back is higher than its front
    assert app.hosts(name) == ""                    # in its own turned frame, not one of the cabinet's parts
    # The cabinet 200 mm wider: the sloping shelf follows in the same Undo step.
    choose(app.types.type_choice, "cabinet")
    assert app.selected == root.Name or app.select_cabinet(root.Name)
    app.inputs["width"].setValue(1000)
    app.update_cabinet()
    settle()
    assert boards(doc, name)["bound_1_01"].Length.Value == pytest.approx(964.0, abs=1e-6)


def test_the_mouse_shows_the_board_a_click_would_make(gui, documents):
    from mobilya.ui import bound_hover, bound_view
    app = gui.app()
    doc, root = new_cabinet(app)
    choose(app.types.type_choice, "bound")
    settle()
    assert bound_hover.tracking() == doc.Name                                      # the page follows the mouse
    before = (sorted(o.Name for o in doc.Objects), doc.UndoCount)
    back = shown(root, "back")
    assert bound_hover.owner_role(doc.Name, {"Object": back.Name}) == (root.Name, back.FurnitureRole)
    app.bound.clicks.hovered(world(400, 552, 600), root.Name, "back")
    info = bound_view.hover_info()
    assert info["boards"] == 1 and info["faces"][0][1] == "hover"
    view = __import__("FreeCADGui").getDocument(doc.Name).activeView()
    assert view.getSceneGraph().getByName(bound_view.HOVER_NAME) is not None
    assert (sorted(o.Name for o in doc.Objects), doc.UndoCount) == before          # nothing in the document
    app.bound.clicks.hovered(None)
    assert bound_view.hover_info() == {}
    # The real view: what is under the middle of the window is looked up after the mouse moved there.
    seen = []
    bound_hover.track(doc.Name, lambda *found: seen.append(found))
    view.viewFront()
    view.fitAll()
    settle()
    width, height = view.getSize()
    bound_hover._moved({"Position": (width // 2, height // 2)})
    settle(0.3)
    assert seen and seen[-1][0] is not None and seen[-1][1] == root.Name, seen    # the back, through the open front
    bound_hover.track(doc.Name, app.bound.clicks.hovered)
    choose(app.types.type_choice, "cabinet")
    assert bound_hover.tracking() == ""


def test_a_click_on_the_boards_face_then_on_the_shelf_below_binds_it(gui, documents):
    app = gui.app()
    doc, root = new_cabinet(app)
    choose(app.types.type_choice, "bound")
    bound = app.bound
    clicks, box = bound.clicks, bound.clicks.box
    click_in_view(doc, root, shown(root, "back"), world(400, 552, 600))
    click(box.create_button)
    settle()
    click(app.hosted_page.edit_button)
    settle()
    name = bound.selected
    board = boards(doc, name)["bound_1_01"]
    below = shown(root, "shelf_02").Shape.BoundBox.ZMax
    bottom = board.Shape.BoundBox.ZMin
    steps = doc.UndoCount
    click_in_view(doc, doc.getObject(name), board, world(400, 300, bottom - world(0, 0, 0)[2]))     # its underside
    assert clicks.relating == "reference" and clicks.relation_face == "t1", box.status.text()
    assert doc.UndoCount == steps
    click_in_view(doc, root, shown(root, "shelf_02"), world(400, 300, below - world(0, 0, 0)[2]))
    settle()
    assert not clicks.relating and doc.UndoCount == steps + 1 and doc.UndoNames[0] == tr("Change bound part")
    assert boards(doc, name)["bound_1_01"].Shape.BoundBox.ZMin == pytest.approx(below, abs=1e-6)
