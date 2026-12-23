"""The board stock window and the sheet plan cut from the stock (October 2026), in the panel with an in-memory
FreeCAD: sheets added with their codes, a scanned code found, the project cut from the stock, the cut recorded with
its offcuts coming in, their barcode labels, and the sheet plan tab drawing the stock's codes and the offcuts."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from mobilya.services import stock as st
from mobilya.ui.stock_dialog import StockDialog
from tests.test_stage_bp1_gui import qt_app, window  # noqa: F401 (fixtures)


def test_sheets_in_the_stock_the_project_cut_from_them_and_the_offcuts_back(window, tmp_path):
    dialog = StockDialog(window, window._dialog_parent())
    assert dialog.project_text.text() and dialog.cut_button.isEnabled()
    material = window.analysis.rows[0].material
    dialog.add_type.setCurrentText(material)                # "Suntalam", the plain board of its type
    dialog.add_colour.setCurrentText("")
    assert dialog.add_material_name() == material
    dialog.add_thickness.setValue(18)
    assert dialog.add_length.value() == window.catalog.sheet_for(material, 18).length    # the catalogue's sheet
    dialog.add_count.setValue(2)
    dialog.add_place.setText("Raf A")
    dialog.add_button.click()
    assert [i.code for i in st.load(window.settings.data_dir).on_rack()] == ["ST000001", "ST000002"]
    assert dialog.new_codes == ["ST000001", "ST000002"]
    assert dialog.table.rowCount() == 1 and dialog.table.item(0, 4).text() == "2"      # pieces alike: one row
    dialog.table.selectRow(0)
    assert dialog.selected() == ["ST000001", "ST000002"]
    # A scanner types the code and Enter.
    dialog.find_input.setText("st2")
    dialog.find_input.returnPressed.emit()
    assert dialog.selected() == ["ST000002"] and "Raf A" in dialog.details.text()
    # A wrong width corrected in the table.
    row = next(r for r in range(dialog.table.rowCount()) if dialog.table.item(r, 0).text() == "ST000002")
    dialog.table.item(row, 5).setText("2070")
    assert st.load(window.settings.data_dir).item("ST000002").width == 2070
    # The project's plan cuts from the stock; the cut is recorded.
    assert "ST00000" in dialog.project_text.text()
    used = list(dialog.cut.used)
    dialog.record_cut()
    stock = st.load(window.settings.data_dir)
    assert all(stock.item(code).status == "used" for code in used)
    offcuts = [i for i in stock.items if i.kind == "offcut"]
    assert any(o.source in used for o in offcuts) and dialog.new_codes == [o.code for o in offcuts]
    assert all(o.source in used or o.note for o in offcuts)          # the rest: from new sheets of other boards
    assert dialog.new_labels_button.isVisibleTo(dialog)
    pdf = dialog.write_labels([stock.item(c) for c in dialog.new_codes], tmp_path / "artik.pdf")
    assert pdf and os.path.getsize(pdf) > 1000
    # The history of a used sheet, found again by its code though it is off the rack.
    dialog.find_input.setText(used[0])
    dialog.find()
    assert dialog.history.count() >= 2 and dialog.shown.currentData() == "all"
    # The sheet plan tab cut from the stock: the offcut's code in a sheet title, the rests drawn.
    window.stock_check.setChecked(True)
    layouts = window.sheet_plan.layouts
    assert any(layout.stock_code for layout in layouts) and window.sheet_plan.offcuts
    assert "ST0000" in window.sheet_summary.text()
    window.stock_check.setChecked(False)
    assert not any(layout.stock_code for layout in window.sheet_plan.layouts)
    dialog.close()


def test_the_materials_tab_puts_a_material_on_parts_with_what_the_stock_holds(window):
    """Like the edge band window: the panel's cabinet's parts, the materials with the stock in their thickness, one
    change for the chosen parts, and back to the cabinet's material."""
    stock, _ = st.add_sheets(st.Stock(), "MDF Lake Beyaz", 18, 2800, 2070, 2)
    st.save(window.settings.data_dir, stock)
    dialog = StockDialog(window, window._dialog_parent())
    roles = [dialog.parts.item(i).data(0x0100)[1] for i in range(dialog.parts.count())]
    assert "left" in roles and "shelf_01" in roles
    shelf = roles.index("shelf_01")
    dialog.parts.item(shelf).setSelected(True)
    dialog.select_same("group")                             # every shelf
    assert set(dialog.chosen_parts()) == {"shelf_01", "shelf_02"}
    texts = [dialog.materials.item(i).text() for i in range(dialog.materials.count())]
    assert any(t.startswith("MDF Lake Beyaz") and "2 " in t and "11.59" in t.replace(",", ".") for t in texts)
    lake = next(i for i in range(dialog.materials.count()) if texts[i].startswith("MDF Lake Beyaz"))
    dialog.materials.item(lake).setSelected(True)
    assert dialog.material_input.text() == "MDF Lake Beyaz"
    ok = dialog.apply_material(dialog.material_input.text())
    assert ok, (dialog.status.text(), window.log.toPlainText()[-600:])
    parts = {p["role"]: p for p in next(c for c in window.project["cabinets"])["parts"]}
    assert parts["shelf_01"]["material"] == parts["shelf_02"]["material"] == "MDF Lake Beyaz"
    assert parts["left"]["material"] != "MDF Lake Beyaz"
    assert set(dialog.chosen_parts()) == {"shelf_01", "shelf_02"}
    # The plan of the project now cuts the shelves from the stock's sheets.
    assert "MDF Lake Beyaz" in dialog.project_text.text() and "ST000001" in dialog.project_text.text()
    dialog.select_same("material")
    assert set(dialog.chosen_parts()) == {"shelf_01", "shelf_02"}
    assert dialog.apply_material(None)
    parts = {p["role"]: p for p in next(c for c in window.project["cabinets"])["parts"]}
    assert parts["shelf_01"]["material"] == parts["left"]["material"]
    dialog.close()


