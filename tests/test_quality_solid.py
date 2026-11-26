"""Quality round (October 2026), solid wood: each test reproduces a verified review finding (S-F1 … S-F15) and
proves the fix."""
from dataclasses import replace
import json
import math
from pathlib import Path

import pytest
from mobilya.i18n import number

from mobilya.domain.solid import checks, stock
from mobilya.domain.solid.chair import SEAT_NOTCH_PLAY, frame, seat_clearances, seat_fixing, seat_travel
from mobilya.domain.solid.exceptions import exception_states
from mobilya.domain.solid.geometry import contains
from mobilya.domain.solid.joints import DOWEL_EDGE, DOWEL_MIN_PITCH, MAX_TENON_WIDTH, dowel_row, min_dowel_rail
from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY, SOLID_PRESETS
from mobilya.domain.solid.species import DEFAULT_SPECIES, UNKNOWN_MOVEMENT, WoodSpecies, design_movement
from mobilya.domain.solid.trestle import SCREW_HOLE, SLOT_MARGIN, screw_points, slot_needs

SPECIES = {s.name: s for s in DEFAULT_SPECIES}
OAK = SPECIES["Meşe"]


def codes(warnings) -> list[str]:
    return [w.code for w in warnings]


def figure(spec, species, key, others=None):
    return next(f for f in checks.figures(spec, species, others) if f.key == key)


# --- S-F1: two dowels at least 2 Ø apart, never one ------------------------------------------------------------
@pytest.mark.parametrize("height", [30, 32, 35, 36, 38, 40, 44, 45, 50, 60, 100])
def test_dowels_never_touch_and_never_stand_alone(height):
    diameter, centres = dowel_row(0.0, height, 20.0)
    assert len(centres) >= 2
    assert all(b - a >= DOWEL_MIN_PITCH * diameter - 1e-9 for a, b in zip(centres, centres[1:]))
    assert centres[0] >= DOWEL_EDGE * diameter - 1e-9 and height - centres[-1] >= DOWEL_EDGE * diameter - 1e-9
    assert diameter <= 10                           # never larger than half the rail


def test_a_rail_keeps_its_dowel_size_where_two_fit():
    assert dowel_row(0.0, 100.0, 22.0) == (10, [15.0, 50.0, 85.0])     # the table apron as before
    assert dowel_row(0.0, 60.0, 18.0) == (8, [12.0, 48.0])


def test_a_rail_too_low_for_two_dowels_is_refused():
    assert min_dowel_rail() == 30
    with pytest.raises(ValueError, match="two dowels|iki kavela"):
        SolidFurniture(joint="dowel", stretchers="sides", stretcher_height=25)
    with pytest.raises(ValueError, match="two dowels|iki kavela"):
        PRESETS_BY_KEY["dining_chair_slats"].furniture(joint="dowel", stretcher_height=25)


@pytest.mark.parametrize("key", ["dining_chair_slats", "kitchen_chair_rails"])
def test_a_dowelled_chair_has_two_dowels_in_its_stretchers(key):
    spec = PRESETS_BY_KEY[key].furniture(joint="dowel")
    for joint in spec.joints():
        assert joint.kind != "dowel" or joint.count >= 2, joint.rail
    stretcher = next(j for j in spec.joints() if j.rail == "stretcher_left")
    assert (stretcher.thickness, stretcher.count) == (6, 2)          # 30 mm high: two Ø6 instead of one Ø10
    assert checks.joint_issues(spec) == []


def test_a_dowelled_35_mm_stretcher_gets_two_dowels_clear_of_each_other():
    spec = SolidFurniture(joint="dowel", stretchers="sides", stretcher_height=35)
    joint = next(j for j in spec.joints() if j.rail == "stretcher_left")
    holes = [c for c in spec.assembly().part("leg_fl").cuts if c.radius == joint.thickness / 2
             and joint.end.height_range[0] <= c.base[2] <= joint.end.height_range[1]]
    heights = sorted(c.base[2] for c in holes)
    assert len(heights) == 2 and heights[1] - heights[0] - joint.thickness >= joint.thickness - 1e-9


def test_a_stretcher_exception_too_low_for_two_dowels_is_blocked():
    spec = SolidFurniture(joint="dowel", stretchers="box", overrides=("stretcher_front/height=25",))
    state = exception_states(spec)[0]
    assert state.state == "blocked" and ("two dowels" in state.reason or "iki kavela" in state.reason)


