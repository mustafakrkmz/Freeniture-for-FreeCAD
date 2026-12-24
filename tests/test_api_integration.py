"""The command layer in a real FreeCAD: one Undo step per change, save/reopen, a batch builds the panel's model."""
import json
from pathlib import Path

import pytest

from mobilya import api
from mobilya.i18n import tr
from mobilya.settings import Settings
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration


def undo_names(doc: str) -> list[str]:
    return json.loads(freecad_run(f"import json\nprint(json.dumps(list(FreeCAD.getDocument({doc!r}).UndoNames)))"))


def snapshot(session: api.Session) -> dict:
    """What a change touches: every unit's parameters, label, position and parts, the worktops and the room."""
    session.changed()
    described = session.execute("project_describe")
    for cabinet in described["cabinets"]:
        cabinet.pop("holes_stale"), cabinet.pop("fittings_stale")
    # FreeCAD's Undo of a delete puts the object back at the end of the document: compare by name.
    described["cabinets"].sort(key=lambda unit: unit["name"])
    return {key: described[key] for key in ("cabinets", "worktops", "room", "errors")}


@pytest.fixture
def session(cad, tmp_path):
    return api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))


def test_every_model_command_is_one_undo_step_that_undo_reverts(session, tmp_path):
    session.execute("project_new", {"label": "Mutfak", "code": "U1"})
    session.execute("room_create", {"shape": "single", "wall_lengths": [2800]})
    document = session.document
    steps = [
        ("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1"}, "Create cabinet"),
        ("cabinet_create", {"preset": "kitchen_base", "label": "Alt 2"}, "Create cabinet"),
        ("cabinet_update", {"name": "Cabinet", "spec": {"width": 700}}, "Resize cabinet"),   # moves Alt 2 too
        ("cabinet_move", {"name": "Cabinet001", "placement": {"x": 1000}}, "Move cabinet"),
        ("part_change", {"name": "Cabinet", "changes": [{"role": "door_1", "key": "handle", "value": "knob"},
                                                        {"role": "shelf_01", "key": "support", "value": "fixed"}]},
         "Change part"),
        ("part_reset", {"name": "Cabinet", "role": "door_1"}, "Reset part to the rule"),
        ("units_change", {"units": [{"name": "Cabinet", "spec": {"door_count": 2}},
                                    {"name": "Cabinet001", "placement": {"x": 700}}]}, "Change kitchen units"),
        ("appliance_add", {"appliance": "dishwasher_60_integrated"}, "Create cabinet"),
        ("cabinet_duplicate", {"name": "Cabinet001"}, "Create cabinet"),
        ("kitchen_fit", {}, "Fit run to wall"),        # a filler closes the last 300 mm
        ("room_update", {"wall_lengths": [3000]}, "Change room"),
        ("export_techdraw", {"drawing": "cabinet", "name": "Cabinet"}, "Create drawing page"),
        ("cabinet_delete", {"name": "Cabinet001"}, "Delete cabinet"),
        ("room_delete", {}, "Delete room"),
    ]
    for name, args, title in steps:
        before_names, before = undo_names(document), snapshot(session)
        preview = session.execute(name, args, dry_run=True)
        assert preview is not None and undo_names(document) == before_names and snapshot(session) == before, name
        session.execute(name, args)
        after_names, after = undo_names(document), snapshot(session)
        assert len(after_names) == len(before_names) + 1 == len(before_names) + api.get(name).undo_steps, name
        assert after_names[0] == tr(title), name
        if name != "export_techdraw":
            assert after != before, name
        assert session.execute("model_undo")["undone"] == tr(title)
        assert snapshot(session) == before, name
        session.execute("model_redo")
        assert snapshot(session) == after, name
    kitchen = session.execute("kitchen_create", {"template": "straight_36"})
    assert kitchen["document"] != document and undo_names(kitchen["document"]) == [tr("Create kitchen")]
    assert len(session.cabinets()) == 10


