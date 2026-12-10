"""December 2026: a back split into pieces beside a bent edge. Only the pieces the arc reaches lose a corner (each
the part of the arc over it); the other pieces stay plain rectangles."""
import math

import pytest

from mobilya.domain import board_shape
from mobilya.domain.cabinet import Cabinet, BACK_PIECE_SHORTER


def backs(cabinet: Cabinet) -> dict:
    return {p.role: p for p in cabinet.parts() if p.role == "back" or p.role.startswith("back_")}


@pytest.mark.parametrize("edge, shaped", [("top_left", "back"), ("bottom_left", "back"), ("top_right", "back_3")])
def test_only_the_piece_at_the_bent_edge_loses_its_corner_across_the_width(edge, shaped):
    pieces = backs(Cabinet(width=1200, height=2000, back_split="count", back_split_count=3,
                           bends=(f"{edge} radius=150",)))
    assert set(pieces) == {"back", "back_2", "back_3"}
    assert {role for role, p in pieces.items() if p.shape} == {shaped}


@pytest.mark.parametrize("edge, shaped", [("top_left", "back_3"), ("top_right", "back_3"), ("bottom_left", "back")])
def test_only_the_piece_at_the_bent_edge_loses_its_corner_across_the_height(edge, shaped):
    pieces = backs(Cabinet(width=1200, height=2000, back_split="count", back_split_count=3, back_split_axis="height",
                           bends=(f"{edge} radius=150",)))
    assert {role for role, p in pieces.items() if p.shape} == {shaped}
    piece = pieces[shaped]
    length, width = board_shape.board_size(piece.size, piece.thickness_axis)
    assert all(-0.01 <= u <= length + 0.01 and -0.01 <= v <= width + 0.01 for u, v, _ in piece.shape)


def test_pieces_the_arc_runs_over_share_it():
    """A 100 mm piece at the edge of a 150 mm bend: the arc goes on into the next piece, and the two together
    are the whole back less the cut between them (each piece 1 mm shorter there, 99 to 101 mm)."""
    bend = ("top_left radius=150",)
    whole = backs(Cabinet(width=1200, height=2000, bends=bend))["back"]
    pieces = backs(Cabinet(width=1200, height=2000, back_split="sizes", back_split_sizes="100 =", bends=bend))
    assert pieces["back"].shape and pieces["back_2"].shape
    total = sum(board_shape.area(p.shape) for p in pieces.values())
    height = 1850 + math.sqrt(150 ** 2 - 50 ** 2)          # the back's height at the cut (x = 100)
    assert total == pytest.approx(board_shape.area(whole.shape) - 2 * BACK_PIECE_SHORTER * height, abs=1)
    # Where the first piece ends (x = 99 mm) the arc of the second goes on from the same height.
    first_end = max(u for u, v, _ in pieces["back"].shape if v > 98)
    assert first_end == pytest.approx(1850 + math.sqrt(150 ** 2 - (150 - 99) ** 2), abs=0.01)


def test_a_split_back_beside_a_bend_keeps_its_cuts_and_sizes():
    plain = Cabinet(width=1200, height=2000, back_split="count", back_split_count=3)
    bent = Cabinet(width=1200, height=2000, back_split="count", back_split_count=3, bends=("top_left radius=150",))
    assert bent.back_cuts() == plain.back_cuts()
    assert [(p.position, p.size) for p in backs(bent).values()] == [(p.position, p.size)
                                                                   for p in backs(plain).values()]


def test_an_outline_cut_to_a_strip_cuts_its_arcs_where_the_strip_ends():
    rounded = board_shape.outline("round corner=S1L1 radius=100", 400, 300)
    left = board_shape.clip_strip(rounded, 0, 0.0, 50.0)
    xs = [u for u, _, _ in left]
    assert max(xs) == pytest.approx(50) and min(xs) == pytest.approx(0)
    arc_end = next(v for u, v, _ in left if u == pytest.approx(50) and v < 100)
    assert arc_end == pytest.approx(100 - math.sqrt(100 ** 2 - 50 ** 2), abs=1e-3)
    assert board_shape.clip_strip(rounded, 0, 150.0, 400.0)[0][2] is None     # past the arc: straight edges only
