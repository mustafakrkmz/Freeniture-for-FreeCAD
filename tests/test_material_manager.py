"""Material management (October 2026): the product's materials by use, changed for every cabinet in one step, the
parts with a material of their own, and what each board takes from the stock."""
import pytest

from dataclasses import asdict

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.overrides import Override
from mobilya.services import material_manager as mm
from mobilya.services import stock as st
from mobilya.services.cutlist import CutlistRow
from mobilya.services.materials import Catalog, SheetMaterial


def _model(name, cabinet):
    return {"name": name, "label": name.replace("Cabinet", "Dolap "), "parameters": asdict(cabinet)}


DOORS = Cabinet(width=800, door_count=2, shelf_count=1)
DRAWERS = Cabinet(width=600, drawer_count=3, door_count=0, shelf_count=0, front_material="MDF Lake")
MODELS = [_model("Cabinet1", DOORS), _model("Cabinet2", DRAWERS)]


def test_the_uses_of_the_product_and_where_cabinets_differ():
    uses = {use.key: use for use in mm.uses(MODELS)}
    assert set(uses) == {"carcass", "front", "back", "drawer"}           # no worktop
    assert uses["carcass"].material == "Suntalam" and uses["carcass"].thickness == 18 and uses["carcass"].cabinets == 2
    assert uses["front"].materials == ("Suntalam", "MDF Lake") and uses["front"].material == ""
    assert uses["drawer"].cabinets == 1


def test_choices_change_every_cabinet_or_the_chosen_ones():
    found = mm.changed(MODELS, {"front": ("MDF Lake Kaşmir", None), "carcass": (None, 16.0)})
    assert [m["name"] for m, _ in found] == ["Cabinet1", "Cabinet2"]
    assert all(c.front_material == "MDF Lake Kaşmir" and c.panel_thickness == 16 for _, c in found)
    assert all(c.material == "Suntalam" for _, c in found)
    assert [m["name"] for m, _ in mm.changed(MODELS, {"front": ("MDF Lake", None)})] == ["Cabinet1"]   # 2 has it
    assert mm.changed(MODELS, {"drawer": (None, 12.0)}, ["Cabinet1"]) == []     # no drawers there
    with pytest.raises(ValueError, match="Dolap 1"):
        mm.changed(MODELS, {"carcass": (None, 400.0)})


def test_parts_with_their_own_material_and_what_each_board_takes():
    own = Cabinet(width=800, door_count=2, shelf_count=1, overrides=(Override("left", "material", "MDF Lam Ceviz"),))
    found = mm.own_parts([_model("Cabinet1", own)])
    assert len(found) == 1 and found[0][0] == "Cabinet1" and found[0][3] == "MDF Lam Ceviz"
    catalog = Catalog(kerf=4, trim=10, sheets=[SheetMaterial("Suntalam", 18, 2800, 2100)])
    stock, _ = st.add_sheets(st.Stock(), "Suntalam", 18, 2800, 2100, 1)
    rows = [CutlistRow("Yan", 2, 720, 560, 18, "Suntalam"), CutlistRow("Arkalık", 1, 700, 760, 8, "MDF")]
    needs = {(n.material, n.thickness): n for n in mm.needs(rows, catalog, stock)}
    assert needs[("Suntalam", 18)].parts == 2 and needs[("Suntalam", 18)].from_stock == 1
    assert needs[("Suntalam", 18)].to_buy == 0 and needs[("MDF", 8)].to_buy == 1


OWN = Cabinet(width=800, door_count=2, shelf_count=1, overrides=(Override("left", "material", "MDF Lam Ceviz"),
                                                                 Override("door_1", "material", "MDF Lam Ceviz")))
BOXES = Cabinet(width=600, drawer_count=3, door_count=0, shelf_count=0, front_material="MDF Lake", worktop_thickness=38)


