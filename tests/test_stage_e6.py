"""Stage E6: documented JSON export of the whole project, its JSON Schema, and the import."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import json

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.production import cabinet_codes
from mobilya.errors import FurnitureError
from mobilya.services import json_schema
from mobilya.services.materials import load_catalog
from mobilya.services.project import analyze
from mobilya.services.project_json import (
    SCHEMA_PATH, comparable, export_data, load_schema, read_project, validation_errors, write_json,
)
from tests.helpers import ROOT_CATALOG, model_at


@pytest.fixture
def english():
    """Validator problems are translated; these assertions read the English wording."""
    from mobilya import i18n
    i18n.set_language("en")
    yield
    i18n.set_language("tr")


def project():
    base = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)
    # (A cabinet under a sink has rails instead of a top: no partition and no back in a groove there.)
    cabinets = [dict(model_at(Cabinet(width=600, door_count=1, partition_count=1, bay_widths=(300,), back_type="groove",
                                      **base), 0, label="Alt 1"), name="Cabinet"),
                dict(model_at(Cabinet(width=800, door_count=2, cutout="sink", **base), 600, label="Eviye"),
                     name="Cabinet002")]
    return {"label": "Mutfak", "code": "AK", "cabinets": cabinets}


def data():
    proj = project()
    catalog = load_catalog(ROOT_CATALOG)
    return export_data(proj, analyze(proj["cabinets"], catalog, project_code="AK"), catalog)


def test_export_is_complete_and_matches_the_schema():
    exported = data()
    assert validation_errors(exported) == []
    assert exported["project"] == {"label": "Mutfak", "code": "AK", "currency": "TL"}
    first, second = exported["cabinets"]
    assert (first["id"], second["id"]) == ("AK-D1", "AK-D3")          # D3: the name Cabinet002, not list order
    spec = Cabinet(**project()["cabinets"][1]["parameters"])
    assert len(second["parts"]) == len(spec.parts())
    assert sum(len(p["holes"]) for p in second["parts"]) == len(drilling_plan(spec).holes)
    spec = Cabinet(**project()["cabinets"][0]["parameters"])
    assert first["parameters"]["bay_widths"] == [300]
    assert sum(len(p["grooves"]) for p in first["parts"]) == len(drilling_plan(spec).grooves) > 0
    door = next(p for p in second["parts"] if p["role"] == "door_1")
    assert door["id"] == "AK-D3-501" and door["edges"] == {"L1": 2.0, "L2": 2.0, "W1": 2.0, "W2": 2.0}
    assert door["cut_length"] == door["length"] - 4
    assert [w["id"] for w in exported["worktops"]] == ["AK-WT-01"] and exported["worktops"][0]["cutouts"]
    assert "solid_pieces" not in exported and exported["schema_version"] == "1.2"
    assert exported["hardware"] and exported["cost"]["lines"]


def test_export_also_passes_an_independent_validator():
    jsonschema = pytest.importorskip("jsonschema", reason="only in the development environment")
    schema = load_schema()
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(json.loads(json.dumps(data())), schema)


def test_validator_reports_problems(english):
    exported = data()
    bad = json.loads(json.dumps(exported))
    del bad["cabinets"][0]["parts"][0]["edges"]["L1"]
    bad["cabinets"][0]["parts"][1]["grain"] = "diagonal"
    bad["project"]["code"] = "ak-1"
    bad["surprise"] = True
    problems = validation_errors(bad)
    assert any("missing 'L1'" in p for p in problems)
    assert any("grain" in p for p in problems) and any("code" in p for p in problems)
    assert any("unexpected 'surprise'" in p for p in problems)
    with pytest.raises(ValueError):
        json_schema.errors({}, {"if": {"type": "object"}})


def test_write_is_checked_and_never_overwrites(tmp_path):
    target = tmp_path / "proje.json"
    write_json(data(), target)
    assert json.loads(target.read_text(encoding="utf-8"))["format"] == "mobilya-project"
    with pytest.raises(FurnitureError, match="zaten var"):
        write_json(data(), target)
    broken = data()
    broken["units"] = "inch"
    with pytest.raises(FurnitureError, match="şema"):
        write_json(broken, tmp_path / "bozuk.json")


def test_read_project_rebuilds_the_specifications_in_id_order(tmp_path):
    target = tmp_path / "proje.json"
    write_json(data(), target)
    imported = read_project(target)
    assert imported.label == "Mutfak" and imported.code == "AK"
    assert [(i.kind, i.order) for i in imported.items] == [("cabinet", 1), ("cabinet", 3)]
    assert Cabinet(**imported.items[1].parameters) == Cabinet(**project()["cabinets"][1]["parameters"])
    assert imported.items[1].placement["x"] == 600
    assert cabinet_codes(["Cabinet", "Cabinet001"], {"Cabinet001": 3}) == {"Cabinet": "D1", "Cabinet001": "D3"}


def test_read_project_explains_bad_files(tmp_path):
    with pytest.raises(FurnitureError):
        read_project("{not json")
    with pytest.raises(FurnitureError):
        read_project({"format": "other"})
    newer = data()
    newer["schema_version"] = "2.0"
    with pytest.raises(FurnitureError, match="2.0"):
        read_project(newer)
    unknown = data()
    unknown["cabinets"][0]["parameters"]["laser"] = 1
    with pytest.raises(FurnitureError, match="laser"):
        read_project(unknown)
    impossible = data()
    impossible["cabinets"][0]["parameters"]["width"] = 10
    with pytest.raises(FurnitureError):
        read_project(impossible)


def test_comparable_ignores_the_date_and_document_names():
    a, b = data(), data()
    b["created"] = "2030-01-01T00:00:00"
    b["cabinets"][0]["name"] = "Cabinet005"
    assert comparable(a) == comparable(b)


def test_schema_file_is_in_the_package_and_documented():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema") and schema["description"]
    assert all("description" in schema["$defs"][key] for key in ("hole", "edges", "parameters", "placement"))


# ---------------------------------------------------------------------- interface
@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


def test_production_tab_exports_project_data(qt_app, tmp_path):
    from tests.test_stage_e1 import close, load, make_window
    window = make_window(tmp_path)
    try:
        production = window.production
        assert not production.json_export_button.isEnabled() and not production.json_import_button.isEnabled()
        load(window)
        assert production.json_export_button.isEnabled()
        production.export_json_path(tmp_path / "proje.json")
        exported = json.loads((tmp_path / "proje.json").read_text(encoding="utf-8"))
        assert validation_errors(exported) == [] and exported["project"]["code"] == "AK"
        assert exported["cost"]["labour"] and exported["cost"]["quote"]["items"]
    finally:
        close(window)


def test_an_older_file_with_solid_wood_pieces_still_opens_without_them(tmp_path):
    """November 2026: solid-wood furniture left the program; a 1.1 file's pieces are valid and left out."""
    older = data()
    older["schema_version"] = "1.1"
    size = {"length": 720.0, "width": 60.0, "thickness": 60.0}
    older["solid_pieces"] = [{"id": "AK-S1", "name": "SolidPiece", "label": "Masa",
                              "placement": {"x": 0, "y": -1500, "z": 0, "rotation": 0},
                              "parameters": {"kind": "table"}, "joints": [], "hardware": [],
                              "parts": [{"id": "AK-S1-01", "role": "leg_fl", "name": "Ayak", "group": "leg",
                                         "species": "Meşe", "quantity": 1, "net": size, "rough": size,
                                         "grain": "length", "note": ""}]}]
    assert not validation_errors(older)
    target = tmp_path / "eski.json"
    write_json(older, target)
    imported = read_project(target)
    assert [(i.kind, i.order) for i in imported.items] == [("cabinet", 1), ("cabinet", 3)]
