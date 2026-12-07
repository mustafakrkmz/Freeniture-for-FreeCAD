"""Stage F: supplier hardware libraries, material libraries per country and units (pure Python)."""
from dataclasses import asdict, replace
import json
from pathlib import Path

import pytest

from mobilya import i18n, units
from mobilya.domain import suppliers
from mobilya.domain.cabinet import Cabinet, from_native
from mobilya.domain.drilling import drilling_plan, hinge_geometry
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.errors import FurnitureError
from mobilya.services import hardware_library as library
from mobilya.services.costing import estimate
from mobilya.services.cutlist import spec_rows
from mobilya.services.materials import Catalog, load_catalog, material_libraries, with_libraries
from mobilya.services.nesting import nest
from mobilya.services.numbers import parse_length
from mobilya.services.project_json import _cabinet_parameters, _plain

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "mobilya" / "data" / "materials.json"
BASE = dict(width=800, height=720, depth=560, door_count=2, shelf_count=1)
DRAWERS = dict(width=600, height=720, depth=560, drawer_count=3, shelf_count=0)


@pytest.fixture(autouse=True)
def millimetres():
    units.set_unit("mm")
    yield
    units.set_unit("mm")


# --- units ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, mm", [
    ("600", 600), ("600 mm", 600), ("60 cm", 600), ("1,5 m", 1500), ("23 5/8", 600.075), ("23-5/8\"", 600.075),
    ("23.625 in", 600.075), ("5/8", 15.875), ("2' 3 1/2\"", 698.5), ("2 ft 3", 685.8), ("23 5/8″", 600.075),
    ("1.250", 1250), ("12,5", 12.5),
])
def test_typed_lengths_in_millimetre_mode(text, mm):
    assert parse_length(text) == pytest.approx(mm)


@pytest.mark.parametrize("text, mm", [("23", 584.2), ("23.5", 596.9), ("23,5", 596.9), ("600 mm", 600),
                                      ("1.250", 31.75), ("3/4", 19.05)])
def test_a_bare_number_is_inches_in_inch_mode(text, mm):
    assert parse_length(text, "in") == pytest.approx(mm)
    units.set_unit("in_dec")
    assert parse_length(text) == pytest.approx(mm)


@pytest.mark.parametrize("text", ["", "abc", "-5", "1/0", "5 mm 3", "3/4 mm", "600 mm 2 in", "1 2 3", "inf"])
def test_nonsense_lengths_are_refused(text):
    with pytest.raises(ValueError):
        parse_length(text)


def test_millimetres_print_exactly_as_before():
    i18n.set_language("en")
    try:
        for value in (600, 12.5, 0.4, 1 / 3, 2438.4):
            assert units.size(value) == f"{value:g}"
            assert units.size(value, ".1f") == f"{value:.1f}"
    finally:
        i18n.set_language("tr")
    # Quality round (U5): Turkish writes the decimal comma; whole millimetres are the same text.
    assert units.size(600) == "600" and units.size(12.5) == "12,5" and units.size(600, ".1f") == "600,0"
    assert units.number(600.5) == 600.5 and units.header("Width (mm)") == "Width (mm)"


def test_inches_as_fractions_and_decimals():
    units.set_unit("in")
    assert units.size(600) == "23 5/8″" and units.size(18) == "23/32″" and units.size(25.4) == "1″"
    assert units.size(-12.7) == "-1/2″" and units.sizes((800, 720)) == "31 1/2″ × 28 11/32″"
    assert units.header("Width (mm)") == "Width (in)" and units.symbol() == "in"
    units.set_unit("in_dec")
    assert units.size(600) == "23,622″" and units.number(600) == 23.622     # Turkish: decimal comma (U5)


def test_a_translated_mm_after_an_inch_size_is_dropped():
    i18n.set_language("en")
    try:
        units.set_unit("in")
        text = i18n.tr("{count} doors {width}×{height} mm ({style}), gap {gap} mm; hinge cups {positions} mm from the "
                       "bottom.", count=2, width=units.size(400), height=units.size(700), style="x", gap="3",
                       positions="100")
        assert text.startswith("2 doors 15 3/4″×27 9/16″ (x), gap 3 mm")
        units.set_unit("mm")
        assert i18n.tr("{thickness} mm", thickness=units.size(18)) == "18 mm"
    finally:
        i18n.set_language("tr")


def test_steps_follow_the_unit():
    assert units.step(10) == 10
    units.set_unit("in")
    assert units.step(10) == pytest.approx(12.7) and units.step(1) == pytest.approx(25.4 / 16)


