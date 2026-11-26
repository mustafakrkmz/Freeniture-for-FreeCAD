"""Furniture canvas, phase 1 (pure Python and the command layer on the in-memory CAD): the design graph — split,
merge, move, persistent identities, refusals — its faces and the bound parts it asks for (one per shared panel), the
plan that keeps the user's own settings of a part, and the commands."""
from dataclasses import replace

import pytest

from mobilya import api
from mobilya.domain.canvas import faces
from mobilya.domain.canvas.design import Design, layout, merge, move, set_divider, set_function, set_outer, split
from mobilya.services import canvas as service
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

FRAME = Design(1200, 720, 560, outer=(("left", 18), ("right", 18), ("bottom", 18), ("top", 18)))


def _clear(design, space):
    region = layout(design).regions[space]
    return [(round(lo.value, 1), round(hi.value, 1)) for lo, hi in region.clear]


# ------------------------------------------------------------------------------------------------ the design
def test_split_gives_new_identities_and_merge_retires_them():
    one = split(FRAME, "S1", "x", "from_low", 600, "shared")
    assert [s.id for s in one.spaces] == ["S1", "S2", "S3"] and one.divider("D1").low == "S2"
    assert _clear(one, "S2")[0] == (18, 591) and _clear(one, "S3")[0] == (609, 1182)
    two = split(one, "S3", "z", "ratio", 0.5)                    # a reference line: no panel, no thickness
    assert _clear(two, "S4")[2] == (18, 360) and _clear(two, "S5")[2] == (360, 702)
    with pytest.raises(ValueError, match="S3 içindeki"):
        merge(two, "D1")                                         # the spaces inside first
    back = merge(merge(two, "D2"), "D1")
    assert [s.id for s in back.spaces] == ["S1"] and not back.dividers
    again = split(back, "S1", "z")
    assert again.divider("D3").low == "S6"                       # identities are never given again
    assert again.history[-1] == "split S1 by D3: S6 | S7" and "retired" in back.history[-1]


def test_relations_are_solved_one_way_and_refused_when_a_space_would_be_too_small():
    design = split(FRAME, "S1", "x", "from_high", 400, "shared")
    assert layout(design).lines["D1"].at.value == 800
    expression = layout(design, "CanvasParameters").lines["D1"].at.expression()
    assert "CanvasParameters.Width" in expression and "CanvasParameters.D1" in expression
    assert _clear(design, "S3")[0] == (809, 1182)
    with pytest.raises(ValueError, match="en az 50 mm"):
        move(design, "D1", 1170)
    with pytest.raises(ValueError, match="dışında"):
        move(design, "D1", 1300)
    with pytest.raises(ValueError, match="zaten bölünmüş"):
        split(design, "S1", "z")
    ratio = split(FRAME, "S1", "x")
    assert layout(replace(ratio, width=2000)).lines["D1"].at.value == 1000      # a share keeps its share


def test_the_design_survives_its_text_and_a_newer_one_is_refused():
    design = set_function(split(FRAME, "S1", "x", "from_low", 600, "shared"), "S3", "shelves", 2)
    assert Design.from_json(design.text()) == design
    data = design.to_json()
    data["version"] = 99
    with pytest.raises(ValueError, match="daha yeni"):
        Design.from_json(data)


# ------------------------------------------------------------------------------------------------ faces and parts
def test_one_bound_part_per_shared_panel_and_none_for_a_line():
    design = set_function(split(FRAME, "S1", "x", "from_low", 600, "shared"), "S3", "shelves", 2)
    wanted = faces.parts(design, "Canvas")
    assert set(wanted) == {"outer:left", "outer:right", "outer:bottom", "outer:top", "D1", "S3:shelves"}
    assert wanted["D1"]["layout"] == {"mode": "face", "start": {"face": {"object": "Canvas", "role": "d1",
                                                                          "side": "+x"}, "gap": 0.0},
                                      "align": "centre"}
    line = set_divider(design, "D1", "reference")
    assert "D1" not in faces.parts(line, "Canvas")
    existing = service.wanted(design, "Canvas")
    steps = service.plan(line, "Canvas", "", existing)
    assert ("delete", "D1", None) in steps


def test_the_plan_keeps_the_users_own_settings_of_a_canvas_board():
    design = split(FRAME, "S1", "x", "from_low", 600, "shared")
    existing = service.wanted(design, "Canvas")
    mine = replace(existing["D1"], label="Orta dikme", bands=("a1",), grain="none")
    existing["D1"] = mine
    assert service.plan(move(design, "D1", 700), "Canvas", "", existing) == []   # the line moves, not the spec
    steps = service.plan(set_divider(design, "D1", "shared", 25), "Canvas", "", existing)
    changed = next(part for action, key, part in steps if key == "D1")
    assert changed.thickness == 25                                # the canvas's: its thickness
    assert changed.label == "Orta dikme" and changed.bands == ("a1",) and changed.grain == "none"   # the user's


# ------------------------------------------------------------------------------------------------ the commands
@pytest.fixture
def session(tmp_path):
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Tuval", "code": "T"})
    return session


def _boards(session):
    return {m["canvas_key"]: m for m in session.project()["bound"] if m.get("canvas")}


