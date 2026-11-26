"""The command layer (mobilya.api) in plain pytest: catalogue, schemas, validation, dry runs, exports, batch, stdio.

The model changes run against an in-memory adapter that records each transaction; the real FreeCAD side
(one Undo step per command, save/reopen, a batch builds the panel's model) is in test_api_integration.py.
"""
from dataclasses import asdict, fields
import io
import json
from pathlib import Path
import subprocess
import sys

import pytest

from mobilya import api
from mobilya.api import files, registry, schemas
from mobilya.api.stdio import Permissions, handle, serve
from mobilya.domain import cabinet as cab
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.domain.room import preset
from mobilya.domain.solid.model import SolidFurniture
from mobilya.i18n import tr
from mobilya.services import json_schema
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

ROOT = Path(__file__).resolve().parents[1]
# Inside FreeCAD sys.executable is FreeCAD itself: the command-line checks need a plain Python.
PLAIN_PYTHON = pytest.mark.skipif("FreeCAD" in sys.modules, reason="runs the API with a plain Python")


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path / "out", tmp_path / "data")


@pytest.fixture
def cad():
    return ApiCad()


@pytest.fixture
def session(cad, settings):
    """A project with two base cabinets in a run, a table and a one-wall room."""
    session = api.Session(cad, None, settings)
    session.execute("project_new", {"label": "Mutfak", "code": "T1"})
    session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1"})
    session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 2"})
    session.execute("solid_create", {"preset": "dining_table_4"})
    session.execute("bound_create", {"spec": bound_shelf("Cabinet"), "label": "Raf"})     # stage BP1
    session.execute("panel_model_save", {"model": {"key": "usta_18", "name": "Usta 18 mm", "material": "Suntalam",
                                                   "thickness": 18}})
    session.execute("joint_set_save", {"set": {"key": "usta_kural", "name": "Usta kuralı", "shelf": "minifix"}})
    session.execute("operation_template_save", {"template": "Arka kanal",           # October 2026
                                                "operations": "groove face=B edge=L2 at=16 width=8 depth=10"})
    session.execute("own_template_save", {"name": "Raflı alt dolap", "key": "rafli_dolap",      # stage BP5
                                          "objects": ["Cabinet"]})
    session.execute("face_box_create", {"size": {"width": 900, "height": 2000, "depth": 550},
                                        "placement": {"x": 6000, "y": 0, "z": 0, "rotation": 0}})
    session.execute("canvas_create", {"size": {"width": 1800, "height": 600, "depth": 450},     # the canvas
                                      "panels": ["left", "right"], "placement": {"x": 9000, "y": 0, "z": 0,
                                                                                 "rotation": 0}})
    session.execute("canvas_split", {"name": "Canvas", "space": "S1", "axis": "x", "rule": "from_low", "value": 600,
                                     "kind": "shared"})
    cad.transactions.clear()
    return session



def SHEETS(cabinet: str) -> dict:  # noqa: N802 - a constant-like maker
    """A sheet with a front view, a section from it and a detail of the section (November 2026)."""
    return {"sheets": [{"id": "P1", "name": "Pafta 1", "paper": "A3", "orientation": "landscape", "views": [
        {"id": "V1", "kind": "front", "cabinet": cabinet, "x": 80, "y": 130, "scale": 0.1},
        {"id": "V2", "kind": "section", "cabinet": cabinet, "x": 170, "y": 130, "scale": 0.1, "source": "V1",
         "axis": "X", "at": 300, "look": -1, "label": "A"},
        {"id": "V3", "kind": "detail", "cabinet": cabinet, "x": 300, "y": 120, "scale": 1, "source": "V2",
         "centre": [20, 60], "radius": 50, "label": "B"}]}]}

def bound_shelf(cabinet: str, gap: float = 150) -> dict:
    """Stage BP1: a bound shelf on a cabinet's bottom, between its sides, from its front to its back."""
    face = lambda role, side, g=0.0: {"face": {"object": cabinet, "role": role, "side": side}, "gap": g}  # noqa: E731
    return {"layout": {"mode": "face", "start": face("bottom", "+z", gap)},
            "a": {"first": face("left", "+x"), "second": face("right", "-x")},
            "b": {"first": face("left", "-y", 20), "second": face("back", "-y")}}


def first(session, what="cabinets"):
    return (session.cabinets() if what == "cabinets" else session.solids())[0]["name"]


def library_file(tmp_path) -> Path:
    """Stage F: a supplier's library file with one system of its own."""
    from dataclasses import replace
    from mobilya.domain import suppliers
    system = replace(suppliers.shipped("hinge")["samet_master_110_48"], key="usta_own_hinge_1", brand="Usta")
    path = tmp_path / "supplier.json"
    if not path.exists():
        path.write_text(json.dumps(suppliers.Library("Usta", (system,)).to_json()), encoding="utf-8")
    return path


def joint_set_file(tmp_path) -> Path:
    """Stage BP3: a joint rule file of a workshop."""
    path = tmp_path / "joint_sets_in.json"
    if not path.exists():
        path.write_text(json.dumps({"format": "mobilya-joint-sets", "version": 1, "sets": [
            {"key": "kavela", "name": "Kavela 128", "shelf": {"kind": "dowel", "spacing": 128}, "partition": "dowel",
             "back": "groove", "shelf_wall": "wall_cleat", "wall": "wall_bracket"}]}), encoding="utf-8")
    return path


def own_template_file(session, tmp_path) -> Path:
    """Stage BP5: a template file of another workshop (the session's template under another key and name)."""
    from dataclasses import replace
    from mobilya.domain.bound import templates
    from mobilya.services import own_templates
    path = tmp_path / "own_templates_in.json"
    if not path.exists():
        found = own_templates.get(session.settings.data_dir, "rafli_dolap")
        path.write_text(json.dumps(templates.library_data([replace(found, key="komsu_dolap", name="Komşu dolap")])),
                        encoding="utf-8")
    return path


