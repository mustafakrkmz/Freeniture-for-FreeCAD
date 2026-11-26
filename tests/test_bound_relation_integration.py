"""Real FreeCAD 1.0: a new relation by FreeCAD's own selection — the shelf's underside, then the top of the shelf below
(the cabinet away from the origin): the shelf lies on it, one Undo step."""
import pytest

from mobilya.i18n import tr
from tests.test_stage_bp2_integration import (  # noqa: F401 - fixtures
    boards, choose, click, click_in_view, documents, gui, new_cabinet, settle, shown, world,
)

pytestmark = pytest.mark.integration


def test_new_relation_by_clicking_in_freecad(gui, documents):
    app = gui.app()
    doc, root = new_cabinet(app)
    choose(app.solid.type_choice, "bound")
    bound = app.bound
    clicks, box = bound.clicks, bound.clicks.box
    click_in_view(doc, root, shown(root, "back"), world(400, 552, 600))
    click(box.create_button)
    settle()
    click(app.hosted_page.edit_button)        # made in the cabinet, one of its parts: its place on request
    settle()
    name = bound.selected
    board = boards(doc, name)["bound_1_01"]
    below = shown(root, "shelf_02").Shape.BoundBox.ZMax
    bottom = board.Shape.BoundBox.ZMin
    assert bottom > below + 1
    steps = doc.UndoCount
    click(box.relation_button)
    click_in_view(doc, doc.getObject(name), board, world(400, 300, bottom - world(0, 0, 0)[2]))
    assert clicks.relating == "reference" and clicks.relation_face == "t1", box.status.text()
    click_in_view(doc, root, shown(root, "shelf_02"), world(400, 300, below - world(0, 0, 0)[2]))
    settle()
    assert not clicks.relating and doc.UndoCount == steps + 1 and doc.UndoNames[0] == tr("Change bound part")
    assert boards(doc, name)["bound_1_01"].Shape.BoundBox.ZMin == pytest.approx(below, abs=1e-6)


def test_between_two_faces_by_clicking_in_freecad(gui, documents):
    app = gui.app()
    doc, root = new_cabinet(app)
    choose(app.solid.type_choice, "bound")
    bound = app.bound
    clicks, box = bound.clicks, bound.clicks.box
    left, right = shown(root, "left").Shape.BoundBox, shown(root, "right").Shape.BoundBox     # in the cabinet's frame
    z = shown(root, "shelf_02").Shape.BoundBox.ZMax + 100
    click(box.between_button)
    click_in_view(doc, root, shown(root, "left"), world(left.XMax, left.Center.y, z))
    assert clicks.between == "second", box.status.text()
    steps = doc.UndoCount
    click_in_view(doc, root, shown(root, "right"), world(right.XMin, right.Center.y, z))
    assert not clicks.between and doc.UndoCount == steps, box.status.text()           # a preview only
    click(box.create_button)
    settle()
    assert doc.UndoCount == steps + 1
    board = boards(doc, app.hosted_page.name)["bound_1_01"].Shape.BoundBox
    assert board.XLength == pytest.approx(right.XMin - left.XMax, abs=1e-6)


def test_send_to_production_takes_the_bound_parts_placed_in_the_cabinet(gui, documents, tmp_path):
    """The shelf added into the cabinet is among its labels and, with holes, its CNC entries, as on its cut list."""
    from mobilya.services.bound_joints import joints_of
    app = gui.app()
    doc, root = new_cabinet(app)
    choose(app.solid.type_choice, "bound")
    bound = app.bound
    click_in_view(doc, root, shown(root, "back"), world(400, 552, 600))
    click(bound.clicks.box.create_button)
    settle()
    shelf = next(m for m in app.project["bound"] if m["name"] == app.hosted_page.name)
    assert shelf.get("host") == root.Name
    choose(app.solid.type_choice, "cabinet")
    app.select_cabinet(root.Name)
    settle()
    assert app.selected == root.Name
    # A part of the cabinet: in its views of the drawing, on its cut list, renamed on its own page.
    app.drawing_scope.setCurrentIndex(app.drawing_scope.findData("form"))
    sheet = app._drawing_sheets()[0]
    assert [p.role for p in sheet.hosted] == ["bound_1_01"] and len(sheet.boards) == 1
    app.cut_scope.setCurrentIndex(app.cut_scope.findData("cabinet"))
    assert any("-B" in row.part_id for row in app._cut_rows())
    app.hosted_page.show_board(shelf)
    app.hosted_page.label_input.setText("Orta raf")
    click(app.hosted_page.rename_button)
    settle()
    assert next(m for m in app.project["bound"] if m["name"] == shelf["name"])["label"] == "Orta raf"
    production = app.production
    production.label_scope.setCurrentIndex(production.label_scope.findData("cabinet"))
    assert any("-B" in label.part_id for label in production.labels())          # the shelf has its label
    entries = app._drilled_entries()
    drilled = bool(joints_of(shelf).get("holes") or joints_of(shelf).get("grooves"))
    assert any(type(e).__name__ == "DrilledBound" for e in entries) == drilled
    folder = app.send_to_production(tmp_path / "out", open_folder=False)
    assert folder is not None and next(folder.glob("04_*.pdf")).stat().st_size > 0