def test_the_commands_build_split_shelve_move_and_merge_in_one_step_each(session):
    cad = session.cad
    made = session.execute("canvas_create", {"size": {"width": 1200, "height": 720, "depth": 560},
                                             "panels": ["left", "right", "bottom", "top"], "label": "TV ünitesi"})
    name = made["name"]
    assert set(_boards(session)) == {"outer:left", "outer:right", "outer:bottom", "outer:top"}
    preview = session.run("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "from_low",
                                           "value": 600, "kind": "shared"}, dry_run=True)
    assert preview["ok"] and [s["id"] for s in preview["result"]["spaces"]] == ["S1", "S2", "S3"]
    assert "D1" not in _boards(session)                          # the dry run changed nothing
    count = len(cad.transactions)
    session.execute("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "from_low", "value": 600,
                                     "kind": "shared"})
    session.execute("canvas_function", {"name": name, "space": "S3", "function": "shelves", "shelves": 2})
    boards = _boards(session)
    assert boards["D1"]["copies"][0]["position_mm"][0] == 591 and len(boards["S3:shelves"]["copies"]) == 2
    session.execute("canvas_move", {"name": name, "divider": "D1", "value": 700})
    assert _boards(session)["D1"]["copies"][0]["position_mm"][0] == 691
    assert cad.transactions[count:] == ["Change canvas"] * 3
    described = session.execute("canvas_describe", {"name": name})
    assert described["dividers"][0]["at_mm"] == 700 and described["parts"]["D1"]["state"] == "ok"
    with pytest.raises(Exception, match="en az 50 mm"):
        session.execute("canvas_move", {"name": name, "divider": "D1", "value": 1170})
    assert cad.transactions[count:] == ["Change canvas"] * 3     # refused: no step
    session.execute("canvas_merge", {"name": name, "divider": "D1"})
    assert set(_boards(session)) == {"outer:left", "outer:right", "outer:bottom", "outer:top"}


def test_a_part_of_the_users_on_a_retired_space_becomes_an_orphan_never_rebound(session):
    name = session.execute("canvas_create", {"size": {"width": 1200, "height": 720, "depth": 560}})["name"]
    session.execute("canvas_split", {"name": name, "space": "S1", "axis": "x"})
    face = lambda role, side: {"face": {"object": name, "role": role, "side": side}, "gap": 0}  # noqa: E731
    own = session.execute("bound_create", {"spec": {"layout": {"mode": "face", "start": face("s3", "-z")},
                                                    "a": {"first": face("s3", "-x"), "second": face("s3", "+x")},
                                                    "b": {"first": face("s3", "-y"), "second": face("s3", "+y")}},
                                           "label": "Benim rafım"})["name"]
    shelf = next(m for m in session.project()["bound"] if m["name"] == own)
    assert shelf["state"] == "ok" and shelf["copies"][0]["position_mm"][0] == 600
    session.execute("canvas_merge", {"name": name, "divider": "D1"})
    shelf = next(m for m in session.project()["bound"] if m["name"] == own)
    assert shelf["state"] == "orphan" and shelf["copies"][0]["position_mm"][0] == 600     # kept where it was


# ------------------------------------------------------------------------------------------------ phase 2
def test_equal_spaces_stay_equal_with_panels_taken_off_and_when_the_canvas_grows():
    from mobilya.domain.canvas.design import resize, split_equal
    design = split_equal(FRAME, "S1", "x", 3, "shared")
    widths = lambda d: [round(hi - lo, 3) for lo, hi in (_clear(d, s)[0] for s in ("S2", "S4", "S5"))]  # noqa: E731
    assert widths(design) == [376.0] * 3                          # (1200 - 2 × 18 - 2 × 18) / 3
    assert widths(resize(design, width=1500)) == [476.0] * 3
    assert [d.rule for d in design.dividers] == ["equal", "equal"] and design.divider("D1").value == 3


def test_keep_a_width_counts_the_spaces_own_panel_and_a_minimum_clearance_refuses():
    from mobilya.domain.canvas.design import set_edge, set_space
    design = split(Design(1200, 720, 560), "S1", "z", "width_low", 400)
    design = set_edge(design, "S2", "top", 18)
    assert _clear(design, "S2")[2] == (0, 400)                    # 400 clear under its own top
    design = set_space(design, "S3", min_height=300)
    with pytest.raises(ValueError, match="en az 300 mm"):
        move(design, "D1", 450)                                   # S3 would be 720 - 468 = 252 high
    shallow = set_space(split(FRAME, "S1", "x", kind="shared"), "S3", depth=300)
    assert _clear(shallow, "S3")[1] == (0, 300) and _clear(shallow, "S2")[1] == (0, 560)
    with pytest.raises(ValueError, match="derin olamaz"):
        set_space(shallow, "S2", depth=600)


def test_own_panels_on_a_reference_line_but_never_on_a_shared_one():
    from mobilya.domain.canvas.design import set_edge
    line = split(FRAME, "S1", "x", "from_low", 600)
    both = set_edge(set_edge(line, "S2", "right", 18), "S3", "left", 18)
    wanted = faces.parts(both, "Canvas")
    assert {"S2:right", "S3:left"} <= set(wanted) and "D1" not in wanted     # two own panels, no shared one
    assert _clear(both, "S2")[0] == (18, 582) and _clear(both, "S3")[0] == (618, 1182)
    with pytest.raises(ValueError, match="ortak panel D1"):
        set_edge(split(FRAME, "S1", "x", kind="shared"), "S2", "right", 18)
