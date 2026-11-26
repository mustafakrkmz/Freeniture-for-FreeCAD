"""Quality round (October 2026), services and interface: the fixes that need a real FreeCAD."""
import json

import pytest

from mobilya import api
from mobilya.settings import Settings
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration


def documents() -> list[str]:
    return json.loads(freecad_run("import json\nprint(json.dumps(sorted(FreeCAD.listDocuments())))"))


def test_m2_check_only_batch_runs_on_a_hidden_copy_and_leaves_nothing(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Mutfak", "code": "Q1"})
    session.execute("cabinet_create", {"preset": "kitchen_base"})
    mine = session.document
    saved = tmp_path / "mutfak.FCStd"
    session.execute("project_save", {"path": str(saved)})
    before_docs, before = documents(), session.execute("project_describe")["cabinets"]
    active = freecad_run("print(FreeCAD.ActiveDocument.Name)").strip()
    steps = [{"command": "cabinet_create", "args": {"preset": "kitchen_base", "spec": {"width": 450}}, "repeat": 3},
             {"command": "checks_run"},
             {"command": "export_cutlist_csv", "args": {"path": "kesim.csv"}},
             {"command": "project_new", "args": {"label": "Order 42", "code": "S42"}},
             {"command": "cabinet_create", "args": {"preset": "kitchen_drawer_base"}},
             {"command": "project_open", "args": {"path": str(saved)}},
             {"command": "cabinet_create", "args": {"preset": "kitchen_wall"}},
             {"command": "project_save", "args": {"path": str(tmp_path / "order42.FCStd")}}]
    report = api.run_batch(steps, session, dry_run=True)
    assert report["ok"], report
    xs = [r["result"]["placement"]["x"] for r in report["results"][:3]]
    assert xs == [600.0, 1050.0, 1500.0]                      # built on each other, after the cabinet already there
    assert report["results"][6]["result"]["placement"]["x"] == 0.0          # the new project starts empty
    # The user's document, the active document and the disk are as they were; the copies are closed.
    session.changed()
    assert documents() == before_docs and session.document == mine
    assert session.execute("project_describe")["cabinets"] == before
    assert freecad_run("print(FreeCAD.ActiveDocument.Name)").strip() == active
    assert not (tmp_path / "out" / "kesim.csv").exists() and not (tmp_path / "order42.FCStd").exists()
    assert json.loads(freecad_run(f"import json\nprint(json.dumps(FreeCAD.getDocument({mine!r}).isTouched()))")) \
        is False
