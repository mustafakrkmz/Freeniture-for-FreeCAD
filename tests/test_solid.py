"""Stage D, solid-wood furniture: the model, its joints, the stock list and the design checks."""
from dataclasses import asdict, replace
import itertools
import json
import math

import pytest

from mobilya.domain.solid.checks import (
    EDGE_LOAD, SLENDER_LIMIT, check_solid, figures, joint_issues, leg_slenderness, tipping, top_movement, top_sag,
)
from mobilya.domain.solid.geometry import Box, Loft, Revolve, contains, convex_overlap, overlap
from mobilya.domain.solid.joints import (
    CHISEL_SIZES, MIN_GAP, MIN_WALL, MORTISE_EXTRA, dowel_diameter, dowel_positions, tenon_thickness,
)
from mobilya.domain.solid.model import PARAMETERS, SolidFurniture, from_native
from mobilya.domain.solid.presets import PRESETS_BY_KEY, SOLID_PRESETS, default_for, presets_for
from mobilya.domain.solid.species import DEFAULT_SPECIES, WoodSpecies, find_species
from mobilya.domain.solid.stock import (
    BOARD_FOOT_M3, LENGTH_ALLOWANCE, WIDTH_ALLOWANCE, group_stock, rough_size, sawn_thickness, solid_hardware,
    stock_rows, totals,
)
from mobilya.services.materials import load_catalog, save_catalog
from tests.helpers import ROOT_CATALOG

SPECIES = {s.name: s for s in DEFAULT_SPECIES}
OAK = SPECIES["Meşe"]


def roles(spec: SolidFurniture) -> set[str]:
    return {p.role for p in spec.parts()}


# ---------------------------------------------------------------------- templates and roles
def test_two_to_four_templates_per_type_and_all_are_clean():
    for kind in ("table", "coffee_table", "bench"):
        assert 2 <= len(presets_for(kind)) <= 4
    for preset in SOLID_PRESETS:
        spec = preset.furniture()
        assert spec.kind == preset.kind
        assert check_solid(spec, OAK) == [], preset.key
        assert all(f.ok for f in figures(spec, OAK)), preset.key


def test_table_has_legs_aprons_and_a_glued_up_top_with_stable_roles():
    spec = SolidFurniture()
    assert roles(spec) == {"leg_fl", "leg_fr", "leg_bl", "leg_br", "apron_front", "apron_back", "apron_left",
                           "apron_right", "top_1", "top_2", "top_3", "top_4", "top_5"}
    planks = [p for p in spec.parts() if p.group == "top"]
    assert all(p.blank == (1400, 160, 28) for p in planks)
    # Sizes change, identities do not.
    assert roles(replace(spec, length=1600, height=760, leg_size=60)) == roles(spec)
    with_h = replace(spec, stretchers="h")
    assert roles(with_h) - roles(spec) == {"stretcher_left", "stretcher_right", "stretcher_middle"}
    assert roles(replace(spec, width=900)) - roles(spec) == {"top_6"}


def test_planks_are_equal_and_never_wider_than_asked():
    spec = SolidFurniture(width=850, plank_width=160)
    widths = [p.blank[1] for p in spec.parts() if p.group == "top"]
    assert len(widths) == 6 and max(widths) <= 160 and math.isclose(sum(widths), 850)
    assert len({round(w, 6) for w in widths}) == 1


def test_overhang_places_the_legs():
    spec = SolidFurniture(length=1400, width=800, end_overhang=100, overhang=50, leg_size=50)
    leg = spec.assembly().part("leg_br")
    (x0, y0, _), (x1, y1, z1) = leg.bounds()
    assert (x1, y1) == (1300, 750) and (x0, y0) == (1250, 700) and z1 == spec.height - spec.top_thickness


# ---------------------------------------------------------------------- joints
def test_tenons_are_a_third_of_the_stock_on_a_chisel():
    assert tenon_thickness(22) == 8 and tenon_thickness(20) == 6 and tenon_thickness(25) == 8
    assert tenon_thickness(30) == 10 and tenon_thickness(18) == 6
    for thickness in range(12, 61):
        assert tenon_thickness(thickness) in CHISEL_SIZES
        assert abs(tenon_thickness(thickness) - thickness / 3) <= 2
    assert dowel_diameter(22) == 10 and dowel_diameter(18) == 8 and dowel_diameter(14) == 6