def panel_model_file(tmp_path) -> Path:
    """Stage BP1: a panel model file of a workshop."""
    path = tmp_path / "panel_models_in.json"
    if not path.exists():
        path.write_text(json.dumps({"format": "mobilya-panel-models", "version": 1, "models": [
            {"key": "ceviz_18", "name": "Ceviz 18 mm", "material": "MDF Lam", "thickness": 18, "band": 2,
             "edges": [True, True, False, False], "grain": "length", "reference": "far"}]}), encoding="utf-8")
    return path


# Valid arguments for every command, run against the session above. A new command must be added here.
def examples(session, tmp_path) -> dict:
    cabinet = first(session)
    piece = first(session, "solids")
    out = tmp_path / "exports"
    return {
        "appliance_add": {"appliance": "dishwasher_60_integrated"},
        "bound_create": {"spec": {**bound_shelf(cabinet, 250), "corners": {"a2": "square"}},   # BP4: corners
                         "label": "İkinci raf"},
        "bound_delete": {"name": "BoundPart"},
        "bound_describe": {},
        "bound_faces": {"object": cabinet},
        "bound_nearest": {"point": [300, 280, 400], "frame": cabinet},
        "bound_space": {"point": [18, 300, 400], "object": cabinet, "role": "left", "kind": "partition"},   # BP2
        "bound_rebuild": {},
        "bound_update": {"name": "BoundPart", "spec": {"thickness": 16}},
        "bound_joints": {},                                                      # stage BP3
        "bound_joints_reset": {"name": "BoundPart", "to": "default"},
        "bound_joints_set": {"name": "BoundPart", "set": "standard", "faces": {"a2": "minifix"}},
        "joint_set_delete": {"key": "usta_kural"},
        "own_template_create": {"key": "rafli_dolap", "values": {"width": 700}},               # stage BP5
        "own_template_delete": {"key": "rafli_dolap"},
        "own_template_describe": {"key": "rafli_dolap", "values": {"height": 900}},
        "own_template_duplicate": {"key": "rafli_dolap"},
        "own_template_export": {"path": str(out / "own_templates.json")},
        "own_template_import": {"path": str(own_template_file(session, tmp_path))},
        "own_template_list": {},
        "own_template_rename": {"key": "rafli_dolap", "name": "Raflı alt dolap (eski)"},
        "own_template_save": {"name": "Raflı alt dolap 2", "objects": ["Cabinet"], "parameters": [{"key": "p1_start_gap"}]},
        "face_box_create": {"size": {"width": 1200, "height": 2400, "depth": 600}},
        "face_box_adopt": {"object": "Box", "mode": "inner"},
        "face_box_parts": {"name": "FaceBox"},
        "rules_list": {},
        "rules_preview": {"set": "standard_board"},
        "rules_apply": {"set": "standard_board"},
        "rules_project": {"set": "kitchen"},
        "face_box_delete": {"name": "FaceBox"},
        "face_box_update": {"name": "FaceBox", "size": {"width": 1000, "height": 2000, "depth": 550}},
        "joint_set_export": {"path": str(out / "joint_sets.json"), "keys": ["standard"]},
        "joint_set_import": {"path": str(joint_set_file(tmp_path))},
        "joint_set_list": {},
        "joint_set_save": {"set": {"key": "atolye", "name": "Atölye", "shelf": "minifix",
                                   "partition": {"kind": "dowel", "spacing": 128}}},
        "canvas_create": {"size": {"width": 1200, "height": 720, "depth": 560}, "panels": ["left", "right"]},
        "canvas_delete": {"name": "Canvas"},
        "canvas_describe": {"name": "Canvas"},
        "canvas_divider": {"name": "Canvas", "divider": "D1", "kind": "reference"},
        "canvas_function": {"name": "Canvas", "space": "S3", "function": "shelves", "shelves": 2},
        "canvas_fronts": {"name": "Canvas", "fit": "inset", "gap": 2, "handle": "knob"},
        "canvas_top": {"name": "Canvas", "top": [[0, 400], [1800, 600]]},                  # canvas phase 4
        "canvas_plinth": {"name": "Canvas", "plinth": 0},
        "canvas_grow": {"name": "Canvas", "space": "S3", "side": "right", "size": 400},          # the arms
        "canvas_remove": {"name": "Canvas", "space": "S3"},
        "canvas_align": {"name": "Canvas", "board": "S7:bottom", "to": "D4", "join": True},   # joined boards
        "canvas_separate": {"name": "Canvas", "board": "S7:bottom"},
        "canvas_duplicate": {"name": "Canvas"},
        "canvas_import": {"sources": [cabinet]},                       # no bottom panel here
        "canvas_template_list": {},
        "canvas_template_save": {"name": "Canvas", "template": "Atölye dolabı"},
        "canvas_template_create": {"template": "wardrobe", "size": {"width": 2400}},
        "canvas_template_delete": {"template": "atolye_dolabi"},
        "canvas_merge": {"name": "Canvas", "divider": "D1"},
        "canvas_move": {"name": "Canvas", "divider": "D1", "value": 700},
        "canvas_push": {"name": "Canvas", "item": "right", "by": 300},
        "render_options": {},
        "materials_list": {},
        "material_save": {"material": {"type": "Suntalam", "colour": "Sonoma Meşe", "hex": "#c9a77c", "grain": True}},
        "part_material": {"name": cabinet, "part": "sağ dikme", "material": "meşe rengi suntalam"},
        "render_image": {"light": "studio", "camera": "front", "quality": "draft"},
        "canvas_space_size": {"name": "Canvas", "space": "S2", "width": 500},
        "canvas_cover": {"name": "Canvas", "spaces": ["S2", "S3"], "fronts": 2},
        "canvas_uncover": {"name": "Canvas", "space": "S2"},
        "canvas_outer": {"name": "Canvas", "side": "back", "thickness": 8},
        "canvas_resize": {"name": "Canvas", "size": {"width": 2000}},
        "canvas_split": {"name": "Canvas", "space": "S2", "axis": "z", "kind": "shared"},
        "canvas_split_equal": {"name": "Canvas", "space": "S3", "axis": "x", "count": 2, "kind": "shared"},
        "canvas_edge": {"name": "Canvas", "space": "S3", "side": "top"},
        "canvas_space": {"name": "Canvas", "space": "S3", "depth": 300, "min_width": 400},
        "operation_template_delete": {"template": "Arka kanal"},
        "operation_template_list": {},
        "operation_template_save": {"template": "Lamba", "operations": "rabbet face=A edge=S1 width=10 depth=9"},
        "part_operations": {"name": cabinet, "roles": ["shelf_01"], "template": "Arka kanal"},
        "panel_model_delete": {"key": "usta_18"},
        "panel_model_export": {"path": str(out / "panel_models.json"), "keys": ["suntalam_18"]},
        "panel_model_import": {"path": str(panel_model_file(tmp_path))},
        "panel_model_list": {},
        "panel_model_save": {"model": {"key": "mese_18", "name": "Meşe 18 mm", "material": "MDF Lam",
                                       "thickness": 18}},
        "cabinet_create": {"preset": "kitchen_drawer_base", "spec": {"width": 450}},
        "cabinet_delete": {"name": cabinet},
        "cabinet_duplicate": {"name": cabinet},
        "cabinet_move": {"name": cabinet, "placement": {"x": 2000}},
        "cabinet_update": {"name": cabinet, "spec": {"width": 800}},
        "cabinet_options": {},                                                   # November 2026: spoken sentences
        "door_place": {"name": cabinet, "replace_front_doors": True, "hinge_side": "left"},
        "checks_run": {},
        "commands_list": {},
        "export_appliance_csv": {"path": str(out / "appliances.csv")},
        "export_banding_csv": {"path": str(out / "banding.csv")},
        "export_cnc": {"folder": str(out / "cnc")},
        "export_cutlist_csv": {"path": str(out / "cut.csv")},
        "export_drawing_pdf": {"path": str(out / "drawing.pdf")},
        "export_drilling_pdf": {"path": str(out / "drilling.pdf")},
        "export_exploded_pdf": {"path": str(out / "exploded.pdf")},
        "export_sheets_pdf": {"path": str(out / "sheets.pdf")},
        "export_hole_csv": {"path": str(out / "holes.csv")},
        "export_json": {"path": str(out / "project.json")},
        "export_labels_pdf": {"path": str(out / "labels.pdf")},
        "export_quote_pdf": {"path": str(out / "quote.pdf"), "customer": "Ayşe Yılmaz"},
        "export_report_pdf": {"path": str(out / "report.pdf")},
        "export_room_pdf": {"path": str(out / "room.pdf")},
        "export_installation_pdf": {"path": str(out / "installation.pdf")},
        "export_solid_drawing_pdf": {"path": str(out / "solid.pdf")},
        "export_board_plan_pdf": {"path": str(out / "boards.pdf")}, "solid_board_plan": {},
        "export_step": {"path": str(out / "model.step")},
        "export_stock_csv": {"path": str(out / "stock.csv")},
        "export_techdraw": {"drawing": "cabinet", "name": cabinet},
        "hardware_choose": {"name": cabinet, "hinge": "blum_clip_top_blumotion_110_inserta"},
        "hardware_describe": {"key": "samet_master_110_48"},
        "hardware_export": {"path": str(out / "hardware.json"), "keys": ["samet_master_110_48"]},
        "hardware_import": {"path": str(library_file(tmp_path))},
        "hardware_list": {"kind": "hinge"},
        "kitchen_create": {"template": "straight_36"},
        "kitchen_fit": {},
        "material_libraries": {"code": "tr"},
        "model_redo": {},
        "model_undo": {},
        "cabinet_rebuild": {"name": cabinet},
        "cabinet_explode": {"name": cabinet, "settings": {"factor": 0.8, "parts": {"top": {"mode": "xyz", "z": 300}}}},
        "drawing_sheets": {"sheets": SHEETS(cabinet)},
        "part_adjustable": {"name": cabinet, "role": "shelf_01"},
        "part_describe": {"name": cabinet, "roles": ["shelf_01", "door_1::handle"]},
        "part_native_edits": {"name": cabinet},
        "part_step": {"name": cabinet, "roles": ["shelf_01"], "key": "height", "direction": 1},
        "part_change": {"name": cabinet, "changes": [{"role": "door_1", "key": "handle", "value": "knob"}]},
        "part_exceptions": {"name": cabinet},
        "part_shape_sketch": {"name": cabinet, "role": "left"},       # November 2026: a board's shape, Sketcher
        "part_shape_take": {"name": cabinet, "role": "left"},
        "part_reset": {"name": cabinet, "role": "door_1"},
        "project_describe": {},
        "project_list": {},
        "project_new": {"label": "Yeni"},
        "project_open": {"path": str(tmp_path / "old.FCStd")},
        "project_save": {"path": str(out / "project.FCStd")},
        "project_select": {"document": session.document},
        "project_set_code": {"code": "K9"},
        "kitchen_module": {"wall": 1, "module": "drawers", "wall_unit": True},
        "kitchen_plan": {"wall": 1, "seed": 2},
        "room_create": {"shape": "single", "wall_lengths": [3600]},
        "room_delete": {},
        "room_update": {"wall_lengths": [3800], "slopes": [{"wall": 1, "knee": 1200, "angle": 40}]},   # BP4
        "solid_create": {"preset": "dining_bench"},
        "solid_delete": {"name": piece},
        "solid_update": {"name": piece, "spec": {"length": 1500}},
        "templates_list": {"kind": "all"},
        "units_change": {"units": [{"name": cabinet, "spec": {"door_count": 2}}], "title": "Change kitchen units"},
        "view_fronts": {"visible": False},
        "view_xray": {"on": True},
        "assembly_note": {"name": cabinet, "page": "cover", "text": "Kutuyu açınca parçaları sayın."},
    }


