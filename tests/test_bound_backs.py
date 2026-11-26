"""A back for a carcass built from bound parts (November 2026), in plain Python and in the panel (in-memory FreeCAD):
two sides, a bottom and a top in a reference volume; the mouse over the volume's back offers the back, one click
makes it with its four edges on the carcass, as a cabinet's back (screwed on, in a groove, in a rabbet), and it stays
fitted when the carcass changes."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import replace

import pytest

from mobilya import api
from mobilya.domain.bound import backs, pick
from mobilya.domain.bound.rules import DEFAULT_SET, Joints
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import OK, solve
from mobilya.domain.bound.spec import Anchor, BoundPart, FaceRef, Layout, Span
from mobilya.i18n import tr
from mobilya.settings import Settings
from tests.api_fakes import ApiCad
from tests.test_stage_bp2_gui import _bound, click, qt_app  # noqa: F401 - fixtures

WIDTH, DEPTH, HEIGHT, T = 800.0, 560.0, 720.0, 18.0
BEHIND = (400.0, DEPTH, 360.0)                    # a point on the volume's back face, behind the carcass


def _carcass_specs(box: str) -> list[tuple[str, BoundPart]]:
    """Two sides on the volume's left and right, a bottom and a top between them, all full depth."""
    def face(side: str, obj: str = box, role: str = "inside") -> FaceRef:
        return FaceRef(obj, role, side)
    depth = Span(Anchor(face("-y")), Anchor(face("+y")))
    side = lambda on: BoundPart(Layout("face", Anchor(face(on)), None, "above"),            # noqa: E731
                                Span(Anchor(face("-z")), Anchor(face("+z"))), depth)
    return [("Sol", side("-x")), ("Sağ", side("+x"))]


def _build(session) -> tuple[str, dict]:
    box = session.execute("face_box_create", {"size": {"width": WIDTH, "height": HEIGHT, "depth": DEPTH},
                                              "placement": {"x": 0, "y": 0, "z": 0}})["name"]
    names = {}
    for label, spec in _carcass_specs(box):
        names[label] = session.execute("bound_create", {"spec": _json(spec), "label": label})["name"]
    left, right = FaceRef(names["Sol"], "bound_1_01", "+x"), FaceRef(names["Sağ"], "bound_2_01", "-x")
    depth = Span(Anchor(FaceRef(box, "inside", "-y")), Anchor(FaceRef(box, "inside", "+y")))
    for label, on, align in (("Alt", "-z", "above"), ("Üst", "+z", "above")):
        spec = BoundPart(Layout("face", Anchor(FaceRef(box, "inside", on)), None, align),
                         Span(Anchor(left), Anchor(right)), depth)
        names[label] = session.execute("bound_create", {"spec": _json(spec), "label": label})["name"]
    return box, names


def _json(spec: BoundPart) -> dict:
    return {k: v for k, v in spec.to_json().items() if k != "panel"}


@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Arkalık", "code": "AR"})
    return session


def _sits_on_the_carcass(solution, kind: str) -> None:
    """The back's four edges where the carcass is: over its outline (screwed on) or 7 mm into its four boards."""
    copy = solution.copies[0]
    low, high = copy.position, tuple(p + s for p, s in zip(copy.position, copy.size))
    reach = backs.GROOVE_REACH
    if kind == "surface":
        assert low == pytest.approx((0.0, DEPTH, 0.0)) and high == pytest.approx((WIDTH, DEPTH + 8, HEIGHT))
    else:
        assert low[0] == pytest.approx(T - reach) and high[0] == pytest.approx(WIDTH - T + reach)
        assert low[2] == pytest.approx(T - reach) and high[2] == pytest.approx(HEIGHT - T + reach)
        rear = DEPTH - (backs.SETBACK if kind == "groove" else 0.0)
        assert high[1] == pytest.approx(rear) and low[1] == pytest.approx(rear - 8)


