"""November 2026: kerf-bent vertical edges: the side, the boards beside it, the doors, the holes and every output."""
from dataclasses import replace
import math

import pytest

from mobilya.domain import bends as B
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.presets import PRESETS_BY_KEY as P

BASE = P["kitchen_base"].cabinet()          # 600 × 560 × 820, one door, a back screwed on, the top over the sides
BENT = replace(BASE, bends=("front_left radius=150 extend=40",))


def _parts(cabinet):
    return {p.role: p for p in cabinet.parts()}


def test_the_bends_read_one_way_and_the_kerfs_close_the_radius():
    assert B.parse("front_right radius=80 ;front_left radius=150 extend=40") == \
        ("front_left radius=150 extend=40", "front_right radius=80")
    for wrong in ("front radius=80", "front_left", "front_left radius=-5", "front_left radius=80;front_left radius=90"):
        with pytest.raises(ValueError):
            B.parse(wrong)
    assert B.min_radius(18, 6, 10, 2) == pytest.approx(10 * 16 / 6 + 1)
    kerfs = B.kerfs(150, 18, 6, 10, 2)
    assert kerfs.arc == pytest.approx(math.pi / 2 * 149) and kerfs.count == 23
    assert kerfs.count * kerfs.width >= kerfs.depth * math.pi / 2         # they close the inner face's shortening
    assert kerfs.centres()[0] == pytest.approx(kerfs.pitch / 2)


def test_a_bent_front_edge_shortens_the_side_and_the_boards_beside_it_follow():
    parts = _parts(BENT)
    left = parts["left"]
    assert left.position[1] == 150 and left.size[1] == 552 - 150 and len(left.bends) == 1
    assert parts["right"].size[1] == 552                                 # the other side stays
    assert parts["bottom"].shape and parts["shelf_01"].shape and parts["top"].shape    # cut round the arc
    plinth = parts["plinth"]                                             # set back 20 mm: stops inside the arc
    assert plinth.position[0] == pytest.approx(150 - math.sqrt(132 ** 2 - 130 ** 2), abs=1e-3)
    door = BENT.door_leaves()[0]
    assert door.hinge_side == "right" and door.position[0] == pytest.approx(190 + BENT.front_gap / 2)
    assert door.size[0] + door.position[0] == pytest.approx(_parts(BASE)["door_1"].size[0]
                                                             + _parts(BASE)["door_1"].position[0])
    issues = [i for i in drilling_plan(BENT).issues if i.code not in ("pin_moved", "skipped")]
    assert not issues                       # the joints and the pins sit on the side's straight part
    pins = [h for h in drilling_plan(BENT).holes if h.role == "left" and h.purpose == "shelf_pin"]
    assert min(h.origin[1] for h in pins) >= 37 - 1e-6


def test_what_cannot_be_bent_is_refused_with_the_reason():
    drawers = P["kitchen_drawer_base"].cabinet()
    for cabinet, changes, bends in ((BASE, {}, ("front_left radius=20",)),
                                    (BASE, {"door_count": 2, "width": 800}, ("front_left radius=150",)),
                                    (drawers, {}, ("front_left radius=150",)),
                                    (BASE, {"back_type": "groove"}, ("back_left radius=150",)),
                                    (BASE, {}, ("front_left radius=150", "front_right radius=150")),
                                    (BASE, {"kerf_pitch": 5}, ("front_left radius=150",))):
        plain = replace(cabinet, **changes)                 # fine without the bend …
        with pytest.raises(ValueError):                     # … refused with it
            replace(plain, bends=bends)
    with pytest.raises(ValueError, match="28"):
        replace(BASE, bends=("front_left radius=20",))
    back = replace(BASE, bends=("back_right radius=120",))
    assert _parts(back)["back"].size[0] == pytest.approx(600 - 120)       # the back screwed on stops at the arc
    assert not [i for i in drilling_plan(back).issues if i.code not in ("pin_moved", "skipped")]