# ---------------------------------------------------------------------------------------------- catalogue
def test_every_command_has_an_example_and_texts_in_both_languages(session, tmp_path):
    assert set(api.names()) == set(examples(session, tmp_path))
    catalogue = api.catalogue()
    assert catalogue["format"] == "mobilya-commands" and catalogue["languages"] == ["en", "tr"]
    for item in catalogue["commands"]:
        command = api.get(item["name"])
        assert item["summary"] == command.summary and item["description"] == command.description
        turkish = item["translations"]["tr"]
        assert turkish["summary"] != item["summary"] and turkish["description"] != item["description"], item["name"]
        assert set(turkish["arguments"]) == set(item["input_schema"]["properties"])
        assert item["access"] in registry.ACCESS
        assert len(item["name"]) <= 64 and item["name"].replace("_", "").isalnum()
        if item["access"] != registry.READ:
            assert item["input_schema"]["properties"].get("dry_run", {}).get("type") == "boolean" or not command.dry_run


def test_every_schema_is_valid_json_schema():
    jsonschema = pytest.importorskip("jsonschema", reason="only in the development environment")
    for item in api.catalogue()["commands"]:
        jsonschema.Draft202012Validator.check_schema(item["input_schema"])
        json_schema.errors({}, item["input_schema"])          # only keywords the own validator knows
        for example in item["examples"]:
            assert not json_schema.errors(example, item["input_schema"]), (item["name"], example)


