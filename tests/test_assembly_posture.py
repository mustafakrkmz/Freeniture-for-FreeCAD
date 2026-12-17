"""December 2026 (version 5 of the assembly rules): how the cabinet lies in every step, and the wider search for the
boards put together aside."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services.assembly import POSTURES, guide
from mobilya.services.assembly_posture import CEILING, UP, outward
from mobilya.services.pictorial import Camera


def _carcass(found):
    return [s for s in found.steps if s.stage not in ("panels", "inside", "shelves", "drawers", "doors", "handles",
                                                      "clip", "finish")]


@pytest.mark.parametrize("key", sorted(PRESETS_BY_KEY))
def test_every_step_has_a_posture_and_nothing_is_done_the_wrong_way_round(key):
    found = guide(PRESETS_BY_KEY[key].cabinet(), key)
    boards = {p.role: p for p in found.cabinet.parts()}
    for step in found.steps:
        assert step.posture in POSTURES and step.lies
        assert not {"nails", "ceiling", "push", "screws", "steady"} & set(step.poor), step
        assert bool(step.prop) >= bool(step.propped)
        if step.stage == "back" and found.cabinet.back_type != "groove":
            axis, sign = outward(boards, next(r for r in step.new if not r.endswith("_cleat")))
            assert UP[step.posture][axis] == sign
        for role, (axis, sign) in step.ways:            # never pushed up from below the cabinet
            assert step.stage == "aside" or UP[step.posture][axis] != sign
    assert all(step.posture == "upright" for step in found.steps if step not in _carcass(found))
    assert sum(step.turned for step in found.steps if step.stage != "aside") <= 6


def test_a_tall_back_in_grooves_is_slid_in_lying_down():
    tall = guide(Cabinet(width=600, depth=580, height=2150, back_type="groove"))
    step = next(s for s in tall.steps if s.stage == "back")
    assert tall.cabinet.height * 2 > CEILING and step.posture in ("front", "back")
    assert sum(s.turned for s in tall.steps) == 2               # put together lying, stood up once


def test_the_two_backs_of_an_l_corner_are_nailed_each_with_its_face_up():
    cabinet = Cabinet(width=1000, depth=580, height=870, corner_type="l_shape", shelf_count=2, shelf_support="fixed",
                      door_count=2, connector="dowel", back_type="surface", base_type="legs", plinth_height=100)
    found = guide(cabinet)
    backs = [s for s in found.steps if s.stage == "back"]
    assert [(s.new[0], s.posture) for s in backs] == [("back", "front"), ("back_b", "left")]
    assert {"shelf_01_cleat", "shelf_02_cleat"} < set(backs[1].new)
    nails = [sum(i.quantity for i in s.items if i.key.startswith("back")) for s in backs]
    assert all(nails) and sum(nails) == next(i.quantity for i in found.items if i.key.startswith("back"))
    assert [any(i.key.startswith("cleat") for i in s.items) for s in backs] == [False, True]


def test_uprights_in_two_bays_are_each_put_together_aside_with_their_shelves():
    cabinet = Cabinet(width=1400, depth=350, height=1600, partition_count=2, shelf_layouts=("=/4", "=/4", "=/4"),
                      shelf_support="fixed", splits=("B1G2 x = =", "B2G3 x = =", "B3G2 x = ="), connector="minifix",
                      back_type="none", plinth_height=60)
    found = guide(cabinet)
    assert [s.group[1] for s in found.steps if s.group] == ["upright_b1g2_1", "upright_b3g2_1"]
    assert not any(s.care for s in found.steps)
    assert not any(s.prop for s in found.steps)                 # only light rails hang on one end
    assert sum(s.turned for s in found.steps if s.stage != "aside") == 3        # the first boards, stood up at the end


def test_the_camera_draws_the_cabinet_as_it_lies():
    plain, lying = Camera(), Camera(axes=((1, 0, 0), (0, 0, -1), (0, 1, 0)))
    assert lying.project((0, 1, 0)) == pytest.approx(plain.project((0, 0, 1)))      # its back edge is up
    assert lying.project((0, 0, 1)) == pytest.approx(plain.project((0, -1, 0)))     # its top end towards the viewer
