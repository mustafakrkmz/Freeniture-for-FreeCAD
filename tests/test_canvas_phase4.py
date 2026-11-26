"""Furniture canvas, phase 4 (pure Python and the command layer on the in-memory CAD): a top contour of straight pieces
(boards cut to the slope by the bound parts' shaped boards), a canvas attached to the end of another (a second work
plane, one way), canvas templates (shipped and the workshop's own, made again at another size) and a free bookcase."""
from dataclasses import replace

import pytest

from mobilya import api
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import solve
from mobilya.domain.canvas import faces
from mobilya.domain.canvas.design import (
    Design, layout, resize, segment_at, set_edge, set_function, set_outer, set_top, split, split_equal, top_at,
)
from mobilya.services import canvas as service
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

ATTIC = Design(2400, 2200, 600, outer=(("left", 18), ("right", 18), ("bottom", 18)))


def _attic():
    design = set_top(ATTIC, ((0, 1000), (1600, 2200), (2400, 2200)))
    design = split(design, "S1", "x", "from_low", 1600, "shared")
    return split_equal(design, "S2", "x", 2, "shared")


def _solved(design):
    scene = scene_of({"canvases": [service.model("Canvas", "C", {}, "", design)], "bound": []})
    result = {}
    for key, part in service.wanted(design, "Canvas", "").items():
        solution = solve(scene, part, "", None, "", True)
        assert solution.ok, (key, solution.problems)
        result[key] = solution
    return result


# ------------------------------------------------------------------------------------------------ the top contour
def test_a_top_contour_is_checked_and_survives_the_text():
    design = set_top(ATTIC, ((0, 1000), (1600, 2200), (2400, 2200)))
    assert design.height == 2200 and top_at(design, 800) == 1600
    assert Design.from_json(design.text()) == design
    assert set_top(design, ()).top == ()                                 # flat again
    for points, word in ((((0, 1000), (2300, 2200)), "sağ yana"),          # does not reach the right side
                         (((0, 2190), (2400, 2200)), "eğimi"),             # flatter than 5°
                         (((0, 30), (2400, 2200)), "yüksekliktedir")):     # lower than a space can be
        with pytest.raises(ValueError, match=word):
            set_top(ATTIC, points)
    wider = resize(design, width=3000, height=2400)
    assert wider.top == ((0, 1000), (1600, 2400), (3000, 2400))           # the last point at the new width, the top up


def test_boards_under_a_slope_are_cut_to_it_and_shelves_stay_under_its_lowest_point():
    design = set_function(set_function(set_edge(_attic(), "S4", "back", 8), "S4", "shelves", 2), "S5", "shelves", 3)
    solved = _solved(design)
    left = solved["outer:left"].copies[0]
    assert left.shaped and round(left.high[2].value, 1) == 1013.5      # bevelled: 1000 + 18 × 0.75 inside
    upright = solved["D2"].copies[0]                                     # under the slope: a shaped board
    assert upright.shaped
    corner = solved["D1"].copies[0]                                      # over the corner: square at its lowest point
    assert not corner.shaped and round(corner.high[2].value, 2) == 2193.25     # 1000 + 1591 × 0.75
    assert segment_at(design, 1600, 18) == (0, True)
    back = solved["S4:back"].copies[0]
    assert back.shaped                                                   # a trapezoid
    shelves = solved["S4:shelves"].copies
    assert max(c.high[2].value for c in shelves) < 1018                   # under the lowest point of the slope
    right = solved["outer:right"].copies[0]
    assert not right.shaped and round(right.high[2].value) == 2200        # under the flat piece


def test_what_a_slope_cannot_take_is_refused():
    closed = set_top(set_outer(ATTIC, "top", 18), ((0, 1000), (2400, 2200)))    # BP6: the top panel along the slope
    assert faces.parts(closed, "C")["outer:top"]["layout"]["start"]["face"]["role"] == "top1"
    with pytest.raises(ValueError, match="iki parçasının altına"):
        set_outer(set_top(ATTIC, ((0, 1000), (1600, 2200), (2400, 2200))), "back", 8)
    with pytest.raises(ValueError, match="eğime kadar uzanıyor"):        # drawers are not cut to a slope …
        set_function(_attic(), "S4", "drawers")
    door = _solved(set_function(_attic(), "S4", "doors"))["S4:door1"].copies[0]
    assert door.shaped                                                   # … a door is (tests/test_canvas_joins.py)
    low = split(_attic(), "S4", "z", "from_low", 500, "shared")          # fronts under a level line: fine
    assert set_function(low, "S6", "drawers", fronts=2)
    with pytest.raises(ValueError, match="üst konturun altında"):
        split(_attic(), "S4", "z", "from_low", 990, "shared")             # the space above it would be too low


# ------------------------------------------------------------------------------------------------ commands
@pytest.fixture
def session(tmp_path):
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Tuval 4", "code": "T4"})
    return session


def _parts(session, canvas):
    return {m["canvas_key"]: m for m in session.project()["bound"] if m.get("canvas") == canvas}