# --- S-F2: the seat moves where it is free ---------------------------------------------------------------------
def test_a_chair_seat_is_fixed_at_the_back_and_moves_at_its_free_front_edge():
    spec = PRESETS_BY_KEY["dining_chair_slats"].furniture()
    fixing = seat_fixing(spec)
    f = frame(spec)
    assert fixing["fixed"] == "back" and fixing["fixed_y"] == f["y_back"] and fixing["slot_y"] < fixing["fixed_y"]
    value = figure(spec, OAK, "movement")
    assert value.ok and ("round holes at the back" in value.value or "arkada yuvarlak" in value.value)
    # The slots at the front take the seat's movement between the two screw lines.
    planks = [(p.body[0].bounds()[0][1], p.body[0].bounds()[1][1], OAK.movement) for p in spec.parts()
              if p.group == "seat"]
    travel = seat_travel(planks, fixing["slot_y"], fixing["fixed_y"])
    assert number(round(travel + 2 + 5, 1)) in value.value


@pytest.mark.parametrize("key", ["armchair_slats", "armchair_turned"])
def test_an_arm_chair_seat_is_held_at_the_front_and_leaves_room_at_the_back_legs(key):
    spec = PRESETS_BY_KEY[key].furniture()
    fixing = seat_fixing(spec)
    f = frame(spec)
    assert fixing["fixed"] == "front"
    planks = [(y0, y1, design_movement(spec.species)) for y0, y1 in
              [(p.body[0].bounds()[0][1], p.body[0].bounds()[1][1]) for p in spec.parts() if p.group == "seat"]]
    # Half the movement between the fixed screws and the back legs (made at a middle moisture content).
    need = seat_travel(planks, fixing["fixed_y"], f["y_back"]) / 2
    assert fixing["back_play"] >= need and fixing["back_play"] - need < 0.5 + 1e-9
    assert fixing["front_play"] >= SEAT_NOTCH_PLAY
    seat = [p for p in spec.parts() if p.group == "seat"]
    # Beside the back legs the seat stops short of their front faces by that room.
    wide = [b for p in seat for b in p.body if b.size[0] == spec.length]
    assert max(b.high[1] for b in wide) == pytest.approx(f["y_back"] - fixing["back_play"])
    assert all(need <= room + 1e-6 for _, room, need in seat_clearances(spec, OAK))
    assert figure(spec, OAK, "movement").ok and checks.joint_issues(spec) == []


def test_a_seat_of_a_wood_that_moves_more_than_the_model_knows_is_warned():
    spec = PRESETS_BY_KEY["armchair_slats"].furniture()
    restless = WoodSpecies("Meşe", 720, 0, 0.008, 11000)     # this computer's catalogue says oak moves twice as much
    warnings = checks.check_solid(spec, restless)
    assert "seat_movement" in codes(warnings)
    assert not figure(spec, restless, "movement").ok
    assert "seat_movement" not in codes(checks.check_solid(spec, OAK))


# --- S-F3: the checks follow the part exceptions ---------------------------------------------------------------
def test_top_sag_follows_aprons_made_lower_or_thinner():
    base = SolidFurniture(kind="table", length=2000, width=900, apron_height=100)
    low = replace(base, overrides=("apron_front/height=30", "apron_back/height=30"))
    assert checks.top_sag(low, OAK) == pytest.approx(checks.top_sag(replace(base, apron_height=30), OAK))
    assert "top_sag" in codes(checks.check_solid(low, OAK))
    thin = replace(base, overrides=("apron_front/thickness=18", "apron_back/thickness=18"))
    assert checks.top_sag(thin, OAK)[0] > checks.top_sag(base, OAK)[0]
    # One apron alone made lower: the worse of the two long aprons counts.
    one = replace(base, overrides=("apron_front/height=30",))
    assert checks.top_sag(one, OAK) == pytest.approx(checks.top_sag(low, OAK))


def test_slenderness_follows_stretchers_moved_by_an_exception():
    spec = SolidFurniture(kind="table", height=1000, leg_size=30, rail_thickness=20, apron_setback=3,
                          stretchers="sides", stretcher_elevation=420, stretcher_thickness=20, stretcher_height=30)
    moved = replace(spec, overrides=("stretcher_left/elevation=20", "stretcher_right/elevation=20"))
    rule = replace(spec, stretcher_elevation=20)
    assert checks.leg_slenderness(moved) == pytest.approx(checks.leg_slenderness(rule))
    assert "leg_slender" in codes(checks.check_solid(moved, OAK))
    # A leg made longer for levelling has a longer free length below its stretcher.
    longer = replace(spec, overrides=("leg_fl/length_offset=20",))
    assert checks.leg_slenderness(longer) > checks.leg_slenderness(spec)


