"""October 2026: interior fittings — a hanging rail, a pull-out basket and a trouser rack in the gaps, a lift-up flap
on gas struts, a corner carousel and a pull-out corner system: placed, drilled, listed and checked as a workshop
would."""
import pytest

from mobilya.domain.cabinet import Cabinet, from_native
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import hardware
from mobilya.domain.interior import (
    BASKET_HEIGHT, RAIL, RAIL_DROP, RUNNER_PLAY, carousel_diameter, gap_fittings, lift_strut, lifts,
)

WARDROBE = dict(width=1000, height=2200, depth=600, plinth_height=80, partition_count=1, door_count=1,
                bay_shelves=(1, 5))


def _codes(cabinet: Cabinet) -> set[str]:
    return {issue.code for issue in drilling_plan(cabinet).issues}


def _items(cabinet: Cabinet) -> dict[str, int]:
    return {item.key: item.quantity for item in hardware(cabinet)}


def test_a_rail_hangs_under_the_board_above_on_two_supports():
    cabinet = Cabinet(**WARDROBE, gap_fittings="1001:rail")
    rail, = gap_fittings(cabinet)
    (_, bay_x0, bay_x1, z0, z1) = next((g[1], g[2], g[3], g[4], g[5]) for g in cabinet.gaps() if g[:2] == (0, 1))
    (lx, ly, lz), (hx, hy, hz) = rail.box
    assert hz == z1 - RAIL_DROP and hz - lz == RAIL[0] and hy - ly == RAIL[1]
    assert (lx, hx) == (bay_x0, bay_x1) and rail.size == round(bay_x1 - bay_x0 - 2, 1)
    holes = [h for h in drilling_plan(cabinet).holes if h.purpose == "rail_support"]
    assert {(h.role, h.face) for h in holes} == {("left", "X+"), ("partition_1", "X-")} and len(holes) == 4
    items = _items(cabinet)
    assert items[f"rail_oval_{rail.size:g}"] == 1 and items["rail_support"] == 2 and "rail_middle" not in items
    assert "gap_1_1::rail" in {f.key for f in fittings(cabinet)}
    assert from_native(cabinet.native_values()).gap_fittings == ("1001:rail",)      # kept in FreeCAD


def test_a_long_rail_gets_a_middle_support_and_shallow_or_low_rails_are_warned():
    long = Cabinet(width=1200, height=2200, depth=600, plinth_height=80, shelf_count=1, gap_fittings="1002:rail")
    assert _items(long)["rail_middle"] == 1
    assert any(h.role == "top" and h.face == "Z-" for h in drilling_plan(long).holes if h.purpose == "rail_support")
    assert "rail_depth" in _codes(Cabinet(**{**WARDROBE, "depth": 450}, gap_fittings="1001:rail"))
    assert "rail_low" in _codes(Cabinet(**{**WARDROBE, "bay_shelves": (2, 5)}, gap_fittings="1001:rail"))
    assert not _codes(Cabinet(**WARDROBE, gap_fittings="1001:rail")) & {"rail_depth", "rail_low"}


def test_pull_outs_come_in_the_catalogue_size_that_fits_the_bay():
    cabinet = Cabinet(**WARDROBE, gap_fittings="2001:basket")
    basket, = gap_fittings(cabinet)
    assert basket.size == 500 and basket.runner == 500                       # 473 mm inside: the 50 cm basket
    (lx, _, lz), (hx, _, hz) = basket.box
    assert round(hx - lx, 3) == 500 - 36 - 2 * RUNNER_PLAY and hz - lz == BASKET_HEIGHT
    holes = [h for h in drilling_plan(cabinet).holes if h.purpose == "pullout_runner"]
    assert {(h.role, h.face) for h in holes} == {("partition_1", "X+"), ("right", "X-")}
    items = _items(cabinet)
    assert items["basket_500"] == 1 and items["runner_spacer"] == 2          # behind a hinged door
    loose = Cabinet(**{**WARDROBE, "bay_widths": (400,)}, gap_fittings="2001:basket")
    assert "fitting_loose" in _codes(loose)                                  # 546 inside: a 50 cm basket rattles
    trouser = Cabinet(**{**WARDROBE, "width": 1180, "bay_widths": (546,), "bay_shelves": (1, 1)},
                      gap_fittings="2002:trouser")                         # 580 mm inside: the 60 cm rack
    assert _items(trouser)["trouser_600"] == 1 and not _codes(trouser) & {"trouser_low", "fitting_loose"}
    with pytest.raises(ValueError):
        Cabinet(**WARDROBE, gap_fittings="2005:trouser")                    # a 332 mm gap: too low for trousers


