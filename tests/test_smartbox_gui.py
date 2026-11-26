"""November 2026 in the panel: Samet Smartbox drawers chosen on the Accessories step: the height, the load and the
colour rows, the note, the cabinet built with them, its hardware list and "This part" of a metal side."""
import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_f_gui import _pick, millimetres, qt_app, window  # noqa: F401 (fixtures)


def _visible(form, key: str) -> set:
    return {button.text() for button in form.choices[key].buttons() if not button.isHidden()}


def test_smartbox_in_the_form_and_the_cabinet(window):
    form = window.form
    form.set_spec(Cabinet(width=600, height=720, depth=560, drawer_count=3, drawer_height=0, shelf_count=0,
                          door_count=0))
    assert not form.row_visible("box_height")              # wooden drawer boxes: no metal box rows
    _pick(form.system_inputs["runner"], "samet_smartbox")
    assert form.row_visible("box_height") and form.row_visible("box_load") and form.row_visible("box_colour")
    assert _visible(form, "box_height") == {"Bordürsüz", "Tek bordürlü", "Çift bordürlü"}
    form.choices["box_height"].setCurrentIndex(form.choices["box_height"].findData("double"))
    form.choices["box_load"].setCurrentIndex(form.choices["box_load"].findData(65))
    form.choices["box_colour"].setCurrentIndex(form.choices["box_colour"].findData("grey"))
    spec = form.spec()
    assert (spec.runner_system.key, spec.box_height, spec.box_load, spec.box_colour) == \
        ("samet_smartbox", "double", 65, "grey")
    note = form.system_notes["runner"].text()
    assert "127142263" in note and "483" in note and "474" in note        # the package, the bottom, the back
    form.choices["box_height"].setCurrentIndex(0)
    assert form.spec().box_height == ""                                   # the lowest is the default
    window.create_cabinet()
    model = window._selected_model()
    assert Cabinet(**model["parameters"]).runner_system.key == "samet_smartbox" and not window.form_is_dirty()
    names = [window.hardware_table.item(r, 0).text() for r in range(window.hardware_table.rowCount())]
    assert any("127142263" in n for n in names)
    from mobilya.services.part_editor import describe
    page = describe(Cabinet(**model["parameters"]), ["drawer_1_side_l"])
    assert not page.settings and "Smartbox" in page.hint


def test_choosing_another_runner_takes_the_metal_box_values_away(window):
    form = window.form
    form.set_spec(Cabinet(width=600, height=720, depth=560, drawer_count=3, drawer_height=0, shelf_count=0,
                          door_count=0, runner_system="samet_smartbox", box_height="single", box_colour="grey"))
    assert form.spec().box_height == "single"
    _pick(form.system_inputs["runner"], "blum_tandem_plus_blumotion_560h")
    spec = form.spec()
    assert (spec.box_height, spec.box_load, spec.box_colour) == ("", 40, "") and not form.row_visible("box_height")
