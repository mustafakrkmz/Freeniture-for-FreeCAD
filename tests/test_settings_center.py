"""November 2026: the settings and management centre - the workshop's defaults of new cabinets and the order they are
resolved in, the cabinet form's steps in the user's order, the settings backup."""
import json
import os
import re
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.overrides import Override
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import defaults
from mobilya.services.machining import MachineProfile
from mobilya.services.materials import Catalog, SheetMaterial
from mobilya.services.preferences import Preferences
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


# ------------------------------------------------------------------------------------- the resolver (pure)
def test_the_more_specific_layer_wins_and_says_where_a_value_comes_from(tmp_path):
    prefs = Preferences(tmp_path)
    prefs.set(defaults.PREFERENCE, defaults.stored({"panel_thickness": 16, "connector": "confirmat", "depth": 580}))
    project = {"defaults": json.dumps(defaults.stored({"depth": 600}))}
    values, sources = defaults.resolve(("workshop", defaults.workshop(prefs)), ("project", defaults.project(project)))
    assert (values["panel_thickness"], sources["panel_thickness"]) == (16, "workshop")
    assert (values["depth"], sources["depth"]) == (600, "project")
    assert (values["width"], sources["width"]) == (Cabinet().width, "program")
    wall = Cabinet(depth=320, height=720)                    # a template's own depth comes before the workshop's
    made = defaults.new_cabinet(prefs, None, template=wall)
    assert made.depth == 320 and made.panel_thickness == 16 and made.connector == "confirmat"
    assert defaults.new_cabinet(prefs, project, template=wall).depth == 600          # the project's comes last


def test_broken_or_refused_defaults_fall_back_and_nothing_wrong_is_saved(tmp_path):
    assert defaults.read({"values": {"panel_thickness": "thick", "nonsense": 1, "connector": "glue",
                                     "front_thickness": 19}}) == {"front_thickness": 19.0}
    assert defaults.read("{not json") == {} and defaults.read({"version": 9, "values": {"depth": 500}}) == {"depth": 500}
    with pytest.raises(ValueError):
        defaults.stored({"panel_thickness": 0})
    assert MachineProfile().check() and pytest.raises(FurnitureError, MachineProfile(safe_z=0).check)


def test_a_thickness_the_catalogue_does_not_have_is_warned():
    catalog = Catalog(sheets=[SheetMaterial("Suntalam", 18), SheetMaterial("Suntalam", 8)])
    assert defaults.thickness_warning(catalog, "Suntalam", 18) == ""
    assert "18 mm" in defaults.thickness_warning(catalog, "Suntalam", 16)
    assert defaults.thickness_warning(catalog, "Masif Meşe", 27) == ""             # not in the catalogue at all


# ------------------------------------------------------------------------------------- the panel
@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    yield w
    w.panel.close()


def _last(window):
    return Cabinet(**window.project["cabinets"][-1]["parameters"])


def test_defaults_make_the_new_cabinets_and_leave_the_old_ones(window):
    window.create_cabinet()
    old = window.project["cabinets"][0]["parameters"]
    center = window.open_settings(run=False)
    carcass, fronts, joints = center.defaults_carcass, center.defaults_fronts, center.defaults_joints
    for editor, key, value in ((carcass, "panel_thickness", 16), (carcass, "back_thickness", 8),
                               (fronts, "front_thickness", 18), (fronts, "drawer_box_thickness", 15),
                               (joints, "connector", "confirmat")):
        assert editor.set_value(key, value)
    assert carcass.sources["panel_thickness"].text() == defaults.source_name("workshop")
    assert not carcass.set_value("panel_thickness", 0)                    # refused: the default stays
    window.fill_with_defaults()
    window.create_cabinet()
    new = _last(window)
    assert (new.panel_thickness, new.back_thickness, new.front_thickness, new.drawer_box_thickness, new.connector) \
        == (16, 8, 18, 15, "confirmat")
    assert window.project["cabinets"][0]["parameters"] == old                # a cabinet made before keeps its own
    assert Cabinet(**old).panel_thickness == 18


def test_project_defaults_come_first_and_applying_keeps_a_part_exception(window):
    window.create_cabinet()
    first = window.project["cabinets"][0]
    center = window.open_settings(run=False)
    center.defaults_carcass.set_value("panel_thickness", 16)
    center.defaults_carcass.scope.setCurrentIndex(1)                       # this project only
    center.defaults_carcass.set_value("panel_thickness", 19)
    assert defaults.workshop(window.prefs)["panel_thickness"] == 16
    window.fill_with_defaults()
    window.create_cabinet()
    assert _last(window).panel_thickness == 19
    own = Override("left", "material", "MDF Lam")                         # a part of the first cabinet with its own
    window.cad.resize_cabinet(window.document, first["name"], Cabinet(**{**first["parameters"], "overrides": (own,)}))
    window.refresh()
    assert center.defaults_carcass.apply_to_cabinets(confirm=lambda text: "19" in text) == 1
    changed = next(Cabinet(**m["parameters"]) for m in window.project["cabinets"] if m["name"] == first["name"])
    assert changed.panel_thickness == 19 and own in changed.overrides


