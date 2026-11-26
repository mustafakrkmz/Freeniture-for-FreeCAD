"""November 2026: edge profiles (chamfer, roundover, cove) on single parts, through the plan and the outputs, and the
holes of the rules changed or left out on one part (the ``holes`` part exception), found by a click."""
import math

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.cabinet_exceptions import exception_states
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hole_changes import parse_changes
from mobilya.domain.operations import fit, geometry, parse_operations, profile_points, profile_section
from mobilya.services import overrides as ov
from mobilya.services import part_editor as pe

CABINET = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)
LEFT = (18.0, 552.0, 702.0)             # the left side: thickness X, length Z, width Y (L1 = its front edge)


def _part(cabinet, role):
    return next(p for p in cabinet.parts() if p.role == role)


def _world(cabinet, role, local):
    part = _part(cabinet, role)
    return tuple(part.position[i] + local[i] for i in range(3))


# ------------------------------------------------------------------------------------------------ the operations
def test_profiles_are_read_written_and_checked():
    ops = parse_operations("chamfer face=A edge=L1 width=3; roundover face=B edge=L1 width=6; cove face=A edge=S2 "
                           "width=8")
    assert [op.text() for op in ops] == ["chamfer face=A edge=L1 width=3", "roundover face=B edge=L1 width=6",
                                         "cove face=A edge=S2 width=8"]
    with pytest.raises(ValueError, match="kenarın tamamı"):
        parse_operations("chamfer face=A edge=L1 width=3 start=10")
    with pytest.raises(ValueError, match="ölçü"):
        parse_operations("roundover face=A edge=L1 width=0")
    with pytest.raises(ValueError, match="zaten"):           # one corner, one profile (or a rabbet)
        parse_operations("chamfer face=A edge=L1 width=3; rabbet face=A edge=L1 width=10 depth=8")
    with pytest.raises(ValueError, match="büyük"):           # a profile leaves 1 mm of the edge straight
        geometry(parse_operations("roundover face=A edge=L1 width=17.5")[0], LEFT, "X")
    with pytest.raises(ValueError, match="iki yüzündeki"):   # both faces of one edge together
        fit(parse_operations("roundover face=A edge=L1 width=9; chamfer face=B edge=L1 width=9"), LEFT, "X")


def test_a_profile_cut_lies_along_its_whole_edge_with_its_section():
    cut = geometry(parse_operations("roundover face=B edge=L1 width=6")[0], LEFT, "X")[0]
    assert (cut.face, cut.edge, cut.size) == ("X+", "Y-", 6)
    assert cut.low == (12.0, 0.0, 0.0) and cut.high == (18.0, 6.0, 702.0)
    start, end = profile_points(cut)
    assert start[0] == (18.0, 0.0, 0.0) and end[0] == (18.0, 0.0, 702.0)        # the board's corner, both ends
    assert start[1] == (18.0, 6.0, 0.0) and start[-1] == (12.0, 0.0, 0.0)       # the curve meets face and edge
    chamfer = profile_section("chamfer", 3)
    assert chamfer == [(0.0, 0.0), (3, 0.0), (0.0, 3)]
    cove = profile_section("cove", 8, 4)
    assert all(math.hypot(c, t) == pytest.approx(8, abs=1e-3) for c, t in cove[1:])
    roundover = profile_section("roundover", 6, 4)
    assert all(math.hypot(c - 6, t - 6) == pytest.approx(6, abs=1e-3) for c, t in roundover[1:])


# ------------------------------------------------------------------------------------------------ cabinet and plan
def test_a_profiled_edge_loses_its_band_and_the_plan_carries_the_profile():
    rule = _part(CABINET, "left")
    assert rule.band_counts == (1, 0) and rule.banded_ends() == [("Y", "min")]
    cabinet = ov.change(CABINET, [("left", "ops", "chamfer face=A edge=L1 width=3; cove face=B edge=L2 width=6")])
    left = _part(cabinet, "left")
    assert left.band_counts == (0, 0) and left.banded_ends() == []          # the front edge is chamfered
    assert left.band_off == (("Y", "max"), ("Y", "min"))
    plan = drilling_plan(cabinet)
    profiles = plan.profiles_for("left")
    assert [(p.kind, p.face, p.edge, p.size) for p in profiles] == [("chamfer", "X-", "Y-", 3), ("cove", "X+", "Y+", 6)]
    assert "left" in plan.roles()
    views = {view.face: view for view in plan.face_views("left")}
    assert len(views["X-"].profiles) == 1 and len(views["X+"].profiles) == 1
    u0, v0, u1, v1, _ = views["X-"].profiles[0]
    assert (round(u1 - u0, 3), round(v1 - v0, 3)) == (3.0, 702.0)            # a 3 mm strip along the edge
    # Rows of the cut list and the labour: the profile is listed, the band is gone.
    from mobilya.services.cutlist import profile_texts
    assert profile_texts(cabinet)["left"] == "Pah 3 (L1·A); Oluk R6 (L2·B)"