def test_apron_tenons_have_shoulders_and_a_haunch_and_fit_their_mortise():
    spec = SolidFurniture()
    joint = next(j for j in spec.joints() if j.rail == "apron_front" and j.host == "leg_fl")
    assert joint.kind == "mortise_tenon" and joint.thickness == 8
    cheek, bottom, top = joint.shoulders
    assert cheek == 7 and bottom == 10 and top == 0
    assert joint.haunch == (20, 9) and joint.width == 70 and joint.length == 26
    assert joint.walls == (12, 30)
    leg = spec.assembly().part("leg_fl")
    for tenon in joint.tenons:
        assert any(isinstance(cut, Box) and contains(cut, tenon) for cut in leg.cuts)
    # The apron blank includes both tenons.
    apron = spec.assembly().part("apron_front")
    assert apron.blank == (1240 - 100 + 2 * 26, 100, 22)


def test_mortises_from_two_sides_of_a_leg_stay_apart():
    for preset in SOLID_PRESETS:
        spec = preset.furniture()
        for leg in [p for p in spec.parts() if p.group == "leg"]:
            mortises = [j.mortise for j in spec.joints() if j.host == leg.role]
            for first, second in itertools.combinations(mortises, 2):
                assert not overlap(first, second, tolerance=-(MIN_GAP - 0.01)), (preset.key, leg.role)


def test_tenon_length_is_limited_by_the_other_mortise_and_can_be_chosen():
    spec = SolidFurniture()
    # 50 mm leg, apron 22 set back 5: the side mortise ends 5 + (22 + 8) / 2 = 20 mm from the face.
    assert spec.max_tenon_length() == 50 - 20 - MORTISE_EXTRA - MIN_GAP
    shorter = replace(spec, tenon_length=20)
    assert {j.length for j in shorter.joints() if j.host.startswith("leg")} == {20}
    with pytest.raises(ValueError, match="10–26"):
        replace(spec, tenon_length=30)


def test_stretchers_join_without_haunch_and_the_h_rail_into_the_side_stretchers():
    spec = SolidFurniture(stretchers="h")
    side = next(j for j in spec.joints() if j.rail == "stretcher_left")
    assert side.haunch == (0, 0) and side.shoulders[1] == side.shoulders[2] == 6
    middle = [j for j in spec.joints() if j.rail == "stretcher_middle"]
    assert {j.host for j in middle} == {"stretcher_left", "stretcher_right"}
    assert all(j.length <= 22 - MIN_WALL - MORTISE_EXTRA for j in middle)
    assert joint_issues(spec) == []


def test_bridle_slot_is_open_at_the_leg_top_and_stretchers_keep_tenons():
    spec = SolidFurniture(joint="bridle", stretchers="box")
    apron = next(j for j in spec.joints() if j.rail == "apron_front" and j.host == "leg_fl")
    assert apron.kind == "bridle" and apron.width == spec.apron_height and apron.haunch == (0, 0)
    assert apron.mortise.high[2] > spec.leg_top    # the slot opens out of the top
    assert {j.kind for j in spec.joints() if j.rail.startswith("stretcher")} == {"mortise_tenon"}
    assert joint_issues(spec) == []


def test_dowels_count_and_hardware():
    spec = SolidFurniture(joint="dowel", stretchers="sides")
    joints = [j for j in spec.joints() if j.kind == "dowel"]
    assert len(joints) == 12
    apron = next(j for j in joints if j.rail == "apron_front")
    assert apron.count == len(dowel_positions(spec.apron_bottom, spec.leg_top, 10)) == 3
    assert apron.dowel_length == 30 + apron.length - 2
    hardware = {item.key: item.quantity for item in solid_hardware(spec)}
    assert sum(q for k, q in hardware.items() if k.startswith("solid_dowel")) == sum(j.count for j in joints)
    # Dowelled rails are cut to the shoulders.
    assert spec.assembly().part("apron_front").blank[0] == 1240 - 100
    assert joint_issues(spec) == []


