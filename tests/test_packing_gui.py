"""The Packing tab of the drawings and lists and its toolbar button (November 2026)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.settings import Settings
from mobilya.ui.qt import QApplication, Qt
from tests.kitchen_fakes import MemoryCad


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.ui.app import MobilyaApp
    w = MobilyaApp(Settings(output_dir=tmp_path / "out", data_dir=tmp_path / "data"), cad=MemoryCad())
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def test_the_packing_tab_packs_the_project(window, tmp_path):
    assert window.tabs.indexOf(window.packing.tab) == window.tabs.indexOf(window.hardware_tab) + 1
    window.packing.run()
    assert "dolap yok" in window.packing.summary.text() or "no cabinets" in window.packing.summary.text()
    window.new_project()
    window.create_cabinet()
    window.open_packing()
    assert window.tabs.currentWidget() is window.packing.tab
    assert window.packing.packages.rowCount() >= 1 and window.packing.contents.rowCount() >= 1
    view = window.packing.view                                  # the package in 3D, its layers apart
    assert view.package is window.packing.plan.packages[0]
    window.packing.contents.selectRow(1)
    assert view.chosen == 1
    window.packing.explode.setValue(0)
    assert view.explode == 0
    view.resize(400, 300)
    assert not view.grab().isNull()
    # The lowest volume first: every board in one box, the limits (but the padding) not used.
    assert window.packing.single_box() and len(window.packing.plan.packages) == 1
    assert window.packing.limits_box.isHidden() and window.packing.count_row.isHidden()
    # The back (800 × 720) is larger than every other board: splitting it is suggested, and applied with a click.
    assert window.packing.suggested and not window.packing.suggestions.isHidden()
    before = window.packing.plan.volume
    assert window.packing.apply(window.packing.suggested[0])
    model = window.project["cabinets"][0]["parameters"]
    assert model["back_split"] == "count" and model["back_split_count"] >= 2
    assert window.packing.plan.volume < before and not window.packing.suggested
    window.packing.method.setCurrentIndex(window.packing.method.findData("limits"))
    assert not window.packing.limits_box.isHidden()
    window.packing.limits["max_weight"].setValue(12)
    window.packing.run()
    assert all(p.weight <= 12 + 1e-6 for p in window.packing.plan.packages)
    assert window.prefs.get("packing_options")["max_weight"] == 12
    window.packing.export_csv()
    assert (tmp_path / "out" / "paketleme.csv").read_text(encoding="utf-8-sig").count("\n") > 1


def test_the_packing_command_is_in_the_outputs_menu():
    from mobilya.ui import commands
    # November 2026: the outputs toolbar keeps the drawings and lists and "Send to production"; packing is in the
    # Outputs menu and on its tab
    assert "Mobilya_Packing" in dict(commands.MENUS)[("Outputs",)] and "Mobilya_Packing" not in commands.TOOLBAR
    assert os.path.isfile(commands._icon("packing"))


def test_the_box_blanks_are_drawn_and_written(window, tmp_path):
    window.new_project()
    window.create_cabinet()
    window.open_packing()
    packing = window.packing
    assert packing.views.count() == 2 and packing.blank_view.blank is not None
    assert "FEFCO 0201" in packing.blank_view.caption and packing.packages.item(0, 6).text()
    packing.style.setCurrentIndex(packing.style.findData("0203"))
    assert packing.carton_sizes["overlap"].isEnabled() is False and packing.blank_view.blank.style == "0203"
    assert packing.details.isHidden()
    packing.details_button.setChecked(True)
    assert not packing.details.isHidden()
    packing.flute.setCurrentIndex(packing.flute.findData("B"))
    assert packing.carton_sizes["thickness"].value() == 3
    packing.views.setCurrentIndex(1)
    packing.blank_view.resize(500, 300)
    assert not packing.blank_view.grab().isNull()
    written = packing.export_dxf()
    assert len(written) == len(packing.plan.packages) and written[0].parent.name == "kutu_acinimlari"
    data = written[0].read_text(encoding="ascii")
    assert "CUT" in data and "CREASE" in data and "SOLID" in data
    assert window.prefs.get("carton_options")["style"] == "0203"
    packing.codes.setChecked(False)
    assert "SOLID" not in packing.export_dxf()[0].read_text(encoding="ascii")


def test_boxes_by_count_together_from_below_and_in_the_cost(window):
    """November 2026: every board in as many boxes as the user says, boards packed together in a box of their own,
    the 3D view turned over, and the boxes' board priced per m² in the cost (a line may be left out)."""
    window.new_project()
    window.create_cabinet()
    window.create_cabinet()
    window.open_packing()
    packing = window.packing
    packing.method.setCurrentIndex(packing.method.findData("count"))
    assert not packing.count_row.isHidden()
    packing.box_count.setValue(3)
    packing.run()
    assert len(packing.plan.packages) == 3
    ids = [p.id for p in packing.pieces() if "door" not in p.id][:3]
    packing.add_together(ids)
    packing.run()
    assert any(sorted(p.piece.id for p in package.placed) == sorted(ids) for package in packing.plan.packages)
    assert packing.groups_box.isVisible() or not packing.groups_box.isHidden()
    assert window.prefs.get("packing_together")[window.project_code()] == [ids]
    packing.set_together([])
    assert packing.together() == []
    # From below: the same boards, the lowest drawn highest.
    packing.side.setCurrentIndex(1)
    assert packing.view.flipped
    boxes = packing.view._boxes()
    first = min(range(len(boxes)), key=lambda i: packing.view.package.placed[i].z)
    assert boxes[first][1][2] == max(b[1][2] for b in boxes)
    packing.side.setCurrentIndex(0)
    # The cost: the boxes by the m² of their board, at the flute's price; a line unticked is left out.
    packing.price.setValue(12.5)
    cost = window.analysis.cost
    carton = [line for line in cost.lines if line.key[:1] == ("carton",)]
    assert len(carton) == 1 and carton[0].unit == "m²" and carton[0].unit_price == 12.5
    assert carton[0].quantity > 0 and window.catalog.hardware_prices[packing.price_key()] == 12.5
    before = cost.total
    window.set_cost_included(carton[0].key, False)
    assert window.analysis.cost.total == pytest.approx(before - carton[0].total)
    row = next(r for r in range(window.cost_table.rowCount())
               if tuple(window.cost_table.item(r, 0).data(Qt.ItemDataRole.UserRole)) == carton[0].key)
    assert window.cost_table.item(row, 0).checkState() == Qt.CheckState.Unchecked
    window.cost_table.item(row, 0).setCheckState(Qt.CheckState.Checked)          # ticked again in the table
    QApplication.processEvents()
    assert window.analysis.cost.total == pytest.approx(before)
    window._catalog_dirty = False


