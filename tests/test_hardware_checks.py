import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.checks import check
from mobilya.domain.hardware import drilling_notes, hardware, hinge_count, hinge_positions


@pytest.mark.parametrize("height, count", [(500, 2), (900, 2), (901, 3), (1600, 3), (2000, 4), (2200, 5)])
def test_hinge_count_by_door_height(height, count):
    assert hinge_count(height) == count


def test_hinge_positions_are_symmetric():
    assert hinge_positions(717) == [100, 617]
    assert hinge_positions(1200) == [100, 600, 1100]


def items(cabinet):
    return {item.name: item.quantity for item in hardware(cabinet)}


def test_hardware_for_wardrobe_doors_and_shelves():
    cabinet = Cabinet(width=800, height=2200, depth=600, plinth_height=80, door_count=2, shelf_count=1)
    found = items(cabinet)
    assert found["Menteşe Ø35 kap, Tam bindirme, düz kol, 110° (montaj tabanı dahil)"] == 2 * 5
    assert found["Kulp, delik aralığı 128 mm"] == 2
    assert found["Raf pimi Ø5"] == 4
    # Bottom and top: 2 per joint × 4 joints; the 80 mm plinth: 1 per joint × 2.
    assert found["Minifix 15 (eksantrik + cıvata)"] == 10


def test_hardware_for_drawers_uses_resolved_slide():
    cabinet = Cabinet(width=450, height=500, depth=400, shelf_count=0, drawer_count=3)
    found = items(cabinet)
    assert found["Bilyalı teleskopik ray 350 mm"] == 3
    assert found["Kulp, delik aralığı 128 mm"] == 3
    assert "Raf pimi Ø5" not in found
    assert any("350" in note for note in drilling_notes(cabinet))


def test_drilling_notes_name_hinge_side():
    notes = drilling_notes(Cabinet(door_count=1, hinge_side="right"))
    assert any("sağ kenarda" in note for note in notes)


def codes(cabinet):
    return {warning.code for warning in check(cabinet)}


def test_design_checks():
    assert codes(Cabinet()) == set()
    assert "shelf_span" in codes(Cabinet(width=1200, shelf_count=2))
    assert "door_width" in codes(Cabinet(width=800, door_count=1))
    assert "shelf_gap" in codes(Cabinet(height=400, shelf_count=3))
    assert "sheet_size" in codes(Cabinet(height=2900, shelf_count=4))
    assert "tipping" in codes(Cabinet(height=2000, depth=300, shelf_count=4))
    assert "plinth" in codes(Cabinet(plinth_height=30))