def test_the_cabinet_schema_is_generated_from_the_domain():
    properties = schemas.cabinet_properties()
    defaults = Cabinet()
    assert set(properties) == {f.name for f in fields(Cabinet)}
    for name, schema in properties.items():
        value = getattr(defaults, name)
        assert schema["default"] == (list(value) if isinstance(value, tuple) else value)
        assert schema["description"]
    assert properties["connector"]["enum"] == [*cab.CONNECTOR_CHOICES, "own"]            # own: the workshop's connector
    assert properties["hinge_angle"]["enum"] == list(cab.HINGE_ANGLES)
    assert properties["door_count"]["maximum"] == cab.MAX_DOORS
    assert properties["width"]["x-unit"] == "mm" and properties["width"]["exclusiveMinimum"] == 0
    assert properties["plinth_height"]["minimum"] == 0
    assert properties["bay_widths"]["type"] == ["array", "string"]
    assert "(mm)" in properties["width"]["description"]
    solid = schemas.solid_properties()
    assert set(solid) == {f.name for f in fields(SolidFurniture)}
    assert solid["kind"]["enum"] == ["table", "coffee_table", "bench", "chair", "trestle"]


def test_every_template_value_passes_its_own_schema():
    spec = schemas.cabinet_spec_schema()
    for preset_ in PRESETS_BY_KEY.values():
        assert not json_schema.errors(registry.plain(asdict(preset_.cabinet())), spec), preset_.key
    room = schemas.room_schema()
    assert not json_schema.errors(registry.plain(preset("u").to_json()), room)


