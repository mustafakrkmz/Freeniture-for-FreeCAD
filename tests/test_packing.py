"""Flat-pack packing (mobilya.domain.packing): limits, no overlaps, every piece accounted for, fronts on top."""
from collections import Counter
import random
from types import SimpleNamespace

import pytest

from mobilya.domain.packing import (Piece, PackingOptions, board_weight, density, pack, pieces_from_cabinet)
from mobilya.domain.presets import PRESETS_BY_KEY

EPS = 1e-6


def _boxes(package):
    return [((p.x, p.y, p.z), tuple(a + b for a, b in zip((p.x, p.y, p.z), p.size))) for p in package.placed]


def check(plan, pieces, options):
    """The invariants every plan keeps."""
    limits = sorted((options.max_length, options.max_width, options.max_height), reverse=True)
    for package in plan.packages:
        outer = sorted(package.outer, reverse=True)
        assert all(size <= limit + EPS for size, limit in zip(outer, limits)), (package.number, package.outer)
        assert package.weight <= options.max_weight + EPS
        if options.max_girth:
            assert outer[0] + 2 * (outer[1] + outer[2]) <= options.max_girth + EPS
        boxes = _boxes(package)
        for low, high in boxes:
            assert all(l >= -EPS and h <= size + EPS for l, h, size in zip(low, high, package.inner))
        for i, (low, high) in enumerate(boxes):
            for low2, high2 in boxes[i + 1:]:
                assert any(high[k] <= low2[k] + EPS or high2[k] <= low[k] + EPS for k in range(3)), \
                    (package.number, low, high, low2, high2)
        fragile = [p for p in package.placed if p.piece.fragile]
        sturdy = [p for p in package.placed if not p.piece.fragile]
        if fragile and sturdy:
            assert max(p.z + p.size[2] for p in sturdy) <= min(p.z for p in fragile) + EPS
        assert 0 < package.fill <= 1 + EPS
    packed = [p.piece.id for package in plan.packages for p in package.placed]
    reported = [item.piece.id for item in plan.unpacked]
    assert Counter(packed + reported) == Counter(piece.id for piece in pieces)
    assert all(item.reason for item in plan.unpacked)
    assert [package.number for package in plan.packages] == list(range(1, len(plan.packages) + 1))


def _board(i, length, width, thickness=18.0, cabinet="A", fragile=False, material="Suntalam"):
    return Piece(f"p{i}", f"Piece {i}", length, width, thickness, material, cabinet,
                 board_weight(length, width, thickness, material), fragile)


def _random_pieces(seed, count=120):
    rng = random.Random(seed)
    pieces = []
    for i in range(count):
        length, width = rng.randint(100, 2200), rng.randint(60, 700)
        pieces.append(_board(i, length, width, rng.choice((8.0, 16.0, 18.0, 25.0)), rng.choice("ABC"),
                             rng.random() < 0.2, rng.choice(("Suntalam", "MDF", "HDF"))))
    return pieces


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("options", [PackingOptions(), PackingOptions(keep_cabinets_apart=False),
                                     PackingOptions(fronts_apart=True, allow_turning=False),
                                     PackingOptions(max_length=1200, max_width=600, max_height=600, max_weight=25,
                                                    max_girth=3600, padding=20)])
def test_random_pieces_keep_every_rule(seed, options):
    pieces = _random_pieces(seed)
    check(pack(pieces, options), pieces, options)


def test_the_same_pieces_give_the_same_plan():
    pieces = _random_pieces(7)
    assert pack(pieces) == pack(list(pieces))


@pytest.mark.parametrize("key", ["kitchen_base", "bookcase_split"])
def test_a_real_cabinet_packs(key):
    pieces = pieces_from_cabinet(PRESETS_BY_KEY[key].cabinet(), key)
    options = PackingOptions()
    plan = pack(pieces, options)
    check(plan, pieces, options)
    assert plan.packages and not plan.unpacked
    assert plan.weight == pytest.approx(sum(piece.weight for piece in pieces))
    assert plan.volume > sum(piece.volume for piece in pieces) / 1e9
    assert any(piece.fragile for piece in pieces)
    assert all(package.cabinets == (key,) for package in plan.packages)