@pytest.mark.parametrize("change, fitting", [
    (dict(), "1009:rail"),                           # a gap the bay does not have
    (dict(gap_drawers=(2001,)), "2001:basket"),      # a drawer is there
    (dict(bay_widths=(800,)), "2001:basket"),        # 164 mm: narrower than the smallest basket
    (dict(depth=330), "2001:basket"),                # too shallow for runners
])
def test_what_cannot_be_fitted_is_refused(change, fitting):
    with pytest.raises(ValueError):
        Cabinet(**{**WARDROBE, **change}, gap_fittings=fitting)


def test_a_lift_up_flap_gets_struts_sized_for_it():
    wall = Cabinet(width=900, height=360, depth=330, door_count=1, shelf_count=0, hinge_side="top")
    leaf, = lifts(wall)
    struts, force, need = lift_strut(wall, leaf)
    assert struts == 2 and force >= need and force == 50
    plan = drilling_plan(wall)
    assert {h.purpose for h in plan.holes} >= {"lift_strut", "hinge_cup"}
    assert _items(wall)["lift_strut_50"] == 2
    tall = Cabinet(width=500, height=900, depth=330, door_count=1, shelf_count=0, hinge_side="top")
    assert lift_strut(tall, lifts(tall)[0])[0] == 1 and "lift_heavy" in _codes(tall)
    with pytest.raises(ValueError):
        Cabinet(width=900, height=720, door_count=2, hinge_side="top")       # only one door opens upwards


def test_corner_fittings_on_their_corners():
    carousel = Cabinet(width=900, corner_width=900, height=720, depth=560, plinth_height=100, corner_type="l_shape",
                       door_count=2, shelf_count=0, corner_fitting="carousel")
    assert carousel_diameter(carousel) == 800 and _items(carousel)["carousel_800"] == 1
    assert "corner::carousel" in {f.key for f in fittings(carousel)}
    magic = Cabinet(width=1100, height=720, depth=560, plinth_height=100, corner_type="blind", door_count=1,
                    shelf_count=0, blind_width=600, corner_fitting="magic")
    assert _items(magic)["magic_corner_500"] == 1
    with pytest.raises(ValueError):
        Cabinet(**{**WARDROBE}, corner_fitting="carousel")                    # not a corner unit
    with pytest.raises(ValueError):
        Cabinet(width=900, corner_width=900, corner_type="l_shape", door_count=2, shelf_count=1,
                corner_fitting="carousel")                                    # it brings its own trays
    with pytest.raises(ValueError):
        Cabinet(width=900, height=720, depth=560, corner_type="blind", door_count=1, shelf_count=0,
                blind_width=600, corner_fitting="magic")                      # too narrow a door


def test_the_form_puts_what_is_chosen_into_the_clicked_gap():
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam", "MDF", "Laminat Tezgah"])
    base = Cabinet(**WARDROBE)
    form.set_spec(base)
    assert form.spec() == base
    kind = form.gap_kind
    kind.setCurrentIndex(kind.findData("rail"))
    form.gap_map.click_gap(0, 1)
    kind.setCurrentIndex(kind.findData("basket"))
    form.gap_map.click_gap(1, 1)
    assert form.spec().gap_fittings == ("1001:rail", "2001:basket")
    kind.setCurrentIndex(kind.findData("drawer"))
    form.gap_map.click_gap(1, 1)                                             # a drawer takes the basket's place
    spec = form.spec()
    assert spec.gap_fittings == ("1001:rail",) and spec.gap_drawers == (2001,)
    form.set_spec(spec)
    assert form.spec() == spec
    hinge = form.choices["hinge_side"]
    form.set_spec(Cabinet(width=600, height=360, depth=330, door_count=1, shelf_count=0))
    hinge.setCurrentIndex(hinge.findData("top"))
    assert form.spec().hinge_side == "top"
