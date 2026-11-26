"""November 2026, interior layout stage 2: the holes of the intermediate boards of split gaps: an upright
jointed to the boards under and over it with the cabinet's connector, a fixed intermediate shelf to the boards beside
it, the pins of an intermediate shelf on pins in the boards beside it within its space only."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, joint_lines

BOX = dict(width=900, height=720, depth=560, plinth_height=0, shelf_count=2, fixed_shelves=("shelf_01", "shelf_02"))
SPLITS = ("B1G2 x = 300", "B1G2.1 z = =")


def _holes(plan, role, purposes=None):
    return [h for h in plan.holes if h.role == role and (purposes is None or h.purpose in purposes)]


def test_an_upright_is_jointed_to_the_shelves_under_and_over_it():
    cabinet = Cabinet(**BOX, splits=SPLITS)
    plan = drilling_plan(cabinet)
    assert not plan.issues
    parts = {p.role: p for p in cabinet.parts()}
    upright = parts["upright_b1g2_1"]
    housings = _holes(plan, "upright_b1g2_1", {"cam_housing"})
    assert len(housings) == 4 and {h.face for h in housings} == {"X+"}         # two per end, like a partition
    bolts_low = _holes(plan, "shelf_01", {"cam_bolt"})
    bolts_high = _holes(plan, "shelf_02", {"cam_bolt"})
    assert {h.face for h in bolts_low} == {"Z+"} and {h.face for h in bolts_high} == {"Z-"}
    centre = upright.position[0] + upright.size[0] / 2                  # hole origins are the part's own
    assert all(h.origin[0] + parts[h.role].position[0] == pytest.approx(centre) for h in bolts_low + bolts_high)
    assert ("upright_b1g2_1", "partition") in {(role, kind) for role, kind, _ in joint_lines(cabinet)}


def test_a_shelf_on_pins_beside_it_has_its_pins_in_its_space_only():
    cabinet = Cabinet(**BOX, splits=SPLITS)
    plan = drilling_plan(cabinet)
    parts = {p.role: p for p in cabinet.parts()}
    low = parts["shelf_01"].position[2] + 18
    high = parts["shelf_02"].position[2]
    pins = [h for h in plan.holes if h.purpose in ("shelf_pin", "shelf_pin_adjust")]
    assert {h.role for h in pins} == {"left", "upright_b1g2_1"}
    assert {h.face for h in pins if h.role == "upright_b1g2_1"} == {"X-"}       # the face towards the shelf
    assert all(low < h.origin[2] + parts[h.role].position[2] < high for h in pins)      # part-local origins
    assert any(h.purpose == "shelf_pin" for h in pins) and plan.counts["shelf_pin"] == 4


def test_a_fixed_intermediate_shelf_is_jointed_to_the_boards_beside_it():
    cabinet = Cabinet(**dict(BOX, shelf_support="fixed"), splits=SPLITS)
    plan = drilling_plan(cabinet)
    assert not plan.issues
    assert len(_holes(plan, "ishelf_b1g2_1_1", {"cam_housing"})) == 4
    assert {h.face for h in _holes(plan, "left", {"cam_bolt"})} == {"X+"}
    assert {h.face for h in _holes(plan, "upright_b1g2_1", {"cam_bolt"})} == {"X-"}
    assert not [h for h in plan.holes if h.purpose.startswith("shelf_pin")]


def test_uprights_one_over_the_other_and_shelves_on_both_faces_never_meet():
    cabinet = Cabinet(**dict(BOX, shelf_support="fixed"),
                      splits=("B1G1 x = =", "B1G2 x = =", "B1G1.1 z = =", "B1G1.2 z = ="))
    plan = drilling_plan(cabinet)
    assert not plan.issues, [i.message for i in plan.issues]
    shelf = _holes(plan, "shelf_01", {"cam_bolt"})               # one upright under it, one on it
    assert {h.face for h in shelf} == {"Z+", "Z-"}
    up = sorted(h.origin[1] for h in shelf if h.face == "Z+")
    down = sorted(h.origin[1] for h in shelf if h.face == "Z-")
    assert all(abs(a - b) > 8 for a in up for b in down)         # half a pitch apart


@pytest.mark.parametrize("connector", ["dowel", "confirmat", "cabineo", "minifix"])
def test_every_connector_joints_them(connector):
    cabinet = Cabinet(**dict(BOX, shelf_support="fixed", connector=connector), splits=SPLITS)
    plan = drilling_plan(cabinet)
    roles = {h.role for h in plan.holes if (h.joint or "").startswith(("upright_", "ishelf_"))}
    assert {"upright_b1g2_1", "ishelf_b1g2_1_1", "shelf_01", "shelf_02"} <= roles
    assert not [i for i in plan.issues if i.code not in ("confirmat_partition",)], [i.message for i in plan.issues]


def test_a_partitioned_cabinet_and_a_moved_shelf():
    cabinet = Cabinet(**dict(BOX, width=1200, partition_count=1, fixed_shelves=("shelf_b2_01", "shelf_b2_02")),
                      splits=("B2G2 x = =",), overrides=("shelf_b2_01/height=250",))
    plan = drilling_plan(cabinet)
    assert not plan.issues
    parts = {p.role: p for p in cabinet.parts()}
    assert parts["upright_b2g2_1"].position[2] == pytest.approx(268)
    assert _holes(plan, "shelf_b2_01", {"cam_bolt"}) and _holes(plan, "shelf_b2_02", {"cam_bolt"})
