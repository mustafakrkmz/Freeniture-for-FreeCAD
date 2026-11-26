"""November 2026: the legs and the handles on the drawing sheets' front, side, top and left views."""
from mobilya.domain.cabinet import Cabinet
from mobilya.services import sections as S
from mobilya.services import sheets as SH


def _legs(outlines):
    return [(role, box) for role, _, box in outlines if role.startswith(S.FITTING_ROLE + "base::leg")]


def test_every_view_draws_the_legs_under_the_cabinet():
    cabinet = Cabinet(base_type="legs", plinth_height=100)
    for view in ("front", "side", "top", "left"):
        legs = _legs(S.view_outlines(cabinet, view))
        assert len({role.rsplit(":", 1)[0] for role, _ in legs}) == 4, view
        shapes = S.view_shapes(cabinet, view)
        assert all(role in shapes for role, _ in legs)
        u0, v0, u1, v1 = S.view_extent(cabinet, view)
        assert all(u0 - 1e-6 <= box[0] and box[2] <= u1 + 1e-6 for _, box in legs), view
    front = _legs(S.view_outlines(cabinet, "front"))
    assert min(box[1] for _, box in front) == 0.0 and max(box[3] for _, box in front) <= 100.0 + 1e-6
    # the left side view is mirrored: the legs on the negative side
    assert all(box[2] <= 0.0 for _, box in _legs(S.view_outlines(cabinet, "left")))


def test_a_leg_seen_from_above_is_round_and_the_nearer_parts_come_last():
    cabinet = Cabinet(base_type="legs", plinth_height=100)
    top = S.view_outlines(cabinet, "top")
    roles = [role for role, _, _ in top]
    # from above the legs are under the bottom board: drawn first (hidden), the boards over them
    assert max(i for i, r in enumerate(roles) if r.startswith(S.FITTING_ROLE)) < roles.index("bottom")
    foot = next(role for role, _ in _legs(top) if role.endswith(":3"))
    assert len(S.view_shapes(cabinet, "top")[foot]) > 8            # a circle, not a square


def test_the_handles_stand_out_of_the_side_view_and_a_plinth_cabinet_has_no_legs():
    cabinet = Cabinet(door_count=2)
    side = S.view_outlines(cabinet, "side")
    handles = [box for role, _, box in side if role.startswith(S.FITTING_ROLE) and "handle" in role]
    assert handles and max(box[0] for box in handles) < 0.0       # in front of the doors (Y < 0)
    assert not _legs(side)


def test_a_sheet_view_draws_the_legs():
    cabinet = Cabinet(base_type="legs", plinth_height=100)
    sheet = SH.Sheets().new_sheet("A3")
    view = SH.View("V1", "front", "M1", 150.0, 120.0, 0.1)
    found = SH.picture(sheet, view, {"M1": cabinet})
    assert _legs(found.boxes) and all(role in found.shapes for role, _ in _legs(found.boxes))
