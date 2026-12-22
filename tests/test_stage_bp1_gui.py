"""Stage BP1 in the panel: the "Bound part" step — faces chosen from lists, the board shown while typing, add /
apply / delete through the command layer (one Undo step each), states and the narrow panel."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from tests.test_stage_bp2_gui import edit_made

from mobilya.domain.bound.spec import FaceRef
from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)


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


def test_the_step_starts_as_a_shelf_and_adds_it_in_one_step(window):
    bound = _open(window)
    assert not bound.page.isHidden() and window.cabinet_page.isHidden()
    # A new part starts as a shelf of the first cabinet: on its bottom, between its sides, to its back.
    assert bound.start.face() == FaceRef("Cabinet", "bottom", "+z")
    assert bound.span_a.first.face() == FaceRef("Cabinet", "left", "+x")
    assert bound.span_b.second.face() == FaceRef("Cabinet", "back", "-y")
    assert bound.start.object.currentText() == window.project["cabinets"][0]["label"]
    assert bound.span_a.first.side.currentText() == tr("inner face")
    assert "764 × 552 × 18 mm" in bound.preview.text()
    bound.label_input.setText("Raf")
    count = len(window.cad.transactions)
    bound.create_part()
    assert window.cad.transactions[count:] == ["Create bound part"]
    edit_made(window)                       # made in the cabinet: one of its parts; the bound page on request
    assert bound.selected == "BoundPart" and bound.part_list.count() == 1
    assert "Raf" in bound.part_list.item(0).text() and "764 × 552 × 18 mm" in bound.part_list.item(0).text()
    assert not bound.form_is_dirty()
    window.cut_scope.setCurrentIndex(window.cut_scope.findData("project"))
    window._fill_cutlist()
    rows = [window.parts_table.item(r, 0).text() for r in range(window.parts_table.rowCount())]
    assert "Raf" in rows                                    # the project's cut list lists the board


def test_the_selected_cabinets_lists_carry_the_bound_parts_placed_in_it(window, tmp_path):
    """A shelf added with a bound part to the only cabinet (a TV unit) was missing from "Selected cabinet"."""
    bound = _open(window)
    bound.label_input.setText("Raf")
    bound.create_part()
    window.cut_scope.setCurrentIndex(window.cut_scope.findData("cabinet"))
    window._fill_cutlist()
    rows = [window.parts_table.item(r, 0).text() for r in range(window.parts_table.rowCount())]
    assert "Raf" in rows
    assert "Raf" in [row.part_name for row in window.production.cut_rows("cabinet")]     # the edge-banding list
    # Another cabinet's list does not take it.
    window.form.set_spec(CABINET)
    window.create_cabinet()
    assert window.selected != "Cabinet"
    window.cut_scope.setCurrentIndex(window.cut_scope.findData("cabinet"))
    assert "Raf" not in [row.part_name for row in window._cut_rows()]


def test_placing_modes_change_the_form_and_the_preview(window):
    bound = _open(window)
    bound.placing.setCurrentIndex(bound.placing.findData("spread"))
    assert not bound.end.isHidden() and not bound.count.isHidden() and bound.align.isHidden()
    bound.end.set_face(FaceRef("Cabinet", "top", "-z"))
    bound.count.setValue(4)
    assert tr("{count} pieces", count=4) in bound.preview.text()
    bound.placing.setCurrentIndex(bound.placing.findData("repeat"))
    bound.repeat_kind.setCurrentIndex(bound.repeat_kind.findData("step"))
    assert not bound.step.isHidden() and bound.end.isHidden() and not bound.limit.isHidden()
    bound.start.gap.setValue(0)
    bound.count.setValue(3)
    bound.step.setValue(340)
    bound.limit.setChecked(True)
    assert bound.preview.text().startswith("⚠") and not bound.create_button.isEnabled()
    bound.step.setValue(300)
    assert not bound.preview.text().startswith("⚠") and bound.create_button.isEnabled()
    bound.repeat_kind.setCurrentIndex(bound.repeat_kind.findData("distances"))
    bound.distances.setText("0; 200")
    assert tr("{count} pieces", count=2) in bound.preview.text()
    # A fixed size from the front edge into the cabinet.
    bound.placing.setCurrentIndex(bound.placing.findData("face"))
    bound.span_b.kind.setCurrentIndex(bound.span_b.kind.findData("size"))
    bound.span_b.size.setValue(300)
    bound.span_b.sense.setCurrentIndex(bound.span_b.sense.findData("in"))
    assert "764 × 300 × 18 mm" in bound.preview.text()


def test_apply_and_delete_one_step_each_and_the_states(window):
    bound = _open(window)
    bound.create_part()
    edit_made(window)
    bound.start.gap.setValue(400)
    assert bound.form_is_dirty()
    count = len(window.cad.transactions)
    bound.update_part()
    assert window.cad.transactions[count:] == ["Change bound part"]
    model = bound._selected_model()
    assert model["copies"][0]["position_mm"][2] == 418
    # A shelf the bound part stands on is left out by a part exception: an orphan, kept and shown with its reason.
    bound.start.set_face(FaceRef("Cabinet", "shelf_02", "+z"))
    bound.start.gap.setValue(50)
    bound.update_part()
    window.cad.change_parts(window.document, "Cabinet", [("shelf_02", "deleted", True)])
    window.refresh()
    model = bound._selected_model()
    assert model["state"] == "orphan" and bound.part_list.item(0).text().startswith("◌")
    assert not bound.state_label.isHidden() and "shelf_02" in bound.state_label.text()
    count = len(window.cad.transactions)
    bound.delete_selected(confirm=False)
    assert window.cad.transactions[count:] == ["Delete bound part"] and bound.part_list.count() == 0
    assert bound.selected is None


def _fits(width: int) -> bool:
    """The panel's width limit, measured with the desktop's fonts; Qt's headless "offscreen" platform has other font
    metrics (quality round, P6), so there the width is not measured."""
    from mobilya.ui.qt import QGuiApplication
    return QGuiApplication.platformName() == "offscreen" or width <= 420


def test_a_new_board_does_not_take_over_the_gaps_of_the_part_shown_before(window):
    """December 2026: a shelf 20 mm behind the front was shown; the next new shelf silently started there too."""
    bound = _open(window)
    bound.span_b.first.gap.setValue(20)
    bound.create_part()
    edit_made(window)                       # its form, with its gap
    bound._enter_create_mode()
    assert "764 × 552 × 18 mm" in bound.preview.text()


def test_the_step_fits_the_narrow_panel_and_the_click_flow(window):
    bound = _open(window)
    assert _fits(bound.page.minimumSizeHint().width())
    assert bound.board_section.isHidden() and bound.span_a.first.gap.isHidden()
    bound.expert.setChecked(True)
    assert not bound.board_section.isHidden() and not bound.span_a.first.gap.isHidden()
    assert _fits(bound.page.minimumSizeHint().width())
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData("cabinet"))
    assert bound.page.isHidden() and not window.cabinet_page.isHidden()
    choice.setCurrentIndex(choice.findData("room"))
    assert bound.page.isHidden() and not window.kitchen.page.isHidden()
    choice.setCurrentIndex(choice.findData("bound"))
    assert not bound.page.isHidden() and window.kitchen.page.isHidden()
