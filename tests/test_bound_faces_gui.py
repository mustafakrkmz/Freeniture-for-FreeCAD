"""The face-to-face redesign in the panel (in-memory FreeCAD, November 2026): the mouse shows the board a click would
make or change before any click, a click on a face of the board being edited picks it for binding, and the face card
binds, frees, types and turns faces — one Undo step each for a part, nothing made for a proposal."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.bound.scene import scene_of
from mobilya.i18n import tr
from mobilya.ui.qt import Qt, QTest
from tests.test_bound_relation import _shelf
from tests.test_stage_bp2_gui import BACK_CLICK, _bound, click, qt_app, window  # noqa: F401 - fixtures


@pytest.fixture
def hovering(window):
    window.bound.advanced.setChecked(True)                           # the face card: under 'Advanced' (stage 3)
    window.hovered = []
    window.view_hooks["bound_hover"] = lambda document, marks: window.hovered.append(marks)
    window.tracked = []
    window.view_hooks["bound_hover_track"] = lambda document, target: window.tracked.append((document, target))
    return window


def test_the_mouse_shows_the_board_a_click_would_make_and_changes_nothing(hovering):
    window = hovering
    bound = _bound(window)
    clicks, box = bound.clicks, bound.clicks.box
    assert window.tracked and window.tracked[-1][1] == clicks.hovered          # the page follows the mouse
    steps = list(window.cad.transactions)
    clicks.hovered(BACK_CLICK[2], "Cabinet", "back")
    marks = window.hovered[-1]
    assert [face.tone for face in marks.faces] == ["hover"] and len(marks.boards) == 1
    assert box.hover_line.text().startswith(tr("Click: {kind} here — {size}", kind=tr("Shelf"), size="")[:12])
    assert window.cad.transactions == steps and clicks.space is None and bound.selected is None
    clicks.hovered(None)                                                          # off the model: nothing shown
    assert window.hovered[-1] is None and box.hover_line.isHidden()
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("cabinet"))                            # the page is left: no more following
    assert window.tracked[-1][1] is None


def test_a_click_on_the_boards_face_then_on_another_face_binds_it(hovering):
    window = hovering
    bound, name, low, high = _shelf(window)
    clicks, box = bound.clicks, bound.clicks.box
    assert not box.card.isHidden() and not box.card.rows["b2"].isHidden()
    shelf_top = scene_of(window.project).boxes[("Cabinet", "shelf_02")].high[2].value
    # Over the board being edited the mouse shows the face a click picks.
    clicks.hovered((400.0, 300.0, low[2]), name, "bound_1_01")
    assert window.hovered[-1].faces[0].tone == "active" and tr("bottom face") in box.hover_line.text()
    steps = len(window.cad.transactions)
    clicks.view_clicked([(name, "bound_1_01")], (name, "BoundBoard.Face5", (400.0, 300.0, low[2])))     # underside
    assert clicks.relating == "reference" and clicks.relation_face == "t1"
    assert box.card.rows["t1"].bind_button.isChecked() and box.card.active == "t1"
    # Over the shelf below: the board as it would be, lying on it.
    clicks.hovered((400.0, 300.0, shelf_top), "Cabinet", "shelf_02")
    marks = window.hovered[-1]
    assert marks.faces[0].tone == "hover" and len(marks.boards) == 1
    assert marks.boards[0].corners[0][2] == pytest.approx(shelf_top)
    assert tr("against it") in box.hover_line.text()
    assert len(window.cad.transactions) == steps                                  # still only shown
    clicks.view_clicked([("Cabinet", "shelf_02")], ("Cabinet", "f", (400.0, 300.0, shelf_top)))
    assert not clicks.relating and window.cad.transactions[steps:] == ["Change bound part"]
    assert bound._selected_model()["copies"][0]["position_mm"][2] == pytest.approx(shelf_top)


def test_a_face_the_board_cannot_be_bound_to_is_shown_in_red_with_the_reason(hovering):
    window = hovering
    bound, name, low, high = _shelf(window)
    clicks, box = bound.clicks, bound.clicks.box
    click(box.card.rows["b2"].bind_button)                                        # ⌖ on the back edge's row
    assert clicks.relating == "reference" and clicks.relation_face == "b2"
    clicks.hovered((400.0, 0.0, 711.0), "Cabinet", "top")                        # the top's front: no room left
    assert window.hovered[-1].faces[0].tone == "refused" and box.hover_line.text().startswith("⚠")
    clicks.hovered((400.0, high[1], high[2] + 5), name, "bound_1_01")              # the board itself
    assert window.hovered[-1] is None
    click(box.card.rows["b2"].bind_button)                                        # pressed again: cancelled
    assert not clicks.relating and not box.card.rows["b2"].bind_button.isChecked()


def test_the_face_card_frees_an_end_types_a_gap_and_turns_a_face(hovering):
    window = hovering
    bound, name, low, high = _shelf(window)
    clicks, box = bound.clicks, bound.clicks.box
    card = box.card
    size = bound._selected_model()["copies"][0]["size_mm"]
    steps = len(window.cad.transactions)
    assert not card.rows["b2"].free_button.isHidden()
    click(card.rows["b2"].free_button)                                            # ✕: the back edge is free
    assert window.cad.transactions[steps:] == ["Change bound part"]
    assert bound.spec().b.second is None and bound._selected_model()["copies"][0]["size_mm"] == pytest.approx(size)
    assert card.rows["b2"].binding.state == "free" and card.rows["b1"].free_button.isHidden()
    value = card.rows["b2"].value                                                 # its size, typed
    value.lineEdit().selectAll()
    QTest.keyClicks(value, "300")
    QTest.keyClick(value, Qt.Key.Key_Return)
    assert window.cad.transactions[steps:] == ["Change bound part"] * 2 and bound.spec().b.size == 300
    card.select("t1")                    # the bottom face of copies spread in the space: not turned (its end face)
    assert not card.editor.isHidden() and card.angle.isHidden()
    card.select("a1")                                                             # the left end's row
    assert not card.angle.isHidden() and card.hinge.currentData() == "-y"         # about the side's front edge
    card.angle.setValue(12.0)
    assert window.cad.transactions[steps:] == ["Change bound part"] * 3
    assert bound.spec().a.first.face.turn == ("-y", 12.0)
    assert bound._selected_model()["state"] == "ok"
    assert card.rows["a1"].what.text().count("12") == 1                           # the row says the angle


def test_the_face_card_changes_a_proposal_without_making_it(hovering):
    window = hovering
    bound = _bound(window)
    clicks, box = bound.clicks, bound.clicks.box
    clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    assert not box.card.isHidden() and box.card.rows["t1"].binding.state == "copies"
    steps = list(window.cad.transactions)
    click(box.card.rows["b1"].free_button)                                       # the front edge free
    assert bound.selected is None and bound.spec().b.second is None and window.cad.transactions == steps
    # The front edge is free: the back edge is the first face of its direction now (b1), the card says it by name.
    back = next(face for face, row in box.card.rows.items() if row.binding.word == tr("back edge"))
    assert back == "b1"
    box.card.select(back)
    box.card.joint_chosen.emit(back, "glue")                                      # the back edge glued
    assert bound.joints.face_choices[back].currentData() == "glue" and window.cad.transactions == steps
    click(box.create_button)
    assert window.cad.transactions[len(steps):] == ["Create bound part"]