def test_stock_by_type_and_colour_a_new_material_and_parts_of_the_whole_project(window):
    """Sheets entered by type and colour, a tab per type, a colour not in the library defined by entering it, its
    display colour saved; parts of every cabinet given a material at once; "This part" shows the stock."""
    from mobilya.services.board_materials import find
    dialog = StockDialog(window, window._dialog_parent())
    dialog.add_type.setCurrentText("MDF Lam")
    dialog.add_colour.setCurrentText("Antrasit")
    dialog.add_count.setValue(3)
    dialog.add_button.click()
    dialog.add_type.setCurrentText("Suntalam")
    dialog.add_colour.setCurrentText("Kum Beji")                    # not in the library yet
    dialog.add_button.click()
    stock = st.load(window.settings.data_dir)
    assert sorted({i.material for i in stock.items}) == ["MDF Lam Antrasit", "Suntalam Kum Beji"]
    entry = find(window.catalog.board_materials, "Suntalam Kum Beji")
    assert entry is not None and entry.type == "Suntalam" and entry.colour == "Kum Beji"
    tabs = [dialog.type_bar.tabData(i) for i in range(dialog.type_bar.count())]
    assert tabs[0] == "" and "MDF Lam" in tabs and "Suntalam" in tabs
    dialog.type_bar.setCurrentIndex(tabs.index("MDF Lam"))
    assert dialog.table.rowCount() == 1 and dialog.table.item(0, 0).text() == "MDF Lam Antrasit"
    # Its colour on the Materials tab.
    row = next(r for r in range(dialog.library_table.rowCount())
               if dialog.library_table.item(r, 3).text() == "Suntalam Kum Beji")
    dialog.set_material_colour(row, "#d8c3a0")
    assert dialog.save_library()
    assert find(window.catalog.board_materials, "Suntalam Kum Beji").hex == "#d8c3a0"
    # A second cabinet; the doors of the whole project in MDF Lam Antrasit.
    window.create_cabinet()
    dialog.scope.setCurrentIndex(dialog.scope.findData("project"))
    names = {key[0] for key in (dialog.parts.item(i).data(0x0100) for i in range(dialog.parts.count()))}
    assert len(names) == 2
    first = next(i for i in range(dialog.parts.count()) if dialog.parts.item(i).data(0x0100)[1] == "bottom")
    dialog.parts.item(first).setSelected(True)
    dialog.select_same("group")
    chosen = dialog.chosen_keys()
    assert {name for name, _ in chosen} == names and len(chosen) > 2
    selected = window.selected
    assert dialog.apply_material("MDF Lam Antrasit")
    assert window.selected == selected
    for model in window.project["cabinets"]:
        materials = {p["role"]: p["material"] for p in model["parts"]}
        assert materials["bottom"] == materials["left"] == "MDF Lam Antrasit"
    assert "MDF Lam Antrasit 18 mm" in dialog.usage_text.text()
    dialog.close()
    # "This part": the stock's materials first, with what the rack holds.
    rows = window.part_material_choices(("left",))
    assert rows[0][0] == "MDF Lam Antrasit" and rows[0][3] and "3" in rows[0][2]
    assert any(name == "Suntalam Ceviz" and not held for name, _, _, held in rows)


