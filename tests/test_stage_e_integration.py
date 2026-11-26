"""Real FreeCAD acceptance for stage E (production outputs)."""
import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services.cutlist import from_project
from mobilya.ui.tasks import run_task

pytestmark = pytest.mark.integration


def test_part_ids_survive_deletion_renaming_save_and_reopen(cad, tmp_path):
    doc = cad.new_project("E1")
    names = [cad.create_cabinet(doc, Cabinet(width=500 + 100 * i, door_count=1), f"Dolap {i + 1}",
                                {"x": 700.0 * i, "y": 0, "z": 0, "rotation": 0})["name"] for i in range(3)]
    assert names == ["Cabinet", "Cabinet001", "Cabinet002"]
    project = cad.inspect_project(doc)
    assert project["code"] == ""                         # not set yet: the default M1 is used
    run_task("project_code", {"document": doc, "code": "mtf 7"}, cad)
    project = cad.inspect_project(doc)
    assert project["code"] == "MTF7"
    ids = {(r.cabinet, r.role): r.part_id for r in from_project(project["cabinets"], [], project["code"])}
    assert ids[("Dolap 3", "door_1")] == "MTF7-D3-501"
    # Deleting the second cabinet and renaming the third does not renumber anything.
    cad.delete_cabinet(doc, names[1])
    cad.resize_cabinet(doc, names[2], Cabinet(width=700, door_count=1), "Yeni ad",
                       {"x": 1400.0, "y": 0, "z": 0, "rotation": 0})
    project = cad.inspect_project(doc)
    after = {r.role: r.part_id for r in from_project(project["cabinets"], [], project["code"]) if r.cabinet == "Yeni ad"}
    assert after["door_1"] == "MTF7-D3-501" and after["left"] == "MTF7-D3-01"
    # The code is stored in the FCStd (Document.Meta) and readable without Freeniture.
    path = tmp_path / "kimlik.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    assert cad.inspect_project(reopened)["code"] == "MTF7"
    import FreeCAD
    assert FreeCAD.getDocument(reopened).Meta["MobilyaProjectCode"] == "MTF7"


def test_cnc_files_of_a_real_kitchen_run_validate(cad, tmp_path):
    from dataclasses import replace

    from mobilya.domain.layout import worktop_joints, worktop_pieces
    from mobilya.services.drilling_export import DrilledCabinet, export_cnc, worktop_stem
    from mobilya.services.gcode import validate
    from mobilya.services.machining import DEFAULT_PROFILE, worktop_jobs
    from mobilya.services.project import next_position
    doc = cad.new_project("E3")
    base = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38, back_type="groove")
    # A sink or hob cabinet has rails instead of a top, so its back is screwed on (a groove needs the top).
    cutout = {**base, "back_type": "surface"}
    specs = [Cabinet(width=600, door_count=1, **base), Cabinet(width=800, door_count=2, cutout="sink", **cutout),
             Cabinet(width=900, drawer_count=3, shelf_count=0, cutout="hob", cutout_width=560, cutout_depth=490, **cutout),
             Cabinet(width=1200, door_count=2, partition_count=1, **base), Cabinet(width=900, door_count=2, **base),
             Cabinet(width=900, door_count=2, **base)]
    for index, spec in enumerate(specs):
        project = cad.inspect_project(doc)
        cad.create_cabinet(doc, spec, f"Alt {index + 1}", next_position(project["cabinets"], spec, 0.0))
    project = cad.inspect_project(doc)
    pieces = worktop_pieces(project["cabinets"])
    assert len(project["worktops"]) == len(pieces) == 2
    jobs = worktop_jobs(pieces, worktop_joints(pieces), "M1", lambda piece, side: worktop_stem(piece, side, "M1"))
    entries = [DrilledCabinet.of(m["label"], Cabinet(**m["parameters"]), m["placement"]["z"], f"M1-D{i + 1}")
               for i, m in enumerate(project["cabinets"])]
    profile = replace(DEFAULT_PROFILE, dialect="linuxcnc", contour=True)
    result = export_cnc(entries, tmp_path / "cnc", profile, ("dxf", "gcode", "svg"), jobs)
    assert not result.warnings
    programs = sorted((tmp_path / "cnc").glob("*.nc"))
    assert any("WT-01" in p.name for p in programs) and len(programs) > 40
    by_stem = {job.stem: job for job in jobs}
    for path in programs:
        if path.stem in by_stem:
            assert validate(by_stem[path.stem], profile, path.read_text(encoding="ascii")).ok


def _bbox(obj):
    import Part
    box = Part.getShape(obj).BoundBox
    return box.XLength, box.YLength, box.ZLength


