"""The face-to-face redesign of bound parts (November 2026) in plain Python: a face turned about one of its edges
(the infrastructure for boards at any angle), binding a face with a gap or an end at an angle, freeing an end, the
numbers of the face card, and what the 3D view shows under the mouse."""
from dataclasses import replace
import re

import pytest

from mobilya.domain.bound import pick, relation
from mobilya.domain.bound.rules import JointRule, Joints
from mobilya.domain.bound.scene import TURNED, scene_of
from mobilya.domain.bound.solver import OK, solve
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span, from_native, native_values
from mobilya.i18n import tr
from tests.test_stage_bp1 import CABINET, F, project, shelf


def _turned_shelf(angle: float = 15.0, edge: str = "-y") -> BoundPart:
    return BoundPart(Layout("face", Anchor(F("bottom", "+z").turned(edge, angle), 100.0)),
                     Span(Anchor(F("left", "+x")), Anchor(F("right", "-x"))),
                     Span(Anchor(F("left", "-y"), 20), Anchor(F("back", "-y"))))


# ---------------------------------------------------------------------------------------------- a turned face
def test_a_turned_face_is_written_read_and_checked():
    turned = F("bottom", "+z").turned("-y", 15)
    assert turned.text() == "Cabinet/bottom/+z/-y@15" and FaceRef.parse(turned.text()) == turned
    assert FaceRef.from_json(turned.to_json()) == turned and turned.to_json()["turn"] == {"edge": "-y", "angle": 15.0}
    assert turned.base == F("bottom", "+z") and F("bottom", "+z").turned("-y", 0) == F("bottom", "+z")
    spec = _turned_shelf()
    assert from_native(native_values(spec)) == spec and BoundPart.from_json(spec.to_json()) == spec
    message = tr("A turned face is turned about one of its edges (a side across the face: +x, -x, +y, -y, +z, -z) by "
                 "an angle of −89…89°.")
    for bad in (("+z", 10), ("-y", 95), ("up", 10), ("-y", float("nan"))):
        with pytest.raises(ValueError, match=re.escape(message)):
            FaceRef("Cabinet", "bottom", "+z", turn=bad)
    with pytest.raises(ValueError):
        FaceRef.parse("Cabinet/bottom/+z/-y@")


def test_a_shelf_on_a_turned_bottom_slopes_and_follows_the_cabinet():
    scene = scene_of(project())
    solution = solve(scene, _turned_shelf(), "Shoes")
    assert solution.state == OK and solution.problems == []
    assert solution.host.owner == "" and solution.host.frame.tilt == pytest.approx(15.0)    # in no cabinet
    copy = solution.copies[0]
    assert copy.shaped and copy.size[0] == pytest.approx(764.0)        # its front and back cut to the vertical faces
    assert solution.labels["start"] == "Dolap 1 ▸ " + tr("{face}, turned {angle}° about its {edge}", face=tr("Bottom")
                                                          + " ▸ " + tr("top face"), angle="15", edge=tr("front edge"))
    wider = solve(scene_of(project(cabinet=replace(CABINET, width=1000))), _turned_shelf(), "Shoes")
    assert wider.copies[0].size[0] == pytest.approx(964.0)
    # The far edge rises: the back of the shelf is higher than its front.
    frame = solution.host.frame
    low, high = copy.low, copy.high
    front = frame.world((low[0].value, low[1].value, low[2].value))
    back = frame.world((low[0].value, high[1].value, low[2].value))
    assert back[2] > front[2] + 100
    # The 3D marks name every face it is bound to, the turned one too.
    assert set(pick.marks(scene, solution).refs()) == {"start", "a1", "a2", "b1", "b2"}


def test_a_partition_turned_about_the_back_edge_of_a_side():
    scene = scene_of(project())
    spec = BoundPart(Layout("face", Anchor(F("left", "+x").turned("+y", 20))),
                     Span(Anchor(F("bottom", "+z")), Anchor(F("top", "-z"))),
                     Span(Anchor(F("back", "-y")), None, 300.0, "out"))
    solution = solve(scene, spec, "Angled")
    assert solution.state == OK and solution.copies[0].size == pytest.approx((18.0, 300.0, 684.0))
    assert scene.resolve(spec.layout.start.face).box.group == TURNED


# ---------------------------------------------------------------------------------------------- binding a face
def _solved(spec: BoundPart):
    scene = scene_of(project())
    return scene, solve(scene, spec, "Bound1")


def test_a_face_is_bound_with_a_gap_and_an_end_may_meet_a_face_at_an_angle():
    scene, solution = _solved(shelf())
    gapped = relation.relate(shelf(), "b2", F("back", "-y"), relation.world_normal(solution, "b2"), (0, -1, 0),
                             "Bound1", gap=12.0)
    assert gapped.b.second == Anchor(F("back", "-y"), 12.0)
    assert solve(scene, gapped, "Bound1").size("b") == pytest.approx(solution.size("b") - 12.0)
    leaning = F("back", "-y").turned("+z", 30)
    angled = relation.relate(shelf(), "b2", leaning, relation.world_normal(solution, "b2"),
                             relation.reference_normal(scene, leaning), "Bound1")
    result = solve(scene, angled, "Bound1")
    assert result.state == OK and result.copies[0].shaped                 # its back edge cut along the leaning face
    with pytest.raises(ValueError, match=re.escape(tr("The reference face stands at more than {angle}° to this end "
                                                      "of the board: pick a face across it.", angle="75"))):
        relation.relate(shelf(), "b2", F("shelf_01", "+z"), (0, 1, 0), (0, 0, 1), "Bound1")