def test_this_part_shows_the_stock_of_each_material(window):
    stock, _ = st.add_sheets(st.Stock(), "Suntalam Antrasit", 18, 2800, 2100, 2)
    st.save(window.settings.data_dir, stock)
    assert window.show_part_page(["left"])
    picker = window.part_page.controls["material"]          # November 2026: the picker with the colours
    found = {entry.name: entry for entry in picker.entries()}
    assert found["Suntalam Antrasit"].held and "Suntalam Ceviz" in found
    names = [entry.name for entry in picker.entries()]
    assert names.index("Suntalam Antrasit") < names.index("Suntalam Ceviz")      # the stock's first
    note = window.part_page.controls["material_stock"]
    picker.setCurrentText("Suntalam Antrasit")
    assert "2" in note.text()
    picker.setCurrentText("Suntalam Ceviz")
    from mobilya.ui.stock_dialog import stock_note
    assert note.text() == stock_note(stock, "Suntalam Ceviz", [18])[0]


def test_a_decor_lies_under_its_board_and_a_slip_of_the_keyboard_can_be_taken_out(window):
    """December 2026: the offcuts of a matt decor were a board type of their own, and a wrong type stayed forever."""
    from dataclasses import replace
    from mobilya.services.board_materials import BoardMaterial, find
    own = [*window.catalog.board_materials, BoardMaterial("fdsfs Beyaz", "fdsfs", "Beyaz")]
    window.set_catalog(replace(window.catalog, board_materials=own))
    stock, _ = st.add_offcut(st.Stock(), "Mat Panel Soft Touch Kiremit", 18, 600, 300, job="Mutfak")
    stock, _ = st.add_offcut(stock, "DENEME", 18, 600, 300)
    st.save(window.settings.data_dir, stock)
    dialog = StockDialog(window, window._dialog_parent())

    def tabs():
        return [dialog.type_bar.tabData(i) for i in range(dialog.type_bar.count())]
    assert tabs() == ["", "MDF Lam", "?"]                    # no empty tabs, no tab of the decor's or the slip's own
    dialog.open_add_button.setChecked(True)
    dialog.add_type.setCurrentText("fdsfs")
    assert dialog.forget_button.isVisibleTo(dialog) and dialog.remove_type("fdsfs")
    assert dialog.add_type.findText("fdsfs") < 0 and find(window.catalog.board_materials, "fdsfs Beyaz") is None
    # The decor is on chipboard here: chosen once, kept with its colour.
    dialog.find_input.setText("kiremit")
    assert dialog.table.rowCount() == 1
    dialog.table.selectRow(0)
    assert dialog.board_type.currentData() == "MDF Lam" and dialog.set_board_type("Suntalam")
    assert tabs() == ["", "Suntalam", "?"]
    entry = find(window.catalog.board_materials, "Mat Panel Soft Touch Kiremit")
    assert entry.type == "Suntalam" and entry.hex
    dialog.close()


def test_the_cnc_plan_from_the_stock_is_the_one_on_the_screen(window, tmp_path):
    material = window.analysis.rows[0].material
    stock, _ = st.add_sheets(st.Stock(), material, 18, 3660, 1830, 3)
    st.save(window.settings.data_dir, stock)
    window.stock_check.setChecked(True)
    try:
        assert window.export_cnc_path(tmp_path / "cnc", ("sheet_dxf",), "project") is not None
        assert window.router_check.isChecked()               # the screen follows what was written
        shown = [(l.stock_code, l.sheet_length) for l in window.sheet_plan.layouts]
        files = sorted(p.stem for p in (tmp_path / "cnc").glob("*SH*.dxf"))
        assert [f.split("__")[-1] for f in files if "__ST" in f] == [code for code, _ in shown if code]
        assert len(files) == len(shown) and ("ST000001", 3660) in shown
        assert StockDialog(window, window._dialog_parent()).cut.used == [code for code, _ in shown if code]
    finally:
        window.router_check.setChecked(False)
        window.stock_check.setChecked(False)
