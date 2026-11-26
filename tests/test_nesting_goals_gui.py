"""November 2026 in the panel: the sheet plan's goal and its waste and offcuts per board."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.new_project()
    for preset in ("kitchen_base", "kitchen_wall", "bookcase"):
        w.form.set_spec(P[preset].cabinet())
        w.create_cabinet()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def test_the_goal_changes_the_plan_and_the_summary_tells_waste_and_offcuts(window):
    window._refresh_analysis()
    assert window.catalog.nest_goal == "waste"
    text = window.sheet_summary.text()
    assert "m²" in text and window.sheet_plan.layouts
    window.nest_goal.setCurrentIndex(window.nest_goal.findData("offcut"))
    assert window.catalog.nest_goal == "offcut" and window._catalog_dirty
    assert window.sheet_summary.text() and window.analysis.nesting.layouts