def test_kitchen_base_fits_one_parcel_with_the_door_on_top():
    plan = pack(pieces_from_cabinet(PRESETS_BY_KEY["kitchen_base"].cabinet(), "Base"))
    assert len(plan.packages) == 1
    assert plan.packages[0].placed[-1].piece.id == "Base:door_1"


def test_two_cabinets_apart_or_mixed():
    pieces = pieces_from_cabinet(PRESETS_BY_KEY["kitchen_base"].cabinet(), "A") + \
        pieces_from_cabinet(PRESETS_BY_KEY["bookcase_split"].cabinet(), "B")
    apart = pack(pieces, PackingOptions(keep_cabinets_apart=True))
    mixed = pack(pieces, PackingOptions(keep_cabinets_apart=False))
    check(apart, pieces, apart.options)
    check(mixed, pieces, mixed.options)
    assert all(len(package.cabinets) == 1 for package in apart.packages)
    assert [package.cabinets for package in apart.packages][0] == ("A",)
    assert len(mixed.packages) <= len(apart.packages)


def test_fronts_apart_and_no_turning():
    pieces = pieces_from_cabinet(PRESETS_BY_KEY["bookcase_split"].cabinet(), "B")
    plan = pack(pieces, PackingOptions(fronts_apart=True, allow_turning=False))
    check(plan, pieces, plan.options)
    assert all(len({p.piece.fragile for p in package.placed}) == 1 for package in plan.packages)
    assert not any(p.turned for package in plan.packages for p in package.placed)


def test_boards_of_one_footprint_are_stacked():
    pieces = [_board(i, 800, 500) for i in range(5)]
    plan = pack(pieces)
    assert len(plan.packages) == 1
    assert plan.packages[0].inner == (800, 500, 90)
    assert plan.packages[0].outer == (820, 520, 110)
    assert plan.packages[0].fill == pytest.approx(1.0)


def test_small_boards_fill_the_gap_beside_a_large_one():
    pieces = [_board(0, 1000, 600), _board(1, 1000, 300), _board(2, 1000, 300)]
    plan = pack(pieces)
    assert len(plan.packages) == 1 and plan.packages[0].inner == (1000, 600, 36)


def test_weight_splits_the_packages():
    pieces = [_board(i, 1000, 600, 18) for i in range(10)]      # 7 kg each
    plan = pack(pieces, PackingOptions(max_weight=30))
    check(plan, pieces, plan.options)
    assert [len(package.placed) for package in plan.packages] == [4, 4, 2]


def test_what_fits_no_package_is_reported_with_its_reason():
    long, heavy, wide = _board(0, 2600, 400), _board(1, 1000, 600, 25.0, material="Cam"), _board(2, 1000, 400)
    options = PackingOptions(max_weight=30, max_girth=1900)
    plan = pack([long, heavy, wide], options)
    reasons = {item.piece.id: item.reason for item in plan.unpacked}
    assert set(reasons) == {"p0", "p1", "p2"}
    assert "2500" in reasons["p0"] and "30" in reasons["p1"] and "1900" in reasons["p2"]
    assert not plan.packages and plan.summary()[0].startswith("0")


def test_summary_is_translated():
    plan = pack([_board(0, 800, 500), _board(1, 400, 300, fragile=True)])
    lines = plan.summary()
    assert len(lines) == 1 + len(plan.packages)
    assert "paket" in lines[0] and lines[1].startswith("Paket 1:")


def test_density_and_weight():
    assert density("Suntalam Meşe") == 650 and density("MDF Lam") == 750 and density("HDF") == 850
    assert density("Glass") == 2500 and density("Ceviz masif") == 700
    assert board_weight(1000, 1000, 18, "Suntalam") == pytest.approx(11.7)


def _part(role, size, axis, group="carcass", material="Suntalam", bought="", grain=""):
    return SimpleNamespace(role=role, display_name=role.title(), size=size, thickness_axis=axis, material=material,
                           group=group, bought=bought, grain_axis=grain)