def test_the_cut_list_takes_the_flat_blank_and_the_router_its_kerfs():
    from mobilya.services import gcode
    from mobilya.services.cutlist import from_model
    from mobilya.services.machining import MachineProfile, view_job
    left = _parts(BENT)["left"]
    model = {"parameters": {f: getattr(BENT, f) for f in BENT.__dataclass_fields__}, "label": "Alt",
             "placement": {"z": 0.0},
             "parts": [{"role": p.role, "label": p.display_name, "size_mm": list(p.size), "valid": True,
                        "solid_count": 1, "material": p.material, "thickness_axis": p.thickness_axis}
                       for p in BENT.parts()]}
    row = next(r for r in from_model(model) if r.role == "left")
    flat = 402 + left.bends[0].developed
    assert (row.length, row.width) == (pytest.approx(802), pytest.approx(flat)) and "23" in row.shape
    plan = drilling_plan(BENT)
    view = next(v for v in plan.face_views("left") if v.face == "X+")
    job = view_job(view, left)
    kerfs = [a for a in job.areas if a.kind == "groove" and a.depth == 16]
    assert job.width == pytest.approx(flat) and len(kerfs) == 23
    assert all(a.x1 - a.x0 == pytest.approx(6) and a.y1 - a.y0 == pytest.approx(802) for a in kerfs)
    profile = replace(MachineProfile(), contour=True)
    assert not gcode.validate(job, profile, gcode.generate(job, profile).text).problems


def test_sections_and_views_draw_the_arc():
    from mobilya.services import sections as S
    plan = S.section(BENT, S.Cut("A", "front", "Z", 400, 1))
    face = next(f for f in plan.faces if f.role == "left")
    left = _parts(BENT)["left"]
    assert len(face.outline) >= len(B.profile(left)) + 5 * 23            # the arc, its 23 kerfs open in its outline
    across = S.section(BENT, S.Cut("A", "front", "Y", 60, 1))
    strips = [f.outline for f in across.faces if f.role == "left"]       # December 2026: the teeth and the kerfs
    a, b = min(p[0] for s in strips for p in s), max(p[0] for s in strips for p in s)
    assert len(strips) > 1 and (a, b) == (pytest.approx(150 - math.sqrt(150 ** 2 - 90 ** 2), abs=0.5),
                                          pytest.approx(150 - math.sqrt(132 ** 2 - 90 ** 2), abs=0.5))
    assert "left" in S.view_shapes(BENT, "top")
    assert next(box for role, _, box in S.view_outlines(BENT, "front") if role == "left")[2] == pytest.approx(190)


# --- November 2026, stages 2 and 3: the top and bottom edges, runs to the far side, formers and linings -----------
WALL = P["kitchen_wall"].cabinet()          # 600 × 720 × 320, the top over the sides, the bottom between them


def test_a_side_bent_into_the_top_and_a_top_bent_into_the_side():
    parts = _parts(replace(WALL, bends=("top_left radius=150",)))
    assert parts["left"].size[2] == pytest.approx(720 - 150) and parts["left"].bends[0].end == "top"
    assert parts["top"].position[0] == pytest.approx(150)               # the top starts where the arc ends
    assert parts["back"].shape and parts["door_1"].shape                # the back and the door rounded with it
    down = _parts(replace(WALL, bends=("top_left radius=150 board=top extend=30",)))
    assert down["top"].bends and down["top"].position[0] == pytest.approx(150)
    assert down["left"].size[2] == pytest.approx(720 - 150 - 30)        # the side stops under the run
    far = _parts(replace(WALL, bends=("top_left radius=150 extend=far",)))
    assert "top" not in far and far["left"].bends[0].extend == pytest.approx(600 - 150)


def test_the_run_is_doweled_to_the_board_it_meets():
    plan = drilling_plan(replace(WALL, bends=("top_left radius=150",)))
    seam = [h for h in plan.holes if "-bend-" in h.joint]
    assert {(h.role, h.face) for h in seam} == {("left", "Z+"), ("top", "X-")}
    assert not [i for i in plan.issues if i.code not in ("pin_moved", "skipped")]
    glued = drilling_plan(replace(WALL, bends=("top_left radius=150 join=glue",)))
    assert not [h for h in glued.holes if "-bend-" in h.joint]
    far = drilling_plan(replace(WALL, bends=("top_left radius=150 extend=far",)))
    on_run = [h for h in far.holes if "-bend-" in h.joint and h.role == "left"]
    assert on_run and all(h.face == "X+" and h.origin[2] > 570 for h in on_run)     # past the box: on the run


