"""Stage C: partitions and bays, corner units, open modules, worktops, grooved backs, fillers.

Geometry, part counts, holes and collisions, hardware, cut sizes and placement — without FreeCAD.
"""
from dataclasses import asdict, replace
import itertools
import math

import pytest

from mobilya.domain.cabinet import (
    BACK_GROOVE_DEPTH, BACK_GROOVE_PLAY, BACK_GROOVE_SETBACK, BACK_RAIL_HEIGHT, CONNECTORS, PARAMETERS,
    SHELF_BACK_PLAY, SHELF_FRONT_SETBACK, SHELF_PLAY, Cabinet, from_native, parse_list,
)
from mobilya.domain.checks import check
from mobilya.domain.drilling import (
    BIFOLD_EDGE, HINGE_STAGGER, MIN_WALL, SYSTEM_LINE, SYSTEM_PITCH, drilling_plan, face_view, hinge_positions,
    leg_positions,
)
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.domain.layout import continue_run, plan_rectangles, worktop_outline, worktop_pieces
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services.cutlist import from_model, from_project, worktop_rows
from mobilya.services.drilling_export import DrilledCabinet, face_dxf, read_dxf_entities
from mobilya.services.materials import load_catalog
from mobilya.services.project import analyze, footprint, next_position, turns_corner
from tests.helpers import ROOT_CATALOG, fake_model, model_at
from tests.test_cabinet_features import inside_envelope, overlapping

BASE = dict(height=820, depth=560, plinth_height=100)


def parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def holes(cabinet, purpose=None, role=None, elevation=0.0):
    return [h for h in drilling_plan(cabinet, elevation).holes
            if (purpose is None or h.purpose == purpose) and (role is None or h.role == role)]


def quantities(cabinet):
    return {item.key: item.quantity for item in hardware(cabinet)}


def meeting(cabinet):
    """Pairs of holes on the two faces of a board that overlap and run into each other."""
    plan = drilling_plan(cabinet)
    by_part = {p.role: p for p in cabinet.parts()}
    found = []
    for role in plan.roles():
        part = by_part[role]
        axis = part.thickness_axis
        index = "XYZ".index(axis)
        plane = [i for i in range(3) if i != index]
        own = [h for h in plan.for_role(role) if h.face[0] == axis and not h.angled]
        for a, b in itertools.combinations(own, 2):
            if a.face == b.face:
                continue
            gap = math.dist([a.origin[i] for i in plane], [b.origin[i] for i in plane])
            if gap < (max(a.diameter, a.counter_diameter) + max(b.diameter, b.counter_diameter)) / 2 and \
                    (a.through or b.through or a.depth + b.depth > part.size[index] - MIN_WALL):
                found.append((role, a.purpose, b.purpose, a.origin, b.origin))
    return found


# --- partitions and bays -------------------------------------------------------------------------
def test_equal_bays_split_the_inside_between_partitions():
    cabinet = Cabinet(width=1200, height=2000, depth=580, plinth_height=80, partition_count=2, shelf_count=3)
    p = parts(cabinet)
    clear = (1200 - 4 * 18) / 3
    assert cabinet.bay_clear_widths() == pytest.approx([clear] * 3)
    assert p["partition_1"].position == pytest.approx((18 + clear, 0, 80 + 18))
    assert p["partition_2"].position[0] == pytest.approx(18 + 2 * clear + 18)
    # Partitions stand between the bottom and the top, as deep as the sides.
    assert p["partition_1"].size == pytest.approx((18, 572, 2000 - 80 - 36))
    shelves = [s for s in cabinet.parts() if s.group == "shelf"]
    assert len(shelves) == 9 and [s.bay for s in shelves] == [0, 0, 0, 1, 1, 1, 2, 2, 2]
    assert all(s.size[0] == pytest.approx(clear - 2 * SHELF_PLAY) for s in shelves)     # on pins: with play
    # Same shelf heights in every bay; every bay counts its own shelves.
    assert [s.role for s in shelves][:4] == ["shelf_b1_01", "shelf_b1_02", "shelf_b1_03", "shelf_b2_01"]
    assert {round(s.position[2], 3) for s in shelves[:3]} == {round(s.position[2], 3) for s in shelves[6:]}
    assert overlapping(cabinet.parts()) == []
    inside_envelope(cabinet)


def test_given_bay_widths_leave_the_rest_to_the_last_bay():
    cabinet = Cabinet(width=1500, partition_count=2, bay_widths=(400, 500), door_count=1)
    assert cabinet.bay_clear_widths() == pytest.approx([400, 500, 1500 - 4 * 18 - 900])
    p = parts(cabinet)
    assert p["partition_1"].position[0] == pytest.approx(18 + 400)
    assert p["partition_2"].position[0] == pytest.approx(18 + 400 + 18 + 500)
    # Doors share each partition on its centre line, 3 mm apart.
    doors = sorted((d for d in cabinet.parts() if d.group == "front"), key=lambda d: d.position[0])
    centre = p["partition_1"].position[0] + 9
    assert doors[0].position[0] + doors[0].size[0] == pytest.approx(centre - 1.5)
    assert doors[1].position[0] == pytest.approx(centre + 1.5)


