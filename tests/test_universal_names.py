"""December 2026: Freeniture outside Turkey. An English interface shows the shipped board types and plain colours in
English (only what is shown: the projects keep the names), and a new workshop's currency and sheet libraries follow
the computer's region."""
from contextlib import contextmanager
import json
from pathlib import Path

import pytest

from mobilya import i18n
from mobilya.domain import material_names as names
from mobilya.domain.cabinet import Cabinet
from mobilya.services import region
from mobilya.services.cutlist import CutlistRow, _excel_rows, excel_headers
from mobilya.services.materials import load_catalog, material_library

DATA = Path(__file__).resolve().parents[1] / "mobilya" / "data"


@contextmanager
def english():
    i18n.set_language("en")
    try:
        yield
    finally:
        i18n.set_language("tr")


def test_english_shows_the_board_types_and_plain_colours_in_english_and_reads_them_back():
    with english():
        assert names.shown("Suntalam Beyaz") == "Melamine chipboard White"
        assert names.shown("MDF Lake Açık Gri") == "Lacquered MDF Light grey"
        assert names.shown("MDF Lam Capri") == "Melamine MDF Capri"            # a decor's own name stays
        assert names.shown("Laminat Tezgah") == "Laminate worktop" and names.shown("Meşe") == "Oak"
        assert names.shown("Kastamonu Glossmax") == "Kastamonu Glossmax"      # a maker's product stays
        for name in ("Suntalam Beyaz", "MDF Lake Açık Gri", "MDF Lam Capri", "Kontrplak", "Meşe", "HDF"):
            assert names.current(names.shown(name)) == name                    # read back as the material itself
        # A name that is a material already never turns into another ("Plywood 4×8 ft" is a library sheet).
        assert names.current("Plywood 4×8 ft (23/32 in)") == "Plywood 4×8 ft (23/32 in)"
        assert names.current("Kastamonu MDF Lam D143 Antrasit") == "MDF Lam Antrasit"     # old names still work
        cabinet = Cabinet(material="Melamine chipboard White", back_material="HDF", front_material="Melamine MDF Oak")
        assert (cabinet.material, cabinet.front_material) == ("Suntalam Beyaz", "MDF Lam Meşe")
    # Turkish: every name as it is, nothing read as an English one.
    assert names.shown("Suntalam Beyaz") == "Suntalam Beyaz"
    assert names.current("Melamine chipboard White") == "Melamine chipboard White"


def test_no_english_colour_is_already_a_decor_of_its_own():
    """The tables never take a colour a decor is named by (a decor called "Teak" stays Teak)."""
    colours = json.loads((DATA / "decors.json").read_text(encoding="utf-8"))["colours"]
    decor_names = {c["name"].casefold() for c in colours}
    assert not decor_names & {v.casefold() for v in names.COLOURS_EN.values()}
    assert len(set(names.COLOURS_EN.values())) == len(names.COLOURS_EN)
    assert len(set(names.TYPES_EN.values())) == len(names.TYPES_EN)


def test_the_people_s_cut_list_names_the_material_in_the_interface_language():
    row = CutlistRow("Side", 2, 720, 560, 18, "Suntalam Beyaz", "M1")
    with english():
        (data,) = _excel_rows([row], ".")
        assert data[excel_headers()[7]] == "Melamine chipboard White"
    (data,) = _excel_rows([row], ",")
    assert data[excel_headers()[7]] == "Suntalam Beyaz"


def test_the_picker_shows_english_and_gives_the_material_itself(qt_app):
    from mobilya.ui.material_picker import Entry, MaterialPicker
    with english():
        picker = MaterialPicker([Entry("Suntalam Beyaz", kind="Suntalam"), Entry("MDF Lam Capri", kind="MDF Lam")])
        assert picker.list.item(picker.list.count() - 1).text() in ("Melamine chipboard White", "Melamine MDF Capri")
        assert picker.select("Melamine chipboard White") and picker.text() == "Suntalam Beyaz"
    from mobilya.ui.material_picker import matches
    with english():
        assert matches(Entry("Suntalam Beyaz", kind="Suntalam"), "chipboard white")    # the English words find it
    assert matches(Entry("Suntalam Beyaz", kind="Suntalam"), "suntalam beyaz")


