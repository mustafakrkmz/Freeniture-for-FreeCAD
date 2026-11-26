"""Stage D+ (4): arm chairs — front legs rising into arm supports, arms tenoned into the raked back legs."""
import math

import pytest

from mobilya.domain.solid.chair import ARM_CLEARANCE, _face_y, back_zone, frame
from mobilya.domain.solid.checks import check_solid, figures, joint_issues
from mobilya.domain.solid.hull import intersection_volume
from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY
from mobilya.domain.solid.species import DEFAULT_SPECIES

OAK = DEFAULT_SPECIES[0]


def part(spec, role):
    return spec.assembly().part(role)


@pytest.mark.parametrize("key", ["armchair_slats", "armchair_turned"])
def test_arm_chair_templates_are_clean(key):
    spec = PRESETS_BY_KEY[key].furniture()
    assert check_solid(spec, OAK) == [] and all(f.ok for f in figures(spec, OAK))
    roles = {p.role for p in spec.parts()}
    assert {"arm_l", "arm_r"} <= roles


def test_the_front_legs_carry_the_arms_and_the_arms_meet_the_rake():
    spec = PRESETS_BY_KEY["armchair_slats"].furniture()
    leg, arm = part(spec, "leg_fl"), part(spec, "arm_l")
    bottom = spec.arm_height - spec.arm_thickness
    assert leg.bounds()[1][2] == pytest.approx(bottom + next(
        j.length for j in spec.joints() if j.rail == "leg_fl" and j.host == "arm_l"))   # the tenon up into the arm
    up = next(j for j in spec.joints() if j.rail == "leg_fl" and j.host == "arm_l")
    assert up.length + 2 + 6 <= spec.arm_thickness                                    # wood left above the mortise
    back = next(j for j in spec.joints() if j.rail == "arm_l" and j.host == "back_leg_l")
    assert back.thickness == 14 and back.length >= 20
    # The arm's end is cut to the rake: it touches the back leg's front face along its slope.
    body = arm.body[0]
    t = math.radians(spec.back_angle)
    assert body.outline[2][0] - body.outline[1][0] == pytest.approx(spec.arm_thickness * math.tan(t))
    assert intersection_volume(body, part(spec, "back_leg_l").body[1]) == pytest.approx(0, abs=1e-3)
    # The seat is notched round the rising front legs.
    seat = part(spec, "seat_1")
    assert seat.cuts and intersection_volume(seat.body[0], leg.body[0]) > 0
    assert joint_issues(spec) == []


def test_the_back_rails_clear_the_arm_joints():
    spec = PRESETS_BY_KEY["armchair_slats"].furniture()
    f = frame(spec)
    low, _ = back_zone(spec)
    plain = PRESETS_BY_KEY["dining_chair_slats"].furniture()
    assert low > back_zone(plain)[0]
    bottom_rail = part(spec, "back_rail_bottom").bounds()[0][2]
    assert bottom_rail >= spec.arm_height + ARM_CLEARANCE - 1e-6
    assert _face_y(spec, f["rail_top"]) == pytest.approx(f["y_back"])


def test_arm_refusals():
    base = PRESETS_BY_KEY["armchair_slats"].spec
    for values, words in ((dict(arm_height=500), "150–350"), (dict(arm_width=30), "150 mm")):
        with pytest.raises(ValueError, match=words):
            SolidFurniture(**{"kind": "chair", **base, **values})
    with pytest.raises(ValueError, match="sandalye|Only chairs"):
        SolidFurniture(arm_height=650)