def test_every_joint_kind_and_leg_shape_is_free_of_collisions():
    for joint, shape, stretchers in itertools.product(("mortise_tenon", "dowel", "bridle"), ("square", "turned"),
                                                      ("none", "sides", "h", "box")):
        spec = SolidFurniture(joint=joint, leg_shape=shape, stretchers=stretchers)
        assert joint_issues(spec) == [], (joint, shape, stretchers)
    assert joint_issues(SolidFurniture(leg_shape="tapered")) == []


def test_thin_walls_and_short_tenons_are_reported():
    spec = SolidFurniture(leg_size=36, rail_thickness=26, apron_setback=1)
    codes = {w.code for w in joint_issues(spec)}
    assert "short_tenon" in codes
    thin = SolidFurniture(leg_size=40, rail_thickness=30, apron_setback=0)
    assert "thin_wall" not in {w.code for w in joint_issues(thin)}  # (30 - 10) / 2 = 10 mm
    # (Aprons under 18 mm take buttons: a figure-8 recess would break through them.)
    thinner = SolidFurniture(leg_size=40, rail_thickness=16, apron_setback=0, joint="dowel", top_fixing="buttons")
    assert "thin_wall" in {w.code for w in joint_issues(thinner)}  # (16 - 8) / 2 = 4 mm beside the dowel


# ---------------------------------------------------------------------- legs
def test_tapered_and_turned_legs_lose_wood_and_keep_square_where_rails_join():
    square = SolidFurniture().assembly().part("leg_fl")
    tapered = SolidFurniture(leg_shape="tapered", foot_size=30).assembly().part("leg_fl")
    turned = SolidFurniture(leg_shape="turned", foot_size=34, stretchers="box").assembly().part("leg_fl")
    assert tapered.volume() < square.volume() and turned.volume() < square.volume()
    loft = tapered.body[0]
    assert isinstance(loft, Loft)
    (z0, foot), (z1, start), (z2, top) = loft.sections
    assert foot == (80, 60, 110, 90)      # the outer faces stay straight: only the inside faces taper
    assert z1 == SolidFurniture().apron_bottom - 20 and start == top
    revolves = [p for p in turned.body if isinstance(p, Revolve)]
    boxes = [p for p in turned.body if isinstance(p, Box)]
    assert len(revolves) == 2 and len(boxes) == 2       # foot, block at the stretchers, turning, block at the apron
    assert all(r.radius < 25 for r in revolves)
    assert min(r for r, z in revolves[0].profile if z < 1) == 17   # the foot


def test_impossible_combinations_are_errors():
    with pytest.raises(ValueError, match="alt kayıt"):
        SolidFurniture(leg_shape="tapered", stretchers="h")
    with pytest.raises(ValueError, match="sehpa ve banklarda"):
        SolidFurniture(shelf_height=150, stretchers="box")
    with pytest.raises(ValueError, match="dört yanda"):
        SolidFurniture(kind="coffee_table", height=420, shelf_height=150, stretchers="h")
    with pytest.raises(ValueError, match="ayağın içinde"):
        SolidFurniture(leg_size=30, rail_thickness=26, apron_setback=5)
    with pytest.raises(ValueError, match="ayaklar arasında"):
        SolidFurniture(length=350, end_overhang=100)
    with pytest.raises(ValueError, match="takoz"):
        SolidFurniture(rail_thickness=14, top_fixing="buttons", leg_size=40)
    with pytest.raises(ValueError):
        SolidFurniture(leg_shape="turned", foot_size=48)
    with pytest.raises(ValueError):
        SolidFurniture(kind="sofa")


def test_native_values_round_trip_and_older_files_take_defaults():
    spec = PRESETS_BY_KEY["farmhouse_table"].furniture()
    values = spec.native_values()
    assert set(values) == {prop for prop, _ in PARAMETERS.values()}
    assert from_native(values) == spec
    assert from_native({"Length": 1000.0, "Width": 600.0, "FurnitureType": "table"}) == \
        SolidFurniture(length=1000, width=600)


