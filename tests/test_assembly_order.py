"""December 2026: the order of the assembly guide follows from the joints (``services.assembly_order``): no board
without support, no board between two that its bolts and dowels already stand out of; the hardware at the step that
uses it."""
from itertools import permutations

import pytest

from mobilya.domain.drilling import drilling_plan
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.services import assembly_order
from mobilya.services.assembly import CARCASS_STAGES, guide
from mobilya.services.assembly_order import PUSHED, joint_boards, mounting_order, towards


def _guide(key, **overrides):
    return guide(PRESETS_BY_KEY[key].cabinet(**overrides), key)


def _steps_with(found, word):
    return [s.stage for s in found.steps if any(word in i.key for i in s.items)]


@pytest.mark.parametrize("key", sorted(PRESETS_BY_KEY))
def test_every_board_is_supported_and_goes_in_with_one_straight_move(key):
    found = _guide(key)
    boards = {p.role: p for p in found.cabinet.parts()}
    holes = drilling_plan(found.cabinet).holes
    pushed = {h.joint for h in holes if h.joint and h.purpose.startswith(PUSHED)}
    neighbours: dict[str, dict[str, tuple]] = {}
    for joint, roles in joint_boards(holes, boards).items():
        if joint in pushed and len(roles) == 2:
            a, b = sorted(roles)
            way = towards(boards[a], boards[b])
            if way is not None:
                neighbours.setdefault(a, {})[b] = way
                neighbours.setdefault(b, {})[a] = (way[0], -way[1])
    there: list[str] = []
    for step in found.steps:
        if step.stage == "aside":               # put together beside the cabinet: pushed together along one axis
            assert len({way[0] for a in step.new for b, way in neighbours[a].items() if b in step.new}) == 1
            continue
        if step.stage == "group":               # fitted as one: one straight move for all its boards
            assert len({way for a in step.group for b, way in neighbours[a].items() if b in there}) == 1
            there += step.group
        for role in step.new:
            if step.stage in (*CARCASS_STAGES, "start"):
                ways = {way for other, way in neighbours.get(role, {}).items() if other in there}
                assert len(ways) <= 1, (role, there)
                floor = all(boards[r].group == "plinth" for r in [*there, role])
                assert not there or floor or any(
                    towards(boards[role], boards[other]) is not None for other in there), role
            there.append(role)
        assert not step.care


def test_an_upright_between_shelves_goes_in_after_the_shelf_it_stands_on():
    mounted = [role for step in _guide("bookcase_split").steps for role in step.new]
    assert mounted.index("shelf_01") < mounted.index("upright_b1g2_1")
    assert mounted.index("shelf_02") < mounted.index("left") and mounted.index("shelf_02") < mounted.index("right")


def test_a_board_between_the_sides_goes_in_before_the_second_side():
    steps = _guide("kitchen_combo_base").steps
    assert [s.stage for s in steps][:4] == ["start", "fixed", "sides", "top"]
    assert steps[0].new[0] == "left" and set(steps[0].new) == {"left", "plinth", "bottom"}
    assert dict(steps[1].ways)["divider"] == (0, -1)            # pushed onto the left side


def test_a_back_in_grooves_before_the_board_that_closes_them():
    over = [role for step in _guide("wardrobe_partition").steps for role in step.new]
    assert over.index("back") < over.index("top") and over.index("back") > over.index("right")
    inside = _guide("wardrobe_partition", top_mount="inside")
    order = [role for step in inside.steps for role in step.new]
    assert order.index("top") < order.index("back") < order.index("right")


@pytest.mark.parametrize("connector, word", [("cabineo", "lamello"), ("angle", "angle_connector"),
                                             ("pocket", "pocket_screw"), ("confirmat", "confirmat_7"),
                                             ("dowel", "dowel")])
def test_the_connectors_are_at_the_steps_that_make_the_joints(connector, word):
    assert _steps_with(_guide("wardrobe_partition", connector=connector), word) == ["start", "sides", "partitions", "top"]


def test_the_workshops_own_connector_is_at_the_steps_that_make_the_joints():
    from tests.test_own_connectors import CAM
    found = _guide("wardrobe_partition", connector="own", own_connector=CAM)
    assert _steps_with(found, "own_") == ["start", "sides", "partitions", "top"]


