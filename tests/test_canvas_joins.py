"""Level boards aligned and joined through an upright (pure Python, the in-memory FreeCAD, Qt).

A shelf of the body and the bottom of an arm beside it, nearly level: aligned board to board (their middles in one
plane, the arm's line following the shelf's), then joined into one board running through the upright between them —
the upright cut there into a piece under the board and the piece above it. No space changes size; separated again the
two boards come back, still in line."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.canvas import faces
from mobilya.domain.canvas.design import (
    Design, align, grow, join, joined_key, layout, merge, move, partners, rect, separate, split, split_equal,
)
from mobilya.ui.qt import Qt, QtTest
from tests.test_canvas_arms import _canvas, _pixel
from tests.test_canvas_gui import _design, _open, qt_app, window  # noqa: F401 - the fixtures

OUTER = (("left", 18), ("right", 18), ("bottom", 18), ("top", 18))


def _scene():
    """The body with a shelf D4 (S8 | S9) under D1, an arm S4 out of the top bay whose bottom (on D3) was dragged
    near the shelf by itself: 11 mm lower, as on the user's drawing."""
    design = Design(1000, 720, 500, outer=OUTER)
    design = split(design, "S1", "z", "from_low", 360, "shared")
    design = grow(design, "S3", "right", 500)
    design = split(design, "S2", "z", "from_low", 180, "shared")
    return move(design, "D3", 160, "from_low")


def _clear(design, space):
    return [round(v.value, 3) for pair in layout(design).regions[space].clear for v in pair]


def test_two_boards_are_aligned_board_to_board_and_joined_through_the_upright():
    design = _scene()
    assert partners(design, "D4") == [("S4:bottom", "right", -11.0)]
    aligned = align(design, "S4:bottom", "D4")                      # middle on middle, not line on line
    assert aligned.divider("D3").rule == "align" and aligned.divider("D3").ref == "D4"
    assert rect(layout(aligned), "S4")[2] + 9 == layout(aligned).lines["D4"].at.value
    joined = join(design, "D4", "S4:bottom")
    assert joined.joins == (("D4", "S4:bottom"),) and joined.to_json()["version"] == 6
    assert Design.from_json(joined.text()) == joined
    for space in ("S3", "S8", "S9"):                                # nothing inside changes
        assert _clear(joined, space) == _clear(design, space)
    parts = faces.parts(joined, "C")
    assert "S4:bottom" not in parts and {"D4", "D2", "D2:D4"} <= set(parts)
    assert parts["D4"]["a"] == {"first": {"face": {"object": "C", "role": "s2", "side": "-x"}, "gap": 0.0},
                                "second": {"face": {"object": "C", "role": "s4", "side": "+x"}, "gap": 0.0}}
    assert parts["D2:D4"]["a"]["second"] == {"face": {"object": "C", "role": "d4", "side": "-z"}, "gap": 9.0}
    assert parts["D2"]["a"]["first"] == {"face": {"object": "C", "role": "d4", "side": "+z"}, "gap": 9.0}
    assert joined_key(joined, "S4:bottom") == "D4"
    moved = move(joined, "D4", 220)                                 # the shelf moves: the arm's bottom with it
    assert rect(layout(moved), "S4")[2] == 211
    apart = separate(joined, "S4:bottom")                           # two boards again, still in line
    assert apart.joins == () and {"S4:bottom", "D2", "D4"} <= set(faces.parts(apart, "C"))
    assert "D2:D4" not in faces.parts(apart, "C") and apart.divider("D3").ref == "D4"
    with pytest.raises(ValueError):                                 # a joined board stays until separated
        merge(joined, "D4")


def test_a_shelf_runs_through_two_uprights_and_what_cannot_be_joined_is_refused():
    design = split_equal(Design(1200, 720, 500, outer=OUTER), "S1", "x", 3, "shared")
    bays = sorted((s.id for s in design.leaves()), key=lambda s: rect(layout(design), s)[0])
    for bay, height in zip(bays, (300, 330, 290)):
        design = split(design, bay, "z", "from_low", height, "shared")
    shelves = sorted((d for d in design.dividers if d.axis == "z"), key=lambda d: layout(design).lines[d.id].at.value)
    left, middle, right = sorted((d.id for d in shelves), key=lambda d: rect(layout(design), design.divider(d).low)[0])
    run = join(join(design, left, middle), middle, right)           # one shelf over the three bays
    parts = faces.parts(run, "C")
    assert middle not in parts and right not in parts and left in parts
    cut = [key for key in parts if key.endswith(f":{left}")]
    assert len(cut) == 2                                            # both uprights cut under it
    assert {layout(run).lines[d].at.value for d in (left, middle, right)} == {300.0}
    with pytest.raises(ValueError, match=right):                     # a bay between them: no one upright
        join(design, left, right)
    with pytest.raises(ValueError):                                 # an upright is not joined this way
        join(design, "D1", left)
    reference = split(Design(800, 720, 500, outer=OUTER), "S1", "z", "from_low", 300)
    with pytest.raises(ValueError, match="D1"):
        join(reference, "D1", "outer:top")


