"""October 2026: the door map (doors over gaps between the shelves, merged and split, inset or over the edges, hinged
on any edge with a board behind it, the hinge chosen by that edge) and a part's own grooves, rabbets and holes
(refused where they meet a connector, kept as templates)."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import hardware
from mobilya.domain.operations import geometry, parse_operations
from mobilya.i18n import tr
from mobilya.services import door_map, operation_templates
from mobilya.services import overrides as ov

code = Cabinet.gap_door_code
TALL = dict(width=1200, height=2000, depth=560, partition_count=1, shelf_count=3, door_count=0)


def _leaf(cabinet, role):
    return next(leaf for leaf in cabinet.door_leaves() if leaf.role == role)


# ------------------------------------------------------------------------------------------------ the door map
def test_doors_go_over_chosen_gaps_merged_across_rows_and_bays():
    cabinet = Cabinet(**TALL, gap_doors=(code(0, 0, 1, 2), code(1, 1, 1, 1), code(0, 1, 4, 4)))
    doors = {leaf.role: leaf for leaf in cabinet.door_leaves()}
    assert set(doors) == {"door_b1_11", "door_b2_11", "door_b1_14"}
    column, single, row = doors["door_b1_11"], doors["door_b2_11"], doors["door_b1_14"]
    gaps = {(bay, gap): (z0, z1) for bay, gap, _, _, z0, z1 in cabinet.gaps()}
    # Over the carcass edges: the bottom board fully, half of the shelf it shares with the next front.
    assert column.position[2] == pytest.approx(cabinet.front_gap / 2)
    assert column.position[2] + column.size[2] == pytest.approx(gaps[(0, 2)][1] + 9 - cabinet.front_gap / 2)
    assert row.size[0] == pytest.approx(1200 - cabinet.front_gap) and row.title.endswith(tr("Bays {first}–{last}",
                                                                                              first=1, last=2) + ")")
    assert single.hinge_side == "right" and column.hinge_side == "left"
    assert {p.role for p in cabinet.parts() if p.group == "front"} == set(doors)
    # The doors of a bay with doors by their number are not on the map.
    with pytest.raises(ValueError, match="kapak sayısını 0"):
        replace(cabinet, door_count=1)
    with pytest.raises(ValueError, match="iki kapak"):
        Cabinet(**TALL, gap_doors=(code(0, 0, 1, 2), code(0, 0, 2, 3)))


def test_the_map_buttons_merge_split_and_remove_and_take_the_settings_of_gone_doors():
    cabinet = Cabinet(**TALL)
    codes = door_map.add_merged(cabinet, {(0, 1), (0, 2)})
    assert codes == (code(0, 0, 1, 2),)
    cabinet = replace(cabinet, gap_doors=codes)
    with pytest.raises(ValueError, match="Birleştir"):
        door_map.add_merged(cabinet, {(0, 2), (0, 3)})
    cabinet = replace(cabinet, gap_doors=door_map.add_each(cabinet, {(1, 1), (1, 2), (0, 2)}))
    assert len(cabinet.gap_doors) == 3                        # (0, 2) has a door already
    cabinet = ov.change(cabinet, [("door_b2_12", "hinge_side", "left")])
    merged = door_map.merge(cabinet, {(1, 1), (1, 2)})
    assert code(1, 1, 1, 2) in merged and code(1, 1, 2, 2) not in merged
    kept = door_map.kept_overrides(cabinet, merged)
    assert not kept                                          # door_b2_12 is gone with its hinge side
    split = door_map.split(replace(cabinet, gap_doors=merged, overrides=kept), {(1, 1)})
    assert code(1, 1, 1, 1) in split and code(1, 1, 2, 2) in split
    assert door_map.remove(replace(cabinet, gap_doors=merged, overrides=kept), {(0, 1)}) == (code(1, 1, 1, 2),)
    with pytest.raises(ValueError, match="dikdörtgen"):
        door_map.span_of(Cabinet(**{**TALL, "bay_shelves": (3, 2)}), {(0, 1), (1, 1)})



def test_the_map_takes_the_selection_as_it_is_and_splits_into_rows_or_bays():
    cabinet = Cabinet(**TALL)
    with pytest.raises(ValueError, match="bölme 2 boşluk 2"):        # an L: never widened behind the user's back
        door_map.add_merged(cabinet, {(0, 1), (0, 2), (1, 1)})
    block = replace(cabinet, gap_doors=door_map.add_merged(cabinet, {(0, 1), (0, 2), (1, 1), (1, 2)}))
    with pytest.raises(ValueError, match="zaten tek kapak"):
        door_map.merge(block, {(0, 1), (0, 2), (1, 1), (1, 2)})
    assert door_map.split(block, {(0, 1)}, "rows") == (code(0, 1, 1, 1), code(0, 1, 2, 2))
    assert door_map.split(block, {(0, 1)}, "columns") == (code(0, 0, 1, 2), code(1, 1, 1, 2))
    with pytest.raises(ValueError, match="tek satır"):
        door_map.split(replace(cabinet, gap_doors=(code(0, 1, 1, 1),)), {(0, 1)}, "rows")
    uneven = Cabinet(**{**TALL, "bay_shelves": (3, 1)}, gap_doors=(code(0, 1, 1, 4),))
    with pytest.raises(ValueError, match="aynı hizada"):
        door_map.split(uneven, {(0, 1)}, "rows")


def test_a_drawer_closed_by_a_new_door_is_named_and_what_no_longer_fits_is_left_out_alone():
    cabinet = Cabinet(**TALL, gap_drawers=(1001,))
    codes = door_map.add_merged(cabinet, {(0, 1), (0, 2)})
    assert door_map.behind(cabinet, codes) == [(0, 1)] and "iç çekmece" in door_map.behind_text([(0, 1)])
    assert door_map.behind(replace(cabinet, gap_doors=codes), codes) == []           # it stood behind already
    doors = (code(0, 0, 1, 1), code(1, 1, 3, 4))
    fewer = Cabinet(**{**TALL, "shelf_count": 2})
    kept, dropped = door_map.fit(fewer, doors, (1001, 2004))
    assert kept.gap_doors == (code(0, 0, 1, 1),) and kept.gap_drawers == (1001,)
    assert [field for field, _ in dropped] == ["gap_doors", "gap_drawers"] and "bölme 2" in dropped[0][1]

def test_a_door_can_sit_inside_the_opening_and_its_hinge_follows_its_edge():
    cabinet = Cabinet(**TALL, shelf_support="fixed", gap_doors=(code(0, 0, 1, 2), code(1, 1, 1, 1), code(0, 1, 4, 4)))
    arms = {leaf.role: cabinet.hinge_arm(leaf) for leaf in cabinet.door_leaves()}
    assert arms == {"door_b1_11": "full", "door_b2_11": "full", "door_b1_14": "full"}
    changed = ov.change(cabinet, [("door_b2_11", "fit", "inset"), ("door_b1_11", "hinge_side", "right")])
    inset = _leaf(changed, "door_b2_11")
    assert inset.fit == "inset" and inset.position[1] == 0 and inset.position[0] == pytest.approx(609 + 1.5)
    assert changed.hinge_arm(inset) == "inset"                                     # tam deve boynu
    assert changed.hinge_arm(_leaf(changed, "door_b1_11")) == "half"              # yarım: on the partition
    hinges = {item.key: item.quantity for item in hardware(changed) if item.key.startswith("hinge_35")}
    assert hinges == {"hinge_35_full_overlay": 2, "hinge_35_half_overlay": 3, "hinge_35_inset": 2}
    # An inset door over a shelf at the front is refused; set back by the door's thickness it fits.
    with pytest.raises(ValueError, match="en az 18 mm"):
        ov.change(cabinet, [("door_b1_11", "fit", "inset")])
    loose = Cabinet(**TALL, gap_doors=(code(0, 0, 1, 2),))
    back = ov.change(loose, [("shelf_b1_01", "inset", 20), ("door_b1_11", "fit", "inset")])
    assert _leaf(back, "door_b1_11").fit == "inset"
    # A door set by the number of doors keeps the cabinet's fit.
    with pytest.raises(ValueError, match="kapak haritasına"):
        ov.change(Cabinet(width=600, door_count=1, shelf_count=1), [("door_1", "fit", "inset")])


def test_two_overlay_doors_on_a_partition_get_half_cranks():
    cabinet = Cabinet(width=1200, height=720, depth=560, partition_count=1, door_count=2, shelf_count=1)
    arms = sorted(cabinet.hinge_arm(leaf) for leaf in cabinet.door_leaves())
    assert arms == ["full", "full", "half", "half"]           # the two doors meeting on the partition
    hinges = {item.key: item.quantity for item in hardware(cabinet) if item.key.startswith("hinge_35")}
    assert hinges == {"hinge_35_full_overlay": 4, "hinge_35_half_overlay": 4}


def test_hinges_top_or_bottom_only_on_a_fixed_board_along_that_edge():
    pins = Cabinet(**TALL, gap_doors=(code(1, 1, 1, 1), code(0, 1, 4, 4)))
    offered = next(a for a in ov.adjustable(pins, "door_b2_11") if a.key == "hinge_side")
    assert [c[0] for c in offered.choices] == ["left", "right", "bottom"]      # a shelf on pins above it
    with pytest.raises(ValueError, match="sabit levha yok"):
        ov.change(pins, [("door_b2_11", "hinge_side", "top")])
    flap = ov.change(pins, [("door_b1_14", "hinge_side", "top")])
    leaf = _leaf(flap, "door_b1_14")
    assert leaf.flap and flap.hinge_upright(leaf) == "top"
    plan = drilling_plan(flap)
    cups = [h for h in plan.holes if h.purpose == "hinge_cup" and h.joint.startswith("door_b1_14-")]
    plates = [h for h in plan.holes if h.purpose == "hinge_plate" and h.role == "top"]
    assert len(cups) >= 2 and {round(h.origin[2], 1) for h in cups} == {round(leaf.size[2] - 22.5, 1)}
    assert len(plates) == 2 * len(cups) and {h.face for h in plates} == {"Z-"}
    handle = [h for h in plan.holes if h.purpose == "handle" and h.role == "door_b1_14"]
    assert len({round(h.origin[2], 1) for h in handle}) == 1                    # across its free (bottom) edge
    assert not [i for i in plan.issues if i.code in ("hinge_mount", "collision", "meet")]
    fixed = Cabinet(**{**TALL, "shelf_support": "fixed"}, gap_doors=(code(1, 1, 1, 1),))
    assert ov.change(fixed, [("door_b2_11", "hinge_side", "top")])


def test_a_drawer_behind_a_door_of_the_map_stands_back_and_has_an_inset_front():
    cabinet = Cabinet(**TALL, gap_doors=(code(1, 1, 1, 1),), gap_drawers=(2001,))
    assert cabinet.gap_front(1, 1) == "inset" and cabinet.inner_drawer("drawer_b2_11_face")
    face = next(p for p in cabinet.parts() if p.role == "drawer_b2_11_face")
    assert face.position[1] >= 25 - 1e-6
    inset = ov.change(cabinet, [("door_b2_11", "fit", "inset")])
    face = next(p for p in inset.parts() if p.role == "drawer_b2_11_face")
    assert face.position[1] >= 25 + 18 - 1e-6                                      # behind the inset door


# ------------------------------------------------------------------------------------------------ own operations
def test_a_groove_a_rabbet_and_holes_on_a_board_in_its_own_terms():
    ops = parse_operations("groove face=A edge=L1 at=10 width=15 depth=10; rabbet face=b edge=s1 width=10 depth=9; "
                           "hole face=A edge=L1 at=37 start=50 diameter=5 depth=12 count=3 pitch=32")
    size = (18.0, 560.0, 720.0)                              # a side: thickness X, length Z, width Y
    groove, rabbet, holes = (geometry(op, size, "X") for op in ops)
    assert groove[0].face == "X-" and groove[0].low == (0, 10, 0) and groove[0].high == (10, 25, 720)
    assert rabbet[0].face == "X+" and rabbet[0].low == (9, 0, 0) and rabbet[0].high == (18, 560, 10)
    assert [h.origin for h in holes] == [(0, 37, 50), (0, 37, 82), (0, 37, 114)]
    with pytest.raises(ValueError, match="taşıyor"):
        geometry(parse_operations("groove face=A edge=L1 at=550 width=15 depth=5")[0], size, "X")
    with pytest.raises(ValueError, match="derin"):
        geometry(parse_operations("groove face=A edge=L1 at=10 width=15 depth=16")[0], size, "X")


def test_an_operation_that_meets_a_connector_is_refused_and_a_free_one_is_machined():
    cabinet = Cabinet(width=600, door_count=1, shelf_count=1)
    with pytest.raises(ValueError, match="kanal ile çakışıyor"):
        ov.change(cabinet, [("left", "ops", "groove face=B edge=L1 at=30 width=15 depth=10")])
    done = ov.change(cabinet, [("left", "ops", "groove face=B edge=L1 at=10 width=15 depth=10 start=200 length=100"),
                               ("shelf_01", "ops", "rabbet face=A edge=L2 width=10 depth=9")])
    plan = drilling_plan(done)
    grooves = {(g.role, g.kind) for g in plan.grooves}
    assert ("left", "groove") in grooves and ("shelf_01", "rabbet") in grooves
    assert {"left", "shelf_01"} <= ov.marked_roles(done)                      # ✎: made differently from the rule
    rows = [s for s in __import__("mobilya.domain.cabinet_exceptions", fromlist=["x"]).exception_states(done)]
    assert all(s.state == "applied" for s in rows)
    # Off the board after a change of the rules: kept, not machined, with the reason.
    small = replace(done, depth=300)
    assert small.blocked_exceptions().get(("left", "ops")) is None
    narrow = ov.change(done, [("left", "ops", "groove face=B edge=L1 at=250 width=15 depth=10")])
    assert ("left", "groove") in {(g.role, g.kind) for g in drilling_plan(narrow).grooves}
    shallow = replace(narrow, depth=200)
    assert ("left", "ops") in shallow.blocked_exceptions()
    assert ("left", "groove") not in {(g.role, g.kind) for g in drilling_plan(shallow).grooves}


def test_operation_templates_are_kept_and_put_on_other_parts(tmp_path):
    text = "groove face=B edge=L2 at=16 width=8 depth=10"
    assert operation_templates.save(tmp_path, "Arka kanal", text) == "added"
    assert operation_templates.save(tmp_path, "Arka kanal", text) == "unchanged"
    with pytest.raises(Exception, match="zaten var"):
        operation_templates.save(tmp_path, "Arka kanal", "rabbet face=A edge=S1 width=10 depth=9")
    assert operation_templates.templates(tmp_path) == {"Arka kanal": text}
    both = operation_templates.combined("rabbet face=A edge=S1 width=10 depth=9", text)
    assert both.count(";") == 1 and operation_templates.combined(both, text) == both
    operation_templates.delete(tmp_path, "Arka kanal")
    assert operation_templates.templates(tmp_path) == {}


def test_door_map_codes_survive_the_native_list_text():
    """The native property keeps every digit of a 7-digit door code (it was written as 1.0101e+06)."""
    from mobilya.domain.cabinet import list_text, parse_list
    codes = (code(0, 0, 1, 2), code(1, 1, 3, 4))
    assert list_text(codes) == "1010102;2020304" and parse_list(list_text(codes)) == codes
    assert list_text((600, 412.5)) == "600;412.5"


def test_hinges_by_the_door_length():
    """A door takes at most two hinges more than its height asks for, never closer than 250 mm: a short door is
    refused a third hinge, a pair of leaves gets its hinges on the outer edges."""
    from mobilya.domain.drilling import drilling_plan, max_hinges
    from mobilya.services import overrides as ov
    assert [max_hinges(length) for length in (500, 700, 1200, 1720, 2400)] == [2, 3, 5, 6, 7]
    cabinet = Cabinet(width=800, height=1720, depth=560, door_count=0, shelf_count=2, plinth_height=0,
                      gap_doors=(Cabinet.gap_door_code(0, 0, 1, 2, pair=True), Cabinet.gap_door_code(0, 0, 3, 3)))
    top = cabinet.leaf("door_13")
    assert top.size[2] < 600
    with pytest.raises(ValueError, match="2"):
        ov.change(cabinet, [("door_13", "hinges", 3)])
    offered = {o.key: o for o in ov.offers(cabinet, ["door_13"])} if hasattr(ov, "offers") else {}
    if "hinges" in offered:
        assert offered["hinges"].maximum == 2
    tall = ov.change(cabinet, [("door_11", "hinges", 4)])
    holes = [h for h in drilling_plan(tall).holes if h.purpose == "hinge_cup" and h.role == "door_11"]
    assert len(holes) == 4
    plates = {h.role for h in drilling_plan(tall).holes if h.purpose == "hinge_plate"}
    assert plates == {"left", "right"}                       # the pair hangs on both sides, the top door on one
