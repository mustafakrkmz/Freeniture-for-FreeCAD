"""Stage D+ (2): mitred tenon tips, through tenons and wedged through tenons — geometry, rules, parts, refusals."""
from dataclasses import replace
import itertools
import math

import pytest

from mobilya.domain.solid.checks import check_solid, joint_issues
from mobilya.domain.solid.geometry import Box, overlap
from mobilya.domain.solid.hull import Poly, intersection_volume, penetration
from mobilya.domain.solid.joints import KERF_SHARE, MITRE_GAP, MIN_WALL, MORTISE_EXTRA, WEDGE_ANGLE, WEDGE_KERF
from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import SOLID_PRESETS
from mobilya.domain.solid.species import DEFAULT_SPECIES
from mobilya.domain.solid.stock import stock_rows
from mobilya.ui.solid_drawings import detail_joint

OAK = DEFAULT_SPECIES[0]


def joint(spec, rail, host):
    return next(j for j in spec.joints() if j.rail == rail and j.host == host)


def part(spec, role):
    return spec.assembly().part(role)


# ---------------------------------------------------------------------------------------------- mitred
def test_mitred_tenons_run_across_each_other_and_are_longer():
    blind, mitred = SolidFurniture(), SolidFurniture(tenon_style="mitred")
    front, left = joint(mitred, "apron_front", "leg_fl"), joint(mitred, "apron_left", "leg_fl")
    assert front.style == left.style == "mitred" and front.mitre_with == "apron_left"
    assert front.length > joint(blind, "apron_front", "leg_fl").length + 10        # 37.5 against 26 in a 50 leg
    # Wood left at the leg's outer faces beyond the shared mortise.
    leg = part(mitred, "leg_fl")
    (x0, y0, _), _ = leg.bounds()
    assert front.mortise.low[0] - x0 >= MIN_WALL and left.mortise.low[1] - y0 >= MIN_WALL
    # The two tips stay apart along the mitre; the tenons are inside their mortises.
    gap = -penetration(front.tenons[0], left.tenons[0])
    assert gap == pytest.approx(MITRE_GAP / math.sqrt(2), abs=1e-6)
    assert joint_issues(mitred) == []
    # The rails' own volume: the tip cut off exactly (a right triangle of the crossing's half).
    apron = part(mitred, "apron_front")
    crossing = 8 * 8 * front.width / 2           # half of the 8 × 8 crossing over the tenon's height
    plain = replace(apron, cuts=tuple(c for c in apron.cuts if not isinstance(c, Poly)), correction=0.0)
    removed = plain.volume() - apron.volume()
    assert removed == pytest.approx(2 * crossing, rel=1e-6)                  # at both ends of the apron
    # The leg loses the two mortises once where they meet.
    expected = sum(b.volume() for b in leg.body) - sum(c.volume() for c in leg.cuts) +         intersection_volume(front.mortise, left.mortise)
    assert leg.volume() == pytest.approx(expected, rel=1e-4)


def test_mitred_tenons_on_every_template_that_can_take_them():
    for preset in SOLID_PRESETS:
        try:
            spec = preset.furniture(tenon_style="mitred", tenon_length=0)
        except ValueError:
            continue
        assert joint_issues(spec) == [], preset.key
        # Mitred only where the blind tenons are stopped short by each other (a 60 mm leg leaves them their length).
        for j in spec.joints():
            if j.style != "mitred" and j.kind == "mortise_tenon" and j.end.host.startswith("leg") and                     j.end.kind == "mortise_tenon":
                assert j.length >= min(40, round(0.6 * spec.leg_size)) - 1 or j.end.tilt, (preset.key, j.rail)
    chair = next(p for p in SOLID_PRESETS if p.kind == "chair").furniture(tenon_style="mitred")
    assert joint(chair, "seat_rail_front", "leg_fl").style == "mitred"
    assert joint(SolidFurniture(tenon_style="mitred", stretchers="box"), "stretcher_front", "leg_fl").style == "mitred"


def test_mitred_tenons_are_refused_where_they_cannot_be_made():
    with pytest.raises(ValueError, match="zıvanalı"):
        SolidFurniture(tenon_style="mitred", joint="dowel")
    with pytest.raises(ValueError, match="otomatiğe"):
        SolidFurniture(tenon_style="mitred", tenon_length=20)
    # Thick legs: the blind tenons are not stopped short by each other, so they stay blind.
    thick = SolidFurniture(tenon_style="mitred", leg_size=90, apron_setback=5)
    assert joint_issues(thick) == [] and not [j for j in thick.joints() if j.style == "mitred"]


# ---------------------------------------------------------------------------------------------- through, wedged
def test_through_tenons_go_through_the_leg_flush():
    spec = SolidFurniture(stretchers="sides", stretcher_tenon="through")
    j = joint(spec, "stretcher_left", "leg_fl")
    assert j.style == "through" and j.length == spec.leg_size
    tenon = j.tenons[0]
    leg = part(spec, "leg_fl")
    assert tenon.low[1] == pytest.approx(leg.bounds()[0][1])                     # flush with the front face
    assert joint_issues(spec) == [] and check_solid(spec, OAK) == check_solid(replace(spec, stretcher_tenon="blind"),
                                                                              OAK)
    assert "geçme zıvana" in j.describe()
    blank = part(spec, "stretcher_left").blank
    assert blank[0] == pytest.approx(spec.leg_span[1] - 2 * spec.leg_size + 2 * spec.leg_size)


