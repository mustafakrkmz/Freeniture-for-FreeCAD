"""Stage D+ (5): trestle tables — two trestles, the middle stretcher through the posts (through, wedged, keyed)."""
import math

import pytest

from mobilya.domain.solid.checks import check_solid, figures, joint_issues, tipping
from mobilya.domain.solid.hull import intersection_volume
from mobilya.domain.solid.joints import KEY_ANGLE, KEY_DRAW, TUSK_END
from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY, presets_for
from mobilya.domain.solid.species import DEFAULT_SPECIES
from mobilya.domain.solid.stock import solid_hardware, stock_rows
from mobilya.domain.solid.trestle import FOOT_PAD, FOOT_RELIEF, screw_points
from mobilya.services import solid_overrides as so

OAK = DEFAULT_SPECIES[0]


def part(spec, role):
    return spec.assembly().part(role)


def test_trestle_templates_are_clean_and_have_stable_roles():
    assert len(presets_for("trestle")) == 3
    for preset in presets_for("trestle"):
        spec = preset.furniture()
        assert check_solid(spec, OAK) == [], preset.key
        assert all(f.ok for f in figures(spec, OAK)), preset.key
        roles = {p.role for p in spec.parts()}
        assert {"foot_l", "foot_r", "post_l", "post_r", "bearer_l", "bearer_r", "stretcher_middle"} <= roles


def test_posts_are_tenoned_into_the_feet_and_bearers_and_the_feet_stand_on_pads():
    spec = PRESETS_BY_KEY["trestle_wedged"].furniture()
    down = next(j for j in spec.joints() if j.rail == "post_l" and j.host == "foot_l")
    up = next(j for j in spec.joints() if j.rail == "post_l" and j.host == "bearer_l")
    assert down.thickness == 19 and down.length == 40 and up.length == 40           # a third of 55 on a chisel
    assert down.width == spec.post_width - 2 * round(0.1 * spec.post_width)        # shoulders at the edges
    foot = part(spec, "foot_l")
    relief = [c for c in foot.cuts if c.low[2] < 0]
    assert relief and relief[0].size[1] == pytest.approx(spec.width - 2 * spec.overhang - 2 * FOOT_PAD)
    assert relief[0].size[2] == pytest.approx(FOOT_RELIEF + 0.01)
    assert foot.blank[0] == spec.width - 2 * spec.overhang                         # grain along the foot


def test_the_top_moves_on_slotted_screws_through_the_bearers():
    spec = PRESETS_BY_KEY["trestle_wedged"].furniture()
    points = screw_points(spec)
    fixed = [y for y, slot in points if slot == 0]
    assert len(fixed) == 1 and abs(fixed[0] - spec.width / 2) < spec.post_width
    for y, slot in points:
        if slot:
            assert slot >= OAK.seasonal_movement(abs(y - fixed[0]))
    screws = {h.key: h.quantity for h in solid_hardware(spec)}
    assert screws["solid_screw_5x70"] == 8


@pytest.mark.parametrize("style", ["blind", "through", "wedged", "tusk"])
def test_the_middle_stretcher_in_every_style(style):
    spec = PRESETS_BY_KEY["trestle_knockdown"].furniture(stretcher_tenon=style)
    assert joint_issues(spec) == []
    j = next(j for j in spec.joints() if j.rail == "stretcher_middle" and j.host == "post_l")
    assert j.style == ("" if style == "blind" else style)
    if style == "tusk":
        key = part(spec, "key_stretcher_middle_post_l")
        # The key bears on the post's outer face (touching it), passes through the hole in the tenon, tapers 5°.
        post = part(spec, "post_l")
        assert key.bounds()[1][0] == pytest.approx(post.bounds()[0][0])
        assert intersection_volume(key.body[0], post.body[0]) == pytest.approx(0, abs=1e-6)
        assert j.detail("key_angle") == KEY_ANGLE and j.detail("draw") == KEY_DRAW
        assert j.thickness == 22 and j.detail("key_thickness") == 8           # half the stretcher, a third of that
        assert j.detail("projection") == math.ceil(j.detail("projection"))
        rail = part(spec, "stretcher_middle")
        assert rail.blank[0] == pytest.approx(rail.body[0].size[0] + 2 * (spec.leg_size + j.detail("projection")))
        assert check_solid(spec, OAK) == []
        rows = {r.role: r for r in stock_rows(spec, "Masa", "M1-S1")}
        assert rows["key_stretcher_middle_post_l"].part_id == "M1-S1-K2507"
        assert TUSK_END == 30


def test_trestle_refusals_and_exceptions():
    base = dict(kind="trestle", length=1800, width=850)
    for values, words in ((dict(joint="dowel"), "zıvanalı"), (dict(post_width=700), "60–400"),
                          (dict(stretcher_elevation=50), "tabanlardan"), (dict(width=300), "kısa")):
        with pytest.raises(ValueError, match=words):
            SolidFurniture(**{**base, **values})
    spec = PRESETS_BY_KEY["trestle_wedged"].furniture()
    with pytest.raises(ValueError, match="Sol Dikme"):
        so.set_value(spec, "stretcher_middle", "deleted", True)            # the only brace
    higher = so.set_value(spec, "stretcher_middle", "elevation", 300)
    assert part(higher, "stretcher_middle").body[0].low[2] == 300 and joint_issues(higher) == []
    with pytest.raises(ValueError):
        so.set_value(spec, "stretcher_middle", "elevation", 600)
    assert {a.key for a in so.adjustable(spec, "stretcher_middle")} == {"deleted", "elevation", "height", "thickness",
                                                                         "species"}


def test_trestle_stability_uses_the_feet():
    spec = PRESETS_BY_KEY["trestle_knockdown"].furniture()
    end, side = (factor for _, factor in tipping(spec, OAK))
    assert end > 1 and side > 1
    risky = PRESETS_BY_KEY["trestle_knockdown"].furniture(end_overhang=600)
    assert "tipping" in {w.code for w in check_solid(risky, OAK)} or tipping(risky, OAK)[0][1] < end
