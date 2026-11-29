"""The sizes of the connectors in the panel (October 2026): the bound part's Joints step shows the dowel and the cam
lock sizes while a face may take them, applies them in one step and loads them back."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from mobilya.ui.qt import QApplication
from tests.test_stage_bp2_gui import edit_made, qt_app, window  # noqa: F401 - fixtures


def _choose(combo, data) -> None:
    combo.setCurrentIndex(combo.findData(data))
    QApplication.processEvents()


def _shown(widget) -> bool:
    return widget.isVisibleTo(widget.window())


def test_the_bound_part_shows_the_sizes_its_faces_may_take(window):
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("bound"))
    bound = window.bound
    bound.open_joints()                                        # 'Change' on the joints' line (stage 3)
    joints = bound.joints
    # The workshop standard: a partition takes cam locks (and their dowels).
    assert _shown(joints.dowel_size) and _shown(joints.minifix_size)
    assert (joints.dowel_size.currentData(), joints.minifix_size.currentData()) == ("8x30", "15")
    _choose(joints.set_choice, "dowel")                        # dowels and glue: no cam lock
    assert _shown(joints.dowel_size) and not _shown(joints.minifix_size)
    _choose(joints.set_choice, "none")
    assert not _shown(joints.dowel_size) and not _shown(joints.minifix_size)
    _choose(joints.all_choice, "minifix")
    assert _shown(joints.minifix_size)
    _choose(joints.minifix_size, "12")
    _choose(joints.dowel_size, "10x35")
    assert (joints.value().minifix_size, joints.value().dowel_size) == ("12", "10x35")
    assert bound.page.minimumSizeHint().width() <= 420
    bound.label_input.setText("Raf")
    count = len(window.cad.transactions)
    bound.create_part()
    assert window.cad.transactions[count:] == ["Create bound part"]
    edit_made(window)
    spec = bound._selected_model()["spec"]["joints"]
    assert (spec["minifix_size"], spec["dowel_size"]) == ("12", "10x35")
    assert not bound.form_is_dirty()
    # Another part and back: the sizes are loaded back; a new part starts with the defaults.
    bound._enter_create_mode()
    assert joints.minifix_size.currentData() == "15"
    bound.select_part(bound.parts()[0]["name"])
    assert (joints.minifix_size.currentData(), joints.dowel_size.currentData()) == ("12", "10x35")
    _choose(joints.dowel_size, "8x40")
    assert bound.form_is_dirty()
