"""Real FreeCAD acceptance for stage D: solid-wood pieces as native solids with stable roles."""
from dataclasses import asdict, replace
import itertools
from pathlib import Path

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.solid.model import SolidFurniture
from mobilya.domain.solid.presets import PRESETS_BY_KEY, SOLID_PRESETS
from tests.helpers import freecad_run

pytestmark = pytest.mark.integration


def parts(doc: str, name: str) -> dict:
    import FreeCAD
    root = FreeCAD.getDocument(doc).getObject(name)
    return {child.FurnitureRole: child for child in root.Group}


def assert_built(cad, doc: str, name: str, spec: SolidFurniture) -> dict:
    pieces = {p["name"]: p for p in cad.inspect_solids(doc)}
    model = pieces[name]
    assert model["stale"] is False and model["parameters"] == asdict(spec)
    # The reported outer size is the model's own envelope (a chair's raked back included).
    assert model["bbox_mm"] == pytest.approx(list(spec.outer_size), abs=0.06)
    assert {p["role"] for p in model["parts"]} == {p.role for p in spec.parts()}
    objects = parts(doc, name)
    for part in spec.parts():
        shape = objects[part.role].Shape
        assert shape.isValid() and len(shape.Solids) == 1, part.role
        assert shape.Volume == pytest.approx(part.volume(), rel=0.005), part.role
    return objects


def build(cad, doc: str, spec: SolidFurniture, label: str, x: float = 0.0) -> str:
    name = cad.create_solid(doc, asdict(spec), label, {"x": x, "y": -2000, "z": 0, "rotation": 0})["name"]
    assert_built(cad, doc, name, spec)
    return name


def test_every_template_builds_as_separate_valid_solids(cad):
    doc = cad.new_project()
    x = 0.0
    for preset in SOLID_PRESETS:
        spec = preset.furniture()
        build(cad, doc, spec, preset.title, x)
        x += spec.length + 400
    pieces = cad.inspect_solids(doc)
    assert len(pieces) == len(SOLID_PRESETS)
    # Cabinets are not disturbed by solid-wood pieces in the same project.
    assert cad.inspect_project(doc)["cabinets"] == []


@pytest.mark.parametrize("joint", ["mortise_tenon", "dowel", "bridle"])
def test_joints_are_cut_and_no_two_parts_share_wood(cad, joint):
    doc = cad.new_project()
    spec = SolidFurniture(joint=joint, stretchers="box" if joint != "bridle" else "h", leg_shape="turned",
                          foot_size=34, top_fixing="buttons")
    name = build(cad, doc, spec, f"Masa {joint}")
    objects = parts(doc, name)
    leg = objects["leg_fl"].Shape
    apron = objects["apron_front"].Shape
    # The leg lost its mortises (or dowel holes); the apron carries its tenons (dowelled: holes in its ends).
    assert leg.Volume < spec.assembly().part("leg_fl").volume() + sum(c.volume() for c in
                                                                      spec.assembly().part("leg_fl").cuts)
    length = apron.BoundBox.XLength
    assert length == pytest.approx(spec.assembly().part("apron_front").blank[0], abs=0.01)
    for (role_a, a), (role_b, b) in itertools.combinations(objects.items(), 2):
        if a.Shape.BoundBox.intersect(b.Shape.BoundBox):
            common = a.Shape.common(b.Shape).Volume
            assert common < 1.0, (role_a, role_b, common)


def test_update_keeps_identities_and_one_undo_step(cad):
    import FreeCAD
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["dining_table_4"].furniture()
    name = build(cad, doc, spec, "Masa")
    before = {role: obj.Name for role, obj in parts(doc, name).items()}
    bigger = replace(spec, length=1600, stretchers="h", species="Ceviz")
    cad.update_solid(doc, name, asdict(bigger), "Büyük masa", {"x": 0, "y": -2000, "z": 0, "rotation": 0})
    after = {role: obj.Name for role, obj in assert_built(cad, doc, name, bigger).items()}
    assert all(after[role] == object_name for role, object_name in before.items())
    assert set(after) - set(before) == {"stretcher_left", "stretcher_right", "stretcher_middle"}
    assert parts(doc, name)["leg_fl"].WoodSpecies == "Ceviz"
    document = FreeCAD.getDocument(doc)
    assert document.UndoNames[0] == "Masif mobilyayı değiştir"
    document.undo()
    document.recompute()
    restored = cad.inspect_solids(doc)[0]
    assert restored["parameters"] == asdict(spec) and restored["label"] == "Masa" and not restored["stale"]
    assert {p["role"] for p in restored["parts"]} == set(before)


def test_delete_and_undo_bring_the_piece_back(cad):
    import FreeCAD
    doc = cad.new_project()
    name = build(cad, doc, PRESETS_BY_KEY["dining_bench"].furniture(), "Bank")
    cad.delete_solid(doc, name)
    document = FreeCAD.getDocument(doc)
    assert cad.inspect_solids(doc) == [] and not [o for o in document.Objects if hasattr(o, "FurnitureRole")]
    document.undo()
    document.recompute()
    assert [p["label"] for p in cad.inspect_solids(doc)] == ["Bank"]


