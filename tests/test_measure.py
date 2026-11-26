"""November 2026: quick measuring: the cabinet size beside it, the tape measure's snapping and reading."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import measure as M


def test_the_cabinet_size_takes_every_board_and_stands_where_the_cabinet_stands():
    cabinet = P["kitchen_base"].cabinet()
    width, depth, height = M.size(cabinet)
    assert width == pytest.approx(cabinet.width) and height == pytest.approx(cabinet.height)
    assert depth > cabinet.depth                                 # the door in front of the carcass counts
    lines = M.dimensions(cabinet, {"x": 1000, "y": 0, "z": 0, "rotation": 90})
    assert [line.axis for line in lines] == ["X", "Y", "Z"]
    run = lines[0]                                               # the width, turned 90°: it runs along Y
    assert run.start[0] == pytest.approx(run.end[0]) and abs(run.end[1] - run.start[1]) == pytest.approx(width)
    assert lines[2].end[2] - lines[2].start[2] == pytest.approx(height)
    assert str(int(width)) in lines[0].text.replace(".", "").replace(",", "")
    assert M.size_text(600, 560, 720).count("·") == 2


def test_the_reading_says_the_length_and_how_much_along_each_axis():
    assert M.distance((0, 0, 0), (300, 400, 0)) == pytest.approx(500)
    assert M.along((0, 0, 0), (0, 0, 720)) == "Z" and M.along((0, 0, 0), (300, 400, 0)) == ""
    assert M.along((0, 0, 0), (600, 0.01, 0)) == "X"
    assert M.along((0, 0, 720), (798.5, 0, 718.5)) == ""        # 1.5 mm lower: not along X, all three are given
    assert "Z 1" in M.reading((0, 0, 720), (798.5, 0, 718.5))
    reading = M.reading((0, 0, 0), (300, 400, 0))
    assert reading.startswith("500") and "X 300" in reading and "Y 400" in reading
    assert "(Z)" in M.label((0, 0, 0), (0, 0, 720))


def test_snapping_prefers_end_points_then_middles_then_edges():
    def screen(p):                                               # a top view, 1 px = 1 mm
        return p[0], p[1]
    ends, middles = [(0, 0, 0), (100, 0, 0)], [(50, 0, 0)]
    edge = [lambda p: (min(max(p[0], 0), 100), 0, 0)]
    assert M.snap((5, 6), (5, 6, 0), ends, middles, edge, screen) == ((0, 0, 0), "end")
    assert M.snap((52, 4), (52, 4, 0), ends, middles, edge, screen) == ((50, 0, 0), "middle")
    assert M.snap((30, 8), (30, 8, 0), ends, middles, edge, screen) == ((30, 0, 0), "edge")
    assert M.snap((30, 40), (30, 40, 0), ends, middles, edge, screen) == ((30, 40, 0), "face")
    assert M.snap((30, 40), (30, 40, 0), [], [], [], screen, "edge")[1] == "edge"


def test_the_commands_have_their_shortcuts_and_sit_in_the_view_menu():
    from mobilya.ui import commands
    by_name = {c.name: c for c in commands.COMMANDS}
    assert by_name["Mobilya_CabinetSize"].accel == "M, S" and by_name["Mobilya_Tape"].accel == "M, T"
    assert by_name["Mobilya_Tape"].checkable
    accels = [c.accel for c in commands.COMMANDS if c.accel and "," in c.accel]
    assert len(accels) == len(set(accels))                       # no shortcut twice
    view = dict(commands.MENUS)[("View",)]
    assert "Mobilya_CabinetSize" in view and "Mobilya_Tape" in view
    assert "Mobilya_Tape" in commands.TOOLBAR


def test_sizes_are_told_for_the_selected_cabinet_or_every_one():
    from types import SimpleNamespace
    from dataclasses import asdict
    from mobilya.ui import measure as UM
    params = asdict(Cabinet())
    models = [{"name": "A", "label": "Alt 1", "parameters": params, "placement": {}},
              {"name": "B", "label": "Alt 2", "parameters": params, "placement": {"x": 600}}]
    said = []
    app = SimpleNamespace(project={"cabinets": models}, document="", _selected_model=lambda: None,
                          _message=lambda text, ok: said.append(text))
    text = UM.show_sizes(app)
    assert "Alt 1" in text and "Alt 2" in text and said == [text]
    app._selected_model = lambda: models[1]
    assert "Alt 1" not in UM.show_sizes(app)
    UM.hide_sizes()
