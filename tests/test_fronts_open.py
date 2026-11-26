"""October 2026: the fronts meet over a shelf left out between drawers; the doors and drawers' opening (3D only);
one adjustment pin hole each way by default; the empty carcass without shelves first among the templates."""
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import GROUPS, PRESETS_BY_KEY
from mobilya.services.opening import DRAWER_PULL, motion_of, motions


def _faces(cabinet: Cabinet) -> list[tuple[float, float]]:
    return sorted((round(p.position[2], 1), round(p.position[2] + p.size[2], 1))
                  for p in cabinet.parts() if p.role.endswith("_face"))


def test_fronts_meet_over_the_shelves_left_out_between_drawers():
    fixed = _faces(Cabinet(shelf_count=2, gap_drawers=(1001, 1002, 1003)))
    left_out = Cabinet(shelf_count=2, gap_drawers=(1001, 1002, 1003), drawer_shelves="none")
    faces = _faces(left_out)
    gap = Cabinet().front_gap
    assert [round(faces[i + 1][0] - faces[i][1], 1) for i in range(2)] == [gap, gap]   # a front gap apart
    assert faces[0][0] == fixed[0][0] and faces[-1][1] == fixed[-1][1]                # the outer edges stay
    assert not [p for p in left_out.parts() if p.role.startswith("shelf_")]
    boxes = lambda c: sorted(p.size for p in c.parts() if p.role.endswith("_side_l"))  # noqa: E731
    assert boxes(left_out) == boxes(Cabinet(shelf_count=2, gap_drawers=(1001, 1002, 1003)))   # boxes unchanged


def test_a_door_turns_about_its_hinge_edge_and_a_drawer_slides_out():
    found = motions(Cabinet(door_count=2, shelf_count=1))
    left, right = found
    assert (left.key, left.angle, left.axis) == ("door_1", -90.0, (0.0, 0.0, 1.0))
    assert right.angle == 90.0 and right.center[0] > left.center[0]                # each about its own edge
    assert left.center[1] < 0 and left.shift == (0.0, 0.0, 0.0)                    # the front face of the door
    cabinet = Cabinet(drawer_count=2, shelf_count=0)
    drawers = motions(cabinet)
    side = next(p for p in cabinet.parts() if p.role == "drawer_1_side_l")
    assert [m.key for m in drawers] == ["drawer_1", "drawer_2"] and drawers[0].angle == 0
    assert drawers[0].shift[1] == -round(side.size[1] * DRAWER_PULL, 1)
    assert motion_of(drawers, "drawer_1_bottom") is drawers[0] and motion_of(drawers, "left") is None


def test_one_adjustment_hole_each_way_and_the_bare_carcass_first():
    assert Cabinet().shelf_pin_steps == 1
    assert GROUPS[0][1][0] == "carcass_bare" and PRESETS_BY_KEY["carcass_bare"].cabinet().shelf_count == 0
