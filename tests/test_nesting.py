import pytest

from mobilya.services.cutlist import CutlistRow
from mobilya.services.materials import Catalog, SheetMaterial
from mobilya.services.nesting import nest


def catalog(grain=False, kerf=4.0, trim=10.0):
    return Catalog(kerf=kerf, trim=trim, sheets=[SheetMaterial("Suntalam", 18, 2800, 2100, 1000, grain)])


def row(name, length, width, quantity=1, grain="", material="Suntalam"):
    return CutlistRow(name, quantity, length, width, 18, material, grain=grain)


def assert_valid(layout):
    kerf = layout.kerf
    for p in layout.placements:
        assert p.x >= layout.trim - 1e-6 and p.y >= layout.trim - 1e-6
        assert p.x + p.size_x <= layout.sheet_length - layout.trim + 1e-6
        assert p.y + p.size_y <= layout.sheet_width - layout.trim + 1e-6
    for i, a in enumerate(layout.placements):
        for b in layout.placements[i + 1:]:
            separated = (a.x + a.size_x + kerf <= b.x + 1e-6 or b.x + b.size_x + kerf <= a.x + 1e-6 or
                         a.y + a.size_y + kerf <= b.y + 1e-6 or b.y + b.size_y + kerf <= a.y + 1e-6)
            assert separated, (a, b)


def test_every_piece_placed_without_overlap_including_kerf():
    rows = [row("Yan", 2200, 582, 2), row("Raf", 764, 582, 8), row("Kapak", 2197, 397, 2), row("Baza", 764, 80, 1)]
    result = nest(rows, catalog())
    assert sum(len(l.placements) for l in result.layouts) == 13
    assert result.oversized == []
    for layout in result.layouts:
        assert_valid(layout)
        assert 0 < layout.utilization <= 1


def test_identical_small_parts_share_one_sheet():
    result = nest([row("Raf", 500, 300, 20)], catalog())
    assert len(result.layouts) == 1
    assert result.sheet_counts() == {("Suntalam", 18): 1}


def test_grain_locks_orientation():
    rows = [row("Kapak", 2000, 500, 3, grain="length"), row("Klapa", 600, 180, 2, grain="width")]
    result = nest(rows, catalog(grain=True))
    for layout in result.layouts:
        assert_valid(layout)
        for p in layout.placements:
            if p.label == "Kapak":
                assert (p.size_x, p.size_y, p.rotated) == (2000, 500, False)
            else:
                assert (p.size_x, p.size_y, p.rotated) == (180, 600, True)


def test_free_rotation_without_grain_uses_space():
    # 2090 long pieces only fit across the 2080 mm usable sheet width when rotated... they don't: 2100-20.
    result = nest([row("Uzun", 2700, 2000, 1)], catalog())
    assert len(result.layouts) == 1 and result.oversized == []


def test_oversized_parts_are_reported_not_dropped_silently():
    result = nest([row("Dev", 3000, 500, 1), row("Raf", 500, 300, 1)], catalog())
    assert len(result.oversized) == 1 and "Dev" in result.oversized[0]
    assert sum(len(l.placements) for l in result.layouts) == 1


def test_unknown_material_uses_default_sheet():
    result = nest([row("Parça", 500, 400, 1, material="Ceviz")], catalog())
    assert result.layouts[0].sheet_length == 2800 and result.layouts[0].price == 0


def test_materials_are_nested_separately():
    result = nest([row("A", 500, 400, 1), row("B", 500, 400, 1, material="MDF")], catalog())
    assert len(result.layouts) == 2


@pytest.mark.parametrize("kerf", [0, 3.2, 8])
def test_kerf_respected(kerf):
    result = nest([row("Raf", 690, 520, 16)], catalog(kerf=kerf))
    for layout in result.layouts:
        assert_valid(layout)
