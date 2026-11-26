"""The workshop's board stock (October 2026): sheets and offcuts with codes, the saw plan cut from the stock first,
the offcuts a cut leaves coming back with new codes, the history, and the file."""
import json

import pytest

from mobilya.errors import FurnitureError
from mobilya.services import stock as st
from mobilya.services.cutlist import CutlistRow
from mobilya.services.materials import Catalog, SheetMaterial

DAY = "2026-10-25"
CATALOG = Catalog(kerf=4, trim=10, sheets=[SheetMaterial("Suntalam", 18, 2800, 2100, price=1500, grain=False)])


def _rows(*sizes, material="Suntalam"):
    return [CutlistRow(f"P{i}", 1, length, width, 18, material, part_id=f"A{i}") for i, (length, width)
            in enumerate(sizes, 1)]


def test_sheets_get_one_code_each_and_a_scanned_code_finds_them():
    stock, codes = st.add_sheets(st.Stock(), "Suntalam", 18, 2800, 2100, 3, place="Raf A", today=DAY)
    assert codes == ["ST000001", "ST000002", "ST000003"] and len(stock.on_rack()) == 3
    assert stock.item("ST000002").place == "Raf A" and stock.history("ST000002")[0].action == "in"
    assert st.find(stock, " st2 ") == st.find(stock, "ST000002;Mutfak") == st.find(stock, "2") == stock.item("ST000002")
    assert st.find(stock, "ST000009") is None
    with pytest.raises(ValueError):
        st.add_sheets(stock, "Suntalam", 18, -1, 2100)
    with pytest.raises(ValueError):
        st.add_sheets(stock, "", 18, 2800, 2100)


def test_the_plan_cuts_an_offcut_before_a_whole_sheet_and_buys_only_the_rest():
    stock, _ = st.add_sheets(st.Stock(), "Suntalam", 18, 2800, 2100, 1, today=DAY)
    stock, small = st.add_offcut(stock, "suntalam ", 18, 900, 700, today=DAY)          # another spelling
    stock, _ = st.add_offcut(stock, "MDF", 18, 2000, 1000, today=DAY)                    # another board: not used
    cut = st.plan(_rows((800, 600)), CATALOG, stock)
    assert cut.used == [small] and cut.to_buy() == {}
    layout = cut.nesting.layouts[0]
    assert layout.stock_code == small and layout.offcut and layout.trim == 0
    # Two big parts: the stock's sheet, then one new sheet.
    cut = st.plan(_rows((2700, 2000), (2700, 2000)), CATALOG, stock)
    assert cut.used == ["ST000001"] and cut.to_buy() == {("Suntalam", 18): 1}


def test_the_rests_of_a_sheet_become_offcuts_and_the_rest_is_waste():
    cut = st.plan(_rows((1000, 2080)), CATALOG, st.Stock())
    (rest,) = cut.offcuts                       # the end of the sheet, a kerf from the part
    assert (rest.x, rest.y) == (1014, 10) and (rest.length, rest.width) == (1776, 2080)
    waste = cut.waste[0]
    assert waste.parts == pytest.approx(2.08) and waste.offcuts == pytest.approx(1.776 * 2.08, abs=1e-3)
    assert waste.waste == pytest.approx(2.8 * 2.1 - 2.08 - 1.776 * 2.08, abs=1e-3)
    small = st.Stock(min_width=1800)          # its narrow side is 1776
    assert st.plan(_rows((1000, 2080)), CATALOG, small).offcuts == []


def test_recording_a_cut_uses_the_pieces_and_brings_its_offcuts_in_with_their_source():
    stock, (sheet,) = st.add_sheets(st.Stock(), "Suntalam", 18, 2800, 2100, 1, today=DAY)
    cut = st.plan(_rows((1000, 2080)), CATALOG, stock)
    stock, (rest,) = st.record(stock, cut, "Mutfak", today=DAY)
    assert stock.item(sheet).status == "used" and stock.item(sheet).job == "Mutfak"
    offcut = stock.item(rest)
    assert offcut.kind == "offcut" and offcut.source == sheet and (offcut.length, offcut.width) == (1776, 2080)
    assert stock.children(sheet) == [offcut] and [m.action for m in stock.history(sheet)] == ["in", "cut"]
    with pytest.raises(ValueError, match="ST000001"):              # the same plan twice
        st.record(stock, cut, "Mutfak", today=DAY)
    # The next job takes the offcut ("the rest of ST000001").
    again = st.plan(_rows((1500, 600)), CATALOG, stock)
    assert again.used == [rest] and again.to_buy() == {}
    stock = st.back(stock, [sheet], today=DAY)
    assert stock.item(sheet).status == "in" and stock.item(sheet).job == ""


def test_edit_scrap_delete_and_the_history():
    stock, (a, b) = st.add_sheets(st.Stock(), "Suntalam", 18, 2800, 2100, 2, today=DAY)
    stock = st.edit(stock, a, today=DAY, width=2070, place="Raf B")
    assert stock.item(a).width == 2070 and stock.history(a)[-1].action == "edit"
    with pytest.raises(ValueError):
        st.edit(stock, a, status="used")
    stock = st.scrap(stock, [b], "kırık", today=DAY)
    assert stock.item(b).status == "scrapped" and [i.code for i in stock.on_rack()] == [a]
    stock = st.delete(stock, [b], today=DAY)
    assert stock.item(b) is None and stock.history(b)[-1].action == "delete"
    with pytest.raises(ValueError, match=b):
        st.scrap(stock, [b])


def test_the_stock_file_round_trips_and_an_unreadable_file_is_kept(tmp_path):
    assert st.load(tmp_path) == st.Stock()
    stock, _ = st.add_sheets(st.Stock(min_length=400), "Suntalam", 18, 2800, 2100, 2, today=DAY)
    st.save(tmp_path, stock)
    st.save(tmp_path, stock)
    assert st.load(tmp_path) == stock and (tmp_path / "stock.json.bak").is_file()
    assert json.loads((tmp_path / "stock.json").read_text(encoding="utf-8"))["format"] == "mobilya-stock"
    (tmp_path / "stock.json").write_text("{bozuk", encoding="utf-8")
    with pytest.raises(FurnitureError):
        st.load(tmp_path)
    assert (tmp_path / "stock.json").read_text(encoding="utf-8") == "{bozuk"
