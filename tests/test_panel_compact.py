"""October 2026: a compact cabinet panel - hidden rows take no room (also on FreeCAD 1.0's Qt 5), empty notes neither,
an opened step goes to the top, the part exceptions fold under the form; the shelves between stacked drawers (a fixed
board or left out); the overlay fronts of drawers between the shelves in the side section."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

STACKED = dict(width=800, height=720, depth=560, plinth_height=100, shelf_count=2, door_count=0,
               gap_drawers=(1001, 1002, 1003), gap_drawer_front="overlay")


def _pins(cabinet):
    return [h for h in drilling_plan(cabinet).holes if "pin" in h.purpose]


def test_a_shelf_between_two_drawers_is_a_fixed_board_or_left_out():
    fixed = Cabinet(**STACKED)
    assert fixed.drawer_shelf_roles() == {"shelf_01", "shelf_02"}
    assert all(fixed.shelf_fixed(role) for role in ("shelf_01", "shelf_02")) and not _pins(fixed)
    left_out = Cabinet(**STACKED, drawer_shelves="none")
    roles = {p.role for p in left_out.parts()}
    assert not roles & {"shelf_01", "shelf_02"}
    assert {r for r in roles if r.endswith("_face")} == {r for r in (p.role for p in fixed.parts()) if r.endswith("_face")}
    assert left_out.gaps() == fixed.gaps()                          # the drawers keep their places
    faces = lambda c: sorted((p.position, p.size) for p in c.parts() if p.role.endswith("_face"))  # noqa: E731
    assert faces(left_out) == faces(fixed)
    apart = Cabinet(**{**STACKED, "gap_drawers": (1001, 1003)})      # not one above the other: shelves stay shelves
    assert apart.drawer_shelf_roles() == frozenset() and _pins(apart)
    own = Cabinet(**STACKED, overrides=("shelf_01/support=pins",))   # a part's own setting still wins
    assert not own.shelf_fixed("shelf_01") and own.shelf_fixed("shelf_02")
    with pytest.raises(ValueError):
        Cabinet(**STACKED, drawer_shelves="pins")


def test_the_side_section_shows_the_overlay_fronts_of_drawers_between_the_shelves():
    from mobilya.ui.drawings import section_span
    near, _ = section_span(Cabinet(**STACKED))
    assert near == pytest.approx(-18)
    assert section_span(Cabinet(**{**STACKED, "gap_drawer_front": "inset"}))[0] == pytest.approx(0)


class _Qt5Form:
    """A form layout as FreeCAD 1.0's Qt 5 has it: no ``setRowVisible``."""

    def __init__(self, form):
        self._form = form

    def __getattr__(self, name):
        if name == "setRowVisible":
            raise AttributeError(name)
        return getattr(self._form, name)


def test_a_hidden_row_takes_no_room_on_qt5_and_comes_back_in_its_place(qt_app):  # noqa: F811
    from mobilya.ui.fields import Note, row_label, set_row_visible
    from mobilya.ui.qt import QFormLayout, QLabel, QWidget
    host, short = QWidget(), QWidget()
    form, two = QFormLayout(host), QFormLayout(short)
    fields = []
    for i in range(12):
        field = QLabel(f"field {i}")
        form.addRow(QLabel(f"label {i}"), field)
        fields.append(field)
    for i in (0, 11):
        two.addRow(QLabel(f"label {i}"), QLabel(f"field {i}"))
    qt5 = _Qt5Form(form)
    for field in fields[1:11]:
        set_row_visible(qt5, field, False)
    form.invalidate()
    assert host.sizeHint().height() == short.sizeHint().height()
    assert row_label(qt5, fields[3]).text() == "label 3"            # the label is kept while the row is out
    set_row_visible(qt5, fields[3], True)
    order = [form.itemAt(i, QFormLayout.ItemRole.FieldRole) for i in range(form.rowCount())]
    assert [item.widget().text() for item in order if item is not None] == ["field 0", "field 3", "field 11"]
    note = Note()
    form.addRow(note)
    note.setText("")
    assert note.isHidden()
    note.setText("Something to say")
    assert not note.isHidden()


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    w.panel.resize(460, 900)
    w.panel.show()
    yield w
    w.panel.close()


def test_the_form_asks_about_the_shelves_between_stacked_drawers_only(window):
    from mobilya.ui.qt import QApplication
    form = window.form
    form.set_spec(Cabinet(**STACKED))
    QApplication.processEvents()
    assert form.row_visible("drawer_shelves") and form.spec().drawer_shelves == "fixed"
    form.choices["drawer_shelves"].buttons()[1].click()
    assert form.spec().drawer_shelves == "none"
    assert "3" in form.sections[4].summary                              # not "no drawers"
    form.set_spec(Cabinet(**{**STACKED, "gap_drawers": (1001, 1003)}))
    assert not form.row_visible("drawer_shelves")


def test_an_opened_step_goes_to_the_top_and_the_exceptions_fold_under_the_form(window):
    from mobilya.ui.qt import QApplication, QPoint, QScrollArea
    form = window.form
    scroll = next(s for s in window.panel.findChildren(QScrollArea) if s.widget() is not None and
                  s.widget().isAncestorOf(form))
    for section in (form.step("materials"), form.sections[-1], form.sections[-2]):  # the last steps too (Nov. 2026)
        section.set_expanded(True)
        for _ in range(3):
            QApplication.processEvents()
        top = section.mapTo(scroll.widget(), QPoint(0, 0)).y()
        assert scroll.verticalScrollBar().value() == top > 0
    window.form.set_spec(Cabinet(**STACKED))
    window.create_cabinet()
    assert window.change_parts([("shelf_01", "support", "pins")])
    box = window.exceptions_box
    host = box.parentWidget().layout()
    assert host.indexOf(box) == host.indexOf(form) + 1                 # under the form
    assert box.entries and not box.title.isChecked() and box.rows_host.isHidden()   # folded, its count in the title
    assert box.title.text().startswith("▸")
    box.title.click()
    assert box.rows_host.isVisibleTo(box) and box.title.text().startswith("▾")
