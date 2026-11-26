"""Real FreeCAD, the canvas grown out of its junctions and models brought onto it: a cabinet made a canvas copy (the
cabinet untouched), an L out of the top bay (its boards in line with the shelf, following it when it moves — also when
typed in the property editor), a T out of a middle column, a C of two arms with the right number of boards, a refused
grow that changes nothing, Undo/Redo, save and reopen, the cut list; and the boards of plain FreeCAD boxes brought in."""
import csv
import json
from dataclasses import asdict

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.canvas.design import Design
from mobilya.settings import Settings
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration


@pytest.fixture
def session(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Tuval kolları", "code": "TK"})
    return session


def _parts(session, canvas):
    session.changed()
    found = {m["canvas_key"]: m for m in session.project()["bound"] if m.get("canvas") == canvas}
    for key, model in found.items():
        assert model["state"] == "ok", (key, model.get("problems"))
    return found


def _box(parts, key):
    copy = parts[key]["copies"][0]
    return [round(v, 2) for v in copy["position_mm"]] + [round(v, 2) for v in copy["size_mm"]]


def _design(session, name):
    session.changed()
    return Design.from_json(next(m for m in session.project()["canvases"] if m["name"] == name)["design"])


def _arms(design):
    return [s.id for s in design.occupied() if not design.in_body(s.id)]


def test_a_cabinet_becomes_a_canvas_copy_and_the_cabinet_stays(session):
    run = session.execute
    spec = Cabinet(width=1200, partition_count=1, door_count=1, drawer_count=2, drawer_height=150, shelf_count=1)
    cabinet = run("cabinet_create", {"spec": asdict(spec), "label": "Dolap"})["name"]
    before = next(m for m in session.project()["cabinets"] if m["name"] == cabinet)
    preview = session.run("canvas_import", {"sources": [cabinet]}, dry_run=True)["result"]
    assert preview["questions"] and preview["converted"]
    name = run("canvas_import", {"sources": [cabinet]})["name"]
    parts = _parts(session, name)
    assert {"outer:left", "outer:back", "D1"} <= set(parts) and sum(k.endswith(":door1") for k in parts) == 2
    assert sum(1 for k in parts if k.startswith("S") and ":drawer" in k and "_" not in k.split(":")[1]) == 4
    run("canvas_resize", {"name": name, "size": {"width": 1400}})               # the copy changes …
    assert _box(_parts(session, name), "outer:right")[0] == pytest.approx(1400 - 18)
    session.changed()
    after = next(m for m in session.project()["cabinets"] if m["name"] == cabinet)
    assert after["parameters"] == before["parameters"] and after["part_count"] == before["part_count"]   # … not it


def test_an_l_out_of_the_top_bay_follows_its_shelf_and_survives_undo_save_and_reopen(session, tmp_path):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 800, "height": 720, "depth": 560}, "label": "L",
                                 "panels": ["left", "right", "bottom", "top", "back"]})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "z", "rule": "from_low", "value": 400,
                         "kind": "shared"})                               # the shelf D1 at 400
    before = {k: m["copies"] for k, m in _parts(session, name).items()}
    side = _parts(session, name)["outer:right"]["name"]
    run("canvas_grow", {"name": name, "space": "S3", "side": "right", "size": 500})
    design = _design(session, name)
    arm, upright = _arms(design)[0], design.renamed[-1][1]
    parts = _parts(session, name)
    assert "outer:right" not in parts and parts[upright]["name"] == side     # the same board, now an upright …
    assert _box(parts, upright)[0] == pytest.approx(782) and _box(parts, upright)[2] == pytest.approx(0)
    assert _box(parts, upright)[5] == pytest.approx(702)                     # … from the floor to under the top
    assert _box(parts, "outer:top")[0] == pytest.approx(18) and _box(parts, "outer:top")[3] == pytest.approx(1264)
    assert _box(parts, "outer:bottom")[3] == pytest.approx(764)              # the body's bottom as it was
    assert _box(parts, f"{arm}:bottom")[2] == pytest.approx(391)            # in line with the shelf (400 − 9)
    assert _box(parts, f"{arm}:bottom")[0] == pytest.approx(800) and _box(parts, f"{arm}:bottom")[3] ==         pytest.approx(482)                                                   # between the upright and its side
    assert _box(parts, f"{arm}:right")[0] == pytest.approx(1300 - 18) and _box(parts, f"{arm}:right")[2] ==         pytest.approx(391)
    # The shelf moves: the arm's board follows.
    run("canvas_move", {"name": name, "divider": "D1", "value": 300})
    assert _box(_parts(session, name), f"{arm}:bottom")[2] == pytest.approx(291)
    grown = {k: m["copies"] for k, m in _parts(session, name).items()}
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.undo()\nd.undo()\nd.recompute()")
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == before        # the L undone: 2 steps
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.redo()\nd.redo()\nd.recompute()")
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == grown
    # Typed in the property editor: FreeCAD's own expressions carry the arm along.
    params = freecad_run(f"print(FreeCAD.getDocument({session.document!r}).getObject({name!r}).Parameters.Name)")
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.getObject({params.strip()!r}).D1 = 350\n"
                f"d.recompute()")
    assert _box(_parts(session, name), f"{arm}:bottom")[2] == pytest.approx(341)
    grown = {k: m["copies"] for k, m in _parts(session, name).items()}
    path = tmp_path / "l.FCStd"
    run("project_save", {"path": str(path)})
    reopened = session.cad.reopen_document(session.document, path)
    run("project_select", {"document": reopened})
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == grown
    run("export_cutlist_csv", {"path": str(tmp_path / "cut.csv")})
    rows = list(csv.reader((tmp_path / "cut.csv").read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    labels = [m["label"] for k, m in _parts(session, name).items() if k.startswith(arm)]
    assert all(any(label in cell for row in rows for cell in row) for label in labels)


def test_t_and_c_shapes_with_the_right_boards_and_a_refused_grow_changes_nothing(session):
    run = session.execute
    t = run("canvas_create", {"size": {"width": 1200, "height": 400, "depth": 400}, "label": "T",
                              "panels": ["left", "right", "bottom", "top"]})["name"]
    run("canvas_split_equal", {"name": t, "space": "S1", "axis": "x", "count": 3, "kind": "shared"})
    middle = sorted(_design(session, t).leaves(), key=lambda s: s.id)[1].id
    run("canvas_grow", {"name": t, "space": middle, "side": "top", "size": 800})          # a column up the middle
    design = _design(session, t)
    arm = _arms(design)[0]
    parts = _parts(session, t)
    left_line = _box(parts, "D1")
    column = next(k for k in parts if k.endswith(":left") and not k.startswith("outer"))
    assert design.height == 1200 and _box(parts, column)[0] == pytest.approx(left_line[0])   # in line with D1
    old_top = design.renamed[-1][1]
    assert _box(parts, old_top)[0] == pytest.approx(0) and _box(parts, old_top)[3] == pytest.approx(1200)
    assert _box(parts, "outer:left")[5] == pytest.approx(382)               # the body's side ends under its top
    c = run("canvas_create", {"size": {"width": 800, "height": 900, "depth": 500}, "label": "C",
                              "panels": ["left", "right", "bottom", "top"]})["name"]
    run("canvas_split_equal", {"name": c, "space": "S1", "axis": "z", "count": 3, "kind": "shared"})
    bays = [s.id for s in sorted(_design(session, c).leaves(), key=lambda s: s.id)]
    base = len(_parts(session, c))
    run("canvas_grow", {"name": c, "space": bays[-1], "side": "right", "size": 500})
    run("canvas_grow", {"name": c, "space": bays[0], "side": "right", "size": 500})
    assert len(_parts(session, c)) == base + 2 * 2                           # the side an upright; per arm its
    #                                                                          far side and its inner side
    copies = {k: m["copies"] for k, m in _parts(session, c).items()}
    refused = session.run("canvas_grow", {"name": c, "space": bays[1], "side": "right", "size": 800})
    assert not refused["ok"] and refused["error"]                            # past the arms: into nothing to cut
    assert {k: m["copies"] for k, m in _parts(session, c).items()} == copies
    inside = session.run("canvas_grow", {"name": t, "space": "S2", "side": "top", "size": 50000})
    assert not inside["ok"] and _design(session, t).height == 1200           # out of range: nothing changed


def test_plain_freecad_boxes_come_in_as_boards(session):
    boards = [("Sol", 0, 0, 0, 18, 500, 800), ("Sag", 982, 0, 0, 18, 500, 800), ("Alt", 18, 0, 0, 964, 500, 18),
              ("Ust", 18, 0, 782, 964, 500, 18), ("Dikme", 491, 0, 18, 18, 500, 764),
              ("Raf", 18, 0, 391, 473, 480, 18)]
    code = "import Part\nd = FreeCAD.getDocument(%r)\nnames = []\n" % session.document
    for label, x, y, z, sx, sy, sz in boards:
        code += (f"o = d.addObject('Part::Box', {label!r})\no.Length, o.Width, o.Height = {sx}, {sy}, {sz}\n"
                 f"o.Placement.Base = FreeCAD.Vector({x}, {y}, {z})\nnames.append(o.Name)\n")
    code += "o = d.addObject('Part::Cylinder', 'Kulp')\nnames.append(o.Name)\nd.recompute()\nimport json\n" \
            "print(json.dumps(names))"
    names = json.loads(freecad_run(code))
    preview = session.run("canvas_import", {"sources": names}, dry_run=True)
    assert preview["ok"], preview.get("error")
    assert any("Kulp" in line for line in preview["result"]["skipped"])     # not a straight board: said
    name = session.execute("canvas_import", {"sources": names, "hide_source": True})["name"]
    design = _design(session, name)
    assert (design.width, design.height, design.depth) == (1000, 800, 500)
    assert len(design.dividers) == 1 and _parts(session, name)                # the upright …
    assert sorted(s.shelves for s in design.leaves()) == [0, 1]              # … and the shelf (in the middle)
    hidden = freecad_run(f"d = FreeCAD.getDocument({session.document!r})\n"
                         f"print(sum(1 for n in {names!r} if not d.getObject(n).Visibility))")
    assert hidden.strip() == str(len(names))                                 # hidden, not changed or deleted