def test_a_batch_survives_save_and_reopen(session, cad, tmp_path):
    target = tmp_path / "siparis.FCStd"
    report = api.run_batch([
        {"command": "project_new", "args": {"label": "Sipariş", "code": "S7"}},
        {"command": "cabinet_create", "args": {"preset": "kitchen_drawer_base", "spec": {"connector": "dowel"}},
         "repeat": 2},
        {"command": "cabinet_create", "args": {"preset": "corner_base"}},
        {"command": "project_save", "args": {"path": str(target)}}], session)
    assert report["ok"], report
    before = snapshot(session)
    reopened = cad.reopen_document(session.document, target)
    session.execute("project_select", {"document": reopened})
    assert snapshot(session) == before
    assert [c["unit_id"] for c in before["cabinets"]] == ["S7-D1", "S7-D2", "S7-D3"]
    assert session.run("project_save", {"path": str(target)})["code"] == "exists"
    saved = session.execute("project_save", {"path": str(target), "overwrite": True})
    assert Path(saved["backup"]).is_file() and target.is_file()
    step = session.execute("export_step", {"path": str(tmp_path / "model.step")})
    assert Path(step["path"]).stat().st_size > 1000


def test_a_json_batch_builds_the_same_model_as_the_panel(cad, tmp_path):
    FreeCADGui = pytest.importorskip("FreeCADGui", reason="runs inside the FreeCAD GUI")
    if FreeCADGui.getMainWindow() is None:
        pytest.skip("FreeCAD runs without its interface")
    from mobilya.ui.app import MobilyaApp
    settings = Settings(output_dir=tmp_path, data_dir=tmp_path / "data")
    plan = [("kitchen_base", 450), ("kitchen_base", 450), ("kitchen_drawer_base", 600), ("kitchen_wall", 600),
            ("kitchen_wall", 800)]
    app = MobilyaApp(settings, cad=cad)
    try:
        app.new_project()
        for key, width in plan:
            app._enter_create_mode()
            app.preset_selector.setCurrentIndex(app.preset_selector.findData(key))
            app.apply_preset()
            app.inputs["width"].setValue(width)
            app.create_cabinet()
        first = app.project["cabinets"][0]["name"]
        assert app.select_cabinet(first)
        app.inputs["width"].setValue(500)
        app.update_cabinet()
        panel_document = app.document
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()
    steps = [{"command": "project_new"}]
    steps += [{"command": "cabinet_create", "args": {"preset": key, "spec": {"width": width}}} for key, width in plan]
    steps += [{"command": "cabinet_update", "args": {"name": first, "spec": {"width": 500}}}]
    session = api.Session(cad, None, settings)
    assert api.run_batch(steps, session)["ok"]
    panel = api.Session(cad, panel_document, settings)
    assert snapshot(session) == snapshot(panel)
    assert undo_names(session.document) == undo_names(panel_document)
    assert len(session.cabinets()) == 5 and session.cabinets()[1]["placement"]["x"] == 500.0
    ours, theirs = (s.execute("export_cutlist_csv", {"path": str(tmp_path / f"{n}.csv")})
                    for n, s in (("batch", session), ("panel", panel)))
    assert Path(ours["path"]).read_bytes() == Path(theirs["path"]).read_bytes()


def test_the_panel_routes_its_changes_through_the_commands_in_freecad(cad, monkeypatch):
    from dataclasses import asdict
    from mobilya.api.session import Session
    from mobilya.domain.presets import PRESETS_BY_KEY
    from mobilya.ui.tasks import run_task
    seen = []
    original = Session.execute
    monkeypatch.setattr(Session, "execute", lambda self, name, args=None, dry_run=False: (
        seen.append(name), original(self, name, args, dry_run))[1])
    spec = asdict(PRESETS_BY_KEY["kitchen_base"].cabinet())
    result = run_task("create", {"document": None, "spec": spec, "label": "Alt",
                                 "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}}, cad)
    run_task("update", {"document": result["document"], "name": result["selected"], "spec": {**spec, "width": 500}},
             cad)
    run_task("delete", {"document": result["document"], "name": result["selected"]}, cad)
    assert seen == ["cabinet_create", "cabinet_update", "cabinet_delete"]
    assert undo_names(result["document"])[:3] == [tr("Delete cabinet"), tr("Resize cabinet"), tr("Create cabinet")]


def test_new_projects_get_a_readable_name():
    import FreeCAD
    from mobilya.cad.local import LocalCad
    from mobilya.i18n import tr
    cad = LocalCad()
    named, first, second = cad.new_project("Mutfak"), cad.new_project(), cad.new_project()
    try:
        labels = [FreeCAD.getDocument(name).Label for name in (named, first, second)]
        assert labels[0] == "Mutfak" and labels[1].startswith(tr("New project")) and len(set(labels)) == 3
    finally:
        for name in (named, first, second):
            FreeCAD.closeDocument(name)
