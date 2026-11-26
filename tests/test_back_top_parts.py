"""October 2026: the back on its own step (screwed on, in a groove with its distance and depth, in a rabbet at most 60 %
of the board deep), the top reaching past the front and the sides (the fronts stop under it, the run makes room), and
"This part" listing a part's connectors and holes and naming the hole a click landed in."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import asdict, replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.hardware import drilling_notes
from mobilya.services import part_editor as pe
from mobilya.services.cutlist import from_model
from mobilya.services.project import next_position, room_in_run
from tests.helpers import model_at
from tests.test_stage_bp1_gui import qt_app  # noqa: F401 (fixture)

BASE = dict(width=600, height=720, depth=560, plinth_height=100, door_count=1, shelf_count=1)


def _part(cabinet, role):
    return next(p for p in cabinet.parts() if p.role == role)


# ------------------------------------------------------------------------------------- the back
def test_a_back_in_a_rabbet_sits_flush_with_the_rear_in_its_rabbets():
    cabinet = Cabinet(**BASE, back_type="rabbet", back_rabbet_depth=10)
    back = _part(cabinet, "back")
    assert back.position[1] == 560 - 8 and back.size[0] == 600 - 36 + 2 * 9 and cabinet.interior_depth == 552
    rabbets = [g for g in drilling_plan(cabinet).grooves if g.kind == "back_rabbet"]
    assert len(rabbets) == 4
    left = next(g for g in rabbets if g.role == "left")
    assert left.high[1] == 560 and left.high[0] - left.low[0] == 10          # open to the rear, 10 mm deep
    assert any("582" in note and "10" in note for note in drilling_notes(cabinet))      # the rabbet and the back


def test_a_rabbet_deeper_than_60_percent_of_the_board_is_refused():
    with pytest.raises(ValueError, match="10.8"):
        Cabinet(**BASE, back_type="rabbet", back_rabbet_depth=11)
    Cabinet(**BASE, back_type="rabbet", back_rabbet_depth=10.8)


def test_the_groove_takes_its_own_distance_and_depth():
    cabinet = Cabinet(**BASE, back_type="groove", back_groove_setback=30, back_groove_depth=6)
    back = _part(cabinet, "back")
    assert back.position[1] == 560 - 30 - 8 and cabinet.groove_depth == 6
    groove = next(g for g in drilling_plan(cabinet).grooves if g.role == "left" and not g.kind)
    assert groove.high[0] - groove.low[0] == 6
    assert Cabinet(**BASE, back_type="groove") == Cabinet(**BASE, back_type="groove", back_groove_setback=18,
                                                         back_groove_depth=8)             # the old sizes by default


# ------------------------------------------------------------------------------------- the top
def test_a_top_reaching_past_the_carcass_and_the_fronts_under_it():
    cabinet = Cabinet(**BASE, top_front_overhang=30, top_left_overhang=20, top_right_overhang=10)
    top = _part(cabinet, "top")
    assert top.position[:2] == (-20, -30) and top.size[0] == 630
    for kind in ({}, {"door_overlay": "half"}):
        fronts = [p for p in Cabinet(**BASE, top_front_overhang=30, **kind).parts() if p.group == "front"]
        assert max(p.position[2] + p.size[2] for p in fronts) <= 720 - 18 - 1          # under the top
    drawers = Cabinet(**{**BASE, "door_count": 0, "shelf_count": 0}, drawer_count=3, top_front_overhang=20)
    assert max(p.position[2] + p.size[2] for p in drawers.parts() if p.group == "front") <= 720 - 18 - 1
    mapped = Cabinet(**{**BASE, "door_count": 0, "shelf_count": 2}, gap_doors=(1010103,), top_front_overhang=30)
    assert max(p.position[2] + p.size[2] for p in mapped.parts() if p.group == "front") <= 720 - 18 - 1   # door map
    assert cabinet.outer_left == 20 and cabinet.outer_right == 10
    assert min(r[2] for r in cabinet.plan_outline()) == -30


@pytest.mark.parametrize("values", [dict(top_mount="inside"), dict(filler_left=30), dict(worktop_thickness=38),
                                    dict(top_left_overhang=200), dict(top_front_overhang=20, hinge_side="top")])
def test_what_a_top_overhang_runs_into_is_refused(values):
    with pytest.raises(ValueError):
        Cabinet(**{**BASE, "top_left_overhang": 20, **values})


def test_the_run_makes_room_for_a_top_reaching_past_a_side():
    models = [{"name": n, "parameters": BASE, "placement": {"x": x, "y": 0, "z": 0, "rotation": 0}}
              for n, x in (("a", 0), ("b", 600), ("c", 1200))]
    placement, delta, moved = room_in_run(models, models[1], Cabinet(**BASE, top_left_overhang=25,
                                                                     top_right_overhang=15), models[1]["placement"])
    assert placement["x"] == 625 and delta == 40 and [(m["name"], p["x"]) for m, p in moved] == [("c", 1240)]
    wide = [{**models[0], "parameters": asdict(Cabinet(**BASE, top_right_overhang=20))}]
    assert next_position(wide, Cabinet(**BASE))["x"] == 620


# ------------------------------------------------------------------------------------- the edge bands
def _ends(cabinet, role):
    return sorted(_part(cabinet, role).banded_ends())


@pytest.mark.parametrize("values", [{}, dict(top_front_overhang=30, top_left_overhang=20), dict(door_overlay="half"),
                                    dict(top_mount="inside"), dict(worktop_thickness=38), dict(back_type="rabbet")])
def test_the_edge_bands_follow_the_place_of_the_top(values):
    """Over the sides the top's front and ends show and the sides' top edges are under it; between the sides the top
    shows its front only and the sides their top edges, unless a worktop covers them. Fronts all four, the back none
    (October 2026)."""
    cabinet = Cabinet(**{**BASE, **values})
    front, ends = [("Y", "min")], [("X", "max"), ("X", "min")]
    over = cabinet.top_over
    assert _ends(cabinet, "top") == sorted(front + (ends if over else []))         # never its back edge at the wall
    shows = not over and not cabinet.worktop_thickness
    for side in ("left", "right"):
        assert _ends(cabinet, side) == sorted(front + ([("Z", "max")] if shows else []))
    assert _ends(cabinet, "door_1") == [("X", "max"), ("X", "min"), ("Z", "max"), ("Z", "min")]
    assert _ends(cabinet, "back") == [] and _ends(cabinet, "bottom") == front


def test_a_hung_cabinet_bands_the_bottom_edges_of_its_sides():
    """From HUNG_FROM above the floor the sides' bottom edges show from below: under a top over the sides the bottom
    edge alone, beside a top between them both ends; a standing cabinet keeps them bare. It follows the placement."""
    standing = Cabinet(**{**BASE, "plinth_height": 0})
    assert standing.placed(299) is standing and not standing.hung
    over, inside = standing.placed(1450), replace(standing, top_mount="inside").placed(1450)
    assert over.hung and _ends(over, "left") == [("Y", "min"), ("Z", "min")]
    assert _ends(inside, "right") == [("Y", "min"), ("Z", "max"), ("Z", "min")]
    assert _part(over, "left").band_counts == (1, 1) and over.placed(0) == standing
    corner = Cabinet(corner_type="l_shape", corner_width=900, width=900, depth=320, door_count=0).placed(1450)
    assert ("Z", "min") in _ends(corner, "left") and ("Z", "min") in _ends(corner, "corner_end")
    rows = {r.role: r for r in from_model(model_at(Cabinet(**BASE), z=1450))}
    assert rows["left"].band_width == 1                        # the cut list follows the placement


# ------------------------------------------------------------------------------------- "This part"
def test_a_part_lists_its_connectors_and_holes_and_names_a_clicked_hole():
    cabinet = Cabinet(**BASE)
    page = pe.describe(cabinet, ["bottom"])
    connectors = [row for row in page.connections if row.kind == "connector"]
    assert len(connectors) == 2 and all(row.count == 2 for row in connectors)
    assert {s.key for s in page.settings if s.group == "joints"} == {"connector", "flip_holes"}
    side = pe.connections(cabinet, "left")
    assert any(row.kind == "hole" and row.count == 2 for row in side)            # its shelf pins
    housing = next(h for h in drilling_plan(cabinet).holes if h.role == "bottom" and h.purpose == "cam_housing")
    part = _part(cabinet, "bottom")
    inside = tuple(part.position[i] + housing.origin[i] + 4 * housing.direction[i] for i in range(3))
    info = pe.hole_at(cabinet, "bottom", inside)
    assert info is not None and "15" in info.size and info.joint
    assert pe.hole_at(cabinet, "bottom", tuple(part.position[i] + 200 for i in range(3))) is None
    world = (1000 + 50.0, 300.0, 0.0)
    assert pe.cabinet_point(world, {"x": 1000, "y": 300, "z": 0, "rotation": 90}) == pytest.approx((0, -50, 0))


# ------------------------------------------------------------------------------------- the form
@pytest.fixture
def form(qt_app):  # noqa: F811
    from mobilya.ui.cabinet_form import CabinetForm
    widget = CabinetForm(["Suntalam", "MDF"])
    widget.set_spec(Cabinet(**BASE))
    return widget


def test_the_back_has_its_own_step_and_the_top_its_overhangs(form):
    titles = [s.title for s in form.sections]
    back = next(i for i, s in enumerate(form.sections) if form.choices["back_type"] in s.findChildren(type(
        form.choices["back_type"])))
    assert back == titles.index(form.sections[back].title) and back > 2       # not in the inside layout any more
    form.choices["back_type"].setCurrentIndex(form.choices["back_type"].findData("rabbet"))
    assert form.row_visible("back_rabbet_depth") and not form.row_visible("back_groove_depth")
    form.inputs["back_rabbet_depth"].setValue(11)
    with pytest.raises(ValueError):
        form.spec()
    form.inputs["back_rabbet_depth"].setValue(9)
    assert form.spec().back_type == "rabbet" and form.spec().back_rabbet_depth == 9
    assert not form.row_visible("top_front_overhang")
    form.top_overhang.setChecked(True)
    form.inputs["top_front_overhang"].setValue(25)
    assert form.row_visible("top_left_overhang") and form.spec().top_front_overhang == 25
    form.top_overhang.setChecked(False)
    assert form.spec().top_front_overhang == 0


def test_cabinets_open_side_by_side_with_their_backs_in_line():
    """November 2026: a new cabinet goes beside the run with its back on the line of the backs (a 320 mm wall cabinet's
    back on the 560 mm base cabinets'); the form's X/Y are the back left corner; a cabinet would never stand inside
    another (adding while one is selected took its place and name)."""
    from dataclasses import asdict
    from mobilya.domain.presets import PRESETS_BY_KEY as P
    from mobilya.services.project import back_corner, back_line, from_back_corner, overlapping
    base, wall = P["kitchen_base"].cabinet(), P["kitchen_wall"].cabinet()
    models = [{"name": "A", "label": "A", "parameters": asdict(base), "placement": {"x": 0, "y": 0, "z": 0}}]
    assert back_line(models) == base.depth
    upper = next_position(models, wall, 1450.0)
    assert upper["y"] == base.depth - wall.depth and back_corner(upper, wall)[1] == base.depth
    assert from_back_corner(0, 560, 0, wall) == (0, 560 - wall.depth)
    turned = {"x": 1000.0, "y": 0.0, "rotation": 90.0}
    assert from_back_corner(*back_corner(turned, wall), 90.0, wall) == (1000.0, 0.0)
    assert overlapping(models, base, {"x": 300, "y": 0, "z": 0}) == ["A"]
    assert not overlapping(models, base, {"x": 600, "y": 0, "z": 0})
    assert not overlapping(models, wall, {"x": 0, "y": 240, "z": 1450})        # above it


def test_a_growing_bookcase_pushes_the_wall_cabinet_beside_it():
    """November 2026: the row is the units whose heights meet, against one back line: a tall unit growing pushes the wall
    cabinet standing against it (before, wall cabinets were a row of their own and stayed inside it)."""
    from dataclasses import asdict, replace as copy
    from mobilya.domain.presets import PRESETS_BY_KEY as P
    tall, wall = P["bookcase"].cabinet(depth=320), P["kitchen_wall"].cabinet()
    models = [{"name": "T", "parameters": asdict(tall), "placement": {"x": 0, "y": 0, "z": 0}},
              {"name": "W", "parameters": asdict(wall), "placement": {"x": tall.width, "y": 0, "z": 1450}}]
    wider = copy(tall, width=tall.width + 100)
    _, delta, moved = room_in_run(models, models[0], wider, models[0]["placement"])
    assert delta == 100 and [m["name"] for m, _ in moved] == ["W"] and moved[0][1]["x"] == tall.width + 100
