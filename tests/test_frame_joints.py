"""Framed and glass doors (October 2026): the rails no longer run into the stiles. A butt frame has its rails between
the full-height stiles on dowels; a mitred frame has all four full length with their 45° offcuts taken off in the
corners. The stile and rail width (profile) and the joint are settings of the cabinet and of one door."""
import pytest

from mobilya.domain.cabinet import FRAME_GROOVE, Cabinet
from mobilya.domain.cabinet_exceptions import exception_states
from mobilya.domain.drilling import DOWEL, MIN_WALL, drilling_plan, frame_dowel_heights
from mobilya.domain.hardware import drilling_notes as hardware_notes
from mobilya.services import overrides as ov

FRAMED = Cabinet(width=800, door_count=2, shelf_count=1, door_style="framed")


def _parts(cabinet, door="door_1"):
    return {p.role.removeprefix(door + "_"): p for p in cabinet.parts() if p.role.startswith(door + "_")}


def _inside(point, triangle):
    """Strictly inside the triangle (not on its edges)."""
    (x1, z1), (x2, z2), (x3, z3) = triangle
    d1 = (point[0] - x2) * (z1 - z2) - (x1 - x2) * (point[1] - z2)
    d2 = (point[0] - x3) * (z2 - z3) - (x2 - x3) * (point[1] - z3)
    d3 = (point[0] - x1) * (z3 - z1) - (x3 - x1) * (point[1] - z1)
    return (d1 > 1e-9 and d2 > 1e-9 and d3 > 1e-9) or (d1 < -1e-9 and d2 < -1e-9 and d3 < -1e-9)


def test_butt_rails_sit_between_the_stiles_and_never_run_into_them():
    parts = _parts(FRAMED)
    stile_l, stile_r, rail_b, rail_t = parts["stile_l"], parts["stile_r"], parts["rail_b"], parts["rail_t"]
    assert rail_b.position[0] == stile_l.position[0] + 60 and rail_b.size[0] == 397 - 2 * 60
    assert rail_b.position[0] + rail_b.size[0] == stile_r.position[0]
    assert rail_t.size == rail_b.size and stile_l.size == (60, 18, 717)
    overlaps = ov._overlaps(FRAMED)
    for rail in ("rail_b", "rail_t"):
        for stile in ("stile_l", "stile_r"):
            pair = tuple(sorted((f"door_1_{rail}", f"door_1_{stile}")))
            assert pair not in overlaps and pair[::-1] not in overlaps
    assert not FRAMED.mitre_offcuts()


def test_butt_rails_are_doweled_into_the_stiles_clear_of_the_panel_groove():
    plan = drilling_plan(FRAMED)
    dowels = [h for h in plan.holes if h.role.startswith("door_1_") and h.purpose == "dowel_edge"]
    assert len(dowels) == 2 * 2 * 2 * 2                   # two rails, two ends, two dowels, a hole in each board
    joints = {}
    for hole in dowels:
        joints.setdefault(hole.joint, []).append(hole)
    assert all(sorted(h.role.split("_")[-2] for h in pair) == ["rail", "stile"] for pair in joints.values())
    heights = frame_dowel_heights(60)
    assert len(heights) == 2 and heights[0] - DOWEL / 2 >= MIN_WALL
    assert heights[1] + DOWEL / 2 <= 60 - FRAME_GROOVE - MIN_WALL
    assert not plan.issues
    assert any("kavelalı" in note for note in hardware_notes(FRAMED, plan))      # on dowels at each end
    assert frame_dowel_heights(30) and not frame_dowel_heights(15)


