"""December 2026: the decor list by colour only - no maker's name, each colour once with one colour (#rrggbb and RGB),
in each board type it comes in; the makers' names of before still find their board (a project, a sheet price, a stock
piece, the 3D colour and the render of an older version)."""
from pathlib import Path
import re

from mobilya.domain import material_names
from mobilya.domain.cabinet import Cabinet
from mobilya.services import decors
from mobilya.services.materials import Catalog, SheetMaterial, load_catalog

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "mobilya" / "data" / "materials.json"
MAKERS = re.compile(r"\b(agt|kastamonu|yıldız|yildiz|starwood|entegre|glossmax|evogloss|mattplus|supramat|trendy)\b|"
                    r"^(acr|ea)\s*\d", re.IGNORECASE)
OLD = "Kastamonu MDF Lam D143 Antrasit"           # a maker's decor name up to November 2026
OTHER = "AGT MDF Lam L004 Antrasit"               # the same colour of another maker
GLOSS = "Kastamonu Glossmax D143 Antrasit"        # the same colour, a gloss panel


def test_each_colour_once_without_a_makers_name_and_with_its_rgb():
    colours = decors.colours()
    assert len(colours) > 600
    names = [c.name for c in colours]
    assert len(names) == len({n.casefold() for n in names})
    assert not [n for n in names if MAKERS.search(n)]
    for colour in colours:
        assert re.fullmatch(r"#[0-9a-f]{6}", colour.hex)
        assert colour.rgb == tuple(int(colour.hex[i:i + 2], 16) for i in (1, 3, 5))
        assert colour.boards and all(board.hex == colour.hex and board.name == colour.name for board in colour.boards)
    assert set(decors.types()) == {"MDF Lam", "Suntalam", "Parlak Panel", "Mat Panel", "Akrilik Panel"}
    materials = [m.name for m in decors.materials()]
    assert not [n for n in materials if MAKERS.search(n)]
    assert not [m for m in decors.materials() if m.code or MAKERS.search(m.note)]


def test_one_shade_per_colour_the_makers_middle_one():
    by_name = {c.name: c for c in decors.colours()}
    assert by_name["Antrasit"].hex == "#48525e"            # AGT #696d70, Kastamonu #48525e (×4), gloss #353534
    assert by_name["Bianco"].hex == "#efece1"              # one maker's #4f433a is far off the others: left out
    assert by_name["Antrasit"].types[:1] == ("MDF Lam",) and "Parlak Panel" in by_name["Antrasit"].types


def test_a_colour_in_two_board_types_stays_two_boards():
    lam, gloss = decors.find("MDF Lam Antrasit"), decors.find("Parlak Panel Antrasit")
    assert lam is not None and gloss is not None and lam.type != gloss.type and lam.hex == gloss.hex
    assert (lam.finish, gloss.finish) == ("mat", "parlak")


def test_every_old_name_finds_its_board_of_today():
    old = [(name, decor) for decor in decors.decors() for name in decor.was]
    assert len(old) == 781 and len({n.casefold() for n, _ in old}) == 781     # every decor of before, once
    for name, decor in old:
        assert material_names.current(name) == decor.material
        assert decors.find(name) is decor
    assert material_names.current(OLD) == material_names.current(OTHER) == "MDF Lam Antrasit"
    assert material_names.current(GLOSS) == "Parlak Panel Antrasit"
    assert material_names.current("  kastamonu mdf lam   D143 antrasit ") == "MDF Lam Antrasit"
    for name in ("Suntalam Beyaz", "MDF", "Benim Desenim", ""):
        assert material_names.current(name) == name                           # any other name stays
    assert material_names.current(None) is None


def test_an_old_cabinet_reads_its_materials_by_todays_names():
    spec = Cabinet(width=600, height=720, depth=560, door_count=1, material=OLD, front_material=GLOSS,
                   back_material="MDF", worktop_material=OTHER, overrides=("left/material=" + OTHER,))
    assert (spec.material, spec.front_material, spec.back_material, spec.worktop_material) == (
        "MDF Lam Antrasit", "Parlak Panel Antrasit", "MDF", "MDF Lam Antrasit")
    assert spec.overrides_by_role()["left"]["material"] == "MDF Lam Antrasit"
    assert Cabinet(**{**spec.__dict__}) == spec
    plain = Cabinet(width=600, height=720, depth=560, material="Suntalam Beyaz")
    assert plain.material == "Suntalam Beyaz"


def test_an_old_project_file_opens_with_todays_names():
    from mobilya.services.project_json import export_data, read_project
    from tests.helpers import model_at
    data = export_data({"label": "Eski", "code": "ES", "solids": [],
                        "cabinets": [dict(model_at(Cabinet(door_count=1)), name="Cabinet")]})
    data["cabinets"][0]["parameters"].update(material=OLD, front_material=GLOSS)   # as an older version wrote it
    parameters = read_project(data).items[0].parameters
    assert (parameters["material"], parameters["front_material"]) == ("MDF Lam Antrasit", "Parlak Panel Antrasit")


