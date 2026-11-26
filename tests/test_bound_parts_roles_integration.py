"""Real FreeCAD 1.0: the owner's carcass built by clicks in an empty reference volume — FreeCAD's own selection with
the picked point — bottom, top and sides named by where they are and never inside each other, a shelf by a click on a
side's inner face (in the middle, not on the side), the back over the whole carcass; the top jointed like a carcass,
not on shelf pins."""
import pytest

from mobilya.i18n import tr
from tests.test_stage_bp2_integration import boards, choose, documents, gui, settle  # noqa: F401 - fixtures

pytestmark = pytest.mark.integration

WIDTH, DEPTH, HEIGHT, T = 800.0, 560.0, 720.0, 18.0


def _placed(obj):
    shape = obj.Shape.copy()
    shape.Placement = obj.getGlobalPlacement()
    return shape.BoundBox


def _click(doc, top: str, sub: str, point: tuple) -> None:
    import FreeCADGui
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, top, sub, *point)
    settle(0.4)


def test_the_owners_carcass_by_clicks_in_freecad(gui, documents):
    import FreeCAD
    app = gui.app()
    app.new_project()
    settle()
    choose(app.solid.type_choice, "bound")
    assert app._dispatch("face_box_create", {**app._context(), "args": {
        "size": {"width": WIDTH, "height": HEIGHT, "depth": DEPTH}, "placement": {"x": 0, "y": 0, "z": 0}}})
    doc = FreeCAD.getDocument(app.document)
    box = app.project["face_boxes"][0]["name"]
    bound = app.bound
    for point in ((400.0, 280.0, 0.0), (400.0, 280.0, HEIGHT), (0.0, 280.0, 360.0), (WIDTH, 280.0, 360.0)):
        bound._enter_create_mode()
        _click(doc, box, "Face1", point)
        bound.clicks.create()
        settle()
    parts = {m["label"]: m for m in app.project["bound"]}
    assert set(parts) == {tr("Bottom"), tr("Top"), tr("Left side"), tr("Right side")}, set(parts)
    assert not any(m.get("overlaps") for m in parts.values())
    side = parts[tr("Left side")]
    left = _placed(boards(doc, side["name"])["bound_3_01"])
    assert (left.ZMin, left.ZMax) == pytest.approx((T, HEIGHT - T), abs=1e-6)       # between the bottom and the top
    # A shelf: a click on the left side's inner face.
    bound._enter_create_mode()
    board = boards(doc, side["name"])["bound_3_01"]
    _click(doc, side["name"], f"{board.Name}.Face2", (T, 280.0, 500.0))
    bound.clicks.create()
    settle()
    shelf = app.project["bound"][-1]
    assert shelf["label"] == tr("Shelf")
    placed = _placed(boards(doc, shelf["name"])["bound_5_01"])
    assert (placed.XMin, placed.XMax) == pytest.approx((T, WIDTH - T), abs=1e-6)
    assert placed.ZMin == pytest.approx(T + (HEIGHT - 3 * T) / 2, abs=1e-6)          # in the middle, not on a board
    # The back over the whole carcass, by one click behind it.
    steps = doc.UndoCount
    _click(doc, box, "Face4", (400.0, DEPTH, 600.0))
    assert doc.UndoCount == steps + 1
    back = app.project["bound"][-1]
    placed = _placed(boards(doc, back["name"])["bound_6_01"])
    assert (placed.XMin, placed.ZMin, placed.XMax, placed.ZMax) == pytest.approx((0, 0, WIDTH, HEIGHT), abs=1e-6)
    assert not any(m.get("overlaps") for m in app.project["bound"])
    # The top is jointed like a carcass, never on shelf pins.
    from mobilya.services import bound_joints
    top = next(m for m in app.project["bound"] if m["name"] == parts[tr("Top")]["name"])
    rules = {row["rule"] for row in bound_joints.face_rows(top)}      # made first: the sides are jointed into it
    assert rules == {"minifix"}, rules