# ---------------------------------------------------------------------- stock list
def test_rough_sizes_add_allowances_and_round_to_sawn_boards():
    assert sawn_thickness(22) == 32 and sawn_thickness(28) == 40 and sawn_thickness(50) == 65
    assert sawn_thickness(15) == 20 and sawn_thickness(120) == 125
    assert rough_size((1000, 100, 22)) == (1000 + LENGTH_ALLOWANCE, 100 + WIDTH_ALLOWANCE, 32)


def test_stock_list_has_net_rough_grain_and_yield():
    spec = SolidFurniture()
    rows = stock_rows(spec, "Masa")
    assert len(rows) == len(spec.parts())
    legs = [r for r in rows if r.group == "leg"]
    assert legs[0].net == (722, 50, 50) and legs[0].rough == (772, 60, 65)
    grouped = group_stock(rows)
    assert next(r for r in grouped if r.group == "leg").quantity == 4
    total = totals(rows, SPECIES, waste=0.25)[0]
    assert math.isclose(total.net_m3, sum(r.net_m3 for r in rows))
    assert math.isclose(total.purchase_m3, total.rough_m3 * 1.25)
    assert math.isclose(total.board_feet, total.purchase_m3 / BOARD_FOOT_M3)
    assert 0.3 < total.yield_share < 0.7
    assert math.isclose(total.weight, sum(p.volume() for p in spec.parts()) / 1e9 * 720)
    priced = totals(rows, {"Meşe": replace(OAK, price=30000)}, waste=0.25)[0]
    assert math.isclose(priced.cost, priced.purchase_m3 * 30000)


def test_buttons_are_cut_from_offcuts_and_counted():
    spec = SolidFurniture(top_fixing="buttons")
    buttons = [r for r in stock_rows(spec) if r.role == "button"]
    assert len(buttons) == 1 and buttons[0].quantity == len(spec.assembly().fasteners) == 12
    hardware = {item.key: item.quantity for item in solid_hardware(spec)}
    assert hardware["solid_screw_4.5x30"] == 12 and "solid_figure8" not in hardware
    figure8 = {item.key: item.quantity for item in solid_hardware(SolidFurniture())}
    assert figure8["solid_figure8"] == 12 and figure8["solid_screw_4x16"] == 24


def test_shelf_slats_rest_on_rails_between_the_legs():
    spec = PRESETS_BY_KEY["coffee_table_shelf"].furniture()
    slats = [p for p in spec.parts() if p.group == "shelf"]
    assert slats and all(p.blank[1:] == (70, 18) for p in slats)
    rails = [p for p in spec.parts() if p.role.startswith("stretcher")]
    assert len(rails) == 4
    top = max(p.bounds()[1][2] for p in rails)
    assert all(math.isclose(p.bounds()[0][2], top) for p in slats)
    hardware = {item.key: item.quantity for item in solid_hardware(spec)}
    assert hardware["solid_screw_4x40"] == 4 * len(slats)


# ---------------------------------------------------------------------- checks
def test_wood_movement_check_uses_species_width_and_fixing():
    wide = SolidFurniture(width=1100, overhang=60, plank_width=160)
    beech = SPECIES["Kayın"]
    whole, per_apron = top_movement(wide, beech)
    assert math.isclose(whole, 1100 * beech.movement * 4)
    assert per_apron > 6
    assert "wood_movement" in {w.code for w in check_solid(wide, beech)}
    assert "wood_movement" not in {w.code for w in check_solid(SolidFurniture(), OAK)}


