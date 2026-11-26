"""November 2026: every drawer of the block its own front height (drawer_heights) and its own depth (depth)."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.services import overrides as ov
from mobilya.services import part_editor as pe

WHOLE = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=0, shelf_count=0, drawer_count=3)
FIXED = Cabinet(width=600, height=720, depth=560, plinth_height=100, door_count=1, shelf_count=1, drawer_count=2,
                drawer_height=150)


def _faces(cabinet):
    return [(round(p.size[2], 1), round(p.position[2], 1)) for p in cabinet.parts() if p.role.endswith("_face")]


def test_a_whole_front_of_drawers_shares_what_the_given_ones_leave():
    graded = replace(WHOLE, drawer_heights=(140, 0, 0))
    assert graded.drawer_pitches() == [140, 240, 240]
    assert _faces(graded) == [(137.0, 101.5), (237.0, 241.5), (237.0, 481.5)]
    assert replace(WHOLE, drawer_heights=(0, 0, 0)).drawer_heights == ()          # all shares: all equal
    exact = replace(WHOLE, drawer_heights=(130, 200, 290))
    assert exact.drawer_pitches() == [130, 200, 290]
    with pytest.raises(ValueError, match="toplamı 740"):
        replace(WHOLE, drawer_heights=(140, 300, 300))
    with pytest.raises(ValueError, match="birer yükseklik"):
        replace(WHOLE, drawer_heights=(140, 0))
    with pytest.raises(ValueError, match="en az 80"):
        replace(WHOLE, drawer_heights=(40, 0, 0))
    assert replace(WHOLE, drawer_heights=(140, 0, 0), drawer_count=0).drawer_heights == ()


def test_a_fixed_block_keeps_the_shelf_zone_above_and_works_on_top_too():
    graded = replace(FIXED, drawer_heights=(200, 0))                 # 0 = the drawer height (150)
    assert graded.drawer_pitches() == [200, 150]
    divider = next(p for p in graded.parts() if p.role == "divider")
    assert divider.position[2] == pytest.approx(100 + 350 - 9)      # above the block, 350 mm high
    on_top = replace(graded, drawer_position="top")
    assert _faces(on_top)[0][1] == pytest.approx(720 - 350 + 1.5)
    assert replace(FIXED, drawer_heights=(150, 150)).drawer_heights == ()


def test_one_drawer_higher_on_this_part_the_next_one_takes_the_difference():
    setting = pe.front_height_setting(WHOLE, "drawer_1_face")
    assert setting.value == pytest.approx(206.7) and setting.minimum == 80
    assert pe.front_height_spec(WHOLE, "drawer_1_face", 150).drawer_heights == (150, 0, 206.7)
    top = pe.front_height_spec(WHOLE, "drawer_3_face", 250)          # the top one: the one below takes it
    assert [round(p) for p in top.drawer_pitches()] == [207, 163, 250]
    fixed = pe.front_height_spec(FIXED, "drawer_1_face", 180)
    assert fixed.drawer_pitches() == [180, 120] and fixed.drawer_height == 150
    with pytest.raises(ValueError, match="en az 80"):
        pe.front_height_spec(WHOLE, "drawer_1_face", 380)
    assert pe.front_height_setting(WHOLE, "left") is None


def test_one_drawer_of_the_block_has_its_own_depth():
    assert WHOLE.drawer_depths() == [250, 300, 350, 400, 450, 500]
    deep = ov.change(WHOLE, [("drawer_2_face", "depth", 400)])
    sides = {p.role: p.size[1] for p in deep.parts() if p.role.endswith("_side_l")}
    assert sides == {"drawer_1_side_l": 500, "drawer_2_side_l": 400, "drawer_3_side_l": 500}
    assert deep.drawer_slides() == {500: 2, 400: 1}
    holes = [h for h in drilling_plan(deep).holes if h.role == "drawer_2_side_l"]
    assert holes and max(h.origin[1] for h in holes) < 400            # the slide holes follow its own length
    assert ov.change(deep, [("drawer_2_face", "depth", 500)]).overrides == ()     # the rule's: no exception
    with pytest.raises(ValueError, match="250, 300"):
        ov.change(WHOLE, [("drawer_2_face", "depth", 550)])
