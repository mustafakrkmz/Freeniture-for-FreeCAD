"""Furniture canvas, phase 3 (pure Python and the command layer on the in-memory CAD): doors and drawers on a space —
where they stand (overlay, inset, half over a shared panel), what they hang on, the refusals, the holes the cabinets'
rules drill (hinge cups and plates, runners, box and front screws, handles) and the outputs that carry them."""
from collections import Counter
from dataclasses import replace

import pytest

from mobilya import api
from mobilya.domain.canvas import faces, fronts
from mobilya.domain.canvas.design import Design, layout, merge, set_edge, set_fronts, set_function, split
from mobilya.domain.drilling import HINGE_EDGE, hinge_positions
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

FRAME = Design(1200, 720, 560, outer=(("left", 18), ("right", 18), ("bottom", 18), ("top", 18), ("back", 8)))


def _two(design=FRAME, kind="shared"):
    return split(design, "S1", "x", "from_low", 600, kind)


def _cells(design):
    return {c.key: c for c in fronts.cells(design, layout(design))}


def _box(cell):
    return [(round(lo.value, 1), round(hi.value, 1)) for lo, hi in cell.box]


# ------------------------------------------------------------------------------------------------ where they stand
def test_overlay_fronts_cover_the_outer_panels_and_half_a_shared_panel():
    design = set_function(set_function(_two(), "S2", "doors", shelves=1), "S3", "drawers", fronts=3)
    cells = _cells(design)
    door = cells["S2:door1"]
    assert _box(door) == [(1.5, 598.5), (-18, 0), (1.5, 718.5)]       # over the left side, up to D1's middle
    assert door.hinge == "left" and door.board == "outer:left" and door.arm == "full"
    drawers = [cells[f"S3:drawer{n}"] for n in (1, 2, 3)]
    assert [_box(d)[0] for d in drawers] == [(601.5, 1198.5)] * 3
    heights = [d.size(2) for d in drawers]
    assert max(heights) - min(heights) < 1e-6 and abs(sum(heights) + 2 * 3 - 717) < 1e-6
    box = cells["S3:drawer1_box"]                                       # runners: 12.5 mm each side, 500 mm long
    assert _box(box)[0] == (621.5, 1169.5) and _box(box)[1] == (0, 500)
    assert _box(box)[2] == (28, 208.5)                                  # 10 mm over the bottom, 30 under the front
    expression = fronts.cells(design, layout(design, "P"))[0].box[0][1].expression()
    assert "P.D1" in expression                                         # the door follows a typed divider


def test_two_doors_share_the_width_and_inset_fronts_sit_inside_with_the_shelves_behind():
    design = set_function(FRAME, "S1", "doors", fronts=2, shelves=2)
    one, two = _cells(design)["S1:door1"], _cells(design)["S1:door2"]
    assert (one.hinge, two.hinge) == ("left", "right") and two.board == "outer:right"
    assert _box(one)[0][1] + 3 == _box(two)[0][0] and abs(one.size(0) - two.size(0)) < 1e-6
    inset = set_fronts(design, fit="inset")
    one = _cells(inset)["S1:door1"]
    assert _box(one) == [(21, 598.5), (0, 18), (21, 699)] and one.arm == "inset"
    shelves = faces.parts(inset, "Canvas")["S1:shelves"]
    assert shelves["b"]["first"]["gap"] == 18                           # behind the inset doors


def test_a_door_hinged_on_a_shared_panel_takes_a_half_crank_and_flaps_hang_on_level_boards():
    design = set_function(_two(), "S3", "doors", hinge="left")
    door = _cells(design)["S3:door1"]
    assert door.board == "D1" and door.arm == "half"
    flap = split(FRAME, "S1", "z", "from_low", 400, "shared")
    flap = set_function(flap, "S3", "doors", hinge="bottom")            # a flap above the level panel D1
    assert _cells(flap)["S3:door1"].board == "D1"
    top = set_function(flap, "S2", "doors", hinge="top")
    assert _cells(top)["S2:door1"].board == "D1"


def test_fronts_that_cannot_be_made_are_refused_with_the_reason():
    reference = _two(kind="reference")
    with pytest.raises(ValueError, match="takılacağı levha yok"):
        set_function(reference, "S3", "doors", hinge="left")            # a reference line: nothing to hang on
    assert _cells(set_function(reference, "S3", "doors"))["S3:door1"].hinge == "right"   # auto: the side with a board
    with pytest.raises(ValueError, match="levha yok"):
        set_function(reference, "S2", "drawers")                        # no board on its right for the runner
    own = set_edge(reference, "S2", "right", 18)                        # its own panel on the line: now it runs
    assert _cells(set_function(own, "S2", "drawers"))["S2:drawer1_box"]
    with pytest.raises(ValueError, match="çekmece rayı"):
        set_function(replace(FRAME, depth=200), "S1", "drawers")
    with pytest.raises(ValueError, match="çekmece kutusu"):
        set_function(replace(FRAME, height=500), "S1", "drawers", fronts=5)
    with pytest.raises(ValueError, match="dış kenarlarından"):
        set_function(FRAME, "S1", "doors", fronts=2, hinge="left")
    with pytest.raises(ValueError, match="1–2 kapak"):
        set_function(FRAME, "S1", "doors", fronts=3)