def test_a_hole_that_meets_a_profile_is_refused():
    with pytest.raises(ValueError, match="pah"):
        ov.change(CABINET, [("left", "ops", "chamfer face=B edge=L1 width=8; hole face=B edge=L1 at=4 start=300 "
                                            "diameter=5 depth=10")])


def test_profiles_reach_the_cnc_files_as_layers_and_notes():
    from mobilya.services.drilling_export import job_dxf
    from mobilya.services.gcode import generate
    from mobilya.services.machining import DEFAULT_PROFILE, view_job
    cabinet = ov.change(CABINET, [("left", "ops", "roundover face=B edge=L1 width=6")])
    plan = drilling_plan(cabinet)
    view = next(v for v in plan.face_views("left") if v.face == "X+")
    job = view_job(view, _part(cabinet, "left"))
    assert [(p.kind, p.size, p.length) for p in job.profiles] == [("roundover", 6, 702)]
    assert "EDGE_ROUNDOVER_6" in job_dxf(job)
    program = generate(job, DEFAULT_PROFILE)
    assert any("radius frezesi R6 ile" in warning for warning in program.warnings)
    assert "WARNING: Radius 6 mm" in program.text                # in the program's header (ASCII)


def test_profiles_are_labour_and_grooves_are_not_counted_twice():
    from mobilya.services.labour import cabinet_work
    cabinet = ov.change(CABINET, [("left", "ops", "chamfer face=A edge=L1 width=3"),
                                  ("right", "ops", "chamfer face=A edge=L1 width=3")])
    work = [w for w in cabinet_work("D1", [], cabinet, 0.0, ()) if w.template.startswith("{count} edge profiles")]
    assert len(work) == 1 and dict(work[0].values)["count"] == 2
    assert dict(work[0].values)["metres"] == pytest.approx(2 * 0.702)


# ------------------------------------------------------------------------------------------------ the rules' holes
def _pin(cabinet):
    return sorted((h for h in drilling_plan(cabinet).holes if h.role == "left" and h.purpose == "shelf_pin"),
                  key=lambda h: h.origin)[0]


def _on(cabinet, hole, depth=5.0, sideways=None):
    """A point on the wall of a hole (cabinet coordinates)."""
    sideways = hole.diameter / 2 if sideways is None else sideways
    axis = next(i for i in range(3) if abs(hole.direction[i]) > 0.5)
    other = next(i for i in range(3) if i != axis)
    local = [hole.origin[i] + hole.direction[i] * depth + (sideways if i == other else 0.0) for i in range(3)]
    return _world(cabinet, hole.role, local)


def test_a_click_finds_the_operation_or_the_rule_hole():
    cabinet = ov.change(CABINET, [("left", "ops", "chamfer face=A edge=L1 width=3; groove face=B edge=L2 at=20 "
                                                  "width=8 depth=8")])
    assert pe.feature_at(cabinet, "left", _world(cabinet, "left", (1.5, 1.5, 300))).index == 0      # the chamfer
    assert pe.feature_at(cabinet, "left", _world(cabinet, "left", (14, 552 - 24, 300))).index == 1  # in the groove
    assert pe.feature_at(cabinet, "left", _world(cabinet, "left", (9, 200, 300))) is None            # plain board
    pin = _pin(cabinet)
    hit = pe.feature_at(cabinet, "left", _on(cabinet, pin))
    assert hit.kind == "hole" and hit.spot.purpose == "shelf_pin" and not hit.spot.changed
    assert (hit.spot.u, hit.spot.v) == (pin.origin[1], pin.origin[2])
    assert hit.spot.info.name == "Raf pimi"