def test_shelves_step_back_and_hinges_move_clear_of_the_arc():
    front = replace(WALL, bends=("top_front radius=200 extend=40",))
    parts = _parts(front)
    assert parts["shelf_02"].position[1] == pytest.approx(18 + 2)       # behind the run hanging down the front
    assert parts["door_1"].size[2] == pytest.approx(720 - 240 - 3)      # the door below the bend
    pins = [h for h in drilling_plan(front).holes if h.purpose == "shelf_pin" and h.origin[2] > 400]
    assert min(h.origin[1] for h in pins) >= 20 + 32 - 1e-6
    arch = replace(P["wardrobe"].cabinet(), bends=("top_left radius=200", "top_right radius=200"))
    plan = drilling_plan(arch)
    left = _parts(arch)["left"]
    plates = [h for h in plan.holes if h.purpose == "hinge_plate"]
    assert plates and max(h.origin[2] for h in plates if h.role == "left") < left.size[2]
    assert not [i for i in plan.issues if i.code not in ("pin_moved", "skipped")]
    single = replace(WALL, bends=("top_left radius=150",))
    assert single.door_leaves()[0].hinge_side == "right"                # away from the bent side


def test_formers_and_a_lining_go_inside_the_arc():
    from mobilya.services.cutlist import from_model
    spec = replace(WALL, bends=("top_left radius=150 support=2 cover=3",))
    parts = _parts(spec)
    lining = parts["bend_cover_top_left"]
    assert lining.arc.inner == pytest.approx(150 - 18 - 3) and lining.arc.outer == pytest.approx(150 - 18)
    formers = [p for p in parts.values() if p.role.startswith("bend_support_top_left")]
    assert len(formers) == 2 and all(p.shape and p.thickness_axis == "Y" for p in formers)
    model = {"parameters": {f: getattr(spec, f) for f in spec.__dataclass_fields__}, "label": "W",
             "placement": {"z": 0.0},
             "parts": [{"role": p.role, "label": p.display_name, "size_mm": list(p.size), "valid": True,
                        "solid_count": 1, "material": p.material, "thickness_axis": p.thickness_axis}
                       for p in spec.parts()]}
    row = next(r for r in from_model(model) if r.role == lining.role)
    assert row.thickness == pytest.approx(3) and {round(row.length), round(row.width)} == {312, round(lining.arc.length)}


def test_what_cannot_be_bent_at_the_top_or_bottom_is_refused():
    for cabinet, bends in ((WALL, ("top_left radius=150", "front_left radius=150")),        # meet at a corner
                           (P["kitchen_base"].cabinet(), ("bottom_left radius=150",)),        # a plinth between
                           (P["kitchen_base"].cabinet(), ("bottom_front radius=150",)),       # the plinth under it
                           (WALL, ("top_left radius=150 extend=far", "top_right radius=150")),
                           (WALL, ("top_left radius=150 board=top extend=far",)),
                           (replace(WALL, back_type="groove"), ("top_back radius=100",))):
        with pytest.raises(ValueError):
            replace(cabinet, bends=bends)


def test_sections_cut_the_top_bends():
    from mobilya.services import sections as S
    spec = replace(WALL, bends=("top_left radius=150 cover=3",))
    across = S.section(spec, S.Cut("A", "front", "Y", 150, 1))
    left = next(f for f in across.faces if f.role == "left")
    side = _parts(spec)["left"]
    assert len(left.outline) >= len(B.profile(side)) + 5 * side.bends[0].kerfs.count   # the arc and its kerfs
    assert "bend_cover_top_left" in {f.role for f in across.faces}
    assert {"left", "bend_cover_top_left"} <= set(S.view_shapes(spec, "front"))


def test_the_door_systems_beside_the_bends():
    """Lift-up flaps hang on the top, drawers go behind a front: refused with a bent top (front) edge; a single door
    swings away from a side bent at its top or bottom, a pair of doors under an arch keep their plates on the
    sides' straight parts."""
    for changes, bends in (({"hinge_side": "top"}, ("top_right radius=150",)),
                           ({"drawer_count": 2, "drawer_height": 150}, ("top_front radius=150",)),
                           ({"door_style": "framed"}, ("top_left radius=150",))):
        plain = replace(WALL, **changes)                    # fine without the bend …
        with pytest.raises(ValueError):                     # … refused with it
            replace(plain, bends=bends)
    for bends, side in ((("bottom_left radius=120",), "right"), (("top_right radius=120",), "left")):
        assert replace(WALL, bends=bends).door_leaves()[0].hinge_side == side