# ---------------------------------------------------------------------------------------------- the page
def _arm_canvas(window):
    canvas = _canvas(window, 1000, 720)
    canvas._run("canvas_split", {"space": "S1", "axis": "z", "rule": "from_low", "value": 360, "kind": "shared"})
    canvas._run("canvas_grow", {"space": "S3", "side": "right", "size": 500})
    canvas._run("canvas_split", {"space": "S2", "axis": "z", "rule": "from_low", "value": 180, "kind": "shared"})
    design = _design(window)
    shelf = design.dividers[-1].id
    arm = next(s.id for s in design.occupied() if not design.in_body(s.id))
    line = next(d.id for d in design.dividers if d.space != "S1" and d.axis == "z" and arm in (d.low, d.high))
    canvas._run("canvas_move", {"divider": line, "value": 160, "rule": "from_low"})
    return canvas, shelf, arm


def test_ctrl_shift_drags_the_arms_bottom_onto_the_shelf_and_joins_them(window, monkeypatch):
    canvas, shelf, arm = _arm_canvas(window)
    view = canvas.view
    asked = []
    monkeypatch.setattr(canvas, "choose", lambda title, text, options: asked.append(options) or "join")
    x0, x1, z0, _ = rect(layout(_design(window)), arm)
    grab = ((x0 + x1) / 2, z0 + 9)                                   # on the arm's bottom board
    centre = layout(_design(window)).lines[shelf].at.value
    count = len(window.cad.transactions)
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier |
                            Qt.KeyboardModifier.ShiftModifier, _pixel(view, *grab))
    line = next(d.id for d in _design(window).dividers if d.space != "S1" and d.axis == "z" and arm == d.high)
    assert view._gesture["kind"] == "line" and view._gesture["item"] == line      # the board moves with its line
    view.gesture_to(grab[0], centre + 2)                             # near the shelf's middle: it snaps
    assert view._gesture["boards"] == (f"{arm}:bottom", shelf)
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier |
                              Qt.KeyboardModifier.ShiftModifier, _pixel(view, grab[0], centre + 2))
    assert asked and len(window.cad.transactions) == count + 1
    design = _design(window)
    assert design.joins == ((shelf, f"{arm}:bottom"),)
    keys = {m.get("canvas_key") for m in window.project["bound"]}
    upright = design.renamed[-1][1]
    assert {shelf, upright, f"{upright}:{shelf}"} <= keys and f"{arm}:bottom" not in keys
    view.select("panel", f"{arm}:bottom")                            # its page: joined, and separated again
    assert canvas.panel_relations.isVisibleTo(canvas.page) and canvas.panel_joins["separate"].isVisibleTo(canvas.page)
    assert canvas.part_name(f"{arm}:bottom") == canvas.part_name(shelf)
    canvas.panel_joins["separate"].click()
    assert _design(window).joins == () and f"{arm}:bottom" in {m.get("canvas_key") for m in window.project["bound"]}


def test_the_shelfs_page_offers_the_board_across_the_upright(window):
    canvas, shelf, arm = _arm_canvas(window)
    canvas.view.select("divider", shelf)
    combo = canvas.divider_joins["partner"]
    assert combo.currentData() == f"{arm}:bottom" and canvas.divider_joins["join"].isEnabled()
    count = len(window.cad.transactions)
    canvas.divider_joins["join"].click()
    design = _design(window)
    assert len(window.cad.transactions) == count + 1 and design.joins == ((shelf, f"{arm}:bottom"),)
    assert layout(design).lines[shelf].at.value == 180                # the shelf stays, the arm's bottom came to it


def test_an_upright_runs_through_a_shelf_and_a_separated_board_keeps_its_settings():
    design = split(Design(1200, 720, 500, outer=OUTER), "S1", "z", "from_low", 360, "shared")     # D1: S2 | S3
    design = split(design, "S2", "x", "from_low", 600, "shared")                                  # D2 below
    design = split(design, "S3", "x", "from_low", 610, "shared")                                  # D3 above, 10 off
    assert partners(design, "D2") == [("D3", "above", 10.0)]
    joined = join(design, "D2", "D3")
    assert layout(joined).lines["D3"].at.value == layout(joined).lines["D2"].at.value
    parts = faces.parts(joined, "C")
    assert "D3" not in parts and parts["D2"]["a"]["second"]["face"]["role"] == "s3"     # from the floor to the top
    assert parts["D1:D2"]["a"]["second"] == {"face": {"object": "C", "role": "d2", "side": "-x"}, "gap": 9.0}
    assert parts["D1"]["a"]["first"] == {"face": {"object": "C", "role": "d2", "side": "+x"}, "gap": 9.0}
    with pytest.raises(ValueError):                                 # a level board with an upright: never
        join(design, "D1", "D2")
    # The parts: the cut piece takes the shelf's settings, the separated upright the run's.
    from dataclasses import replace
    from mobilya.domain.bound.spec import BoundPart
    from mobilya.services import canvas as service
    oak = BoundPart.from_json({**faces.parts(design, "C")["D1"], "role": "bound_1"}).panel
    oak = replace(oak, key="oak_19", name="Meşe")
    existing = {key: replace(part, panel=oak, grain="a") for key, part in service.wanted(design, "C", "").items()}
    steps = {key: part for action, key, part in service.plan(joined, "C", "", existing) if action == "create"}
    assert set(steps) == {"D1:D2"} and steps["D1:D2"].panel == oak and steps["D1:D2"].grain == "a"
    apart = separate(joined, "D3")
    assert apart.origins == (("D3", "D2"),)
    made = {key: part for key, part in service.wanted(joined, "C", "").items()}
    made["D2"] = replace(made["D2"], panel=oak)
    steps = {key: part for action, key, part in service.plan(apart, "C", "", made) if action == "create"}
    assert steps["D3"].panel == oak                                 # back with the run's board, not a new default


