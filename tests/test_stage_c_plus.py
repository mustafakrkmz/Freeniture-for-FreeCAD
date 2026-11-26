"""Stage C+: drawers in chosen bays, worktop cut-outs, joints and splits, L shelf cleats, left-hand corner runs."""
from dataclasses import asdict, replace

import pytest

from mobilya.domain.cabinet import CONNECTORS, CUTOUT_SIZES, MIN_CUTOUT_EDGE, PARAMETERS, Cabinet, from_native
from mobilya.domain.drilling import BIFOLD_PLATE_LINE, drilling_plan, hinge_positions
from mobilya.domain.hardware import drilling_notes, hardware
from mobilya.domain.layout import (
    MAX_WORKTOP_LENGTH, MIN_CUTOUT_JOINT, continue_run, plan_rectangles, worktop_issues, worktop_joints,
    worktop_pieces,
)
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services.materials import load_catalog
from mobilya.services.project import analyze, next_position, turns_corner
from tests.helpers import ROOT_CATALOG, fake_model
from tests.test_cabinet_features import inside_envelope, overlapping
from tests.test_stage_c import meeting

BASE = dict(height=820, depth=560, plinth_height=100)
WORKTOP = dict(BASE, worktop_thickness=38)


def parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def holes(cabinet, purpose=None, role=None):
    return [h for h in drilling_plan(cabinet).holes
            if (purpose is None or h.purpose == purpose) and (role is None or h.role == role)]


def quantities(cabinet):
    return {item.key: item.quantity for item in hardware(cabinet)}


def placed(specs, elevation=0.0, other_wall=()):
    """Cabinets placed one after the other like the panel does; indices in `other_wall` go on the other wall."""
    models = []
    for index, spec in enumerate(specs):
        placement = next_position(models, spec, elevation, index in other_wall)
        model = fake_model(spec, f"D{index + 1}")
        model.update(name=f"D{index + 1}", part_count=len(model["parts"]), placement=placement)
        models.append(model)
    return models


def no_overlap(models):
    rectangles = [r for m in models for r in plan_rectangles(m)]
    for i, a in enumerate(rectangles):
        for b in rectangles[i + 1:]:
            assert min(a[1], b[1]) - max(a[0], b[0]) <= 1e-6 or min(a[3], b[3]) - max(a[2], b[2]) <= 1e-6


# --- drawers in chosen bays ------------------------------------------------------------------------
def test_drawers_only_in_the_chosen_bay_with_doors_and_shelves_beside():
    cabinet = Cabinet(width=1500, partition_count=2, drawer_count=3, shelf_count=1, door_count=1, drawer_bays=(2,),
                      **BASE)
    p = parts(cabinet)
    # Bay 2 is a column of equal drawers; bays 1 and 3 keep a door and a shelf over the full height.
    assert [cabinet.bay_has_drawers(b) for b in range(3)] == [False, True, False]
    assert cabinet.total_drawers == 3 and cabinet.total_doors == 2
    faces = [x for x in cabinet.parts() if x.role.endswith("_face")]
    assert {f.bay for f in faces} == {1} and [f.role for f in faces] == ["drawer_b2_1_face", "drawer_b2_2_face",
                                                                         "drawer_b2_3_face"]
    assert [p["door_b1_1"].bay, p["door_b3_1"].bay] == [0, 2]
    assert p["door_b1_1"].position[2] == pytest.approx(100 + 1.5) and p["door_b1_1"].size[2] == pytest.approx(717)
    assert {s.bay for s in cabinet.parts() if s.group == "shelf"} == {0, 2}
    assert not any(r.startswith("divider") for r in p)
    assert [leaf.hinge_side for leaf in cabinet.door_leaves()] == ["left", "right"]
    assert overlapping(cabinet.parts()) == []
    inside_envelope(cabinet)
    q = quantities(cabinet)
    assert q["slide_500"] == 3 and q["door_bumper"] == 2 * (2 + 3)
    assert any("bay(s) 2" in n or "2. bölme" in n or "2" in n for n in drilling_notes(cabinet))