def test_a_sheet_and_its_price_of_before_are_found_by_the_new_name_and_the_old():
    catalog = Catalog(sheets=[SheetMaterial(OLD, 18, 2800, 2100, 1500.0)])
    for name in ("MDF Lam Antrasit", OLD, OTHER, "mdf lam antrasit"):
        sheet = catalog.sheet_for(name, 18)
        assert sheet.known and sheet.price == 1500.0, name
    assert not catalog.sheet_for("MDF Lam Antrasit", 8).known
    assert not catalog.sheet_for("Parlak Panel Antrasit", 18).known          # another board type
    both = Catalog(sheets=[SheetMaterial(OLD, 18, price=1500.0), SheetMaterial("MDF Lam Antrasit", 18, price=1700.0)])
    assert both.sheet_for("MDF Lam Antrasit", 18).price == 1700.0              # the very name first
    assert both.sheet_for(OLD, 18).price == 1500.0
    new = Catalog(sheets=[SheetMaterial("MDF Lam Antrasit", 18, price=1700.0)])
    assert new.sheet_for(OLD, 18).price == 1700.0                             # an old project finds the new sheet


def test_the_stock_of_before_is_on_the_rack_for_the_new_name():
    from mobilya.services import stock as st
    stock, _ = st.add_sheets(st.Stock(), OLD, 18, 2800, 2100, 2, today="2026-11-01")
    assert len(st.matching(stock, "MDF Lam Antrasit", 18)) == 2
    assert len(st.matching(stock, OTHER, 18)) == 2
    assert st.matching(stock, "Parlak Panel Antrasit", 18) == []


def test_an_old_name_has_its_colour_its_type_and_the_workshops_entry():
    catalog = load_catalog(DEFAULTS)
    workshop = catalog.board_material("MDF Lam Antrasit")                    # the shipped workshop list has it
    assert catalog.board_material(OLD) == workshop == catalog.board_material(OTHER)
    gloss = catalog.board_material(GLOSS)
    assert (gloss.name, gloss.type, gloss.colour, gloss.hex) == ("Parlak Panel Antrasit", "Parlak Panel",
                                                                 "Antrasit", "#48525e")
    names = catalog.material_names()
    assert "Parlak Panel Antrasit" in names and OLD not in names and not [n for n in names if MAKERS.search(n)]


def test_the_3d_colour_and_the_render_of_a_model_built_before(tmp_path):
    from mobilya.cad import edge_colors
    from mobilya.services.render import decors_of
    catalog = load_catalog(DEFAULTS)
    edge_colors.set_materials(catalog.materials())
    try:
        assert edge_colors.material_color(GLOSS) == edge_colors.material_color("Parlak Panel Antrasit") is not None
        assert edge_colors.material_color("Benim Desenim") is None
    finally:
        edge_colors.set_materials([])
    looks = decors_of(catalog, tmp_path)
    assert looks[GLOSS.casefold()] == looks["parlak panel antrasit"]
    assert looks[OLD.casefold()] == looks["mdf lam antrasit"]


def test_an_old_panel_model_of_a_bound_part():
    from mobilya.domain.bound.panel_models import PanelModel
    model = PanelModel("eski_18", f"{OLD} 18 mm", OLD, 18.0)
    assert (model.material, model.name) == ("MDF Lam Antrasit", "MDF Lam Antrasit 18 mm")
    own = PanelModel("benim_18", "Benim levham", OLD, 18.0)
    assert own.name == "Benim levham"


def test_the_photo_of_an_old_name_is_fetched_once(tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr(decors, "fetch", lambda d, data_dir, timeout=15.0: fetched.append(d.key) or Path("x"))
    thread = decors.prefetch([OLD, OTHER, "MDF Lam Antrasit"], tmp_path, {decors.PREFERENCE: True})
    thread.join(5)
    assert fetched == [decors.find("MDF Lam Antrasit").key]


def test_the_supplier_names_of_a_colour_for_the_sheet_order(tmp_path):
    """The screens say the colour only; where sheets are ordered the makers' decors it is are written beside it."""
    from mobilya.services.cutlist import CutlistRow, column_title, export_csv
    assert material_names.supplier("MDF Lam Antrasit") == f"{OTHER} / {OLD}"
    assert material_names.supplier(OLD) == material_names.supplier("mdf lam antrasit")      # an old project, too
    assert GLOSS in material_names.supplier("Parlak Panel Antrasit")
    assert not [d for d in decors.decors() if not material_names.supplier(d.material)]   # every decor colour has one
    for name in ("MDF", "Benim Desenim", "", None):
        assert material_names.supplier(name) == ""
    rows = [CutlistRow("Yan", 2, 720, 560, 18, "MDF Lam Antrasit"), CutlistRow("Arka", 1, 700, 580, 8, "MDF")]
    lines = Path(export_csv(rows, tmp_path / "a.csv")).read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].split(";")[-1] == "supplier"
    assert lines[1].endswith(f"{OTHER} / {OLD}") and lines[2].endswith(";")
    for profile, columns in (("excel", None), ("custom", ("part_name", "material", "supplier"))):
        text = Path(export_csv(rows, tmp_path / f"{profile}.csv", profile, "tr", columns=columns)).read_text(
            encoding="utf-8-sig")
        assert column_title("supplier") in text.splitlines()[0] and OLD in text, profile
    optimizer = Path(export_csv(rows, tmp_path / "o.csv", "optimizer")).read_text(encoding="utf-8")
    assert OLD not in optimizer                              # the optimiser's columns stay as they are