def test_the_fittings_are_at_their_steps():
    assert _steps_with(_guide("wardrobe"), "euro_screw") == ["doors"]
    assert _steps_with(_guide("gola_drawer_base"), "gola") == ["inside"]
    assert _steps_with(_guide("sliding_wardrobe"), "rail_oval") == ["inside"]
    assert _steps_with(_guide("sliding_wardrobe"), "sliding_track_top") == ["doors"]
    assert _steps_with(_guide("handleless_wall"), "push_latch") == ["doors"]
    assert _steps_with(_guide("inset_sideboard"), "insert_m8") == ["start"]
    assert _steps_with(_guide("corner_base"), "cleat_screw") == ["back"]
    assert _steps_with(_guide("dining_table"), "leg_") == ["top"]            # no bottom: the legs are the top's
    clipped = _guide("kitchen_base", base_type="plinth_legs")
    assert _steps_with(clipped, "plinth_clip") == ["clip"] and clipped.steps[0].stage == "start"


def test_tables_beds_and_l_corners_have_their_own_steps():
    assert not any("bottom" in s.title for s in _guide("desk").steps)
    bed = _guide("bed_double").steps
    assert [s.stage for s in bed] == ["start", "fixed", "sides", "head", "finish"]
    corner = _guide("corner_base").steps
    assert [s.stage for s in corner if "corner_end" in s.new] == ["sides"]
    assert [s.stage for s in corner if "shelf_01_cleat" in s.new] == ["back"]


class _Board:
    def __init__(self, position, size):
        self.position, self.size = position, size


class _Hole:
    def __init__(self, joint, role, purpose="dowel_edge"):
        self.joint, self.role, self.purpose = joint, role, purpose


def _joined(*pairs):
    return [_Hole(f"{a}-{b}-1", role) for a, b in pairs for role in (a, b)]


def test_a_board_that_cannot_go_in_straight_is_named():
    """A pinwheel of four boards: every one has a joint along X and one along Z, so the last cannot go in straight."""
    boards = {"floor": _Board((0, 0, 0), (90, 50, 10)), "a": _Board((0, 0, 10), (10, 50, 90)),
              "lid": _Board((10, 0, 90), (90, 50, 10)), "b": _Board((90, 0, 0), (10, 50, 90))}
    stages = {"floor": "bottom", "a": "sides", "b": "sides", "lid": "top"}
    order = ["bottom", "sides", "top"]
    open_ring = mounting_order(boards, stages, order, _joined(("a", "floor"), ("lid", "a"), ("lid", "b")))
    assert not any(p.tight for p in open_ring)
    ring = mounting_order(boards, stages, order, _joined(("a", "floor"), ("lid", "a"), ("lid", "b"), ("b", "floor")))
    assert [p.tight for p in ring] == [False, False, False, True]


def test_the_search_finds_what_trying_every_order_finds():
    cabinet = PRESETS_BY_KEY["kitchen_combo_base"].cabinet()
    boards = {p.role: p for p in cabinet.parts()}
    holes = drilling_plan(cabinet).holes
    stages = {"plinth": "base", "bottom": "bottom", "left": "sides", "right": "sides", "divider": "fixed", "top": "top"}
    found = mounting_order(boards, stages, list(CARCASS_STAGES), holes)
    pushed = {h.joint for h in holes if h.joint and h.purpose.startswith(PUSHED)}
    pairs = [sorted(roles) for joint, roles in joint_boards(holes, boards).items() if joint in pushed and
             len(roles) == 2 and roles <= set(stages)]

    def cost(order):
        tight = changes = 0
        for index, role in enumerate(order):
            there = order[:index]
            others = [b if a == role else a for a, b in pairs if role in (a, b)]
            tight += max(len({towards(boards[role], boards[o]) for o in others if o in there}) - 1, 0)
            if there and not any(towards(boards[role], boards[o]) is not None for o in there):
                tight += 100
            changes += not there or stages[there[-1]] != stages[role]
        return tight, changes

    assert cost([p.role for p in found]) == min(cost(list(order)) for order in permutations(stages))


def test_a_wide_open_bookcase_is_worked_out_quickly():
    import time
    started = time.perf_counter()
    found = _guide("open_bookcase")
    assert time.perf_counter() - started < 5 and assembly_order.WIDTH == 200
    assert len(found.steps) == 9


