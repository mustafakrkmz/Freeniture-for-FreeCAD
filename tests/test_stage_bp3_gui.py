"""Stage BP3 in the panel: the "Joints" step of the bound part page — the workshop's rule set by default, the faces
named as the workshop says them, what each face meets and gets while typing, a rule per face, the drawing, the Holes
tab, one Undo step per change, the narrow panel."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from tests.test_stage_bp2_gui import edit_made

from mobilya.domain.bound.rules import DEFAULT_SET, JointRule, Joints
from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0)


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.panel.resize(420, 760)
    w.new_project()
    w.form.set_spec(CABINET)
    w.create_cabinet()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _open(window):
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("bound"))
    return window.bound


def test_a_new_part_takes_the_workshop_standard_and_shows_what_each_face_gets(window):
    bound = _open(window)
    joints = bound.joints
    assert joints.set_choice.currentText() == tr("Workshop standard")
    assert joints.value() == Joints(DEFAULT_SET)
    # The faces are named by where they are: the shelf's ends rest on pins in the sides' 32 mm rows.
    assert joints.face_labels["a1"].text() == f"{tr('left end')} (a1)"
    assert joints.face_labels["b2"].text() == f"{tr('back edge')} (b2)"
    assert tr("Shelf pins") in joints.face_states["a1"].text() and "Dolap" in joints.face_states["a1"].text()
    assert joints.face_states["b1"].text().startswith("·")          # the front edge touches nothing
    assert tr("Shelf pins") in joints.section.summary or not joints.section.is_expanded()
    # The Holes tab shows the shelf being edited (pins only: nothing in the shelf itself).
    assert window.drill_summary.text().startswith(tr("Bound part")) or "0" in window.drill_summary.text()
    image = joints.drawing.grab()
    assert not image.isNull()
    count = len(window.cad.transactions)
    bound.label_input.setText("Raf")
    bound.create_part()
    assert window.cad.transactions[count:] == ["Create bound part"]
    edit_made(window)                       # made in the cabinet: one of its parts; the bound page on request
    model = bound._selected_model()
    assert model["spec"]["joints"]["set"]["key"] == "standard"
    assert window.project["cabinets"][0]["joint_holes"]                 # the pins are in the cabinet's sides
    assert not bound.form_is_dirty()


def test_a_rule_for_one_face_is_applied_in_one_step_and_loaded_back(window):
    bound = _open(window)
    bound.label_input.setText("Raf")
    bound.create_part()
    edit_made(window)
    joints = bound.joints
    choice = joints.face_choices["a2"]
    choice.setCurrentIndex(choice.findData("minifix"))
    assert bound.form_is_dirty()
    assert tr("Cam lock (Minifix + dowel)") in joints.face_states["a2"].text()
    assert tr("Minifix housing") in [window.drill_table.item(r, 2).text() for r in range(window.drill_table.rowCount())] \
        or window.drill_parts.count() == 1
    count = len(window.cad.transactions)
    bound.update_part()
    assert window.cad.transactions[count:] == ["Change bound part"]
    spec = bound._selected_model()["spec"]["joints"]
    assert spec["faces"] == {"a2": "minifix"}
    assert not bound.form_is_dirty()
    # Back to the part list and in again: the rule is loaded back.
    bound._enter_create_mode()
    assert joints.face_choices["a2"].currentData() == ""
    bound.select_part(bound.parts()[0]["name"])
    assert joints.face_choices["a2"].currentData() == "minifix"
    # A rule a face cannot take is refused with the reason and adds no step.
    front = joints.face_choices["b1"]
    front.setCurrentIndex(front.findData("dowel"))
    assert joints.face_states["b1"].text().startswith("·")
    count = len(window.cad.transactions)
    bound.update_part()
    assert window.cad.transactions[count:] == []


def test_no_joints_and_a_rule_for_all_faces(window):
    bound = _open(window)
    joints = bound.joints
    joints.set_choice.setCurrentIndex(joints.set_choice.findData("none"))
    assert joints.value() is None and bound.spec().joints is None
    joints.all_choice.setCurrentIndex(joints.all_choice.findData("dowel"))
    assert joints.value() == Joints(joints._chosen_set(), JointRule("dowel"))
    assert tr("Dowels") in joints.face_states["a1"].text()
    # The step fits the narrow panel.
    window.panel.resize(420, 760)
    assert joints.section.minimumSizeHint().width() <= 400
    assert bound.page.minimumSizeHint().width() <= 420
