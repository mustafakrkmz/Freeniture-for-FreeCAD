import csv

import pytest

from mobilya.domain.cabinet import Cabinet, SHELF_PLAY
from mobilya.errors import FurnitureError
from tests.helpers import fake_model
from mobilya.services.cutlist import FIELDS, CutlistRow, band_totals, export_csv, from_model, group_rows


def test_cutlist():
    model = {"parts": [{"valid": True, "solid_count": 1, "thickness_axis": "X",
                       "size_mm": [18, 552, 720], "label": "Cabinet_Left", "material": "Suntalam"}]}
    assert from_model(model) == [CutlistRow("Cabinet_Left", 1, 720, 552, 18, "Suntalam")]
    # Cutting thickness remains the declared axis even when another edge is shorter.
    model["parts"][0]["size_mm"] = [18, 14, 720]
    assert from_model(model)[0].thickness == 18


def test_model_rows_carry_turkish_names_banding_and_grain():
    rows = {r.role: r for r in from_model(fake_model(Cabinet(door_count=2, top_mount="inside")))}
    left = rows["left"]
    assert (left.part_name, left.cabinet, left.length, left.width) == ("Sol Yan", "Dolap 1", 720, 552)
    # The front edge and, beside a top between the sides, the top edge: 0.8 mm off each cut size.
    assert (left.band_length, left.band_width, left.grain) == (1, 1, "length")
    assert (left.cut_length, left.cut_width) == (719.2, 551.2)
    door = rows["door_1"]
    assert (door.band_length, door.band_width, door.band_thickness) == (2, 2, 2.0)
    assert (door.cut_length, door.cut_width) == (717 - 4, 397 - 4)


def test_grouping_merges_identical_parts():
    rows = from_model(fake_model(Cabinet(top_mount="inside")))
    grouped = group_rows(rows)
    sides = next(r for r in grouped if r.length == 720 and r.thickness == 18)
    assert sides.quantity == 2 and sides.part_name == "Sol Yan, Sağ Yan"
    # The drilled bottom and top merge; the shelves on pins are sawn SHELF_PLAY short of each side (quality round).
    horizontal = sorted((r for r in grouped if r.length in (764, 764 - 2 * SHELF_PLAY)), key=lambda r: r.holes)
    assert [(r.quantity, r.holes, r.length) for r in horizontal] == [(2, 0, 764 - 2 * SHELF_PLAY), (2, 12, 764)]
    assert horizontal[1].part_name == "Alt Tabla, Üst Tabla"
    assert sum(r.quantity for r in grouped) == len(rows) == 7


def test_band_totals_in_metres():
    rows = from_model(fake_model(Cabinet(shelf_count=0, top_mount="inside")))
    totals = band_totals(rows)
    # Two sides (720) + bottom and top (764) front edges, and the top edges of the sides (552) beside the top.
    assert totals == {0.8: pytest.approx((2 * 720 + 2 * 764 + 2 * 552) / 1000)}


def test_csv_turkish_and_quoted_material_roundtrip(tmp_path):
    path = tmp_path / "cutlist.csv"
    row = CutlistRow("Üst panel", 1, 764.25, 552, 18, "Beyaz; özel", "Dolap 1", 1, 0, "length", 0.8)
    export_csv([row], path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=";")
        assert tuple(reader.fieldnames) == FIELDS
        parsed = list(reader)[0]
    assert parsed["part_name"] == "Üst panel"
    assert parsed["material"] == "Beyaz; özel"
    assert float(parsed["length"]) == 764.25
    assert (parsed["band_length"], parsed["grain"], parsed["cut_width"]) == ("1", "boy", "551.2")
    before = path.read_bytes()
    with pytest.raises(FurnitureError, match="zaten var"):
        export_csv([row], path)
    assert path.read_bytes() == before


def test_cutlist_rejects_invalid_geometry():
    with pytest.raises(FurnitureError):
        from_model({"parts": [{"valid": False, "solid_count": 0}]})
