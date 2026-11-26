"""The agent recipe (docs/AJAN_TARIFI.md): its job template, worked example and cheat sheet name only commands,
arguments, fields, choices and presets of the catalogue, and the template checks clean without FreeCAD."""
import json
import re
from pathlib import Path

import pytest

from mobilya import api
from mobilya.api.registry import get, names
from mobilya.api.runner import read_steps, run_batch
from mobilya.domain.bound.rules import DEFAULT_SETS
from mobilya.services import json_schema

DOCS = Path(__file__).resolve().parents[1] / "docs"
JOBS = ("agent_job_template.json", "agent_example_tv_unit.json")
EXPORTS = ("export_cutlist_csv", "export_banding_csv", "export_drilling_pdf", "export_hole_csv", "export_labels_pdf",
           "export_drawing_pdf", "export_exploded_pdf", "export_cnc", "export_report_pdf", "export_json", "project_save")


def load(name: str) -> dict:
    return json.loads((DOCS / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", JOBS)
def test_every_step_is_a_catalogue_command_with_valid_arguments(name):
    job = load(name)
    steps, stop = read_steps(job)
    assert stop and job["format"] == "mobilya-batch"
    commands = [step["command"] for step in steps]
    assert commands[0] == "project_new" and commands[-1] == "project_save"
    assert set(EXPORTS) | {"checks_run", "cabinet_create", "bound_create", "cabinet_explode"} <= set(commands)
    for step in steps:
        assert {key for key in step if not key.startswith("_")} <= {"command", "args"}, step
        command = get(step["command"])                       # unknown_command otherwise
        assert json_schema.errors(step.get("args") or {}, command.schema()) == [], step["command"]


@pytest.mark.parametrize("name", JOBS)
def test_the_job_checks_clean_without_freecad(name):
    report = run_batch(load(name), api.Session(), dry_run=True)
    assert report["ok"], [r for r in report["results"] if not r["ok"]]
    assert len(report["results"]) == len(load(name)["steps"])
    created = next(r for r in report["results"] if r["command"] == "cabinet_create")
    assert created["result"]["parts"]                       # the preview has the parts with their sizes


def test_the_cheat_sheet_matches_the_catalogue():
    sheet = load("agent_cheatsheet.json")
    assert len((DOCS / "agent_cheatsheet.json").read_bytes()) < 6 * 1024
    session = api.Session()
    cabinets = session.execute("templates_list", {"kind": "cabinet"})["cabinet"]
    assert set(sheet["cabinet_presets"]) == {t["key"] for t in cabinets}
    solids = {t["key"] for t in session.execute("templates_list", {"kind": "solid"})["solid"]}
    assert set(sheet["solid_presets"].split()) == solids
    spec = get("cabinet_create").schema()["properties"]["spec"]["properties"]
    for field, text in sheet["cabinet_spec"].items():
        schema = spec[field]
        parts = text.split("; ")
        default = schema["default"]
        assert parts[1] == ("[]" if default == [] else str(default).lower() if isinstance(default, bool)
                            else str(default)), field
        if "enum" in schema:
            assert parts[2] == "|".join(map(str, schema["enum"])), field
        elif "maximum" in schema:
            assert parts[2] == f"{schema.get('minimum', 0)}-{schema['maximum']}", field
    solid_spec = get("solid_create").schema()["properties"]["spec"]["properties"]
    assert all(str(solid_spec[f]["default"]) == t.split("; ")[1] for f, t in sheet["solid_spec"].items())
    bound = get("bound_create").schema()["properties"]["spec"]["properties"]
    assert sheet["bound_layout_mode"] == "|".join(bound["layout"]["properties"]["mode"]["enum"])
    assert {key.split(" ")[0] for key in sheet["joint_sets"].split("|")} == {s.key for s in DEFAULT_SETS}
    for command, text in sheet["exports"].items():
        if command.startswith("_"):
            continue
        properties = get(command).schema()["properties"]
        for piece in text.split("; "):
            argument, *values = piece.split(" ")
            assert argument in properties, (command, argument)
            schema = properties[argument]
            choices = schema.get("enum") or schema.get("items", {}).get("enum")
            if choices:
                assert values == ["|".join(choices)], (command, argument)


def test_the_recipe_names_only_catalogue_commands_and_fields():
    text = (DOCS / "AJAN_TARIFI.md").read_text(encoding="utf-8")
    known = set(names())
    named = set(re.findall(r"`((?:export|cabinet|bound|solid|project|templates|checks)_[a-z_]+)`", text))
    assert named and named <= known, named - known
    spec = get("cabinet_create").schema()["properties"]["spec"]["properties"]
    table = re.findall(r"^\| [^|`]+ \| (`[^|]+) \|$", text, re.M)               # the form -> spec table
    fields = {word for row in table for word in re.findall(r"`([a-z_0-9]+)", row)}
    values = {str(v) for f in fields & set(spec) for v in spec[f].get("enum", ())}
    assert {"width", "door_style", "frame_joint", "front_gap", "handle_type", "shelf_support"} <= fields
    assert fields <= set(spec) | values | {"spec", "fixed"}, fields - set(spec) - values


def test_the_report_reaches_a_turkish_code_page_pipe(tmp_path, monkeypatch, capsys):
    """A Turkish Windows pipe (cp1254) cannot show "▸": the report still prints, as escaped JSON, and the exit code
    says whether the steps succeeded, not whether the console could show them."""
    import io
    import sys
    from mobilya.api import runner
    job = tmp_path / "is.json"
    job.write_text(json.dumps({"format": "mobilya-batch", "steps": [{"command": "commands_list"}]}), encoding="utf-8")
    monkeypatch.setattr(runner, "run_file", lambda path, dry_run: {"ok": True, "results": [{"note": "a ▸ b"}]})
    with capsys.disabled():
        stream = io.TextIOWrapper(io.BytesIO(), encoding="cp1254")
        monkeypatch.setattr(sys, "stdout", stream)
        assert runner.main([str(job), "--out", str(tmp_path / "rapor.json")]) == 0
        stream.flush()
        printed = stream.buffer.getvalue().decode("cp1254")
    assert json.loads(printed)["results"][0]["note"] == "a ▸ b"
    assert json.loads((tmp_path / "rapor.json").read_text(encoding="utf-8"))["ok"]
