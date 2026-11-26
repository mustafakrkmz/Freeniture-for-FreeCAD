"""Real FreeCAD, the canvas edited by its meaning (what the mouse sends): a boundary stretched by its relations (a
centred upright stays centred, a fixed width stays), the bottom panel raised over a plinth (the sides stay on the
floor, the shelves follow; Undo, Redo, save and reopen), a top corner pulled down (the top panel off and the boards
cut to the slope in one step). The outputs read the same boards: the canvas's drilling plan has every board once, the
CNC outlines and the drilled entries of the canvas carry the cut list's part IDs."""
import csv

import pytest

from mobilya import api
from mobilya.settings import Settings
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration


@pytest.fixture
def session(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Tuval doğrudan", "code": "TD"})
    return session


def _parts(session, canvas):
    session.changed()
    found = {m["canvas_key"]: m for m in session.project()["bound"] if m.get("canvas") == canvas}
    for key, model in found.items():
        assert model["state"] == "ok", (key, model.get("problems"))
    return found


def _copy(parts, key, index=0):
    return parts[key]["copies"][index]


def _undo(session, redo=False):
    freecad_run(f"d = FreeCAD.getDocument({session.document!r})\nd.{'redo' if redo else 'undo'}()\nd.recompute()")


def test_a_stretched_boundary_keeps_its_relations_and_a_plinth_lifts_the_bottom(session, tmp_path):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 800, "height": 720, "depth": 560}, "label": "Dolap",
                                 "panels": ["left", "right", "bottom", "top", "back"]})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "width_low", "value": 300,
                         "kind": "shared"})                               # S2: a clear width of 300 mm, kept
    run("canvas_split", {"name": name, "space": "S3", "axis": "x", "rule": "ratio", "value": 0.5,
                         "kind": "shared"})                               # D2: in the middle of the rest
    run("canvas_function", {"name": name, "space": "S4", "function": "shelves", "shelves": 2})
    # Shift + the right edge: 100 mm wider (what the drawing sends).
    run("canvas_resize", {"name": name, "size": {"width": 900}})
    parts = _parts(session, name)
    top, back, d1, d2 = (_copy(parts, k) for k in ("outer:top", "outer:back", "D1", "D2"))
    assert top["size_mm"][0] == pytest.approx(900 - 36) and back["size_mm"][0] == pytest.approx(900 - 36)
    assert d1["position_mm"][0] == pytest.approx(18 + 300)               # the fixed clear width stays
    rest = (d1["position_mm"][0] + 18, 900 - 18)                          # S3, from D1 to the right side
    centre = d2["position_mm"][0] + d2["size_mm"][0] / 2
    assert centre == pytest.approx((d1["position_mm"][0] + d1["size_mm"][0] / 2 + 900) / 2, abs=0.6) \
        and rest[0] < centre < rest[1]                                    # the upright stays in the middle
    shelf_z = _copy(parts, "S4:shelves")["position_mm"][2]
    # Ctrl+Shift + the bottom panel: 100 mm up, a plinth.
    run("canvas_plinth", {"name": name, "plinth": 100})
    raised = _parts(session, name)
    assert _copy(raised, "outer:bottom")["position_mm"][2] == pytest.approx(100)
    assert _copy(raised, "outer:left")["position_mm"][2] == pytest.approx(0) \
        and _copy(raised, "outer:left")["size_mm"][2] == pytest.approx(720)   # the sides stay on the floor
    assert _copy(raised, "S4:shelves")["position_mm"][2] > shelf_z           # the shelves spread over the plinth
    assert _copy(raised, "outer:back")["position_mm"][2] == pytest.approx(118)   # the back between the panels
    copies = {k: m["copies"] for k, m in raised.items()}
    _undo(session)
    assert _copy(_parts(session, name), "outer:bottom")["position_mm"][2] == pytest.approx(0)   # one step back
    _undo(session, redo=True)
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == copies
    path = tmp_path / "plinth.FCStd"
    run("project_save", {"path": str(path)})
    reopened = session.cad.reopen_document(session.document, path)
    run("project_select", {"document": reopened})
    assert run("canvas_describe", {"name": name})["plinth"] == 100
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == copies
    # Refused, atomically: a plinth that leaves a space lower than it keeps.
    run("canvas_space", {"name": name, "space": "S4", "min_height": 400})
    answer = session.run("canvas_plinth", {"name": name, "plinth": 300})
    assert not answer["ok"] and run("canvas_describe", {"name": name})["plinth"] == 100