def test_a_mitred_frame_has_full_length_parts_whose_corners_meet_on_the_45_degree_line():
    mitred = Cabinet(width=800, door_count=2, shelf_count=1, door_style="framed", frame_joint="mitre")
    parts = _parts(mitred)
    assert parts["rail_b"].size[0] == parts["stile_l"].size[0] + 277 + 60 == 397
    assert parts["rail_b"].position[0] == parts["stile_l"].position[0]
    assert "45°" in parts["rail_b"].display_name and "45°" not in parts["panel"].display_name
    offcuts = mitred.mitre_offcuts()
    assert set(offcuts) == {f"door_{d}_{p}" for d in (1, 2) for p in ("stile_l", "stile_r", "rail_b", "rail_t")}
    # Every point of the four corner squares belongs to exactly one board after the offcuts (not on the mitre).
    width, height, frame = 397.0, 717.0, 60.0
    corners = {"stile_l": (0.0, 0.0), "stile_r": (width - frame, 0.0), "rail_b": (0.0, 0.0),
               "rail_t": (0.0, height - frame)}
    for cx, cz in ((0, 0), (width - frame, 0), (0, height - frame), (width - frame, height - frame)):
        for u in range(1, 12):
            for v in range(1, 12):
                if u == v or u + v == 12:
                    continue
                point = (cx + u * frame / 12, cz + v * frame / 12)
                owners = []
                for name, (ox, oz) in corners.items():
                    part = parts[name]
                    local = (point[0] - ox, point[1] - oz)
                    if not (0 <= local[0] <= part.size[0] and 0 <= local[1] <= part.size[2]):
                        continue
                    if not any(_inside(local, triangle) for triangle in offcuts[f"door_1_{name}"]):
                        owners.append(name)
                assert len(owners) == 1, (point, owners)
    plan = drilling_plan(mitred)
    assert not [h for h in plan.holes if h.role.startswith("door_") and h.purpose == "dowel_edge"]
    assert any("45° gönye" in note for note in hardware_notes(mitred, plan))


def test_one_glass_door_takes_its_own_profile_width_and_joint_in_this_part():
    glass = ov.change(FRAMED, [("door_2", "style", "glass")])
    offered = {a.key: a for a in ov.adjustable(glass, "door_2")}
    assert offered["frame"].current == 60 and offered["frame"].minimum == 53 and offered["frame"].step == 5
    assert offered["joint"].current == "butt" and [c[0] for c in offered["joint"].choices] == ["butt", "mitre"]
    changed = ov.change(glass, [("door_2", "frame", 75), ("door_2", "joint", "mitre")])
    door = _parts(changed, "door_2")
    assert door["stile_l"].size[0] == 75 and door["rail_b"].size == (397, 18, 75) and "panel" not in door
    assert set(changed.mitre_offcuts()) == {f"door_2_{p}" for p in ("stile_l", "stile_r", "rail_b", "rail_t")}
    assert _parts(changed)["stile_l"].size[0] == 60                        # the other door keeps the cabinet's
    assert all(s.state == "applied" for s in exception_states(changed))
    from mobilya.domain.fittings import glass_pane
    (x, _, z), (w, _, h) = glass_pane(changed, changed.leaf("door_2"))
    assert (w, h) == (397 - 2 * 75 + 18, 717 - 2 * 75 + 18)
    assert ov.change(changed, [("door_2", "frame", 60)]).overrides == tuple(
        o for o in changed.overrides if o.key != "frame")        # the cabinet's width again: the exception goes


def test_a_slab_door_has_no_profile_and_a_too_wide_one_is_refused():
    slab = Cabinet(width=800, door_count=2, shelf_count=1)
    assert "frame" not in {a.key for a in ov.adjustable(slab, "door_1")}
    with pytest.raises(ValueError, match="yalnızca çerçeveli ya da camlı"):
        ov.change(slab, [("door_1", "frame", 70)])
    with pytest.raises(ValueError):
        ov.change(FRAMED, [("door_1", "frame", 180)])       # 397 - 2 × 180 leaves no centre panel


def test_the_frame_joint_is_a_cabinet_setting_with_a_choice():
    with pytest.raises(ValueError, match="düz ya da gönye"):
        Cabinet(door_count=1, door_style="framed", frame_joint="dovetail")
    from mobilya.api.schemas import CABINET_CHOICES, CABINET_FIELDS
    assert CABINET_CHOICES["frame_joint"] == ("butt", "mitre") and "frame_joint" in CABINET_FIELDS
