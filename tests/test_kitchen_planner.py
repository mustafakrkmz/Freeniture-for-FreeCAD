"""The smart kitchen (November 2026): a wall filled by the kitchen's rules, module by module, the work triangle;
the panel's step and the assistant's commands."""
import pytest

from mobilya import api
from mobilya.domain.appliances import DEFAULT_APPLIANCES
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import kitchen_checks
from mobilya.domain.room import new_opening, preset
from mobilya.services.kitchen import RunStyle
from mobilya.services.kitchen_planner import WIDTHS, module_units, plan_wall, planned_models, triangle
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

BAD = {"overlap", "hob_wall", "hob_tall", "hood_missing", "window_wall_unit"}


def _room():
    room = preset("single", [3600])
    return room.with_opening(new_opening(room, "window", 1, position=2200, width=800, height=1100, elevation=1100))


def _models(room, plan, models=()):
    return [{"name": f"P{i}", "label": u["label"], "parameters": u["spec"], "placement": u["placement"]}
            for i, u in enumerate(plan.items(room))] + list(models)


@pytest.mark.parametrize("seed", [0, 3])
def test_a_wall_is_filled_by_the_kitchens_rules(seed):
    room = _room()
    plan = plan_wall(room, [], 1, RunStyle(), seed=seed)
    floor = [p for p in plan.units if p.row == "floor"]
    assert {"fridge", "sink", "dishwasher", "cooking"} <= {p.module for p in floor}
    assert sum(p.width for p in floor) == pytest.approx(3600)                 # the wall full, nothing overlapping
    assert all(a.offset + a.width == pytest.approx(b.offset) for a, b in zip(floor, floor[1:]))
    sink = next(p for p in floor if p.module == "sink")
    assert sink.offset + sink.width / 2 == pytest.approx(2600)                # centred under the window
    assert all(p.width in WIDTHS for p in floor if p.module in ("drawers", "doors"))
    walls = [p for p in plan.units if p.row == "wall"]
    assert any(p.module == "hood" for p in walls)
    assert not any(p.offset < 3000 and p.offset + p.width > 2200 for p in walls)      # nothing over the window
    codes = {f.code for f in kitchen_checks(room, _models(room, plan))}
    assert not codes & BAD, codes
    for item in plan.items(room):
        Cabinet(**item["spec"])


def test_another_seed_gives_another_arrangement_and_nothing_is_added_twice():
    room = preset("single", [4500])
    plans = {plan_wall(room, [], 1, RunStyle(), seed=seed).summary() for seed in range(6)}
    assert len(plans) > 1
    fridge = module_units(room, [], 1, "fridge", RunStyle(), DEFAULT_APPLIANCES)
    models = [{"name": "F", "label": u["label"], "parameters": u["spec"], "placement": u["placement"]} for u in fridge]
    again = plan_wall(room, models, 1, RunStyle(), wants=("fridge", "sink"))
    assert "fridge" not in {p.module for p in again.units} and "sink" in {p.module for p in again.units}


def test_an_l_kitchen_turns_the_corner_without_overlaps_and_has_a_work_triangle():
    room = preset("l", [3000, 2300])
    first = plan_wall(room, [], 1, RunStyle(), wants=("fridge", "cooking", "wall_units"))
    models = _models(room, first)
    second = plan_wall(room, models, 2, RunStyle())
    every = planned_models(room, second, models)
    assert not {f.code for f in kitchen_checks(room, every)} & BAD
    found = triangle(every)
    assert found is not None and not found.in_line and "Çalışma üçgeni" in found.text()


def test_module_by_module_goes_to_the_next_free_place():
    room, models = _room(), []
    for key in ("fridge", "drawers", "cooking"):
        for unit in module_units(room, models, 1, key, RunStyle(), DEFAULT_APPLIANCES, with_wall=True):
            models.append({"name": f"M{len(models)}", "label": unit["label"], "parameters": unit["spec"],
                           "placement": unit["placement"]})
    floor = [m for m in models if m["placement"]["z"] == 0]
    assert [round(m["placement"]["x"]) for m in floor] == [0, 600, 1200]
    assert [m["label"] for m in models].count("Base cabinet 1") <= 1           # labels stay unique
    assert any(m["parameters"]["appliance"].startswith("hood") for m in models)    # a hood over the hob
    with pytest.raises(ValueError, match="yer yok"):
        module_units(preset("single", [500]), [], 1, "sink", RunStyle(), DEFAULT_APPLIANCES)


def test_the_assistant_fills_a_wall_and_adds_a_module(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Mutfak", "code": "K1"})
    session.execute("room_create", {"shape": "single", "wall_lengths": [3600]})
    preview = session.execute("kitchen_plan", {"wall": 1}, dry_run=True)
    assert preview["modules"] and preview["triangle"] and not session.cabinets()
    done = session.execute("kitchen_plan", {"wall": 1, "include": ["sink", "cooking"]})
    assert len(done["names"]) == len(session.cabinets()) > 0
    with pytest.raises(api.ApiError, match="yer yok"):              # the wall is full
        session.execute("kitchen_module", {"wall": 1, "module": "pantry"})


# --- the panel ------------------------------------------------------------------------------------
from tests.test_stage_k_gui import build_room, qt_app, window  # noqa: E402,F401 - shared fixtures


def test_the_kitchen_menu_and_its_smart_step(window):
    kitchen = build_room(window, "single", (3600,))
    choice = window.types.type_choice
    assert choice.buttons()[choice.findData("room")].text() == "Mutfak"
    assert kitchen.sections[3].title == "Akıllı mutfak"
    assert kitchen.plan is not None and "Buzdolabı" in kitchen.plan_preview.text()
    first = kitchen.plan.summary()
    kitchen.next_plan()
    assert kitchen.plan.summary() != first
    sent = []
    window._dispatch = lambda kind, payload: sent.append((kind, payload))
    kitchen.apply_plan()
    assert sent[-1][0] == "kitchen_create" and sent[-1][1]["title"] == "Fill a wall"
    kitchen.plan_mode.setCurrentIndex(kitchen.plan_mode.findData("modules"))
    assert not kitchen.module_grid.isHidden()
    kitchen.module_buttons["drawers"].click()
    assert sent[-1][1]["title"] == "Add a kitchen module" and len(sent[-1][1]["units"]) == 2      # with a wall unit


def test_an_opened_kitchen_step_goes_to_the_top(window):
    from mobilya.ui.qt import QApplication, QPoint
    kitchen = build_room(window, "single", (3600,))
    window.panel.resize(460, 900)
    window.panel.show()                                                 # as on the screen: the page is shown
    for section in (kitchen.sections[-1], kitchen.sections[2]):          # the last step too
        section.set_expanded(True)
        for _ in range(3):
            QApplication.processEvents()
        assert kitchen.scroll.verticalScrollBar().value() == section.mapTo(kitchen.scroll.widget(), QPoint(0, 0)).y() > 0
