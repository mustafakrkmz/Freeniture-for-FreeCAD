"""November 2026: a leg under a bent edge stood in the air. At a bent vertical edge it moves in along the corner's
diagonal until all of it is under the boards inside the arc; at a bent bottom edge it moves in past the arc onto the
flat underside. Legs away from the bends stay where they were."""
import math
from dataclasses import replace

import pytest

from mobilya.domain.drilling import _leg_half, leg_positions
from mobilya.domain.presets import PRESETS_BY_KEY


def _legs():
    return PRESETS_BY_KEY["shaker_base"].cabinet()


def _under_the_arc(cabinet, point, side, end, radius):
    """The leg's whole footprint is inside the inner face of the arc (or outside the rounded corner's square)."""
    parts = {p.role: p for p in cabinet.parts()}
    board = parts[side]
    cx = board.position[0] + radius if side == "left" else board.position[0] + board.size[0] - radius
    cy = board.position[1] if end == "front" else board.position[1] + board.size[1]
    x, y = point
    in_corner = (x < cx if side == "left" else x > cx) and (y < cy if end == "front" else y > cy)
    return not in_corner or math.hypot(x - cx, y - cy) + _leg_half(cabinet) <= radius - board.size[0] + 1e-6


@pytest.mark.parametrize("edge", ["front_left", "front_right", "back_left", "back_right"])
@pytest.mark.parametrize("radius", [60, 150, 250])
def test_legs_stay_under_a_bent_vertical_edge(edge, radius):
    plain = _legs()
    try:
        bent = replace(plain, bends=(f"{edge} radius={radius}",))
    except ValueError:
        pytest.skip("this bend is refused on this cabinet")
    before, after = leg_positions(plain), leg_positions(bent)
    assert len(before) == len(after)
    end, side = edge.split("_")
    for old, new in zip(before, after):
        assert _under_the_arc(bent, new, side, end, radius), (old, new)
        if old != new:          # only a leg in the rounded corner moves, and it moves in
            assert math.hypot(new[0] - plain.width / 2, new[1] - plain.depth / 2) < \
                math.hypot(old[0] - plain.width / 2, old[1] - plain.depth / 2)
    if radius == 60:
        assert before == after              # a small arc: the legs stood under the carcass already


def test_legs_move_past_a_bent_bottom_edge():
    plain = _legs()
    bent = replace(plain, bends=("bottom_front radius=100",))
    half = _leg_half(bent)
    for (x0, y0), (x1, y1) in zip(leg_positions(plain), leg_positions(bent)):
        assert x1 == x0 and y1 >= 100 + half - 1e-6
        if y0 >= 100 + half:
            assert y1 == y0                 # the back legs stay


def test_no_bend_no_change():
    plain = _legs()
    assert leg_positions(plain) == [(60.0, 80.0), (540.0, 80.0), (60.0, 472.0), (540.0, 472.0)]