def test_a_rule_hole_changed_left_out_and_back_to_the_rule():
    pin = _pin(CABINET)
    spot = pe.feature_at(CABINET, "left", _on(CABINET, pin)).spot
    changes = pe.hole_change(CABINET, spot, diameter=6, depth=11, v=spot.v + 10)
    assert changes == [("left", "holes", f"shelf_pin X+ 18/37/{pin.origin[2]:g} diameter=6 depth=11 "
                                         f"to=18/37/{pin.origin[2] + 10:g}")]
    changed = ov.change(CABINET, changes)
    moved = next(h for h in drilling_plan(changed).holes if h.role == "left" and h.purpose == "shelf_pin"
                 and h.diameter == 6)
    assert moved.origin == (18.0, 37.0, pin.origin[2] + 10) and moved.depth == 11
    # A click on the changed hole finds it changed; the rule's size is kept.
    spot = pe.feature_at(changed, "left", _on(changed, moved)).spot
    assert spot.changed and (spot.diameter, spot.rule_diameter) == (6, 5)
    assert pe.hole_reset(changed, spot) == [("left", "holes", None)]
    off = ov.change(changed, pe.hole_change(changed, spot, off=True))
    count = len([h for h in drilling_plan(off).holes if h.role == "left" and h.purpose == "shelf_pin"])
    assert count == len([h for h in drilling_plan(CABINET).holes if h.role == "left" and h.purpose == "shelf_pin"]) - 1
    assert [s.state for s in exception_states(off)] == ["applied"]
    # It survives as a part exception (the text), and "Back to the rule" for the key takes it away.
    assert parse_changes(off.overrides_by_role()["left"]["holes"])[0].off
    assert ov.change(off, [("left", "holes", None)]).overrides == ()


def test_a_moved_hole_off_the_board_is_refused_and_a_stale_change_waits():
    spot = pe.feature_at(CABINET, "left", _on(CABINET, _pin(CABINET))).spot
    with pytest.raises(ValueError, match="dışına taşıyor"):  # the drilling plan's own reason
        ov.change(CABINET, pe.hole_change(CABINET, spot, u=1))
    # The cabinet changes so much that the changed hole is no longer drilled: the change waits, not applied.
    changed = ov.change(CABINET, pe.hole_change(CABINET, spot, diameter=6))
    from dataclasses import replace
    taller = replace(changed, height=900)
    states = exception_states(taller)
    assert [s.state for s in states] == ["blocked"] and "artık kural" in states[0].reason


def test_the_preview_is_the_volume_the_operation_takes_out():
    from mobilya.services.operation_preview import hole_polygons, operation_polygons
    polygons = operation_polygons(CABINET, "left", "chamfer face=A edge=L1 width=3", {"x": 1000, "y": 0, "z": 0})
    assert len(polygons) == 2 + 3                            # two triangles at the ends, three long sides
    xs = {p[0] for polygon in polygons for p in polygon}
    assert min(xs) == pytest.approx(1000.0) and max(xs) == pytest.approx(1003.0)
    turned = operation_polygons(CABINET, "left", "groove face=B edge=L1 at=10 width=8 depth=8", {"rotation": 90})
    assert len(turned) == 6 and all(p[1] >= -1e-6 for polygon in turned for p in polygon)
    assert operation_polygons(CABINET, "left", "groove face=B edge=L1 at=10 width=8 depth=30") == []
    spot = pe.feature_at(CABINET, "left", _on(CABINET, _pin(CABINET))).spot
    assert len(hole_polygons(CABINET, spot, 8, 12, spot.u, spot.v)) == 2 + 16


def test_a_click_on_the_plain_board_names_its_face_edge_and_place():
    spot = pe.board_spot(CABINET, "left", _world(CABINET, "left", (0.0, 3.0, 300.0)))      # outer face, by the front
    assert (spot.face, spot.edge, spot.at, spot.along, spot.on_edge) == ("A", "L1", 3.0, 300.0, False)
    spot = pe.board_spot(CABINET, "left", _world(CABINET, "left", (12.0, 0.0, 300.0)))     # the front edge itself
    assert (spot.face, spot.edge, spot.on_edge, spot.across) == ("B", "L1", True, 12.0)
    spot = pe.board_spot(CABINET, "left", _world(CABINET, "left", (18.0, 300.0, 700.0)))   # inner face, by the top
    assert (spot.face, spot.edge, spot.at) == ("B", "S2", 2.0)


def test_copied_operations_keep_their_meaning_on_other_parts():
    copied = pe.copy_operations(CABINET, "left", "chamfer face=A edge=L1 width=3; hole face=L1 diameter=8 depth=20 "
                                                 "start=100")
    assert copied[0].interior is False and copied[0].edge == "Y-" and copied[0].source == "Sol Yan"
    # The right side is mirrored: its outer face is B; the front edge stays L1; the top's outer face is its top (B).
    assert pe.paste_text(CABINET, "right", copied) == \
        "chamfer face=B edge=L1 width=3; hole face=L1 at=0 depth=20 start=100 diameter=8"
    assert pe.paste_text(CABINET, "top", copied).startswith("chamfer face=B edge=L1 width=3")
    # Pasted twice: nothing new.
    pasted = ov.change(CABINET, [("right", "ops", pe.paste_text(CABINET, "right", copied))])
    assert pe.paste_text(pasted, "right", copied) == pasted.overrides_by_role()["right"]["ops"]
