"""Real FreeCAD 1.0: the owner's carcass of bound parts (two sides, a bottom and a top in a reference volume) gets its
back by one click on the volume's back face — FreeCAD's own selection with the picked point — its four edges on the
carcass; screwed on, then in a groove (one Undo step each), and fitted again when the volume gets wider."""
import pytest

from mobilya.domain.bound import backs
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span
from tests.test_stage_bp2_integration import boards, choose, documents, gui, settle  # noqa: F401 - fixtures

pytestmark = pytest.mark.integration

WIDTH, DEPTH, HEIGHT, T = 800.0, 560.0, 720.0, 18.0


def _placed(obj):
    shape = obj.Shape.copy()
    shape.Placement = obj.getGlobalPlacement()
    return shape.BoundBox


def _json(spec: BoundPart) -> dict:
    return {k: v for k, v in spec.to_json().items() if k != "panel"}


def _carcass(app, box: str) -> dict:
    def face(side: str, obj: str = box, role: str = "inside") -> FaceRef:
        return FaceRef(obj, role, side)
    depth = Span(Anchor(face("-y")), Anchor(face("+y")))
    names = {}
    for label, on in (("Sol", "-x"), ("Sağ", "+x")):
        spec = BoundPart(Layout("face", Anchor(face(on))), Span(Anchor(face("-z")), Anchor(face("+z"))), depth)
        assert app._dispatch("bound_create", {**app._context(), "spec": _json(spec), "label": label})
        names[label] = next(m["name"] for m in app.project["bound"] if m.get("label") == label)
    left, right = FaceRef(names["Sol"], "bound_1_01", "+x"), FaceRef(names["Sağ"], "bound_2_01", "-x")
    for label, on in (("Alt", "-z"), ("Üst", "+z")):
        spec = BoundPart(Layout("face", Anchor(face(on))), Span(Anchor(left), Anchor(right)), depth)
        assert app._dispatch("bound_create", {**app._context(), "spec": _json(spec), "label": label})
        names[label] = next(m["name"] for m in app.project["bound"] if m.get("label") == label)
    return names


def test_one_click_on_the_volumes_back_gives_the_carcass_its_back(gui, documents):
    import FreeCAD
    import FreeCADGui
    app = gui.app()
    app.new_project()
    settle()
    choose(app.types.type_choice, "bound")
    assert app._dispatch("face_box_create", {**app._context(), "args": {
        "size": {"width": WIDTH, "height": HEIGHT, "depth": DEPTH}, "placement": {"x": 0, "y": 0, "z": 0}}})
    doc = FreeCAD.getDocument(app.document)
    box = app.project["face_boxes"][0]["name"]
    names = _carcass(app, box)
    settle()
    steps = doc.UndoCount
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, box, "Face4", 400.0, DEPTH, 360.0)     # the volume's back face
    settle(0.4)
    bound = app.bound
    assert doc.UndoCount == steps + 1, bound.clicks.box.status.text()
    back = bound.selected
    assert back not in names.values()
    board = _placed(boards(doc, back)["bound_5_01"])
    assert (board.XMin, board.YMin, board.ZMin) == pytest.approx((0.0, DEPTH, 0.0), abs=1e-6)       # on the edges
    assert (board.XMax, board.YMax, board.ZMax) == pytest.approx((WIDTH, DEPTH + 8, HEIGHT), abs=1e-6)
    box_ui = bound.clicks.box
    box_ui.back_type.buttons()[box_ui.back_type.findData("groove")].click()
    settle()
    assert doc.UndoCount == steps + 2
    board = _placed(boards(doc, back)["bound_5_01"])
    left = _placed(boards(doc, names["Sol"])["bound_1_01"])
    assert board.XMin == pytest.approx(left.XMax - backs.GROOVE_REACH, abs=1e-6)          # 7 mm into the side
    assert board.YMax == pytest.approx(DEPTH - backs.SETBACK, abs=1e-6)
    assert app._dispatch("face_box_update", {**app._context(), "args": {
        "name": box, "size": {"width": WIDTH + 200, "height": HEIGHT, "depth": DEPTH}}})
    settle()
    board = _placed(boards(doc, back)["bound_5_01"])
    right = _placed(boards(doc, names["Sağ"])["bound_2_01"])
    assert board.XMax == pytest.approx(right.XMin + backs.GROOVE_REACH, abs=1e-6)         # still in the groove