def test_a_top_corner_pulled_down_slopes_the_top_in_one_step(session, tmp_path):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 800, "height": 720, "depth": 560}, "label": "Eğik",
                                 "panels": ["left", "right", "bottom", "top"]})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "ratio", "value": 0.5, "kind": "shared"})
    before = {k: m["copies"] for k, m in _parts(session, name).items()}
    # Ctrl + the top-left corner 300 mm down: the top panel cannot lie along the slope, it comes off in the same step.
    run("canvas_top", {"name": name, "top": [[0, 420], [800, 720]], "top_panel_off": True})
    parts = _parts(session, name)
    assert "outer:top" not in parts
    left, upright = _copy(parts, "outer:left"), _copy(parts, "D1")
    assert left.get("outline") and upright.get("outline")                    # cut to the slope
    assert left["size_mm"][2] < 500 and upright["size_mm"][2] < 620
    run("export_cutlist_csv", {"path": str(tmp_path / "cut.csv")})
    text = (tmp_path / "cut.csv").read_text(encoding="utf-8-sig")
    assert "yamuk" in text or "açılı" in text
    # A door under the slope is cut to it (one step); drawers are refused with the reason, the design stays.
    run("canvas_function", {"name": name, "space": "S2", "function": "doors", "fronts": 1})
    door = _copy(_parts(session, name), "S2:door1")
    assert door.get("outline") and door["size_mm"][2] < 720
    answer = session.run("canvas_function", {"name": name, "space": "S2", "function": "drawers", "fronts": 3})
    assert not answer["ok"] and answer["error"]
    _undo(session)                                                            # the door goes
    _undo(session)                                                            # one more: flat with its top again
    assert {k: m["copies"] for k, m in _parts(session, name).items()} == before


def test_the_outputs_read_the_canvas_boards_once_with_their_ids(session, tmp_path):
    run = session.execute
    name = run("canvas_create", {"size": {"width": 1200, "height": 720, "depth": 560}, "label": "Ünite",
                                 "panels": ["left", "right", "bottom", "top"]})["name"]
    run("canvas_split", {"name": name, "space": "S1", "axis": "x", "rule": "ratio", "value": 0.5, "kind": "shared"})
    run("canvas_function", {"name": name, "space": "S2", "function": "doors", "fronts": 1, "hinge": "left"})
    session.changed()
    project = session.project()
    from mobilya.services import bound as bound_service
    from mobilya.services.bound_joints import drilled
    from mobilya.services.canvas import drilling, own_parts
    plan = drilling(project, name)
    roles = [part.role for part in plan.cabinet.parts()]
    assert len(roles) == len(set(roles)) == sum(len(m["copies"]) for m in own_parts(project, name).values())
    assert plan.holes                                                         # the door's hinge cups and plates
    models = bound_service.parts(project)
    ids = {row.part_id for row in bound_service.rows(models, "TD", name)}
    assert len(ids) == len(roles) and all(ids)                                # one row per board, every one an ID
    jobs = bound_service.face_jobs(models, "TD", name)
    entries = drilled(models, "TD", name)
    assert {job.part_id for job in jobs} <= ids and entries
    run("export_cutlist_csv", {"path": str(tmp_path / "cut.csv")})
    table = list(csv.reader((tmp_path / "cut.csv").read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert sum(1 for row in table if any("D1" in cell for cell in row)) == 1  # the shared panel counted once