@PLAIN_PYTHON
def test_the_catalogue_file_and_the_command_line(tmp_path):
    target = tmp_path / "commands.json"
    result = subprocess.run([sys.executable, "-m", "mobilya.api", "--catalogue", str(target)], cwd=ROOT,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    data = json.loads(target.read_text(encoding="utf-8"))
    names = [c["name"] for c in data["commands"]]
    assert names == sorted(api.names())
    create = next(c for c in data["commands"] if c["name"] == "cabinet_create")
    assert create["access"] == "model" and create["undo_steps"] == 1
    assert create["input_schema"]["properties"]["spec"]["properties"]["width"]["x-unit"] == "mm"
    assert create["translations"]["tr"]["summary"] == "Dolap oluştur"


@PLAIN_PYTHON
def test_the_api_core_needs_neither_freecad_nor_qt():
    code = ("import sys, mobilya.api as a; a.names(); a.catalogue(); "
            "s = a.Session(); s.execute('cabinet_create', {'preset': 'bookcase'}, dry_run=True); "
            "s.execute('templates_list'); "
            "print(sorted(m for m in sys.modules if m.startswith(('PySide', 'FreeCAD', 'mobilya.ui', 'mobilya.cad'))))")
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


# ---------------------------------------------------------------------------------------------- validation
def test_the_domain_refuses_with_its_own_translated_message(settings):
    session = api.Session(settings=settings)
    for spec, message in (({"door_count": 9}, tr("The number of doors must be a whole number from 0 to {maximum}.",
                                                   maximum=cab.MAX_DOORS)),
                          ({"width": "geniş"}, tr("{name}: a positive, finite value in mm is required.", name="width")),
                          ({"handle_spacing": 100}, tr("The handle hole spacing must be 0 (knob) or a multiple of 32 "
                                                       "between 64 and 1216 mm.")),
                          ({"colour": "red"}, tr("{what}: unknown parameters {names}.", what=tr("Cabinet"),
                                                 names="colour"))):
        answer = session.run("cabinet_create", {"spec": spec}, dry_run=True)
        assert answer == {"ok": False, "command": "cabinet_create", "code": "refused", "error": message}
    answer = session.run("cabinet_create", {"label": "x" * 81}, dry_run=True)
    assert answer["error"] == tr("A cabinet name must have 1–{maximum} characters.", maximum=80)
    answer = session.run("solid_create", {"spec": {"kind": "sofa"}}, dry_run=True)
    assert answer["error"] == tr("The furniture type must be a table, coffee table, bench, chair or trestle table.")


def test_the_schema_refuses_what_the_domain_does_not_see(settings):
    session = api.Session(settings=settings)
    answer = session.run("cabinet_create", {"colour": "red"}, dry_run=True)
    assert answer["code"] == "invalid_arguments" and "colour" in answer["error"]
    assert session.run("templates_list", {"kind": "sofa"})["code"] == "invalid_arguments"
    assert session.run("cabinet_create", "width=800")["code"] == "invalid_arguments"
    assert session.run("no_such_command")["code"] == "unknown_command"
    assert session.run("cabinet_create", {"preset": "nope"}, dry_run=True)["code"] in ("invalid_arguments",
                                                                                      "not_found")


def test_without_freecad_only_reading_and_previews_work(settings):
    session = api.Session(settings=settings)
    assert session.run("templates_list")["ok"]
    assert session.run("kitchen_create", {"template": "galley_30"}, dry_run=True)["ok"]
    assert session.run("cabinet_create", {"preset": "bookcase"})["code"] == "no_freecad"
    assert session.run("project_describe")["code"] == "no_freecad"
    assert session.run("project_new", {}, dry_run=True)["code"] == "invalid_arguments"   # cannot be previewed


# ---------------------------------------------------------------------------------------------- dry runs
def test_every_dry_run_leaves_the_model_and_the_disk_alone(session, cad, tmp_path):
    (tmp_path / "old.FCStd").write_text("x", encoding="utf-8")
    session.execute("room_create", {"shape": "single", "wall_lengths": [3600]})
    session.execute("drawing_sheets", examples(session, tmp_path)["drawing_sheets"])   # what its PDF draws
    cad.transactions.clear()
    before = json.dumps(cad.documents, sort_keys=True, default=str)
    for name, args in examples(session, tmp_path).items():
        command = api.get(name)
        if command.access == registry.READ or not command.dry_run:
            continue
        if name == "room_create":
            args = {"shape": "l"}
        if name in ("canvas_remove", "canvas_align", "canvas_separate", "canvas_uncover"):
            continue                    # an arm, boards to join: the fixture has none (tests/test_canvas_arms.py,
            #                             tests/test_canvas_joins.py)
        answer = session.run(name, args, dry_run=True)
        assert answer["ok"], (name, answer)
        assert answer["dry_run"] is True
    assert cad.transactions == []
    assert json.dumps(cad.documents, sort_keys=True, default=str) == before
    assert not (tmp_path / "exports").exists()


def test_a_cabinet_preview_lists_parts_ids_warnings_and_the_place_in_the_run(session):
    result = session.execute("cabinet_create", {"preset": "kitchen_base", "spec": {"width": 1200, "shelf_count": 3}},
                             dry_run=True)
    assert result["unit_id"] == "T1-D3"
    assert result["placement"] == {"x": 1200.0, "y": 0.0, "z": 0.0, "rotation": 0.0}   # after the two cabinets
    assert result["label"] == f"{tr('Kitchen base cabinet')} 1"
    parts = {p["role"]: p for p in result["parts"]}
    # The top lies over the sides (the default since October 2026): the sides stop under it.
    assert parts["left"]["part_id"] == "T1-D3-01" and parts["left"]["size"] == [18.0, 552.0, 820.0 - 18]
    assert {w["code"] for w in result["warnings"]} >= {"shelf_span", "door_width"}
    assert result["drilling"]["holes"] > 0 and result["hardware"]
    expected = [w.message for w in __import__("mobilya.domain.checks", fromlist=["check"]).check(
        PRESETS_BY_KEY["kitchen_base"].cabinet(width=1200, shelf_count=3))]
    assert [w["message"] for w in result["warnings"]] == expected


def test_an_update_preview_shows_the_neighbours_that_move(session):
    name = first(session)
    result = session.execute("cabinet_update", {"name": name, "spec": {"width": 700}}, dry_run=True)
    assert [m["placement"]["x"] for m in result["moves"]] == [700.0]
    assert result["parameters"]["width"] == 700 and result["parameters"]["door_count"] == 1   # the rest is kept


# ---------------------------------------------------------------------------------------------- execution
def test_every_model_command_is_one_transaction(session, cad, tmp_path):
    (tmp_path / "old.FCStd").write_text("x", encoding="utf-8")
    calls = examples(session, tmp_path)
    order = ["cabinet_create", "cabinet_update", "cabinet_move", "units_change", "cabinet_duplicate",
             "solid_update", "solid_create", "room_create", "room_update", "appliance_add", "export_techdraw",
             "part_change", "part_reset", "part_step", "cabinet_rebuild", "cabinet_explode",
             "hardware_choose",
             "cabinet_delete",
             "solid_delete", "room_delete"]
    for name in order:
        before = len(cad.transactions)
        session.execute(name, calls[name])
        assert len(cad.transactions) - before == api.get(name).undo_steps == 1, name
    unchanged = {"project_set_code", "view_fronts"}
    for name in unchanged:
        before = len(cad.transactions)
        session.execute(name, calls[name])
        assert len(cad.transactions) == before


def test_fitting_a_run_to_its_wall_is_one_step(cad, settings):
    session = api.Session(cad, None, settings)
    session.execute("room_create", {"shape": "single", "wall_lengths": [1300]})
    session.execute("cabinet_create", {"preset": "kitchen_base"})
    session.execute("cabinet_create", {"preset": "kitchen_base"})
    assert [c["placement"]["x"] for c in session.cabinets()] == [0.0, 600.0]
    cad.transactions.clear()
    preview_ = session.execute("kitchen_fit", {}, dry_run=True)
    assert preview_["fixes"] and preview_["units"] and cad.transactions == []
    result = session.execute("kitchen_fit")
    assert cad.transactions == ["Fit run to wall"] and result["names"]
    assert not session.execute("kitchen_fit", {}, dry_run=True)["fixes"]


def test_a_wider_cabinet_moves_its_neighbour_in_the_same_step(session, cad):
    left, right = (c["name"] for c in session.cabinets())
    result = session.execute("cabinet_update", {"name": left, "spec": {"width": 700}})
    assert result["moved"] == [right] and cad.transactions == ["Resize cabinet"]
    assert session.cabinet(right)["placement"]["x"] == 700.0
    session.execute("cabinet_update", {"name": left, "spec": {"width": 600}, "keep_run": False})
    assert session.cabinet(right)["placement"]["x"] == 700.0


def test_a_kitchen_template_is_built_in_one_step_in_a_new_project(session, cad):
    old = session.document
    result = session.execute("kitchen_create", {"template": "l_30_23"})
    assert result["document"] != old and cad.transactions == ["Create kitchen"]
    assert len(session.cabinets()) == 13 and session.room() is not None
    described = session.execute("project_describe", {"parts": False})
    assert described["counts"]["cabinets"] == 13 and described["room"]["spec"]["shape"] == "l"
    assert "parts" not in described["cabinets"][0]


def test_describe_and_checks(session):
    described = session.execute("project_describe")
    assert described["units"] == {"length": "mm", "angle": "degree"} and described["code"] == "T1"
    assert [c["unit_id"] for c in described["cabinets"]] == ["T1-D1", "T1-D2"]
    assert described["solids"][0]["unit_id"] == "T1-S1"
    assert described["cabinets"][0]["parts"][0]["part_id"] == "T1-D1-01"
    # BP1: a bound shelf; the canvas's two sides and its shared panel are bound parts too (B2–B4)
    assert described["next_ids"] == {"cabinet": "T1-D3", "solid": "T1-S2", "bound": "T1-B5"}
    assert [(b["unit_id"], b["copies"][0]["id"]) for b in described["bound_parts"]] == [
        (f"T1-B{n}", f"T1-B{n}-01") for n in range(1, 5)]
    with_checks = session.execute("project_describe", {"checks": True})
    assert with_checks["checks"]["count"] == session.execute("checks_run")["count"]
    checks = session.execute("checks_run")
    assert set(checks) >= {"cabinets", "solids", "worktops", "kitchen", "stale", "count"}
    assert [c["name"] for c in checks["cabinets"]] == [c["name"] for c in session.cabinets()]


# ---------------------------------------------------------------------------------------------- exports
def test_an_export_never_overwrites_and_keeps_the_old_file_as_bak(session, tmp_path):
    target = tmp_path / "exports" / "holes.csv"
    first_run = session.execute("export_hole_csv", {"path": str(target)})
    assert first_run["path"] == str(target) and first_run["backup"] is None
    original = target.read_bytes()
    refused = session.run("export_hole_csv", {"path": str(target)})
    assert refused["code"] == "exists" and "overwrite" in refused["error"]
    preview = session.run("export_hole_csv", {"path": str(target), "overwrite": True}, dry_run=True)
    assert preview["result"]["exists"] and preview["result"]["backup"].endswith("holes.csv.bak")
    replaced = session.execute("export_hole_csv", {"path": str(target), "overwrite": True})
    assert replaced["backup"] == str(target.with_name("holes.csv.bak"))
    assert Path(replaced["backup"]).read_bytes() == original == target.read_bytes()
    again = session.execute("export_hole_csv", {"path": str(target), "overwrite": True})
    assert again["backup"] == str(target.with_name("holes.csv (2).bak"))


def test_a_failed_write_puts_the_old_file_back(tmp_path):
    target = tmp_path / "a.csv"
    target.write_text("old", encoding="utf-8")

    def fail(path):
        raise OSError("disk full")
    with pytest.raises(OSError):
        files.write(target, True, fail)
    assert target.read_text(encoding="utf-8") == "old" and not list(tmp_path.glob("*.bak"))


def test_relative_paths_go_to_the_output_folder_with_the_right_suffix(session, settings):
    result = session.execute("export_cutlist_csv", {"path": "orders/cut_list.txt"})
    assert Path(result["path"]) == (settings.output_dir / "orders" / "cut_list.csv").resolve()


def test_the_cut_list_equals_the_panels_export(session, tmp_path):
    from mobilya.ui.tasks import run_task
    for profile in ("generic", "optimizer", "excel"):
        ours = session.execute("export_cutlist_csv", {"path": str(tmp_path / f"api_{profile}.csv"),
                                                      "profile": profile})
        panel = run_task("export_csv", {"document": session.document, "name": first(session),
                                        "path": str(tmp_path / f"panel_{profile}.csv"), "scope": "project",
                                        "grouped": False, "profile": profile, "catalog": session.catalog},
                         session.cad)
        assert Path(ours["path"]).read_bytes() == Path(panel["path"]).read_bytes()


def test_csv_and_json_exports(session, tmp_path):
    out = tmp_path / "exports"
    session.execute("export_banding_csv", {"path": str(out / "band.csv")})
    session.execute("export_stock_csv", {"path": str(out / "stock.csv")})
    data = session.execute("export_json", {"path": str(out / "project.json")})
    assert data["valid"] and data["cabinets"] == 2 and data["solid_pieces"] == 1
    written = json.loads((out / "project.json").read_text(encoding="utf-8"))
    assert written["project"]["code"] == "T1" and written["cost"]["quote"]["total"] > 0
    cnc = session.execute("export_cnc", {"folder": str(out / "cnc"), "formats": ["dxf", "gcode"]})
    assert cnc["files"] > 0 and (out / "cnc" / "README.txt").is_file()
    assert session.run("export_cnc", {"folder": str(out / "cnc")})["code"] == "exists"


def test_pdf_exports(session, tmp_path):
    from tests.helpers import pdf_page_count
    out = tmp_path / "pdf"
    session.execute("room_create", {"shape": "single", "wall_lengths": [3600]})
    pages = {}
    cabinet = session.execute("project_describe", {})["cabinets"][0]["name"]
    session.execute("drawing_sheets", {"sheets": SHEETS(cabinet)})
    for name in ("export_drawing_pdf", "export_drilling_pdf", "export_report_pdf", "export_labels_pdf",
                 "export_solid_drawing_pdf", "export_room_pdf", "export_exploded_pdf",
                 "export_installation_pdf", "export_sheets_pdf"):
        result = session.execute(name, {"path": str(out / f"{name}.pdf")})
        pages[name] = pdf_page_count(result["path"])[0]
    assert pages["export_drawing_pdf"] > 2 and pages["export_solid_drawing_pdf"] == 1     # + a sheet per part
    assert pages["export_exploded_pdf"] == 2
    assert pages["export_sheets_pdf"] == 1            # one page per sheet
    assert all(count >= 1 for count in pages.values()), pages
    quote = session.execute("export_quote_pdf", {"path": str(out / "quote.pdf"), "customer": "Ayşe Yılmaz"})
    assert quote["number"].endswith("-0001") and pdf_page_count(quote["path"])[0] >= 1
    second = session.execute("export_quote_pdf", {"path": str(out / "quote2.pdf"), "customer": "B"})
    assert second["number"].endswith("-0002")


# ---------------------------------------------------------------------------------------------- the panel
def test_the_panel_changes_go_through_the_commands(monkeypatch, cad, settings):
    from mobilya.api.session import Session
    from mobilya.ui.tasks import run_task
    seen = []
    original = Session.execute

    def spy(self, name, args=None, dry_run=False):
        seen.append((name, self.light))
        return original(self, name, args, dry_run)
    monkeypatch.setattr(Session, "execute", spy)
    spec = asdict(PRESETS_BY_KEY["kitchen_base"].cabinet())
    result = run_task("create", {"document": None, "spec": spec, "label": "Alt",
                                 "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}}, cad)
    document, name = result["document"], result["selected"]
    run_task("update", {"document": document, "name": name, "spec": {**spec, "width": 500}, "label": "Alt",
                        "placement": {"x": 0, "y": 0, "z": 0, "rotation": 0}}, cad)
    run_task("units_change", {"document": document, "name": name, "title": "Resize cabinet",
                              "units": [{"name": name, "placement": {"x": 10, "y": 0, "z": 0, "rotation": 0}}]}, cad)
    run_task("room_create", {"document": document, "room": preset("single").to_json(), "label": "Mutfak"}, cad)
    run_task("delete", {"document": document, "name": name}, cad)
    assert seen == [("cabinet_create", True), ("cabinet_update", True), ("units_change", True),
                    ("room_create", True), ("cabinet_delete", True)]
    assert cad.transactions == ["Create cabinet", "Resize cabinet", "Resize cabinet", "Create room", "Delete cabinet"]
    with pytest.raises(api.ApiError) as refused:
        run_task("create", {"document": document, "spec": {**spec, "door_count": 9}, "label": "x"}, cad)
    assert str(refused.value) == tr("The number of doors must be a whole number from 0 to {maximum}.",
                                    maximum=cab.MAX_DOORS)


# ---------------------------------------------------------------------------------------------- batch
def test_a_batch_builds_and_exports(cad, settings, tmp_path):
    steps = {"format": "mobilya-batch", "steps": [
        {"command": "project_new", "args": {"label": "Sipariş 42", "code": "S42"}},
        {"command": "cabinet_create", "args": {"preset": "kitchen_base", "spec": {"width": 450}}, "repeat": 3},
        {"command": "cabinet_create", "args": {"preset": "kitchen_wall"}, "repeat": 2},
        {"command": "export_cutlist_csv", "args": {"path": str(tmp_path / "cut.csv")}}]}
    report = api.run_batch(steps, api.Session(cad, None, settings))
    assert report["ok"] and len(report["results"]) == 7
    session = api.Session(cad, report["document"], settings)
    assert [c["placement"]["x"] for c in session.cabinets()] == [0.0, 450.0, 900.0, 0.0, 600.0]
    assert [c["placement"]["z"] for c in session.cabinets()][-1] == 1450.0
    assert (tmp_path / "cut.csv").is_file()


def test_a_batch_stops_at_the_first_refused_step(cad, settings):
    steps = [{"command": "project_new"}, {"command": "cabinet_create", "args": {"spec": {"door_count": 9}}},
             {"command": "cabinet_create", "args": {}}]
    report = api.run_batch(steps, api.Session(cad, None, settings))
    assert not report["ok"] and len(report["results"]) == 2 and report["results"][1]["code"] == "refused"
    report = api.run_batch(steps, api.Session(cad, None, settings), stop_on_error=False)
    assert [r["ok"] for r in report["results"]] == [True, False, True]
    with pytest.raises(api.ApiError):
        api.run_batch([{"args": {}}])
    report = api.run_batch([{"command": "templates_list", "repeat": 0}], api.Session(settings=settings))
    assert report["results"][0]["code"] == "invalid_arguments"


# ---------------------------------------------------------------------------------------------- stdio
def test_the_stdio_adapter_is_read_only_unless_allowed(cad, settings):
    session = api.Session(cad, None, settings)
    session.execute("project_new")
    closed = Permissions()
    assert handle({"id": 1, "command": "hello"}, session, closed)["result"]["permissions"] == {
        "read": True, "dry_run": True, "model": False, "export": False}
    answer = handle({"id": 2, "command": "cabinet_create", "args": {"preset": "bookcase"}}, session, closed)
    assert answer["id"] == 2 and answer["code"] == "permission" and cad.transactions == []
    preview_ = handle({"id": 3, "command": "cabinet_create", "args": {"preset": "bookcase"}, "dry_run": True},
                      session, closed)
    assert preview_["ok"] and preview_["dry_run"] and cad.transactions == []
    assert handle({"command": "project_new", "dry_run": True}, session, closed)["code"] == "permission"
    allowed = Permissions(allow_model=True)
    assert handle({"command": "cabinet_create", "args": {"preset": "bookcase"}}, session, allowed)["ok"]
    assert handle({"command": "export_step", "args": {"path": "m.step"}}, session, allowed)["code"] == "permission"
    assert handle("nonsense", session, allowed)["code"] == "invalid_request"


def test_the_stdio_adapter_answers_line_by_line(settings):
    lines = "\n".join([json.dumps({"id": 1, "command": "catalogue"}), "not json",
                       json.dumps({"id": 2, "command": "templates_list", "args": {"kind": "room"}}), ""])
    out = io.StringIO()
    assert serve(api.Session(settings=settings), Permissions(), io.StringIO(lines), out) == 3
    answers = [json.loads(line) for line in out.getvalue().splitlines()]
    assert answers[0]["id"] == 1 and answers[0]["result"]["format"] == "mobilya-commands"
    assert answers[1]["code"] == "invalid_request"
    assert answers[2]["result"]["room"][0]["key"] == "single"


# ---------------------------------------------------------------------------------------------- part exceptions (O1)
def test_the_part_commands_offer_change_list_and_reset_exceptions(session, cad):
    name = first(session)
    parts = session.execute("part_adjustable", {"name": name})
    kinds = {p["role"]: p["kind"] for p in parts["parts"]}
    assert kinds["door_1"] == "door" and kinds["shelf_01"] == "shelf" and kinds["left"] == "board"
    shelf = session.execute("part_adjustable", {"name": name, "role": "shelf_01"})
    height = next(s for s in shelf["settings"] if s["key"] == "height")
    assert height["step"] == 32 and height["anchor"] == height["rule"] and height["unit"] == "mm"
    support = next(s for s in shelf["settings"] if s["key"] == "support")
    assert [c["value"] for c in support["choices"]] == ["pins", "rafix", "hidden", "fixed", "none"]
    # A preview changes nothing and shows the parts and exceptions as they would be.
    change = {"name": name, "changes": [{"role": "shelf_01", "key": "height", "value": height["anchor"] + 64},
                                        {"role": "door_1", "key": "hinge_side", "value": "right"}]}
    preview = session.execute("part_change", change, dry_run=True)
    assert cad.transactions == [] and preview["changed"]
    assert [(e["role"], e["key"], e["state"]) for e in preview["exceptions"]] == [
        ("door_1", "hinge_side", "applied"), ("shelf_01", "rows", "applied")]
    result = session.execute("part_change", change)
    assert cad.transactions == ["Change part"] and result["changed"]
    listed = session.execute("part_exceptions", {"name": name})
    assert [e["text"] for e in listed["exceptions"]] == ["Kapak 1: Menteşe sağda",
                                                        "Raf 1: pim sırasında 64 mm yukarıda (2 × 32 mm)"]
    assert session.execute("part_exceptions", {"name": name, "orphans_only": True})["exceptions"] == []
    session.execute("part_reset", {"name": name, "role": "shelf_01", "key": "height"})
    assert cad.transactions[-1] == "Reset part to the rule"
    assert [e["role"] for e in session.execute("part_exceptions", {"name": name})["exceptions"]] == ["door_1"]
    assert session.execute("part_reset", {"name": name, "role": "left"})["changed"] is False   # nothing to reset
    assert len(cad.transactions) == 2


def test_an_impossible_part_change_is_refused_with_the_reason(session, cad):
    name = first(session)
    answer = session.run("part_change", {"name": name, "changes": [{"role": "shelf_01", "key": "height",
                                                                    "value": 333}]})
    assert not answer["ok"] and answer["code"] == "refused" and "32 mm" in answer["error"]
    answer = session.run("part_change", {"name": name, "changes": [{"role": "left", "key": "hinge_side",
                                                                    "value": "right"}]})
    assert not answer["ok"] and "değiştirilemez" in answer["error"]
    answer = session.run("part_change", {"name": name, "changes": [{"role": "left", "key": "material"}]})
    assert not answer["ok"] and answer["code"] == "invalid_arguments"
    assert session.run("part_adjustable", {"name": name, "role": "shelf_09"})["code"] == "not_found"
    assert cad.transactions == []


def test_cabinet_specs_carry_exceptions_through_create_and_update(session, cad):
    spec = {"width": 800, "height": 2000, "shelf_count": 4, "door_count": 2,
            "overrides": [{"role": "shelf_02", "key": "rows", "value": 1}, "left/material=Meşe"]}
    created = session.execute("cabinet_create", {"spec": spec, "label": "İstisnalı"})
    model = session.cabinet(created["name"])
    assert [o["role"] for o in model["parameters"]["overrides"]] == ["left", "shelf_02"]
    updated = session.execute("cabinet_update", {"name": created["name"], "spec": {"shelf_count": 1}})
    assert updated is not None
    states = {e["role"]: e["state"] for e in session.execute("part_exceptions", {"name": created["name"]})["exceptions"]}
    assert states == {"left": "applied", "shelf_02": "orphan"}       # kept while its shelf is gone


def test_the_panel_resets_a_part_through_the_command(monkeypatch, cad, settings):
    from mobilya.api.session import Session
    from mobilya.services import overrides as ov
    from mobilya.ui.tasks import run_task
    seen = []
    original = Session.execute

    def spy(self, name, args=None, dry_run=False):
        seen.append((name, self.light))
        return original(self, name, args, dry_run)
    monkeypatch.setattr(Session, "execute", spy)
    spec = ov.set_value(PRESETS_BY_KEY["kitchen_base"].cabinet(), "door_1", "handle", "knob")
    result = run_task("create", {"document": None, "spec": asdict(spec), "label": "Alt"}, cad)
    run_task("part_change", {"document": result["document"], "name": result["selected"],
                             "changes": [("door_1", "handle", None)], "title": "Reset part to the rule"}, cad)
    assert seen == [("cabinet_create", True), ("part_change", True)]
    assert cad.transactions == ["Create cabinet", "Reset part to the rule"]