def test_pieces_from_a_cabinet():
    cabinet = SimpleNamespace(parts=lambda: (
        _part("left", (18.0, 552.0, 802.0), "X"),
        _part("door_1", (597.0, 18.0, 717.0), "Y", group="front"),
        _part("shelf_glass", (560.0, 500.0, 6.0), "Z", group="shelf", material="Glass"),
        _part("side_metal", (12.0, 450.0, 90.0), "X", group="drawer", bought="Metal drawer side"),
        _part("grained", (300.0, 18.0, 700.0), "Y", grain="X")))
    pieces = {piece.id: piece for piece in pieces_from_cabinet(cabinet, "K1")}
    assert set(pieces) == {"K1:left", "K1:door_1", "K1:shelf_glass", "K1:grained"}
    left = pieces["K1:left"]
    assert (left.length, left.width, left.thickness, left.cabinet) == (802, 552, 18, "K1")
    assert left.weight == pytest.approx(0.802 * 0.552 * 0.018 * 650)
    assert not left.fragile and pieces["K1:door_1"].fragile and pieces["K1:shelf_glass"].fragile
    assert (pieces["K1:grained"].length, pieces["K1:grained"].width) == (300, 700)
    assert pieces_from_cabinet(cabinet)[0].id == "left"


# --- November 2026: the lowest volume (one box) and the back split suggested ----------------------------------------

@pytest.mark.parametrize("seed", range(3))
def test_one_box_holds_every_piece(seed):
    pieces = _random_pieces(seed, 60)
    options = PackingOptions(single_box=True)
    plan = pack(pieces, options)
    assert len(plan.packages) == 1 and not plan.unpacked
    check(plan, pieces, PackingOptions(max_length=1e9, max_width=1e9, max_height=1e9, max_weight=1e9))


def test_one_box_lays_boards_side_by_side_when_it_is_smaller():
    """Four 1000 × 300 boards: two side by side in two layers (1000 × 600 × 36) is no larger than one stack of four,
    and a long board beside them makes a wider footprint pay."""
    pieces = [_board(i, 1000, 300) for i in range(4)] + [_board(9, 1000, 600)]
    plan = pack(pieces, PackingOptions(single_box=True, padding=0))
    package = plan.packages[0]
    assert package.inner[2] == pytest.approx(54) and sorted(package.inner[:2]) == [600, 1000]


def test_one_box_is_never_larger_than_the_limited_plan_in_one_package():
    from mobilya.domain.cabinet import Cabinet
    pieces = pieces_from_cabinet(Cabinet(), "A")
    one = pack(pieces, PackingOptions(single_box=True))
    loose = pack(pieces, PackingOptions(max_weight=1e9, max_height=2000))
    assert len(loose.packages) == 1 and one.volume <= loose.volume + 1e-9


def test_a_back_larger_than_the_rest_is_suggested_split():
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.packing import suggest_back_splits
    wardrobe = Cabinet(width=1000, height=2000, depth=600, partition_count=1)
    found = suggest_back_splits([("w", wardrobe, "W")], PackingOptions(single_box=True))
    assert len(found) == 1 and dict(found[0].values)["back_split"] == "bays"      # no profile beats a few litres
    assert found[0].profiles == 0 and found[0].volume_after < found[0].volume_before
    assert "W" in found[0].text()
    split = Cabinet(width=1000, height=2000, depth=600, partition_count=1, back_split="bays")
    assert not suggest_back_splits([("w", split, "W")], PackingOptions(single_box=True))     # the user's own split
    narrow = Cabinet(width=400, height=720, depth=560)                     # the back is no larger than the sides
    assert not suggest_back_splits([("n", narrow, "N")], PackingOptions(single_box=True))


@pytest.mark.parametrize("count", [2, 3, 5])
def test_every_piece_in_so_many_boxes(count):
    pieces = _random_pieces(7, 40)
    plan = pack(pieces, PackingOptions(box_count=count))
    assert len(plan.packages) == count and not plan.unpacked and not plan.notes
    check(plan, pieces, PackingOptions(max_length=1e9, max_width=1e9, max_height=1e9, max_weight=1e9))


def test_more_boxes_than_pieces_and_one_box():
    pieces = [_board(i, 600, 400) for i in range(3)]
    plan = pack(pieces, PackingOptions(box_count=5))
    assert len(plan.packages) == 3 and plan.notes
    one = pack(pieces, PackingOptions(box_count=1))
    assert one.volume == pytest.approx(pack(pieces, PackingOptions(single_box=True)).volume)


