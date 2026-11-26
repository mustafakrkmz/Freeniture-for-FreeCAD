import json

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.hardware import HardwareItem
from mobilya.errors import FurnitureError
from mobilya.services.costing import estimate, merge_hardware
from mobilya.services.cutlist import from_model
from mobilya.services.materials import Catalog, SheetMaterial, load_catalog, save_catalog
from mobilya.services.nesting import nest
from mobilya.services.project import analyze, next_position
from tests.helpers import ROOT_CATALOG, fake_model, model_at

def test_shipped_catalog_loads_and_local_prices_override(tmp_path):
    defaults = ROOT_CATALOG
    base = load_catalog(defaults)
    assert base.sheet_for("Suntalam", 18).known
    assert base.sheet_for("suntalam ", 18.0).known
    local = tmp_path / "materials.local.json"
    priced = base.with_sheet(SheetMaterial("Suntalam", 18, 2800, 2100, 2450.5))
    priced.hardware_prices["knob"] = 35
    save_catalog(priced, local)
    merged = load_catalog(defaults, local)
    assert merged.sheet_for("Suntalam", 18).price == 2450.5
    assert merged.hardware_prices["knob"] == 35
    assert not merged.sheet_for("Ceviz", 18).known


@pytest.mark.parametrize("data", [
    {"sheets": [{"material": "X", "thickness": -1}]},
    {"sheets": [{"material": "X", "thickness": 18, "price": -5}]},
    {"kerf": 20},
    {"hardware_prices": {"a": -1}},
])
def test_invalid_catalog_rejected(tmp_path, data):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(FurnitureError):
        load_catalog(path)


def test_cost_estimate_prices_sheets_bands_and_hardware():
    catalog = Catalog(sheets=[SheetMaterial("Suntalam", 18, price=2000), SheetMaterial("MDF", 8, price=800)],
                      band_prices={"0.8": 5}, hardware_prices={"knob": 40})
    model = fake_model(Cabinet(door_count=2))
    rows = from_model(model)
    result = estimate(rows, nest(rows, catalog), [HardwareItem("knob", "Kapak topuzu", 2), HardwareItem("hinge_35_full_overlay", "Menteşe", 4)], catalog)
    by_key = {line.key: line for line in result.lines}
    assert by_key[("sheet", "Suntalam", 18)].total == 2000
    assert by_key[("sheet", "MDF", 8)].total == 800
    assert by_key[("hardware", "knob")].total == 80
    assert not by_key[("hardware", "hinge_35_full_overlay")].priced
    assert ("band", 2.0) in by_key and not by_key[("band", 2.0)].priced
    assert result.total == pytest.approx(2800 + 80 + by_key[("band", 0.8)].total)


def test_merge_hardware_sums_same_items():
    merged = merge_hardware([HardwareItem("a", "A", 2, "adet"), HardwareItem("a", "A", 3, "adet"),
                             HardwareItem("b", "B", 1, "takım")])
    assert {(i.key, i.name, i.quantity, i.unit) for i in merged} == {("a", "A", 5, "adet"), ("b", "B", 1, "takım")}


def test_project_analysis_spans_all_cabinets():
    models = [model_at(Cabinet(door_count=1, width=600), 0, label="Alt 1"),
              model_at(Cabinet(width=450, height=500, depth=400, shelf_count=0, drawer_count=3), 600, label="Komodin")]
    analysis = analyze(models, load_catalog(ROOT_CATALOG))
    assert analysis.part_count == sum(len(m["parts"]) for m in models)
    assert {r.cabinet for r in analysis.rows} == {"Alt 1", "Komodin"}
    names = {h.name for h in analysis.hardware}
    assert "Bilyalı teleskopik ray 350 mm" in names and "Kulp, delik aralığı 128 mm" in names
    assert any(note.startswith("Komodin:") for note in analysis.drilling)
    assert analysis.nesting.layouts


def test_next_position_runs_base_and_wall_cabinets_separately():
    base = Cabinet(width=600, height=820)
    wall = Cabinet(width=600, height=720, depth=320)
    models = [model_at(base, 0), model_at(base, 600)]
    assert next_position(models, base)["x"] == 1200
    # Wall cabinets hang above the base run and start their own run at 0.
    assert next_position(models, wall, 1450)["x"] == 0
    models.append(model_at(wall, 0, 1450))
    # November 2026: its back on the base cabinets' back (560 deep): 560 - 320
    assert next_position(models, wall, 1450) == {"x": 600, "y": 240.0, "z": 1450.0, "rotation": 0.0}
