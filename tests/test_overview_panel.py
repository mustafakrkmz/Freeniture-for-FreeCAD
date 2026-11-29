"""The new left panel (November 2026, in trial): the cabinet at a glance, a drawing to click, the steps as tiles and a
search for the settings; off (the default) the panel is exactly as it was."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.settings import Settings
from mobilya.ui.app import MobilyaApp
from mobilya.ui.overview import PREFERENCE, step_of_role
from mobilya.ui.qt import QApplication
from tests.kitchen_fakes import MemoryCad


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
    w.panel.resize(420, 760)
    w.panel.show()
    QApplication.processEvents()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def test_off_the_panel_is_as_it_was(window):
    assert not window.modern_panel()
    assert window.overview_scroll.isHidden() and window.back_bar.isHidden()
    assert not window.form_scroll.isHidden() and not window.help_box.isHidden()
    window.show_overview()                      # asked for while off: nothing changes
    assert window.overview_scroll.isHidden()


def test_on_the_overview_comes_first_and_its_tiles_open_the_steps(window):
    window.set_modern_panel(True)
    assert window.prefs.get(PREFERENCE) is True
    assert window.overview_shown() and window.form_scroll.isHidden()
    shown = [s for s in window.form._order if not s.isHidden()]
    tiles = [b for b in window.overview._tile_buttons.values() if not b.isHidden()]
    assert len(tiles) == len(shown)
    window.overview._tile_buttons["doors"].click()
    QApplication.processEvents()
    assert not window.form_scroll.isHidden() and not window.back_bar.isHidden()
    assert window.form.step("doors").is_expanded()
    window.back_button.click()
    assert window.overview_shown()
    window.set_modern_panel(False)
    assert window.overview_scroll.isHidden() and not window.form_scroll.isHidden()


def test_the_search_and_the_chips_go_to_a_setting(window):
    window.set_modern_panel(True)
    entry = next(text for text, (kind, key) in window.overview._entries.items() if kind == "field" and key == "width")
    window.overview._chosen(entry)
    QApplication.processEvents()
    assert window.form.step("size").is_expanded() and not window.form_scroll.isHidden()
    window.show_overview()
    window.overview.chips["depth"].click()
    QApplication.processEvents()
    assert window.form.step("size").is_expanded()
    window.show_overview()
    window.overview._chosen("nothing like this")              # no match: the overview stays
    assert window.overview_shown()


def test_a_part_clicked_in_the_drawing(window):
    window.set_modern_panel(True)
    roles = [role for role, _, _ in window.overview.front._boards]
    assert "left" in roles
    window.overview.part_requested.emit("shelf_01")         # a new cabinet: the step that sets it
    assert window.form.step("inside").is_expanded()
    window.new_project()
    window.create_cabinet()
    window.show_overview()
    window.overview.part_requested.emit("left")             # a cabinet in the model: "This part"
    assert window.cabinet_stack.currentWidget() is window.part_scroll
    window.close_part_page()
    assert step_of_role("door_b2_11") == "doors" and step_of_role("ishelf_b1g2_1") == "inside"
    assert step_of_role("left") == "size"


def test_the_furniture_type_switch_stays_above_the_steps(window):
    layout = window.panel.layout()
    switch = window.types.type_choice.parentWidget()
    while switch.parentWidget() is not window.panel:
        switch = switch.parentWidget()
    assert 0 <= layout.indexOf(switch) < layout.indexOf(window.tree_splitter)


def test_the_settings_turn_it_on_and_off(window):
    dialog = window.open_settings(run=False)
    box = next(b for b in dialog.findChildren(type(window.fronts_checkbox)) if "New panel" in b.text()
               or "Yeni panel" in b.text())
    box.setChecked(True)
    assert window.modern_panel() and window.overview_shown()
    box.setChecked(False)
    assert not window.modern_panel()
    dialog.close()


def test_the_switcher_goes_from_cabinet_to_cabinet(window):
    window.set_modern_panel(True)
    assert window.overview.switcher.isHidden()              # no cabinets yet
    window.new_project()
    window.create_cabinet()
    first = window.selected
    window._enter_create_mode()
    window.create_cabinet()
    second = window.selected
    assert first != second and not window.overview.switcher.isHidden()
    switcher = window.overview.switcher
    switcher.activated.emit(switcher.findData(first))
    assert window.selected == first
    switcher.activated.emit(switcher.findData(""))
    assert window.selected is None and window.overview_shown()