def test_pieces_packed_together_in_a_box_of_their_own():
    pieces = _random_pieces(3, 30)
    group = tuple(p.id for p in pieces[:4])
    for options in (PackingOptions(single_box=True, together=(group,)), PackingOptions(box_count=3, together=(group,)),
                    PackingOptions(together=(group,), max_height=2000, max_weight=1e9)):
        plan = pack(pieces, options)
        boxes = [package for package in plan.packages if any(p.piece.id in group for p in package.placed)]
        assert len(boxes) == 1 and sorted(p.piece.id for p in boxes[0].placed) == sorted(group)
    assert len(pack(pieces, PackingOptions(box_count=3, together=(group,))).packages) == 3
    short = pack(pieces, PackingOptions(box_count=1, together=(group,)))
    assert len(short.packages) == 2 and short.notes                  # the group and the rest: two at least


def test_ids_by_the_model_name_when_two_cabinets_share_a_name():
    from mobilya.domain.cabinet import Cabinet
    a, b = pieces_from_cabinet(Cabinet(), "Base", "m1"), pieces_from_cabinet(Cabinet(), "Base", "m2")
    assert not {p.id for p in a} & {p.id for p in b} and {p.cabinet for p in a + b} == {"Base"}


def test_a_cost_line_left_out():
    from mobilya.services.costing import CostEstimate, CostLine
    cost = CostEstimate([CostLine("Sheet", "a", 2, "sheets", 100.0, ("sheet", "A", 18.0)),
                         CostLine("Hardware", "b", 4, "pcs", None, ("hardware", "hinge"))], "TL")
    box = CostLine("Packaging", "boxes", 3.5, "m²", 10.0, ("carton", "carton_m2_C"))
    chosen = cost.choosing([["sheet", "A", 18.0], ("hardware", "hinge")], [box])
    assert chosen.total == pytest.approx(35) and len(chosen.left_out) == 2 and not chosen.unpriced
    assert cost.choosing([], [box]).total == pytest.approx(235)


# --- November 2026: as few boxes as a weight allows ------------------------------------------------------------------

@pytest.mark.parametrize("limit", [12.0, 20.0, 30.0, 60.0])
def test_by_weight_every_box_within_the_weight_and_no_more_boxes_than_the_greedy(limit):
    pieces = _random_pieces(7, 40)
    pieces = [p for p in pieces if p.weight <= limit]
    plan = pack(pieces, PackingOptions(box_weight=limit))
    check(plan, pieces, PackingOptions(max_length=1e9, max_width=1e9, max_height=1e9, max_weight=limit))
    assert not plan.unpacked
    assert all(package.weight <= limit + EPS for package in plan.packages)
    total = sum(p.weight for p in pieces)
    assert len(plan.packages) >= -(-total // limit)                 # never fewer than the weight allows
    assert len(plan.packages) <= -(-total // limit) * 2 + 1


def test_by_weight_reports_a_board_heavier_than_a_box_and_keeps_groups_together():
    pieces = [_board(1, 2000, 600, 25.0), _board(2, 400, 300), _board(3, 500, 300), _board(4, 600, 300)]
    heavy = pieces[0].weight
    plan = pack(pieces, PackingOptions(box_weight=heavy - 1, together=(("p3", "p4"),)))
    assert [item.piece.id for item in plan.unpacked] == ["p1"] and "kg" in plan.unpacked[0].reason
    assert any(sorted(p.piece.id for p in package.placed) == ["p3", "p4"] for package in plan.packages)
    assert sum(len(package.placed) for package in plan.packages) == 3


def test_by_weight_one_box_when_everything_is_light_enough():
    preset = PRESETS_BY_KEY["kitchen_base"].cabinet()
    pieces = pieces_from_cabinet(preset, "A")
    total = sum(p.weight for p in pieces)
    plan = pack(pieces, PackingOptions(box_weight=total + 1))
    assert len(plan.packages) == 1
    single = pack(pieces, PackingOptions(single_box=True))
    assert plan.volume <= single.volume * 1.0001
    halves = pack(pieces, PackingOptions(box_weight=total / 2 + 0.5))
    assert len(halves.packages) >= 2 and all(p.weight <= total / 2 + 0.5 + EPS for p in halves.packages)
