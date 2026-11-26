"""Parts and drilling plans are computed once per cabinet, but stay correct and independent."""
from dataclasses import replace

from mobilya import i18n
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan


def test_parts_are_reused_for_an_equal_cabinet():
    assert Cabinet(width=700).parts() is Cabinet(width=700).parts()
    assert Cabinet(width=700).parts() != Cabinet(width=710).parts()


def test_part_names_follow_the_language():
    try:
        turkish = {p.role: p.display_name for p in Cabinet().parts()}
        i18n.set_language("en")
        english = {p.role: p.display_name for p in Cabinet().parts()}
    finally:
        i18n.set_language("tr")
    assert turkish["left"] == "Sol Yan" and english["left"] == "Left side"


def test_each_caller_gets_its_own_drilling_lists():
    first = drilling_plan(Cabinet(door_count=2))
    count = len(first.holes)
    first.holes.clear()
    first.counts.clear()
    second = drilling_plan(Cabinet(door_count=2))
    assert len(second.holes) == count > 0 and sum(second.counts.values()) > 0


def test_a_changed_cabinet_gets_a_new_plan():
    base = Cabinet(shelf_count=2)
    assert len(drilling_plan(replace(base, shelf_count=3)).holes) > len(drilling_plan(base).holes)
