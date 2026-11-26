"""The canvas grown out of its junctions and a model brought onto it (pure Python, the in-memory FreeCAD, Qt).

The same few operations make every shape: ``grow`` an arm out of a side on the outside (L, T, C, U, steps), lengthen
or shorten it, branch a panel out of a line, take an arm away; the arm's boards stand in line with the boards round
the space it grew from and follow them. The handles come from the selection; the importer reads a cabinet by its parts
and parameters and other boards by guillotine cuts, saying what it does not carry over."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

from dataclasses import asdict

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.canvas import faces, junctions
from mobilya.domain.canvas.design import (
    VOID, Design, body_left, grow, layout, merge, move, rect, remove, set_plinth, set_top, split, split_equal,
)
from mobilya.domain.canvas.importer import Board, cabinet_source, from_boards
from mobilya.ui.qt import QPointF, Qt, QtTest
from tests.test_canvas_gui import _design, _open, qt_app, window  # noqa: F401 - the fixtures

OUTER = (("left", 18), ("right", 18), ("bottom", 18), ("top", 18), ("back", 8))


def _body(width=800, height=720, bays=None):
    design = Design(width, height, 560, outer=OUTER)
    return split_equal(design, "S1", "z", bays, "shared") if bays else design


def _arms(design):
    return [s.id for s in design.occupied() if not design.in_body(s.id)]


def _box(design, space):
    return [round(v, 3) for v in rect(layout(design), space)]


# ---------------------------------------------------------------------------------------------- the design
def test_l_t_c_u_and_steps_are_one_operation_and_the_arm_follows_its_shelf():
    body = split(_body(), "S1", "z", "from_low", 400, "shared")              # a shelf D1 at 400: S2 | S3
    l_shape = grow(body, "S3", "right", 500)                                  # L: the top bay out to the right
    arm = _arms(l_shape)[0]
    upright = l_shape.renamed[-1][1]
    assert l_shape.renamed == (("outer:right", upright),)                     # the side became an upright …
    assert l_shape.divider(upright).kind == "shared" and l_shape.width == 1300
    solved = layout(l_shape)
    assert solved.lines[upright].at.value == 791 and _box(l_shape, arm) == [791, 1300, 391, 720]
    assert [round(v.value) for v in solved.regions["S2"].clear[0]] == [18, 782]       # … where the side stood
    assert dict(l_shape.edges_of(arm)) == {"right": 18, "bottom": 18, "back": 8}      # its top: the body's top
    keys = set(faces.parts(l_shape, "C"))
    assert keys == {"outer:left", "outer:top", "outer:bottom", "outer:back", "D1", upright, f"{arm}:right",
                    f"{arm}:bottom", f"{arm}:back"}                            # one top over both, no own side
    moved = move(l_shape, "D1", 300)                                          # the shelf moves: the arm with it
    assert _box(moved, arm)[2] == 291
    steps = grow(l_shape, "S2", "right", 300)                                 # the bay below, shorter: a step
    lower = [a for a in _arms(steps) if a != arm][0]
    assert _box(steps, lower) == [791, 1100, 0, 391] and "top" not in dict(steps.edges_of(lower))
    full = grow(_body(), "S1", "right", 400)                                  # the whole side: one longer cabinet
    assert not any(s.function == VOID for s in full.spaces) and set(faces.parts(full, "C")) == {
        "outer:left", "outer:right", "outer:top", "outer:bottom", "outer:back", full.dividers[0].id}
    c_shape = _body(800, 900, 3)
    bays = [s.id for s in c_shape.leaves()]
    c_shape = grow(grow(c_shape, bays[2], "right", 500), bays[0], "right", 500)            # C: top and bottom out
    assert len(_arms(c_shape)) == 2 and sum(s.function == VOID for s in c_shape.leaves()) == 1
    assert len(faces.parts(c_shape, "C")) == len(faces.parts(_body(800, 900, 3), "C")) + 6  # the side an upright,
    #                                                                     each arm its far side, inner side and back
    u_shape = split_equal(_body(1200, 400), "S1", "x", 3, "shared")
    columns = [s.id for s in u_shape.leaves()]
    u_shape = grow(grow(u_shape, columns[0], "top", 800), columns[2], "top", 800)          # U: both ends up
    assert u_shape.height == 1200 and len(_arms(u_shape)) == 2
    assert {"left", "right"} <= set(dict(u_shape.edges_of(u_shape.root)))   # the sides run from the floor to the top
    t_shape = grow(grow(_body(400, 1200), "S1", "left", 400), "S1", "right", 400)          # T beam both ways
    assert t_shape.width == 1200 and body_left(t_shape) == pytest.approx(409)
    down = grow(c_shape, sorted(_arms(c_shape))[-1], "bottom", 100)          # the top arm down into the gap
    assert len(_arms(down)) == 3
    assert Design.from_json(c_shape.text()) == c_shape and c_shape.to_json()["version"] == 5
    assert Design().to_json()["version"] == 4 and "root" not in Design().to_json()            # old ones unchanged


def test_what_cannot_be_grown_or_removed_is_refused_and_what_was_not_supported_now_is():
    body = split(_body(), "S1", "z", "from_low", 400, "shared")
    l_shape = grow(body, "S3", "right", 500)
    with pytest.raises(ValueError):
        grow(body, "S2", "bottom", 200)                                      # never under the floor
    with pytest.raises(ValueError, match="S4"):
        grow(split(body, "S3", "x", "ratio", 0.5, "shared"), "S4", "right", 200)   # S4 sits inside
    open_top = split(Design(800, 720, 560, outer=OUTER[:3]), "S1", "z", "from_low", 400, "shared")
    sloped = grow(set_top(open_top, [[0, 500], [800, 720]]), "S3", "right", 300)    # a slope and an arm
    assert sloped.top[-1] == (1100, 720)
    with pytest.raises(ValueError):
        grow(set_top(open_top, [[0, 500], [800, 720]]), "S3", "top", 300)        # up over a slope: not yet
    raised = set_plinth(l_shape, 100)                                        # a plinth under an L
    assert faces.parts(raised, "C")["outer:bottom"]["layout"]["start"]["gap"] == 100
    with pytest.raises(ValueError, match="D1"):
        merge(l_shape, "D1")                                                 # the arm stands in line with it
    with pytest.raises(ValueError, match="S1"):
        remove(l_shape, "S1")                                                # the body itself
    three = split_equal(_body(900, 900), "S1", "x", 3, "shared")
    with pytest.raises(ValueError, match="S5"):
        remove(three, "S4")                                                  # the whole middle: two pieces
    notch = split(three, "S4", "z", "ratio", 0.5, "shared")
    holed = remove(notch, "S7")                                              # its upper half: a notch
    parts = faces.parts(holed, "C")
    assert "outer:top" not in parts and {"S2:top", "S5:top", "S6:back"} <= set(parts)    # the outline goes round it
    back = remove(l_shape, _arms(l_shape)[0])
    assert back.root == "S1" and back.width == 800 and back.dividers == body.dividers
    assert set(faces.parts(back, "C")) == set(faces.parts(body, "C"))        # the upright a side again


# ---------------------------------------------------------------------------------------------- the handles
def test_the_selection_offers_its_handles_and_a_drag_means_one_command():
    design = split(split(_body(), "S1", "x", "ratio", 0.5, "shared"), "S3", "z", "from_low", 400, "shared")
    solved = layout(design)
    assert junctions.handles(design, solved, ("", "")) == []                 # nothing selected: no handles
    shelf = {h.kind: h for h in junctions.handles(design, solved, ("divider", "D2"))}
    assert set(shelf) == {"end", "branch"} and shelf["end"].out == "right"
    asked = junctions.drag(design, shelf["end"], 1300, 500)
    assert [key for key, _ in asked.choices] == ["S4", "S5"]                  # above or below the shelf
    chosen = junctions.drag(design, shelf["end"], 1300, 500, choice="S5")
    assert chosen.command == ("canvas_grow", {"space": "S5", "side": "right", "size": 500.0}) and chosen.new
    l_shape = chosen.design
    arm = sorted(chosen.new)[0]
    handle = next(h for h in junctions.handles(l_shape, layout(l_shape), ("space", arm)) if h.side == "right")
    assert [k for k, _ in junctions.drag(l_shape, handle, 1500, 500).choices] == ["lengthen", "new"]
    assert junctions.drag(l_shape, handle, 1500, 500, choice="lengthen").command[0] == "canvas_resize"
    assert junctions.drag(l_shape, handle, 1500, 500, choice="new").command[0] == "canvas_grow"
    assert junctions.drag(l_shape, handle, 1100, 500, choice="lengthen").design.width == 1100     # shorter
    body_side = next(h for h in junctions.handles(design, solved, ("space", "S5")) if h.side == "right")
    assert junctions.drag(design, body_side, 700, 500).problem                 # the body is not shortened so
    assert junctions.drag(design, body_side, 1300, 500, typed=250).command[1]["size"] == 250
    branch = junctions.drag(design, shelf["branch"], 600, 200)               # out of the shelf, down into S4
    assert branch.command[0] == "canvas_split" and branch.command[1]["space"] == "S4"


# ---------------------------------------------------------------------------------------------- the importer
def test_a_cabinet_comes_in_by_its_parts_and_its_own_values():
    spec = Cabinet(width=1200, partition_count=1, door_count=1, drawer_count=2, drawer_height=150, shelf_count=1,
                   plinth_height=100, door_style="framed")
    boards, defaults, notes = cabinet_source(asdict(spec))
    result = from_boards(boards, None, defaults, notes)
    design = result.design
    assert (design.width, design.height, design.depth, design.plinth) == (1200, 720, 560, 100)
    functions = sorted((s.function, s.fronts, s.shelves) for s in design.leaves())
    assert functions == [("doors", 1, 1), ("doors", 1, 1), ("drawers", 2, 0), ("drawers", 2, 0)]
    assert design.divider("D1").rule == "equal"                              # the bays stay equal (its intent)
    assert any("framed" in text or "çerçeveli" in text for text in result.skipped)
    assert any("plinth" in text.lower() or "baza" in text.lower() for text in result.skipped)
    fixed = from_boards(*cabinet_source(asdict(Cabinet(width=1000, partition_count=1, bay_widths=(300,))))[:1],
                        {"bays_S1": "fixed"})
    assert fixed.design.divider("D1").rule == "width_low"


def test_boards_of_a_model_come_in_by_guillotine_cuts_and_say_what_they_leave():
    def board(name, x0, x1, y0, y1, z0, z1, exact=True):
        return Board(name, (x0, x1, y0, y1, z0, z1), "", exact)
    boards = [board("L", 0, 18, 0, 500, 0, 800), board("R", 982, 1000, 0, 500, 0, 800),
              board("B", 18, 982, 0, 500, 0, 18), board("T", 18, 982, 0, 500, 782, 800),
              board("U", 491, 509, 0, 500, 18, 782),                       # an upright in the middle
              board("s1", 18, 491, 0, 480, 263, 281), board("s2", 18, 491, 0, 480, 519, 537),   # even shelves
              board("door", 509, 1000, -18, 0, 0, 800),                     # a front over the right bay
              board("knob", 300, 330, -40, -18, 400, 430, exact=False),     # not a board
              board("loose", 600, 700, 0, 400, 300, 318)]                   # runs across nothing
    result = from_boards(boards)
    design = result.design
    assert (design.width, design.height) == (1000, 800) and dict(design.outer).keys() == {"left", "right", "bottom",
                                                                                            "top"}
    left, right = sorted(design.leaves(), key=lambda s: rect(layout(design), s.id)[0])
    assert (left.function, left.shelves) == ("shelves", 2) and (right.function, right.fronts) == ("doors", 1)
    assert any(q["key"] == "shelves_S2" for q in result.questions) or left.function == "shelves"
    assert sum("knob" in t for t in result.skipped) == 1 and sum("loose" in t for t in result.skipped) == 1
    fixed = from_boards(boards, {"shelves_S2": "fixed"})
    assert len(fixed.design.dividers) > len(design.dividers)                  # the answer changes the design
    with pytest.raises(ValueError):
        from_boards([board("knob", 0, 30, 0, 30, 0, 30, exact=False)])


# ---------------------------------------------------------------------------------------------- the page
def _pixel(view, x, z):
    scale, dx, dy = view._frame()
    return QPointF(dx + x * scale, dy + (view._top_edge() - z) * scale).toPoint()


def _canvas(window, width=800, height=720):
    canvas = _open(window)
    canvas.new_size["width"].setValue(width)
    canvas.new_size["height"].setValue(height)
    canvas.new_size["depth"].setValue(560)
    canvas.create_button.click()
    canvas.view.resize(600, 400)
    return canvas


def test_a_handle_dragged_on_the_page_grows_an_arm_in_one_step(window):
    canvas = _canvas(window)
    canvas._run("canvas_split", {"space": "S1", "axis": "z", "rule": "from_low", "value": 400, "kind": "shared"})
    view = canvas.view
    view.select("space", "S3")
    handle = next(h for h in view.handles() if h.side == "right")
    count = len(window.cad.transactions)
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _pixel(view, *handle.point))
    view.gesture_to(1000, 500)
    assert view.preview is not None and (view._gesture["outcome"].new)          # drawn green, not sent yet
    for key in (Qt.Key.Key_4, Qt.Key.Key_5, Qt.Key.Key_0):                     # typed: 450 mm exactly
        QtTest.QTest.keyClick(view, key)
    assert "450" in view._gesture["words"] and len(window.cad.transactions) == count
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _pixel(view, 1000, 500))
    assert len(window.cad.transactions) == count + 1
    design = _design(window)
    arm = _arms(design)[0]
    assert design.width == 1250 and _box(design, arm)[1] == 1250
    keys = {m.get("canvas_key") for m in window.project["bound"]}
    assert {f"{arm}:right", "outer:top", design.renamed[-1][1]} <= keys and "outer:right" not in keys
    # Esc during a drag: nothing sent.
    view.select("space", arm)
    handle = next(h for h in view.handles() if h.side == "right")
    count = len(window.cad.transactions)
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _pixel(view, *handle.point))
    view.gesture_to(1400, 500)
    QtTest.QTest.keyClick(view, Qt.Key.Key_Escape)
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _pixel(view, 1400, 500))
    assert len(window.cad.transactions) == count and _design(window).width == 1250
    # The shelf's end dragged out: only the bay below is still on the outside, so no question — a step below.
    view.select("divider", "D1")
    end = next(h for h in view.handles() if h.kind == "end" and h.out == "right")
    count = len(window.cad.transactions)
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _pixel(view, *end.point))
    view.gesture_to(1100, 300)
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _pixel(view, 1100, 300))
    design = _design(window)
    assert len(window.cad.transactions) == count + 1 and len(_arms(design)) == 2 and design.width == 1250
    for space in _arms(design):                            # both taken away: the body as it was
        canvas._run("canvas_remove", {"space": space})
    assert _design(window).width == 800 and _design(window).root == "S1"


def test_edit_in_canvas_makes_a_copy_after_a_preview(window):
    window.create_cabinet()
    cabinet = window.project["cabinets"][0]
    from mobilya.ui.canvas_import import ImportDialog
    dialog = ImportDialog(window, [cabinet["name"]])
    assert dialog.preview is not None and dialog.create_button.isEnabled()
    assert dialog.view.design is not None and dialog.report.toPlainText()
    count = len(window.cad.transactions)
    dialog.create()
    assert len(window.cad.transactions) == count + 1 and window.project["canvases"]
    assert window.project["cabinets"][0]["parameters"] == cabinet["parameters"]      # the source as it was
    canvas = window.project["canvases"][0]
    assert canvas["placement"]["x"] > cabinet.get("placement", {}).get("x", 0)      # beside it
    dialog.close()
    refused = ImportDialog(window, [canvas["name"]])
    assert refused.preview is None and not refused.create_button.isEnabled()
    refused.close()


def test_ctrl_on_a_selected_arm_slopes_it_or_cuts_its_corner_off(window):
    canvas = _canvas(window)
    canvas._run("canvas_split", {"space": "S1", "axis": "z", "rule": "from_low", "value": 400, "kind": "shared"})
    canvas._run("canvas_grow", {"space": "S3", "side": "right", "size": 500})
    view = canvas.view
    arm = _arms(_design(window))[0]
    view.select("space", arm)
    corners = view.corners()
    assert view.corner_owner() == arm and len(corners) == 2                  # its own top corners, not the box's
    right = corners[-1]
    count = len(window.cad.transactions)
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier,
                            _pixel(view, *right))
    view.gesture_to(right[0] - 150, right[1])                                # pulled in: the corner cut off
    assert view.preview is not None and "150" in view._gesture["words"]
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier,
                              _pixel(view, right[0] - 150, right[1]))
    design = _design(window)
    assert len(window.cad.transactions) == count + 1 and len(design.space(arm).top) == 3
    keys = {m.get("canvas_key") for m in window.project["bound"]}
    assert {f"{arm}:top", f"{arm}:top2"} <= keys                             # the top, and the side at 45°
    view.select("space", "S2")                                               # the bay under the arm: no top of
    assert view.corner_owner() == design.root                                # its own outside — the boundary's
