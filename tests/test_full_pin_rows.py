"""November 2026: some makers drill the sides the whole height on the 32 mm system, not only around the shelves; the
rails' heights moved from the outside dimensions to the back step."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import SIDE_SUPPORTS, drilling_plan
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)


def _heights(cabinet, role="left"):
    return sorted({round(h.origin[2], 3) for h in drilling_plan(cabinet).holes
                   if h.role == role and h.purpose in SIDE_SUPPORTS})


def test_full_rows_run_from_the_bottom_to_the_top_every_32_mm():
    around = _heights(Cabinet(height=720, shelf_count=2))
    full = _heights(Cabinet(height=720, shelf_count=2, shelf_pin_line="full"))
    assert len(full) > 3 * len(around) / 2
    gaps = [b - a for a, b in zip(full, full[1:])]
    assert min(gaps) >= 32 - 1e-6
    assert full[0] == pytest.approx(18 + 32)        # 32 mm above the 18 mm bottom (the side's own coordinates)
    later = _heights(Cabinet(height=720, shelf_count=2, shelf_pin_line="full", pin_line_bottom=100, pin_line_top=100))
    assert later[0] == pytest.approx(18 + 100) and later[-1] < full[-1]


def test_every_shelf_keeps_its_own_holes():
    cabinet = Cabinet(height=900, shelf_count=3, shelf_pin_line="full")
    own = {round(h.origin[2], 3) for h in drilling_plan(Cabinet(height=900, shelf_count=3, shelf_pin_steps=0)).holes
           if h.role == "left" and h.purpose == "shelf_pin"}
    assert own <= set(_heights(cabinet))
    assert not drilling_plan(cabinet).issues


def test_a_bay_without_shelves_is_drilled_too():
    cabinet = Cabinet(height=720, width=900, partition_count=1, bay_shelves=(2, 0), shelf_pin_line="full")
    assert len(_heights(cabinet, "right")) >= 15
    assert not _heights(Cabinet(height=720, width=900, partition_count=1, bay_shelves=(2, 0)), "right")


def test_wrong_values_are_refused():
    with pytest.raises(ValueError):
        Cabinet(shelf_pin_line="everywhere")
    with pytest.raises(ValueError):
        Cabinet(shelf_pin_line="full", pin_line_bottom=5)


def test_the_form_offers_it_with_the_shelves_and_the_rails_in_the_back_step(qt_app):
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm([])
    form.set_spec(Cabinet(shelf_count=2))
    assert form.row_visible("shelf_pin_steps") and not form.row_visible("pin_line_bottom")
    form.choices["shelf_pin_line"].setCurrentIndex(form.choices["shelf_pin_line"].findData("full"))
    assert form.row_visible("pin_line_bottom") and not form.row_visible("shelf_pin_steps")
    assert form.spec().shelf_pin_line == "full"
    back = form.step("back")
    for key in ("back_type", "back_rail_height", "front_rail_height", "headboard_height"):
        assert back.isAncestorOf(form._rows[key][1]), key
    assert not form.step("size").isAncestorOf(form._rows["back_rail_height"][1])     # not with the outside sizes
    form.choices["back_type"].setCurrentIndex(form.choices["back_type"].findData("none"))
    assert form.row_visible("back_rail_height")
