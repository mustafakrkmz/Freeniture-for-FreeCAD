"""Real FreeCAD, furniture canvas phase 4: a cabinet under a sloped ceiling (scenario D: boards cut to the slope by
the bound parts' shaped boards), an L-shaped desk of two canvases (scenario B: the second attached to the end of the
first, its placement an expression of that one's), and a free bookcase started from a template, changed and kept as
the workshop's own template (scenario E)."""
import csv
import json

import pytest

from mobilya import api
from mobilya.settings import Settings
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration


@pytest.fixture
def session(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Tuval 4", "code": "T4"})
    return session


def _parts(session, canvas):
    session.changed()
    found = {m["canvas_key"]: m for m in session.project()["bound"] if m.get("canvas") == canvas}
    for key, model in found.items():
        assert model["state"] == "ok", (key, model.get("problems"))
    return found


def _placement(session, name):
    return json.loads(freecad_run(
        f"import json\nobj = FreeCAD.getDocument({session.document!r}).getObject({name!r})\n"
        f"p = obj.Placement\nprint(json.dumps([round(p.Base.x, 3), round(p.Base.y, 3), round(p.Base.z, 3), "
        f"round(p.Rotation.getYawPitchRoll()[0], 3)]))"))


def test_scenario_d_a_cabinet_under_a_sloped_ceiling(session, tmp_path):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 2400, "height": 2200, "depth": 600}, "label": "Çatı dolabı",
                                 "panels": ["left", "right", "bottom"],
                                 "top": [[0, 1000], [1600, 2200], [2400, 2200]]})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "from_low", "value": 1600,
                         "kind": "shared"})                                   # at the corner of the slope
    run("canvas_split_equal", {"name": name, "space": "S2", "axis": "x", "count": 2, "kind": "shared"})
    run("canvas_edge", {"name": name, "space": "S4", "side": "back", "thickness": 8})
    run("canvas_function", {"name": name, "space": "S4", "function": "shelves", "shelves": 1})
    run("canvas_function", {"name": name, "space": "S5", "function": "shelves", "shelves": 3})
    run("canvas_split", {"name": name, "space": "S3", "axis": "z", "rule": "from_low", "value": 720,
                         "kind": "shared"})
    run("canvas_function", {"name": name, "space": "S6", "function": "drawers", "fronts": 3})
    parts = _parts(session, name)
    left, upright, back = parts["outer:left"], parts["D2"], parts["S4:back"]
    assert left["copies"][0].get("outline") and upright["copies"][0].get("outline")      # cut to the slope
    assert back["copies"][0].get("outline")                                             # a trapezoid
    corner = parts["D1"]["copies"][0]
    assert abs(corner["position_mm"][2] + corner["size_mm"][2] - 2193.25) < 0.05        # square under both pieces
    shelf = max(c["position_mm"][2] + c["size_mm"][2] for c in parts["S4:shelves"]["copies"])
    assert shelf < 1013.5                                                               # under the slope's low end
    assert len([k for k in parts if k.startswith("S6:drawer") and "_" not in k]) == 3
    # The cut list names the shaped boards with their cut.
    run("export_cutlist_csv", {"path": str(tmp_path / "cut.csv")})
    text = (tmp_path / "cut.csv").read_text(encoding="utf-8-sig")
    assert "yamuk" in text or "açılı" in text
    # The slope changed: one step; Undo brings the boards back.
    before = {k: m["copies"] for k, m in parts.items()}
    run("canvas_top", {"name": name, "top": [[0, 1200], [1600, 2200], [2400, 2200]]})
    assert abs(_parts(session, name)["outer:left"]["copies"][0]["size_mm"][2] - 1211.25) < 0.05   # 1200 + 18 × 0.625
    sloped = {k: m["copies"] for k, m in _parts(session, name).items()}
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.undo()\nd.recompute()")
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == before
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.redo()\nd.recompute()")
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == sloped        # Redo: the new slope again
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.undo()\nd.recompute()")
    path = tmp_path / "attic.FCStd"
    run("project_save", {"path": str(path)})
    reopened = session.cad.reopen_document(session.document, path)
    run("project_select", {"document": reopened})
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == before