def test_every_board_of_the_project_with_its_uses_parts_and_area():
    """November 2026: one line per material and thickness, what it is used for, its cabinets, parts and m²."""
    found = {(line.material, line.thickness): line for line in mm.lines([_model("Cabinet1", OWN),
                                                                         _model("Cabinet2", BOXES)])}
    carcass = found[("Suntalam", 18.0)]
    assert carcass.uses == ("carcass", "front") and carcass.cabinets == ("Cabinet1", "Cabinet2")
    assert found[("Suntalam", 16.0)].only_drawers                     # the drawer boxes
    assert found[("MDF", 8.0)].uses == ("back",) and found[("MDF", 8.0)].parts == 5     # back and drawer bottoms
    assert found[("Laminat Tezgah", 38.0)].uses == ("worktop",)
    own = found[("MDF Lam Ceviz", 18.0)]
    assert own.uses == ("own",) and {role for _, role, _ in own.own} == {"left", "door_1"} and own.area > 0.5
    assert mm.project_materials([_model("Cabinet1", OWN)]) == ["Suntalam", "MDF", "MDF Lam Ceviz"]


def test_a_board_replaced_in_every_cabinet_with_the_parts_of_their_own():
    models = [_model("Cabinet1", OWN), _model("Cabinet2", BOXES)]
    found, notes = mm.replaced(models, "suntalam", 18, "Suntalam Beyaz")
    assert [(m["name"], c.material, c.front_material) for m, c in found] == [
        ("Cabinet1", "Suntalam Beyaz", "Suntalam Beyaz"), ("Cabinet2", "Suntalam Beyaz", "MDF Lake")]
    assert notes == []                                 # the drawer boxes are 16 mm: they follow the carcass anyway
    found, _ = mm.replaced(models, "MDF Lam Ceviz", 18, "Kiraz")
    assert [m["name"] for m, _ in found] == ["Cabinet1"]
    assert {(o.role, o.value) for o in found[0][1].overrides} == {("left", "Kiraz"), ("door_1", "Kiraz")}
    found, notes = mm.replaced(models, "Suntalam", 16, "Kiraz", 12)        # only the thickness of the boxes
    assert [(c.material, c.drawer_box_thickness) for _, c in found] == [("Suntalam", 12)] and len(notes) == 1
    assert mm.replaced(models, "Suntalam", 18, "Suntalam") == ([], [])
    with pytest.raises(ValueError, match="Dolap 1"):
        mm.replaced(models, "Suntalam", 18, None, 400)


def test_a_material_on_a_group_of_the_cabinet():
    """"This part": every door and drawer front, every carcass board or the whole cabinet; their own materials go."""
    assert [key for key, *_ in mm.groups_for(OWN, ["door_2"])] == ["front", "cabinet"]
    assert [key for key, *_ in mm.groups_for(OWN, ["shelf_01"])] == ["carcass", "cabinet"]
    assert [key for key, *_ in mm.groups_for(OWN, ["back"])] == ["back", "cabinet"]
    fronts = mm.group_changed(OWN, "front", "MDF Lam Antrasit")
    assert fronts.front_material == "MDF Lam Antrasit" and fronts.material == "Suntalam"
    assert [o.role for o in fronts.overrides] == ["left"]                  # door 1 follows the doors again
    whole = mm.group_changed(OWN, "cabinet", "Suntalam Beyaz")
    assert (whole.material, whole.front_material, whole.back_material) == ("Suntalam Beyaz",) * 2 + ("MDF",)
    assert whole.overrides == ()
    with pytest.raises(ValueError):
        mm.group_changed(OWN, "front", "  ")


# ---------------------------------------------------------------------------------------------- the window
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")
from tests.test_stage_bp1_gui import qt_app, window  # noqa: E402,F401 (fixtures)


