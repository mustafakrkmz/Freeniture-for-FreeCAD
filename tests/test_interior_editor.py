"""November 2026, interior layout stage 3: the shelves-and-uprights window and its work
(services/interior_editor.py): split, merge, sizes, the fixed-shelf question, the gaps renumbered."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import interior_editor as E

BOX = dict(width=900, height=720, depth=560, plinth_height=0, shelf_count=2)


def _names(cabinet):
    return [s.name for s in E.spaces(cabinet)]


def test_an_upright_asks_for_its_shelves_to_be_fixed_and_they_stay_fixed():
    cabinet = Cabinet(**BOX)
    asked = E.split(cabinet, ["B1G2"], "x")
    assert asked.cabinet is None and "Shelf 1" in asked.question or "Raf 1" in asked.question
    done = E.split(cabinet, ["B1G2"], "x", confirm=True).cabinet
    assert done.splits == ("B1G2 x = =",) and done.fixed_shelves == ("shelf_01", "shelf_02")
    assert _names(done) == ["B1G1", "B1G2.1", "B1G2.2", "B1G3"]
    gone = E.merge(done, ["B1G2.1", "B1G2.2"]).cabinet          # the upright merged away: nothing inside, no question
    assert gone.splits == () and gone.fixed_shelves == ("shelf_01", "shelf_02")
    on_bottom = E.split(Cabinet(**dict(BOX, shelf_count=0)), ["B1G1"], "x")
    assert on_bottom.cabinet is not None and not on_bottom.question   # the bottom and the top: no question


def test_a_shelf_put_into_a_gap_keeps_the_other_gaps_and_renames_what_is_above():
    cabinet = E.split(Cabinet(**BOX), ["B1G2"], "x", confirm=True).cabinet
    cabinet = E.split(cabinet, ["B1G2.1"], "z", 3).cabinet
    before = {s.name: s.box for s in E.spaces(cabinet)}
    after = E.split(cabinet, ["B1G1"], "z", 2).cabinet
    assert after.shelf_layouts == ("=/2 = =",)
    assert after.splits == ("B1G3 x = =", "B1G3.1 z = = =")       # gap 2 became gap 3
    assert after.fixed_shelves == ("shelf_02", "shelf_03")        # so did the shelves it stands between
    boxes = {s.name: s.box for s in E.spaces(after)}
    assert boxes["B1G3.2"] == pytest.approx(before["B1G2.2"]) and boxes["B1G4"] == pytest.approx(before["B1G3"])
    assert boxes["B1G1"][3] == pytest.approx(boxes["B1G2"][2] - 18)


def test_merging_keeps_the_sizes_and_asks_when_boards_go():
    cabinet = E.split(Cabinet(**BOX), ["B1G2"], "x", confirm=True).cabinet
    cabinet = E.split(cabinet, ["B1G2.1"], "z", 3).cabinet
    top = {s.name: s.box for s in E.spaces(cabinet)}["B1G2.1.3"]
    merged = E.merge(cabinet, ["B1G2.1.1", "B1G2.1.2"]).cabinet
    assert merged.splits[1].startswith("B1G2.1 z ") and len(_names(merged)) == len(_names(cabinet)) - 1
    assert {s.name: s.box for s in E.spaces(merged)}["B1G2.1.2"] == pytest.approx(top)
    asked = E.merge(merged, ["B1G2.1.1", "B1G2.2"])
    assert asked.cabinet is None and asked.question
    whole = E.merge(merged, ["B1G2.1.1", "B1G2.2"], confirm=True).cabinet
    assert whole.splits == ()
    shelves = E.merge(Cabinet(**BOX), ["B1G1", "B1G2"]).cabinet          # a shelf of the bay taken out
    assert len(_names(shelves)) == 2 and shelves.bay_shelf_count(0) == 1
    assert E.merge(Cabinet(**BOX), ["B1G1", "B1G3"]).message            # not side by side
    two = Cabinet(**dict(BOX, width=1200, partition_count=1))
    assert E.merge(two, ["B1G1", "B2G1"]).message                         # a full-height partition is the form's


def test_the_sizes_keep_the_number_of_spaces():
    cabinet = E.split(Cabinet(**dict(BOX, shelf_count=0)), ["B1G1"], "x", 3).cabinet
    sized = E.set_sizes(cabinet, "B1G1", "300 = =").cabinet
    assert [round(s.width) for s in E.spaces(sized)] == [300, 264, 264]
    assert E.set_sizes(cabinet, "B1G1", "300 =").message
    assert E.sizes_text(sized, E.parent_of(sized, "B1G1.2")) == "300 = ="
    assert E.parent_of(sized, "B1G1") == "B1" and E.set_sizes(Cabinet(**BOX), "B1", "300 = =").cabinet is not None


def test_a_door_and_a_drawer_follow_their_gap():
    cabinet = Cabinet(**dict(BOX, shelf_count=2, gap_drawers=(1003,)))
    after = E.split(cabinet, ["B1G1"], "z", 2).cabinet
    assert after.gap_drawers == (1004,)


def test_the_window_splits_asks_undoes_and_hands_back(qt_app):
    from mobilya.ui.interior_window import InteriorWindow
    questions = []
    window = InteriorWindow(Cabinet(**BOX), ask=lambda text: questions.append(text) or True)
    window.map.select(["B1G2"])
    assert "B1G2" in window.map.selected and window.uprights_button.isEnabled()
    window.split("x")
    assert questions and window.result().splits == ("B1G2 x = =",)
    window.map.select(["B1G2.1", "B1G2.2"])
    window.merge()
    assert window.result().splits == ()
    window.undo()
    assert window.result().splits == ("B1G2 x = =",)
    window.redo()
    assert window.result().splits == () and window.result().fixed_shelves == ("shelf_01", "shelf_02")
    no = InteriorWindow(Cabinet(**BOX), ask=lambda text: False)
    no.map.select(["B1G2"])
    no.split("x")
    assert no.result().splits == () and no.index == 0                    # said no: nothing changed


def test_the_form_opens_it_and_keeps_its_splits(qt_app, monkeypatch):
    from mobilya.ui import interior_window
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam"])
    form.set_spec(Cabinet(**BOX))
    assert form.row_visible("interior_editor")
    edited = E.split(Cabinet(**BOX), ["B1G2"], "x", confirm=True).cabinet

    class Fake:
        def __init__(self, *_args, **_kwargs):
            pass

        def exec(self):
            return True

        def result(self):
            return edited

    monkeypatch.setattr(interior_window, "InteriorWindow", Fake)
    form.open_interior()
    spec = form.spec()
    assert spec.splits == ("B1G2 x = =",) and spec.fixed_shelves == ("shelf_01", "shelf_02")


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])