def test_a_second_canvas_attached_to_the_end_of_another_follows_it_one_way(session):
    desk = session.execute("canvas_create", {"size": {"width": 1600, "height": 750, "depth": 700},
                                             "panels": ["left", "right", "top"], "label": "Masa"})["name"]
    ret = session.execute("canvas_create", {"size": {"width": 1200, "height": 750, "depth": 600},
                                            "panels": ["right", "top"], "label": "Dönüş",
                                            "attach": {"to": desk, "side": "right"}})["name"]
    described = session.execute("canvas_describe", {"name": ret})
    assert described["attached_to"] == f"{desk}:right"
    assert described["placement"] == {"x": 1600, "y": 700, "z": 0, "rotation": 270}
    session.execute("canvas_resize", {"name": desk, "size": {"width": 1800}})
    assert session.execute("canvas_describe", {"name": ret})["placement"]["x"] == 1800    # it follows the desk
    top = _parts(session, ret)["outer:top"]["copies"][0]
    assert top["size_mm"][0] == 1200 - 18
    session.execute("canvas_delete", {"name": desk})
    kept = session.execute("canvas_describe", {"name": ret})
    assert kept["attached_to"] == "" and kept["placement"]["x"] == 1800                     # its last place
    with pytest.raises(Exception, match="Canvas not found|bulunamadı"):
        session.execute("canvas_create", {"size": {"width": 1000, "height": 750, "depth": 600},
                                          "attach": {"to": "Nope", "side": "left"}})


def test_templates_shipped_own_and_made_again_at_another_size(session):
    listed = {t["key"]: t for t in session.execute("canvas_template_list", {})["templates"]}
    assert {"tv_unit", "wardrobe", "bookcase", "attic"} <= set(listed) and listed["attic"]["sloped"]
    made = session.execute("canvas_template_create", {"template": "tv_unit", "size": {"width": 2400},
                                                      "label": "TV"})["name"]
    design = Design.from_json(next(m for m in session.project()["canvases"] if m["name"] == made)["design"])
    widths = [round(r.clear[0][1].value - r.clear[0][0].value, 1)
              for s, r in layout(design).regions.items() if s in [x.id for x in design.leaves()]]
    assert len(set(widths)) == 1 and design.width == 2400                  # equal bays stay equal
    assert {k for k in _parts(session, made)} >= {"S2:door1", "S4:shelves", "S5:door1"}
    session.execute("canvas_function", {"name": made, "space": "S4", "function": "drawers", "fronts": 2})
    saved = session.execute("canvas_template_save", {"name": made, "template": "Çekmeceli TV"})
    assert saved == {"template": "cekmeceli_tv", "name": "Çekmeceli TV", "result": "added"}
    assert session.run("canvas_template_save", {"name": made, "template": "Çekmeceli TV"})["result"]["result"] == \
        "unchanged"
    session.execute("canvas_function", {"name": made, "space": "S4", "function": "open"})
    assert session.run("canvas_template_save", {"name": made, "template": "Çekmeceli TV"})["code"] == "exists"
    again = session.execute("canvas_template_create", {"template": "cekmeceli_tv", "size": {"width": 2000}})["name"]
    assert "S4:drawer2" in _parts(session, again)
    with pytest.raises(Exception, match="dışında|en az"):
        session.execute("canvas_template_create", {"template": "wardrobe", "size": {"width": 600}})
    assert session.run("canvas_template_delete", {"template": "tv_unit"})["ok"] is False
    session.execute("canvas_template_delete", {"template": "cekmeceli_tv"})
    assert "cekmeceli_tv" not in {t["key"] for t in session.execute("canvas_template_list", {})["templates"]}
    (session.settings.data_dir / "canvas_templates.json").write_text("{bozuk", encoding="utf-8")
    assert session.run("canvas_template_list", {})["ok"] is False          # reported, never replaced


def test_scenario_e_a_free_bookcase_with_shared_shelves_and_open_bays(session):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 2000, "height": 2100, "depth": 330},
                                 "panels": ["left", "right", "bottom", "top", "back"], "label": "Kitaplık"})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "ratio", "value": 0.38, "kind": "shared"})
    run("canvas_split", {"name": name, "space": "S3", "axis": "x", "rule": "width_high", "value": 420,
                         "kind": "shared"})
    run("canvas_split", {"name": name, "space": "S2", "axis": "z", "rule": "from_low", "value": 900,
                         "kind": "shared"})                               # a level shelf across the left bay
    run("canvas_split_equal", {"name": name, "space": "S4", "axis": "z", "count": 4, "kind": "shared"})
    run("canvas_function", {"name": name, "space": "S6", "function": "doors", "fronts": 2, "shelves": 1})
    run("canvas_function", {"name": name, "space": "S7", "function": "shelves", "shelves": 3})
    run("canvas_function", {"name": name, "space": "S5", "function": "shelves", "shelves": 6})
    run("canvas_space", {"name": name, "space": "S5", "depth": 250})      # a shallower tower
    parts = _parts(session, name)
    assert all(m["state"] == "ok" for m in parts.values())
    levels = [k for k in parts if k.startswith("D") and Design.from_json(
        next(m for m in session.project()["canvases"])["design"]).divider(k).axis == "z"]
    assert len(levels) == 4                                               # every level line one shared shelf
    assert len([k for k in parts if k == "D1"]) == 1
    open_bays = [s["id"] for s in run("canvas_describe", {"name": name})["spaces"]
                 if not s["split_by"] and s["function"] == "open"]
    assert len(open_bays) == 4                                            # the middle column left open
    assert parts["S5:shelves"]["copies"][0]["size_mm"][1] == 250