def test_wedged_tenons_spread_along_the_leg_grain_with_two_wedges_each():
    spec = SolidFurniture(stretchers="h", stretcher_tenon="wedged")
    j = joint(spec, "stretcher_left", "leg_fl")
    depth = spec.leg_size
    kerf = j.detail("kerf_depth")
    assert kerf == round(KERF_SHARE * depth)
    assert j.detail("flare") == pytest.approx(round(2 * kerf * math.tan(math.radians(WEDGE_ANGLE))) / 2)
    # The spread is in the height of the stretcher, i.e. along the leg's grain (the leg stands upright).
    flared = j.tenons[1]
    (_, _, z0), (_, _, z1) = flared.bounds()
    assert z1 - z0 == pytest.approx(j.width + 2 * j.detail("flare"))
    wedges = [p for p in spec.parts() if p.group == "wedge"]
    assert len(wedges) == 2 * 4                                                 # two per joint into the legs
    assert not [p for p in wedges if "stretcher_middle" in p.role]               # the middle stretcher stays blind
    wedge = part(spec, "wedge_stretcher_left_leg_fl_1")
    assert wedge.blank == (kerf, j.thickness, WEDGE_KERF + j.detail("flare"))
    assert wedge.volume() == pytest.approx((WEDGE_KERF + WEDGE_KERF + j.detail("flare")) / 2 * kerf * j.thickness)
    # Each wedge fills its opened kerf and sits in the flared mortise: wood of nobody else.
    rail, leg = part(spec, "stretcher_left"), part(spec, "leg_fl")
    for body in wedge.body:
        assert sum(intersection_volume(body, c) for c in rail.cuts) == pytest.approx(body.volume(), rel=1e-6)
        assert sum(intersection_volume(body, c) for c in leg.cuts) == pytest.approx(body.volume(), rel=1e-6)
    assert joint_issues(spec) == []
    rows = {r.role: r for r in stock_rows(spec, "Masa", "M1-S1")}
    assert rows[wedge.role].note == "artıklardan kesilir" and rows[wedge.role].part_id == "M1-S1-W24011"
    assert detail_joint(spec).style == "wedged"


def test_through_and_wedged_tenons_on_chairs_and_turned_legs():
    chair = next(p for p in SOLID_PRESETS if p.key == "dining_chair_slats").furniture(stretcher_tenon="wedged",
                                                                                       stretcher_height=40)
    assert joint_issues(chair) == [] and sum(1 for p in chair.parts() if p.group == "wedge") == 8
    turned = SolidFurniture(stretchers="sides", stretcher_tenon="wedged", leg_shape="turned", foot_size=30)
    assert joint_issues(turned) == []


def test_through_tenons_are_refused_where_they_would_cross_or_cannot_be_made():
    for values, words in ((dict(stretchers="box"), "kesişirdi"), (dict(stretchers="none"), "alt kayıt seçin"),
                          (dict(stretchers="sides", joint="dowel"), "Kavelalı"),
                          (dict(stretchers="sides", stretcher_tenon="tusk"), "sehpa")):
        values.setdefault("stretcher_tenon", "wedged")
        with pytest.raises(ValueError, match=words):
            SolidFurniture(**values)


def test_no_two_parts_share_wood_for_every_style():
    for values in (dict(tenon_style="mitred", stretchers="box"), dict(stretchers="sides", stretcher_tenon="through"),
                   dict(stretchers="h", stretcher_tenon="wedged", tenon_style="mitred"),
                   dict(stretchers="sides", stretcher_tenon="wedged", joint="bridle")):
        spec = SolidFurniture(**values)
        assert joint_issues(spec) == [], values
        for a, b in itertools.combinations(spec.parts(), 2):
            if {a.group, b.group} & {"wedge"}:
                continue        # in their holes (checked above)
            for x in a.body:
                for y in b.body:
                    if x in a.tenons or y in b.tenons:
                        continue
                    assert not overlap(x, y), (values, a.role, b.role)


def test_older_pieces_are_built_exactly_as_before():
    """Blind tenons (the default) leave every part, joint and volume of every template as it was."""
    for preset in SOLID_PRESETS:
        if preset.kind == "trestle" or {"arm_height", "splay_x", "stretcher_tenon"} & set(preset.spec):
            continue            # new in D+
        spec = preset.furniture()
        assert all(j.style == "" and not j.extras for j in spec.joints())
        assert all(p.correction == 0 and not p.species for p in spec.parts())
        assert all(isinstance(c, Box) or not isinstance(c, Poly) for p in spec.parts() for c in p.cuts)
    assert MORTISE_EXTRA == 2.0
