"""Production rules without FreeCAD: the three rule kinds and their boundaries, conflicts, a part's own setting kept,
applying twice without doubling anything, broken files and conditions, import/export, the project's own rules, bound
parts, the drilling coordinates after an apply, and the dialog."""
from dataclasses import asdict, replace
import json

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan, joint_positions
from mobilya.domain.production_rules import (
    DEFAULT_LIBRARY, Condition, Library, Rule, RuleSet, Step, changed_set, evaluate_cabinet, merged,
)
from mobilya.errors import FurnitureError
from mobilya.services import production_rules as service
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

HINGES = Rule("hinges", "Hinges", "door", "hinges", "steps", field="height",
              steps=(Step(1200, 2), Step(1800, 3), Step(None, 4)))
MINIFIX = Rule("minifix", "Minifix", "joint", "connectors", conditions=(Condition("length", "gt", 500),), value=3,
               joints=("carcass",))


def _library(*rules: Rule, key: str = "test") -> Library:
    return Library(tuple(rules), (RuleSet(key, "Test", tuple(r.id for r in rules)),))


def _project(*cabinets: Cabinet) -> dict:
    return {"cabinets": [{"name": f"Cabinet{i}", "label": f"D{i}", "parameters": asdict(c), "placement": {"z": 0}}
                         for i, c in enumerate(cabinets)]}


def _cups(cabinet: Cabinet, role: str = "door_1") -> int:
    return sum(1 for h in drilling_plan(cabinet).holes if h.purpose == "hinge_cup" and h.joint.startswith(role + "-"))


@pytest.mark.parametrize("height, hinges", [(1200, 2), (1200.4, 3), (1800, 3), (1800.5, 4), (2000, 4)])
def test_the_bands_of_a_steps_rule_end_inclusive(height, hinges):
    assert HINGES.result({"height": height}) == hinges


def test_threshold_combined_and_range_conditions():
    rule = Rule("r", "R", "joint", "connectors", "combined",
                (Condition("length", "gt", 500), Condition("depth", "between", (500, 600))), 3)
    assert rule.result({"length": 501, "depth": 500}) == 3 and rule.result({"length": 500, "depth": 550}) is None
    assert rule.result({"length": 600, "depth": 600}) == 3 and rule.result({"length": 600, "depth": 601}) is None
    assert replace(rule, enabled=False).result({"length": 900, "depth": 550}) is None
    assert MINIFIX.result({"length": 900}, "divider") is None and MINIFIX.result({"length": 900}, "carcass") == 3


@pytest.mark.parametrize("broken", [
    dict(conditions=(Condition("height", "gt", 500),)),                       # a joint has no height
    dict(conditions=(Condition("length", "between", (600, 500)),)),           # upside down
    dict(conditions=(Condition("length", "gt", 1), Condition("length", "gt", 2))),   # two in a threshold
    dict(value=40),                                                            # out of range
    dict(conditions=(Condition("length", "gt", float("nan")),)),
])
def test_invalid_rules_are_refused(broken):
    with pytest.raises(ValueError):
        replace(MINIFIX, **broken)
    with pytest.raises(ValueError):
        Rule("x", "X", "door", "hinges", "steps", field="height", steps=(Step(1800, 3), Step(1200, 2), Step(None, 4)))


def test_conflicting_rules_change_nothing_and_say_so():
    other = replace(HINGES, id="hinges-b", steps=(Step(1200, 3), Step(None, 4)))
    cabinet = Cabinet(height=1000, door_count=1)
    found = service.plan(_project(cabinet), _library(HINGES, other), "test")
    item = next(p for p in found.proposals if p.key == "hinges")
    assert item.status == "conflict" and "Hinges" in item.reason and found.empty


