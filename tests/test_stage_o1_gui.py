"""Stage O1 in the panel and on paper: the selected cabinet's part exceptions above the form (reset/remove, one
Undo step each, unapplied form edits protected, new cabinets from the rules) and the drawing sheet with them."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.overrides import Override
from mobilya.services import overrides as ov
from tests.test_stage_o1 import TALL


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_the_drawings_and_pdfs_paint_exceptions(tmp_path, qt_app):
    from mobilya.ui.drawing_pdf import DrawingSheet, write_drawing_pdf
    from mobilya.ui.drawing_pdf import _notes
    spec = ov.change(TALL, [("door_1", "style", "glass"), ("door_2", "handle", "knob"), ("shelf_02", "rows", 2)])
    notes = _notes(spec)
    assert any("(düz / camlı)" in n for n in notes)                 # the doors as built, not the rule's style
    assert any("bazıları parçaya özel ayarla" in n for n in notes)   # no "equal spacing" when a shelf moved
    assert notes[-1].startswith("Kuraldan farklı yapılanlar: Kapak 1: Camlı kapak")
    assert _notes(TALL)[-1].startswith("4 raf, net aralık")         # without exceptions: as before
    path = tmp_path / "o1.pdf"
    write_drawing_pdf([DrawingSheet("Camlı", spec, 0.0)], path)
    assert path.stat().st_size > 10_000


# ------------------------------------------------------------------------------------- the panel
@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.kitchen_fakes import MemoryCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _with_cabinet(window, spec: Cabinet) -> str:
    window.form.set_spec(spec)
    window.create_cabinet()
    return window.selected


def test_the_panel_lists_a_cabinets_exceptions_and_resets_them_one_undo_step_each(window):
    spec = ov.change(Cabinet(shelf_count=3, door_count=1), [("shelf_03", "rows", -1), ("door_1", "handle", "knob")])
    name = _with_cabinet(window, spec)
    box = window.exceptions_box
    assert not box.isHidden() and len(box.buttons) == 2
    assert "Parçaya özel ayarlar: 2" in box.title.text()
    assert [row.text for row in box.entries] == ["Kapak 1: Düğme kulp", "Raf 3: pim sırasında 32 mm aşağıda (1 × 32 mm)"]
    assert [b.text() for b in box.buttons] == ["Kurala dön", "Kurala dön"]
    # The form carries the exceptions: applying another width keeps them.
    assert window.form.spec().overrides == spec.overrides and not window.form_is_dirty()
    box.buttons[0].click()
    assert window.cad.transactions[-1] == "Reset part to the rule"
    model = window._selected_model()
    assert Cabinet(**model["parameters"]).overrides == (Override("shelf_03", "rows", -1),)
    assert len(box.buttons) == 1 and window.form.spec().overrides == (Override("shelf_03", "rows", -1),)
    assert window.selected == name


def test_an_orphan_is_shown_with_its_reason_and_removed_on_request(window):
    spec = ov.set_value(Cabinet(shelf_count=3), "shelf_03", "deleted", True)
    _with_cabinet(window, spec)
    window.form.inputs["shelf_count"].setValue(2)
    window.update_cabinet()                                         # the rule takes shelf 3 away
    box = window.exceptions_box
    row, = box.entries
    assert row.state == "orphan" and box.buttons[0].text() == "Kaldır"
    assert "(1 tanesi uygulanmadı)" in box.title.text()
    assert any("uygulanmadı" in w.message for _, w in window.analysis.warnings)
    box.buttons[0].click()
    assert window.cad.transactions[-1] == "Remove part exception" and box.isHidden()


def test_unapplied_form_edits_are_never_lost_by_a_reset(window):
    _with_cabinet(window, ov.set_value(Cabinet(shelf_count=2, door_count=1), "door_1", "hinge_side", "right"))
    window.form.inputs["width"].setValue(700)
    assert window.form_is_dirty()
    count = len(window.cad.transactions)
    assert window.reset_exception("door_1", "hinge_side") is False
    assert len(window.cad.transactions) == count and window.form.inputs["width"].value() == 700
    assert "Önce formdaki değişiklikleri" in window.message_label.text()


def test_a_new_cabinet_starts_from_the_rules_and_a_template_keeps_the_exceptions(window):
    spec = ov.set_value(TALL, "shelf_04", "deleted", True)
    _with_cabinet(window, spec)
    window.preset_selector.setCurrentIndex(window.preset_selector.findData("wardrobe"))
    window.apply_preset()
    assert window.form.spec().overrides == spec.overrides           # kept, now listed as without a part
    window._enter_create_mode()
    assert window.form.spec().overrides == () and window.exceptions_box.isHidden()
