"""The interlocking joints in the panel: cross-halving slots and tabs through slots are chosen per face in the bound
part's Joints step, the face says what it gets while choosing, and the rule is created in one step."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from mobilya.domain.bound.rules import Joints
from mobilya.i18n import tr
from tests.test_interlocking_joints import crossing_shelf, upright
from tests.test_stage_bp3_gui import _open, qt_app, window  # noqa: F401


def test_cross_halving_is_chosen_for_a_face_and_made_with_the_board_it_crosses(window):
    bound = _open(window)
    joints = bound.joints
    choice = joints.face_choices["b1"]
    assert choice.findData("halving") >= 0 and choice.findData("tab") >= 0
    assert joints.all_choice.findData("tab") >= 0
    bound._load_selected(upright())
    bound.label_input.setText("Dikme")
    bound.create_part()
    bound._enter_create_mode()
    bound._load_selected(crossing_shelf(Joints()))
    bound.label_input.setText("Raf")
    choice.setCurrentIndex(choice.findData("halving"))
    state = joints.face_states["b1"].text()
    assert state.startswith("✓") and tr("Cross-halving slots") in state, state
    count = len(window.cad.transactions)
    bound.create_part()
    assert window.cad.transactions[count:] == ["Create bound part"]
    model = next(m for m in bound.parts() if m.get("label") == "Raf")
    assert model["spec"]["joints"]["faces"] == {"b1": "halving"}