def test_fixed_height_drawers_in_two_of_three_bays():
    cabinet = Cabinet(width=1500, partition_count=2, drawer_count=1, drawer_height=170, drawer_position="top",
                      shelf_count=1, door_count=2, drawer_bays=(1, 3), **BASE)
    p = parts(cabinet)
    assert {"divider", "divider_3"} <= set(p) and "divider_2" not in p
    # Bay 2 has no drawer: its doors run from the plinth to the top, its shelf sits in the full height.
    doors_bay_2 = [d for d in cabinet.parts() if d.group == "front" and d.bay == 1]
    assert {round(d.size[2], 3) for d in doors_bay_2} == {717}
    doors_bay_1 = [d for d in cabinet.parts() if d.role.startswith("door_") and d.bay == 0]
    assert all(d.size[2] < 600 for d in doors_bay_1)
    assert [x.role for x in cabinet.parts() if x.role.endswith("_face")] == ["drawer_b1_1_face", "drawer_b3_1_face"]
    # Push latches go under the divider in the drawer bays and under the top in the other bay.
    push = replace(cabinet, handle_type="push")
    above = {h.role for h in holes(push, "latch_plate")}
    assert above == {"divider", "divider_3", "top"}
    for connector in CONNECTORS:
        variant = replace(cabinet, connector=connector)
        assert meeting(variant) == []
        assert not {i.code for i in drilling_plan(variant).issues} & {"collision", "meet", "outside"}


def test_chosen_bays_are_written_one_way():
    every = Cabinet(width=1000, partition_count=1, drawer_count=2, shelf_count=0, drawer_bays=(2, 1))
    assert every.drawer_bays == () and every == Cabinet(width=1000, partition_count=1, drawer_count=2, shelf_count=0)
    assert Cabinet(width=1000, partition_count=1, drawer_count=0, drawer_bays=(1,)).drawer_bays == ()
    assert Cabinet(width=1500, partition_count=2, drawer_count=2, shelf_count=0, drawer_bays="3;1").drawer_bays == (1, 3)
    assert PARAMETERS["drawer_bays"] == ("DrawerBays", "list")
    spec = Cabinet(width=1500, partition_count=2, drawer_count=2, shelf_count=1, door_count=1, drawer_bays=(2,))
    assert spec.native_values()["DrawerBays"] == "2" and from_native(spec.native_values()) == spec


@pytest.mark.parametrize("bays", [(0,), (4,), (1, 1), (1.5,)])
def test_impossible_drawer_bays_are_refused(bays):
    with pytest.raises(ValueError, match="bölme"):
        Cabinet(width=1500, partition_count=2, drawer_count=2, shelf_count=0, drawer_bays=bays)


def test_equal_drawers_in_every_bay_still_leave_no_room_for_shelves():
    with pytest.raises(ValueError):
        Cabinet(width=1000, partition_count=1, drawer_count=3, shelf_count=1)
    Cabinet(width=1000, partition_count=1, drawer_count=3, shelf_count=1, drawer_bays=(1,))


# --- worktop cut-outs ------------------------------------------------------------------------------
def test_sink_cut_out_is_centred_over_the_cabinet_and_in_the_worktop_depth():
    cabinet = Cabinet(width=800, door_count=2, cutout="sink", **WORKTOP)
    x0, x1, y0, y1 = cabinet.cutout_outline()
    assert (x0, x1) == (20, 780) and y1 - y0 == 460
    assert y0 - (-38) == pytest.approx((598 - 460) / 2)
    shifted = replace(cabinet, cutout_width=560, cutout_position=300)
    assert shifted.cutout_span() == (20, 580)
    assert any("760×460" in n for n in drilling_notes(cabinet))


@pytest.mark.parametrize("kwargs", [
    dict(worktop_thickness=0),
    dict(cutout_width=780),                       # wider than between the sides (764)
    dict(cutout_position=300),                    # 760 wide around 300: past the left side
    dict(cutout_depth=520),                       # less than 50 mm of worktop left in front/behind
    dict(cutout_width=50),
    dict(cutout="bath"),
])
def test_impossible_cut_outs_are_refused(kwargs):
    with pytest.raises(ValueError):
        Cabinet(**{**dict(width=800, door_count=2, cutout="sink", **WORKTOP), **kwargs})


def test_corner_units_take_no_cut_out_and_standard_sizes_fit_a_600_cabinet():
    with pytest.raises(ValueError):
        PRESETS_BY_KEY["blind_corner_base"].cabinet(worktop_thickness=38, cutout="sink")
    inside = 600 - 36
    assert any(w <= inside for w, _ in CUTOUT_SIZES["sink"]) and any(w <= inside for w, _ in CUTOUT_SIZES["hob"])
    assert all(d <= 598 - 2 * MIN_CUTOUT_EDGE for sizes in CUTOUT_SIZES.values() for _, d in sizes)


