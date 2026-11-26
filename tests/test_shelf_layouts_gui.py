"""November 2026 in the panel (in-memory FreeCAD): the shelves at equal spacing or at gaps of my own, drawn."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

TALL = Cabinet(width=1200, height=2000, depth=500, plinth_height=0, door_count=0, shelf_count=2, partition_count=1)


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.panel.resize(420, 760)
    w.new_project()
    w.form.set_spec(TALL)
    w.create_cabinet()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _spec(window):
    return Cabinet(**next(c for c in window.project["cabinets"] if c["name"] == "Cabinet")["parameters"])


def test_gaps_of_my_own_start_equal_take_a_size_a_split_and_are_drawn(window):
    form = window.form
    editor = form.shelf_layouts
    assert form.row_visible("shelf_spacing") and not form.row_visible("shelf_layouts")
    form.shelf_spacing.buttons()[1].click()                     # Gaps of my own
    form._refresh()
    assert form.row_visible("shelf_layouts") and not form.row_visible("shelf_count")
    assert editor.layouts() == ("= = =", "= = =") and len(editor.picture.gaps) == 3
    editor._rows[0][1].setValue(300)                            # the bottom gap of bay 1: 300 mm
    editor._rows[2][2].setValue(2)                              # the top gap split in two
    form._refresh()
    assert editor.layouts()[0] == "300 = =/2"
    assert editor.picture.gaps[0] == pytest.approx(300) and len(editor.picture.gaps) == 4
    editor._copy_to_all()
    editor.text.setText("400 400")                              # typed: the rest goes to the top
    editor._text_typed()
    window.update_cabinet()
    assert _spec(window).shelf_layouts == ("400 400 =", "300 = =/2")
    assert _spec(window).bay_gap_sizes(0)[:2] == pytest.approx([400, 400])


def test_a_layout_that_does_not_fit_says_why_and_equal_spacing_goes_back(window):
    form = window.form
    form.shelf_spacing.buttons()[1].click()
    form.shelf_layouts.text.setText("1500 600")
    form.shelf_layouts._text_typed()
    form._refresh()
    assert "1500 600 =" in form.shelf_layouts.picture.problem
    form.shelf_spacing.buttons()[0].click()                     # Equal spacing: the counts as before
    form._refresh()
    assert form.spec().shelf_layouts == () and form.row_visible("shelf_count")