def test_a_part_own_setting_wins_and_applying_twice_doubles_nothing():
    cabinet = Cabinet(height=1000, width=800, depth=600, door_count=2, shelf_count=1)
    library = _library(replace(HINGES, steps=(Step(900, 2), Step(None, 4))), MINIFIX)
    first = service.plan(_project(cabinet), library, "test")
    applied = Cabinet(**first.units[0]["spec"])
    assert _cups(applied) == 4 and applied.rule_set == "test@1"
    bolts = sum(1 for h in drilling_plan(applied).holes if h.purpose == "cam_bolt")
    assert bolts == 2 * 2 * len(joint_positions("minifix", 592, minimum=3))
    second = service.plan(_project(applied), library, "test")
    assert second.empty and {p.status for p in second.proposals} == {"same"}
    assert sum(1 for h in drilling_plan(applied).holes if h.purpose == "cam_bolt") == bolts
    own = replace(applied, overrides=("door_1/hinges=2",))
    again = service.plan(_project(own), library, "test")
    kept = next(p for p in again.proposals if p.role == "door_1")
    assert kept.status == "kept" and _cups(Cabinet(**(again.units[0]["spec"] if again.units else asdict(own)))) == 2


def test_values_that_cannot_be_built_are_refused_and_the_rest_applied():
    rule = Rule("many", "Many hinges", "door", "hinges", conditions=(Condition("height", "gt", 0),), value=8)
    cabinet = Cabinet(height=500, door_count=1, shelf_count=1, depth=600)
    found = service.plan(_project(cabinet), _library(rule, MINIFIX), "test")
    refused = next(p for p in found.proposals if p.key == "hinges")
    assert refused.status == "refused" and refused.reason
    assert all(_cups(Cabinet(**u["spec"])) == 2 for u in found.units)        # the minifix change still goes in


def test_the_projects_own_rules_come_first():
    project_rule = replace(HINGES, id="project-hinges", steps=(Step(5000, 4), Step(None, 4)))
    own = _library(project_rule, key="mine")
    project = {**_project(Cabinet(height=1000, door_count=1)), "production_rules": service.project_text(own, "mine")}
    found = service.plan(project, _library(HINGES), "test")
    item = next(p for p in found.proposals if p.key == "hinges")
    assert item.source == "project" and item.proposed == 4 and found.stamp == "mine@1+test@1"


def test_a_broken_file_is_reported_and_never_written_over(tmp_path):
    path = service.library_path(tmp_path)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(FurnitureError):
        service.load(tmp_path)
    assert path.read_text(encoding="utf-8") == "{not json"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"format": "mobilya-production-rules", "version": 1, "rules": [{"id": "x"}]}),
                   encoding="utf-8")
    path.unlink()
    with pytest.raises(FurnitureError):
        service.import_file(tmp_path, bad)
    assert not path.exists()                                    # nothing written by a refused import


def test_import_export_and_versions(tmp_path):
    service.save(tmp_path, DEFAULT_LIBRARY)
    service.save(tmp_path, DEFAULT_LIBRARY)
    assert (tmp_path / "production_rules.json.bak").is_file()
    target = tmp_path / "kitchen.json"
    service.export_file(DEFAULT_LIBRARY, ["kitchen"], target)
    exported = Library.from_json(json.loads(target.read_text(encoding="utf-8")))
    assert [s.key for s in exported.sets] == ["kitchen"] and len(exported.rules) == 3
    assert service.import_file(tmp_path, target) == []          # already there, the same
    changed = Library(exported.rules, (changed_set(exported.sets[0], name="Kitchen 2"),))
    target.write_text(json.dumps(changed.to_json()), encoding="utf-8")
    assert service.import_file(tmp_path, target) == ["kitchen_2"]
    assert service.load(tmp_path).set("kitchen_2").version == 1 and changed.sets[0].version == 2
    edited = replace(DEFAULT_LIBRARY.rules[0], name="Other name")
    library, _ = merged(DEFAULT_LIBRARY, Library((edited,), (RuleSet("x", "X", (edited.id,)),)))
    assert library.set("x").rules[0] != edited.id                # a rule id that is taken comes in under a new one