def test_cut_outs_follow_the_cabinet_into_the_worktop_pieces():
    models = placed([Cabinet(width=600, door_count=1, **WORKTOP),
                     Cabinet(width=800, door_count=2, cutout="sink", **WORKTOP),
                     Cabinet(width=900, drawer_count=3, shelf_count=0, cutout="hob", cutout_width=560,
                             cutout_depth=490, **WORKTOP)])
    (piece,) = worktop_pieces(models)
    assert [c.kind for c in piece.cutouts] == ["sink", "hob"]
    assert (piece.cutouts[0].x0, piece.cutouts[0].x1) == (620, 1380)
    assert (piece.cutouts[1].x0, piece.cutouts[1].x1) == (1570, 2130)
    assert worktop_issues([piece]) == []
    near_end = placed([Cabinet(width=600, door_count=1, cutout="hob", cutout_width=560, cutout_depth=490,
                               **WORKTOP)])
    codes = [code for _, code, _ in worktop_issues(worktop_pieces(near_end))]
    assert codes == ["cutout_end"]                 # 20 mm from the free end of a one-cabinet worktop


# --- long runs, joints, bolts ----------------------------------------------------------------------
def test_long_run_is_split_over_a_cabinet_side_and_never_next_to_a_cut_out():
    specs = [Cabinet(width=600, door_count=1, **WORKTOP), Cabinet(width=800, door_count=2, cutout="sink", **WORKTOP),
             Cabinet(width=600, drawer_count=3, shelf_count=0, **WORKTOP),
             Cabinet(width=1200, door_count=2, partition_count=1, **WORKTOP),
             Cabinet(width=900, door_count=2, **WORKTOP), Cabinet(width=900, door_count=2, **WORKTOP)]
    pieces = worktop_pieces(placed(specs))
    assert [p.along() for p in pieces] == [(0, 3200), (3200, 5000)]
    assert all(p.length <= MAX_WORKTOP_LENGTH for p in pieces) and not any(p.loose_joints for p in pieces)
    assert pieces[0].cabinets == ("D1", "D2", "D3", "D4") and pieces[1].cabinets == ("D5", "D6")
    # A cut-out over the cabinet at the best side moves the joint to the next side back.
    # (A cabinet under a sink has rails instead of a top and takes no partitions.)
    specs[3] = Cabinet(width=1200, door_count=2, cutout="sink", cutout_width=560, cutout_position=900, **WORKTOP)
    pieces = worktop_pieces(placed(specs))
    joint = pieces[0].along()[1]
    sink = next(c for c in pieces[1].cutouts if c.kind == "sink")
    # 3200 is too close to the sink (2620–3180): back to the side at 2000.
    assert joint == pytest.approx(2000) and joint <= sink.x0 - MIN_CUTOUT_JOINT
    (only,) = worktop_joints(pieces)
    assert only.length == 598 and only.bolts == 3


def test_a_single_long_cabinet_is_split_over_its_partition_or_with_a_warning():
    split = worktop_pieces(placed([Cabinet(width=5000, height=820, plinth_height=100, partition_count=2,
                                           door_count=1, worktop_thickness=38)]))
    assert len(split) == 2 and not split[0].loose_joints
    assert split[0].along()[1] == pytest.approx(5000 * 2 / 3 + 3, abs=12)
    loose = worktop_pieces(placed([Cabinet(width=5000, height=820, plinth_height=100, worktop_thickness=38)]))
    assert [p.length for p in loose] == [MAX_WORKTOP_LENGTH, 5000 - MAX_WORKTOP_LENGTH]
    assert [code for _, code, _ in worktop_issues(loose)] == ["loose_joint"]


def test_analysis_adds_joint_bolts_notes_and_worktop_warnings():
    corner = PRESETS_BY_KEY["corner_base"].cabinet(worktop_thickness=38)
    models = placed([Cabinet(width=600, door_count=1, cutout="hob", cutout_width=560, cutout_depth=490, **WORKTOP),
                     corner, Cabinet(width=600, door_count=1, **WORKTOP)])
    analysis = analyze(models, load_catalog(ROOT_CATALOG))
    bolts = next(item for item in analysis.hardware if item.key == "worktop_joint_bolt")
    assert bolts.quantity == 3                       # the corner joint, full depth
    assert any(n.startswith("Tezgâh 1") or n.startswith("Worktop 1") for n in analysis.drilling)
    assert [w.code for _, w in analysis.warnings if w.code.startswith("worktop_")] == ["worktop_cutout_end"]


# --- L corner: shelf cleats, bi-fold plates ---------------------------------------------------------
@pytest.mark.parametrize("side", ["right", "left"])
def test_l_shelves_rest_on_a_cleat_along_the_second_back(side):
    cabinet = PRESETS_BY_KEY["corner_base"].cabinet(corner_side=side, shelf_count=2)
    p = parts(cabinet)
    cleat, shelf, back_b = p["shelf_01_cleat"], p["shelf_01"], p["back_b"]
    assert cleat.size == (18, 900 - 8 - 18, 40) and cleat.material == cabinet.material
    assert cleat.position[2] + cleat.size[2] == pytest.approx(shelf.position[2])
    # Against the second back, under the end of shelf A.
    if side == "right":
        assert cleat.position[0] + 18 == pytest.approx(back_b.position[0])
        assert cleat.position[0] >= shelf.position[0] + shelf.size[0] - 18 - 1e-6
    else:
        assert cleat.position[0] == pytest.approx(back_b.position[0] + back_b.size[0])
    assert overlapping(cabinet.parts()) == []
    inside_envelope(cabinet)
    assert quantities(cabinet)["cleat_screw_3.5x30"] == 2 * (5 + 1)
    assert "shelf_02_cleat" in p and not [x for x in cabinet.parts() if x.role.endswith("_cleat") and x.group == "shelf"]


