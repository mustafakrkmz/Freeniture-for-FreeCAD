"""Real FreeCAD 1.0 (November 2026): the experimental features' choice is FreeCAD's preference; hidden, the panel
offers cabinets and the kitchen only, shown again everything comes back."""
import pytest

from tests.test_stage_o2_integration import gui, settle  # noqa: F401 - fixtures

pytestmark = pytest.mark.integration


def test_hidden_menus_in_the_panel_and_the_preference(gui):
    import FreeCAD
    _, workbench = gui
    from mobilya import experimental
    from mobilya.ui import commands
    controller = workbench.app()
    types = controller.types
    params = FreeCAD.ParamGet(experimental.PARAM_PATH)
    try:
        experimental.set_enabled(False)
        assert params.GetBool(experimental.PARAM, True) is False and not experimental.enabled()
        types.apply_experimental()
        settle(0.2)
        family = {d for d, b in zip(types.family_choice._data, types.family_choice.buttons()) if not b.isHidden()}
        assert family == {"board", "room"} and types.method_choice.isHidden()
    finally:
        experimental.set_enabled(True)
        types.apply_experimental()
    assert params.GetBool(experimental.PARAM, False) is True and not types.method_choice.isHidden()
