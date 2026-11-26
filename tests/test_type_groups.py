"""October 2026: the furniture types in two rows (board furniture, solid wood, the room; then how board furniture is
designed), the template list grouped by what the templates are for, and the menu's design submenu holding the materials, the holes and joints and the templates."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.presets import GROUPS, HIDDEN, PRESETS, PRESETS_BY_KEY, listed
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


def test_every_template_is_in_one_group():
    keys = [key for _, group in GROUPS for key in listed(group)]
    assert len(keys) == len(set(keys)) and all(key in PRESETS_BY_KEY for key in keys)
    assert sorted(keys + list(HIDDEN)) == sorted(p.key for p in PRESETS)    # the others are kept out of the list
    assert not set(keys) & set(HIDDEN)
    assert "Tables, desks and benches" in dict(GROUPS)
    # November 2026, the owner's kitchen: doors, a drawer and doors, 3 drawers, 4 drawers
    assert dict(GROUPS)["Kitchen"] == ("kitchen_base", "kitchen_combo_base", "kitchen_drawer_base",
                                       "kitchen_drawer_base_4")
    assert PRESETS_BY_KEY["kitchen_drawer_base_4"].cabinet().drawer_count == 4
    assert {"shaker_base", "gola_drawer_base"} <= set(HIDDEN)


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    yield w
    w.panel.close()


def test_the_types_in_two_rows_and_the_board_furniture_keeps_its_way(window):
    solid = window.solid
    families, methods = solid.family_choice, solid.method_choice
    assert [families._data[i] for i in range(families.count())] == ["board", "solid", "room"]
    assert [methods._data[i] for i in range(methods.count())] == ["cabinet", "canvas", "bound"]
    assert solid.type_choice.isHidden() and not methods.isHidden()
    methods.buttons()[1].click()                                         # Canvas
    assert solid.type_choice.currentData() == "canvas"
    families.buttons()[1].click()                                        # Solid wood: no board ways
    assert solid.type_choice.currentData() == "solid" and methods.isHidden()
    families.buttons()[0].click()                                        # back to the way used last
    assert solid.type_choice.currentData() == "canvas" and not methods.isHidden()
    solid.type_choice.setCurrentIndex(solid.type_choice.findData("room"))   # a lesson or a page sets it
    assert families.currentData() == "room" and methods.isHidden()


def test_the_template_list_is_grouped(window):
    combo = window.preset_selector
    headings = [i for i in range(combo.count()) if str(combo.itemData(i)).startswith("group:")]
    assert len(headings) == len([group for group, keys in GROUPS if keys]) and headings[0] == 0   # none when empty
    assert not any(combo.model().item(i).isEnabled() for i in headings)
    assert combo.currentData() == "carcass"
    last = max(combo.findData(key) for _, keys in GROUPS for key in listed(keys))
    assert combo.findData("own:__manage__") > last                       # the own templates after them
    combo.setCurrentIndex(combo.findData("kitchen_wall"))
    window.apply_preset()
    assert window.inputs["depth"].value() == 320
    combo.setCurrentIndex(headings[1])                                   # a heading: nothing changes
    window.apply_preset()
    assert window.inputs["depth"].value() == 320


def test_the_design_menu_holds_the_materials_the_holes_and_the_templates():
    from mobilya.ui import commands
    menus = dict(commands.MENUS)
    design = menus[("Design",)]
    for name in ("Mobilya_Materials", "Mobilya_EdgeBands", "Mobilya_Stock", "Mobilya_SaveTemplate",
                 "Mobilya_OwnTemplates"):
        assert name in design
    assert "Mobilya_Stock" not in menus[("Outputs",)] and "Mobilya_ProductionRules" not in menus[("Settings",)]
    holes = menus[("Holes and connectors",)]                       # October 2026: their own menu
    assert holes.index("Mobilya_HoleTemplates") + 1 == holes.index("Mobilya_Connectors")       # own connectors
    assert holes.index("Mobilya_Connectors") + 1 == holes.index("Mobilya_ProductionRules")


def test_the_template_menu_opens_a_submenu_per_group(window):
    """November 2026: Empty starts ▸ …, Kitchen ▸ …: choosing in a submenu applies the template, as the list did."""
    from mobilya.i18n import tr
    button = window.form.preset_button
    assert window.preset_selector.isHidden() and not button.isHidden()
    assert button.text() == f"{tr('Empty starts')} ▸ {PRESETS_BY_KEY['carcass'].title}"
    button.rebuild()
    menus = {action.text(): action.menu() for action in button.menu_.actions() if action.menu() is not None}
    assert list(menus)[:2] == [tr("Empty starts"), tr("Kitchen")] and tr("Own templates") in list(menus)[-1]
    kitchen = [action.text() for action in menus[tr("Kitchen")].actions()]
    assert kitchen == [PRESETS_BY_KEY[k].title for k in dict(GROUPS)["Kitchen"]]
    walls = menus[tr("Kitchen wall cabinets")].actions()
    assert walls[1].isSeparator() and not walls[0].isSeparator()      # a line between the straight and the corners
    choice = next(a for a in menus[tr("Kitchen")].actions() if a.text() == PRESETS_BY_KEY["kitchen_drawer_base_4"].title)
    choice.trigger()
    assert window.preset_selector.currentData() == "kitchen_drawer_base_4"
    assert window.inputs["drawer_count"].value() == 4                 # applied at once
    assert button.text() == f"{tr('Kitchen')} ▸ {PRESETS_BY_KEY['kitchen_drawer_base_4'].title}"
    button.rebuild()
    assert not any(a.text() == PRESETS_BY_KEY["shaker_base"].title for m in
                   (x.menu() for x in button.menu_.actions() if x.menu()) for a in m.actions())