def test_the_rear_of_a_frame_of_boards_is_an_opening_and_gets_a_back_of_each_kind(session):
    box, names = _build(session)
    scene = scene_of(session.project())
    hit = pick.face_at(scene, BEHIND, box, "inside")
    opening = backs.opening_at(scene, hit)
    assert opening is not None and opening.axis == 1
    assert opening.plane.object in names.values() and opening.plane.side == "+y"         # the boards' rear edges
    assert {ref.object for ref in opening.inner.values()} == set(names.values())         # all four boards
    for kind in backs.TYPES:
        spec = replace(backs.propose_back(opening, kind), joints=Joints(DEFAULT_SET))
        solution = solve(scene, spec, "Back")
        assert solution.state == OK, (kind, solution.problems)
        _sits_on_the_carcass(solution, kind)
        assert backs.back_type(spec) == kind == backs.back_type(spec, scene)
        assert {anchor.face.object for span in (spec.a, spec.b) for anchor in (span.first, span.second)} \
            <= set(names.values())                                                       # bound to the carcass
    # A board on a board's large face is no back, even with no gaps (a partition standing on a side).
    left = FaceRef(names["Sol"], "bound_1_01", "+x")
    partition = BoundPart(Layout("face", Anchor(left)), Span(Anchor(FaceRef(box, "inside", "-z")),
                          Anchor(FaceRef(box, "inside", "+z"))),
                          Span(Anchor(FaceRef(box, "inside", "-y")), Anchor(FaceRef(box, "inside", "+y"))))
    assert backs.back_type(partition) == "surface" and backs.back_type(partition, scene) == ""
    # Not an opening: the volume's left face (nothing frames it), a board (the back of a cabinet has its back).
    assert backs.opening_at(scene, pick.face_at(scene, (0.0, 280.0, 360.0), box, "inside")) is None
    assert backs.opening_at(scene, pick.face_at(scene, (T, 280.0, 360.0), names["Sol"], "bound_1_01")) is None


def test_grooves_and_rabbets_are_cut_into_the_four_boards(session):
    from mobilya.services import bound_joints
    box, names = _build(session)
    project = session.project()
    scene = scene_of(project)
    opening = backs.opening_at(scene, pick.face_at(scene, BEHIND, box, "inside"))
    for kind, groove in (("groove", ""), ("rabbet", "back_rabbet")):
        spec = replace(backs.propose_back(opening, kind), joints=Joints(DEFAULT_SET))
        plan, key = bound_joints.preview(project, spec, None)
        made = {row.face for row in plan.face_list(key) if row.state == "made" and row.kind == "groove"}
        assert made == {"a1", "a2", "b1", "b2"}, [(r.face, r.state, r.reason) for r in plan.face_list(key)]
        cuts = [(owner, item.kind) for (owner, _), items in plan.items_of.items() for item in items
                if type(item).__name__ == "Groove"]
        assert sorted(owner for owner, _ in cuts) == sorted(names.values()) and {k for _, k in cuts} == {groove}


def test_a_back_changes_its_kind_from_the_boards_round_it(session):
    box, names = _build(session)
    scene = scene_of(session.project())
    opening = backs.opening_at(scene, pick.face_at(scene, BEHIND, box, "inside"))
    back = backs.propose_back(opening, "surface")
    solution = solve(scene, back, "Back")
    for kind in ("groove", "rabbet", "surface"):
        back = backs.retype(scene, back, solution, kind)
        solution = solve(scene, back, "Back")
        assert backs.back_type(back) == kind and solution.state == OK
        _sits_on_the_carcass(solution, kind)
    with pytest.raises(ValueError):
        backs.retype(scene, replace(back, layout=replace(back.layout, align="centre")), solution, "groove")


