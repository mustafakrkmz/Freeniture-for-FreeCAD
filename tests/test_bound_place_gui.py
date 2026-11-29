"""November 2026, the bound part revision (stage 2) in the panel (in-memory FreeCAD): a bound board placed in a cabinet
is moved on its own page, without the bound part page: each board's distance from its placing face with ▼▲ (32 mm)
or a typed value, "Equal gaps" and the number of boards; one Undo step each, a place past the face opposite refused."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.i18n import tr
from mobilya.services import bound_place
from mobilya.ui.qt import QApplication
from tests.test_stage_bp2_gui import BACK_CLICK, _bound, click, qt_app, window  # noqa: F401 (fixtures)


@pytest.fixture
def page(window):
    """Two bound shelves spread in the space above the cabinet's top shelf (216 mm high): their page is shown."""
    bound = _bound(window)
    bound.clicks.view_clicked([("Cabinet", "back")], BACK_CLICK)
    bound.clicks.box.count.setValue(2)
    click(bound.clicks.box.create_button)
    QApplication.processEvents()
    assert window.cabinet_stack.currentWidget() is window.hosted_page
    return window.hosted_page


def _shown(window, page):
    QApplication.processEvents()
    assert window.cabinet_stack.currentWidget() is page and window.types.type_choice.currentData() == "cabinet"
    return page.place


def test_the_page_shows_where_the_boards_stand(window, page):
    place = page.place
    assert place.equal and place.clearances == (60.0, 138.0) and place.limits == (198.0, 198.0)
    assert page.place_box.isVisible() and page.equal.isChecked() and page.count_value.text() == "2"
    assert [value.value() for value, _, _ in page.rows] == [60.0, 138.0]
    assert tr("Equal gaps of {gap} mm. ▼▲ move a board {step} mm, or type its distance and press Enter.",
              gap="60", step="32") == page.place_note.text()


def test_a_board_moved_up_and_typed_stays_on_its_page_one_undo_step_each(window, page):
    steps = list(window.cad.transactions)
    click(page.rows[1][2])                                           # ▲ on the upper board
    place = _shown(window, page)
    assert place.mode == "distances" and place.clearances == (60.0, 170.0) and not page.equal.isChecked()
    assert window.cad.transactions[len(steps):] == ["Change bound part"]
    field = page.rows[0][0]
    field.setValue(100)
    field.editingFinished.emit()
    assert _shown(window, page).clearances == (100.0, 170.0)
    click(page.rows[0][1])                                           # ▼
    assert _shown(window, page).clearances == (68.0, 170.0)
    assert len(window.cad.transactions) == len(steps) + 3


def test_equal_gaps_again_and_one_board_more_or_less(window, page):
    click(page.rows[1][2])
    page.equal.setChecked(True)
    place = _shown(window, page)
    assert place.equal and place.clearances == (60.0, 138.0)
    click(page.more_button)
    assert _shown(window, page).clearances == (40.5, 99.0, 157.5)
    click(page.less_button)
    _shown(window, page)
    click(page.less_button)
    place = _shown(window, page)
    assert place.count == 1 and not page.less_button.isEnabled()
    page.equal.setChecked(False)                                     # one board: it lies on its face, where it was
    place = _shown(window, page)
    assert place.mode == "face" and place.clearances == (99.0,)


def test_a_place_past_the_face_opposite_is_refused_with_its_reason(window, page):
    steps = list(window.cad.transactions)
    assert not page.set_at(1, 250)
    assert window.cad.transactions == steps
    assert tr("At most {limit} mm: the board would run past the face opposite.", limit="198") in page.status.text()
    with pytest.raises(ValueError):
        bound_place.at(window.project, page.model(), 0, -5)
    click(page.rows[1][2])
    _shown(window, page)
    click(page.rows[1][2])                                           # 138 → 170 → 198 (limit): ▲ is off at the top
    assert _shown(window, page).clearances[1] == 198.0
    assert not page.rows[1][2].isEnabled() and page.rows[1][1].isEnabled()