def test_the_drawing_the_exploded_view_and_the_drilling_plan_show_the_bends():
    from mobilya.services import pictorial
    from mobilya.services.exploded import explode
    from mobilya.services.sections import part_cut, part_outline
    spec = replace(WALL, bends=("top_front radius=150 extend=40",))
    top = _parts(spec)["top"]
    assert len(part_outline(top, 1, 2)) > 20                            # seen from the side: its cross-section
    assert part_outline(top, 0, 2)[0] != part_outline(_parts(WALL)["top"], 0, 2)[0]   # from the front: down its run
    assert len(part_cut(top, 0, 300, 1, 2)[0]) > 20                     # the side section cuts the arc
    assert part_cut(_parts(spec)["shelf_01"], 0, 300, 1, 2) is None     # a plain board: its rectangle
    solids = pictorial.part_solids(top, (1, 1, 1), (0.5, 0.5, 0.5), "top")
    assert len(solids) == 1 and len(solids[0].faces) > 20 and any(f.round for f in solids[0].faces)
    exploded = {p.role: p for p in explode(spec)}
    assert exploded["top"].high[2] - exploded["top"].low[2] == pytest.approx(150 + 40, abs=0.5)
    plan = drilling_plan(spec)
    flat = next(v for v in plan.shown_views("top") if v.face == "Z-")
    assert flat.height == pytest.approx(top.size[1] + top.bends[0].developed) or \
        flat.width == pytest.approx(top.size[1] + top.bends[0].developed)
    assert len([g for g in flat.grooves if g[4].name]) == top.bends[0].kerfs.count
    assert all(v.width == w.width for v, w in zip(plan.face_views("left"), plan.shown_views("left")))


# --- December 2026: the kerfs as the bent board has them, and the bends on the technical drawings ------------------
BENDS = ((BASE, "front_left radius=150 extend=40", "left"), (BASE, "front_right radius=60", "right"),
         (WALL, "top_left radius=150 extend=40", "left"), (WALL, "top_front radius=40", "top"),
         (WALL, "top_left radius=120 board=top", "top"), (WALL, "bottom_back radius=100", "bottom"))


@pytest.mark.parametrize("cabinet, text, role", BENDS)
def test_the_teeth_between_the_kerfs_keep_their_walls_parallel_and_the_skin_is_even(cabinet, text, role):
    """The kerfs are cut with parallel walls, cutter wide; the bend turns the teeth between them but does not bend
    them: every tooth is as thick at its tip as at its root (the pitch as cut less the cutter), every kerf is cutter
    wide at its bottom and closes towards its mouth, and the skin left under every kerf is kerf_skin (before December
    2026 the kerfs were drawn parallel at their closed width, the teeth wedges, thinner at the tip than at the root)."""
    part = _parts(replace(cabinet, bends=(text,)))[role]
    bend = part.bends[0]
    kerfs, centre, r = bend.kerfs, bend.centre(part), bend.radius
    outlines = B.kerf_outlines(bend, part)
    assert len(outlines) == kerfs.count

    def radius(p):
        return math.dist(p, centre)
    skin = bend.thickness - kerfs.depth
    for outline in outlines:
        assert radius(outline[0]) == pytest.approx(r - bend.thickness)           # the mouth on the inner face
        assert radius(outline[-1]) == pytest.approx(r - bend.thickness)
        assert all(r - radius(p) == pytest.approx(skin) for p in outline[1:-1])  # the bottom: the same skin
        bottom, mouth = math.dist(outline[1], outline[-2]), math.dist(outline[0], outline[-1])
        assert bottom == pytest.approx(kerfs.width * (r - skin) / (r - skin / 2), rel=0.02)   # cutter wide …
        assert mouth < bottom                                                    # … closing towards the mouth
    tooth = kerfs.pitch - kerfs.width
    for before, after in zip(outlines, outlines[1:]):
        assert math.dist(before[-1], after[0]) == pytest.approx(tooth)           # its tip …
        assert math.dist(before[-2], after[1]) == pytest.approx(tooth)           # … and its root alike
    for k, outline in enumerate(outlines):                                       # in order round the arc, evenly
        angle = math.atan2(outline[1][1] - centre[1], outline[1][0] - centre[0])
        if k:
            step = abs((angle - last + math.pi) % (2 * math.pi) - math.pi)
            assert step == pytest.approx(kerfs.pitch / (kerfs.arc / (math.pi / 2)), rel=1e-6)
        last = angle


