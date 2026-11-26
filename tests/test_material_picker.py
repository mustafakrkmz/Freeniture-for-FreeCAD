"""The material picker (November 2026): the materials with their colours, the recent and the project's first, a
search that ignores Turkish letters, a new name allowed; on "This part" for one part, several parts or a group of the
cabinet, and beside each material of the cabinet form."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from mobilya.i18n import tr
from mobilya.services import stock as st
from mobilya.services.board_materials import BoardMaterial
from mobilya.services.materials import Catalog, SheetMaterial
from mobilya.ui import material_picker as mp
from tests.test_stage_bp1_gui import qt_app, window  # noqa: F401 (fixtures)

CATALOG = Catalog(sheets=[SheetMaterial("Suntalam Beyaz", 18), SheetMaterial("Suntalam Beyaz", 8)],
                  board_materials=[BoardMaterial("Suntalam Beyaz", "Suntalam", "Beyaz", "#f2f1ec"),
                                   BoardMaterial("MDF Lam Meşe", "MDF Lam", "Meşe", "#b8915f", grain=True),
                                   BoardMaterial("MDF Lake Kaşmir", "MDF Lake", "Kaşmir", "#d9ccb6")])
ROWS = [("MDF Lake Kaşmir", "#d9ccb6", "in stock: 2 sheets", True), ("Suntalam Beyaz", "#f2f1ec", "not in stock", False),
        ("MDF Lam Meşe", "#b8915f", "not in stock", False),
        ("Kastamonu Evogloss P012 Soft Mat Mavi", "#3b5a85", "not in stock", False)]


def test_the_list_puts_the_recent_the_projects_and_the_stocks_materials_first():
    found = mp.entries(ROWS, CATALOG, st.Stock(), recent=["MDF Lam Meşe", "Typed Name"], project=["Suntalam Beyaz"])
    assert [(e.name, e.section) for e in found] == [
        ("MDF Lam Meşe", "recent"), ("Typed Name", "recent"), ("Suntalam Beyaz", "project"),
        ("MDF Lake Kaşmir", "stock"), ("Kastamonu Evogloss P012 Soft Mat Mavi", "decors")]
    beyaz = found[2]
    assert beyaz.thicknesses == (18.0, 8.0) and beyaz.colour == "#f2f1ec" and beyaz.kind == "Suntalam"
    assert "18, 8" in beyaz.detail() and "in stock" in found[3].detail()
    assert mp.matches(found[0], "mese lam") and mp.matches(found[0], "MEŞE") and not mp.matches(found[0], "ceviz")


def test_the_picker_searches_and_offers_a_new_name(qt_app):
    items = mp.entries(ROWS, CATALOG, st.Stock(), project=["Suntalam Beyaz"])
    picker = mp.MaterialPicker(items, "Suntalam Beyaz")
    assert picker.selected() == "Suntalam Beyaz" and picker.headings()[0] == tr("In this project")
    chosen = []
    picker.chosen.connect(chosen.append)
    picker.search.setText("kasmir")                              # Turkish letters or not
    assert [(e.name, e.section) for e in picker.entries()] == [("MDF Lake Kaşmir", "stock"), ("kasmir", "new")]
    assert picker.selected() == "MDF Lake Kaşmir"
    picker.search.returnPressed.emit()
    assert chosen == ["MDF Lake Kaşmir"]
    picker.search.setText("Zebrano Tik")                         # not in the list: a new name, the empty state says so
    assert picker.entries()[0].section == "new" and not picker.empty.isHidden()
    assert picker.text() == "Zebrano Tik"
    picker.select("suntalam beyaz")
    assert picker.search.text() == "" and picker.selected() == "Suntalam Beyaz"


def test_the_dialog_gives_a_material_and_a_thickness(qt_app):
    dialog = mp.PickerDialog(None, "Replace", mp.entries(ROWS, CATALOG), "Suntalam Beyaz", thicknesses=[8, 18],
                             thickness=18)
    dialog.picker.select("MDF Lam Meşe")
    dialog.thickness.setCurrentText("16")
    dialog.accept()
    assert dialog.result() and dialog.material() == "MDF Lam Meşe" and dialog.thickness_value() == 16
    empty = mp.PickerDialog(None, "Choose", [], "")
    empty.accept()
    assert not empty.result() and not empty.status.isHidden()


def test_this_part_gives_a_material_to_its_parts_or_to_a_group_in_one_step(window):
    from mobilya.domain.cabinet import Cabinet
    mp.attach(window)
    assert mp.attach(window) is window.material_source                 # once
    assert window.show_part_page(["shelf_01", "shelf_02"])
    page = window.part_page
    picker, scope = page.controls["material"], page.controls["material_scope"]
    assert picker.current == "Suntalam" and scope.itemData(0) == "" and scope.findData("carcass") > 0
    assert scope.findData("cabinet") > 0 and scope.findData("front") < 0         # no doors on this cabinet
    assert picker.select("Suntalam Ceviz")
    count = len(window.cad.transactions)
    page.buttons["apply:material"].click()                               # the two shelves, their own material
    spec = Cabinet(**window._selected_model()["parameters"])
    assert len(window.cad.transactions) == count + 1
    assert {o.role for o in spec.overrides if o.key == "material"} == {"shelf_01", "shelf_02"}
    assert window.prefs.get("recent_materials")[0] == "Suntalam Ceviz"
    assert page.controls["material"].headings()[0] == tr("Recently used")
    # The whole carcass: the cabinet's setting, and the shelves' own material goes (one Undo step).
    page = window.part_page
    page.controls["material_scope"].setCurrentIndex(page.controls["material_scope"].findData("carcass"))
    page.controls["material"].select("MDF Lam Antrasit")
    page.buttons["apply:material"].click()
    spec = Cabinet(**window._selected_model()["parameters"])
    assert window.cad.transactions[-1] == "Change materials" and len(window.cad.transactions) == count + 2
    assert spec.material == "MDF Lam Antrasit" and not [o for o in spec.overrides if o.key == "material"]
    assert window.part_page.controls["material"].current == "MDF Lam Antrasit"     # the page shows it at once


def test_the_form_has_a_chooser_beside_each_material(window, monkeypatch):
    form = window.form
    mp.attach(window)
    assert not form.material_choosers["front_material"].isHidden()
    asked = []
    monkeypatch.setattr(mp, "choose", lambda parent, source, title, current, thicknesses, subtitle:
                        asked.append((current, list(thicknesses))) or "MDF Lake Kaşmir")
    assert form.choose_material("front_material") == "MDF Lake Kaşmir"
    assert form.material_inputs["front_material"].currentText() == "MDF Lake Kaşmir"
    assert asked == [("Suntalam", [18.0])]