def test_a_door_under_a_slope_is_cut_to_it_and_hangs_on_its_taller_side():
    from mobilya.domain.canvas.design import set_function
    from mobilya.domain.canvas.fronts import cells
    from tests.test_canvas_phase4 import _solved
    roof = Design(1200, 900, 500, outer=OUTER, top=((0, 600), (1200, 900)))
    door = set_function(roof, "S1", "doors", fronts=1)
    cell = next(c for c in cells(door, layout(door)) if c.kind == "door")
    assert cell.hinge == "right" and cell.top == "top1"                              # the taller side
    assert [round(v, 1) for v in cell.edge] == [1.5, 598.8, 1198.5, 898.1]          # 1.5 mm under the slope
    solved = _solved(door)["S1:door1"].copies[0]
    assert solved.shaped and round(solved.high[2].value) == 898
    two = set_function(Design(1200, 900, 500, outer=OUTER, top=((0, 600), (600, 900), (1200, 600))), "S1", "doors",
                       fronts=2)                                                     # a ridge: one piece over each
    assert [c.top for c in cells(two, layout(two)) if c.kind == "door"] == ["top1", "top2"]
    with pytest.raises(ValueError, match="S1"):                                      # one door under the ridge
        set_function(two, "S1", "doors", fronts=1)
    with pytest.raises(ValueError, match="S1"):                                      # a flap at its sloped top
        set_function(roof, "S1", "doors", fronts=1, hinge="top")


def test_a_door_hinged_on_the_short_side_of_a_slope_keeps_its_hinges_on_it(tmp_path):
    from mobilya import api
    from mobilya.domain.drilling import hinge_positions
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Çatı", "code": "CT"})
    name = session.execute("canvas_create", {"size": {"width": 1200, "height": 900, "depth": 500},
                                             "panels": ["left", "right", "bottom", "top"],
                                             "top": [[0, 600], [1200, 900]]})["name"]
    session.execute("canvas_function", {"name": name, "space": "S1", "function": "doors", "fronts": 1,
                                        "hinge": "left"})
    session.changed()
    door = next(m for m in session.project()["bound"] if m.get("canvas_key") == "S1:door1")
    holes = [h for found in door["joints"]["holes"].values() for h in found]
    cups = sorted(round(h["origin"][2], 1) for h in holes if h["purpose"] == "hinge_cup")
    assert cups == hinge_positions(597.3) == [100.0, 497.3]          # the short left edge: 598.8 less the gap
    handle = sorted(round(h["origin"][2], 1) for h in holes if h["purpose"] == "handle")
    assert handle == [379.3, 507.3]                                  # the middle of the tall right edge


def test_a_canvas_is_duplicated_beside_it_with_its_boards_settings(tmp_path):
    from dataclasses import replace
    from mobilya import api
    from mobilya.settings import Settings
    from tests.api_fakes import ApiCad
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Kopya", "code": "KP"})
    name = session.execute("canvas_create", {"size": {"width": 1000, "height": 720, "depth": 500},
                                             "panels": ["left", "right", "bottom", "top"], "label": "TV"})["name"]
    session.execute("canvas_split", {"name": name, "space": "S1", "axis": "x", "kind": "shared"})
    store = session.cad._doc(session.document)["bound"]
    shelf = next(e for e in store.values() if e.get("canvas") == name and e["canvas_key"] == "D1")
    shelf["spec"] = replace(shelf["spec"], grain="b")                  # the user's own setting on a board
    copy = session.execute("canvas_duplicate", {"name": name})["name"]
    session.changed()
    canvases = {m["name"]: m for m in session.project()["canvases"]}
    assert canvases[copy]["design"] == canvases[name]["design"]
    assert canvases[copy]["label"] in ("TV (copy)", "TV (kopya)")
    assert canvases[copy]["placement"]["x"] == 1100                      # beside it, 100 mm apart
    copied = next(e for e in store.values() if e.get("canvas") == copy and e["canvas_key"] == "D1")
    assert copied["spec"].grain == "b" and copied["number"] != shelf["number"]
