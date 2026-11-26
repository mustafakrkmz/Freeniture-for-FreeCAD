"""Real FreeCAD, shapes beyond the rectangle, made of the same few operations and checked as solids: a side made an
upright when a section grows (top and bottom running on), an attic closed by boards along its slope (BP6: boards in
a tilted frame), an arm with its own slope, a side at an angle (a steep piece of the top), a T and a notch. For each
shape every board is a valid solid, no two boards share any volume, and the cut list has them all."""
import csv
import json

import pytest

from mobilya import api
from mobilya.domain.canvas.design import Design, rect, layout
from mobilya.settings import Settings
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration

PANELS = ["left", "right", "bottom", "top"]


@pytest.fixture
def session(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Biçimler", "code": "BC"})
    return session


def _parts(session, canvas):
    session.changed()
    found = {m["canvas_key"]: m for m in session.project()["bound"] if m.get("canvas") == canvas}
    for key, model in found.items():
        assert model["state"] == "ok", (key, model.get("problems"))
    return found


def _design(session, name):
    session.changed()
    return Design.from_json(next(m for m in session.project()["canvases"] if m["name"] == name)["design"])


def _solids(session, canvas):
    """{key: (world bounding box, volume)} of the canvas's boards and the boards sharing volume (> 1 mm³)."""
    names = {m["canvas_key"]: [m["name"], [[c["role"], c["name"]] for c in m["copies"]]]
             for m in _parts(session, canvas).values()}
    code = f"""import json
from mobilya.cad.bound_joints import drilled
d = FreeCAD.getDocument({session.document!r})
d.recompute()
names = {json.dumps(names)}
shapes, out = {{}}, {{}}
for key, (root, copies) in names.items():
    cuts = drilled(d.getObject(root))
    for role, name in copies:
        obj = cuts.get(role) or d.getObject(name)         # the board's true solid: its cut when it is shaped
        parent = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
        shape = obj.Shape.copy()
        shape.Placement = parent.multiply(shape.Placement)  # through the bound part's container
        assert shape.isValid() and shape.Volume > 1, (key, name)
        shapes[f"{{key}}/{{name}}"] = shape
        b = shape.BoundBox
        out[f"{{key}}/{{name}}"] = [round(v, 1) for v in (b.XMin, b.XMax, b.ZMin, b.ZMax)] + [round(shape.Volume)]
clash = []
keys = sorted(shapes)
for i, a in enumerate(keys):
    for b in keys[i + 1:]:
        if shapes[a].BoundBox.intersect(shapes[b].BoundBox):
            common = shapes[a].common(shapes[b]).Volume
            if common > 1.0:
                clash.append([a, b, round(common)])
print(json.dumps({{"boxes": out, "clash": clash}}))
"""
    return json.loads(freecad_run(code))


def _cut_rows(session, tmp_path):
    session.execute("export_cutlist_csv", {"path": str(tmp_path / "cut.csv")})
    return list(csv.reader((tmp_path / "cut.csv").read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))


def test_a_side_becomes_an_upright_and_the_boards_never_overlap(session):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 800, "height": 720, "depth": 500}, "label": "L",
                                 "panels": PANELS + ["back"]})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "z", "rule": "from_low", "value": 400,
                         "kind": "shared"})
    run("canvas_grow", {"name": name, "space": "S3", "side": "right", "size": 500})       # L
    solids = _solids(session, name)
    assert solids["clash"] == [], solids["clash"]
    top = next(v for k, v in solids["boxes"].items() if k.startswith("outer:top/"))
    assert top[0] == pytest.approx(18) and top[1] == pytest.approx(1282)                   # one top over both
    t = run("canvas_create", {"size": {"width": 1200, "height": 400, "depth": 400}, "label": "T",
                              "panels": PANELS})["name"]
    run("canvas_split_equal", {"name": t, "space": "S1", "axis": "x", "count": 3, "kind": "shared"})
    middle = sorted(_design(session, t).leaves(), key=lambda s: s.id)[1].id
    run("canvas_grow", {"name": t, "space": middle, "side": "top", "size": 800})
    assert _solids(session, t)["clash"] == []
    notch = run("canvas_create", {"size": {"width": 900, "height": 900, "depth": 400}, "label": "Oyuk",
                                  "panels": PANELS + ["back"]})["name"]
    run("canvas_split_equal", {"name": notch, "space": "S1", "axis": "x", "count": 3, "kind": "shared"})
    run("canvas_split", {"name": notch, "space": "S4", "axis": "z", "rule": "ratio", "value": 0.5, "kind": "shared"})
    run("canvas_remove", {"name": notch, "space": "S7"})                                  # a notch from the top
    holed = _solids(session, notch)
    assert holed["clash"] == [] and not any(k.startswith("outer:top/") for k in holed["boxes"])


