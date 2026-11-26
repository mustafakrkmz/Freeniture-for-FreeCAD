"""November 2026: solid-wood furniture, the canvas and bound parts are experimental: hidden for users (no type
button, menu entry, lesson or assistant command) until ⚙ › Hidden menus shows them; nothing is taken away."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya import experimental
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


@pytest.fixture
def hidden():
    experimental.set_enabled(False)
    yield
    experimental.set_enabled(True)          # the other tests see them (conftest)


@pytest.fixture
def window(qt_app, tmp_path, hidden):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    yield w
    w.panel.close()


def _shown(choice):
    return {data for data, button in zip(choice._data, choice.buttons()) if not button.isHidden()}


def test_hidden_features_leave_the_menus_the_lessons_and_the_assistant(hidden):
    from mobilya.services import lessons
    from mobilya.ui import commands
    from mobilya.ui.lesson_box import shown_lessons
    names = [name for _, group in commands.shown_menus() + commands.shown_toolbars() for name in group]
    assert "Mobilya_EditInCanvas" not in names and "Mobilya_AddCabinet" in names
    for _, group in commands.shown_menus() + commands.shown_toolbars():
        assert group[0] != "Separator" and group[-1] != "Separator"
        assert all(not (a == b == "Separator") for a, b in zip(group, group[1:]))
    keys = {lesson.key for lesson in shown_lessons()}
    assert keys.isdisjoint(experimental.LESSONS) and "first_cabinet" in keys
    assert len(shown_lessons()) == len(lessons.lessons()) - len(experimental.LESSONS)
    for name in ("solid_create", "canvas_split", "bound_create", "face_box_create"):
        assert experimental.command_hidden(name)
    assert not experimental.command_hidden("cabinet_create")
    experimental.set_enabled(True)
    assert commands.shown_menus() == commands.MENUS and not experimental.command_hidden("solid_create")


def test_the_panel_offers_cabinets_and_the_kitchen_until_the_features_are_shown(window):
    solid = window.solid
    assert _shown(solid.family_choice) == {"board", "room"}
    assert solid.method_choice.isHidden()                         # only "Cabinet": no row to choose from
    assert not window.tabs.isTabVisible(window.tabs.indexOf(solid.tab))
    center = window.open_settings(run=False)
    titles = [center.categories.item(i).text() for i in range(center.categories.count())]
    from mobilya.i18n import tr
    assert titles[-1] == tr("Hidden menus") and not center.experimental.isChecked()
    assert center.matches("deneysel") and center.matches("tuval")
    center.experimental.setChecked(True)
    assert experimental.enabled()
    assert _shown(solid.family_choice) == {"board", "solid", "room"}
    assert _shown(solid.method_choice) == {"cabinet", "canvas", "bound"} and not solid.method_choice.isHidden()
    assert window.tabs.isTabVisible(window.tabs.indexOf(solid.tab))
    center.experimental.setChecked(False)
    assert not experimental.enabled() and solid.method_choice.isHidden()


def test_a_type_in_use_keeps_its_button_while_hidden(window):
    solid = window.solid
    solid.type_choice.setCurrentIndex(solid.type_choice.findData("bound"))     # e.g. a bound part picked in 3D
    assert "bound" in _shown(solid.method_choice) and not solid.method_choice.isHidden()
    solid.type_choice.setCurrentIndex(solid.type_choice.findData("cabinet"))
    assert solid.method_choice.isHidden()


def test_the_canvas_command_is_refused_while_hidden(window, monkeypatch):
    from mobilya.ui import commands, workbench
    monkeypatch.setattr(workbench, "app", lambda: window)
    called = []
    monkeypatch.setattr(window.canvas, "edit_selection", lambda: called.append(True))
    commands._edit_in_canvas()
    assert not called and "⚙" in window.log.toPlainText()


def test_the_assistant_is_refused_the_hidden_commands(window):
    from mobilya.ui.agent_bridge import AgentBridge
    bridge = AgentBridge(window)
    try:
        answer = bridge.run({"command": "solid_create", "args": {}})
        assert answer["ok"] is False and answer["code"] == "permission" and "⚙" in answer["error"]
        assert bridge.run({"command": "templates_list", "args": {}})["ok"]
    finally:
        bridge.server.close()