def test_notes_on_the_turkish_drawer_steps_and_the_warning_on_the_page():
    from mobilya.services.assembly_notes import check_page
    for page in ("cover", "parts", "3", "D1", "Ç1", "Ç12"):
        assert check_page(page) == page
    with pytest.raises(ValueError):
        check_page("XX1")


def test_boards_that_cannot_go_in_later_are_put_together_aside():
    """An upright dowelled between two fixed shelves: the three go in as one, after the side with plinth and bottom."""
    cabinet = PRESETS_BY_KEY["bookcase"].cabinet(
        connector="dowel", shelf_count=3, fixed_shelves=("shelf_01", "shelf_02", "shelf_03"), splits=("B1G2 x = =",))
    steps = guide(cabinet, "x").steps
    assert [s.stage for s in steps][:3] == ["start", "aside", "group"]
    assert steps[1].new == steps[2].group == ("shelf_01", "upright_b1g2_1", "shelf_02")
    assert steps[0].new[0] == "left" and steps[1].glue and "glue" in steps[1].tools


def test_glue_only_where_dowels_alone_hold():
    assert not any(s.glue for s in _guide("wardrobe_partition", connector="confirmat").steps)
    assert not any(s.glue for s in _guide("wardrobe").steps)


@pytest.mark.parametrize("key", ["wardrobe_partition", "sliding_wardrobe", "open_bookcase", "corner_base"])
def test_a_board_has_room_to_slide_onto_its_dowels(key):
    """Version 4: shelves dowelled to a partition and screwed to a side go in before the side stands behind them."""
    found = _guide(key, connector="confirmat", shelf_support="fixed")
    boards = {p.role: p for p in found.cabinet.parts()}
    there: list[str] = []
    for step in found.steps:
        for role, (axis, sign) in step.ways if step.stage in (*CARCASS_STAGES, "start") else ():
            assert not any(towards(boards[role], boards[other]) == (axis, -sign) for other in there), role
        assert not step.care
        there += step.new


def test_a_back_in_a_rabbet_is_nailed_at_its_step():
    assert _steps_with(_guide("kitchen_wall", back_type="rabbet"), "back_nail") == ["back"]
    assert not _steps_with(_guide("kitchen_wall", back_type="groove"), "back_nail")


def test_the_last_step_weighs_the_doors_and_the_drawers_too():
    """The whole cabinet is moved to its place: every board counts, not the carcass alone."""
    found = _guide("wardrobe")
    assert found.steps[-1].stage == "finish" and f"{found.weight:.0f} kg" in found.steps[-1].reason


def test_the_same_carcass_is_searched_once(monkeypatch):
    from mobilya.domain.presets import PRESETS
    from mobilya.services import assembly_order
    from mobilya.services.assembly import guide
    cabinet = next(p for p in PRESETS if p.key == "open_bookcase").cabinet()
    first = guide(cabinet)
    monkeypatch.setattr(assembly_order, "_search", lambda *_: pytest.fail("searched again"))
    again = guide(cabinet)
    assert [s.title for s in again.sequence()] == [s.title for s in first.sequence()]
    assert len(assembly_order._orders) <= assembly_order.REMEMBERED


def test_a_bed_has_no_filler_up_to_the_ceiling():
    from dataclasses import replace
    from mobilya.domain.hardware import hardware
    from mobilya.domain.presets import PRESETS
    from mobilya.services.assembly import guide
    bed = replace(next(p for p in PRESETS if p.key == "bed_double").cabinet(), filler_top=40)
    assert bed.filler_top == 0 and not any(p.role.startswith("filler") for p in bed.parts())
    assert hardware(bed) and guide(bed).sequence()


@pytest.mark.parametrize("overrides", [{"partition_count": 3}, {"partition_count": 4, "connector": "confirmat"}])
def test_leaving_hopeless_orders_out_early_finds_the_same_order(monkeypatch, overrides):
    """The search is told what it has to do better than; what it finds is what the whole search finds."""
    whole, asked = assembly_order._search, []

    def compared(relations, groups, width=assembly_order.WIDTH, below=None):
        found = whole(relations, groups, width, below)
        everything = whole(relations, groups, width)
        asked.append(below)
        assert found == (everything if below is None or everything[0][0] < below else None)
        return found
    monkeypatch.setattr(assembly_order, "_search", compared)
    assembly_order._orders.clear()
    _guide("open_bookcase", **overrides)
    assert asked
