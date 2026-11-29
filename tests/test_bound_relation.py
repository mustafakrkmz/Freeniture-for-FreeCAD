"""A new relation of a bound part (October 2026): a face of the board, then a reference face in the same plane; the face
is bound to it at once (one Undo step), a face at an angle or one that leaves no room is refused, the part unchanged."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.bound.relation import relate
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span
from mobilya.i18n import tr
from tests.test_stage_bp2_gui import BACK_CLICK, _bound, click, edit_made, qt_app, window  # noqa: F401 - fixtures

LEFT, RIGHT = FaceRef("Cabinet", "left", "+x"), FaceRef("Cabinet", "right", "-x")
FRONT, BACK = FaceRef("Cabinet", "left", "-y"), FaceRef("Cabinet", "back", "-y")
BOTTOM, TOP = FaceRef("Cabinet", "bottom", "+z"), FaceRef("Cabinet", "top", "-z")
SHELF = FaceRef("Cabinet", "shelf_01", "+z")


def _spec(**values) -> BoundPart:
    base = dict(layout=Layout("spread", Anchor(BOTTOM), Anchor(TOP)), a=Span(Anchor(LEFT), Anchor(RIGHT)),
                b=Span(Anchor(FRONT), None, 300.0, "out"), reference="t2")
    base.update(values)
    return BoundPart(**base)


def test_an_edge_takes_the_reference_and_keeps_its_side():
    spec = _spec()
    # b1 (the front edge, looking -y) against a face looking +y: the size runs out of that face, as before.
    other = FaceRef("Cabinet", "shelf_01", "+y")
    against = relate(spec, "b1", other, (0, -1, 0), (0, 1, 0))
    assert against.b == Span(Anchor(other), None, 300.0, "out")
    flush = relate(spec, "b1", BACK, (0, -1, 0), (0, -1, 0))        # flush: the board stays behind the plane
    assert flush.b == Span(Anchor(BACK), None, 300.0, "in")
    assert relate(spec, "b2", BACK, (0, 1, 0), (0, -1, 0)).b == Span(Anchor(FRONT), Anchor(BACK))   # now it stretches
    assert relate(spec, "a1", SHELF, (-1, 0, 0), (1, 0, 0)).a == Span(Anchor(SHELF), Anchor(RIGHT))
    assert relate(spec, "a1", LEFT, (-1, 0, 0), (1, 0, 0)).layout == spec.layout                 # the rest stays


def test_a_large_face_becomes_the_placing_face_and_its_good_face_follows():
    spec = _spec()
    on = relate(spec, "t1", SHELF, (0, 0, -1), (0, 0, 1))           # the underside on the shelf below
    assert on.layout == Layout("face", Anchor(SHELF), None, "above", 1) and on.reference == "t2"
    under = relate(spec, "t2", TOP, (0, 0, 1), (0, 0, -1))          # the top face against the top: t1 now
    assert under.layout == Layout("face", Anchor(TOP), None, "above", 1) and under.reference == "t1"
    flush = relate(spec, "t1", BOTTOM, (0, 0, -1), (0, 0, -1))      # flush: the board below the plane
    assert flush.layout.align == "below" and flush.reference == "t1"


@pytest.mark.parametrize("face, ref, face_n, ref_n, words", [
    ("t1", LEFT, (0, 0, -1), (1, 0, 0), "not parallel"),
    ("t1", FaceRef("Cabinet", "shelf_01", "+z"), (0, 0, -1), (0.0, 0.6, 0.8), "not parallel"),
    ("a1", FaceRef("Bound1", "bound_1_01", "+x"), (-1, 0, 0), (1, 0, 0), "own faces"),
    ("b2", FRONT, (0, 1, 0), (0, -1, 0), "other end"),
])
def test_what_cannot_be_bound_says_why(face, ref, face_n, ref_n, words):
    messages = {"not parallel": "The reference face is not parallel to the board's face: pick a face in the same "
                                "plane (against the board or flush with it).",
                "own faces": "A board cannot be bound to its own faces: pick a face of another part.",
                "other end": "This face already holds the other end of the board."}
    spec = _spec(b=Span(Anchor(FRONT), Anchor(BACK)))
    with pytest.raises(ValueError, match="^" + tr(messages[words]).replace("(", r"\(").replace(")", r"\)")):
        relate(spec, face, ref, face_n, ref_n, "Bound1")
    with pytest.raises(ValueError):
        relate(_spec(layout=Layout("spread", Anchor(BOTTOM), Anchor(TOP), count=3)), "t1", SHELF, (0, 0, -1),
               (0, 0, 1))


def _shelf(window):
    """A shelf made by a click above the top shelf: (bound page, its name, its first copy's low and high corner)."""
    bound = _bound(window)
    bound.clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    bound.clicks.create()
    edit_made(window)                       # made in the cabinet: back on the bound part page on request
    copy = bound._selected_model()["copies"][0]
    low = copy["position_mm"]
    return bound, bound.selected, low, [lo + size for lo, size in zip(low, copy["size_mm"])]


def test_new_relation_puts_the_shelf_on_a_face_in_one_step(window):
    from mobilya.domain.bound.scene import scene_of
    bound, name, low, high = _shelf(window)
    clicks, box = bound.clicks, bound.clicks.box
    shelf_top = scene_of(window.project).boxes[("Cabinet", "shelf_02")].high[2].value
    assert low[2] > shelf_top + 1                                    # spread: it floats in its space
    steps = len(window.cad.transactions)
    click(box.relation_button)
    assert clicks.relating == "face" and box.relation_button.isChecked()
    # A click elsewhere than on the board is explained; then its underside, then the shelf below.
    assert clicks.view_clicked([("Cabinet", "shelf_02")], ("Cabinet", "f", (400.0, 300.0, shelf_top)))
    assert clicks.relating == "face" and box.status.objectName() == "error"
    clicks.view_clicked([(name, "bound_1_01")], (name, "BoundBoard.Face1", (400.0, 300.0, low[2])))
    assert clicks.relating == "reference" and clicks.relation_face == "t1"
    clicks.view_clicked([("Cabinet", "shelf_02")], ("Cabinet", "Cabinet_shelf_02.Face1", (400.0, 300.0, shelf_top)))
    assert window.cad.transactions[steps:] == ["Change bound part"] and not clicks.relating
    model = bound._selected_model()
    spec = BoundPart.from_json(model["spec"])
    assert spec.layout.mode == "face" and spec.layout.start == Anchor(FaceRef("Cabinet", "shelf_02", "+z"))
    assert model["copies"][0]["position_mm"][2] == pytest.approx(shelf_top)
    assert model["copies"][0]["size_mm"] == pytest.approx([h - lo for lo, h in zip(low, high)])     # same board


def test_a_face_at_an_angle_or_one_leaving_no_room_changes_nothing(window):
    from mobilya.domain.bound.scene import scene_of
    bound, name, low, high = _shelf(window)
    clicks, box = bound.clicks, bound.clicks.box
    shelf_top = scene_of(window.project).boxes[("Cabinet", "shelf_02")].high[2].value
    steps = len(window.cad.transactions)
    middle = (low[2] + high[2]) / 2
    click(box.relation_button)
    clicks.view_clicked([(name, "bound_1_01")], (name, "BoundBoard.Face1", (400.0, high[1], middle)))  # back edge
    assert clicks.relating == "reference" and clicks.relation_face in ("b2", "a2")
    clicks.view_clicked([("Cabinet", "shelf_02")], ("Cabinet", "f", (400.0, 300.0, shelf_top)))     # square to it
    assert clicks.relating == "reference" and box.status.text() == tr(
        "The reference face stands at more than {angle}° to this end of the board: pick a face across it.",
        angle="75")
    # The front of the top: in the plane of the shelf's front edge, so no room is left: the part stays as it was.
    clicks.view_clicked([("Cabinet", "top")], ("Cabinet", "f", (400.0, 0.0, 711.0)))
    assert not clicks.relating and box.status.text().startswith(tr("Not changed: {reason}", reason=""))
    assert window.cad.transactions[steps:] == [] and not bound.form_is_dirty()
    click(box.relation_button)
    clicks.disarm(cancelled=True)                                    # Esc
    assert not clicks.relating and box.status.text() == tr("Picking cancelled; the face stays as it was.")


def test_the_clicked_point_is_explained_while_a_board_is_proposed(window):
    bound = _bound(window)
    bound.advanced.setChecked(True)                                  # the dot's note: under 'Advanced'
    clicks, box = bound.clicks, bound.clicks.box
    assert box.dot_note.isHidden()                                   # nothing clicked yet
    clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    assert not box.dot_note.isHidden() and window.drawn[-1].point == BACK_CLICK[2]
    clicks.create()                                                  # made: the part's page, no dot to explain
    assert box.dot_note.isHidden() and window.drawn[-1].point is None


def test_between_two_faces_runs_a_board_from_one_to_the_other_across_what_stands_between(window):
    from mobilya.domain.bound.scene import scene_of
    bound = _bound(window)
    clicks, box = bound.clicks, bound.clicks.box
    # A partition in the middle of the upper space first: the board between the sides runs across it.
    clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    clicks.set_kind("partition")
    clicks.create()
    bound._enter_create_mode()
    shelf_top = scene_of(window.project).boxes[("Cabinet", "shelf_02")].high[2].value
    click(box.between_button)
    assert clicks.between == "first"
    clicks.view_clicked([("Cabinet", "left")], ("Cabinet", "f", (18.0, 300.0, shelf_top + 100)))      # the left side
    assert clicks.between == "second"
    clicks.view_clicked([("Cabinet", "shelf_02")], ("Cabinet", "f", (400.0, 300.0, shelf_top)))       # not opposite
    assert clicks.between == "second" and box.status.text() == tr(
        "The two faces must look at each other across a space: pick a face, then the face opposite it.")
    steps = len(window.cad.transactions)
    clicks.view_clicked([("Cabinet", "right")], ("Cabinet", "f", (782.0, 300.0, shelf_top + 100)))    # opposite
    assert not clicks.between and clicks.kind == "shelf" and window.cad.transactions[steps:] == []   # a preview
    assert bound.span_a.first.face() == FaceRef("Cabinet", "left", "+x")
    assert bound.span_a.second.face() == FaceRef("Cabinet", "right", "-x") and "764 × " in bound.preview.text()
    click(box.create_button)
    assert window.cad.transactions[steps:] == ["Create bound part"]