def test_chair_and_trestle_slenderness_follow_their_stretchers():
    chair = PRESETS_BY_KEY["dining_chair_slats"].furniture()
    moved = replace(chair, overrides=("stretcher_left/elevation=40", "stretcher_right/elevation=40"))
    assert checks.leg_slenderness(moved) == pytest.approx(checks.leg_slenderness(replace(chair,
                                                                                        stretcher_elevation=40)))
    trestle = PRESETS_BY_KEY["trestle_wedged"].furniture()
    low = trestle.stretcher_elevation - 40
    moved = replace(trestle, overrides=(f"stretcher_middle/elevation={low}",))
    assert exception_states(moved)[0].state == "applied"
    assert checks.leg_slenderness(moved) == pytest.approx(checks.leg_slenderness(replace(trestle,
                                                                                        stretcher_elevation=low)))


# --- S-F4: a part's own wood in movement and sag -----------------------------------------------------------------
def test_top_planks_of_another_wood_move_and_bend_as_that_wood():
    cherry, beech = SPECIES["Kiraz"], SPECIES["Kayın"]
    spec = SolidFurniture(kind="table", length=1400, width=1000, plank_width=200, species="Kiraz")
    planks = replace(spec, overrides=tuple(f"top_{i}/species=Kayın" for i in range(1, spec.plank_count + 1)))
    others = {"Kayın": beech}
    assert checks.top_movement(planks, cherry, others) == pytest.approx(checks.top_movement(spec, beech))
    assert "wood_movement" in codes(checks.check_solid(planks, cherry, others))
    # Stiffer beech planks over cherry aprons: less sag than all cherry, more than all beech.
    sag = checks.top_sag(planks, cherry, others)[0]
    assert checks.top_sag(spec, beech)[0] < sag < checks.top_sag(spec, cherry)[0]
    # One plank alone of another wood moves by its own share.
    one = replace(spec, overrides=("top_1/species=Kayın",))
    whole = checks.top_movement(one, cherry, others)[0]
    assert whole == pytest.approx(cherry.seasonal_movement(800) + beech.seasonal_movement(200))


def test_the_chair_seat_movement_follows_its_planks_wood():
    chair = PRESETS_BY_KEY["dining_chair_slats"].furniture()
    beech = SPECIES["Kayın"]
    planks = replace(chair, overrides=tuple(f"seat_{i}/species=Kayın" for i in range(1, chair.plank_count + 1)))
    assert checks.top_movement(planks, OAK, {"Kayın": beech})[0] == pytest.approx(checks.top_movement(chair, beech)[0])


# --- S-F5: trestle slots sized for the wood of the top ----------------------------------------------------------
def test_trestle_slots_follow_the_top_planks_own_wood():
    spec = PRESETS_BY_KEY["trestle_wedged"].furniture()
    assert screw_points(spec) == [(152.0, 4.6), (330.0, 0.0), (520.0, 4.8), (698.0, 7.4)]      # oak, as before
    beech = replace(spec, overrides=tuple(f"top_{i}/species=Kayın" for i in range(1, spec.plank_count + 1)))
    fixed = next(y for y, slot in screw_points(beech) if not slot)
    for y, slot in screw_points(beech):
        if slot:
            assert slot == pytest.approx(round(SPECIES["Kayın"].seasonal_movement(abs(y - fixed)) + SLOT_MARGIN, 1))
    assert "slot_short" not in codes(checks.check_solid(beech, OAK, {"Kayın": SPECIES["Kayın"]}))


def test_a_wood_the_model_does_not_know_gets_generous_slots_and_the_check_says_when_more_is_needed():
    spec = PRESETS_BY_KEY["trestle_wedged"].furniture(species="Okaliptüs")
    assert design_movement("Okaliptüs") == UNKNOWN_MOVEMENT == max(s.movement for s in DEFAULT_SPECIES)
    fixed = next(y for y, slot in screw_points(spec) if not slot)
    far = max(screw_points(spec), key=lambda item: abs(item[0] - fixed))
    assert far[1] == pytest.approx(round(abs(far[0] - fixed) * UNKNOWN_MOVEMENT * 4 + SLOT_MARGIN, 1))
    known = WoodSpecies("Okaliptüs", 800, 0, 0.0040, 14000)          # less than the slots were cut for: fine
    assert "slot_short" not in codes(checks.check_solid(spec, known))
    restless = WoodSpecies("Okaliptüs", 800, 0, 0.0060, 14000)       # the user's catalogue value: more
    warning = next(w for w in checks.check_solid(spec, restless) if w.code == "slot_short")
    need = max(n for _, _, n in slot_needs(spec, restless))
    assert need == pytest.approx(round(abs(far[0] - fixed) * 0.006 * 4 + SLOT_MARGIN, 1))
    assert number(need + SCREW_HOLE) in warning.message
    assert not figure(spec, restless, "movement").ok
    # The same for a catalogue that changes a built-in wood on this computer.
    oak = WoodSpecies("Meşe", 720, 0, 0.0045, 11000)
    assert "slot_short" in codes(checks.check_solid(PRESETS_BY_KEY["trestle_wedged"].furniture(), oak))