# ---------------------------------------------------------------------------------------------- the owner's scenario
@pytest.fixture
def panel(qt_app, tmp_path):
    from mobilya.ui.app import MobilyaApp
    from mobilya.ui.qt import QApplication
    w = MobilyaApp(Settings(output_dir=tmp_path / "out", data_dir=tmp_path / "data"), cad=ApiCad())
    w.hovered = []
    w.view_hooks["bound_hover"] = lambda document, marks: w.hovered.append(marks)
    for hook in ("bound_preview", "bound_select"):
        w.view_hooks[hook] = lambda *values: None
    w.panel.resize(420, 760)
    w.panel.show()
    w.new_project()
    yield w
    w.bound.clicks.disarm()
    w.lessons._stop()
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()
    QApplication.processEvents()


def _click(window, owner: str, role: str, point: tuple) -> None:
    window.bound.clicks.view_clicked([(owner, role)] if owner else [], (owner, "Face1", point))


def test_the_owners_carcass_gets_its_back_in_one_click_and_keeps_it_fitted(panel):
    window = panel
    bound = _bound(window)
    clicks, box_ui = bound.clicks, bound.clicks.box
    assert window._dispatch("face_box_create", {**window._context(), "args": {
        "size": {"width": WIDTH, "height": HEIGHT, "depth": DEPTH}, "placement": {"x": 0, "y": 0, "z": 0}}})
    box = window.project["face_boxes"][0]["name"]
    # The carcass as the owner makes it: a click on each face of the volume, the board chosen.
    for point, kind in (((0.0, 280.0, 360.0), "partition"), ((WIDTH, 280.0, 360.0), "partition"),
                        ((400.0, 280.0, 0.0), "shelf"), ((400.0, 280.0, HEIGHT), "shelf")):
        bound._enter_create_mode()
        _click(window, box, "inside", point)
        if clicks.kind != kind:
            clicks.set_kind(kind)
        clicks.create()
    boards = {m["name"] for m in window.project["bound"]}
    assert len(boards) == 4
    bound._enter_create_mode()
    clicks.reset()
    steps = len(window.cad.transactions)
    # The mouse over the volume's back: the back is offered, nothing is made yet.
    clicks.hovered(BEHIND, box, "inside")
    assert box_ui.hover_line.text().startswith(tr("Click: ＋ back ({kind}) — {size}", kind=tr("Screwed on the back"),
                                                   size="")[:12])
    assert len(window.hovered[-1].boards) == 1 and len(window.cad.transactions) == steps
    _click(window, box, "inside", BEHIND)                                         # one click: the back is made
    assert window.cad.transactions[steps:] == ["Create bound part"]
    back = bound.selected
    model = bound._selected_model()
    copy = model["copies"][0]
    assert copy["position_mm"] == pytest.approx([0.0, DEPTH, 0.0]) and copy["size_mm"] == pytest.approx(
        [WIDTH, 8.0, HEIGHT])
    spec = bound.spec()
    assert spec.panel.thickness == 8 and {a.face.object for s in (spec.a, spec.b) for a in (s.first, s.second)} \
        <= boards                                                                 # its edges on the carcass
    # Its type, as a cabinet's back: one Undo step each.
    assert not box_ui.back_type.isHidden() and box_ui.back_type.currentData() == "surface"
    assert box_ui.kind_row.isHidden()
    click(box_ui.back_type.buttons()[box_ui.back_type.findData("groove")])
    assert window.cad.transactions[steps:] == ["Create bound part", "Change bound part"]
    copy = bound._selected_model()["copies"][0]
    assert copy["size_mm"] == pytest.approx([WIDTH - 2 * T + 14, 8.0, HEIGHT - 2 * T + 14])
    assert copy["position_mm"][1] + 8 == pytest.approx(DEPTH - backs.SETBACK)
    # The carcass 200 mm wider: the back follows its boards.
    assert window._dispatch("face_box_update", {**window._context(), "args": {
        "name": box, "size": {"width": WIDTH + 200, "height": HEIGHT, "depth": DEPTH}}})
    copy = next(m for m in window.project["bound"] if m["name"] == back)["copies"][0]
    assert copy["size_mm"][0] == pytest.approx(WIDTH + 200 - 2 * T + 14)