@pytest.mark.parametrize("value", ["400;500", "400; 500", [400, 500], (400.0, 500.0)])
def test_bay_lists_are_read_from_text_or_numbers(value):
    assert parse_list(value) == (400, 500)
    assert Cabinet(width=1500, partition_count=2, bay_widths=value).bay_widths == (400, 500)


@pytest.mark.parametrize("kwargs, message", [
    (dict(partition_count=5), "Ara dikme sayısı"),
    (dict(partition_count=1, door_count=3), "0, 1 veya 2"),
    (dict(partition_count=2, bay_widths=(400,)), "her bölme için"),
    (dict(partition_count=1, bay_shelves=(1, 2, 3)), "2 bölmenin her biri"),
    (dict(width=300, partition_count=2), "çok dar"),
    (dict(width=1000, partition_count=1, bay_widths=(50,)), "en az"),
    (dict(width=1000, partition_count=1, bay_widths=(900,)), "çok dar"),
    (dict(partition_count=1, bay_widths="a;b"), ";"),
])
def test_impossible_bays_are_refused(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Cabinet(**{"width": 1200, **kwargs})


def test_shelves_can_differ_per_bay():
    cabinet = Cabinet(width=1000, height=2000, partition_count=1, bay_shelves=(1, 5), door_count=1)
    shelves = [s for s in cabinet.parts() if s.group == "shelf"]
    assert [s.bay for s in shelves] == [0, 1, 1, 1, 1, 1]
    gap_left = shelves[0].position[2] - 18
    gap_right = shelves[1].position[2] - 18
    assert gap_left == pytest.approx((2000 - 36 - 18) / 2) and gap_right == pytest.approx((2000 - 36 - 5 * 18) / 6)
    assert cabinet.shelf_gap == pytest.approx(gap_right)
    # Pins only where each bay has its shelves; the left side carries bay 1, the right side bay 2.
    left = {h.origin[2] for h in holes(cabinet, "shelf_pin", "left")}
    right = {h.origin[2] for h in holes(cabinet, "shelf_pin", "right")}
    assert len(left) == 1 and len(right) == 5


def test_doors_and_drawers_repeat_in_every_bay():
    cabinet = Cabinet(width=1000, partition_count=1, drawer_count=1, drawer_height=170, drawer_position="top",
                      door_count=1, shelf_count=1, **BASE)
    p = parts(cabinet)
    assert {"divider", "divider_2", "door_b1_1", "door_b2_1", "drawer_b1_1_face", "drawer_b2_1_face"} <= set(p)
    assert cabinet.total_doors == 2 and cabinet.total_drawers == 2
    # Each drawer box runs between its bay's uprights with the slide clearance.
    partition = p["partition_1"]
    assert p["drawer_b1_1_side_r"].position[0] + 16 == pytest.approx(partition.position[0] - 12.5)
    assert p["drawer_b2_1_side_l"].position[0] == pytest.approx(partition.position[0] + 18 + 12.5)
    # One door per bay: the pair opens like a double door.
    assert [leaf.hinge_side for leaf in cabinet.door_leaves()] == ["left", "right"]
    assert [cabinet.hinge_upright(leaf) for leaf in cabinet.door_leaves()] == ["left", "right"]
    assert overlapping(cabinet.parts()) == []
    q = quantities(cabinet)
    assert q["slide_500"] == 2 and q["door_bumper"] == 2 * 4


def test_two_doors_per_bay_hinge_on_the_partition_with_staggered_plates():
    cabinet = Cabinet(width=1200, height=2000, depth=580, plinth_height=80, partition_count=1, door_count=2,
                      shelf_count=4)
    leaves = cabinet.door_leaves()
    assert [leaf.hinge_side for leaf in leaves] == ["left", "right", "left", "right"]
    assert [cabinet.hinge_upright(leaf) for leaf in leaves] == ["left", "partition_1", "partition_1", "right"]
    plates = holes(cabinet, "hinge_plate", "partition_1")
    assert {h.face for h in plates} == {"X-", "X+"}
    cups = {leaf.role: sorted(h.origin[2] for h in holes(cabinet, "hinge_cup", leaf.role)) for leaf in leaves}
    height = leaves[0].size[2]
    assert cups["door_b1_2"] == hinge_positions(height)
    # Staggered, except where a hinge moves off a shelf (it then stays clear of door 2's plates anyway).
    staggered = hinge_positions(height, staggered=True)
    assert cups["door_b2_1"][0] == staggered[0] and cups["door_b2_1"][-1] == staggered[-1]
    assert len(cups["door_b2_1"]) == len(staggered)
    assert cups["door_b2_1"][0] == pytest.approx(cups["door_b1_2"][0] + HINGE_STAGGER)
    assert meeting(cabinet) == []
    assert not [i for i in drilling_plan(cabinet).issues if i.code in ("collision", "meet", "hinge_mount")]


@pytest.mark.parametrize("connector", CONNECTORS)
@pytest.mark.parametrize("support", ["pins", "fixed"])
def test_holes_never_meet_inside_a_partition(connector, support):
    for spec in (Cabinet(width=1200, height=2000, depth=580, plinth_height=80, partition_count=2, door_count=2,
                         shelf_count=4),
                 Cabinet(width=1000, partition_count=1, drawer_count=2, drawer_height=170, door_count=1,
                         shelf_count=1, **BASE),
                 Cabinet(width=1000, height=800, partition_count=1, drawer_count=3, shelf_count=0),
                 Cabinet(width=1000, height=2000, partition_count=1, bay_shelves=(1, 5), door_count=1)):
        cabinet = replace(spec, connector=connector, shelf_support=support)
        assert meeting(cabinet) == [], connector
        codes = {i.code for i in drilling_plan(cabinet).issues}
        assert not codes & {"collision", "meet", "outside"}, codes


def test_partitions_are_jointed_to_the_bottom_and_top():
    cabinet = Cabinet(width=1000, partition_count=1, shelf_count=0)
    bolts = holes(cabinet, "cam_bolt")
    assert {h.role for h in bolts} >= {"bottom", "top"}
    # Two Minifix at each end of the partition: bolts in the top face of the bottom, the underside of the top.
    assert sum(1 for h in bolts if h.joint.startswith("partition_1-bottom")) == 2
    assert sum(1 for h in bolts if h.joint.startswith("partition_1-top")) == 2
    assert {h.face for h in bolts if h.joint.startswith("partition_1-bottom")} == {"Z+"}
    channels = holes(cabinet, "cam_channel", "partition_1")
    assert {h.face for h in channels} == {"Z-", "Z+"}
    assert all(h.origin[0] == 9 for h in channels)                       # in the middle of the board
    assert quantities(cabinet)["minifix15"] == 4 * 2 + 4


def test_shelf_pins_at_the_same_height_are_drilled_through_the_partition():
    cabinet = Cabinet(width=1200, partition_count=1, shelf_count=2, door_count=0)
    pins = [h for h in holes(cabinet, role="partition_1") if h.purpose.startswith("shelf_pin")]
    # One hole through the board serves both bays: drilled from one face only.
    assert pins and all(h.through and h.depth == 18 for h in pins)
    assert len({h.face for h in pins}) == 1
    assert len(pins) == len([h for h in holes(cabinet, role="left") if h.purpose.startswith("shelf_pin")])
    assert any("boydan boya delinir" in n for n in drilling_notes(cabinet))


def test_confirmat_is_replaced_by_dowels_at_a_partition():
    cabinet = Cabinet(width=1200, partition_count=1, shelf_count=2, shelf_support="fixed", connector="confirmat")
    at_partition = [h for h in holes(cabinet) if "-partition_1-" in h.joint]
    assert at_partition and {h.purpose for h in at_partition} == {"dowel_edge", "dowel_face"}
    codes = [i.code for i in drilling_plan(cabinet).issues]
    assert "confirmat_partition" in codes
    assert not [w for w in check(cabinet) if w.code == "drill_confirmat_partition"]


def test_slides_on_the_right_face_of_a_partition_move_one_pitch():
    cabinet = Cabinet(width=1000, height=800, partition_count=1, drawer_count=2, shelf_count=0)
    left_face = sorted({h.origin[1] for h in holes(cabinet, "slide_carcass", "partition_1") if h.face == "X-"})
    right_face = sorted({h.origin[1] for h in holes(cabinet, "slide_carcass", "partition_1") if h.face == "X+"})
    assert left_face[0] == SYSTEM_LINE and right_face[0] == SYSTEM_LINE + SYSTEM_PITCH
    assert right_face[-1] == left_face[-1] - SYSTEM_PITCH


# --- backs -------------------------------------------------------------------------------------
def test_grooved_back_sits_in_grooves_set_in_from_the_rear():
    cabinet = Cabinet(back_type="groove", door_count=2, shelf_count=2, plinth_height=100, height=820,
                      top_mount="inside")         # a top over the sides: test_workshop_fixes
    p = parts(cabinet)
    insert = BACK_GROOVE_DEPTH - BACK_GROOVE_PLAY
    back = p["back"]
    assert back.size == pytest.approx((800 - 36 + 2 * insert, 8, 820 - 100 - 36 + 2 * insert))
    assert back.position == pytest.approx((18 - insert, 560 - BACK_GROOVE_SETBACK - 8, 100 + 18 - insert))
    # Sides, bottom and top run to the rear edge; the inside stops in front of the back panel.
    assert p["left"].size[1] == p["bottom"].size[1] == 560
    assert p["shelf_01"].size[1] == pytest.approx(560 - BACK_GROOVE_SETBACK - 8 - SHELF_BACK_PLAY)
    plan = drilling_plan(cabinet)
    assert {(g.role, g.face) for g in plan.grooves} == {("left", "X+"), ("right", "X-"), ("bottom", "Z+"),
                                                       ("top", "Z-")}
    groove = plan.grooves_for("left")[0]
    assert groove.depth == BACK_GROOVE_DEPTH and groove.width == 8.5
    assert overlapping(cabinet.parts()) == []
    q = quantities(cabinet)
    assert "back_screw_3.5x16" not in q
    assert any("kanal açın" in n for n in drilling_notes(cabinet))


def test_grooves_appear_in_face_views_and_the_cnc_files():
    cabinet = Cabinet(back_type="groove", shelf_count=1, top_mount="inside")
    plan = drilling_plan(cabinet)
    part = parts(cabinet)["top"]
    view = next(v for v in plan.face_views("top") if v.face == "Z-")
    assert len(view.grooves) == 1
    u0, v0, u1, v1, groove = view.grooves[0]
    assert u1 - u0 == pytest.approx(part.size[0]) and v1 - v0 == pytest.approx(8.5)
    entities = read_dxf_entities(face_dxf(view))
    assert sum(1 for e in entities if e["8"] == "GROOVE_W8_5_Z8") == 4
    entry = DrilledCabinet.of("Oluklu", cabinet)
    assert "bottom" in entry.plan.roles()


def test_open_back_has_a_rail_per_bay_and_banded_back_edges():
    cabinet = Cabinet(width=1200, height=1800, depth=350, back_type="none", partition_count=2, shelf_count=4,
                      shelf_support="fixed")
    p = parts(cabinet)
    assert "back" not in p and {"back_rail", "back_rail_2", "back_rail_3"} <= set(p)
    rail = p["back_rail_2"]
    assert rail.size == pytest.approx((cabinet.bay_clear_widths()[1], 18, BACK_RAIL_HEIGHT))
    assert rail.position[1] == 350 - 18 and rail.position[2] == pytest.approx(1800 - 18 - BACK_RAIL_HEIGHT)
    assert p["left"].band_counts == (2, 0) and p["shelf_b1_01"].band_counts == (2, 0)
    assert p["shelf_b1_01"].size[1] == 350 - 18 and p["partition_1"].size[1] == 350
    assert overlapping(cabinet.parts()) == []
    assert quantities(cabinet).get("back_screw_3.5x16") is None
    assert not [w for w in check(cabinet) if w.code == "open_back"]
    assert [w.code for w in check(replace(cabinet, shelf_support="pins"))].count("open_back") == 1


def test_back_type_changes_the_drawer_slide_depth():
    drawers = dict(width=600, height=720, shelf_count=0, drawer_count=3)
    assert Cabinet(**drawers).drawer_slide_length_resolved == 500                       # 560 − 8 − 10
    assert Cabinet(**drawers, back_type="groove").drawer_slide_length_resolved == 500   # 560 − 18 − 8 − 10
    assert Cabinet(**drawers, depth=530, back_type="groove").drawer_slide_length_resolved == 450


# --- corner units --------------------------------------------------------------------------------
@pytest.mark.parametrize("side", ["right", "left"])
def test_l_corner_is_built_from_rectangular_boards(side):
    cabinet = PRESETS_BY_KEY["corner_base"].cabinet(corner_side=side)
    p = parts(cabinet)
    end_side = "left" if side == "right" else "right"
    assert {end_side, "corner_end", "bottom", "bottom_b", "top", "top_b", "back", "back_b", "plinth", "plinth_b",
            "shelf_01", "shelf_01_b", "shelf_01_cleat", "door_1", "door_2"} == set(p)
    assert overlapping(cabinet.parts()) == []
    inside_envelope(cabinet)
    # Cut sizes: arm A boards reach the second back; arm B boards from the end panel to arm A's front line.
    assert p["bottom"].cut_dimensions == (900 - 18 - 8, 560 - 8, 18)
    assert p["bottom_b"].cut_dimensions == (560 - 8, 900 - 560 - 18, 18)
    door_b = p["door_2"]
    assert door_b.thickness_axis == "X" and door_b.size[1] == pytest.approx(900 - 560 - 18 - 4.5)
    # The second door stands in the second arm's front plane, its corner end clear of door 1.
    x_front = 900 - 560 if side == "right" else 560
    assert (door_b.position[0] + 18 if side == "right" else door_b.position[0]) == pytest.approx(x_front)
    assert door_b.position[1] + door_b.size[1] == pytest.approx(-18 - 3)
    if side == "left":
        mirrored = parts(PRESETS_BY_KEY["corner_base"].cabinet())
        for role, part in p.items():
            twin = mirrored["left" if role == "right" else role]
            assert part.size == twin.size, role
            assert part.position[0] == pytest.approx(900 - twin.position[0] - twin.size[0]), role


@pytest.mark.parametrize("side", ["right", "left"])
def test_l_corner_doors_fold_with_a_handle_on_the_second_door(side):
    cabinet = PRESETS_BY_KEY["corner_base"].cabinet(corner_side=side)
    leaves = cabinet.door_leaves()
    assert [leaf.bifold for leaf in leaves] == [False, True]
    assert leaves[0].hinge_side == ("left" if side == "right" else "right")
    cups = holes(cabinet, "bifold_cup")
    door = parts(cabinet)["door_2"]
    inner = "X+" if side == "right" else "X-"
    assert len(cups) == 2 and {h.face for h in cups} == {inner}
    assert all(h.origin[1] == pytest.approx(door.size[1] - BIFOLD_EDGE) for h in cups)
    handle = holes(cabinet, "handle")
    assert {h.role for h in handle} == {"door_2"} and {h.face for h in handle} == {inner}
    (bar,) = [f for f in fittings(cabinet) if f.kind == "bar"]
    low, high = bar.bounds()
    # The bar stands out of door 2's visible face (into the room, away from the carcass).
    if side == "right":
        assert high[0] <= door.position[0] + 1e-6 and low[0] < door.position[0] - 20
    else:
        assert low[0] >= door.position[0] + 18 - 1e-6
    q = quantities(cabinet)
    assert q["hinge_bifold"] == 2 and q["hinge_35_full_overlay"] == 2 and q["hinge_screw_3.5x16"] == 12
    assert q["euro_screw_6.3x13"] == 4          # 2 plates on the 37 line: Euro screws in their Ø5 holes
    assert q["back_nail"] == math.ceil((2 * (900 + 720) + 2 * (900 + 720)) / 100)      # the back nailed on


def test_l_corner_boards_are_doweled_edge_to_edge_and_stand_on_legs_under_both_arms():
    cabinet = PRESETS_BY_KEY["corner_base"].cabinet(plinth_height=20, base_type="levellers")
    dowels = [h for h in holes(cabinet, "dowel_edge") if h.joint.startswith(("bottom-bottom_b", "top-top_b"))]
    assert {(h.role, h.face) for h in dowels} == {("bottom", "Y-"), ("bottom_b", "Y+"), ("top", "Y-"),
                                                 ("top_b", "Y+")}
    points = leg_positions(cabinet)
    inserts = holes(cabinet, "leveller_insert")
    assert len(inserts) == len(points) and {h.role for h in inserts} == {"bottom", "bottom_b"}
    hosts = {f.host for f in fittings(cabinet) if f.group == "base"}
    assert hosts == {"bottom", "bottom_b"}
    assert not [i for i in drilling_plan(cabinet).issues if i.code in ("collision", "meet", "outside")]


@pytest.mark.parametrize("kwargs, message", [
    (dict(drawer_count=2, drawer_height=170), "ara dikme ve çekmece"),
    (dict(partition_count=1), "ara dikme ve çekmece"),
    (dict(door_overlay="inset"), "bindirmeli"),
    (dict(door_count=1), "katlanır kapağı"),
    (dict(door_style="framed"), "düz kapak"),
    (dict(handle_type="push"), "düz kapak"),
    (dict(back_type="groove"), "vidalanır"),
    (dict(filler_left=50), "dolgusu olmaz"),
    (dict(corner_width=600), "en az"),
])
def test_l_corner_refuses_what_it_cannot_build(kwargs, message):
    with pytest.raises(ValueError, match=message):
        PRESETS_BY_KEY["corner_base"].cabinet(**kwargs)


@pytest.mark.parametrize("side", ["left", "right"])
def test_blind_corner_has_a_blind_panel_a_filler_and_a_door_away_from_the_corner(side):
    cabinet = PRESETS_BY_KEY["blind_corner_base"].cabinet(corner_side=side)
    p = parts(cabinet)
    blind, filler, door = p["blind_panel"], p["corner_filler"], p["door_1"]
    assert blind.group == "front" and filler.group == "filler" and filler.thickness_axis == "X"
    assert blind.size[0] == pytest.approx(578 - 3) and filler.size[1] == 50
    if side == "left":
        assert blind.position[0] == pytest.approx(1.5) and door.position[0] == pytest.approx(578 + 1.5)
        assert filler.position[0] + 18 == pytest.approx(578)
    else:
        assert blind.position[0] + blind.size[0] == pytest.approx(1100 - 1.5)
        assert door.position[0] + door.size[0] == pytest.approx(1100 - 578 - 1.5)
        assert filler.position[0] == pytest.approx(1100 - 578)
    assert filler.position[1] == pytest.approx(-18 - 50)
    (leaf,) = cabinet.door_leaves()
    assert leaf.hinge_side == ("right" if side == "left" else "left")
    assert cabinet.hinge_upright(leaf) == leaf.hinge_side
    assert overlapping(cabinet.parts()) == []
    inside_envelope(cabinet)
    assert quantities(cabinet)["corner_bracket"] == 6


def test_blind_corner_door_side_is_set_by_the_corner_and_its_limits():
    assert Cabinet(width=1100, corner_type="blind", corner_side="left", hinge_side="left", door_count=1).hinge_side \
        == "right"
    with pytest.raises(ValueError, match="bir kapağı olur"):
        Cabinet(width=1100, corner_type="blind", door_count=2)
    with pytest.raises(ValueError, match="en az"):
        Cabinet(width=650, corner_type="blind", blind_width=578, door_count=1)
    with pytest.raises(ValueError, match="duvar dolgusu"):
        Cabinet(width=1100, corner_type="blind", corner_side="left", filler_left=40)


# --- fillers ------------------------------------------------------------------------------------
def test_fillers_stand_in_the_door_line_on_cleats_screwed_from_inside():
    cabinet = Cabinet(width=600, door_count=1, filler_left=50, filler_right=30, filler_top=150, **BASE)
    p = parts(cabinet)
    assert p["filler_left"].position == pytest.approx((-50, -18, 100)) and p["filler_left"].size == (50, 18, 720)
    assert p["filler_right"].position[0] == 600 and p["filler_right"].size[0] == 30
    assert p["filler_top"].position == pytest.approx((-50, -18, 820))
    assert p["filler_top"].size == pytest.approx((680, 18, 150))
    assert p["filler_left_cleat"].position == pytest.approx((-50, 0, 100))
    assert p["filler_top_cleat"].size == pytest.approx((600, 18, 150))
    assert overlapping(cabinet.parts()) == []
    inside_envelope(cabinet)
    screws = holes(cabinet, "filler_screw")
    assert {h.role for h in screws} == {"left", "right", "top"} and all(h.through for h in screws)
    assert {h.face for h in screws if h.role == "left"} == {"X+"}     # countersunk inside the cabinet
    assert quantities(cabinet)["filler_screw_4x40"] == len(screws)
    assert footprint(model_at(cabinet, x=50)) == (0, 680, 0, 820)
    assert cabinet.extent()[0] == (-50, -18, 0) and cabinet.extent()[1] == (630, 560, 970)


@pytest.mark.parametrize("value", [5, 301])
def test_filler_widths_out_of_range_are_refused(value):
    with pytest.raises(ValueError, match="Dolgu parçası"):
        Cabinet(filler_left=value)


# --- placement and worktops -----------------------------------------------------------------------
def placed(specs, elevation=0.0):
    models = []
    for index, spec in enumerate(specs):
        placement = next_position(models, spec, elevation)
        model = fake_model(spec, f"D{index + 1}")
        model.update(name=f"D{index + 1}", part_count=len(model["parts"]), placement=placement)
        models.append(model)
    return models


def test_next_position_counts_fillers_and_keeps_bands_apart():
    base = Cabinet(width=600, door_count=1, filler_left=40, **BASE)
    models = placed([base, Cabinet(width=600, door_count=1, filler_right=30, **BASE)])
    assert [m["placement"]["x"] for m in models] == [40, 640]
    assert next_position(models, Cabinet(width=600, **BASE))["x"] == 1270
    assert next_position(models, Cabinet(width=600, height=720, depth=320), 1450)["x"] == 0
    assert not turns_corner(models, Cabinet(width=600, **BASE))


def test_run_turns_along_the_other_wall_after_an_l_corner():
    corner = PRESETS_BY_KEY["corner_base"].cabinet()
    models = placed([Cabinet(width=600, door_count=1, **BASE), corner, Cabinet(width=600, door_count=1, **BASE),
                     Cabinet(width=450, door_count=1, filler_left=20, **BASE)])
    after, last = models[2]["placement"], models[3]["placement"]
    assert after == {"x": 600 + 900 - 560, "y": 560 - 900, "z": 0.0, "rotation": 270.0}
    assert last["rotation"] == 270 and last["x"] == after["x"] and last["y"] == pytest.approx(after["y"] - 600 - 20)
    rectangles = [r for m in models for r in plan_rectangles(m)]
    for (i, a), (j, b) in itertools.combinations(enumerate(rectangles), 2):
        assert min(a[1], b[1]) - max(a[0], b[0]) <= 1e-6 or min(a[3], b[3]) - max(a[2], b[2]) <= 1e-6, (i, j)
    # The cabinets after the corner stand with their backs on the right-hand wall.
    wall = 600 + 900
    for model in models[2:]:
        assert max(r[1] for r in plan_rectangles(model)) == pytest.approx(wall)
    assert continue_run(models[:1], corner) is None


def test_a_second_corner_turns_the_run_again_into_a_u():
    corner = PRESETS_BY_KEY["corner_base"].cabinet()
    base = Cabinet(width=600, door_count=1, **BASE)
    models = placed([base, corner, base, corner, base])
    assert [m["placement"]["rotation"] for m in models] == [0, 0, 270, 270, 180]
    second, last = models[3]["placement"], models[4]["placement"]
    # The second corner stands at the end of the right-hand run; the last cabinet backs onto the third wall.
    assert second == {"x": 1500 - 560, "y": 560 - 900 - 600, "z": 0.0, "rotation": 270.0}
    assert last["y"] == pytest.approx(second["y"] - 900 + 560)
    rectangles = [r for m in models for r in plan_rectangles(m)]
    for (i, a), (j, b) in itertools.combinations(enumerate(rectangles), 2):
        assert min(a[1], b[1]) - max(a[0], b[0]) <= 1e-6 or min(a[3], b[3]) - max(a[2], b[2]) <= 1e-6, (i, j)


def test_run_turns_in_front_of_a_blind_corner_filler():
    corner = PRESETS_BY_KEY["blind_corner_base"].cabinet(corner_side="right")
    models = placed([corner, Cabinet(width=600, door_count=1, **BASE)])
    assert models[1]["placement"] == {"x": 1100 - 560, "y": -18 - 50, "z": 0.0, "rotation": 270.0}
    filler = plan_rectangles(models[0])[1]
    cabinet = plan_rectangles(models[1])[0]
    assert cabinet[3] == pytest.approx(filler[2])          # the next cabinet starts where the filler ends


def test_worktop_covers_a_straight_run_in_one_piece_with_fillers():
    worktop = dict(worktop_thickness=38)
    models = placed([Cabinet(width=600, door_count=1, filler_left=50, **BASE, **worktop),
                     Cabinet(width=800, drawer_count=3, shelf_count=0, **BASE, **worktop),
                     Cabinet(width=600, door_count=1, **BASE)])                       # no worktop: not covered
    (piece,) = worktop_pieces(models)
    assert (piece.x0, piece.x1) == pytest.approx((0, 50 + 600 + 800))
    assert (piece.y0, piece.y1) == pytest.approx((-18 - 20, 560))
    assert piece.z == 820 and piece.thickness == 38 and piece.axis == "X"
    assert piece.length == 1450 and piece.width == 598 and piece.cabinets == ("D1", "D2")
    (row,) = worktop_rows([{"role": piece.role, "label": piece.label, "size_mm": list(piece.size),
                            "material": piece.material, "axis": piece.axis, "cabinets": list(piece.cabinets)}])
    assert (row.length, row.width, row.thickness, row.grain) == (1450, 598, 38, "length")
    assert row.group == "worktop" and row.band_meters == 0


def test_worktop_splits_where_height_material_or_depth_change():
    a = Cabinet(width=600, door_count=1, worktop_thickness=38, **BASE)
    models = placed([a, replace(a, worktop_material="Granit"), replace(a, depth=600), replace(a, height=900)])
    assert len(worktop_pieces(models)) == 4


def test_worktop_turns_the_corner_with_a_butt_joint():
    worktop = dict(worktop_thickness=38)
    corner = PRESETS_BY_KEY["corner_base"].cabinet(**worktop)
    models = placed([Cabinet(width=600, door_count=1, **BASE, **worktop), corner,
                     Cabinet(width=600, door_count=1, **BASE, **worktop),
                     Cabinet(width=400, door_count=1, **BASE, **worktop)])
    along_x, along_y = sorted(worktop_pieces(models), key=lambda p: p.axis)
    assert (along_x.x0, along_x.x1, along_x.y0, along_x.y1) == pytest.approx((0, 1500, -38, 560))
    # Along the right-hand wall: from the corner piece's front edge to the end of the last cabinet.
    assert (along_y.x0, along_y.x1) == pytest.approx((1500 - 560 - 38, 1500))
    assert along_y.y1 == pytest.approx(along_x.y0)
    assert along_y.y0 == pytest.approx(560 - 900 - 600 - 400)
    assert along_y.cabinets == (corner and "D2", "D3", "D4")


def test_worktop_meets_a_blind_corner_across_the_filler_gap():
    worktop = dict(worktop_thickness=38)
    corner = PRESETS_BY_KEY["blind_corner_base"].cabinet(corner_side="right", **worktop)
    models = placed([corner, Cabinet(width=600, door_count=1, **BASE, **worktop)])
    along_x, along_y = sorted(worktop_pieces(models), key=lambda p: p.axis)
    assert along_y.y1 == pytest.approx(along_x.y0)          # closed over the 50 mm filler
    assert along_y.x1 == pytest.approx(1100)


def test_worktop_outline_of_rotated_and_l_cabinets():
    corner = PRESETS_BY_KEY["corner_base"].cabinet(worktop_thickness=30, worktop_overhang=10)
    rects = worktop_outline(corner)
    assert rects == [(0.0, 900, -28.0, 560, "X"), (900 - 560 - 28, 900, 560 - 900, -28.0, "Y")]
    mirrored = worktop_outline(replace(corner, corner_side="left"))
    assert mirrored[1][:2] == (0.0, 560 + 28)
    model = model_at(Cabinet(width=600, worktop_thickness=38, **BASE))
    model["placement"]["rotation"] = 90.0
    (piece,) = worktop_pieces([model])
    assert piece.axis == "Y" and piece.size == pytest.approx((598, 600, 38))


def test_project_analysis_nests_worktops_on_slabs_and_prices_them():
    catalog = load_catalog(ROOT_CATALOG)
    models = placed([Cabinet(width=600, door_count=1, worktop_thickness=38, **BASE)] * 3)
    analysis = analyze(models, catalog)
    rows = [r for r in analysis.rows if r.group == "worktop"]
    assert len(rows) == 1 and rows[0].length == 1800
    assert analysis.nesting.sheet_counts()[("Laminat Tezgah", 38.0)] == 1
    assert any(line.key == ("sheet", "Laminat Tezgah", 38.0) for line in analysis.cost.lines)
    assert len(from_project(models, [])) == sum(len(Cabinet(**m["parameters"]).parts()) for m in models)
    assert quantities(Cabinet(width=600, worktop_thickness=38, **BASE))["worktop_screw_4x40"] == 4
    assert quantities(Cabinet(width=1000, worktop_thickness=38, **BASE))["worktop_screw_4x40"] == 6


# --- native round trip, templates, checks ---------------------------------------------------------
def test_stage_c_values_round_trip_through_native_properties():
    spec = Cabinet(width=1500, partition_count=2, bay_widths=(400, 500.5), bay_shelves=(1, 2, 3), door_count=1,
                   back_type="groove", filler_left=40, filler_right=60, worktop_thickness=38,
                   worktop_material="Granit")
    native = spec.native_values()
    assert native["BayWidths"] == "400;500.5" and native["BayShelves"] == "1;2;3"
    assert PARAMETERS["bay_widths"] == ("BayWidths", "list")
    assert from_native(native) == spec


def test_older_files_without_stage_c_properties_get_the_old_cabinet():
    stage_b = Cabinet(door_count=1, shelf_count=2, plinth_height=100)
    native = {prop: value for prop, value in stage_b.native_values().items()
              if prop not in {p for f, (p, _) in PARAMETERS.items() if f in (
                  "partition_count", "bay_widths", "bay_shelves", "back_type", "corner_type", "corner_side",
                  "corner_width", "blind_width", "corner_filler", "filler_left", "filler_right", "filler_top",
                  "worktop_thickness", "worktop_overhang", "worktop_material")}}
    assert from_native(native) == stage_b
    assert [p.role for p in from_native(native).parts()] == [p.role for p in stage_b.parts()]


@pytest.mark.parametrize("key", ["corner_base", "blind_corner_base", "open_bookcase", "wardrobe_partition"])
def test_new_templates_are_sound(key):
    preset = PRESETS_BY_KEY[key]
    cabinet = preset.cabinet()
    for connector in CONNECTORS:
        variant = replace(cabinet, connector=connector)
        codes = {i.code for i in drilling_plan(variant).issues}
        assert not codes & {"collision", "meet", "outside", "hinge_mount", "groove_clash"}, (connector, codes)
        assert meeting(variant) == []
    assert overlapping(cabinet.parts()) == []
    rows = from_model(fake_model(cabinet))
    assert len(rows) == len(cabinet.parts())


def test_shelf_span_warning_looks_at_the_widest_bay():
    one = Cabinet(width=1200, shelf_count=2)
    split = Cabinet(width=1200, shelf_count=2, partition_count=1)
    assert "shelf_span" in {w.code for w in check(one)}
    assert "shelf_span" not in {w.code for w in check(split)}
    assert "shelf_span" in {w.code for w in check(replace(split, bay_widths=(900,)))}


def test_worktop_on_a_tall_cabinet_is_flagged():
    assert "worktop_height" in {w.code for w in check(Cabinet(height=2000, worktop_thickness=38))}
    assert "worktop_height" not in {w.code for w in check(Cabinet(height=820, worktop_thickness=38))}
    with pytest.raises(ValueError, match="Tezgâh"):
        Cabinet(worktop_thickness=5)
    with pytest.raises(ValueError, match="tavan dolgusu"):
        Cabinet(worktop_thickness=38, filler_top=100)


def test_face_views_of_partitions_have_no_inner_or_outer_side():
    cabinet = Cabinet(width=1000, partition_count=1, shelf_count=1)
    part = parts(cabinet)["partition_1"]
    assert "(" not in face_view(cabinet, part, "X-", []).name
    assert asdict(cabinet)["bay_widths"] == ()