# --- S-F6: stretcher exceptions on splayed legs stay in the legs -------------------------------------------------
@pytest.mark.parametrize("override", ["stretcher_left/elevation=60", "stretcher_left/elevation=400",
                                      "stretcher_left/height=120", "stretcher_left/thickness=16"])
def test_a_stretcher_moved_on_a_splayed_table_stays_in_its_legs(override):
    base = SolidFurniture(stretchers="sides", splay_x=8, splay_y=8, leg_size=60, end_overhang=120, overhang=100)
    spec = replace(base, overrides=(override,))
    assert exception_states(spec)[0].state == "applied"
    assert checks.joint_issues(spec) == []
    parts = {p.role: p for p in spec.parts()}
    for joint in spec.joints():
        if joint.rail != "stretcher_left":
            continue
        assert joint.walls[0] == pytest.approx(joint.walls[1], abs=1e-6)          # centred on the leg as the rule
        for tenon in joint.tenons:
            assert any(contains(cut, tenon) for cut in parts[joint.host].cuts)


# --- S-F7: an accepted spec always builds ------------------------------------------------------------------------
@pytest.mark.parametrize("values", [dict(leg_size=28), dict(leg_size=27),
                                    dict(kind="bench", length=1400, width=350, height=450, leg_size=29,
                                         stretchers="sides", stretcher_elevation=100)])
def test_legs_too_thin_for_their_joints_are_refused(values):
    with pytest.raises(ValueError, match="fit in the legs|ayaklara sığmıyor"):
        SolidFurniture(**values)


def test_every_accepted_spec_builds():
    for preset in SOLID_PRESETS:
        for size in range(20, 61, 3):
            for key in ("leg_size", "rail_thickness", "stretcher_height"):
                try:
                    spec = preset.furniture(**{key: size})
                except ValueError:
                    continue
                assert spec.parts(), (preset.key, key, size)


# --- S-F8: an arm's blank is as thick as its smaller side --------------------------------------------------------
def test_arm_blanks_are_bought_flat():
    spec = PRESETS_BY_KEY["armchair_slats"].furniture()
    arm = spec.assembly().part("arm_l")
    assert arm.blank == (558.4, spec.arm_width, spec.arm_thickness)
    assert stock.rough_size(arm.blank) == (608.4, 70.0, 40.0)
    rails = [p for p in spec.parts() if p.group in ("rail", "stretcher", "back", "arm")]
    assert all(p.blank[1] >= p.blank[2] for p in rails)


# --- S-F9: very wide single tenons are warned --------------------------------------------------------------------
def test_a_very_wide_single_tenon_is_warned():
    wide = SolidFurniture(kind="table", length=1800, width=900, height=1000, apron_height=300)
    warning = next(w for w in checks.check_solid(wide, OAK) if w.code == "wide_tenon")
    joint = next(j for j in wide.joints() if j.rail == "apron_front")
    assert joint.width > MAX_TENON_WIDTH
    assert number(OAK.seasonal_movement(joint.width), ".1f") in warning.message
    assert sum(w.code == "wide_tenon" for w in checks.check_solid(wide, OAK)) == 1       # one line for all four
    for preset in SOLID_PRESETS:
        assert "wide_tenon" not in codes(checks.check_solid(preset.furniture(), OAK)), preset.key


# --- S-F10: the tenon length setting applies where it is offered, else it is refused ------------------------------
def test_the_tenon_length_reaches_the_back_legs_of_a_chair():
    chair = PRESETS_BY_KEY["dining_chair_slats"].furniture()
    limit = chair.max_tenon_length()
    short = replace(chair, tenon_length=15)
    assert 15 <= limit
    lengths = {(j.rail, j.host): j.length for j in short.joints() if j.kind == "mortise_tenon"}
    assert lengths[("seat_rail_back", "back_leg_l")] == 15 and lengths[("seat_rail_left", "back_leg_l")] == 15
    assert lengths[("stretcher_left", "back_leg_l")] == 15
    with pytest.raises(ValueError, match="10–"):
        replace(chair, tenon_length=limit + 1)


