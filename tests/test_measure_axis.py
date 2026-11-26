"""November 2026: the tape measure's axis lock: the second point held on the line through the first one along X, Y or
Z (arrow keys, Page Up/Down, X/Y/Z; the same axis again releases it; Shift held: the nearest axis)."""
from types import SimpleNamespace

import pytest

from mobilya.i18n import tr
from mobilya.services import measure as M
from mobilya.ui import measure as UM


def test_a_point_is_held_on_the_axis_through_the_first_point():
    a, b = (100.0, 200.0, 300.0), (700.0, 250.0, 280.0)
    assert M.locked(a, b, "X") == (700.0, 200.0, 300.0)
    assert M.locked(a, b, "Y") == (100.0, 250.0, 300.0)
    assert M.locked(a, b, "Z") == (100.0, 200.0, 280.0)
    assert M.locked(a, b, "") == b                                # no lock: the point as it is
    assert M.distance(a, M.locked(a, b, "X")) == pytest.approx(600.0)
    assert M.distance(a, M.locked(a, b, "Z")) == pytest.approx(20.0)


def test_the_nearest_axis_and_the_guide_line():
    assert M.dominant((0, 0, 0), (30, -400, 10)) == "Y"
    assert M.dominant((0, 0, 0), (5, 5, 0)) == "X"                # a tie: X first
    assert M.dominant((1, 1, 1), (1, 1, 1)) == ""
    start, end = M.axis_guide((0, 50, 0), (600, 50, 0), "X", reach=100)
    assert start == (-100, 50, 0) and end == (700, 50, 0)
    start, end = M.axis_guide((0, 0, 720), (0, 0, 0), "Z", reach=100)
    assert start == (0, 0, -100) and end == (0, 0, 820)


def test_a_locked_reading_says_the_axis_even_for_nothing():
    assert M.reading((0, 0, 0), (600, 0, 0), "X") == M.reading((0, 0, 0), (600, 0, 0))   # unchanged when along X
    zero = M.reading((5, 5, 5), (5, 5, 5), "Z")
    assert tr("along {axis}", axis="Z") in zero                   # not "X 0 · Y 0 · Z 0"
    assert tr("{axis} locked", axis="Y") in M.label((0, 0, 0), (0, 400, 0), "Y")
    assert M.label((0, 0, 0), (0, 0, 720)).endswith("(Z)")       # without the lock as before


def _tape(monkeypatch):
    said, status = [], []
    monkeypatch.setattr(UM, "_status", status.append)
    tool = UM.Tape.__new__(UM.Tape)
    tool._state(SimpleNamespace(_message=lambda text, ok: said.append(text)), "Doc", None)
    tool._draw_live = lambda: None                               # no Coin here
    tool._keep = lambda a, b, axis="": None
    return tool, said, status


def test_the_keys_lock_and_release_the_axis(monkeypatch):
    tool, _, status = _tape(monkeypatch)
    assert tool.key("RIGHT_ARROW", True) and tool.lock == "X"
    assert status[-1] == tr("Axis lock: {axis} — press the same key again to release it.", axis="X")
    assert tool.key("RIGHT_ARROW", True) and tool.lock == "X"    # held down, repeating: still locked
    assert tool.key("RIGHT_ARROW", False)
    assert tool.key("LEFT_ARROW", True) and tool.lock == ""      # the same axis again: released
    assert status[-1] == tr("Axis lock released: the tape measures in any direction.")
    tool.key("LEFT_ARROW", False)
    for name, axis in (("UP_ARROW", "Y"), ("DOWN_ARROW", "Y"), ("PAGE_UP", "Z"), ("PAGE_DOWN", "Z"), ("X", "X"),
                       ("Y", "Y"), ("Z", "Z")):
        tool.lock = ""
        assert tool.key(name, True) and tool.lock == axis
        tool.key(name, False)
    tool.key("Y", True)
    assert tool.lock == "Y"                                       # from Z to Y: another axis locks at once
    assert not tool.key("A", True) and tool.lock == "Y"           # any other key is the view's


def test_a_locked_tape_measures_only_along_its_axis(monkeypatch):
    tool, said, _ = _tape(monkeypatch)
    picks = iter([((0.0, 0.0, 720.0), "end"), ((598.0, 12.0, 700.0), "face")])
    tool.pick = lambda position: next(picks)
    tool.key("Z", True)
    assert tool.click((10, 10)) == ""
    message = tool.click((20, 20))
    assert tool.done[-1] == ((0.0, 0.0, 720.0), (0.0, 0.0, 700.0))
    assert message == tr("Distance: {reading}", reading=M.reading((0, 0, 720), (0, 0, 700), "Z")) == said[-1]
    assert "20" in message and tr("along {axis}", axis="Z") in message
    assert tool.lock == "Z"                                       # the lock stays for the next distance


def test_shift_held_keeps_to_the_nearest_axis_and_an_unlocked_tape_is_as_before(monkeypatch):
    tool, _, _ = _tape(monkeypatch)
    picks = iter([((0.0, 0.0, 0.0), "end"), ((600.0, 30.0, 5.0), "face"),
                  ((0.0, 0.0, 0.0), "end"), ((600.0, 30.0, 5.0), "face")])
    tool.pick = lambda position: next(picks)
    assert not tool.key("LEFT_SHIFT", True)                       # Shift stays the view's too
    tool.click((0, 0))
    tool.click((1, 1))
    assert tool.done[-1][1] == (600.0, 0.0, 0.0)
    tool.key("LEFT_SHIFT", False)
    tool.click((0, 0))
    tool.click((1, 1))
    assert tool.done[-1][1] == (600.0, 30.0, 5.0)                 # no lock, no Shift: the point as picked


def test_the_coin_key_names_are_found():
    coin = SimpleNamespace(SoKeyboardEvent=SimpleNamespace(RIGHT_ARROW=1, PAGE_UP=2, X=3, LEFT_SHIFT=4, ESCAPE=5))
    assert UM._key_name(coin, 1) == "RIGHT_ARROW" and UM._key_name(coin, 2) == "PAGE_UP"
    assert UM._key_name(coin, 3) == "X" and UM._key_name(coin, 4) == "LEFT_SHIFT"
    assert UM._key_name(coin, 5) == ""
