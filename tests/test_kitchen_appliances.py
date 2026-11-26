"""November 2026: an appliance in one or two clicks, its refusals with their fixes, the hardware and accessories of
a kitchen cabinet and the worktop of the whole kitchen (services.kitchen and the kitchen panel)."""
from dataclasses import asdict

import pytest

from mobilya import api
from mobilya.domain.appliances import DEFAULT_APPLIANCES, find_type
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import attachment
from mobilya.domain.room import preset
from mobilya.services.kitchen import Refusal, RunStyle, appliance_hosts, hardware_changes, plan_appliance
from mobilya.services.kitchen_planner import module_units
from mobilya.settings import Settings
from tests.api_fakes import ApiCad


def _models(room, *modules, wall=1):
    models = []
    for key in modules:
        for unit in module_units(room, models, wall, key, RunStyle.from_models(models), DEFAULT_APPLIANCES):
            models.append({"name": f"M{len(models)}", "label": unit["label"], "parameters": unit["spec"],
                           "placement": unit["placement"]})
    return models


def _type(key):
    return find_type(DEFAULT_APPLIANCES, key)


# --- the service ----------------------------------------------------------------------------------
def test_a_full_wall_is_refused_with_the_walls_and_the_narrower_model_that_fit():
    room = preset("l", [2850, 2400])
    models = _models(room, "drawers", "doors", "drawers", "doors")          # 450 mm left on wall 1
    with pytest.raises(Refusal) as found:
        plan_appliance(room, models, DEFAULT_APPLIANCES, _type("dishwasher_60_integrated"), wall=1)
    fixes = [fix.args() for fix in found.value.fixes]
    assert {"wall": 2} in fixes and {"appliance": "dishwasher_45_integrated"} in fixes
    assert "450" in str(found.value)
    plan = plan_appliance(room, models, DEFAULT_APPLIANCES, _type("dishwasher_45_integrated"), wall=1)
    assert plan.wall == 1 and plan.offset == pytest.approx(2400)
    # Automatic: the next wall where it fits, never past the end of a wall.
    plan = plan_appliance(room, models, DEFAULT_APPLIANCES, _type("dishwasher_60_integrated"))
    assert plan.wall == 2


def test_an_offset_past_the_end_of_the_wall_is_refused():
    room = preset("single", [1800])
    with pytest.raises(Refusal) as found:
        plan_appliance(room, [], DEFAULT_APPLIANCES, _type("fridge_free_60"), wall=1, offset=1500)
    assert [fix.args() for fix in found.value.fixes] == [{"offset": None}]


def test_an_oven_goes_into_a_tall_cabinet_and_a_narrow_one_is_refused_with_a_new_cabinet_offered():
    room = preset("single", [3600])
    models = _models(room, "pantry", "doors")
    style = RunStyle.from_models(models)
    oven = _type("oven_60")
    assert appliance_hosts(models, oven, style) == ["M0", "M1"]              # the tall one and the 600 base one
    plan = plan_appliance(room, models, DEFAULT_APPLIANCES, oven, host="M0")
    assert plan.host["name"] == "M0" and plan.spec.niche_appliances == "oven_60"
    assert plan.spec.niche_bottom == pytest.approx(style.height) and plan.spec.width == 600
    fridge = plan_appliance(room, models, DEFAULT_APPLIANCES, _type("fridge_builtin_178"), host="M0")
    assert fridge.spec.niche_front == "door"
    narrow = _models(room, "pantry")
    narrow[0]["parameters"] = asdict(Cabinet(**{**narrow[0]["parameters"], "width": 400.0, "door_count": 1}))
    with pytest.raises(Refusal) as found:
        plan_appliance(room, narrow, DEFAULT_APPLIANCES, oven, host="M0")
    assert "364" in str(found.value) and [fix.args() for fix in found.value.fixes] == [{"host": ""}]
    with pytest.raises(Refusal):                                             # a sink never over an oven
        plan_appliance(room, [{**models[0], "parameters": asdict(plan.spec)}], DEFAULT_APPLIANCES,
                       _type("sink_single"), host="M0")


