"""November 2026: the workshop's boards by their sheet size (standard sizes one click away), the material management's
tabs, the stock's standard sizes."""
import os

import pytest

from mobilya.services import sheet_sizes as ss
from mobilya.services import stock as st
from mobilya.services.materials import Catalog, SheetMaterial

os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")
from tests.test_stage_bp1_gui import qt_app, window  # noqa: E402,F401 (fixtures)


def test_the_standard_sizes_are_the_trades_and_either_way_round():
    keys = [s.key for s in ss.STANDARD_SIZES]
    for size in ((2800, 2100), (3660, 1830), (2440, 1220), (2800, 2070)):
        assert size in keys
    assert ss.standard(1830, 3660).key == (3660, 1830) and ss.standard(1220, 2440).key == (2440, 1220)
    assert ss.standard(1000, 500) is None
    catalog = Catalog(sheets=[SheetMaterial("MDF", 18, 2600, 2070)])
    choices = ss.size_choices(catalog, [(2100, 2800)])
    assert [c.key for c in choices[:len(keys)]] == keys
    assert choices[-1].key == (2600, 2070) and choices[-1].note == ss.OWN_SIZE         # its own, offered again


def test_boards_are_put_in_many_thicknesses_and_keep_what_is_not_given():
    catalog = Catalog(sheets=[SheetMaterial("MDF Lam Beyaz", 18, 2800, 2100, 1500, brand="AGT")])
    catalog = ss.put(catalog, "MDF  Lam Beyaz", [8, 18], 3660, 1830, None, True)
    eight, eighteen = catalog.sheet_for("MDF Lam Beyaz", 8), catalog.sheet_for("mdf lam beyaz", 18)
    assert (eight.length, eight.width, eight.price, eight.grain, eight.known) == (3660, 1830, 0, True, True)
    assert (eighteen.length, eighteen.price, eighteen.brand) == (3660, 1500, "AGT")   # its price and maker kept
    assert ss.price_per_m2(ss.put(catalog, "MDF Lam Beyaz", [18], 2800, 2100, 2940).sheet_for("MDF Lam Beyaz", 18)) \
        == pytest.approx(500)
    catalog = ss.remove(catalog, "MDF Lam Beyaz", 8)
    assert not catalog.sheet_for("MDF Lam Beyaz", 8).known and catalog.sheet_for("MDF Lam Beyaz", 18).known


def _row(name, length, width, quantity=1, start=1):
    from mobilya.services.cutlist import CutlistRow
    ids = ",".join(f"M1-{start + i:02d}" for i in range(quantity))
    return CutlistRow(name, quantity, length, width, 18, "MDF Lam Beyaz", part_id=ids)


def test_a_board_in_several_sizes_is_planned_on_the_size_that_costs_least():
    """December 2026: 2800 × 2100 and 3660 × 1830 of one board."""
    import json
    from mobilya.services.costing import estimate
    from mobilya.services.nesting import layout_problems, nest
    catalog = ss.put(Catalog(), "MDF Lam Beyaz", [18], 2800, 2100, 1500)
    catalog = ss.put(catalog, "MDF Lam Beyaz", [18], 3660, 1830, 1700, add=True)
    sheet = catalog.sheet_for("MDF Lam Beyaz", 18)
    assert sheet.sizes == ((2800, 2100, 1500), (3660, 1830, 1700))
    assert Catalog.from_json(json.loads(json.dumps(catalog.to_json()))).sheet_for("MDF Lam Beyaz", 18) == sheet
    short = nest([_row("Side", 2000, 600)], catalog)
    assert [l.sheet_length for l in short.layouts] == [2800]
    # A long worktop needs the long sheet, the sides the cheap one: a line of each in the cost.
    rows = [_row("Long", 3500, 900, 2), _row("Side", 2700, 1000, 2, 3)]
    both = nest(rows, catalog)
    assert not both.oversized and sorted(l.sheet_length for l in both.layouts) == [2800, 3660]
    assert sorted(p.key for l in both.layouts for p in l.placements) == [f"M1-0{i}" for i in range(1, 5)]
    assert not [p for l in both.layouts for p in layout_problems(l, l.kerf)]
    lines = [line for line in estimate(rows, both, [], catalog).lines if line.key[0] == "sheet"]
    assert sorted(line.total for line in lines) == [1500, 1700]
    # A price typed for one size stays with it; a size taken out leaves the other.
    dearer = ss.put(catalog, "MDF Lam Beyaz", [18], 3660, 1830, 1800).sheet_for("MDF Lam Beyaz", 18)
    assert dearer.sizes == ((2800, 2100, 1500), (3660, 1830, 1800))
    left = ss.remove(catalog, "MDF Lam Beyaz", 18, (2800, 2100)).sheet_for("MDF Lam Beyaz", 18)
    assert left.sizes == ((3660, 1830, 1700),)


