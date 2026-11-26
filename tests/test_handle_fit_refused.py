"""November 2026: a bar handle longer than its door allows was applied and the handle quietly left out. Now the
change is refused with the reason, from the form, from the assistant (MCP) and from the kitchen's every-cabinet
step; a cabinet that already had the problem (an older project) can still be changed otherwise."""
from dataclasses import asdict, replace

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

DOOR = {"width": 600, "height": 720, "depth": 560, "door_count": 1, "handle_type": "bar"}


@pytest.fixture
def session(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Kulp"})
    session.execute("cabinet_create", {"spec": DOOR})
    return session


def _spacing(session) -> float:
    return next(m for m in session.cabinets() if m["name"] == "Cabinet")["parameters"]["handle_spacing"]


def test_the_assistant_and_the_kitchen_step_are_refused(session):
    with pytest.raises(Exception, match="1024"):
        session.execute("cabinet_update", {"name": "Cabinet", "spec": {"handle_spacing": 1024}})
    with pytest.raises(Exception, match="448"):
        session.execute("cabinet_create", {"spec": {**DOOR, "width": 400, "height": 400, "handle_spacing": 448}})
    with pytest.raises(Exception, match="1024"):
        session.execute("units_change", {"title": "Change kitchen units", "units": [
            {"name": "Cabinet", "spec": asdict(Cabinet(**{**DOOR, "handle_spacing": 1024}))}]})
    assert _spacing(session) == 128 and len(session.cabinets()) == 1          # nothing changed
    session.execute("cabinet_update", {"name": "Cabinet", "spec": {"handle_spacing": 320}})    # one that fits
    assert _spacing(session) == 320


def test_an_older_cabinet_with_the_problem_can_still_be_changed(session):
    cabinet = Cabinet(**{**DOOR, "handle_spacing": 1024})
    assert any(i.code == "handle_fit" for i in drilling_plan(cabinet).issues)
    from mobilya.api.commands.cabinets import check_handles
    check_handles(replace(cabinet, depth=500), cabinet)                         # its old problem: no refusal
    with pytest.raises(ValueError):
        check_handles(cabinet, Cabinet(**DOOR))


def test_the_form_says_why_and_keeps_the_cabinet(tmp_path):
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.app import MobilyaApp
    app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    try:
        app.new_project()
        app.form.set_spec(Cabinet(**DOOR))
        app.create_cabinet()
        app.form.set_spec(Cabinet(**{**DOOR, "handle_spacing": 1024}))
        app.update_cabinet()
        model = app.project["cabinets"][0]
        assert model["parameters"]["handle_spacing"] == 128
        assert "1024" in app.log.toPlainText().splitlines()[-1]
    finally:
        app._catalog_dirty = False
        for widget in (app.panel, app.outputs):
            widget.close()
            widget.deleteLater()


def test_the_kitchen_step_names_the_cabinet_that_cannot_take_it():
    from mobilya.services.kitchen import hardware_changes
    wide = {"name": "A", "label": "Tall", "parameters": asdict(Cabinet(**{**DOOR, "height": 2000}))}
    low = {"name": "B", "label": "Low", "parameters": asdict(Cabinet(**{**DOOR, "height": 400}))}
    changed, refused = hardware_changes([wide, low], {"handle_spacing": 640})
    assert [m["name"] for m, _ in changed] == ["A"] and [label for label, _ in refused] == ["Low"]
