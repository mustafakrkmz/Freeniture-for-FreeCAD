"""Stage K+ in the panel: islands and peninsulas, the island kitchen, decor panels in the form (in-memory model)."""
from dataclasses import asdict
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.ui.qt import QApplication, QTest, Qt

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import free_runs
from mobilya.services.kitchen import RunStyle, island_units
from mobilya.settings import Settings
from mobilya.ui.app import MobilyaApp
from tests.helpers import pdf_page_count
from tests.kitchen_fakes import MemoryCad
from tests.test_stage_k_gui import build_room, click, log, room_mode


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=MemoryCad())
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def base_run(window, wall=1, widths=(600,) * 7):
    """A run of base cabinets on a wall, in one step (as a template would)."""
    kitchen = window.kitchen
    style = RunStyle()
    from mobilya.services.kitchen import placement_for
    models = list(kitchen.models())
    units = []
    for index, width in enumerate(widths):
        spec = style.base(width=width, door_count=1, shelf_count=1)
        placement = placement_for(kitchen.room(), models, spec, 0.0, wall)
        units.append({"spec": asdict(spec), "label": f"Alt dolap {index + 1}", "placement": placement})
        models.append({"name": f"tmp{index}", "parameters": asdict(spec), "placement": placement})
    window._dispatch("kitchen_create", {"document": window.document, "room": None, "units": units})


def test_the_island_kitchen_is_one_click_and_has_nothing_to_fix(window):
    kitchen = room_mode(window)
    assert "island_42" in kitchen.template_buttons
    assert kitchen.template_buttons["island_42"].text() == "Adalı mutfak 4,2 × 3,8 m"
    click(kitchen.template_buttons["island_42"])
    assert window.cad.transactions[-1] == "Create kitchen", log(window)
    (island,) = free_runs(kitchen.room(), kitchen.models())
    assert island.kind == "island" and len(island.units) == 3
    assert kitchen.check_list.item(0).text().startswith("✓"), [f.message for f in kitchen.findings]
    views = [kitchen.view_choice.itemData(i) for i in range(kitchen.view_choice.count())]
    assert views == ["plan", 1, 2, 3, 4, "run:0"]
    kitchen.view_choice.setCurrentIndex(views.index("run:0"))
    kitchen.view.repaint()
    window.kitchen.export_pdf_path(window.settings.output_dir / "ada.pdf")
    pages, landscape = pdf_page_count(window.settings.output_dir / "ada.pdf")
    assert pages == 1 + 2 + 1 and landscape                # plan, walls 1 and 3 (door), the island
    from mobilya.ui.kitchen_panel import _techdraw_available
    assert kitchen.techdraw_button.isEnabled() == _techdraw_available()     # TechDraw only inside FreeCAD
    assert not kitchen.free_button.isEnabled() and "zaten bir ada" in kitchen.free_note.text()


def test_a_beginner_adds_an_island_and_a_peninsula_in_a_few_clicks(window):
    kitchen = build_room(window, "closed", (4200, 3800, 4200, 3800))
    base_run(window)
    # The island step comes after the appliances; the hardware and the worktop steps before the checks (Nov. 2026).
    assert kitchen.island_section == 5 and kitchen.checks_section == 8
    # Boxes stop at what fits: 2300 mm of cabinets (2336 with the end panels, 900 mm to each side wall).
    assert kitchen.free_length.maximum() == 2300 and kitchen.free_length.value() == 1800
    assert kitchen.free_aisle.minimum() == 900 and kitchen.free_aisle.value() == 1000
    # The walkway: what leaves 800 mm behind the seats (3800 - 598 - 916 - 800 = 1486), on 50 mm steps.
    assert kitchen.free_aisle.maximum() == 1450
    assert kitchen.free_button.isEnabled() and kitchen.free_button.text() == "＋ Ada ekle"
    click(kitchen.free_button)
    assert window.cad.transactions[-1] == "Add island", log(window)
    (island,) = free_runs(kitchen.room(), kitchen.models())
    labels = [u.label for u in island.units]
    assert labels == ["Ada dolabı 1", "Ada dolabı 2", "Ada dolabı 3"]
    assert all(u.spec.end_panel_back and u.spec.worktop_back_overhang == 300 for u in island.units)
    assert kitchen.check_list.item(0).text().startswith("✓"), [f.message for f in kitchen.findings]
    # The form keeps the island's decor panels and its seating side when a cabinet is opened and applied.
    window.form.set_spec(island.units[0].spec)
    spec = window.form.spec()
    assert spec.end_panel_back and spec.end_panel_left and spec.worktop_back_overhang == 300
    # A peninsula needs the end of a run: the corner cabinet and three cabinets, one Undo step.
    kitchen.free_kind.setCurrentIndex(kitchen.free_kind.findData("peninsula"))
    assert kitchen.free_button.text() == "＋ Yarımada ekle"
    assert not kitchen.free_aisle_field.isVisible()