def test_the_fronts_survive_the_text_and_older_designs_open():
    design = set_fronts(set_function(_two(), "S2", "drawers", fronts=4), fit="inset", handle="knob", gap=2)
    assert Design.from_json(design.text()) == design
    older = design.to_json()
    older.pop("fronts")
    older["version"] = 2
    older["spaces"] = [{k: v for k, v in s.items() if k not in ("fronts", "hinge")} | (
        {"function": "open"} if s["function"] == "drawers" else {}) for s in older["spaces"]]
    assert Design.from_json(older).fronts == fronts.Design().fronts      # the defaults
    merged = merge(set_function(_two(), "S2", "doors"), "D1")
    assert not [k for k in faces.parts(merged, "Canvas") if "door" in k]


# ------------------------------------------------------------------------------------------------ what is drilled
@pytest.fixture
def session(tmp_path):
    cad = ApiCad()
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Tuval", "code": "T"})
    return session


def _canvas(session):
    name = session.execute("canvas_create", {"size": {"width": 1200, "height": 720, "depth": 560},
                                             "panels": ["left", "right", "bottom", "top", "back"]})["name"]
    session.execute("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "from_low", "value": 600,
                                     "kind": "shared"})
    return name


def _parts(session):
    return {m["canvas_key"]: m for m in session.project()["bound"] if m.get("canvas")}


def _holes(model, purpose=None):
    found = [h for holes in (model.get("joints") or {}).get("holes", {}).values() for h in holes]
    return [h for h in found if purpose is None or h["purpose"] == purpose]


def test_a_door_gets_its_cups_and_its_board_the_plates_by_the_cabinets_rules(session):
    name = _canvas(session)
    session.execute("canvas_function", {"name": name, "space": "S2", "function": "doors", "shelves": 1})
    parts = _parts(session)
    door, side = parts["S2:door1"], parts["outer:left"]
    cups = _holes(door, "hinge_cup")
    assert len(cups) == 2 and all(h["face"] == "Y+" and h["diameter"] == 35 for h in cups)
    assert sorted(round(h["origin"][2], 1) for h in cups) == hinge_positions(717)
    assert {round(h["origin"][0], 1) for h in cups} == {HINGE_EDGE}
    plates = _holes(side, "hinge_plate")
    assert len(plates) == 4 and {h["face"] for h in plates} == {"X+"}
    assert {round(h["origin"][1], 1) for h in plates} == {37.0}        # the 32 mm system line from the front edge
    items = {i["key"]: i["quantity"] for i in door["joints"]["items"]}
    assert items["hinge_35_full_overlay"] == 2 and items["handle_128"] == 1 and items["door_bumper"] == 2
    assert len(_holes(door, "handle")) == 2


def test_hinges_move_off_a_shelf_and_follow_the_projects_own_rule(session):
    name = _canvas(session)
    session.execute("canvas_function", {"name": name, "space": "S2", "function": "doors", "shelves": 3})
    shelves = [c for c in _parts(session)["S2:shelves"]["copies"]]
    cups = sorted(h["origin"][2] + 1.5 for h in _holes(_parts(session)["S2:door1"], "hinge_cup"))
    for z in cups:                                                      # 35 mm off every shelf
        assert all(not (c["position_mm"][2] - 35 < z < c["position_mm"][2] + 18 + 35) for c in shelves)
    from mobilya.domain.production_rules import Library, Rule, RuleSet
    from mobilya.services.production_rules import project_text
    rule = Rule("r1", "Uzun kapak", "door", "hinges", conditions=({"field": "height", "op": "gt", "value": 600},),
                value=3)
    library = Library(rules=(rule,), sets=(RuleSet("atolye", "Atölye", ("r1",)),))
    session.cad._doc(session.document)["production_rules"] = project_text(library, "atolye")
    session.changed()
    assert len(_holes(_parts(session)["S2:door1"], "hinge_cup")) == 3


