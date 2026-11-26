"""Stage E1: production part IDs, cut list CSV profiles and the edge-banding list."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import csv
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS, PRESETS_BY_KEY
from mobilya.domain.production import (
    cabinet_codes, clean_project_code, compact_ids, join_ids, next_cabinet_code, part_code, piece_codes,
    production_id, solid_part_code, worktop_id,
)
from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import SOLID_PRESETS
from mobilya.domain.solid.stock import group_stock, stock_rows
from mobilya.errors import FurnitureError
from mobilya.services.cutlist import (
    FIELDS, OPTIMIZER_FIELDS, band_rows, band_summary, edges_text, excel_headers, export_band_csv, export_csv,
    from_model, from_project, group_rows,
)
from mobilya.services.drilling_export import CSV_FIELDS, DrilledCabinet, export_cnc, hole_rows
from mobilya.services.materials import load_catalog
from mobilya.services.preferences import Preferences
from mobilya.services.project import analyze
from tests.helpers import ROOT_CATALOG, model_at

# Every kind of part the cabinet domain makes (stages 7–C+).
CONFIGURATIONS = [p.spec for p in PRESETS] + [
    dict(partition_count=4, door_count=2, shelf_count=3, width=2400, height=2200, depth=600, drawer_count=2,
         drawer_bays=(1, 3), filler_left=50, filler_right=50, filler_top=100, back_type="none"),
    dict(corner_type="l_shape", width=900, corner_width=900, door_count=2, shelf_count=2, height=820, depth=560,
         plinth_height=100),
    dict(corner_type="blind", corner_side="right", width=1100, door_count=1, shelf_count=1, height=820, depth=560),
    dict(door_style="framed", door_count=2, drawer_count=2, drawer_position="top", drawer_height=150, shelf_count=1,
         width=800, height=800, depth=560, front_thickness=20),
    dict(width=600, height=720, depth=560, back_type="groove", shelf_count=12),
]


def project_models():
    models = [model_at(Cabinet(door_count=1, width=600, shelf_count=2), 0, label="Alt 1"),
              model_at(Cabinet(width=450, height=500, depth=400, shelf_count=0, drawer_count=3), 600, label="Komodin"),
              model_at(Cabinet(door_count=2, width=800), 1050, label="Üçüncü")]
    for model, name in zip(models, ("Cabinet", "Cabinet001", "Cabinet002")):
        model["name"] = name
    return models


# ---------------------------------------------------------------------- IDs
@pytest.mark.parametrize("config", CONFIGURATIONS, ids=range(len(CONFIGURATIONS)))
def test_every_part_of_a_cabinet_gets_a_unique_ascii_code(config):
    roles = [p.role for p in Cabinet(**config).parts()]
    codes = [part_code(role) for role in roles]
    assert len(set(codes)) == len(codes), dict(zip(roles, codes))
    assert all(code.isascii() and code.isalnum() and code == code.upper() for code in codes)
    # Every role of the domain is in the table; none falls back to its own name.
    assert all(code[:1].isdigit() for code in codes), dict(zip(roles, codes))


def test_part_codes_follow_the_published_table():
    expected = {"left": "01", "right": "02", "bottom": "03", "top": "04", "back": "05", "plinth": "06",
                "partition_2": "22", "back_rail": "31", "back_rail_3": "33", "divider": "41", "divider_2": "42",
                "shelf_03": "103", "shelf_12": "112", "shelf_b1_01": "1101", "shelf_b2_03": "1203",
                "shelf_b5_12": "1512", "shelf_02_b": "202", "shelf_02_cleat": "302", "door_2": "502",
                "door_1_stile_l": "501L", "door_1_panel": "501P", "drawer_3_face": "603", "drawer_3_bottom": "703M",
                "drawer_1_side_r": "701R", "filler_top_cleat": "19", "something_new": "SOMETHINGNEW"}
    assert {role: part_code(role) for role in expected} == expected


def test_solid_wood_parts_get_unique_codes():
    for preset in SOLID_PRESETS:
        spec = preset.furniture()
        roles = [p.role for p in spec.parts()] + [e.key for e in spec.assembly().extras]
        codes = [solid_part_code(role) for role in roles]
        assert len(set(codes)) == len(codes), (preset.key, dict(zip(roles, codes)))
        # D+: wedges (W…) and keys (K…) are numbered by their rail and leg
        assert all(code[:1].isdigit() or code[:1] in "WK" for code in codes), (preset.key, dict(zip(roles, codes)))
    assert solid_part_code("leg_fl") == "01" and solid_part_code("top_2") == "102"
    assert solid_part_code("back_slat_3") == "403" and solid_part_code("corner_block") == "92"


def test_unit_numbers_come_from_freecad_names_not_list_order():
    assert cabinet_codes(["Cabinet", "Cabinet001", "Cabinet002"]) == {
        "Cabinet": "D1", "Cabinet001": "D2", "Cabinet002": "D3"}
    # The second cabinet was deleted: the third keeps D3; the order of the list does not matter.
    assert cabinet_codes(["Cabinet002", "Cabinet"]) == {"Cabinet002": "D3", "Cabinet": "D1"}
    # Names FreeCAD did not make (older tests, imports) get the next free numbers.
    assert cabinet_codes(["Cabinet001", "Odd"]) == {"Cabinet001": "D2", "Odd": "D3"}
    assert piece_codes(["SolidPiece001", "SolidPiece"]) == {"SolidPiece001": "S2", "SolidPiece": "S1"}
    assert next_cabinet_code(["Cabinet", "Cabinet003"]) == "D5"
    assert production_id("M1", "D3", "07") == "M1-D3-07"
    assert worktop_id("K2", "worktop_3") == "K2-WT-03"


def test_project_code_is_cleaned_to_ascii():
    assert clean_project_code("  çağ-12 ") == "CAG12"
    assert clean_project_code("tezgâh") == "TEZGAH"
    assert clean_project_code("") == clean_project_code(None) == "M1"
    assert clean_project_code("abcdefghijk") == "ABCDEFGH"


def test_ids_do_not_depend_on_list_order_or_other_parts():
    models = project_models()
    catalog = load_catalog(ROOT_CATALOG)
    ids = {(r.cabinet, r.role): r.part_id for r in analyze(models, catalog, project_code="K7").rows}
    reordered = {(r.cabinet, r.role): r.part_id for r in analyze(models[::-1], catalog, project_code="K7").rows}
    assert ids == reordered
    assert ids[("Komodin", "drawer_2_face")] == "K7-D2-602"
    assert ids[("Üçüncü", "door_2")] == "K7-D3-502"
    # A door added to the first cabinet does not move its shelf numbers.
    shelves = {role: pid for (cabinet, role), pid in ids.items() if cabinet == "Alt 1" and role.startswith("shelf")}
    models[0] = dict(model_at(replace(Cabinet(door_count=2, width=600, shelf_count=2)), 0, label="Alt 1"),
                     name="Cabinet")
    after = {r.role: r.part_id for r in analyze(models, catalog, project_code="K7").rows if r.cabinet == "Alt 1"}
    assert all(after[role] == pid for role, pid in shelves.items())


def test_grouped_rows_list_their_ids_and_worktops_have_ids():
    models = project_models()
    rows = from_project(models, [], "M1")
    grouped = group_rows(rows)
    total = sorted(pid for row in grouped for pid in row.part_id.split(", "))
    assert total == sorted(row.part_id for row in rows)
    sides = next(r for r in grouped if "M1-D1-01" in r.part_id)
    assert sides.quantity == len(sides.part_id.split(", "))
    assert compact_ids("M1-D1-01, M1-D1-02, M1-D2-01") == "M1-D1-01/02 · M1-D2-01"
    assert join_ids(["M1-D1-110", "M1-D1-102", "M1-D1-102"]) == "M1-D1-102, M1-D1-110"
    base = Cabinet(width=600, height=820, depth=560, plinth_height=100, worktop_thickness=38, door_count=1)
    worktop_models = [dict(model_at(base, 0, label="A"), name="Cabinet")]
    analysis = analyze(worktop_models, load_catalog(ROOT_CATALOG), project_code="M1")
    assert [r.part_id for r in analysis.rows if r.group == "worktop"] == ["M1-WT-01"]


def test_rows_without_a_unit_keep_the_old_shape():
    model = model_at(Cabinet(), label="Dolap")
    assert all(row.part_id == "" for row in from_model(model))
    assert all(row.part_id.startswith("M2-D4-") for row in from_model(model, "M2-D4"))


def test_solid_stock_rows_carry_ids():
    spec = SolidFurniture()
    rows = stock_rows(spec, "Masa", "M1-S1")
    assert {r.role: r.part_id for r in rows}["leg_fl"] == "M1-S1-01"
    legs = next(r for r in group_stock(rows) if r.group == "leg")
    assert legs.part_id == "M1-S1-01, M1-S1-02, M1-S1-03, M1-S1-04"
    assert all(r.part_id == "" for r in stock_rows(spec, "Masa"))


# ---------------------------------------------------------------------- CSV profiles
def rows_for_export():
    return group_rows(from_project(project_models(), [], "M1"))


def read(path, delimiter, encoding="utf-8-sig"):
    with path.open(encoding=encoding, newline="") as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def test_generic_profile_appends_the_id_column(tmp_path):
    rows = rows_for_export()
    target = tmp_path / "genel.csv"
    export_csv(rows, target)
    data = read(target, ";")
    assert FIELDS[13] == "part_id" and FIELDS[:13] == (           # later columns come after it (band code, shape)
        "part_name", "quantity", "length", "width", "thickness", "material", "cabinet", "band_length", "band_width",
        "grain", "cut_length", "cut_width", "holes")
    assert list(data[0]) == list(FIELDS)
    assert all(r["part_id"].startswith("M1-D") for r in data)
    assert target.read_bytes().startswith(b"\xef\xbb\xbf")


def test_optimizer_profile_has_saw_sizes_and_edges(tmp_path):
    rows = rows_for_export()
    target = tmp_path / "opt.csv"
    export_csv(rows, target, "optimizer")
    raw = target.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert raw.splitlines()[0].decode("ascii") == ",".join(OPTIMIZER_FIELDS)
    data = read(target, ",", "utf-8")
    door = next(r for r, row in zip(data, rows) if row.role == "door_1" or "door_1" in row.part_id)
    source = next(row for row in rows if row.part_id == door["Label"])
    assert float(door["Length"]) == pytest.approx(source.cut_length)
    assert float(door["Width"]) == pytest.approx(source.cut_width)
    assert (door["EdgeL1"], door["EdgeL2"], door["EdgeW1"], door["EdgeW2"]) == ("2", "2", "2", "2")
    side = next(r for r in data if r["Label"].startswith("M1-D1-01"))
    assert (side["EdgeL1"], side["EdgeL2"], side["EdgeW1"]) == ("0.8", "", "")
    assert side["Grain"] == "L" and side["CanRotate"] == "0"
    back = next(r for r in data if "-05" in r["Label"])
    assert back["Grain"] == "" and back["CanRotate"] == "1"
    assert all(int(r["Quantity"]) >= 1 for r in data)


def test_excel_profile_uses_the_language_decimal_and_separator(tmp_path):
    rows = rows_for_export()
    turkish = tmp_path / "excel_tr.csv"
    export_csv(rows, turkish, "excel", language="tr")
    header = turkish.read_text(encoding="utf-8-sig").splitlines()[0]
    assert header.split(";") == list(excel_headers()) and header.startswith("Parça kimliği;")
    data = read(turkish, ";")
    assert any("," in r["Bant kalınlığı"] for r in data)        # 0,8
    english = tmp_path / "excel_en.csv"
    export_csv(rows, english, "excel", language="en")
    data = read(english, ",")
    assert any(r["Bant kalınlığı"] == "0.8" for r in data)
    with pytest.raises(FurnitureError, match="zaten var"):
        export_csv(rows, english, "excel", language="en")
    with pytest.raises(FurnitureError):
        export_csv(rows, tmp_path / "x.csv", "mpr")


# ---------------------------------------------------------------------- banding list
def test_band_list_names_the_edges_and_totals_per_band_type(tmp_path):
    rows = rows_for_export()
    banded = band_rows(rows)
    assert all(r.edges for r in banded)
    door = next(r for r in banded if "-501" in r.part_id or "-502" in r.part_id)
    assert door.edges == "L1 L2 W1 W2" and door.band_type == "PVC 2 mm"
    side = next(r for r in banded if r.part_id.startswith("M1-D1-01"))
    assert side.edges == "L1"
    totals = band_summary(rows)
    assert sum(t.metres for t in totals) == pytest.approx(sum(r.band_meters for r in rows), abs=1e-6)
    assert [t.thickness for t in totals] == sorted((t.thickness for t in totals), reverse=True)
    assert all(t.to_order == pytest.approx(round(t.metres * 1.1, 2)) for t in totals)
    target = tmp_path / "bant.csv"
    export_band_csv(rows, target)
    data = read(target, ";")
    assert len(data) == len(banded) and data[0]["edges"]
    with pytest.raises(FurnitureError, match="zaten var"):
        export_band_csv(rows, target)
    with pytest.raises(FurnitureError):
        export_band_csv([r for r in rows if not r.band_meters], tmp_path / "bos.csv")


def test_edges_text_matches_band_counts():
    rows = from_model(model_at(Cabinet(door_count=1)), "M1-D1")
    by_role = {r.role: r for r in rows}
    assert edges_text(by_role["left"]) == "L1"
    assert edges_text(by_role["door_1"]) == "L1 L2 W1 W2"
    assert edges_text(by_role["back"]) == ""


# ---------------------------------------------------------------------- CNC files and holes
def test_hole_list_and_dxf_names_carry_the_part_id(tmp_path):
    entries = [DrilledCabinet.of("Alt Dolap", PRESETS_BY_KEY["kitchen_base"].cabinet(), code="M1-D2")]
    rows = hole_rows(entries)
    assert CSV_FIELDS[-1] == "part_id" and CSV_FIELDS[:15] == (
        "cabinet", "part", "face", "no", "purpose", "x", "y", "diameter", "depth", "through", "counter_diameter",
        "counter_depth", "optional", "angle_deg", "file")
    assert {"M1-D2-01", "M1-D2-02", "M1-D2-501"} <= {r["part_id"] for r in rows}
    assert all(r["file"].startswith(r["part_id"] + "__") for r in rows)
    export_cnc(entries, tmp_path / "cnc")
    names = [p.name for p in (tmp_path / "cnc").glob("*.dxf")]
    assert names and all(n.startswith("M1-D2-") for n in names)
    # Without a code the names stay as before stage E.
    plain = hole_rows([DrilledCabinet.of("Alt Dolap", PRESETS_BY_KEY["kitchen_base"].cabinet())])
    assert all(r["part_id"] == "" and r["file"].startswith("Alt_Dolap__") for r in plain)


# ---------------------------------------------------------------------- preferences
def test_preferences_survive_and_tolerate_broken_files(tmp_path):
    prefs = Preferences(tmp_path)
    assert prefs.get("cutlist_profile", "generic") == "generic"
    prefs.set("cutlist_profile", "excel")
    assert Preferences(tmp_path).get("cutlist_profile", "generic") == "excel"
    (tmp_path / "preferences.json").write_text("{broken", encoding="utf-8")
    assert Preferences(tmp_path).get("cutlist_profile", "generic") == "generic"
    (tmp_path / "preferences.json").write_text('{"cutlist_profile": 5}', encoding="utf-8")
    assert Preferences(tmp_path).get("cutlist_profile", "generic") == "generic"


# ---------------------------------------------------------------------- interface
@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def make_window(tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    return MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)


def close(window):
    window._catalog_dirty = False
    for widget in (window.panel, window.outputs):
        widget.close()
        widget.deleteLater()


def load(window):
    models = project_models()
    for model in models:
        model["fronts_visible"] = True
    env = {"freecad_version": ["1", "0", "2"], "documents": ["Doc"]}
    window._success({"kind": "select", "environment": env, "document": "Doc", "selected": "Cabinet001",
                     "project": {"document": "Doc", "label": "Mutfak", "file": "", "cabinets": models, "code": "AK"},
                     "path": None})
    return models


def test_cut_list_tab_shows_ids_and_remembers_the_csv_profile(qt_app, tmp_path):
    window = make_window(tmp_path)
    try:
        load(window)
        # The last column marks parts made differently from the rule (stage O2); hidden without exceptions.
        assert window.parts_table.isColumnHidden(window.parts_table.columnCount() - 1)
        last = window.parts_table.columnCount() - 2
        assert window.parts_table.horizontalHeaderItem(last).text() == "Parça kimliği"
        ids = [window.parts_table.item(r, last).text() for r in range(window.parts_table.rowCount())]
        # More than one cabinet: the whole project by default, each part with its own cabinet's ID.
        assert any(i.startswith("AK-D1-") for i in ids) and any(i.startswith("AK-D2-") for i in ids)
        window.cut_scope.setCurrentIndex(window.cut_scope.findData("cabinet"))
        ids = [window.parts_table.item(r, last).text() for r in range(window.parts_table.rowCount())]
        assert ids and all(i.startswith("AK-D2-") for i in ids)
        window.csv_profile.setCurrentIndex(window.csv_profile.findData("optimizer"))
        assert "optimizasyon" in window.profile_hint.text()
    finally:
        close(window)
    again = make_window(tmp_path)
    try:
        assert again.csv_profile.currentData() == "optimizer"
    finally:
        close(again)


def test_production_tab_lists_banding_and_takes_a_project_code(qt_app, tmp_path):
    window = make_window(tmp_path)
    try:
        assert window.tabs.tabText(window.tabs.indexOf(window.production.tab)) == "Üretim"
        load(window)
        production = window.production
        assert production.code_input.text() == "AK"
        assert production.band_table.rowCount() > 0
        assert "PVC 2 mm" in production.band_totals.text()
        production.export_banding_path(tmp_path / "bant.csv")
        assert (tmp_path / "bant.csv").is_file()
        # Without FreeCAD the code is kept in the session and every ID follows at once.
        window.document = None
        production.code_input.setText("yeni 5")
        production._code_edited()
        assert production.code_input.text() == "YENI5"
        assert window.project_code() == "YENI5"
        assert window.analysis.rows[0].part_id.startswith("YENI5-D")
        entries = window._drilled_entries()
        assert entries[0].code.startswith("YENI5-D")
    finally:
        close(window)


def test_techdraw_buttons_need_freecad_and_a_selection(qt_app, tmp_path):
    from mobilya.cad.techdraw import choose_scale
    window = make_window(tmp_path)
    try:
        buttons = window.production.page_buttons
        assert not any(button.isEnabled() for button in buttons.values())       # no FreeCAD here
        load(window)
        assert not any(button.isEnabled() for button in buttons.values())
    finally:
        close(window)
    assert choose_scale(600, 820, 560) == 10 and choose_scale(4000, 2300, 3000) == 50