def test_cleats_are_optional_and_older_l_corners_open_without_them():
    plain = PRESETS_BY_KEY["corner_base"].cabinet(corner_cleats=False)
    assert not any(r.endswith("_cleat") for r in parts(plain))
    native = PRESETS_BY_KEY["corner_base"].cabinet().native_values()
    del native["CornerCleats"]                      # a stage-C file
    assert from_native(native) == plain
    assert Cabinet(corner_cleats=False) == Cabinet()   # only an L corner has the option


@pytest.mark.parametrize("side", ["right", "left"])
def test_bi_fold_plate_pilots_are_drilled_in_door_1(side):
    cabinet = PRESETS_BY_KEY["corner_base"].cabinet(corner_side=side)
    door = parts(cabinet)["door_1"]
    pilots = holes(cabinet, "bifold_plate")
    assert len(pilots) == 4 and {(h.role, h.face) for h in pilots} == {("door_1", "Y+")}
    edge = door.size[0] - BIFOLD_PLATE_LINE if side == "right" else BIFOLD_PLATE_LINE
    assert all(h.origin[0] == pytest.approx(edge) for h in pilots)
    heights = sorted(h.origin[2] for h in pilots)
    expected = sorted(z + d for z in hinge_positions(parts(cabinet)["door_2"].size[2]) for d in (-16, 16))
    assert heights == pytest.approx(expected)
    assert not [n for n in drilling_notes(cabinet) if "on site" in n or "yerinde" in n]


# --- runs that start at a left-hand corner ------------------------------------------------------------
@pytest.mark.parametrize("key", ["corner_base", "blind_corner_base"])
def test_cabinets_go_down_the_other_wall_of_a_left_hand_corner(key):
    corner = PRESETS_BY_KEY[key].cabinet(corner_side="left")
    base = Cabinet(width=600, door_count=1, **BASE)
    models = placed([corner, base, base, Cabinet(width=450, door_count=1, **BASE)], other_wall=(1, 2))
    rotations = [m["placement"]["rotation"] for m in models]
    assert rotations == [0, 90, 90, 0]               # the last one goes on along this wall, after the corner
    assert models[3]["placement"]["x"] == pytest.approx(corner.width)
    first, second = models[1]["placement"], models[2]["placement"]
    assert first["x"] == pytest.approx(560) and second["y"] == pytest.approx(first["y"] - 600)
    end = (560 - 900) if key == "corner_base" else -18 - 50
    assert first["y"] + 600 == pytest.approx(end)    # the first one ends at the arm (or the filler)
    no_overlap(models)
    assert turns_corner(models[:1], base, 0.0, True) and not turns_corner(models[:1], base, 0.0, False)
    assert continue_run(models[:1], base, 0.0, "right") is None


def test_worktop_runs_round_a_left_hand_corner():
    corner = PRESETS_BY_KEY["corner_base"].cabinet(corner_side="left", worktop_thickness=38)
    models = placed([corner, Cabinet(width=600, door_count=1, **WORKTOP), Cabinet(width=600, door_count=1, **WORKTOP)],
                    other_wall=(1,))
    pieces = worktop_pieces(models)
    along_y = next(p for p in pieces if p.axis == "Y")
    along_x = next(p for p in pieces if p.axis == "X")
    assert (along_y.x0, along_y.x1) == pytest.approx((0, 598))
    assert along_y.y1 == pytest.approx(along_x.y0) and along_y.y0 == pytest.approx(560 - 900 - 600)
    assert along_x.x1 == pytest.approx(1500) and len(worktop_joints(pieces)) == 1


def test_stage_c_specs_are_unchanged_by_the_new_fields():
    spec = Cabinet(width=1500, partition_count=2, drawer_count=2, drawer_height=170, door_count=1, shelf_count=1,
                   **BASE)
    data = asdict(spec)
    assert data["drawer_bays"] == () and data["cutout"] == "none" and data["corner_cleats"] is True
    assert [p.role for p in spec.parts()] == [p.role for p in from_native(spec.native_values()).parts()]