def test_four_panes_two_by_two_and_the_steps_as_tabs(window):
    """November 2026: the choices, the 3D view, the packages and their contents in four panes, two by two; the
    choices are four steps side by side, one open, each tab saying what it has chosen; remembered."""
    packing = window.packing
    top, bottom = packing.rows
    assert packing.grid.count() == 2 and top.count() == 2 and bottom.count() == 2
    assert top.widget(0) is packing.choices and packing.views.window() is packing.tab.window()
    assert packing.packages.parent() is not packing.contents.parent()
    top.moveSplitter(300, 1)
    top.splitterMoved.emit(300, 1)
    share = [row.sizes()[0] / sum(row.sizes()) for row in (top, bottom)]
    assert share[0] == pytest.approx(share[1], abs=0.02)        # the two rows keep their columns
    headers = {key: header for key, (header, _, _) in packing.sections.items()}
    assert list(headers) == ["what", "how", "together", "box"]
    assert headers["how"].isChecked() and not packing.sections["how"][1].isHidden()
    assert all(packing.sections[k][1].isHidden() for k in ("what", "together", "box"))
    assert "FEFCO 0201" in headers["box"].text()
    headers["box"].click()
    assert not packing.sections["box"][1].isHidden() and packing.sections["how"][1].isHidden()
    packing.method.setCurrentIndex(packing.method.findData("count"))
    packing.box_count.setValue(3)
    assert "3" in headers["how"].text()
    headers["box"].click()                                      # a tab clicked again stays open
    assert not packing.sections["box"][1].isHidden()
    assert window.prefs.get("packing_section") == "box"
    packing.open_section("")                                    # an old "all closed" choice opens "how"
    assert headers["how"].isChecked()


def test_boxes_by_weight(window):
    """November 2026: as few boxes as a weight allows: the kg field shown only for it, every box within it, the
    choice kept and named on the step's tab."""
    window.new_project()
    window.create_cabinet()
    window.create_cabinet()
    window.open_packing()
    packing = window.packing
    packing.method.setCurrentIndex(packing.method.findData("weight"))
    assert not packing.weight_row.isHidden() and packing.count_row.isHidden() and packing.limits_box.isHidden()
    packing.box_weight.setValue(20)
    packing.run()
    assert len(packing.plan.packages) >= 2 and not packing.plan.unpacked
    assert all(package.weight <= 20 + 1e-6 for package in packing.plan.packages)
    assert "20" in packing.section_summary("how")
    saved = window.prefs.get("packing_options")
    assert saved["method"] == "weight" and saved["box_weight"] == 20
    packing.method.setCurrentIndex(packing.method.findData("single"))
    assert packing.weight_row.isHidden()
    packing.run()
    assert len(packing.plan.packages) == 1
