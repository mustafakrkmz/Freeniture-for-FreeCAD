"""Real FreeCAD for the smart kitchen: a wall filled by the planner is built in one Undo step, with its worktop and
without a finding."""
import pytest

from mobilya.domain.room import new_opening, preset
from mobilya.i18n import tr
from mobilya.services.kitchen import RunStyle, findings
from mobilya.services.kitchen_planner import plan_wall
from tests.test_stage_k_integration import undo_names

pytestmark = pytest.mark.integration


def test_a_planned_wall_is_one_undo_step(cad):
    doc = cad.new_project()
    room = preset("single", [3600])
    room = room.with_opening(new_opening(room, "window", 1, position=2200, width=800, height=1100, elevation=1100))
    cad.create_kitchen(doc, room.to_json(), [])
    plan = plan_wall(room, [], 1, RunStyle())
    cad.create_kitchen(doc, None, plan.items(room), "Fill a wall")
    assert undo_names(doc)[0] == tr("Fill a wall")
    project = cad.inspect_project(doc)
    assert project["errors"] == [] and len(project["cabinets"]) == len(plan.units) and project["worktops"]
    assert not [f.code for f in findings(room, project["cabinets"]) if f.code in ("overlap", "hob_wall",
                                                                                  "hood_missing")]