# --- shipped libraries ------------------------------------------------------------------------------------
def test_every_shipped_system_has_sources_with_an_edition_and_no_made_up_fields():
    libraries = suppliers.shipped_libraries()
    assert {lib.name for lib in libraries} == {"Blum", "Hettich", "Grass", "Samet", "Sliding door systems"}
    for lib in libraries:
        for system in lib.systems("sliding"):       # October 2026: no article numbers were found in the documents
            assert system.sources and all(s.document and s.edition and s.url.startswith("https://")
                                          for s in system.sources), system.key
            assert system.key.startswith(system.brand.casefold().replace("ä", "a"))
        for kind in suppliers.KINDS:
            for system in lib.systems(kind):
                assert system.sources and all(s.document and s.edition and s.url.startswith("https://")
                                              for s in system.sources), system.key
                assert system.articles, system.key
                assert system.key.startswith(system.brand.casefold())


def test_shipped_files_are_the_library_format_and_read_back_the_same():
    for path in sorted(suppliers.LIBRARY_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["format"] == suppliers.LIBRARY_FORMAT
        lib = suppliers.read_library(data)
        assert suppliers.read_library(json.loads(json.dumps(lib.to_json()))) == lib


@pytest.mark.parametrize("key, fit, boring, spacing, plate", [
    ("blum_clip_top_blumotion_110_inserta", "full", 5.5, 0, "173H7100"),
    ("blum_clip_top_blumotion_110_inserta", "half", 6.0, 0, "173H7100"),
    ("blum_clip_top_blumotion_110_inserta", "inset", 4.0, 0, "173H7100"),
    ("hettich_sensys_8645i_tb45_press", "full", 4.0, 0, "9 075 055"),
    ("hettich_sensys_8645i_tb45_press", "inset", 4.0, 3, "9 075 057"),
    ("grass_tiomos_110_screw", "full", 3.5, 2, "F058139762"),
])
def test_the_overlay_rule_sets_boring_distance_and_plate(key, fit, boring, spacing, plate):
    spec = Cabinet(**BASE, door_overlay=fit, hinge_system=key)
    setting = hinge_geometry(spec).setting
    assert (setting.boring, setting.spacing, setting.plate.code, setting.problem) == (boring, spacing, plate, "")
    system = spec.hinge_system
    # Blum's own table: overlay = arm + boring distance − plate distance.
    assert system.base(fit) + setting.boring - setting.spacing == pytest.approx(spec.overlay)


def test_an_overlay_out_of_reach_is_reported_not_hidden():
    spec = Cabinet(**BASE, front_gap=0, panel_thickness=25, hinge_system="hettich_sensys_8645i_tb45_press")
    plan = drilling_plan(spec)
    assert any(i.code == "hinge_overlay" for i in plan.issues)
    assert any("⚠" in note and "bindirme" in note for note in drilling_notes(spec))


# --- cabinets drawn with a system -------------------------------------------------------------------------
def test_without_a_system_nothing_changes():
    spec = Cabinet(**BASE)
    assert spec.hinge_system is None and spec.runner_system is None
    assert spec.native_values()["HingeSystem"] == "" and spec.native_values()["RunnerSystem"] == ""
    assert "hinge_system" not in _cabinet_parameters(asdict(spec))


def test_a_cabinet_keeps_a_copy_of_its_system_through_native_and_json():
    spec = Cabinet(**BASE, drawer_count=1, drawer_height=180, drawer_position="top",
                   hinge_system="blum_clip_top_blumotion_110_inserta",
                   runner_system="blum_tandem_plus_blumotion_560h")
    assert from_native(spec.native_values()) == spec
    values = _plain(_cabinet_parameters(asdict(spec)))
    text = json.dumps(values)
    assert Cabinet(**json.loads(text)) == spec
    # A library change never changes a saved cabinet: it drills from its own copy.
    changed = replace(spec.hinge_system, cup_depth=11.0)
    assert suppliers.newer(spec.hinge_system, [changed]) == changed
    assert hinge_geometry(spec).cup_depth == 13


def test_hinge_drilling_follows_the_datasheet():
    spec = Cabinet(**BASE, hinge_system="blum_clip_top_blumotion_110_inserta")
    plan = drilling_plan(spec)
    cups = [h for h in plan.holes if h.purpose == "hinge_cup"]
    dowels = [h for h in plan.holes if h.purpose == "hinge_fixing"]
    plates = [h for h in plan.holes if h.purpose == "hinge_plate"]
    assert len(dowels) == 2 * len(cups) and len(plates) == 2 * len(cups) and not plan.issues
    door = next(leaf for leaf in spec.door_leaves() if leaf.hinge_side == "left")
    cup = next(h for h in cups if h.role == door.role)
    assert cup.depth == 13 and cup.diameter == 35
    assert cup.origin[0] == pytest.approx(17.5 + 5.5)              # boring distance 5.5 mm for 16.5 mm overlay
    mine = sorted((h for h in dowels if h.joint == cup.joint), key=lambda h: h.origin[2])
    assert [h.origin[0] for h in mine] == [pytest.approx(cup.origin[0] + 9.5)] * 2   # away from the edge
    assert mine[1].origin[2] - mine[0].origin[2] == pytest.approx(45)
    assert all((h.diameter, h.depth) == (8, 12) for h in mine)
    side = [h for h in plates if h.joint == cup.joint]
    assert {h.origin[1] for h in side} == {37} and {h.diameter for h in side} == {5}


def test_screw_on_hinges_drill_no_cup_holes_and_samet_keeps_mobilyas_boring():
    spec = Cabinet(**BASE, hinge_system="samet_master_110_48")
    plan = drilling_plan(spec)
    assert not [h for h in plan.holes if h.purpose == "hinge_fixing"]
    assert hinge_geometry(spec).edge == 22.5            # Samet gives no boring distance: Freeniture's 5 mm
    assert any("Freeniture" in note for note in drilling_notes(spec))


def test_inset_plates_move_back_by_the_door_and_the_catalogue_extra():
    spec = Cabinet(**BASE, door_overlay="inset", hinge_system="grass_tiomos_110_screw")
    plates = {h.origin[1] for h in drilling_plan(spec).holes if h.purpose == "hinge_plate"}
    assert plates == {37 + 18 + 1.5}


def test_hinge_angles_follow_the_system():
    with pytest.raises(ValueError):
        Cabinet(**BASE, hinge_angle=95, hinge_system="hettich_sensys_8645i_tb45_press")
    spec = Cabinet(**BASE, hinge_angle=105, hinge_system="blum_clip_top_blumotion_105_screw")
    assert hardware(spec)[0] and any(i.key == "blum:75B2550" for i in hardware(spec))
    with pytest.raises(ValueError):
        Cabinet(**BASE, hinge_angle=105)


def test_door_thickness_outside_the_hinge_range_is_reported():
    plan = drilling_plan(Cabinet(**BASE, front_thickness=28, hinge_system="hettich_sensys_8645i_tb45_press"))
    assert any(i.code == "hinge_door" for i in plan.issues)


def test_hardware_list_carries_article_numbers_and_their_price_keys():
    spec = Cabinet(**BASE, hinge_system="hettich_sensys_8645i_tb45_press")
    items = {i.key: i for i in hardware(spec)}
    assert items["hettich:9 073 620"].quantity == 4 and "9 073 620" in items["hettich:9 073 620"].name
    assert items["hettich:9 075 055"].quantity == 4                 # the 0 mm plate the rule chose
    assert "hinge_screw_3.5x16" not in items        # press-in cups: no cup screws …
    assert "euro_screw_6.3x13" not in items         # … and Hettich's plates come with their Euro screws
    push = {i.key for i in hardware(replace(spec, handle_type="push", handle_spacing=0))}
    assert "hettich:9 073 620" in push                               # no push version: the same, with a note
    blum = {i.key for i in hardware(Cabinet(**BASE, handle_type="push", hinge_system=
                                            "blum_clip_top_blumotion_110_screw"))}
    assert "blum:70T3550.TL" in blum                                  # Blum's hinge without spring


def test_cost_follows_the_article_prices():
    spec = Cabinet(**BASE, hinge_system="hettich_sensys_8645i_tb45_press")
    catalog = Catalog(hardware_prices={"hettich:9 073 620": 2.5, "hettich:9 075 055": 1.0})
    rows = spec_rows(spec, "K1")
    cost = estimate(rows, nest(rows, catalog), hardware(spec), catalog)
    lines = {line.key[1]: line for line in cost.lines if line.key and line.key[0] == "hardware"}
    assert lines["hettich:9 073 620"].total == 10 and lines["hettich:9 075 055"].total == 4


def test_concealed_runners_build_the_drawer_box_the_catalogue_asks_for():
    spec = Cabinet(**DRAWERS, runner_system="blum_tandem_plus_blumotion_560h")
    assert spec.drawer_slide_length_resolved == 520                # 520 + 3 ≤ 552 inside depth, 550 + 3 is not
    parts = {p.role: p for p in spec.parts()}
    inside = 600 - 2 * 18
    side, front, bottom = parts["drawer_1_side_l"], parts["drawer_1_front"], parts["drawer_1_bottom"]
    assert front.size[0] == pytest.approx(inside - 42)               # inside drawer width = inside − 42
    assert side.size[1] == pytest.approx(510)                         # drawer length = NL − 10
    assert bottom.position[2] - side.position[2] == pytest.approx(13)  # bottom recessed for the runner
    assert bottom.size[0] == pytest.approx(front.size[0])
    plan = drilling_plan(spec)
    rear = [h for h in plan.holes if h.purpose == "slide_rear"]
    assert len(rear) == 6 and {(h.diameter, h.depth, h.face) for h in rear} == {(6, 10, "Y+")}
    left = next(h for h in rear if h.role == "drawer_1_side_l")
    assert (left.origin[0], left.origin[2]) == (7, 11)
    # The carcass screws where the catalogue puts them (NL 520), 9.5 mm above the drawer bottom's underside
    # (22.5 above the box's underside with the 13 mm recess), Ø2.7 × 8 pilots.
    screws = [h for h in plan.holes if h.purpose == "slide_carcass" and h.role == "left"]
    first = parts["drawer_1_side_l"]
    assert sorted({h.origin[1] for h in screws}) == [19, 37, 69, 243, 261, 284]
    assert min(h.origin[2] for h in screws) == pytest.approx(first.position[2] + 22.5)
    assert {(h.diameter, h.depth) for h in screws} == {(2.7, 8)}
    assert not [h for h in plan.holes if h.purpose == "slide_drawer"]
    notes = " ".join(drilling_notes(spec))
    assert "2.7" in notes or "2,7" in notes                         # the pilot, as the catalogue gives it
    items = {i.key: i for i in hardware(spec)}
    assert items["blum:560H5200B"].quantity == 3


def test_side_mounted_runner_keeps_the_ball_bearing_box_with_its_own_play():
    spec = Cabinet(**DRAWERS, runner_system="samet_so_class_46_soft")
    parts = {p.role: p for p in spec.parts()}
    assert parts["drawer_1_bottom"].size[0] == pytest.approx(600 - 36 - 26)   # drawer = inside − 26
    assert spec.drawer_slide_length_resolved == 500 and parts["drawer_1_side_l"].size[1] == 500
    holes = [h for h in drilling_plan(spec).holes if h.purpose == "slide_carcass" and h.role == "left"]
    assert [h.origin[1] for h in holes][:3] == [37, 165, 261]       # the catalogue's table (NL 500)
    assert any(i.key == "samet:11662156000" for i in hardware(spec))


def test_runner_limits_are_refused_with_the_reason():
    with pytest.raises(ValueError):
        Cabinet(**{**DRAWERS, "depth": 400}, drawer_slide_length=450, runner_system="samet_smartfull_soft_lockfix")
    with pytest.raises(ValueError):       # 480 mm is not a SmartFull length
        Cabinet(**DRAWERS, drawer_slide_length=480, runner_system="samet_smartfull_soft_lockfix")
    with pytest.raises(ValueError):       # TANDEM takes drawer sides up to 16 mm
        Cabinet(**DRAWERS, drawer_box_thickness=19, runner_system="blum_tandem_plus_blumotion_560h")
    with pytest.raises(ValueError):
        Cabinet(**{**DRAWERS, "depth": 200}, runner_system="hettich_actro_5d_l")


# --- the catalog: own systems, import, export --------------------------------------------------------------
def test_catalog_keeps_only_own_systems_locally(tmp_path):
    catalog = load_catalog(DEFAULTS)
    assert "hinge_systems" not in catalog.to_json()
    own = replace(catalog.system("hinge", "samet_master_110_48"), key="atolye_own_hinge_1", brand="Atölye",
                  series="Kendi menteşem")
    catalog = catalog.with_system(own)
    local = tmp_path / "materials.local.json"
    from mobilya.services.materials import save_catalog
    save_catalog(catalog, local)
    data = json.loads(local.read_text(encoding="utf-8"))
    assert [s["key"] for s in data["hinge_systems"]] == ["atolye_own_hinge_1"]
    again = load_catalog(DEFAULTS, local)
    assert again.system("hinge", "atolye_own_hinge_1") == own
    assert again.system("hinge", "blum_clip_top_blumotion_110_inserta") is not None
    assert again.without_system("hinge", "atolye_own_hinge_1").system("hinge", "atolye_own_hinge_1") is None


def test_import_never_replaces_silently(tmp_path):
    catalog = load_catalog(DEFAULTS)
    blum = catalog.system("hinge", "blum_clip_top_blumotion_110_screw")
    changed = replace(blum, cup_depth=12.0)
    mine = replace(blum, key="ahmet_own_hinge_1", brand="Ahmet")
    lib = suppliers.Library("Ahmet Hırdavat", (changed, mine))
    result = library.import_library(catalog, lib)
    assert result.added == ("ahmet_own_hinge_1",) and result.conflicts == (blum.key,)
    assert result.catalog.system("hinge", blum.key) == blum
    result = library.import_library(catalog, lib, replace_existing=True)
    assert result.replaced == (blum.key,) and result.catalog.system("hinge", blum.key).cup_depth == 12
    target = library.write_library(library.library_of(result.catalog), tmp_path / "ahmet")
    assert target.suffix == ".json"
    read = library.read_file(target)
    assert {s.key for s in read.hinges} == {blum.key, "ahmet_own_hinge_1"}
    with pytest.raises(FurnitureError):
        library.write_library(read, target)                        # an existing file is never overwritten


def test_broken_library_files_are_refused(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(FurnitureError):
        library.read_file(bad)
    bad.write_text(json.dumps({"format": suppliers.LIBRARY_FORMAT, "version": 1, "name": "X",
                               "hinges": [{"key": "x_y", "brand": "X", "series": "Y", "colour": "red"}]}),
                   encoding="utf-8")
    with pytest.raises(FurnitureError):
        library.read_file(bad)
    with pytest.raises(FurnitureError):
        library.library_of(load_catalog(DEFAULTS))                # nothing of your own to export


def test_choose_changes_only_the_systems():
    catalog = load_catalog(DEFAULTS)
    spec = Cabinet(**BASE)
    chosen = library.choose(spec, catalog, hinge="grass_tiomos_110_screw")
    assert replace(chosen, hinge_system=None) == spec
    assert library.choose(chosen, catalog, hinge="").hinge_system is None
    with pytest.raises(FurnitureError):
        library.choose(spec, catalog, runner="nobody_runner")
    with pytest.raises(FurnitureError):            # 95° is not a Tiomos angle: refused, not silently changed
        library.choose(replace(spec, hinge_angle=95), catalog, hinge="grass_tiomos_110_screw")


def test_rows_list_every_system_with_its_sources():
    rows = library.rows(load_catalog(DEFAULTS))
    assert {row["brand"] for row in rows} == {"Blum", "Hettich", "Grass", "Samet"}
    assert all(row["sources"] for row in rows)
    assert {row["kind"] for row in library.rows(load_catalog(DEFAULTS), "runner")} == {"runner"}


# --- material libraries ---------------------------------------------------------------------------------------
def test_material_libraries_ship_real_sizes_and_never_prices():
    libraries = {lib.code: lib for lib in material_libraries()}
    assert set(libraries) == {"tr", "eu", "na"}
    for lib in libraries.values():
        assert lib.sources and all(s.url.startswith("https://") for s in lib.sources)
        assert all(sheet.price == 0 and sheet.brand is not None and sheet.source for sheet in lib.sheets)
    sizes = {(s.length, s.width) for s in libraries["tr"].sheets}
    assert {(2800, 2100), (3660, 1830), (2800, 1220)} <= sizes
    assert {(2800, 2070)} <= {(s.length, s.width) for s in libraries["eu"].sheets}


def test_choosing_a_library_adds_its_sheets_and_keeps_the_old_names(tmp_path):
    plain = load_catalog(DEFAULTS)
    turkey = load_catalog(DEFAULTS, libraries=("tr",))
    assert set(plain.material_names()) <= set(turkey.material_names())
    assert turkey.sheet_for("Laminat Tezgah", 38).known and turkey.sheet_for("Suntalam", 18).known
    glossmax = turkey.sheet_for("Kastamonu Glossmax", 18)
    assert (glossmax.length, glossmax.width, glossmax.brand, glossmax.price) == (2800, 2100, "Kastamonu Entegre", 0)
    assert "0.8" in turkey.band_prices
    # The user's price for a library sheet is kept locally and wins.
    local = tmp_path / "materials.local.json"
    from mobilya.services.materials import save_catalog
    save_catalog(turkey.with_sheet(replace(glossmax, price=1500.0)), local)
    assert load_catalog(DEFAULTS, local, ("tr",)).sheet_for("Kastamonu Glossmax", 18).price == 1500
    assert with_libraries(plain, ("nowhere",)) is plain


def test_the_default_catalog_writes_its_local_file_as_before():
    data = Catalog().to_json()
    assert set(data) == {"currency", "kerf", "trim", "sheets", "band_prices", "hardware_prices", "labour"}


# --- the command layer --------------------------------------------------------------------------------------
@pytest.fixture
def api_session(tmp_path):
    from mobilya import api
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Mutfak", "code": "F1"})
    session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1"})
    session.execute("cabinet_create", {"preset": "kitchen_drawer_base", "label": "Çekmeceli"})
    cad.transactions.clear()
    return session, cad


def test_hardware_list_and_describe_through_the_commands(api_session):
    session, _ = api_session
    listed = session.execute("hardware_list", {"kind": "runner", "brand": "hettich"})
    assert {row["key"] for row in listed["systems"]} == {"hettich_actro_5d_l", "hettich_quadro_v6_you_m"}
    described = session.execute("hardware_describe", {"key": "hettich_actro_5d_l"})
    assert described["system"]["play"] == 42 and described["sources"]
    assert session.run("hardware_describe", {"key": "nobody_hinge"})["code"] == "not_found"


def test_choosing_hardware_for_the_whole_project_is_one_undo_step(api_session):
    session, cad = api_session
    preview = session.execute("hardware_choose", {"all": True, "hinge": "blum_clip_top_blumotion_110_inserta",
                                                  "runner": "blum_tandem_plus_blumotion_560h"}, dry_run=True)
    assert len(preview["changed"]) == 2 and cad.transactions == []
    result = session.execute("hardware_choose", {"all": True, "hinge": "blum_clip_top_blumotion_110_inserta",
                                                 "runner": "blum_tandem_plus_blumotion_560h"})
    assert cad.transactions == ["Change hardware"] and len(result["changed"]) == 2
    base, drawers = (Cabinet(**m["parameters"]) for m in session.cabinets())
    assert base.hinge_system.key == "blum_clip_top_blumotion_110_inserta" and base.runner_system is None
    assert drawers.runner_system.key == "blum_tandem_plus_blumotion_560h"
    again = session.execute("hardware_choose", {"all": True, "hinge": "blum_clip_top_blumotion_110_inserta"})
    assert again["changed"] == [] and cad.transactions == ["Change hardware"]       # nothing new: no Undo step
    session.execute("hardware_choose", {"name": session.cabinets()[0]["name"], "hinge": ""})
    assert Cabinet(**session.cabinets()[0]["parameters"]).hinge_system is None


def test_a_choice_that_does_not_fit_is_refused_for_all(api_session):
    session, cad = api_session
    answer = session.run("hardware_choose", {"all": True, "runner": "samet_smartfull_soft_lockfix",
                                             "hinge": "nobody_hinge"})
    assert not answer["ok"] and cad.transactions == []
    assert not session.run("hardware_choose", {"all": True})["ok"]                 # nothing chosen


def test_import_and_export_library_files(api_session, tmp_path):
    session, _ = api_session
    from tests.test_api import library_file
    path = library_file(tmp_path)
    dry = session.execute("hardware_import", {"path": str(path)}, dry_run=True)
    assert dry["added"] == ["usta_own_hinge_1"] and not dry["saved"]
    assert not session.settings.catalog_overrides.exists()
    done = session.execute("hardware_import", {"path": str(path)})
    assert done["saved"] and session.settings.catalog_overrides.exists()
    assert session.execute("hardware_import", {"path": str(path)})["unchanged"] == ["usta_own_hinge_1"]
    exported = session.execute("hardware_export", {"path": str(tmp_path / "out" / "mine")})
    assert exported["systems"] == ["usta_own_hinge_1"] and exported["path"].endswith(".json")
    assert session.run("hardware_export", {"path": exported["path"]})["code"] == "exists"


def test_material_libraries_through_the_command(api_session):
    session, _ = api_session
    result = session.execute("material_libraries", {"code": "eu"})
    assert {lib["code"] for lib in result["libraries"]} == {"tr", "eu", "na"} and result["chosen"] == []
    assert any(sheet["length"] == 2800 and sheet["width"] == 2070 for sheet in result["sheets"])
    assert session.run("material_libraries", {"code": "xx"})["code"] == "not_found"
