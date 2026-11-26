"""Stage D+ (3): splayed legs — compound angle, shoulders and mortises at the angle, stability from the feet."""
import itertools
import math

import pytest

from mobilya.domain.solid.checks import check_solid, joint_issues, tipping
from mobilya.domain.solid.geometry import overlap
from mobilya.domain.solid.hull import Poly
from mobilya.domain.solid.model import MAX_SPLAY, SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY
from mobilya.domain.solid.species import DEFAULT_SPECIES

OAK = DEFAULT_SPECIES[0]


def part(spec, role):
    return spec.assembly().part(role)


def test_a_splayed_leg_leans_out_square_in_plan_with_level_ends():
    spec = SolidFurniture(splay_x=6, splay_y=4)
    leg = part(spec, "leg_fl")
    body = leg.body[0]
    assert isinstance(body, Poly)
    low = sorted(p for p in body.points if p[2] == 0.0)
    high = sorted(p for p in body.points if p[2] == spec.leg_top)
    dx, dy = spec.leg_top * math.tan(math.radians(6)), spec.leg_top * math.tan(math.radians(4))
    assert low[0][0] == pytest.approx(high[0][0] - dx) and min(p[1] for p in low) == pytest.approx(
        min(p[1] for p in high) - dy)                         # the front left foot stands out to the left and front
    assert max(p[0] for p in low) - min(p[0] for p in low) == pytest.approx(spec.leg_size)    # square in plan
    assert leg.volume() < spec.leg_size ** 2 * spec.leg_top                                   # minus its mortises
    # The stick: longer than the height by the lean and the level end cuts.
    assert leg.blank[0] > spec.leg_top / math.cos(math.radians(6)) and leg.blank[1:] == (spec.leg_size,) * 2
    front, side = spec.saw_angles()
    assert front == pytest.approx(6, abs=0.1) and side == pytest.approx(4, abs=0.1)


def test_aprons_keep_upright_with_shoulders_at_the_angle():
    spec = SolidFurniture(splay_x=8)
    apron = part(spec, "apron_front")
    body = apron.body[0]
    xs_bottom = sorted({round(p[0], 6) for p in body.points if p[2] == spec.apron_bottom})
    xs_top = sorted({round(p[0], 6) for p in body.points if p[2] == spec.leg_top})
    grow = spec.apron_height * math.tan(math.radians(8))
    assert xs_bottom[0] == pytest.approx(xs_top[0] - grow) and xs_bottom[-1] == pytest.approx(xs_top[-1] + grow)
    assert apron.blank[0] == pytest.approx(xs_bottom[-1] - xs_bottom[0] + 2 * 26, abs=0.06)   # the lower edge
    # The apron meets the leaning leg along its face: touching, no wood shared; the mortise is cut at the angle.
    leg = part(spec, "leg_fl")
    assert not overlap(body, leg.body[0])
    assert joint_issues(spec) == []


@pytest.mark.parametrize("values", [dict(splay_x=6, splay_y=6), dict(splay_x=5, splay_y=5, stretchers="box"),
                                    dict(splay_x=5, splay_y=3, stretchers="h"),
                                    dict(splay_x=6, splay_y=4, leg_shape="tapered", foot_size=30),
                                    dict(kind="bench", length=1200, width=350, height=450, top_thickness=32,
                                         end_overhang=100, overhang=25, splay_x=8, stretchers="sides",
                                         stretcher_elevation=120)])
def test_splayed_pieces_have_clean_joints_and_no_shared_wood(values):
    spec = SolidFurniture(**values)
    assert joint_issues(spec) == []
    for a, b in itertools.combinations(spec.parts(), 2):
        for x in a.body:
            for y in b.body:
                if x not in a.tenons and y not in b.tenons:
                    assert not overlap(x, y), (a.role, b.role)


def test_splayed_feet_make_the_piece_steadier_and_are_reported_when_they_stand_out():
    upright = SolidFurniture(end_overhang=200)
    splayed = SolidFurniture(end_overhang=200, splay_x=8)
    assert tipping(splayed, OAK)[0][1] > tipping(upright, OAK)[0][1]
    out = SolidFurniture(end_overhang=60, splay_x=10)
    assert "splay_feet" in {w.code for w in check_solid(out, OAK)}
    assert check_solid(PRESETS_BY_KEY["splayed_coffee_table"].furniture(), OAK) == []


def test_splay_limits_and_refusals():
    for values, words in ((dict(splay_x=MAX_SPLAY + 1), "en çok"), (dict(splay_x=5, leg_shape="turned"), "Torna"),
                          (dict(splay_x=5, joint="dowel"), "kör zıvana"),
                          (dict(splay_x=5, tenon_style="mitred"), "kör zıvana")):
        with pytest.raises(ValueError, match=words):
            SolidFurniture(**values)
    with pytest.raises(ValueError):
        SolidFurniture(kind="chair", splay_x=5, length=460, width=480, height=900)