def test_scenario_b_an_l_shaped_desk_of_two_canvases(session):
    run = session.execute
    desk = run("canvas_create", {"size": {"width": 1600, "height": 750, "depth": 700}, "label": "Masa",
                                 "panels": ["left", "right", "top"]})["name"]
    run("canvas_split", {"name": desk, "space": "S1", "axis": "x", "rule": "width_high", "value": 420,
                         "kind": "shared"})                                   # a drawer pedestal under the top
    run("canvas_function", {"name": desk, "space": "S3", "function": "drawers", "fronts": 3})
    ret = run("canvas_create", {"size": {"width": 1200, "height": 750, "depth": 600}, "label": "Dönüş",
                                "panels": ["right", "top"], "attach": {"to": desk, "side": "right"}})["name"]
    run("canvas_split", {"name": ret, "space": "S1", "axis": "z", "rule": "from_low", "value": 250,
                         "kind": "shared"})                                   # a shelf under the return top
    assert _placement(session, ret) == [1600.0, 700.0, 0.0, -90.0]
    desk_parts, ret_parts = _parts(session, desk), _parts(session, ret)
    assert len(desk_parts["S3:drawer1"]["copies"]) == 1 and "D1" in ret_parts
    # Typed in the property editor: the desk is wider, the return stands at its new end (FreeCAD's expressions).
    params = freecad_run(f"print(FreeCAD.getDocument({session.document!r}).getObject({desk!r}).Parameters.Name)")
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.getObject({params.strip()!r}).Width = 1800\n"
                f"d.recompute()")
    assert _placement(session, ret)[0] == 1800.0
    assert _parts(session, ret)["outer:top"]["state"] == "ok"
    # The desk goes: the return keeps its last place, nothing points at a deleted object.
    run("canvas_delete", {"name": desk})
    assert _placement(session, ret)[0] == 1800.0
    described = run("canvas_describe", {"name": ret})
    assert described["attached_to"] == ""
    broken = freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.recompute()\n"
                         f"print(len([o.Name for o in d.Objects if 'Invalid' in o.State or 'Error' in o.State]))")
    assert broken.strip() == "0"


def test_scenario_e_a_free_bookcase_from_a_template_changed_and_kept(session, tmp_path):
    run = session.execute
    name = run("canvas_template_create", {"template": "bookcase", "size": {"width": 1800}, "label": "Kitaplık"})["name"]
    run("canvas_split", {"name": name, "space": "S3", "axis": "z", "rule": "ratio", "value": 0.4, "kind": "shared"})
    run("canvas_function", {"name": name, "space": "S7", "function": "open"})            # one bay left open
    run("canvas_function", {"name": name, "space": "S6", "function": "shelves", "shelves": 2})
    parts = _parts(session, name)
    assert "S4:door1" in parts and "S4:door2" in parts and "S6:shelves" in parts and "S7:shelves" not in parts
    saved = run("canvas_template_save", {"name": name, "template": "Benim kitaplığım"})
    assert saved["result"] == "added" and (tmp_path / "data" / "canvas_templates.json").is_file()
    again = run("canvas_template_create", {"template": saved["template"], "size": {"width": 2200}})["name"]
    copy = _parts(session, again)
    assert set(copy) == set(parts)                                          # the same parts, by the same keys
    assert copy["D1"]["copies"][0]["position_mm"][0] != parts["D1"]["copies"][0]["position_mm"][0]   # a share moved
    run("export_cutlist_csv", {"path": str(tmp_path / "cut.csv")})
    rows = list(csv.reader((tmp_path / "cut.csv").read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert len(rows) > 10