def test_an_attic_closed_along_its_slope_and_a_side_at_an_angle(session, tmp_path):
    run = session.execute
    attic = run("canvas_create", {"size": {"width": 2400, "height": 2200, "depth": 600}, "label": "Çatı",
                                  "panels": PANELS, "top": [[0, 1000], [1600, 2200], [2400, 2200]]})["name"]
    run("canvas_split", {"name": attic, "space": "S1", "axis": "x", "rule": "from_low", "value": 1600,
                         "kind": "shared"})
    parts = _parts(session, attic)
    assert {"outer:top", "outer:top2"} <= set(parts)                         # a board along each piece
    solids = _solids(session, attic)
    assert solids["clash"] == [], solids["clash"]
    slope = next(v for k, v in solids["boxes"].items() if k.startswith("outer:top/"))
    assert slope[2] < 1100 and slope[3] > 2150                               # it climbs with the slope
    rows = _cut_rows(session, tmp_path)
    numbers = [float(cell.replace(",", ".")) for row in rows[1:] for cell in row
               if cell.replace(",", "").replace(".", "").isdigit()]
    assert any(abs(v - 2015) < 2 for v in numbers)                           # its true length on the cut list
    trapezoid = run("canvas_create", {"size": {"width": 1000, "height": 900, "depth": 400}, "label": "Açılı",
                                      "panels": PANELS})["name"]
    run("canvas_top", {"name": trapezoid, "top": [[0, 900], [800, 900], [1000, 100]]})      # the right side slanting
    solids = _solids(session, trapezoid)
    assert solids["clash"] == [], solids["clash"]
    side = next(v for k, v in solids["boxes"].items() if k.startswith("outer:top2/"))
    assert side[0] > 780 and side[1] == pytest.approx(982, abs=1) and side[2] < 150      # the slanting board, up
    #                                                                       to the short upright side closing it
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.undo()\nd.recompute()")
    assert "outer:top2" not in _parts(session, trapezoid)                   # one step back: a box again


def test_an_arm_with_its_own_slope_survives_save_and_reopen(session, tmp_path):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 800, "height": 720, "depth": 500}, "label": "Rampa",
                                 "panels": PANELS + ["back"]})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "z", "rule": "from_low", "value": 400,
                         "kind": "shared"})
    run("canvas_grow", {"name": name, "space": "S3", "side": "right", "size": 600})
    design = _design(session, name)
    arm = [s.id for s in design.occupied() if not design.in_body(s.id)][0]
    x0, x1, _, z1 = rect(layout(design), arm)
    run("canvas_top", {"name": name, "space": arm, "top": [[x0, z1], [x1, z1 - 220]]})   # down to the right
    parts = _parts(session, name)
    assert f"{arm}:top" in parts and "outer:top" in parts                   # the body's top, the arm's own slope
    solids = _solids(session, name)
    assert solids["clash"] == [], solids["clash"]
    before = {k: m["copies"] for k, m in parts.items()}
    path = tmp_path / "rampa.FCStd"
    run("project_save", {"path": str(path)})
    reopened = session.cad.reopen_document(session.document, path)
    run("project_select", {"document": reopened})
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == before


def test_a_shelf_joined_with_the_arms_bottom_runs_through_the_upright(session):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 1000, "height": 720, "depth": 500}, "label": "Birleşik",
                                 "panels": PANELS + ["back"]})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "z", "rule": "from_low", "value": 360,
                         "kind": "shared"})
    run("canvas_grow", {"name": name, "space": "S3", "side": "right", "size": 500})
    run("canvas_split", {"name": name, "space": "S2", "axis": "z", "rule": "from_low", "value": 180,
                         "kind": "shared"})
    design = _design(session, name)
    shelf, upright = design.dividers[-1].id, design.renamed[-1][1]
    arm = [s.id for s in design.occupied() if not design.in_body(s.id)][0]
    line = next(d.id for d in design.dividers if d.axis == "z" and d.high == arm)
    run("canvas_move", {"name": name, "divider": line, "value": 160, "rule": "from_low"})   # 11 mm lower, by itself
    run("canvas_align", {"name": name, "board": f"{arm}:bottom", "to": shelf, "join": True})
    parts = _parts(session, name)
    assert {shelf, upright, f"{upright}:{shelf}"} <= set(parts) and f"{arm}:bottom" not in parts
    solids = _solids(session, name)
    assert solids["clash"] == [], solids["clash"]
    box = lambda key: next(v for k, v in solids["boxes"].items() if k.startswith(f"{key}/"))     # noqa: E731
    assert box(shelf)[:4] == [18, 1482, 171, 189]                           # one board from side to side
    assert box(f"{upright}:{shelf}")[2:4] == [0, 171]                       # the upright under it, to the floor
    assert box(upright)[2] == 189                                           # and above it
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.undo()\nd.recompute()")
    assert f"{arm}:bottom" in _parts(session, name) and f"{upright}:{shelf}" not in _parts(session, name)


