"""November 2026: the settings centre as one place - every page by its key, a search in English and Turkish that
lights the setting it finds, a line of explanation under every setting, "Back to defaults" per page, the old entry
points opening the right page, and pages that fit a 900 × 640 window at the largest text size."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.services import defaults
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

KEYS = ["company", "defaults", "materials", "hardware", "joints", "cnc", "drawings", "render", "interface",
        "shortcuts", "steps",
        "assistant", "files", "hidden"]


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    yield w
    w._catalog_dirty = False
    w.panel.close()


def test_every_page_opens_by_its_key_and_the_old_entry_points_open_theirs(window, monkeypatch):
    center = window.open_settings(run=False)
    assert center.keys == KEYS and center.current_key() == "company"
    for key in KEYS:
        assert window.open_settings(key, run=False).current_key() == key
    assert window.open_settings(7, run=False).current_key() == "render"
    assert window.open_settings("nonsense", run=False).current_key() == "company"
    opened = []
    monkeypatch.setattr(window, "open_settings", lambda category=0, run=True: opened.append(category))
    window.open_catalogues()
    window.render.open_settings()
    assert opened == ["hardware", "render"]


def test_every_setting_has_a_line_that_explains_it(window):
    from mobilya.ui.qt import QFrame
    center = window.open_settings(run=False)
    for key in KEYS:
        rows = [r for r in center.page(key).findChildren(QFrame) if r.objectName() == "settingRow"]
        assert rows, key
        for row in rows:
            assert row.name_label.text().strip(), key
            assert row.hint is not None and row.hint.text().strip(), (key, row.name_label.text())


@pytest.mark.parametrize("words", ["kapak boslugu", "KAPAK BOŞLUĞU", "door gap", "testere payi", "saw kerf",
                                   "yazi boyu", "text size", "etiket olcusu"])
def test_the_search_finds_a_setting_in_both_languages_and_lights_it(window, words):
    center = window.open_settings(run=False)
    found = [e for e in center.matches(words) if e[0] >= 0 and e[4] is not None]
    assert found, words
    category, title = found[0][0], found[0][1]
    center.search.setText(words)
    assert center.right.currentWidget() is center.found_page and center.results.count() >= 1
    center.go_to(category, title)
    assert center.categories.currentRow() == category and center.search.text() == ""
    assert center.highlighted is found[0][4] and center.highlighted.property("found") is True
    center._unlight()
    assert found[0][4].property("found") is False


def test_nothing_found_says_so(window):
    center = window.open_settings(run=False)
    center.search.setText("zzqqx")
    assert center.results.count() == 0 and "zzqqx" in center.results_title.text()


def test_back_to_defaults_asks_first_and_puts_back_only_the_page(window):
    from mobilya.ui import access
    center = window.open_settings("interface", run=False)
    center.text_size.setCurrentIndex(2)
    assert access.text_scale(window) == pytest.approx(1.3)
    center.marks.setChecked(False)
    assert not center.reset_page(confirm=lambda text: False) and access.text_scale(window) == pytest.approx(1.3)
    assert center.reset_page(confirm=lambda text: True)
    assert access.text_scale(window) == pytest.approx(1.0) and window.marks_on
    center.open_page("defaults")
    center.defaults_cabinet.set_value("panel_thickness", 16)
    center.defaults_joints.set_value("connector", "confirmat")
    center.kerf_inputs["width"].setValue(8)
    assert window.prefs.get("kerfs")[0] == 8
    assert center.reset_page(confirm=lambda text: True)
    assert defaults.workshop(window.prefs) == {"connector": "confirmat"}         # the joints page's own stays
    assert window.prefs.get("kerfs") is None and center.kerf_inputs["width"].value() == 6
    center.open_page("files")
    assert center.reset_button.isHidden() and not center.reset_page(confirm=lambda text: True)


def test_the_render_page_keeps_its_settings_and_the_tab_follows(window):
    center = window.open_settings("render", run=False)
    box = center.render_inputs["light"]
    box.setCurrentIndex(box.findData("evening") if box.findData("evening") >= 0 else box.count() - 1)
    chosen = box.currentData()
    assert window.prefs.get("render_light") == chosen and window.render.light.currentData() == chosen
    center.render_checks["blend"].setChecked(True)
    assert window.prefs.get("render_blend") is True
    looks = center.open_material_looks(run=False)
    name, combo = next(iter(looks.looks.items()))
    combo.setCurrentIndex(1)
    looks.store()
    assert window.prefs.get("render_looks") == {name: combo.currentData()}
    center.reset_page(confirm=lambda text: True)
    assert window.prefs.get("render_light") == "studio" and window.prefs.get("render_blend") is False


def test_the_hardware_page_sets_the_systems_of_new_cabinets(window):
    center = window.open_settings("hardware", run=False)
    hinge = center.system_inputs["hinge"]
    key = hinge.itemData(1)
    hinge.setCurrentIndex(1)
    center.set_systems()
    assert window.prefs.get("hinge_system") == key and window.form.system_key("hinge") == key
    library = center.open_hardware_library(run=False)
    assert library.tabs.count() == 1 and library.unit() == "mm" and library.libraries() == list(window.catalog.libraries)
    center.reset_page(confirm=lambda text: True)
    assert window.prefs.get("hinge_system") == ""


def test_the_outputs_choices_are_the_same_in_both_places(window):
    center = window.open_settings("cnc", run=False)
    if center.cnc_mirrors:
        center.cnc_mirrors["svg"].setChecked(True)
        assert window.cnc_checks["svg"].isChecked()
    center.saw_inputs["kerf"].setValue(3)
    assert window.catalog.kerf == 3
    center.reset_page(confirm=lambda text: True)
    assert window.catalog.kerf == 4
    drawings = window.open_settings("drawings", run=False)
    for key, box in drawings.drawing_mirrors.items():
        box.setChecked(False)
        assert not getattr(window, key).isChecked()
    drawings.reset_page(confirm=lambda text: True)
    assert all(getattr(window, key).isChecked() for key in drawings.drawing_mirrors)


def test_a_unit_change_closes_the_centre_first(window, monkeypatch):
    from mobilya.ui import settings_center
    switched = []
    monkeypatch.setattr(settings_center, "_switch_unit", lambda app, code: switched.append(code))
    monkeypatch.setattr(settings_center.QTimer, "singleShot", lambda _ms, run: run())
    center = window.open_settings("interface", run=False)
    center.choose_unit("mm")
    assert switched == []
    center.choose_unit("in")
    assert switched == ["in"]


@pytest.mark.parametrize("scale", [1.0, 1.3])
def test_every_page_fits_a_900_by_640_window(window, scale):
    from mobilya.ui import access
    from mobilya.ui.qt import QApplication
    access.apply_text_scale(window, scale)
    center = window.open_settings(run=False)
    center.resize(900, 640)
    center.show()
    try:
        for index in range(len(center.keys)):
            center.categories.setCurrentRow(index)
            QApplication.processEvents()
            scroll = center.pages.currentWidget()
            assert scroll.widget().minimumSizeHint().width() <= scroll.viewport().width() + 1, center.keys[index]
            assert not scroll.horizontalScrollBar().isVisible()
    finally:
        center.close()
        access.apply_text_scale(window, 1.0)
