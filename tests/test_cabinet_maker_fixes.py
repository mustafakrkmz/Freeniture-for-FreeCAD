"""December 2026: what a cabinet maker would catch at once — the screws of the hinges' mounting plates, the hangers of
the wall units and the edge bander's pre-milling."""
from dataclasses import replace

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.hardware import hanging_note, hardware, wall_hangers
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services.materials import load_catalog
from mobilya.services.project import analyze
from tests.helpers import ROOT_CATALOG
from tests.kitchen_fakes import _model

BASE = dict(width=600, height=720, depth=560, door_count=2, shelf_count=1)


def _items(cabinet: Cabinet) -> dict:
    return {i.key: i.quantity for i in hardware(cabinet)}


def test_the_mounting_plates_get_euro_screws_for_their_5_mm_system_holes():
    items = _items(Cabinet(**BASE))
    hinges = items["hinge_35_full_overlay"]
    assert items["hinge_screw_3.5x16"] == hinges * 2               # the cups, in their Ø2.5 pilots
    assert items["euro_screw_6.3x13"] == hinges * 2                # the plates, in the Ø5 holes of the 37 line


def test_a_supplier_plate_with_pre_mounted_euro_screws_needs_none_and_blum_s_plate_needs_them():
    hettich = _items(Cabinet(**BASE, hinge_system="hettich_sensys_8645i_tb45_press"))
    assert "euro_screw_6.3x13" not in hettich and "hinge_screw_3.5x16" not in hettich
    blum = Cabinet(**BASE, hinge_system="blum_clip_top_blumotion_110_inserta")
    items = _items(blum)
    plates = sum(q for k, q in items.items() if k.startswith("blum:173H"))
    assert plates and items["euro_screw_6.3x13"] == plates * 2


def _analysis(spec: Cabinet, z: float):
    model = _model("Cabinet", spec, "Wall unit", {"z": z})
    return analyze([model], load_catalog(ROOT_CATALOG), None, "M1")


def test_a_wall_unit_gets_its_hangers_and_a_floor_unit_none():
    wall = PRESETS_BY_KEY["kitchen_wall"].cabinet()
    hung = {i.key: i.quantity for i in _analysis(wall, 1450).hardware}
    standing = {i.key for i in _analysis(wall, 0).hardware}
    assert hung["wall_hanger_surface"] == 2
    assert not {"wall_hanger", "wall_hanger_surface"} & standing


def test_a_nailed_on_back_is_named_before_the_unit_is_hung_and_a_grooved_back_takes_concealed_hangers():
    nailed = PRESETS_BY_KEY["kitchen_wall"].cabinet()
    assert nailed.back_type == "surface" and hanging_note(nailed)
    assert any(hanging_note(nailed) in n for n in _analysis(nailed, 1450).drilling)
    grooved = replace(nailed, back_type="groove")
    assert not hanging_note(grooved)
    assert wall_hangers(grooved).key == "wall_hanger"
    corner = PRESETS_BY_KEY["corner_wall"].cabinet()
    assert wall_hangers(corner).quantity == 4                      # an L corner: two in each arm


def test_the_edge_bander_s_pre_milling_is_left_on_every_banded_edge_and_off_by_default():
    from mobilya.services import cutlist
    from tests.helpers import fake_model
    rows = {r.role: r for r in cutlist.from_model(fake_model(Cabinet(door_count=2, top_mount="inside")))}
    door = rows["door_1"]
    assert cutlist.premill() == 0 and (door.cut_length, door.cut_width) == (717 - 4, 397 - 4)
    try:
        cutlist.set_premill(1.0)
        assert (door.cut_length, door.cut_width) == (717 - 2, 397 - 2)       # 2 mm band, 1 mm milled off
        left = rows["left"]
        assert (left.cut_length, left.cut_width) == (720 + 0.2, 552 + 0.2)  # a 0.8 mm band: cut larger
        cutlist.set_premill(9)
        assert cutlist.premill() == 3.0                                      # clamped to what a bander does
    finally:
        cutlist.set_premill(0)


def test_the_catalogue_keeps_the_pre_milling_and_loading_it_applies_it(tmp_path):
    import json
    from mobilya.services import cutlist
    from mobilya.services.materials import Catalog, load_catalog
    assert "premill" not in Catalog().to_json()                              # the file stays as before
    own = tmp_path / "materials.local.json"
    own.write_text(json.dumps({"premill": 0.5}), encoding="utf-8")
    try:
        assert load_catalog(ROOT_CATALOG, own).premill == 0.5 and cutlist.premill() == 0.5
    finally:
        cutlist.set_premill(0)


def test_the_shipped_labour_rates_are_called_examples_until_the_workshop_types_its_own():
    """December 2026: 600 an hour is Freeniture's example; a quote built on it says so."""
    from dataclasses import replace as copy
    from mobilya.services.labour import DEFAULT_RATES, LabourSettings
    shipped = LabourSettings()
    assert shipped.example_rates
    own = copy(shipped, rates={**DEFAULT_RATES, next(iter(DEFAULT_RATES)): 850.0})
    assert not own.example_rates


def test_a_problem_report_names_where_to_send_it():
    from mobilya.ui import support
    assert support.ISSUES.startswith("https://github.com/") and support.ISSUES.endswith("/issues")