@pytest.fixture
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


# --- the region ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, code", [("de-DE", "DE"), ("en_US.UTF-8", "US"), ("English_United States.1252", "US"),
                                        ("Turkish_Türkiye.1254", "TR"), ("sr-Latn-RS", "RS"), ("C", ""), ("", "")])
def test_the_region_a_locale_name_gives(name, code):
    assert region.region_of(name) == code


def test_currency_and_libraries_follow_the_region():
    assert (region.currency("TR"), region.libraries("TR")) == ("TL", [])
    assert (region.currency("US"), region.libraries("US")) == ("USD", ["na"])
    assert (region.currency("CA"), region.libraries("CA")) == ("CAD", ["na"])
    assert (region.currency("FR"), region.libraries("FR")) == ("EUR", ["eu"])
    assert (region.currency("GB"), region.libraries("GB")) == ("GBP", ["eu"])
    assert region.currency("ZZ") == "EUR"


def test_a_new_workshop_gets_the_currency_of_its_region_and_its_own_stays(tmp_path, monkeypatch):
    monkeypatch.setenv("MOBILYA_REGION", "US")
    region.system_region.cache_clear()
    try:
        assert load_catalog(DATA / "materials.json").currency == "USD"
        own = tmp_path / "materials.local.json"
        own.write_text(json.dumps({"currency": "TL"}), encoding="utf-8")
        assert load_catalog(DATA / "materials.json", own).currency == "TL"      # the workshop's choice wins
    finally:
        monkeypatch.delenv("MOBILYA_REGION")
        region.system_region.cache_clear()
    assert load_catalog(DATA / "materials.json").currency == "TL"


def test_the_north_american_library_has_4_by_8_sheets_without_prices():
    library = material_library("na")
    assert library is not None and library.sheets and library.sources
    assert all((s.length, s.width) == (2438.4, 1219.2) and s.price == 0 and s.source for s in library.sheets)
    catalog = load_catalog(DATA / "materials.json", None, ["na"])
    assert catalog.libraries == ("na",) and catalog.sheet_for("Plywood 4×8 ft (23/32 in)", 18).known


def test_no_turkish_board_name_is_left_in_the_lists_and_texts_of_an_english_interface():
    """December 2026: the saw plan's summary, the cost table, a part's line and a board's texts still said "Suntalam"."""
    from mobilya.domain.bound import panel_models
    from mobilya.services import costing, nesting, product_tree
    from mobilya.services.defaults import thickness_warning
    from mobilya.ui.drawings import sheet_summary_text
    catalog = load_catalog(DATA / "materials.json")
    rows = [CutlistRow("Side", 1, 5000, 2600, 18, "Suntalam"), CutlistRow("Shelf", 1, 700, 500, 18, "Suntalam")]
    with english():
        plan = nesting.nest(rows, catalog)
        texts = [sheet_summary_text(m, t, found) for (m, t), found in nesting.summaries(plan).items()]
        texts += plan.oversized + [line.description for line in costing.estimate(rows, plan, [], catalog).lines]
        texts += [product_tree.part_detail(Cabinet().parts()[0]), thickness_warning(catalog, "Suntalam", 11),
                  names.shown(panel_models.DEFAULT_MODEL.name)]
        assert len(plan.oversized) == 1 and all(texts)
        assert all("Melamine chipboard" in text and "Suntalam" not in text for text in texts
                   if "mm" in text and "band" not in text.casefold()), texts
    assert names.shown("Kontrplak Huş") == "Kontrplak Huş"


def test_a_band_named_in_english_keeps_its_own_name():
    with english():
        assert names.typed(names.shown("Antrasit")) == "Antrasit" and names.shown("Kontrplak Huş") == "Plywood Birch"
