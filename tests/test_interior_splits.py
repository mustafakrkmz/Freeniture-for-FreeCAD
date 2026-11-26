"""November 2026: the gaps between the shelves split further in the cabinet (Cabinet.splits, Cabinet.fixed_shelves;
interior layout stage 1): the intermediate uprights and shelves, the fixed-shelf rule and its lock."""
import pytest

from mobilya.domain.cabinet import Cabinet, from_native
from mobilya.domain.production import part_code

BOX = dict(width=900, height=720, depth=560, plinth_height=0, shelf_count=2)
FIXED = dict(BOX, fixed_shelves=("shelf_01", "shelf_02"))


def _parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def test_an_upright_between_two_fixed_shelves_and_a_shelf_beside_it():
    cabinet = Cabinet(**FIXED, splits=("B1G2 x = 300", "B1G2.1 z = ="))
    parts = _parts(cabinet)
    low, high = parts["shelf_01"], parts["shelf_02"]
    upright = parts["upright_b1g2_1"]
    # 864 mm clear: the right space keeps 300 mm, the upright stands on shelf 1 up to shelf 2.
    assert upright.position[0] == pytest.approx(900 - 18 - 300 - 18)
    assert upright.position[2] == pytest.approx(low.position[2] + 18)
    assert upright.size[2] == pytest.approx(high.position[2] - low.position[2] - 18)
    assert upright.size[1] == pytest.approx(low.size[1]) and upright.thickness_axis == "X"
    shelf = parts["ishelf_b1g2_1_1"]                       # on pins (the cabinet's support): its play at both ends
    assert shelf.position[0] == pytest.approx(18 + 1) and shelf.size[0] == pytest.approx(upright.position[0] - 18 - 2)
    middle = low.position[2] + 18 + (upright.size[2] - 18) / 2
    assert shelf.position[2] == pytest.approx(middle)
    assert "Intermediate upright 1" in upright.display_name or "Ara dikme 1" in upright.display_name
    assert cabinet.shelf_kind("shelf_01") == "fixed" and cabinet.shelf_kind("ishelf_b1g2_1_1") == "pins"


def test_an_upright_needs_fixed_shelves_and_a_shelf_made_fixed_stays_fixed():
    with pytest.raises(ValueError, match="(Shelf|Raf) 1"):
        Cabinet(**BOX, splits=("B1G2 x = =",))               # shelf 1 and 2 are on pins
    Cabinet(**BOX, splits=("B1G1 x = =",), fixed_shelves=("shelf_01",))     # on the bottom, under shelf 1
    with pytest.raises(ValueError):
        Cabinet(**FIXED, overrides=("shelf_01/support=pins",))
    kept = Cabinet(**FIXED)                                   # the upright gone: the shelves stay fixed
    assert kept.shelf_fixed("shelf_01") and kept.shelf_fixed("shelf_02")
    assert Cabinet(**FIXED, shelf_support="rafix").shelf_kind("shelf_02") == "fixed"
    # An upright on an intermediate shelf needs that one fixed too.
    nested = ("B1G2 x = =", "B1G2.1 z = =", "B1G2.1.2 x = =")
    with pytest.raises(ValueError):
        Cabinet(**FIXED, splits=nested)
    Cabinet(**dict(FIXED, fixed_shelves=("shelf_01", "shelf_02", "ishelf_b1g2_1_1")), splits=nested)
    with pytest.raises(ValueError):
        Cabinet(**BOX, fixed_shelves=("left",))               # only shelves are kept fixed


def test_what_does_not_fit_or_is_not_there_is_refused():
    with pytest.raises(ValueError):
        Cabinet(**FIXED, splits=("B1G2 x = 800",))            # the other space would be less than 100 mm
    with pytest.raises(ValueError):
        Cabinet(**FIXED, splits=("B1G4 x = =",))              # two shelves: three gaps
    with pytest.raises(ValueError):
        Cabinet(**FIXED, splits=("B1G2 x = =",), gap_drawers=(1002,))     # a drawer in a split gap: not yet
    with pytest.raises(ValueError):
        Cabinet(**FIXED, corner_type="blind", splits=("B1G2 x = =",))


def test_bays_partitions_and_a_shelf_moved_by_an_exception():
    cabinet = Cabinet(**dict(FIXED, width=1200, partition_count=1, fixed_shelves=("shelf_b2_01",)),
                      splits=("B2G1 x = =",))
    parts = _parts(cabinet)
    upright = parts["upright_b2g1_1"]
    left = parts["partition_1"].position[0] + 18
    assert left < upright.position[0] < 1200 - 18 and upright.bay == 1
    assert "(bay 2, gap 1)" in upright.display_name or "(bölme 2, aralık 1)" in upright.display_name
    moved = Cabinet(**FIXED, splits=("B1G2 x = =",), overrides=("shelf_01/height=200",))
    assert _parts(moved)["upright_b1g2_1"].position[2] == pytest.approx(200 + 18)    # it follows the shelf


def test_it_round_trips_and_has_part_numbers():
    cabinet = Cabinet(**FIXED, splits=("B1G2 x = 300", "B1G2.1 z = ="))
    assert from_native(cabinet.native_values()) == cabinet
    assert part_code("upright_b1g2_1") == "2U1G2N1" and part_code("ishelf_b1g2_1_2") == "1H1G2S1N2"
    codes = [part_code(p.role) for p in cabinet.parts()]
    assert len(codes) == len(set(codes))


def test_the_outputs_take_the_new_boards():
    from mobilya.domain.drilling import drilling_plan
    from mobilya.services.cutlist import from_model
    from tests.helpers import model_at
    cabinet = Cabinet(**FIXED, splits=("B1G2 x = 300", "B1G2.1 z = ="))
    rows = from_model(model_at(cabinet), "M1-D1")
    names = " ".join(r.part_name for r in rows)
    assert ("Intermediate upright" in names or "Ara dikme" in names) and ("Intermediate shelf" in names or
                                                                        "Ara raf" in names)
    drilling_plan(cabinet)                                    # it plans (the boards' own holes come in stage 2)
