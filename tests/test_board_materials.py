"""Board materials by type and colour (October 2026): the library's entries, the type of a name without one, the
catalogue's names and grain, the user's own list once saved, and pieces alike in the stock gathered."""
import json

import pytest

from mobilya.errors import FurnitureError
from mobilya.services import board_materials as bm
from mobilya.services import stock as st
from mobilya.services.board_materials import BoardMaterial
from mobilya.services.materials import load_catalog
from mobilya.settings import PACKAGE_DIR

SHIPPED = PACKAGE_DIR / "data" / "materials.json"


def test_a_material_is_a_type_and_a_colour_and_a_name_without_an_entry_still_has_a_type():
    library = bm.checked([BoardMaterial("", "Suntalam", "Antrasit", "#3F4347"), BoardMaterial("MDF Lam", "MDF Lam"),
                          BoardMaterial("MDF", "MDF")])
    assert library[0].name == "Suntalam Antrasit" and library[0].hex == "#3f4347"
    assert bm.type_of(library, "suntalam  antrasit") == "Suntalam"
    assert bm.type_of(library, "Suntalam Beyaz Parlak") == "Suntalam"
    assert bm.type_of(library, "MDF Lam Ceviz") == "MDF Lam" and bm.type_of(library, "MDF Laminat") == "MDF"
    assert bm.type_of(library, "Kompakt") == "Kompakt"
    assert bm.types(library, ["Kompakt Siyah", "Suntalam Beyaz"]) == ["Suntalam", "MDF Lam", "MDF", "Kompakt Siyah"]
    with pytest.raises(FurnitureError):
        bm.checked([BoardMaterial("Suntalam Antrasit", "Suntalam"), BoardMaterial("suntalam antrasit", "Suntalam")])
    with pytest.raises(FurnitureError):
        BoardMaterial("X", "Suntalam", hex="kırmızı").check()
    assert BoardMaterial.from_json(library[0].to_json()) == library[0]


def test_the_catalogue_knows_the_colours_and_the_users_own_list_wins(tmp_path):
    catalog = load_catalog(SHIPPED)
    assert {"Suntalam", "Suntalam Antrasit", "MDF Lam Ceviz"} <= set(catalog.material_names())
    assert catalog.sheet_for("Suntalam Ceviz", 18).grain and not catalog.sheet_for("Suntalam Antrasit", 18).grain
    assert catalog.board_material("Suntalam Antrasit").hex and not catalog.board_material("Suntalam").hex
    made = catalog.board_material("Suntalam Benim Rengim")                   # a name no list has: type and colour
    assert (made.type, made.colour, made.hex) == ("Suntalam", "Benim Rengim", "")
    decor = catalog.board_material("Suntalam Kum Beji")                      # a decor colour (December 2026)
    assert (decor.type, decor.colour) == ("Suntalam", "Kum Beji") and decor.hex
    own = tmp_path / "materials.local.json"
    own.write_text(json.dumps({"board_materials": [{"name": "Akrilik Kırmızı", "type": "Akrilik",
                                                    "colour": "Kırmızı", "hex": "#b02020"}]}), encoding="utf-8")
    catalog = load_catalog(SHIPPED, own)
    assert [m.name for m in catalog.board_materials] == ["Akrilik Kırmızı"]
    assert catalog.to_json()["board_materials"] == [{"name": "Akrilik Kırmızı", "type": "Akrilik",
                                                      "colour": "Kırmızı", "hex": "#b02020"}]


def test_pieces_alike_are_one_row_with_their_count_and_the_rack_by_material():
    stock, _ = st.add_sheets(st.Stock(), "Suntalam Antrasit", 18, 2800, 2100, 3, place="Raf A")
    stock, _ = st.add_sheets(stock, "suntalam antrasit", 18, 2800, 2100, 1, place="Raf B")
    stock, _ = st.add_offcut(stock, "Suntalam Antrasit", 18, 900, 600)
    stock = st.scrap(stock, ["ST000004"])
    groups = st.groups(stock.items)
    assert [(g.count, g.kind, g.status) for g in groups] == [(3, "sheet", "in"), (1, "sheet", "scrapped"),
                                                             (1, "offcut", "in")]
    assert groups[0].places == ("Raf A",) and groups[0].area == pytest.approx(3 * 2.8 * 2.1)
    held = st.on_rack(stock, "Suntalam Antrasit", 18)
    assert (held.sheets, held.offcuts) == (3, 1) and st.on_rack(stock, "Suntalam Antrasit", 8).sheets == 0