def test_a_tenon_length_without_tenons_into_legs_is_refused():
    with pytest.raises(ValueError, match="(?i)trestle|sehpa"):
        PRESETS_BY_KEY["trestle_wedged"].furniture(tenon_length=500)
    with pytest.raises(ValueError, match="automatic|otomatiğe"):
        SolidFurniture(joint="dowel", tenon_length=20)


# --- S-F11: stock rows are named after what they hold ------------------------------------------------------------
def test_stock_rows_name_their_parts():
    rows = stock.group_stock(stock.stock_rows(PRESETS_BY_KEY["trestle_wedged"].furniture()))
    names = {r.part_name for r in rows if r.quantity == 2}
    assert {"Tabanlar", "Taşıyıcı kayıtlar", "Dikmeler"} <= names and "Sol Taban" not in names
    for key in ("dining_chair_slats", "armchair_slats", "kitchen_chair_rails", "farmhouse_table",
                "coffee_table_shelf"):
        rows = stock.group_stock(stock.stock_rows(PRESETS_BY_KEY[key].furniture()))
        assert len({r.part_name for r in rows}) == len(rows), (key, [r.part_name for r in rows])
    chair = {r.part_name for r in stock.group_stock(stock.stock_rows(PRESETS_BY_KEY["armchair_slats"].furniture()))}
    assert {"Ön ayaklar", "Sırt dikmeleri", "Sırt kayıtları", "Sırt çıtaları", "Kolçaklar"} <= chair
    table = {r.part_name for r in stock.group_stock(stock.stock_rows(SolidFurniture()))}
    assert {"Ayaklar", "Kuşaklar, ön ve arka", "Kuşaklar, sol ve sağ", "Tabla"} <= table


# --- S-F12: no open slot behind a chair seat ---------------------------------------------------------------------
@pytest.mark.parametrize("key", ["dining_chair_slats", "kitchen_chair_rails", "armchair_slats"])
def test_the_seat_runs_between_the_back_legs_over_the_back_rail(key):
    spec = PRESETS_BY_KEY[key].furniture()
    f = frame(spec)
    rail = spec.assembly().part("seat_rail_back")
    (_, rail_front, _), (_, rail_back, rail_top) = rail.bounds()
    seat = [p for p in spec.parts() if p.group == "seat"]
    back = max(seat, key=lambda p: p.bounds()[1][1])
    assert back.bounds()[1][1] == pytest.approx(rail_back)                 # flush with the rail's back face
    assert back.bounds()[0][2] == pytest.approx(rail_top)                  # resting on it
    # Between the back legs the seat is whole over the rail (its tongue), clear of the legs beside it.
    tongue = next(b for b in back.body if b.high[1] == pytest.approx(rail_back))
    assert tongue.low[0] == pytest.approx(f["x0"] + f["a"] + SEAT_NOTCH_PLAY)
    assert tongue.high[0] == pytest.approx(f["x1"] - f["a"] - SEAT_NOTCH_PLAY)
    assert tongue.low[1] <= rail_front and not back.cuts
    assert checks.joint_issues(spec) == []


# --- S-F13: one weight ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", ["dining_chair_slats", "farmhouse_table", "dining_table_4"])
def test_the_weight_of_the_checks_is_the_weight_of_the_stock_list(key):
    spec = PRESETS_BY_KEY[key].furniture()
    total = sum(t.weight for t in stock.totals(stock.stock_rows(spec), {OAK.name: OAK}))
    assert checks.weight(spec, OAK) == pytest.approx(total)


# --- S-F15: Scots pine -----------------------------------------------------------------------------------------------
def test_scots_pine_moves_as_scots_pine():
    assert SPECIES["Çam"].movement == 0.0029
    data = json.loads((Path(__file__).resolve().parents[1] / "mobilya" / "data" / "materials.json")
                      .read_text(encoding="utf-8"))
    assert next(s for s in data["species"] if s["name"] == "Çam")["movement"] == 0.0029


def test_the_figures_and_warnings_of_every_template_stay_consistent():
    """Every template still builds clean with its figures (the fixes changed no template into a warning)."""
    for preset in SOLID_PRESETS:
        spec = preset.furniture()
        species = SPECIES.get(spec.species, OAK)
        assert checks.check_solid(spec, species) == [], preset.key
        assert all(f.ok for f in checks.figures(spec, species)), preset.key
        assert not math.isnan(checks.weight(spec, species))