def test_sag_slenderness_and_tipping_checks():
    long_thin = SolidFurniture(length=2600, apron_height=60, top_thickness=20, rail_thickness=18, apron_setback=3,
                               leg_size=40)
    sag, allowed = top_sag(long_thin, SPECIES["Çam"])
    assert sag > allowed and "top_sag" in {w.code for w in check_solid(long_thin, SPECIES["Çam"])}
    skinny = SolidFurniture(height=1100, leg_size=26, rail_thickness=18, apron_setback=2, leg_shape="tapered",
                            foot_size=16, apron_height=60)
    assert leg_slenderness(skinny) > SLENDER_LIMIT
    assert "leg_slender" in {w.code for w in check_solid(skinny, OAK)}
    bench = PRESETS_BY_KEY["dining_bench"].furniture(end_overhang=300)
    factors = dict(tipping(bench, OAK))
    assert factors["end"] < 1 and factors["side"] > 1
    assert "tipping" in {w.code for w in check_solid(bench, OAK)}
    assert EDGE_LOAD == 750


# ---------------------------------------------------------------------- species catalogue
def test_species_in_the_shipped_catalogue_and_local_prices_win(tmp_path):
    base = load_catalog(ROOT_CATALOG)
    assert base.species_names() == [s.name for s in DEFAULT_SPECIES]
    assert base.species_for("meşe ").density == 720 and base.species_for("Meşe").known
    unknown = base.species_for("Tik")
    assert not unknown.known and unknown.name == "Tik"
    local = tmp_path / "materials.local.json"
    priced = base.with_species(replace(base.species_for("Ceviz"), price=42000))
    save_catalog(priced, local)
    saved = json.loads(local.read_text(encoding="utf-8"))
    assert all("known" not in item for item in saved["species"])
    merged = load_catalog(ROOT_CATALOG, local)
    assert merged.species_for("Ceviz").price == 42000
    assert merged.species_for("Meşe").price == 0


def test_species_values_are_validated():
    with pytest.raises(ValueError):
        WoodSpecies("X", density=50)
    with pytest.raises(ValueError):
        WoodSpecies("X", price=-1)
    assert find_species(DEFAULT_SPECIES, "ÇAM").name == "Çam"
    assert math.isclose(OAK.seasonal_movement(100), 100 * 0.00365 * 4)


# ---------------------------------------------------------------------- geometry helpers
def test_overlap_and_containment_tests():
    a = Box((0, 0, 0), (10, 10, 10))
    touching = Box((10, 0, 0), (10, 10, 10))
    inside = Box((2, 2, 2), (5, 5, 5))
    assert not overlap(a, touching) and overlap(a, inside) and contains(a, inside) and not contains(inside, a)
    tilted = Box((0, 0, 0), (10, 10, 10), tilt=45, pivot=(0, 0))
    assert overlap(a, tilted)
    assert convex_overlap([(0, 0), (1, 0), (1, 1), (0, 1)], [(3, 0), (4, 0), (4, 1), (3, 1)]) < 0
    cone = Revolve(0, 0, ((10, 0), (0.0001, 30)))
    assert math.isclose(cone.volume(), math.pi * 100 * 30 / 3, rel_tol=1e-3)
    frustum = Loft(((0, (0, 0, 20, 20)), (10, (0, 0, 10, 10))))
    assert math.isclose(frustum.volume(), 10 / 3 * (400 + 100 + 200))


def test_outer_size_is_the_envelope_of_every_part():
    for preset in SOLID_PRESETS:
        spec = preset.furniture()
        boxes = [p.bounds() for p in spec.parts()]
        envelope = tuple(round(max(b[1][i] for b in boxes) - min(b[0][i] for b in boxes), 1) for i in range(3))
        assert spec.outer_size == envelope, preset.key
        if spec.kind != "chair":   # the top covers the frame: its size is the piece's size
            assert spec.outer_size == (spec.length, spec.width, spec.height), preset.key
    chair = PRESETS_BY_KEY["dining_chair_slats"].furniture()
    length, depth, height = chair.outer_size
    assert (length, height) == (chair.length, chair.height) and depth == pytest.approx(562.1, abs=0.05)
    assert depth > chair.width   # the raked back reaches behind the seat


def test_defaults_per_type_and_asdict_is_plain():
    for kind in ("table", "coffee_table", "bench"):
        assert default_for(kind).kind == kind
    assert json.loads(json.dumps(asdict(SolidFurniture())))["kind"] == "table"