def test_the_steps_keep_the_users_order_after_opening_again(window, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    center = window.open_settings(run=False)
    center.set_layout(["type", "drawers", "size"], ["fillers", "type"])           # the first step is never hidden
    order, hidden = window.form.layout_state()
    assert order[:3] == ["type", "drawers", "size"] and hidden == ["fillers"]
    again = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    try:
        assert again.form.layout_state() == (order, hidden)
        fillers = next(s for s in again.form.sections if s.key == "fillers")
        assert fillers.isHidden()
        again.open_settings(run=False).go_to(*next((e[0], e[1]) for e in again.open_settings(run=False).matches(
            "fillers") if e[0] < 0))
        assert not fillers.isHidden() and fillers.is_expanded()                  # found by the search
        layout = again.form.layout()
        assert layout.indexOf(next(s for s in again.form.sections if s.key == "drawers")) < \
            layout.indexOf(next(s for s in again.form.sections if s.key == "size"))
    finally:
        again.panel.close()
    center.set_layout([], [])
    assert window.form.layout_state()[1] == [] and window.form.layout_state()[0][1] == "size"


def test_the_search_finds_settings_in_every_category(window):
    center = window.open_settings(run=False)
    assert center.categories.count() == 14
    for words in ("minifix", "logo", "markup", "drawer bottom", "stok", "blender", "kerf", "inch", "woodwop",
                  "label size", "text size"):
        assert center.matches(words), words


def test_a_markup_change_reaches_new_quotes_and_is_told_apart_from_the_margin(window):
    center = window.open_settings(run=False)
    center.rates["margin"].setValue(25)
    assert window.quote_panel.settings.quote["margin"] == 25
    assert re.search(r"\b20[.,]0\b", center.margin_note.text())          # 25 on cost is a 20 % margin of the price


def test_settings_are_backed_up_and_restored_after_a_preview(window, tmp_path):
    center = window.open_settings(run=False)
    center.defaults_carcass.set_value("panel_thickness", 16)
    backup = center.export_settings(tmp_path / "backup.json")
    center.defaults_carcass.set_value("panel_thickness", 25)
    seen = []
    assert center.import_settings(backup, confirm=lambda keys: seen.extend(keys) or True) >= 1
    assert defaults.PREFERENCE in seen and defaults.workshop(window.prefs)["panel_thickness"] == 16
    assert (window.settings.data_dir / "preferences.json.bak").is_file()
    legacy = tmp_path / "preferences.json"                              # an older plain preferences file
    legacy.write_text(json.dumps({"unit": "mm", "cabinet_defaults": {"depth": 590}}), encoding="utf-8")
    assert center.import_settings(legacy, confirm=lambda keys: True) and defaults.workshop(window.prefs) == {"depth": 590}
    (tmp_path / "bad.json").write_text("[1, 2]", encoding="utf-8")
    assert center.import_settings(tmp_path / "bad.json") == 0
    assert center.message.text() == tr("This is not a Freeniture settings file.")


def test_the_language_is_chosen_on_the_interface_page_and_the_gear_is_on_the_toolbar(window, monkeypatch):
    """November 2026: the panel's top row (New, Open, Save, ⚙) left for the Freeniture toolbar, first there; the
    interface language is chosen on the "Interface" page; the render is the last output tab."""
    import mobilya.i18n as i18n
    from mobilya.ui import commands, settings_center
    bar = dict(commands.TOOLBARS)["Freeniture"]
    assert bar[:3] == ["Mobilya_NewProject", "Mobilya_OpenProject", "Mobilya_Save"]
    # November 2026: the toolbars in the order of the work; the settings with the help, the render on its tab
    assert "Mobilya_Settings" in dict(commands.TOOLBARS)["Help"] and "Mobilya_Render" in commands.UNLISTED
    assert window.project_bar.isHidden() and window.can("save") == window.save_button.isEnabled()
    assert window.tabs.indexOf(window.render.tab) == window.tabs.count() - 1
    center = window.open_settings("interface", run=False)
    assert center.current_key() == "interface"
    page = center.pages.currentWidget().widget()
    assert center.language in page.findChildren(type(center.language))
    assert {"en", "tr"} <= {center.language.itemData(i) for i in range(center.language.count())}
    assert center.matches("language") and center.matches("dil")
    switched = []
    monkeypatch.setattr(settings_center, "_switch_language", switched.append)
    monkeypatch.setattr(settings_center.QTimer, "singleShot", lambda _ms, run: run())
    center.choose_language(i18n.language())                       # the same language: nothing happens
    assert switched == []
    other = "tr" if i18n.language() == "en" else "en"
    center.choose_language(other)
    assert switched == [other]