def test_a_hood_goes_over_the_hob_when_the_space_is_free():
    room = preset("single", [3600])
    models = _models(room, "drawers", "cooking", "doors")
    plan = plan_appliance(room, models, DEFAULT_APPLIANCES, _type("hood_chimney_60"))
    hob = attachment(room, models[1])
    assert plan.over_hob and plan.wall == 1 and plan.offset == pytest.approx(hob.offset)


def test_the_same_hardware_reaches_only_the_cabinets_it_is_for():
    from mobilya.domain.suppliers import shipped_libraries
    room = preset("single", [3600])
    models = _models(room, "drawers", "doors", "dishwasher")
    changed, refused = hardware_changes(models, {"handle_type": "knob", "handle_model": "round"})
    assert [m["name"] for m, _ in changed] == ["M0", "M1"] and not refused     # not the dishwasher's slot
    assert all(new.handle_type == "knob" for _, new in changed)
    hinge = next(s for library in shipped_libraries() for s in library.systems("hinge"))
    changed, _ = hardware_changes(models, {"hinge_system": hinge})
    assert [m["name"] for m, _ in changed] == ["M1"]                           # only the door cabinet has hinges


def test_the_assistant_gets_the_fixes_of_a_refusal(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Mutfak", "code": "K1"})
    session.execute("room_create", {"shape": "l", "wall_lengths": [1200, 2400]})
    session.execute("appliance_add", {"appliance": "dishwasher_60_integrated", "wall": 1})
    session.execute("appliance_add", {"appliance": "dishwasher_60_integrated", "wall": 1})
    with pytest.raises(api.ApiError, match="wall=2"):
        session.execute("appliance_add", {"appliance": "dishwasher_60_integrated", "wall": 1})


# --- the panel ------------------------------------------------------------------------------------
from tests.test_stage_k_gui import build_room, click, qt_app, room_mode, window  # noqa: E402,F401 - shared fixtures


def test_the_steps_follow_the_kitchen_and_get_the_whole_panel(window):
    kitchen = room_mode(window)
    keys = [kitchen.appliance_section, kitchen.island_section, kitchen.hardware_section, kitchen.worktop_section,
            kitchen.checks_section]
    assert keys == [4, 5, 6, 7, 8] and len(kitchen.sections) == 9
    assert window.tree_splitter.isHidden()                  # the empty cabinet steps no longer take half the panel
    assert all(note.text() for note in kitchen.room_notes)   # no room yet: each step says what to do first
    kitchen = build_room(window, "single", (3600,))
    assert not any(note.text() for note in kitchen.room_notes)
    window.solid.type_choice.setCurrentIndex(0)
    assert not window.tree_splitter.isHidden()


def test_an_appliance_from_the_gallery_in_two_clicks(window):
    from mobilya.ui.qt import QToolButton
    kitchen = build_room(window, "single", (3600,))
    for button in kitchen.kind_buttons.values():
        assert isinstance(button, QToolButton) and not button.icon().isNull() and button.text()
    kitchen.kind_buttons["dishwasher"].click()
    gallery = kitchen.type_choice
    assert gallery.count() == 4 and all("×" in gallery.item(i).text() for i in range(gallery.count()))
    assert not gallery.item(0).icon().isNull()
    assert kitchen.appliance_note.text().startswith("→ ") and kitchen.add_appliance_button.isEnabled()
    click(kitchen.add_appliance_button)
    (model,) = window.project["cabinets"]
    assert Cabinet(**model["parameters"]).appliance == gallery.itemData(0)


def test_a_full_wall_offers_another_wall_and_the_fix_is_one_click(window):
    kitchen = build_room(window, "l", (1200, 2400))
    for _ in range(2):
        kitchen.kind_buttons["dishwasher"].click()
        click(kitchen.add_appliance_button)
    kitchen.kind_buttons["dishwasher"].click()
    kitchen.appliance_wall.setCurrentIndex(kitchen.appliance_wall.findData(1))
    assert kitchen.appliance_note.text().startswith("⚠") and not kitchen.add_appliance_button.isEnabled()
    shown = [b for b in kitchen.fix_buttons if not b.isHidden()]
    wall_fix = next(b for b in shown if b.property("fix") == {"wall": 2})
    click(wall_fix)
    assert kitchen.appliance_wall.currentData() == 2 and kitchen.add_appliance_button.isEnabled()
    click(kitchen.add_appliance_button)
    assert attachment(kitchen.room(), window.project["cabinets"][-1]).wall == 2


def test_an_oven_goes_into_the_selected_tall_cabinet(window):
    kitchen = build_room(window, "single", (3600,))
    kitchen.plan_mode.setCurrentIndex(kitchen.plan_mode.findData("modules"))
    kitchen.add_module("pantry")
    pantry = window.project["cabinets"][0]["name"]
    window.select_cabinet(pantry)
    kitchen.kind_buttons["oven"].click()
    assert kitchen.host_choice.itemData(1) == pantry               # the selected cabinet first
    kitchen.host_choice.setCurrentIndex(1)
    assert kitchen.variant_choice.isHidden() and kitchen.appliance_wall.isHidden()
    click(kitchen.add_appliance_button)
    spec = Cabinet(**window.project["cabinets"][0]["parameters"])
    assert spec.niche_appliances == "oven_60" and len(window.project["cabinets"]) == 1


def test_the_whole_kitchen_gets_other_handles_in_one_step(window):
    kitchen = room_mode(window)
    kitchen.use_template("straight_36")
    kitchen.hw_scope.setCurrentIndex(kitchen.hw_scope.findData("all"))
    assert not kitchen.hw_apply.isEnabled()                         # nothing chosen yet
    kitchen.hw_handle.setCurrentIndex(kitchen.hw_handle.findData("knob"))
    assert not kitchen.hw_handle_gallery.isHidden()
    count = len(window.cad.transactions)
    click(kitchen.hw_apply)
    assert len(window.cad.transactions) == count + 1                # one Undo step
    for model in window.project["cabinets"]:
        spec = Cabinet(**model["parameters"])
        assert spec.handle_type == "knob" or not spec.has_fronts or spec.is_gap


def test_a_corner_unit_takes_a_carousel_and_a_door_cabinet_baskets(window):
    kitchen = room_mode(window)
    kitchen.use_template("l_30_23")
    models = window.project["cabinets"]
    corner = next(m for m in models if Cabinet(**m["parameters"]).corner_type == "l_shape")
    window.select_cabinet(corner["name"])
    kitchen.controls()
    assert not kitchen.hw_corner.isHidden() and kitchen.hw_basket.isHidden()
    kitchen.hw_corner.setCurrentIndex(kitchen.hw_corner.findData("carousel"))
    click(kitchen.hw_apply)
    spec = Cabinet(**next(m for m in window.project["cabinets"] if m["name"] == corner["name"])["parameters"])
    assert spec.corner_fitting == "carousel" and spec.shelf_count == 0
    door = next(m for m in window.project["cabinets"] if (s := Cabinet(**m["parameters"])).door_count == 1
                and s.width == 300 and m["placement"].get("z", 0) < 300)
    window.select_cabinet(door["name"])
    kitchen.controls()
    assert not kitchen.hw_basket.isHidden() and kitchen.hw_corner.isHidden()
    kitchen.hw_basket.setCurrentIndex(kitchen.hw_basket.findData("bottom"))
    click(kitchen.hw_apply)
    spec = Cabinet(**next(m for m in window.project["cabinets"] if m["name"] == door["name"])["parameters"])
    assert [t.split(":")[1] for t in spec.gap_fittings] == ["basket"]


def test_the_worktop_of_every_base_cabinet_in_one_step(window):
    kitchen = room_mode(window)
    kitchen.use_template("straight_36")
    assert not kitchen.worktop_button.isEnabled()                   # nothing changed yet
    kitchen.worktop_thickness.setValue(40)
    assert kitchen.worktop_button.isEnabled()
    click(kitchen.worktop_button)
    tops = [Cabinet(**m["parameters"]) for m in window.project["cabinets"]
            if Cabinet(**m["parameters"]).worktop_thickness]
    assert tops and all(s.worktop_thickness == 40 for s in tops)