def test_a_peninsula_off_the_end_of_a_run(window):
    kitchen = build_room(window, "l", (4000, 3000))
    base_run(window, widths=(600, 600, 600))
    kitchen.free_kind.setCurrentIndex(kitchen.free_kind.findData("peninsula"))
    kitchen.free_length.setValue(1800)
    assert kitchen.free_button.isEnabled(), kitchen.free_note.text()
    assert "1000 mm" in kitchen.free_note.text()
    click(kitchen.free_button)
    assert window.cad.transactions[-1] == "Add peninsula", log(window)
    (peninsula,) = free_runs(kitchen.room(), kitchen.models())
    assert peninsula.kind == "peninsula" and len(peninsula.units) == 3
    assert any(Cabinet(**m["parameters"]).corner_type == "blind" for m in kitchen.models())
    assert kitchen.check_list.item(0).text().startswith("✓"), [f.message for f in kitchen.findings]


def test_no_island_is_offered_where_it_does_not_fit(window):
    kitchen = build_room(window, "closed", (3000, 2200, 3000, 2200))
    base_run(window, widths=(600,) * 5)
    assert not kitchen.free_button.isEnabled()
    assert "yer yok" in kitchen.free_note.text()


def test_a_tight_island_is_moved_to_its_walkway_by_the_fix(window):
    kitchen = build_room(window, "closed", (4200, 3800, 4200, 3800))
    base_run(window)
    units = island_units(kitchen.room(), kitchen.models(), RunStyle(), 1, 1800, aisle=850)
    window._dispatch("kitchen_create", {"document": window.document, "room": None, "units": units,
                                        "title": "Add island"})
    index = next(i for i, f in enumerate(kitchen.findings) if f.code == "aisle_work")
    kitchen.check_list.setCurrentRow(index)
    assert kitchen.fix_button.isEnabled()
    click(kitchen.fix_button)
    assert window.cad.transactions[-1] == "Change kitchen units", log(window)
    assert "Ada 150 mm uzaklaştırıldı." in log(window)
    assert not [f for f in kitchen.findings if f.code.startswith("aisle_")]


def test_the_hood_datasheet_is_kept_in_the_catalogue(window):
    kitchen = room_mode(window)
    table = kitchen.catalogue
    row = next(r for r in range(table.rowCount())
               if table.item(r, 0).data(Qt.ItemDataRole.UserRole) == "hood_chimney_60")
    assert [table.item(row, c).text() for c in (7, 8, 9)] == ["150", "650/750", "640–1100"]
    table.item(row, 8).setText("700/800")
    QApplication.processEvents()
    hood = window.catalog.appliance("hood_chimney_60")
    assert hood.above_hob == (700, 800) and window._catalog_dirty
    from mobilya.services.kitchen import unit_for
    assert unit_for(hood, RunStyle()).elevation == RunStyle().worktop_top + 700
    oven = next(r for r in range(table.rowCount()) if table.item(r, 0).data(Qt.ItemDataRole.UserRole) == "oven_60")
    assert not table.item(oven, 7).flags() & Qt.ItemFlag.ItemIsEditable
    table.item(row, 9).setText("abc")
    QApplication.processEvents()
    assert window.catalog.appliance("hood_chimney_60").chimney == (640, 1100)