# ---------------------------------------------------------------------- chairs
CHAIR = PRESETS_BY_KEY["dining_chair_slats"].furniture()


def test_chair_parts_and_raked_back_legs():
    assert len(presets_for("chair")) == 5          # D+: two arm chairs
    assert roles(CHAIR) == {"leg_fl", "leg_fr", "back_leg_l", "back_leg_r", "seat_rail_front", "seat_rail_back",
                            "seat_rail_left", "seat_rail_right", "back_rail_top", "back_rail_bottom",
                            "stretcher_left", "stretcher_right", "back_slat_1", "back_slat_2", "back_slat_3",
                            "seat_1", "seat_2", "seat_3", "seat_4"}     # quality round: the seat runs between the back legs
    leg = CHAIR.assembly().part("back_leg_l")
    lower, upper = leg.body
    assert lower.tilt == 0 and upper.tilt == CHAIR.back_angle and leg.shape == "sawn"
    rake = (CHAIR.height - (CHAIR.seat_height - CHAIR.top_thickness)) * math.tan(math.radians(CHAIR.back_angle))
    assert leg.blank[0] == pytest.approx(CHAIR.height, abs=0.1)
    tilt = math.radians(CHAIR.back_angle)
    assert leg.blank[1] == pytest.approx(CHAIR.back_leg_depth * math.cos(tilt) + rake, abs=0.2)
    assert max(c[2] for c in upper.corners()) == pytest.approx(CHAIR.height)
    # The seat runs between the back legs to the back face of the back seat rail, notched round them (quality round:
    # no open slot behind it); its planks run across the chair.
    seat = [p for p in CHAIR.parts() if p.group == "seat"]
    assert max(p.bounds()[1][1] for p in seat) == pytest.approx(CHAIR.width - CHAIR.apron_setback)
    assert all(p.blank[0] == CHAIR.length for p in seat)


def test_chair_joints_haunch_at_the_front_legs_and_slats_in_the_back_rails():
    joints = {(j.rail, j.host): j for j in CHAIR.joints()}
    assert joints[("seat_rail_front", "leg_fl")].haunch[0] > 0
    assert joints[("seat_rail_left", "back_leg_l")].haunch == (0, 0)
    back = joints[("back_rail_top", "back_leg_l")]
    assert back.end.tilt == CHAIR.back_angle and back.length >= 20
    slat = joints[("back_slat_1", "back_rail_top")]
    assert slat.kind == "stub" and slat.length == 10 and slat.thickness == CHAIR.back_slat_thickness
    assert min(slat.walls) >= MIN_WALL
    assert joint_issues(CHAIR) == []
    for preset in presets_for("chair"):
        assert joint_issues(preset.furniture()) == [], preset.key
    rails = replace(CHAIR, back_style="rails", back_count=3)
    assert {r for r in roles(rails) if r.startswith("back_")} == {"back_leg_l", "back_leg_r", "back_rail_top",
                                                                  "back_rail_2", "back_rail_bottom"}
    assert joint_issues(replace(CHAIR, joint="dowel", stretchers="box", leg_shape="turned")) == []


def test_chair_checks_tipping_and_impossible_values():
    figures_ok = {f.key: f.ok for f in figures(CHAIR, OAK)}
    assert figures_ok["tipping_back"] and figures_ok["tipping_front"] and figures_ok["slenderness"]
    risky = replace(CHAIR, overhang=150)
    assert "tipping" in {w.code for w in check_solid(risky, OAK)}
    with pytest.raises(ValueError, match="kavela"):
        replace(CHAIR, joint="bridle")
    with pytest.raises(ValueError, match="ince"):
        replace(CHAIR, back_slat_thickness=14)
    with pytest.raises(ValueError, match="sığmıyor"):
        replace(CHAIR, back_count=8)
    hardware = {item.key: item.quantity for item in solid_hardware(CHAIR)}
    assert hardware["solid_corner_block_screw"] == 8 and "solid_figure8" not in hardware
    assert [r.quantity for r in stock_rows(CHAIR) if r.role == "corner_block"] == [4]