def test_freeing_an_end_keeps_the_board_and_its_bands_and_joints_follow():
    rule = JointRule("dowel")
    spec = shelf(bands=("a1",), joints=Joints(None, None, (("a1", rule),)))
    scene, solution = _solved(spec)
    free_b2 = relation.release(spec, "b2", solution, scene)
    assert free_b2.b == Span(Anchor(F("left", "-y"), 20), None, solution.size("b"), "in")
    free_a1 = relation.release(spec, "a1", solution, scene)
    assert free_a1.a == Span(Anchor(F("right", "-x")), None, 764.0, "out")
    assert free_a1.bands == ("a2",) and free_a1.joints.faces == (("a2", rule),)     # the freed end is a2 now
    for freed in (free_b2, free_a1):
        again = solve(scene, freed, "Bound1")
        assert again.copies[0].size == solution.copies[0].size
        assert again.copies[0].position == solution.copies[0].position
    for face, words in (("b2", "This end is already free: type its size."),
                        ("b1", "The board needs a face in each direction: bind its other end first, then free this "
                               "one."),
                        ("t1", "The large faces hold the board's place: bind them to another face instead of freeing "
                               "them.")):
        with pytest.raises(ValueError, match=re.escape(tr(words))):
            relation.release(free_b2, face, solve(scene, free_b2, "Bound1"), scene)


def test_the_face_card_rows_and_their_numbers():
    scene, solution = _solved(shelf())
    rows = {row.face: row for row in relation.bindings(shelf(), solution, scene)}
    assert [row.face for row in relation.bindings(shelf(), solution, scene)] == ["t1", "t2", "a1", "a2", "b1", "b2"]
    assert rows["t1"].word == tr("bottom face") and rows["t1"].value == 300.0 and rows["t1"].against is True
    assert rows["t2"].state == "thickness" and rows["t2"].value == 18.0
    assert rows["a1"].label == tr("Left side") + " ▸ " + tr("inner face")
    assert rows["a1"].full == "Dolap 1 ▸ " + rows["a1"].label
    assert rows["b1"].against is False and rows["b1"].value == 20.0            # flush with the front edges
    free = relation.release(shelf(), "b2", solution, scene)
    row = relation.bindings(free, solve(scene, free, "Bound1"), scene)[-1]
    assert row.state == "free" and row.kind == "size" and row.value == pytest.approx(solution.size("b"))
    assert relation.set_value(shelf(), "t1", 250).layout.start.gap == 250
    assert relation.set_value(shelf(), "t2", 25).thickness == 25
    assert relation.set_value(free, "b2", 400).b.size == 400 and relation.set_value(shelf(), "a2", 5).a.second.gap == 5
    spread = shelf(layout=Layout("spread", Anchor(F("bottom", "+z")), Anchor(F("top", "-z")), count=3))
    first = relation.bindings(spread, solve(scene, spread, "Bound1"), scene)[0]
    assert first.state == "copies" and first.label.startswith(tr("{count} copies: {start} ↔ {end}", count=3,
                                                                    start="", end="")[:4])
    assert relation.hinges(scene, F("bottom", "+z"))[0] == ("-y", tr("front edge"))
    turned = relation.turn(shelf(), "t1", "-y", 10)
    assert turned.layout.start == Anchor(F("bottom", "+z").turned("-y", 10), 300.0)
    assert relation.turn(turned, "t1", "-y", 0).layout.start.face == F("bottom", "+z")
    with pytest.raises(ValueError):
        relation.turn(free, "b2", "-y", 10)                                   # a free end has no face to turn


def test_what_the_mouse_shows():
    scene, solution = _solved(shelf())
    hit = pick.face_at(scene, (400.0, 552.0, 600.0), "Cabinet", "back")
    marks = pick.hover_marks(hit, "back", "hover", solution)
    assert [(face.slot, face.tone) for face in marks.faces] == [("hover", "hover")] and len(marks.boards) == 1
    assert all(abs(corner[1] - (552.0 - pick.LIFT)) < 1e-6 for corner in marks.faces[0].corners)    # on the back
    active = pick.hover_marks(None, "front", "active", None, (solution, "b1"))
    assert active.faces[0].slot == "board" and not active.boards
    assert all(abs(corner[1] - (20.0 - pick.LIFT)) < 1e-6 for corner in active.faces[0].corners)    # its front edge
    floor = pick.face_rect(hit.box, hit.side, (400.0, 552.0, 600.0), reach=100.0)
    assert max(c[0] for c in floor) - min(c[0] for c in floor) == pytest.approx(200.0)