def test_drawers_run_on_the_boards_beside_them_and_a_shared_panel_takes_the_shifted_row(session):
    name = _canvas(session)
    session.execute("canvas_function", {"name": name, "space": "S3", "function": "drawers", "fronts": 3})
    parts = _parts(session)
    right, panel = parts["outer:right"], parts["D1"]
    assert len(_holes(right, "slide_carcass")) == 9 and {h["face"] for h in _holes(right)} == {"X-"}
    rows = sorted({round(h["origin"][1]) for h in _holes(panel, "slide_carcass")})
    from mobilya.domain.drilling import _shifted_slide_pattern, _slide_pattern
    assert rows == [round(y) for y in _shifted_slide_pattern(_slide_pattern(500))]   # a pitch off the other face's
    assert {h["face"] for h in _holes(panel)} == {"X+"}
    side = parts["S3:drawer1_side_l"]
    assert len(_holes(side, "slide_drawer")) == 3 and len(_holes(side, "box_screw")) == 4
    assert len(_holes(parts["S3:drawer1_front"], "face_screw")) == 4
    assert len(_holes(parts["S3:drawer1_front"], "handle_clearance")) == 2
    items = Counter()
    for model in parts.values():
        for item in (model.get("joints") or {}).get("items", ()):
            items[item["key"]] += item["quantity"]
    assert items["slide_500"] == 3 and items["box_screw_4x35"] == 24 and items["front_screw_4x25"] == 12
    assert items["handle_screw_m4_long"] == 6


def test_two_doors_on_the_faces_of_one_panel_stagger_their_plates(session):
    name = _canvas(session)
    session.execute("canvas_function", {"name": name, "space": "S2", "function": "doors", "hinge": "right"})
    session.execute("canvas_function", {"name": name, "space": "S3", "function": "doors", "hinge": "left"})
    plates = _holes(_parts(session)["D1"], "hinge_plate")
    by_face = {face: sorted(h["origin"][2] for h in plates if h["face"] == face) for face in ("X-", "X+")}
    assert len(by_face["X-"]) == len(by_face["X+"]) == 4 and by_face["X-"] != by_face["X+"]
    cups = {k: _holes(_parts(session)[k], "hinge_cup") for k in ("S2:door1", "S3:door1")}
    assert all(len(v) == 2 for v in cups.values())
    items = {i["key"]: i["quantity"] for i in _parts(session)["S3:door1"]["joints"]["items"]}
    assert items["hinge_35_half_overlay"] == 2


def test_the_outputs_carry_the_fronts(session, tmp_path):
    import json
    from mobilya.api.commands.exports import _drilled
    from mobilya.services.drilling_export import export_cnc, hole_rows
    from mobilya.services.machining import DEFAULT_PROFILE
    from mobilya.services.project import analyze
    name = _canvas(session)
    session.execute("canvas_function", {"name": name, "space": "S2", "function": "doors", "shelves": 1})
    session.execute("canvas_function", {"name": name, "space": "S3", "function": "drawers", "fronts": 2})
    project = session.project()
    analysis = analyze(session.cabinets(), session.catalog, None, "T", project["bound"])
    hardware = {i.key: i.quantity for i in analysis.hardware}
    assert hardware["hinge_35_full_overlay"] == 2 and hardware["slide_500"] == 2
    labels = {r.part_name for r in analysis.rows}
    assert any("kapak 1" in n for n in labels) and any("çekmece 2" in n for n in labels)
    entries = _drilled(session, None)
    rows = hole_rows(entries)
    purposes = Counter(r["purpose"] for r in rows)
    from mobilya.i18n import tr
    assert purposes[tr("Hinge cup")] == 2 and purposes[tr("Hinge plate")] == 4
    assert purposes[tr("Slide (carcass)")] == 12
    folder = tmp_path / "cnc"
    result = export_cnc(entries, folder, DEFAULT_PROFILE, ("dxf", "gcode", "mpr"), (), session.catalog, None, "T", [])
    assert not [w for w in result.warnings if "not written" in w or "failed" in w], result.warnings
    session.execute("export_json", {"path": str(tmp_path / "p.json")})
    from mobilya.services.project_json import validation_errors
    assert not validation_errors(json.loads((tmp_path / "p.json").read_text(encoding="utf-8")))


def test_front_settings_change_every_front_and_keep_the_users_own_settings(session):
    name = _canvas(session)
    session.execute("canvas_function", {"name": name, "space": "S2", "function": "doors"})
    door = _parts(session)["S2:door1"]
    session.execute("bound_update", {"name": door["name"], "label": "Kapak (meşe)"})
    count = len(session.cad.transactions)
    session.execute("canvas_fronts", {"name": name, "fit": "inset", "handle": "knob"})
    assert session.cad.transactions[count:] == ["Change canvas"]
    door = _parts(session)["S2:door1"]
    assert door["label"].startswith("Kapak (meşe)")
    assert door["copies"][0]["position_mm"][1] == 0 and len(_holes(door, "handle")) == 1
    items = {i["key"]: i["quantity"] for i in door["joints"]["items"]}
    assert items["hinge_35_inset"] == 2 and items["knob"] == 1
    described = session.execute("canvas_describe", {"name": name})
    assert described["fronts"]["fit"] == "inset" and described["front_cells"][0]["hinge_type"] == "inset"