def test_the_window_replaces_a_board_in_every_cabinet_in_one_step_and_the_form_shows_the_stock(window):
    from mobilya.i18n import tr
    from mobilya.ui.material_manager import MaterialManager
    stock, _ = st.add_sheets(st.Stock(), "MDF Lake Kaşmir", 18, 2800, 2100, 3)
    st.save(window.settings.data_dir, stock)
    window.create_cabinet()                                     # two cabinets
    assert window.materials_button.isEnabled()
    dialog = MaterialManager(window, window._dialog_parent())
    assert dialog.tabs.tabText(0) == tr("Project materials")
    assert dialog.select("Suntalam", 18)                        # one line per board: its use, parts, area
    line = dialog.current_line()
    assert line.uses == ("carcass",) and len(line.cabinets) == 2 and line.parts > 4 and line.area > 1
    row = dialog.table.currentRow()
    assert dialog.table.item(row, 2).text().startswith(tr("Carcass")) and "m²" in dialog.table.item(row, 4).text()
    assert not dialog.table.item(row, 0).icon().isNull()        # its colour
    assert dialog.replace_button.isEnabled() and dialog.own_reset_button.isHidden()
    count = len(window.cad.transactions)
    assert dialog.replace(line, "MDF Lake Kaşmir")
    assert window.cad.transactions[count:] == ["Change materials"]          # one Undo step for both
    assert {m["parameters"]["material"] for m in window.project["cabinets"]} == {"MDF Lake Kaşmir"}
    assert dialog.current_line().material == "MDF Lake Kaşmir"
    assert not dialog.replace(dialog.current_line(), "MDF Lake Kaşmir")     # nothing left to change
    assert dialog.replace(dialog.current_line(), "", 16)                     # only the thickness
    assert {m["parameters"]["panel_thickness"] for m in window.project["cabinets"]} == {16}
    # The search, and what it says when nothing matches.
    dialog.search.setText("kasmir 16")
    assert dialog.table.rowCount() == 1 and dialog.stack.currentWidget() is dialog.table
    dialog.search.setText("zebrano")
    assert dialog.stack.currentWidget() is dialog.empty and "zebrano" in dialog.empty.text()
    assert not dialog.replace_button.isEnabled()
    dialog.search.setText("")
    # The form's materials step: the stock beside the material.
    window._load_selected()
    assert window.form.material_inputs["material"].currentText() == "MDF Lake Kaşmir"
    dialog.close()


def test_parts_with_their_own_material_are_a_line_and_go_back_in_one_step(window):
    from mobilya.ui.material_manager import MaterialManager
    assert window.change_parts([("left", "material", "Suntalam Ceviz")])
    dialog = MaterialManager(window, window._dialog_parent())
    assert dialog.select("Suntalam Ceviz", 18)
    line = dialog.current_line()
    assert line.uses == ("own",) and line.own[0][1] == "left" and line.cabinets == (window.selected,)
    assert not dialog.own_reset_button.isHidden()
    count = len(window.cad.transactions)
    assert dialog.reset_own()
    assert len(window.cad.transactions) == count + 1
    assert not dialog.select("Suntalam Ceviz", 18)
    dialog.scope.setCurrentIndex(dialog.scope.findData("cabinet"))       # the selected cabinet only
    assert all(line.cabinets == (window.selected,) for line in dialog.lines)
    dialog.close()


def test_an_empty_project_says_what_to_do(window):
    from mobilya.ui.material_manager import MaterialManager
    window.project["cabinets"] = []
    window.analysis = None
    dialog = MaterialManager(window, window._dialog_parent())
    assert dialog.stack.currentWidget() is dialog.empty and not dialog.replace_button.isEnabled()
    assert dialog.empty.text()
    dialog.close()


def test_the_form_buttons_follow_the_mode(window):
    assert window.selected is not None and not window.update_button.isHidden()
    assert window.action_row.indexOf(window.update_button) == 0         # editing: Apply first
    window._enter_create_mode()
    assert window.update_button.isHidden() and window.action_row.indexOf(window.create_button) == 0
