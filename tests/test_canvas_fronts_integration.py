"""Real FreeCAD, furniture canvas phase 3: doors and drawers on the spaces of a wardrobe and a TV unit — boards bound to
the canvas, the hinges, runners and handles drilled by the cabinets' rules into the boards they hang on, a divider
typed in the property editor moving the fronts, Undo, save and reopen, and the outputs (holes, CNC, cut list)."""
import csv
from collections import Counter

import pytest

from mobilya import api
from mobilya.i18n import tr
from mobilya.settings import Settings
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration


@pytest.fixture
def session(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Tuval kapak", "code": "TK"})
    return session


def _parts(session):
    session.changed()
    found = {m["canvas_key"]: m for m in session.project()["bound"] if m.get("canvas")}
    for key, model in found.items():
        assert model["state"] == "ok", (key, model.get("problems"))
    return found


def _x(model):
    copy = model["copies"][0]
    return round(copy["position_mm"][0], 1), round(copy["position_mm"][0] + copy["size_mm"][0], 1)


def _holes(model, purpose):
    return [h for holes in (model.get("joints") or {}).get("holes", {}).values() for h in holes
            if h["purpose"] == purpose]


def test_scenario_c_a_wardrobe_with_doors_drawers_and_the_existing_hardware_rules(session, tmp_path):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 2400, "height": 2200, "depth": 600}, "label": "Gardırop",
                                 "panels": ["left", "right", "bottom", "top", "back"]})["name"]
    run("canvas_outer", {"name": name, "side": "back", "thickness": 8})
    run("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "width_low", "value": 1000,
                         "kind": "shared"})                                     # the hanging bay, 1000 clear
    run("canvas_split_equal", {"name": name, "space": "S3", "axis": "x", "count": 2, "kind": "shared"})
    run("canvas_split", {"name": name, "space": "S2", "axis": "z", "rule": "width_high", "value": 400,
                         "kind": "shared"})                                     # a top shelf space over the rail
    run("canvas_split", {"name": name, "space": "S4", "axis": "z", "rule": "from_low", "value": 700,
                         "kind": "shared"})
    run("canvas_function", {"name": name, "space": "S6", "function": "doors"})                     # hanging bay
    run("canvas_function", {"name": name, "space": "S7", "function": "doors", "hinge": "bottom"})   # a flap
    run("canvas_function", {"name": name, "space": "S8", "function": "drawers", "fronts": 3})
    run("canvas_function", {"name": name, "space": "S9", "function": "doors", "shelves": 3})
    run("canvas_function", {"name": name, "space": "S5", "function": "doors", "shelves": 5, "hinge": "right"})
    parts = _parts(session)
    doors = sorted(k for k in parts if ":door" in k)
    assert doors == ["S5:door1", "S6:door1", "S7:door1", "S9:door1"]
    assert len([k for k in parts if k.startswith("S8:drawer") and "_" not in k.split(":")[1]]) == 3
    # The hanging bay's door: over the left side (full overlay), up to the middle of D1; 4 hinges for its height.
    left, right = _x(parts["S6:door1"])
    d1 = _x(parts["D1"])
    assert left == 1.5 and abs(right - ((d1[0] + d1[1]) / 2 - 1.5)) < 0.05
    assert len(_holes(parts["S6:door1"], "hinge_cup")) == 4
    assert len(_holes(parts["outer:left"], "hinge_plate")) == 8
    # The door of S9 hangs on D1's right face (half crank), the drawers below it run on D1 and D2.
    assert {h["face"] for h in _holes(parts["D1"], "hinge_plate")} == {"X+"}
    assert len(_holes(parts["D1"], "slide_carcass")) == 9 and len(_holes(parts["D2"], "slide_carcass")) == 9
    flap = _holes(parts["D3"], "hinge_plate")                 # the flap's plates under the level panel D3
    assert flap and {h["face"] for h in flap} == {"Z+"}
    items = Counter()
    for model in parts.values():
        for item in (model.get("joints") or {}).get("items", ()):
            items[item["key"]] += item["quantity"]
    assert items["hinge_35_half_overlay"] >= 2 and items["hinge_35_full_overlay"] >= 4 and items["slide_550"] == 3
    # Typed in FreeCAD's property editor: the panel, the door before it and the drawer fronts follow.
    params = freecad_run(f"print(FreeCAD.getDocument({session.document!r}).getObject({name!r}).Parameters.Name)")
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.getObject({params.strip()!r}).D1 = 1100\n"
                f"d.recompute()")
    moved = _parts(session)
    assert _x(moved["D1"])[0] == d1[0] + 100 and _x(moved["S6:door1"])[1] == right + 100
    assert _x(moved["S8:drawer1"])[0] == _x(parts["S8:drawer1"])[0] + 100
    # The outputs: the hole list, the CNC programs and the cut list carry the fronts.
    out = tmp_path / "out"
    run("export_hole_csv", {"path": str(out / "holes.csv")})
    text = (out / "holes.csv").read_text(encoding="utf-8-sig")
    assert tr("Hinge cup") in text and tr("Hinge plate") in text and tr("Slide (carcass)") in text
    cnc = run("export_cnc", {"folder": str(out / "cnc"), "formats": ["dxf", "gcode"]})
    assert not [w for w in cnc.get("warnings", ()) if "not written" in w or "failed" in w]
    run("export_cutlist_csv", {"path": str(out / "cut.csv")})
    rows = list(csv.reader((out / "cut.csv").read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    joined = " ".join(" ".join(r) for r in rows)
    assert "S6 kapak 1" in joined and "S8 çekmece 3" in joined


def test_scenario_a_a_tv_unit_with_doors_one_undo_step_save_and_reopen(session, tmp_path):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 2400, "height": 600, "depth": 450}, "label": "TV ünitesi",
                                 "panels": ["left", "right", "bottom", "top"]})["name"]
    run("canvas_split_equal", {"name": name, "space": "S1", "axis": "x", "count": 4, "kind": "shared"})
    spaces = [s["id"] for s in run("canvas_describe", {"name": name})["spaces"] if not s["split_by"]]
    run("canvas_function", {"name": name, "space": spaces[0], "function": "doors", "fronts": 1, "hinge": "left"})
    run("canvas_function", {"name": name, "space": spaces[1], "function": "shelves", "shelves": 1})   # open
    run("canvas_function", {"name": name, "space": spaces[2], "function": "drawers", "fronts": 2})
    run("canvas_function", {"name": name, "space": spaces[3], "function": "doors", "hinge": "top"})  # a flap up
    before = _parts(session)
    assert f"{spaces[3]}:door1" in before and len(_holes(before["outer:top"], "hinge_plate")) == 4
    run("canvas_fronts", {"name": name, "fit": "inset", "gap": 2, "handle": "knob"})
    assert freecad_undo(session)[0] == tr("Change canvas")              # one step for every front
    inset = _parts(session)
    door = inset[f"{spaces[0]}:door1"]["copies"][0]
    assert door["position_mm"][1] == 0 and len(_holes(inset[f"{spaces[0]}:door1"], "handle")) == 1
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.undo()\nd.recompute()")
    back = _parts(session)
    assert back[f"{spaces[0]}:door1"]["copies"][0]["position_mm"][1] == -18
    path = tmp_path / "tv.FCStd"
    run("project_save", {"path": str(path)})
    reopened = session.cad.reopen_document(session.document, path)
    run("project_select", {"document": reopened})
    again = _parts(session)
    assert {k: m["copies"] for k, m in again.items()} == {k: m["copies"] for k, m in back.items()}
    assert len(_holes(again["outer:top"], "hinge_plate")) == 4


def freecad_undo(session) -> list:
    import json
    return json.loads(freecad_run(f"import json\nprint(json.dumps(list(FreeCAD.getDocument({session.document!r})"
                                  f".UndoNames)))"))
