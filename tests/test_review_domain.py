"""Domain bugs found by the correctness review: each test reproduces the reviewer's proof."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.checks import check
from mobilya.domain.drilling import drilling_plan, latch_positions
from mobilya.domain.fittings import fittings
from mobilya.domain.hardware import hardware
from mobilya.domain.presets import PRESETS_BY_KEY


def parts_of(cabinet):
    return {p.role: p for p in cabinet.parts()}


def global_point(part, local):
    return tuple(part.position[i] + local[i] for i in range(3))


# --- fridge-freezer niche with push to open: one latch per door with a panel above it -------------------
FRIDGE = dict(width=600, height=2170, depth=560, plinth_height=100, niche_heights=(1780,), niche_bottom=118,
              niche_front="door", niche_split=700, door_count=1, shelf_count=0, handle_type="push")


def test_lower_fridge_door_gets_no_latch_far_above_it():
    cabinet = Cabinet(**FRIDGE)
    latches = latch_positions(cabinet)
    # The fridge doors keep door_3/door_4 whatever the doors above the niche do (door_1 here).
    assert [leaf.role for leaf, _, _ in latches] == ["door_1", "door_4"]
    for leaf, above, _ in latches:
        # The latch sits right above its own door.
        assert above.position[2] - (leaf.position[2] + leaf.size[2]) < 20
    plan = drilling_plan(cabinet)
    assert plan.counts["latch"] == 2
    assert not [i for i in plan.issues if i.code == "collision"]
    assert sum(1 for f in fittings(cabinet) if f.kind == "latch") == 2
    assert next(i for i in hardware(cabinet) if i.key == "push_latch").quantity == 2


# --- L corner without shelves ----------------------------------------------------------------------------
def test_l_corner_without_shelves_has_fittings_and_checks():
    cabinet = PRESETS_BY_KEY["corner_base"].cabinet(shelf_count=0)
    fittings(cabinet)
    check(cabinet)
    assert not [h for h in drilling_plan(cabinet).holes if h.purpose.startswith("shelf_pin")]


# --- drawer handles: the screws go through the drawer box front too ---------------------------------------
@pytest.mark.parametrize("spec", [PRESETS_BY_KEY["kitchen_drawer_base"].spec, PRESETS_BY_KEY["nightstand"].spec,
                                  dict(PRESETS_BY_KEY["kitchen_drawer_base"].spec, handle_type="knob"),
                                  dict(width=900, height=2000, depth=560, plinth_height=100, partition_count=2,
                                       drawer_count=3, drawer_height=150, shelf_count=1)])
def test_drawer_handle_holes_go_through_the_drawer_box_front(spec):
    cabinet = Cabinet(**spec)
    parts = parts_of(cabinet)
    plan = drilling_plan(cabinet)
    clearance = 0
    for _, drawer in cabinet.drawer_boxes():
        face, box = parts[f"{drawer}_face"], parts[f"{drawer}_front"]
        handles = sorted((round(global_point(face, h.origin)[0], 3), round(global_point(face, h.origin)[2], 3))
                         for h in plan.for_role(face.role) if h.purpose == "handle")
        holes = [h for h in plan.for_role(box.role) if h.purpose == "handle_clearance"]
        assert handles and sorted((round(global_point(box, h.origin)[0], 3), round(global_point(box, h.origin)[2], 3))
                                  for h in holes) == handles
        for h in holes:
            assert h.face == "Y+" and h.through and h.depth == box.size[1] and 4.5 <= h.diameter <= 5.5
        clearance += len(holes)
    assert not [i for i in plan.issues if i.code in ("collision", "handle_box")]
    items = {i.key: i.quantity for i in hardware(cabinet)}
    assert items["handle_screw_m4_long"] == clearance
    assert items.get("handle_screw_m4", 0) + clearance == plan.counts["handle_bar"] * 2 + plan.counts["handle_knob"]
    # The drawer box front gets no second handle in the 3D model.
    assert not [f for f in fittings(cabinet) if f.host.endswith("_front")]


# --- drilling notes: shelf pin heights from the floor ----------------------------------------------------
@pytest.mark.parametrize("spec", [dict(width=1000, height=2200, depth=600, plinth_height=80, partition_count=1,
                                       door_count=1, shelf_count=1, bay_shelves=(1, 1)),
                                  dict(width=600, height=720, depth=320, plinth_height=100, base_type="legs",
                                       shelf_count=2)])
def test_shelf_pin_note_gives_heights_from_the_floor(spec):
    from mobilya.domain.drilling import SHELF_PIN_DROP
    from mobilya.domain.hardware import drilling_notes
    from mobilya import i18n
    cabinet = Cabinet(**spec)
    plan = drilling_plan(cabinet)
    parts = parts_of(cabinet)
    floor = {round(parts[h.role].position[2] + h.origin[2], 1) for h in plan.holes
             if h.purpose == "shelf_pin" and h.role in cabinet.uprights()}
    # Pin holes are drilled on a 0.5 mm grid.
    assert floor == {round(round((p.position[2] - SHELF_PIN_DROP) * 2) / 2, 1)
                     for p in cabinet.parts() if p.group == "shelf"}
    i18n.set_language("en")
    try:
        note = next(n for n in drilling_notes(cabinet) if n.startswith("Shelf pins"))
    finally:
        i18n.set_language("tr")
    assert "at " + ", ".join(f"{z:g}" for z in sorted(floor)) + " mm from the floor" in note


# --- filler cleats: the pilot and the screw stay inside a narrow cleat -------------------------------------
@pytest.mark.parametrize("left, top", [(20, 15), (10, 10), (50, 150)])
def test_filler_pilot_and_screw_stay_inside_the_cleat(left, top):
    from mobilya.domain.drilling import FILLER_PILOT, MIN_WALL
    cabinet = Cabinet(width=600, height=820, depth=560, plinth_height=100, door_count=1, shelf_count=1,
                      filler_left=left, filler_top=top)
    parts = parts_of(cabinet)
    plan = drilling_plan(cabinet)
    lengths = []
    for role, axis, carcass in (("filler_left_cleat", 0, "left"), ("filler_top_cleat", 2, "top")):
        pilots = [h for h in plan.for_role(role) if h.purpose == "filler_pilot"]
        assert pilots
        for pilot in pilots:
            assert pilot.depth <= parts[role].size[axis] - MIN_WALL + 1e-6
            assert pilot.depth == min(FILLER_PILOT[1], parts[role].size[axis] - MIN_WALL)
            board = parts[carcass].size["XYZ".index(parts[carcass].thickness_axis)]
            lengths.append(max(n for n in (16, 20, 25, 30, 35, 40) if n <= board + pilot.depth))
    items = {i.key: i.quantity for i in hardware(cabinet)}
    expected = {f"filler_screw_4x{n:g}": lengths.count(n) for n in set(lengths)}
    assert {k: v for k, v in items.items() if k.startswith("filler_screw")} == expected


# --- filler screws: not under the boards inside the cabinet ---------------------------------------------
@pytest.mark.parametrize("spec", [
    dict(width=1500, height=2000, depth=600, partition_count=3, door_count=2, shelf_count=4, filler_top=100),
    dict(width=800, height=2200, depth=600, plinth_height=80, door_count=2, shelf_count=5, shelf_support="fixed",
         filler_left=40, filler_right=40, filler_top=60),
    dict(width=600, height=2000, depth=560, shelf_count=1, drawer_count=2, drawer_height=200, door_count=1,
         filler_right=50),
])
def test_filler_screws_stay_clear_of_the_boards_inside(spec):
    cabinet = Cabinet(**spec)
    parts = parts_of(cabinet)
    plan = drilling_plan(cabinet)
    head = 4 + 2          # countersink radius and a little room
    screws = [h for h in plan.holes if h.purpose == "filler_screw"]
    for cleat in (r for r in ("filler_left_cleat", "filler_right_cleat", "filler_top_cleat") if r in parts):
        assert len([h for h in screws if h.joint.startswith(cleat)]) >= 2
    for hole in screws:
        board = parts[hole.role]
        point = global_point(board, hole.origin)
        along = 2 if hole.role in ("left", "right") else 0
        for part in cabinet.parts():
            if part.role == board.role or part.group not in ("carcass", "shelf"):
                continue
            touching = [abs(part.position[i] - point[i]) < 1e-6 or abs(part.position[i] + part.size[i] - point[i]) < 1e-6
                        for i in range(3) if i != along and i != 1]
            if any(touching) and part.position[1] <= point[1] <= part.position[1] + part.size[1]:
                low, high = part.position[along], part.position[along] + part.size[along]
                assert not low - head < point[along] < high + head, (hole, part.role)
    assert not [i for i in plan.issues if i.code in ("collision", "filler_screw")]


# --- pocket screws on the hidden faces -------------------------------------------------------------------
@pytest.mark.parametrize("spec, expected", [
    (dict(width=1200, height=1800, depth=350, plinth_height=80, plinth_setback=20, partition_count=1, shelf_count=3,
          shelf_support="fixed", back_type="none", connector="pocket", top_mount="inside"),
     {"plinth": "Y+", "back_rail": "Y+", "back_rail_2": "Y+", "shelf_b1_01": "Z-", "shelf_b2_03": "Z-", "bottom": "Z-",
      "top": "Z+"}),
    (dict(width=600, height=820, depth=560, plinth_height=100, drawer_count=1, drawer_height=170,
          drawer_position="top", door_count=1, shelf_count=1, shelf_support="fixed", connector="pocket"),
     {"divider": "Z-", "shelf_01": "Z-", "plinth": "Y+"}),
    (dict(PRESETS_BY_KEY["corner_base"].spec, connector="pocket", shelf_support="fixed"),
     {"plinth": "Y+", "plinth_b": "X+", "shelf_01": "Z-", "shelf_01_b": "Z-"}),
    (dict(PRESETS_BY_KEY["corner_base"].spec, corner_side="left", connector="pocket", shelf_support="fixed"),
     {"plinth": "Y+", "plinth_b": "X-", "shelf_01": "Z-", "shelf_01_b": "Z-"}),
    (dict(width=600, height=2100, depth=560, plinth_height=100, niche_heights=(600,), niche_bottom=700,
          door_count=1, shelf_count=1, connector="pocket"),
     {"niche_floor": "Z-", "niche_top": "Z-"}),
])
def test_pocket_holes_go_on_the_hidden_faces(spec, expected):
    from mobilya.domain.drilling import POCKET_ANGLE
    import math
    cabinet = Cabinet(**spec)
    plan = drilling_plan(cabinet)
    parts = parts_of(cabinet)
    for role, face in expected.items():
        pockets = [h for h in plan.for_role(role) if h.purpose == "pocket"]
        assert pockets and {h.face for h in pockets} == {face}, (role, {h.face for h in pockets})
        part = parts[role]
        axis = "XYZ".index(part.thickness_axis)
        for h in pockets:
            # Into the board at the jig angle, towards the end it joins.
            inward = 1 if face[1] == "-" else -1
            assert h.direction[axis] * inward == pytest.approx(math.sin(math.radians(POCKET_ANGLE)))
            end_axis = next(i for i in range(3) if i != axis and abs(h.direction[i]) > 1e-9)
            towards_low_end = h.origin[end_axis] < part.size[end_axis] / 2
            assert (h.direction[end_axis] < 0) == towards_low_end


# --- hinges clear of the boards on their upright ---------------------------------------------------------
@pytest.mark.parametrize("key, overrides", [("wardrobe", dict(shelf_support="fixed")), ("wardrobe", {}),
                                            ("wardrobe_partition", {}), ("kitchen_base", {}), ("kitchen_wall", {}),
                                            ("kitchen_combo_base", {}), ("inset_sideboard", {}),
                                            ("wardrobe", dict(shelf_count=4))])
def test_hinges_stay_clear_of_boards_on_their_upright(key, overrides):
    from mobilya.domain.drilling import HINGE_BOARD_CLEARANCE
    from mobilya.domain.hardware import widest_door_hinges
    cabinet = PRESETS_BY_KEY[key].cabinet(**overrides)
    parts = parts_of(cabinet)
    plan = drilling_plan(cabinet)
    for leaf in cabinet.door_leaves():
        upright = cabinet.hinge_upright(leaf)
        if not upright:
            continue
        side = parts[upright]
        face_x = side.position[0] + (side.size[0] if leaf.hinge_side == "left" else 0)
        boards = [p for p in cabinet.parts() if p.group in ("shelf", "carcass") and p.role != upright
                  and (abs(p.position[0] - face_x) < 1e-6 or abs(p.position[0] + p.size[0] - face_x) < 1e-6)]
        cups = [h for h in plan.holes if h.purpose == "hinge_cup" and h.joint.startswith(f"{leaf.role}-hinge-")]
        assert len(cups) >= 2
        for cup in cups:
            z = parts[cup.role].position[2] + cup.origin[2]
            for board in boards:
                assert not board.position[2] - HINGE_BOARD_CLEARANCE < z < \
                    board.position[2] + board.size[2] + HINGE_BOARD_CLEARANCE, (leaf.role, z, board.role)
        plates = [h for h in plan.for_role(upright) if h.purpose == "hinge_plate" and h.joint.startswith(leaf.role)]
        assert len(plates) == 2 * len(cups)
    assert not [i for i in plan.issues if i.code in ("hinge_board", "collision", "meet")]
    assert not [w for w in check(cabinet) if w.code == "drill_hinge_board"]
    door = max(cabinet.door_leaves(), key=lambda leaf: leaf.size[0])
    assert widest_door_hinges(cabinet) == sorted(
        round(h.origin[2], 1) for h in plan.holes if h.purpose == "hinge_cup" and h.joint.startswith(f"{door.role}-"))


def test_a_hinge_that_cannot_clear_a_shelf_is_reported():
    # Shelves 60 mm apart leave no room for the hinge: the plan and the checks say so.
    cabinet = Cabinet(width=600, height=720, depth=320, door_count=1, shelf_count=8)
    codes = {i.code for i in drilling_plan(cabinet).issues}
    assert "hinge_board" in codes
    assert "drill_hinge_board" in {w.code for w in check(cabinet)}


# --- sink and hob cut-outs: rails instead of the top --------------------------------------------------------
KITCHEN = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)
SINK = dict(cutout="sink", cutout_width=760, cutout_depth=460, cutout_appliance="sink_drainer")
HOB = dict(cutout="hob", cutout_width=560, cutout_depth=490, cutout_appliance="hob_60")
CUTOUT_CABINETS = {
    "sink doors": dict(width=900, door_count=2, shelf_count=1, **KITCHEN, **SINK),
    "sink small": dict(width=600, door_count=1, shelf_count=1, **KITCHEN, cutout="sink", cutout_width=560,
                       cutout_depth=400, cutout_appliance="sink_single"),
    "sink inset": dict(width=900, door_count=2, shelf_count=1, door_overlay="inset", **KITCHEN, **SINK),
    "sink open back": dict(width=900, door_count=2, shelf_count=0, back_type="none", **KITCHEN, **SINK),
    "hob drawers": dict(width=600, drawer_count=3, shelf_count=0, **KITCHEN, **HOB),
    "hob door": dict(width=600, door_count=1, shelf_count=1, **KITCHEN, **HOB),
    "hob push": dict(width=600, door_count=1, shelf_count=1, handle_type="push", **KITCHEN, **HOB),
    "hob open back": dict(width=600, door_count=1, shelf_count=1, back_type="none", **KITCHEN, **HOB),
    "hob combo": dict(PRESETS_BY_KEY["kitchen_combo_base"].spec, worktop_thickness=38, **HOB),
    "oven hob": dict(width=600, niche_heights=(600,), niche_bottom=202, niche_appliances="oven_60", shelf_count=0,
                     **KITCHEN, **HOB),
}


def overlap(low_a, high_a, low_b, high_b):
    return all(min(high_a[i], high_b[i]) - max(low_a[i], low_b[i]) > 1e-6 for i in range(3))


def box(part):
    return part.position, tuple(part.position[i] + part.size[i] for i in range(3))


@pytest.mark.parametrize("name", CUTOUT_CABINETS)
@pytest.mark.parametrize("connector", ["minifix", "confirmat", "dowel", "pocket"])
def test_a_cut_out_cabinet_has_rails_clear_of_the_sink_or_hob(name, connector):
    from mobilya.domain.appliances import appliance_fittings
    from mobilya.domain.production import part_code
    cabinet = Cabinet(**dict(CUTOUT_CABINETS[name], connector=connector))
    parts = parts_of(cabinet)
    assert cabinet.top_rails and "top" not in parts
    back = "back_rail" if cabinet.back_type == "none" else "top_rail_back"
    assert back in parts and (name == "oven hob" or "top_rail_front" in parts)
    # No part meets the appliance stand-ins or another part.
    for fitting in appliance_fittings(cabinet):
        for solid in fitting.solids:
            for part in cabinet.parts():
                assert not overlap(*solid.bounds(), *box(part)), (fitting.key, part.role)
    for a, b in __import__("itertools").combinations(cabinet.parts(), 2):
        assert not overlap(*box(a), *box(b)), (a.role, b.role)
    # The rails are jointed to both sides like the top, and every hole stays in its board.
    plan = drilling_plan(cabinet)
    for role in ("top_rail_front", back):
        if role in parts:
            assert {h.joint.split("-")[1] for h in plan.for_role(role) if h.joint.count("-") >= 2} >= {"left", "right"}
    for hole in plan.holes:
        part = parts[hole.role]
        end = [hole.origin[i] + hole.direction[i] * hole.depth for i in range(3)]
        assert all(-1e-6 <= end[i] <= part.size[i] + 1e-6 for i in range(3)), hole
        axis = "XYZ".index(hole.face[0])
        if hole.face[0] == part.thickness_axis and not hole.through and not hole.angled:
            assert hole.depth <= part.size[axis] - 3 + 1e-6, hole
    assert part_code("top_rail_front") == "87" and part_code("top_rail_back") == "88"
    assert not [i for i in plan.issues if i.code in ("collision", "meet", "outside")]
    if name == "oven hob":      # the oven niche reaches the worktop: no room for a front rail, and the plan says so
        assert "top_rail" in {i.code for i in plan.issues}
    if name == "hob push":
        assert plan.counts["latch"] == 1 and not [i for i in plan.issues if i.code == "latch_mount"]


def test_cut_list_hardware_and_notes_follow_the_rails():
    from mobilya.domain.hardware import drilling_notes
    from mobilya.services.cutlist import from_model
    from tests.helpers import fake_model
    cabinet = Cabinet(**CUTOUT_CABINETS["sink doors"])
    rows = from_model(fake_model(cabinet), "M1-D1")
    ids = " ".join(row.ids for row in rows) if hasattr(rows[0], "ids") else repr(rows)
    assert "M1-D1-87" in ids and "M1-D1-88" in ids and "M1-D1-04" not in ids
    note = next(i.note for i in hardware(cabinet) if i.key == "worktop_screw_4x40")
    assert note == __import__("mobilya.i18n", fromlist=["tr"]).tr("from inside through the top rails")
    assert len(drilling_notes(cabinet)) == len(drilling_notes(Cabinet(**dict(CUTOUT_CABINETS["sink doors"],
                                                                              cutout="none")))) + 2


def test_a_worktop_thick_enough_for_the_hob_keeps_the_top():
    cabinet = Cabinet(**dict(CUTOUT_CABINETS["hob door"], worktop_thickness=60))
    assert not cabinet.top_rails and "top" in parts_of(cabinet)


@pytest.mark.parametrize("spec", [
    dict(width=1200, partition_count=1, door_count=1, shelf_count=1, **KITCHEN, **SINK),
    dict(width=1200, partition_count=1, door_count=1, shelf_count=1, **KITCHEN, cutout="sink", cutout_width=400,
         cutout_position=950),
    dict(width=1200, partition_count=1, door_count=1, shelf_count=1, **dict(KITCHEN, worktop_thickness=60), **HOB),
    dict(width=900, door_count=2, back_type="groove", **KITCHEN, **SINK),
])
def test_no_partition_under_a_cut_out_and_no_grooved_back_without_a_top(spec):
    with pytest.raises(ValueError):
        Cabinet(**spec)


def test_a_partition_beside_the_hob_under_a_thick_worktop_is_fine():
    cabinet = Cabinet(width=1200, partition_count=1, door_count=1, shelf_count=1, **dict(KITCHEN, worktop_thickness=60),
                      cutout="hob", cutout_width=400, cutout_position=900)
    assert "top" in parts_of(cabinet) and "partition_1" in parts_of(cabinet)


# --- worktop numbers that do not change between runs -------------------------------------------------------
def _u_kitchen(extra):
    from mobilya.services.project import next_position
    from tests.helpers import fake_model
    wt = dict(worktop_thickness=38)
    base = Cabinet(width=600, door_count=1, **KITCHEN)
    corner = PRESETS_BY_KEY["corner_base"].cabinet(**wt)
    models = []
    for i, spec in enumerate([base, corner, base, corner] + [base] * extra):
        model = fake_model(spec, f"D{i + 1}")
        model.update(name=f"Cabinet{i:03d}", placement=next_position(models, spec, 0.0))
        models.append(model)
    return models


def _remember(models, pieces):
    """What the FreeCAD layer stores: each cabinet under a board remembers its number."""
    for model in models:
        model["worktop_numbers"] = {}
    for piece in pieces:
        for model in models:
            if model["name"] in piece.units:
                model["worktop_numbers"].setdefault(piece.axis, piece.number)
    return max(p.number for p in pieces) + 1


def test_adding_a_cabinet_does_not_renumber_the_worktops():
    from mobilya.domain.layout import worktop_pieces
    models = _u_kitchen(1)
    before = worktop_pieces(models)
    assert [p.role for p in before] == ["worktop_1", "worktop_2", "worktop_3"]   # an older file: plan order
    following = _remember(models, before)
    grown = _u_kitchen(2)
    for old, new in zip(models, grown):
        new["worktop_numbers"] = old["worktop_numbers"]
    after = worktop_pieces(grown, next_number=following)
    by_first = {p.units[0]: p.role for p in before}
    for piece in after:
        if piece.units[0] in by_first:
            assert piece.role == by_first[piece.units[0]], (piece.units, piece.role)
    # A new run takes the counter, never a number in use.
    third = worktop_pieces(grown + [dict(grown[0], name="Island", label="Ada",
                                         placement={"x": 0.0, "y": -3000.0, "z": 0.0, "rotation": 0.0},
                                         worktop_numbers={})], next_number=following)
    assert sorted(p.number for p in third) == [1, 2, 3, following]


def test_worktops_outside_freecad_are_still_numbered_in_plan_order():
    from mobilya.domain.layout import worktop_pieces
    models = _u_kitchen(2)
    pieces = worktop_pieces(models)
    assert [p.number for p in pieces] == [1, 2, 3]
    assert sorted(pieces, key=lambda p: (p.z, p.x0, -p.y1)) == pieces


# --- solid wood: the figure-8 recess stays inside a thin apron ---------------------------------------------
def test_figure8_recess_never_breaks_through_the_apron():
    from mobilya.domain.solid.checks import joint_issues
    from mobilya.domain.solid.geometry import Cylinder
    from mobilya.domain.solid.model import FIGURE8_WALL, MIN_FIGURE8_RAIL, SolidFurniture
    with pytest.raises(ValueError):
        SolidFurniture(rail_thickness=12, apron_setback=5)
    for thickness in (MIN_FIGURE8_RAIL, 19, 20, 22, 30):
        piece = SolidFurniture(rail_thickness=thickness)
        for apron in (p for p in piece.parts() if p.group == "apron"):
            body = apron.body[0]
            across = 0 if body.size[0] < body.size[1] else 1
            outer_low = apron.role in ("apron_front", "apron_left")   # the inner face is the high one
            for cut in (c for c in apron.cuts if isinstance(c, Cylinder)):
                low, high = cut.bounds()[0][across], cut.bounds()[1][across]
                wall = low - body.low[across] if outer_low else body.low[across] + body.size[across] - high
                assert wall >= FIGURE8_WALL - 1e-6, (thickness, apron.role, wall)
                # The screw (the recess centre) stays in the apron.
                centre = cut.base[across]
                assert body.low[across] < centre < body.low[across] + body.size[across]
        assert not [w for w in joint_issues(piece) if w.code == "fixing_wall"]
    # Thick aprons keep the recess where it always was: 2 mm over the inner face.
    piece = SolidFurniture(rail_thickness=22)
    apron = next(p for p in piece.parts() if p.role == "apron_front")
    cut = next(c for c in apron.cuts if isinstance(c, Cylinder))
    assert cut.base[1] + cut.radius == pytest.approx(apron.body[0].low[1] + apron.body[0].size[1] + 2)


def test_buttons_still_fix_a_16_mm_apron():
    from mobilya.domain.solid.model import SolidFurniture
    SolidFurniture(rail_thickness=16, top_fixing="buttons")
    with pytest.raises(ValueError):
        SolidFurniture(rail_thickness=16, top_fixing="figure8")


# --- Freeniture's own undo knows every Freeniture operation ------------------------------------------------------
@pytest.mark.parametrize("label", ["Create cabinet", "Create kitchen", "Change room", "Fit run to wall",
                                   "Change kitchen units", "Create room", "Delete room", "Create solid-wood piece",
                                   "Change solid-wood piece", "Delete solid-wood piece", "Update cabinet"])
def test_undo_accepts_every_mobilya_operation_in_any_language(label, monkeypatch):
    from mobilya import i18n
    from mobilya.cad import cabinets
    assert cabinets._is_ours(label) and cabinets._is_ours(i18n.load_catalog("tr").get(label, label))

    class Doc:
        UndoNames, RedoNames = [i18n.tr(label)], []
        undone = False

        def undo(self):
            Doc.undone = True

        def recompute(self):
            pass
        Objects = []

    monkeypatch.setattr(cabinets, "document", lambda name: Doc())
    assert cabinets.history("x")["can_undo"]
    cabinets.undo("x")
    assert Doc.undone
    assert not cabinets._is_ours("Move object")          # FreeCAD's own operations stay FreeCAD's


# --- settings that would give impossible holes ---------------------------------------------------------------
@pytest.mark.parametrize("doors", [3, 4, 5, 6])
def test_more_than_two_doors_need_partitions(doors):
    with pytest.raises(ValueError):
        Cabinet(width=1800, height=2000, depth=600, door_count=doors)
    Cabinet(width=1800, height=2000, depth=600, partition_count=2, door_count=2)


@pytest.mark.parametrize("height", [220, 225, 230, 236, 240, 250, 300, 400])
@pytest.mark.parametrize("staggered", [False, True])
def test_two_hinge_cups_never_overlap(height, staggered):
    from mobilya.domain.drilling import HINGE_CUP, HINGE_PLATE_SPREAD, hinge_positions
    low, high = hinge_positions(height, staggered)
    assert high - low >= HINGE_CUP + 2 and low >= 60 and height - high >= 60
    if staggered:       # its plate holes never meet those of the door on the other face of the partition
        for a in hinge_positions(height):
            for b in (low, high):
                for offset in (-HINGE_PLATE_SPREAD, 0, HINGE_PLATE_SPREAD):
                    assert abs(b - a + offset) >= 7, (a, b)


def test_a_short_door_gets_two_separate_cups():
    # A 490 mm drawer leaves a 227 mm door: its two cups (and their plates) used to overlap.
    cabinet = Cabinet(width=600, height=820, depth=560, plinth_height=100, drawer_count=1, drawer_height=490,
                      door_count=1, shelf_count=0)
    door = cabinet.door_leaves()[0]
    assert 220 <= door.size[2] <= 240
    plan = drilling_plan(cabinet)
    cups = sorted(h.origin[2] for h in plan.holes if h.purpose == "hinge_cup")
    assert len(cups) == 2 and cups[1] - cups[0] >= 39
    assert not [i for i in plan.issues if i.code in ("collision", "meet", "door_short")]


@pytest.mark.parametrize("angle, minimum", [(95, 41), (110, 43), (165, 42)])
def test_a_framed_door_needs_room_for_the_hinge_cup(angle, minimum):
    with pytest.raises(ValueError):
        Cabinet(door_count=1, door_style="framed", frame_width=minimum - 1, hinge_angle=angle)
    # Quality round (D2): the cup fits, but keeps MIN_WALL to the panel groove only 10 mm further in.
    cabinet = Cabinet(door_count=1, door_style="framed", frame_width=minimum, hinge_angle=angle)
    assert [i for i in drilling_plan(cabinet).issues if i.code == "cup_stile"]
    cabinet = Cabinet(door_count=1, door_style="framed", frame_width=minimum + 10, hinge_angle=angle)
    assert not [i for i in drilling_plan(cabinet).issues if i.code == "cup_stile"]


@pytest.mark.parametrize("connector", ["minifix", "dowel", "confirmat", "pocket"])
def test_a_foot_under_a_partition_keeps_clear_of_its_joint_holes(connector):
    cabinet = Cabinet(width=1800, height=820, depth=560, partition_count=1, door_count=2, shelf_count=1,
                      base_type="levellers", plinth_height=20, connector=connector)
    plan = drilling_plan(cabinet)
    assert not [i for i in plan.issues if i.code in ("meet", "collision")]
    assert len([h for h in plan.holes if h.purpose == "leveller_insert"]) == 6


# --- L corner: shelf cleats never reach the shelf below ----------------------------------------------------
def test_corner_cleats_need_room_under_each_shelf():
    from mobilya.domain.cabinet import CLEAT_HEIGHT
    with pytest.raises(ValueError):
        PRESETS_BY_KEY["corner_base"].cabinet(shelf_count=12)
    PRESETS_BY_KEY["corner_base"].cabinet(shelf_count=12, corner_cleats=False)
    for count in range(1, 12):
        try:
            cabinet = PRESETS_BY_KEY["corner_base"].cabinet(shelf_count=count)
        except ValueError:
            assert PRESETS_BY_KEY["corner_base"].cabinet(shelf_count=count, corner_cleats=False).shelf_gap < CLEAT_HEIGHT
            continue
        parts = cabinet.parts()
        for a, b in __import__("itertools").combinations(parts, 2):
            assert not overlap(*box(a), *box(b)), (count, a.role, b.role)


# --- solid wood: the shelf slats fit between the legs ------------------------------------------------------
def test_a_shelf_slat_wider_than_the_space_between_the_legs_is_refused():
    from mobilya.domain.solid.checks import joint_issues
    from mobilya.domain.solid.model import SolidFurniture
    narrow = dict(kind="bench", width=350, height=450, end_overhang=10, overhang=10, leg_size=50, top_thickness=28,
                  apron_height=80, stretchers="box", shelf_height=200, slat_width=200)
    with pytest.raises(ValueError):
        SolidFurniture(length=220, **narrow)
    fits = SolidFurniture(length=320, **narrow)               # exactly 200 mm between the legs
    assert not [w for w in joint_issues(fits) if w.code == "part_collision"]


# --- one broken panel elsewhere does not roll back every change ---------------------------------------------
class _Box:
    XMin = YMin = ZMin = 0.0
    XMax = YMax = ZMax = 1.0


class _Shape:
    ShapeType = "Solid"
    BoundBox = _Box()

    def __init__(self, valid):
        self.valid = valid
        self.Solids = [object()]

    def isNull(self):
        return False

    def isValid(self):
        return self.valid

    def hashCode(self):
        return id(self)


class _Panel:
    FurnitureRole = "left"
    State = []

    def __init__(self, name, valid):
        self.Name = self.Label = name
        self.Shape = _Shape(valid)

    def isDerivedFrom(self, kind):
        return kind == "Part::Box"


class _Doc:
    def __init__(self, objects):
        self.Objects = objects
        self.log = []

    def openTransaction(self, label):
        self.log.append("open")

    def commitTransaction(self):
        self.log.append("commit")

    def abortTransaction(self):
        self.log.append("abort")

    def recompute(self):
        return None


def test_a_panel_broken_before_the_change_does_not_roll_it_back():
    from mobilya.cad.document_ops import transaction
    doc = _Doc([_Panel("Elsewhere", valid=False), _Panel("Mine", valid=True)])
    with transaction(doc, "Resize cabinet"):
        pass
    assert doc.log == ["open", "commit"]
    # A panel the change breaks still rolls it back.
    with pytest.raises(RuntimeError):
        with transaction(doc, "Resize cabinet"):
            doc.Objects[1].Shape = _Shape(False)
    assert doc.log[-1] == "abort"


# --- broad regression: every preset × connector × shelf support ---------------------------------------------
def _jointed(cabinet, a, b):
    """Overlaps that are joinery, not collisions: a back in the grooves of the carcass, the tongues of a framed
    door's rails and its centre panel in the grooves of the frame (never deeper than the groove)."""
    from mobilya.domain.cabinet import FRAME_GROOVE
    depth = min(min(box(a)[1][i], box(b)[1][i]) - max(box(a)[0][i], box(b)[0][i]) for i in range(3))
    roles = {a.role, b.role}
    if cabinet.back_type == "groove" and "back" in roles and roles & {"left", "right", "bottom", "top"}:
        return depth <= cabinet.groove_depth + 1e-6
    prefix = {r.rsplit("_", 1)[0].removesuffix("_stile").removesuffix("_rail") for r in roles}
    if len(prefix) == 1 and all(r.startswith("door_") for r in roles) and cabinet.door_style == "framed":
        return depth <= FRAME_GROOVE + 1e-6
    return False