def test_the_commands_apply_once_and_bound_parts_take_their_joint_set(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Kurallar", "code": "UK"})
    name = session.execute("cabinet_create", {"spec": asdict(Cabinet(width=800, height=1400, depth=600, door_count=2,
                                                                     shelf_count=0, plinth_height=0)),
                                              "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}})["name"]
    shelf = {"layout": {"mode": "face", "start": {"face": {"object": name, "role": "bottom", "side": "+z"}, "gap": 300}},
             "a": {"first": {"face": {"object": name, "role": "left", "side": "+x"}},
                   "second": {"face": {"object": name, "role": "right", "side": "-x"}}},
             "b": {"first": {"face": {"object": name, "role": "left", "side": "-y"}, "gap": 20},
                   "second": {"face": {"object": name, "role": "back", "side": "-y"}}}}
    session.execute("bound_create", {"spec": shelf, "label": "Raf"})
    preview = session.execute("rules_preview", {"set": "standard_board"})
    assert {p["key"] for p in preview["proposals"]} >= {"connectors", "joint_set"}
    steps = len(session.cad.transactions)
    result = session.execute("rules_apply", {"set": "standard_board"})
    assert result["changed"] and session.cad.transactions[steps] == "Apply production rules"
    model = next(m for m in session.project()["cabinets"] if m["name"] == name)
    assert Cabinet(**model["parameters"]).rule_set == "standard_board@1"
    bound = session.project()["bound"][0]
    assert bound["spec"]["joints"]["set"]["key"] == "standard"
    steps = len(session.cad.transactions)
    assert not session.execute("rules_apply", {"set": "standard_board"})["changed"]
    assert len(session.cad.transactions) == steps                  # nothing twice
    session.execute("rules_project", {"set": "kitchen"})
    assert service.project_library(session.project()).sets[0].key == "kitchen"


def test_the_dialog_builds_a_rule_previews_and_applies(tmp_path):
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.app import MobilyaApp
    from mobilya.ui.production_rules_dialog import ProductionRulesDialog, RuleDialog
    window = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=None)
    try:
        dialog = ProductionRulesDialog(window)
        assert dialog.tabs.count() == 4 and dialog.readable
        editor = RuleDialog(dialog.library, None, ["standard"])
        editor.name.setText("Uzun kapak")
        editor.kind.setCurrentIndex(editor.kind.findData("threshold"))
        editor.condition_rows[0].op.setCurrentIndex(editor.condition_rows[0].op.findData("between"))
        editor.condition_rows[0].low.setValue(1200)
        editor.condition_rows[0].high.setValue(1800)
        editor.value_widget.setValue(4)
        rule = editor.built()
        assert rule.target == "door" and rule.conditions[0].value == (1200, 1800) and rule.value == 4
        assert dialog.put_rule(rule) and dialog.library.rule(rule.id) == rule
        assert service.load(tmp_path / "data").rule(rule.id) == rule          # saved at once
        assert dialog.new_set("Benim setim") and dialog.tick_rules("benim_setim", (rule.id,))
        assert service.load(tmp_path / "data").set("benim_setim").version == 2
        window.document = "Doc"
        window.project = _project(Cabinet(height=1500, door_count=1))
        window.selected = "Cabinet0"
        dialog._fill_apply_sets()
        dialog.apply_set.setCurrentIndex(dialog.apply_set.findData("benim_setim"))
        sent = []
        window._dispatch = lambda kind, payload: sent.append((kind, payload)) or True
        plan = dialog.preview()
        assert plan.count("change") == 1 and dialog.preview_table.rowCount() == 1  # 1500 mm: 3 hinges, the rule says 4
        assert dialog.apply() and sent[0][0] == "units_change" and sent[0][1]["title"] == service.TITLE
        assert Cabinet(**sent[0][1]["units"][0]["spec"]).hinges_for("door_1") == 4
    finally:
        window.panel.close()
        window.outputs.close()