def test_techdraw_pages_for_a_cabinet_a_piece_and_the_project(cad, tmp_path, monkeypatch):
    import FreeCAD
    from mobilya.cad import techdraw
    from mobilya.domain.solid.model import SolidFurniture
    from mobilya.errors import FurnitureError
    doc = cad.new_project("E5")
    cabinet = cad.create_cabinet(doc, Cabinet(width=800, height=820, depth=560, plinth_height=100, door_count=2),
                                 "Alt dolap", {"x": 0, "y": 0, "z": 0, "rotation": 0})["name"]
    piece = cad.create_solid(doc, asdict_solid(SolidFurniture()), "Masa", {"x": 0, "y": -1500, "z": 0,
                                                                          "rotation": 0})["name"]
    fc = FreeCAD.getDocument(doc)
    before = len(fc.Objects)
    result = run_task("techdraw", {"document": doc, "drawing": "cabinet", "target": cabinet, "project": "Mutfak",
                                   "code": "M1-D1", "author": "Atölye"}, cad)
    page = fc.getObject(next(o.Name for o in fc.Objects if o.TypeId == "TechDraw::DrawPage"))
    assert result["path"] == page.Label == "M1-D1 Alt dolap"
    texts = page.Template.EditableTexts
    assert texts["FC-Title"] == "Alt dolap" and texts["Subtitle"] == "Mutfak" and texts.get("DrawingNumber", texts.get("drawing_number")) == "M1-D1"
    assert texts["scale"].startswith("1:") and texts["AuthorName"] == "Atölye"
    group = next(v for v in page.Views if v.TypeId == "TechDraw::DrawProjGroup")
    assert sorted(v.Type for v in group.Views) == ["Front", "Left", "Top"]
    dimensions = sorted(round(d.getRawValue(), 1) for d in page.Views if d.TypeId == "TechDraw::DrawViewDimension")
    width, depth, height = _bbox(fc.getObject(cabinet))
    assert dimensions == sorted([round(width, 1), round(height, 1), round(depth, 1)])
    # One Undo step removes the whole page; the cabinet is untouched.
    assert fc.UndoNames[0] == "Çizim sayfası oluştur"   # named in the interface language
    fc.undo()                                  # FreeCAD's own Undo, as the user would
    assert len(fc.Objects) == before
    run_task("techdraw", {"document": doc, "drawing": "solid", "target": piece, "project": "Mutfak", "code": "M1-S1"},
             cad)
    run_task("techdraw", {"document": doc, "drawing": "project", "project": "Mutfak", "code": "M1"}, cad)
    pages = [o for o in fc.Objects if o.TypeId == "TechDraw::DrawPage"]
    assert len(pages) == 2
    source = fc.getObject("Mobilya_DrawingSource")
    assert source.FurnitureKind == "drawing_source" and source.ViewObject.Visibility is False
    project = cad.inspect_project(doc)
    assert len(project["cabinets"]) == 1 and not project["errors"] and len(cad.inspect_solids(doc)) == 1
    path = tmp_path / "cizim.FCStd"
    cad.save_document(doc, path)
    reopened = FreeCAD.getDocument(cad.reopen_document(doc, path))
    assert len([o for o in reopened.Objects if o.TypeId == "TechDraw::DrawPage"]) == 2
    # Without TechDraw the user gets an explanation, not a half-made page.
    monkeypatch.setattr(techdraw, "available", lambda: False)
    with pytest.raises(FurnitureError, match="TechDraw"):
        run_task("techdraw", {"document": reopened.Name, "drawing": "project", "project": "Mutfak", "code": "M1"}, cad)
    assert len([o for o in reopened.Objects if o.TypeId == "TechDraw::DrawPage"]) == 2


def asdict_solid(spec):
    from dataclasses import asdict
    return asdict(spec)


def test_project_json_round_trip_rebuilds_the_same_project(cad, tmp_path):
    from mobilya.domain.solid.model import SolidFurniture
    from mobilya.services.materials import load_catalog
    from mobilya.services.project import analyze, next_position
    from mobilya.services.project_json import comparable, export_data, validation_errors, write_json
    from tests.helpers import ROOT_CATALOG
    catalog = load_catalog(ROOT_CATALOG)

    def exported(document):
        project = cad.inspect_project(document)
        solids = cad.inspect_solids(document)
        analysis = analyze(project["cabinets"], catalog, project["worktops"], project["code"] or "M1")
        return export_data(project, analysis, catalog, solids)

    doc = cad.new_project("Kimlik mutfak")
    run_task("project_code", {"document": doc, "code": "KM"}, cad)
    base = dict(height=820, depth=560, plinth_height=100, worktop_thickness=38)
    names = []
    # (A cabinet under a sink has rails instead of a top: no partition and no back in a groove there.)
    for index, spec in enumerate([Cabinet(width=600, door_count=1, partition_count=1, bay_widths=(250,),
                                          back_type="groove", **base),
                                  Cabinet(width=400, drawer_count=3, shelf_count=0, **base),
                                  Cabinet(width=800, door_count=2, cutout="sink", **base)]):
        project = cad.inspect_project(doc)
        names.append(cad.create_cabinet(doc, spec, f"Alt {index + 1}", next_position(project["cabinets"], spec, 0.0))
                     ["name"])
    cad.delete_cabinet(doc, names[1])                       # a gap: the last cabinet stays D3
    cad.create_solid(doc, asdict_solid(SolidFurniture()), "Masa", {"x": 0, "y": -1500, "z": 0, "rotation": 0})
    first = exported(doc)
    assert validation_errors(first) == []
    assert [c["id"] for c in first["cabinets"]] == ["KM-D1", "KM-D3"]
    path = tmp_path / "proje.json"
    write_json(first, path)
    result = run_task("import_json", {"path": str(path)}, cad)
    assert result["document"] != doc
    second = exported(result["document"])
    assert [c["id"] for c in second["cabinets"]] == ["KM-D1", "KM-D3"]
    assert comparable(first) == comparable(second)