def test_native_edit_makes_the_parts_stale_until_applied(cad):
    import FreeCAD
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["coffee_table_shelf"].furniture()
    name = build(cad, doc, spec, "Sehpa")
    root = FreeCAD.getDocument(doc).getObject(name)
    root.Parameters.Length = 1300
    FreeCAD.getDocument(doc).recompute()
    model = cad.inspect_solids(doc)[0]
    assert model["stale"] and model["parameters"]["length"] == 1300
    cad.update_solid(doc, name, model["parameters"])
    assert_built(cad, doc, name, replace(spec, length=1300))


def test_saved_file_opens_without_mobilya_and_exports_step(cad, tmp_path):
    doc = cad.new_project("Masif")
    build(cad, doc, PRESETS_BY_KEY["farmhouse_table"].furniture(), "Köy masası")
    step = Path(cad.export_step(doc, tmp_path / "masif.step"))
    text = step.read_text(encoding="utf-8", errors="replace")
    assert step.stat().st_size > 10000 and text.count("MANIFOLD_SOLID_BREP") >= 17
    path = Path(cad.save_document(doc, tmp_path / "masif.FCStd"))
    reopened = cad.reopen_document(doc, path)
    out = freecad_run(
        "doc = FreeCAD.getDocument('%s')\n"
        "parts = [o for o in doc.Objects if o.TypeId == 'Part::Feature' and hasattr(o, 'FurnitureRole')]\n"
        "print(len(parts), all(o.Shape.isValid() and len(o.Shape.Solids) == 1 for o in parts))\n"
        "print(sorted({o.TypeId for o in doc.Objects}))" % reopened)
    count, kinds = out.splitlines()
    assert count == "17 True"
    assert "App::FeaturePython" in kinds and "Part::Feature" in kinds and "App::Part" in kinds
    assert cad.inspect_solids(reopened)[0]["stale"] is False


def test_mixed_project_keeps_cabinets_byte_identical(cad, tmp_path):
    doc = cad.new_project()
    cabinet = Cabinet(door_count=1, model_holes=True)
    cabinet_name = cad.create_cabinet(doc, cabinet, "Dolap")["name"]
    before = cad.inspect_cabinet(doc, cabinet_name)
    build(cad, doc, PRESETS_BY_KEY["dining_table_4"].furniture(), "Masa", 0)
    after = cad.inspect_cabinet(doc, cabinet_name)
    assert before == after
    project = cad.inspect_project(doc)
    assert [c["name"] for c in project["cabinets"]] == [cabinet_name] and not project["errors"]
    step = Path(cad.export_step(doc, tmp_path / "karma.step"))
    assert step.stat().st_size > 10000


def test_panel_builds_updates_and_deletes_through_the_app(cad, tmp_path):
    import FreeCAD
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    app = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad)
    try:
        solid = app.solid
        solid.set_mode("solid")
        solid.form.choices["kind"].setCurrentIndex(solid.form.choices["kind"].findData("bench"))
        assert app._dispatch("solid_create", solid._payload(solid._spec(), True))
        assert solid.selected and solid.piece_list.count() == 1 and app.document
        assert app.step_button.isEnabled() and app.report_button.isEnabled()
        solid.form.inputs["length"].setValue(1600)
        assert solid.form_is_dirty()
        solid.update_piece()
        model = solid._selected_model()
        assert model["parameters"]["length"] == 1600 and not solid.form_is_dirty()
        app.export_report_path(tmp_path / "rapor.pdf")
        assert (tmp_path / "rapor.pdf").stat().st_size > 10000
        app.export_step_path(tmp_path / "bank.step")
        assert (tmp_path / "bank.step").is_file()
        solid.delete_selected(confirm=False)
        assert solid.piece_list.count() == 0 and solid.selected is None
        FreeCAD.getDocument(app.document).undo()
        app.refresh()
        assert solid.piece_list.count() == 1
    finally:
        app._catalog_dirty = False
        app.panel.deleteLater()
        app.outputs.deleteLater()


@pytest.mark.parametrize("key, changes", [("dining_chair_slats", {}),
                                          ("kitchen_chair_rails", {"joint": "dowel", "stretchers": "box"})])
def test_chair_back_is_raked_jointed_and_free_of_collisions(cad, key, changes):
    doc = cad.new_project()
    spec = PRESETS_BY_KEY[key].furniture(**changes)
    name = build(cad, doc, spec, "Sandalye")
    objects = parts(doc, name)
    top = objects["back_leg_l"].Shape.BoundBox
    assert top.ZMax == pytest.approx(spec.height, abs=0.01)
    assert top.YLength == pytest.approx(spec.assembly().part("back_leg_l").blank[1], abs=0.2)
    for (role_a, a), (role_b, b) in itertools.combinations(objects.items(), 2):
        if a.Shape.BoundBox.intersect(b.Shape.BoundBox):
            common = a.Shape.common(b.Shape).Volume
            assert common < 1.0, (role_a, role_b, common)