def test_the_section_the_3d_kerfs_and_the_plan_share_one_outline():
    """The section's outline goes in and out of each kerf (no closed slot drawn over the inner face), on the same
    points as the 3D model's kerfs (``kerf_outlines``) and the plan drawing."""
    from mobilya.services import sections as S
    left = _parts(BENT)["left"]
    face = next(f for f in S.section(BENT, S.Cut("A", "front", "Z", 400, 1)).faces if f.role == "left")
    seen = {(round(-u, 6), round(v, 6)) for u, v in face.outline}                 # the plan section is mirrored
    corners = [p for outline in B.kerf_outlines(left.bends[0], left) for p in outline]
    assert all((round(p[0], 6), round(p[1], 6)) in seen for p in corners)
    plan = {(round(u, 6), round(v, 6)) for u, v in S.part_outline(left, 0, 1)}
    assert all((round(p[0], 6), round(p[1], 6)) in plan for p in corners)
    assert B.profile(left) == B.section_outline(left)                              # the perspective keeps it smooth


def test_a_bent_vertical_edge_is_drawn_from_above_with_its_tangent_edges():
    """The drawing (and its PDF) takes the plan view for a cabinet with a vertical edge bent (the side section
    passes by the arc); the front and side views draw the arc's tangent edges as thin lines; the front view paints
    the bent side over the shelves behind its arc."""
    from mobilya.services import sections as S
    from mobilya.ui.drawing_pdf import _notes
    from mobilya.ui.drawings import _near, shows_plan
    assert shows_plan(BENT) and not shows_plan(BASE)
    assert any("R150" in note and "23" in note for note in _notes(BENT))           # the bend and its kerfs noted
    assert not shows_plan(replace(WALL, bends=("top_front radius=150",)))           # the side section cuts that arc
    (role, a, b), = S.view_tangents(BENT, "front")
    assert role == "left" and a[0] == b[0] == pytest.approx(150) and abs(b[1] - a[1]) == pytest.approx(802)
    (_, a, b), = S.view_tangents(BENT, "left")
    assert a[0] == b[0] == pytest.approx(-150)                                      # mirrored: -Y
    assert not S.view_tangents(BENT, "top") and not S.view_tangents(BENT, "side")   # along it / behind the side
    assert S.view_tangents(replace(WALL, bends=("top_front radius=150",)), "front")[0][1][1] == pytest.approx(720 - 150)
    parts = _parts(BENT)
    assert parts["left"].position[1] == pytest.approx(150)                          # its box: the straight part …
    assert _near(parts["left"], 1) == pytest.approx(0) == _near(parts["right"], 1)  # … its arc reaches the front
    assert _near(parts["door_1"], 1) == pytest.approx(-18)


def test_a_section_sees_a_board_cut_round_the_arc_as_it_is():
    """Beyond the plane, the top cut round the arc is drawn by its outline, not by its rectangle."""
    from mobilya.services import sections as S
    found = S.section(BENT, S.Cut("A", "front", "Z", 400, 1))
    tops = [outline for outline in found.beyond_shapes if len(outline) > 4]
    assert tops and not any(box[0] == pytest.approx(-600) and box[1] == pytest.approx(0) for box in found.beyond)


def test_a_door_rounded_beside_a_bent_edge_keeps_its_handle_on_the_board():
    """A wall door rounded under a side bent into the top: its handle holes stay HANDLE_END from the rounded edge
    along the handle line (before December 2026 the top hole was 13 mm from it and the bar stood over the edge), the
    3D handle with them; a plain door is unchanged."""
    from mobilya.domain.drilling.common import HANDLE_END
    from mobilya.domain.drilling.handle_holes import door_handle_x, door_span
    from mobilya.domain.fittings import fittings
    spec = replace(WALL, bends=("top_left radius=150 extend=40",))
    leaf = spec.door_leaves()[0]
    x = door_handle_x(leaf)
    low, high = door_span(spec, leaf, x)
    assert low == 0 and high < leaf.size[2] - 50                        # the rounded corner over the handle line
    holes = [h for h in drilling_plan(spec).for_role(leaf.role) if h.purpose == "handle"]
    assert len(holes) == 2 and max(h.origin[2] for h in holes) <= high - HANDLE_END + 1e-6
    bar = next(f for f in fittings(spec) if f.kind == "bar")
    top = max(s.origin[2] + (s.size[1] if s.direction[2] else 0) for s in bar.solids)
    assert top < leaf.position[2] + high - 10                            # the bar's end on the board, clear of it
    plain = WALL.door_leaves()[0]
    assert door_span(WALL, plain, door_handle_x(plain)) == (0.0, plain.size[2])
    assert max(h.origin[2] for h in drilling_plan(WALL).for_role(plain.role) if h.purpose == "handle") == \
        pytest.approx(plain.size[2] - HANDLE_END)