def test_my_boards_saves_a_board_in_two_thicknesses_with_the_racks_sheets(window):
    from mobilya.services.materials import load_catalog
    from mobilya.ui.material_manager import MaterialManager
    dialog = MaterialManager(window, window._dialog_parent())
    from mobilya.i18n import tr
    assert [dialog.tabs.tabText(i) for i in range(3)] == [tr("Project materials"), tr("My boards"), tr("Edge bands")]
    page = dialog.boards
    page.new_board()
    assert page.thicknesses() == [18.0] and page.size() == (2800, 2100)
    page.material.setEditText("MDF Lam Antrasit")
    page.thickness_buttons[8.0].setChecked(True)
    button = next(b for s, b in page.size_buttons if s.key == (3660, 1830))
    button.click()                                       # one click: the size
    assert page.size() == (3660, 1830) and button.isChecked()
    page.price.setValue(2450)
    assert "365" in page.per_m2.text()                   # per m²
    page.rack_count.setValue(3)
    page.rack_place.setText("Raf B")
    assert page.save()
    for thickness in (8, 18):
        sheet = window.catalog.sheet_for("MDF Lam Antrasit", thickness)
        assert (sheet.length, sheet.width, sheet.price, sheet.known) == (3660, 1830, 2450, True)
    saved = load_catalog(window.settings.catalog_defaults, window.settings.catalog_overrides)
    assert saved.sheet_for("MDF Lam Antrasit", 8).length == 3660          # kept in the user's file at once
    stock = st.load(window.settings.data_dir)
    assert st.on_rack(stock, "MDF Lam Antrasit", 8).sheets == 3 and st.on_rack(stock, "MDF Lam Antrasit", 18).sheets == 3
    assert {item.place for item in stock.on_rack()} == {"Raf B"}
    assert len(page.chosen()) == 2 and "3" in page.table.item(next(
        r for r in range(page.table.rowCount()) if page.table.item(r, 0).text() == "MDF Lam Antrasit"), 6).text()
    page.set_size(1220, 2440)                            # typed the other way round: the standard size is lit
    assert next(b for s, b in page.size_buttons if s.key == (2440, 1220)).isChecked()
    page.filter.setText("antrasit 8")
    assert page.table.rowCount() == 1
    page.filter.setText("")
    page.fill([("MDF Lam Antrasit", 8)])
    assert page.remove() and not window.catalog.sheet_for("MDF Lam Antrasit", 8).known
    assert window.catalog.sheet_for("MDF Lam Antrasit", 18).known
    dialog.close()


def test_a_board_without_a_size_is_shown_and_opened_from_the_products_list(window):
    from mobilya.ui.material_manager import MaterialManager
    dialog = MaterialManager(window, window._dialog_parent())
    from mobilya.i18n import tr
    table, missing = dialog.table, tr("size not entered")       # November 2026: said in the stock column
    assert table.rowCount() and table.columnCount() == 6
    assert not any(missing in table.item(r, 5).text() for r in range(table.rowCount()))
    unknown = 0
    line = table.item(unknown, 0).data(256)
    material, thickness = line.material, line.thickness
    window.set_catalog(ss.remove(window.catalog, material, thickness))        # a board not among the workshop's
    dialog.refresh()
    assert missing in table.item(unknown, 5).text()
    table.selectRow(unknown)
    dialog.edit_button.click()
    assert dialog.tabs.currentIndex() == 1
    assert dialog.boards.material.currentText() == material and dialog.boards.thicknesses() == [thickness]
    assert dialog.boards.save()
    dialog.tabs.setCurrentIndex(0)                       # back: the list knows its size now
    assert missing not in table.item(unknown, 5).text()
    dialog.add_button.click()                            # a new board on My boards
    assert dialog.tabs.currentIndex() == 1 and dialog.boards.material.currentText() == ""
    dialog.close()


def test_the_stock_offers_the_standard_sizes(window):
    from mobilya.ui.stock_dialog import StockDialog
    dialog = StockDialog(window, window._dialog_parent())
    sizes = [dialog.add_size.itemData(i) for i in range(dialog.add_size.count())]
    assert (3660, 1830) in sizes and (2440, 1220) in sizes and sizes[0] is None
    dialog.add_size.setCurrentIndex(sizes.index((3660, 1830)))
    dialog._size_chosen()
    assert (dialog.add_length.value(), dialog.add_width.value()) == (3660, 1830)
    dialog.add_length.setValue(1000)
    assert dialog.add_size.currentIndex() == 0                         # typed by hand
    dialog.close()
