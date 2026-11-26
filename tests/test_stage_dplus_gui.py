"""Stage D+ in the panel: one part changed after the rules (one Undo step each), the exception list, the new form
options (joints, trestle tables, arms, splay) and the cutting plan for the boards."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY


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
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _piece(window, spec: SolidFurniture) -> str:
    solid = window.solid
    solid.set_mode("solid")
    solid.form.set_spec(spec)
    solid.create_piece()
    return solid.selected


def test_one_part_is_changed_and_reset_one_undo_step_each(window):
    solid = window.solid
    _piece(window, SolidFurniture(stretchers="box"))
    assert solid.selected and not solid.part_button.isHidden()
    solid.part_button.setChecked(True)
    editor = solid.part_editor
    assert not editor.isHidden()
    editor.part_choice.setCurrentIndex(editor.part_choice.findData("leg_fl"))
    assert {item.key for item in editor.settings} == {"length_offset", "species"}
    editor.widgets["length_offset"].box.setValue(6)
    editor.apply_button.click()
    cad = window.cad
    assert cad.transactions[-1] == "Change part"
    model = solid._selected_model()
    assert [o.text() for o in SolidFurniture(**model["parameters"]).overrides] == ["leg_fl/length_offset=6"]
    box = solid.exceptions_box
    assert not box.isHidden() and [row.text for row in box.entries] == ["Ön Sol Ayak: 6 mm daha uzun (terazileme)"]
    assert solid.form.spec().overrides == SolidFurniture(**model["parameters"]).overrides and not solid.form_is_dirty()
    # An impossible change is refused with the reason, no Undo step.
    editor.part_choice.setCurrentIndex(editor.part_choice.findData("apron_front"))
    count = len(cad.transactions)
    assert solid.change_part("apron_front", [("height", 400)]) is False
    assert len(cad.transactions) == count
    box.buttons[0].click()
    assert cad.transactions[-1] == "Reset part to the rule" and box.isHidden()


def test_unapplied_form_edits_are_never_lost_by_a_part_change(window):
    solid = window.solid
    _piece(window, SolidFurniture())
    solid.form.inputs["length"].setValue(1500)
    assert solid.form_is_dirty()
    count = len(window.cad.transactions)
    assert solid.change_part("top_1", [("species", "Ceviz")]) is False
    assert len(window.cad.transactions) == count and solid.form.inputs["length"].value() == 1500


def test_the_form_offers_the_new_joints_trestles_arms_and_splay(window):
    form = window.solid.form
    form.set_spec(SolidFurniture(stretchers="sides"))
    assert form.row_visible("stretcher_tenon") and form.row_visible("tenon_style")
    form.set_spec(SolidFurniture(stretchers="box"))
    available = {data for data, button in zip(form.choices["stretcher_tenon"]._data,
                                              form.choices["stretcher_tenon"].buttons()) if not button.isHidden()}
    assert available == {"blind"}                                # through tenons would cross in the legs
    form.set_spec(PRESETS_BY_KEY["trestle_knockdown"].furniture())
    assert form.spec() == PRESETS_BY_KEY["trestle_knockdown"].furniture()
    assert form.row_visible("post_width") and not form.row_visible("leg_shape")
    form.set_spec(PRESETS_BY_KEY["armchair_turned"].furniture())
    assert form.spec() == PRESETS_BY_KEY["armchair_turned"].furniture() and form.row_visible("arm_height")
    form.arms_toggle.setChecked(False)
    assert form.spec().arm_height == 0
    form.set_spec(PRESETS_BY_KEY["splayed_coffee_table"].furniture())
    assert form.spec() == PRESETS_BY_KEY["splayed_coffee_table"].furniture() and form.row_visible("splay_x")


def test_the_cutting_plan_for_the_boards_is_written(window, tmp_path):
    solid = window.solid
    solid.set_mode("solid")
    solid.form.set_spec(PRESETS_BY_KEY["trestle_wedged"].furniture())
    solid.board_inputs["board_length"].setValue(2500)
    path = tmp_path / "kesim.pdf"
    solid.export_boards_path(path)
    assert path.stat().st_size > 5000
