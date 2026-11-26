"""Bound parts know what they are and never stand inside each other (November 2026), in plain Python and in the panel
(in-memory FreeCAD): the bottom and the top of a carcass are no shelves (named so, jointed like a carcass, never on
shelf pins); a click on a reference volume's face puts the board against it, named by where it is; a click on a
board's own face never lays a second board on it; a new board is fitted between the boards it would run into, a change
that would put it inside another is refused with the reason and ⇲ Fit, and the list marks a part that does."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.bound import joints as joint_model, pick, relation
from mobilya.domain.bound.rules import DEFAULT_SET, Joints
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import solve
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span
from mobilya.i18n import tr
from tests.test_bound_backs import DEPTH, HEIGHT, T, WIDTH, _build, panel, session  # noqa: F401 - fixtures
from tests.test_stage_bp2_gui import _bound, click, qt_app  # noqa: F401 - fixtures


def _shelf_across_the_volume(box: str, gap: float = 300.0) -> BoundPart:
    face = lambda side: FaceRef(box, "inside", side)                   # noqa: E731
    return BoundPart(Layout("face", Anchor(face("-z"), gap)), Span(Anchor(face("-x")), Anchor(face("+x"))),
                     Span(Anchor(face("-y")), Anchor(face("+y"))), label="Raf")


def test_the_bottom_and_the_top_close_the_carcass_and_are_jointed_like_it(session):
    from mobilya.services import bound_joints
    box, names = _build(session)
    project = session.project()
    scene = scene_of(project)
    solutions = {m["name"]: solve(scene_of(project, without=[m["name"]]), BoundPart.from_json(m["spec"]), m["name"])
                 for m in project["bound"]}
    assert joint_model.placing_of(solutions[names["Alt"]], scene) == "carcass"
    assert joint_model.placing_of(solutions[names["Üst"]], scene) == "carcass"
    left, right = FaceRef(names["Sol"], "bound_1_01", "+x"), FaceRef(names["Sağ"], "bound_2_01", "-x")
    shelf = BoundPart(Layout("face", Anchor(FaceRef(names["Alt"], "bound_3_01", "+z"), 300)),
                      Span(Anchor(left), Anchor(right)), Span(Anchor(FaceRef(box, "inside", "-y")), None, 500.0),
                      joints=Joints(DEFAULT_SET))
    assert joint_model.placing_of(solve(scene, shelf, "Shelf"), scene) == "shelf"     # the sides above and below
    from dataclasses import replace
    plan = bound_joints.plan_project(project, {m["name"]: replace(BoundPart.from_json(m["spec"]),
                                                                  joints=Joints(DEFAULT_SET))
                                               for m in project["bound"]})
    for label in ("Alt", "Üst"):                                      # never on shelf pins: the rule set's carcass joint
        kinds = {row.kind for row in plan.face_list(names[label]) if row.state == "made"}
        assert kinds == {DEFAULT_SET.partition.kind}, (label, kinds)


def test_a_board_inside_another_is_found_fitted_and_a_back_in_its_groove_is_not_one(session):
    from mobilya.domain.bound import backs
    box, names = _build(session)
    scene = scene_of(session.project())
    shelf = _shelf_across_the_volume(box)
    solution = solve(scene, shelf, "New")
    assert set(solution.overlaps) == {(names["Sol"], "bound_1_01"), (names["Sağ"], "bound_2_01")}
    text = relation.overlap_text(solution, scene)
    assert "⇲" in text and "Raf" in text and "Sol" in text
    fitted = relation.fit(shelf, lambda spec: solve(scene, spec, "New"), scene)
    result = solve(scene, fitted, "New")
    assert not result.overlaps and result.copies[0].size[0] == pytest.approx(WIDTH - 2 * T)
    assert {fitted.a.first.face.object, fitted.a.second.face.object} == {names["Sol"], names["Sağ"]}
    # Inside the bottom across its thickness: no end can fit it.
    inside = _shelf_across_the_volume(box, gap=5.0)
    assert relation.fit(inside, lambda spec: solve(scene, spec, "New"), scene) is None
    # A back in a groove reaches into the four boards on purpose: no overlap, no warning.
    opening = backs.opening_at(scene, pick.face_at(scene, (400.0, DEPTH, 360.0), box, "inside"))
    grooved = solve(scene, backs.propose_back(opening, "groove"), "Back")
    assert grooved.overlaps == [] and not any("Sol" in warning for warning in grooved.warnings)


def test_a_click_on_a_boards_face_never_lays_a_second_board_on_it(session):
    box, names = _build(session)
    scene = scene_of(session.project())
    hit = pick.face_at(scene, (400.0, 280.0, T), names["Alt"], "bound_3_01")      # the bottom's top face
    space = pick.space_at(scene, hit)
    assert pick.default_placing(space, "shelf") == "spread"
    shelf = solve(scene, pick.propose(space, "shelf"), "New")
    assert shelf.copies[0].position[2] == pytest.approx(T + (HEIGHT - 2 * T - T) / 2)    # in the middle
    volume = pick.face_at(scene, (400.0, 280.0, 0.0), box, "inside")                # the volume's floor: no board
    assert pick.default_placing(pick.space_at(scene, volume), "shelf") == "face"


def test_the_owners_carcass_in_an_empty_volume_is_named_by_its_parts_and_never_overlaps(panel):
    window = panel
    bound = _bound(window)
    clicks, box_ui = bound.clicks, bound.clicks.box
    assert window._dispatch("face_box_create", {**window._context(), "args": {
        "size": {"width": WIDTH, "height": HEIGHT, "depth": DEPTH}, "placement": {"x": 0, "y": 0, "z": 0}}})
    box = window.project["face_boxes"][0]["name"]
    # Bottom and top first (full width), then the sides: each click puts the board against the face it lands on,
    # whatever board was chosen before; the sides stop at the bottom and the top.
    for point, kind, name in (((400.0, 280.0, 0.0), "shelf", "Bottom"), ((400.0, 280.0, HEIGHT), "shelf", "Top"),
                              ((0.0, 280.0, 360.0), "partition", "Left side"),
                              ((WIDTH, 280.0, 360.0), "partition", "Right side")):
        bound._enter_create_mode()
        clicks.hovered(point, box, "inside")
        assert box_ui.hover_line.text().startswith(tr("Click: {kind} here — {size}", kind=tr(name), size="")[:10])
        clicks.view_clicked([(box, "inside")], (box, "Face1", point))
        assert clicks.kind == kind and bound.label_input.text() == tr(name)
        clicks.create()
    parts = {m["label"]: m for m in window.project["bound"]}
    assert set(parts) == {tr("Bottom"), tr("Top"), tr("Left side"), tr("Right side")}
    assert all(not m.get("overlaps") for m in parts.values())
    side = parts[tr("Left side")]["copies"][0]
    assert side["position_mm"][2] == pytest.approx(T) and side["size_mm"][2] == pytest.approx(HEIGHT - 2 * T)
    # A shelf: a click on the left side's inner face — in the middle of the carcass, named Raf; the next one Raf 2.
    left = parts[tr("Left side")]["name"]
    for label in (tr("Shelf"), tr("Shelf") + " 2"):
        bound._enter_create_mode()
        clicks.view_clicked([(left, "bound_3_01")], (left, "Face1", (T, 280.0, 200.0 if "2" in label else 500.0)))
        assert clicks.kind == "shelf"
        clicks.create()
        assert window.project["bound"][-1]["label"] == label
    # The shelf made to run into the sides in the form: refused with the reason, then ⇲ Fit puts it back.
    shelf = window.project["bound"][-1]["name"]
    bound.select_part(shelf)
    steps = len(window.cad.transactions)
    bound.span_a.first.set_face(FaceRef(box, "inside", "-x"))
    bound.update_part()
    assert window.cad.transactions[steps:] == [] and "⇲" in box_ui.status.text()
    assert not box_ui.fit_button.isHidden()
    click(box_ui.fit_button)
    # Fitted back between the sides: the part as it was (nothing to change), the form clean again.
    assert window.cad.transactions[steps:] == [] and box_ui.fit_button.isHidden() and not bound.form_is_dirty()
    assert bound.spec().a.first.face.object == left
    # The back behind it all: the shelves inside are looked past, it covers the whole carcass.
    bound._enter_create_mode()
    clicks.view_clicked([(box, "inside")], (box, "Face1", (400.0, DEPTH, 600.0)))
    back = window.project["bound"][-1]
    assert back["label"] == tr("Back") and back["copies"][0]["size_mm"] == pytest.approx([WIDTH, 8.0, HEIGHT])
    assert not any(m.get("overlaps") for m in window.project["bound"])
    # The next board is a board again, not the back's MDF 8 mm (the panel model of the part shown before).
    clicks.hovered((T, 280.0, 600.0), left, "bound_3_01")
    assert "× 18 mm" in box_ui.hover_line.text(), box_ui.hover_line.text()
    clicks.view_clicked([(left, "bound_3_01")], (left, "Face1", (T, 280.0, 600.0)))
    assert bound.spec().thickness == T and bound.spec().panel.thickness == T


def test_the_list_marks_a_part_standing_inside_another(panel):
    window = panel
    bound = _bound(window)
    assert window._dispatch("face_box_create", {**window._context(), "args": {
        "size": {"width": WIDTH, "height": HEIGHT, "depth": DEPTH}, "placement": {"x": 0, "y": 0, "z": 0}}})
    box = window.project["face_boxes"][0]["name"]
    bottom = BoundPart(Layout("face", Anchor(FaceRef(box, "inside", "-z"))),
                       Span(Anchor(FaceRef(box, "inside", "-x")), Anchor(FaceRef(box, "inside", "+x"))),
                       Span(Anchor(FaceRef(box, "inside", "-y")), Anchor(FaceRef(box, "inside", "+y"))))
    for label in ("A", "B"):                     # two boards in one place, made by a script (the command allows it)
        assert window._dispatch("bound_create", {**window._context(), "label": label,
                                                 "spec": {k: v for k, v in bottom.to_json().items() if k != "panel"}})
    bound._refresh_list()
    texts = [bound.part_list.item(i).text() for i in range(bound.part_list.count())]
    assert texts[-1].startswith("⧉ ") and not texts[0].startswith("⧉ "), texts   # the later one stands in the first
