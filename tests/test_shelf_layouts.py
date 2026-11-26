"""November 2026: shelf layouts, the gaps between the shelves of each bay from the bottom (equal, measured, split)."""
import pytest

from mobilya.domain import shelf_layout
from mobilya.domain.cabinet import Cabinet, from_native

TALL = dict(width=800, height=2000, depth=500, plinth_height=0, panel_thickness=18, door_count=0)


def _shelves(cabinet, bay=0):
    return [round(p.position[2], 3) for p in cabinet.parts() if p.group == "shelf" and p.bay == bay]


def test_a_layout_is_written_one_way_and_gets_an_equal_share_at_the_top():
    assert shelf_layout.normalise(" 300  =  600/2 ") == "300 = 600/2"
    assert shelf_layout.normalise("300 400") == "300 400 ="
    assert shelf_layout.normalise("=/3") == "=/3"
    assert shelf_layout.shelf_count("300 = 600/3") == 4
    assert shelf_layout.equal(2) == "= = ="
    assert shelf_layout.split("300 = =", 1, 3) == "300 =/3 ="
    for wrong in ("", "abc", "300/0", "0", "-5 ="):
        with pytest.raises(ValueError):
            shelf_layout.normalise(wrong)


def test_measured_gaps_keep_their_size_and_the_equal_ones_share_the_rest():
    cabinet = Cabinet(**TALL, shelf_layouts="300 = = 400")
    room = 2000 - 2 * 18
    share = (room - 3 * 18 - 700) / 2
    assert cabinet.bay_gap_sizes(0) == pytest.approx([300, share, share, 400])
    assert _shelves(cabinet) == pytest.approx([18 + 300, 18 + 318 + share, 18 + 336 + 2 * share])
    assert [g[5] - g[4] for g in cabinet.gaps()] == pytest.approx([300, share, share, 400])


def test_a_gap_split_equally_and_equal_spacing_as_before():
    split = Cabinet(**TALL, shelf_layouts="= 900/3")
    sizes = split.bay_gap_sizes(0)
    assert sizes[1:] == pytest.approx([(900 - 36) / 3] * 3)
    assert sum(sizes) + 3 * 18 == pytest.approx(2000 - 36)
    equal = Cabinet(**TALL, shelf_count=3)
    assert _shelves(Cabinet(**TALL, shelf_layouts="= = = =")) == pytest.approx(_shelves(equal))


def test_every_bay_has_its_layout_and_it_round_trips():
    cabinet = Cabinet(**{**TALL, "width": 1200}, partition_count=1, shelf_layouts=["300 400", "=/2 600"])
    assert cabinet.shelf_layouts == ("300 400 =", "=/2 600")
    assert [cabinet.bay_shelf_count(b) for b in (0, 1)] == [2, 2]
    assert len(_shelves(cabinet, 0)) == 2 and len(_shelves(cabinet, 1)) == 2
    assert from_native(cabinet.native_values()) == cabinet


def test_a_layout_that_does_not_fit_or_does_not_match_the_bays_is_refused():
    with pytest.raises(ValueError, match="1500 600 ="):
        Cabinet(**TALL, shelf_layouts="1500 600 =")
    with pytest.raises(ValueError, match="2"):
        Cabinet(**{**TALL, "width": 1200}, partition_count=1, shelf_layouts="= =")
    with pytest.raises(ValueError, ):
        Cabinet(**TALL, corner_type="blind", shelf_layouts="= =")


def test_drawers_between_the_shelves_and_moved_shelves_follow_the_layout():
    cabinet = Cabinet(**TALL, shelf_layouts="300 = =", gap_drawers=(1001,))
    assert cabinet.gaps()[0][4:] == pytest.approx((18, 318))
    assert any(p.group == "drawer" for p in cabinet.parts())
    moved = Cabinet(**TALL, shelf_layouts="300 = =", overrides=("shelf_01/height=500",))
    assert _shelves(moved)[0] == pytest.approx(500)
