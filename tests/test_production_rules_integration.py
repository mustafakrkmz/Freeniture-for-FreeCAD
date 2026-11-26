"""Production rules in a real FreeCAD: a rule set applied to a cabinet with a bound shelf — the hinges and cam locks the
existing engines place, drilled into the 3D model, one Undo step that Undo reverts, nothing doubled when applied again,
the cut list and the drilling plan the same as the model, a door's own number of hinges kept, save and reopen."""
from dataclasses import asdict
import json

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.production_rules import Condition, Library, Rule, RuleSet, Step
from mobilya.i18n import tr
from mobilya.services import production_rules as service
from mobilya.settings import Settings

pytestmark = pytest.mark.integration
CABINET = Cabinet(width=800, height=1400, depth=600, plinth_height=0, door_count=2, shelf_count=0, model_holes=True)
RULES = Library((Rule("hinges", "Hinges", "door", "hinges", "steps", field="height",
                      steps=(Step(1200, 2), Step(None, 4))),
                 Rule("minifix", "Minifix", "joint", "connectors", conditions=(Condition("length", "gt", 500),),
                      value=3, joints=("carcass",)),
                 Rule("shelves", "Bound shelves", "bound", "joint_set", conditions=(Condition("kind", "eq", "shelf"),),
                      value="standard")),
                (RuleSet("workshop", "Atölye", ("hinges", "minifix", "shelves")),))


def F(obj: str, role: str, side: str, gap: float = 0.0) -> dict:
    return {"face": {"object": obj, "role": role, "side": side}, "gap": gap}


@pytest.fixture
def session(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    service.save(tmp_path / "data", RULES)
    return session


def _model(session, name: str) -> dict:
    return next(m for m in session.project()["cabinets"] if m["name"] == name)


def test_a_rule_set_on_a_cabinet_and_its_bound_shelf(session, tmp_path):
    import FreeCAD
    session.execute("project_new", {"label": "Kurallar", "code": "UK"})
    name = session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1",
                                              "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})["name"]
    shelf = session.execute("bound_create", {"spec": {
        "layout": {"mode": "face", "start": F(name, "bottom", "+z", 400)},
        "a": {"first": F(name, "left", "+x"), "second": F(name, "right", "-x")},
        "b": {"first": F(name, "left", "-y", 20), "second": F(name, "back", "-y")}}, "label": "Raf"})["name"]
    doc = FreeCAD.getDocument(session.document)
    preview = session.execute("rules_preview", {"set": "workshop"})
    statuses = {(p["role"], p["key"]): p["status"] for p in preview["proposals"]}
    assert statuses[("door_1", "hinges")] == "change" and statuses[("bottom", "connectors")] == "change"
    steps = len(doc.UndoNames)
    session.execute("rules_apply", {"set": "workshop"})
    assert tr(service.TITLE) in doc.UndoNames[:2] and len(doc.UndoNames) == steps + 2      # cabinets + the bound shelf
    model = _model(session, name)
    spec = Cabinet(**model["parameters"])
    assert spec.rule_set == "workshop@1" and spec.hinges_for("door_1") == 4
    plan = drilling_plan(spec)
    cups = [h for h in plan.holes if h.purpose == "hinge_cup" and h.joint.startswith("door_1-")]
    bolts = [h for h in plan.holes if h.purpose == "cam_bolt"]
    assert len(cups) == 4 and len(bolts) == 4 * 3                # 4 joints of the bottom and top, 3 cam locks each
    assert model["holes"]["stale"] is False and model["fittings"]["stale"] is False   # the 3D holes are these
    from mobilya.services.cutlist import from_model
    rows = {r.part_name: r for r in from_model(model)}
    assert len(rows) == len(spec.parts())
    bound = next(m for m in session.project()["bound"] if m["name"] == shelf)
    assert bound["spec"]["joints"]["set"]["key"] == "standard"
    # Applied again: nothing changes, no Undo step, no hole twice.
    steps = len(doc.UndoNames)
    assert not session.execute("rules_apply", {"set": "workshop"})["changed"]
    assert len(doc.UndoNames) == steps
    assert len([h for h in drilling_plan(Cabinet(**_model(session, name)["parameters"])).holes
                if h.purpose == "cam_bolt"]) == len(bolts)
    # A door's own number of hinges (This part) wins over the rule when it is applied again.
    session.execute("part_change", {"name": name, "changes": [{"role": "door_1", "key": "hinges", "value": 3}]})
    preview = session.execute("rules_preview", {"set": "workshop"})
    assert next(p for p in preview["proposals"] if p["role"] == "door_1")["status"] == "kept"
    assert Cabinet(**_model(session, name)["parameters"]).hinges_for("door_1") == 3
    # Saved and opened again: the rule values and the set's version stay with the cabinet.
    path = tmp_path / "kurallar.FCStd"
    session.execute("project_save", {"path": str(path)})
    session.document = session.cad.reopen_document(session.document, path)
    session.changed()
    again = Cabinet(**_model(session, name)["parameters"])
    assert again.rule_set == "workshop@1" and again.connectors_for("bottom") == 3 and again.hinges_for("door_1") == 3
    # The door's own setting taken back; the set kept as the project's own rules (travels with the file).
    doc = FreeCAD.getDocument(session.document)
    session.execute("part_reset", {"name": name, "role": "door_1"})
    session.execute("rules_project", {"set": "workshop"})
    assert json.loads(session.project()["production_rules"])["sets"][0]["key"] == "workshop"


def test_undo_takes_the_rules_back_in_one_step(session):
    import FreeCAD
    session.execute("project_new", {"label": "Kurallar", "code": "UK"})
    name = session.execute("cabinet_create", {"spec": asdict(CABINET), "label": "Dolap 1",
                                              "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})["name"]
    session.execute("rules_apply", {"set": "workshop"})
    assert Cabinet(**_model(session, name)["parameters"]).rule_set == "workshop@1"
    assert FreeCAD.getDocument(session.document).UndoNames[0] == tr(service.TITLE)
    session.execute("model_undo")
    spec = Cabinet(**_model(session, name)["parameters"])
    assert spec.rule_set == "" and spec.rule_values == () and _model(session, name)["holes"]["stale"] is False