def test_a_door_cut_to_the_slope_and_an_upright_through_a_shelf(session):
    run = session.execute
    roof = run("canvas_create", {"size": {"width": 1200, "height": 900, "depth": 500}, "label": "Çatı kapağı",
                                 "panels": PANELS + ["back"], "top": [[0, 600], [1200, 900]]})["name"]
    run("canvas_function", {"name": roof, "space": "S1", "function": "doors", "fronts": 1})
    parts = _parts(session, roof)
    door = parts["S1:door1"]
    assert not door.get("problems") and not (door.get("joints") or {}).get("problems")     # hinges and handle drilled
    solids = _solids(session, roof)
    assert solids["clash"] == [], solids["clash"]
    door = next(v for k, v in solids["boxes"].items() if k.startswith("S1:door1/"))
    assert door[3] == pytest.approx(898, abs=1) and door[4] < 0.95 * 1197 * 897 * 18      # cut: not a rectangle
    frame = run("canvas_create", {"size": {"width": 1200, "height": 720, "depth": 500}, "label": "Dikme",
                                  "panels": PANELS})["name"]
    run("canvas_split", {"name": frame, "space": "S1", "axis": "z", "rule": "from_low", "value": 360,
                         "kind": "shared"})
    run("canvas_split", {"name": frame, "space": "S2", "axis": "x", "rule": "from_low", "value": 600,
                         "kind": "shared"})
    run("canvas_split", {"name": frame, "space": "S3", "axis": "x", "rule": "from_low", "value": 610,
                         "kind": "shared"})
    run("canvas_align", {"name": frame, "board": "D3", "to": "D2", "join": True})
    parts = _parts(session, frame)
    assert {"D2", "D1", "D1:D2"} <= set(parts) and "D3" not in parts
    solids = _solids(session, frame)
    assert solids["clash"] == [], solids["clash"]
    box = lambda key: next(v for k, v in solids["boxes"].items() if k.startswith(f"{key}/"))     # noqa: E731
    assert box("D2")[2:4] == [18, 702]                                       # one upright from bottom to top
    assert box("D1:D2")[:2] == [18, 591] and box("D1")[:2] == [609, 1182]   # the shelf cut on both sides of it
    run("canvas_separate", {"name": frame, "board": "D3"})
    assert {"D2", "D3", "D1"} <= set(_parts(session, frame)) and "D1:D2" not in _parts(session, frame)


def test_a_duplicated_canvas_stands_beside_it_with_its_boards(session):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 900, "height": 720, "depth": 500}, "label": "Asıl",
                                 "panels": PANELS})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "ratio", "value": 0.5, "kind": "shared"})
    copy = run("canvas_duplicate", {"name": name})["name"]
    assert set(_parts(session, copy)) == set(_parts(session, name))
    assert _solids(session, copy)["clash"] == []
    left = min(v[0] for v in _solids(session, copy)["boxes"].values())
    assert left == pytest.approx(1000)                                       # 900 + 100 mm beside it


def test_a_common_door_over_the_body_and_its_arm_and_a_section_beyond(session):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 1800, "height": 600, "depth": 450}, "label": "Ortak kapak",
                                 "panels": PANELS + ["back"]})["name"]
    run("canvas_split_equal", {"name": name, "space": "S1", "axis": "z", "count": 2, "kind": "shared"})
    run("canvas_grow", {"name": name, "space": "S2", "side": "right", "size": 600})        # the arm is S4
    run("canvas_grow", {"name": name, "space": "S4", "side": "right", "size": 500})        # a section beyond it
    run("canvas_cover", {"name": name, "spaces": ["S2", "S4"], "fronts": 2})
    parts = _parts(session, name)
    assert {"S2:door1", "S2:door2", "S4:right"} <= set(parts)                             # the upright stays
    solids = _solids(session, name)
    assert solids["clash"] == [], solids["clash"]
    doors = [v for k, v in solids["boxes"].items() if k.startswith("S2:door")]
    assert min(v[0] for v in doors) < 10 and max(v[1] for v in doors) > 2390              # over the body and the arm