def _regression_configs():
    from mobilya.domain.drilling import CONNECTORS, SHELF_SUPPORTS
    from mobilya.domain.presets import PRESETS
    configs = []
    for preset in PRESETS:
        variants = [("", {})]
        if preset.key.startswith("kitchen_") and preset.elevation == 0:      # base units also under a sink or hob
            variants += [("", dict(worktop_thickness=38, **SINK)), ("", dict(worktop_thickness=38, **HOB))]
        bays = preset.spec.get("partition_count", 0) + 1
        if bays > 1:                # every bay its own number of shelves (the preset's rails sat in its own gaps)
            variants.append(("+bays", dict(bay_shelves=tuple(2 * bay + 1 for bay in range(bays)), gap_fittings=())))
        for suffix, variant in variants:
            for connector in CONNECTORS:
                for support in SHELF_SUPPORTS:
                    configs.append((preset.key + suffix, variant.get("cutout", "none"), connector, support,
                                    dict(preset.spec, connector=connector, shelf_support=support, **variant)))
    return configs


@pytest.mark.parametrize("key, cutout, connector, support, spec", _regression_configs(),
                         ids=[f"{k}-{c}-{n}-{s}" for k, c, n, s, _ in _regression_configs()])
def test_no_part_overlaps_and_no_hole_deeper_than_its_board(key, cutout, connector, support, spec):
    import itertools
    from mobilya.domain.drilling import MIN_WALL
    try:
        cabinet = Cabinet(**spec)
    except ValueError:
        assert cutout != "none"          # only a cut-out may refuse a preset (e.g. a sink over drawers)
        return
    parts = cabinet.parts()
    for a, b in itertools.combinations(parts, 2):
        if overlap(*box(a), *box(b)):
            assert _jointed(cabinet, a, b), (a.role, b.role)
    from mobilya.domain.appliances import appliance_fittings
    for fitting in appliance_fittings(cabinet):          # nor does any part meet the sink or the hob
        for solid in fitting.solids:
            assert not [p.role for p in parts if overlap(*solid.bounds(), *box(p))], fitting.key
    by_role = {p.role: p for p in parts}
    for hole in drilling_plan(cabinet).holes:
        part = by_role[hole.role]
        end = [hole.origin[i] + hole.direction[i] * hole.depth for i in range(3)]
        assert all(-1e-6 <= end[i] <= part.size[i] + 1e-6 for i in range(3)), hole
        thickness = part.size["XYZ".index(part.thickness_axis)]
        if hole.face[0] == part.thickness_axis and not hole.angled:
            if hole.through:
                assert hole.depth == pytest.approx(thickness), hole
            else:
                assert hole.depth <= thickness - MIN_WALL + 1e-6, hole
