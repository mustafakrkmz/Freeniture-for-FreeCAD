"""Real FreeCAD acceptance for stage E+ (agent B): persistent production numbers and later items."""
from dataclasses import asdict

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.ui.tasks import run_task

pytestmark = pytest.mark.integration

PLACE = {"x": 0.0, "y": 0.0, "z": 0.0, "rotation": 0.0}


def _at(x: float) -> dict:
    return {**PLACE, "x": float(x)}


def _units(cad, doc) -> dict[str, str]:
    from mobilya.services.cutlist import unit_ids
    project = cad.inspect_project(doc)
    return {c["label"]: unit_ids(project["cabinets"], "M1")[c["name"]] for c in project["cabinets"]}


def _meta(doc, key):
    import FreeCAD
    return FreeCAD.getDocument(doc).Meta.get(key)


def test_deleted_cabinet_numbers_are_never_reused(cad, tmp_path):
    import FreeCAD
    doc = cad.new_project("E+ numbers")
    names = [cad.create_cabinet(doc, Cabinet(width=600, door_count=1), f"Dolap {i + 1}", _at(700 * i))["name"]
             for i in range(3)]
    assert _units(cad, doc) == {"Dolap 1": "M1-D1", "Dolap 2": "M1-D2", "Dolap 3": "M1-D3"}
    assert [FreeCAD.getDocument(doc).getObject(n).ProductionNumber for n in names] == [1, 2, 3]
    assert _meta(doc, "MobilyaNextCabinetNumber") == "4"
    cad.delete_cabinet(doc, names[1])                         # D2 is gone
    cad.create_cabinet(doc, Cabinet(width=500, door_count=1), "Yeni", _at(2800))
    assert _units(cad, doc) == {"Dolap 1": "M1-D1", "Dolap 3": "M1-D3", "Yeni": "M1-D4"}
    assert cad.inspect_project(doc)["next_numbers"] == {"D": 5, "S": 1}
    # Undo of the creation removes D4, but the counter stays: the next cabinet is D5.
    cad.undo(doc)
    assert "Yeni" not in _units(cad, doc)
    cad.redo(doc)
    assert _units(cad, doc)["Yeni"] == "M1-D4"
    cad.undo(doc)
    cad.create_cabinet(doc, Cabinet(width=500, door_count=1), "Tekrar", _at(2800))
    assert _units(cad, doc)["Tekrar"] == "M1-D5"
    # Undo of a deletion brings the cabinet back with its own number.
    cad.delete_cabinet(doc, names[2])
    cad.undo(doc)
    assert _units(cad, doc)["Dolap 3"] == "M1-D3"
    # Duplicate in the panel is a create: a new number.
    result = run_task("create", {"document": doc, "spec": asdict(Cabinet(width=600, door_count=1)),
                                 "label": "Dolap 1 kopya", "placement": _at(3500)}, cad)
    assert _units(cad, result["document"])["Dolap 1 kopya"] == "M1-D6"
    # Save and reopen: numbers and counter are in the FCStd.
    path = tmp_path / "numaralar.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    assert _units(cad, reopened) == {"Dolap 1": "M1-D1", "Dolap 3": "M1-D3", "Tekrar": "M1-D5",
                                     "Dolap 1 kopya": "M1-D6"}
    # The workshop case: the last cabinet is deleted, and after reopening FreeCAD gives the next cabinet the
    # same internal name. Its parts get new IDs; the deleted cabinet's labels can never match them.
    last = cad.inspect_project(reopened)["cabinets"][-1]
    cad.delete_cabinet(reopened, last["name"])
    again = tmp_path / "numaralar2.FCStd"
    cad.save_document(reopened, again)
    third = cad.reopen_document(reopened, again)
    fresh = cad.create_cabinet(third, Cabinet(width=400, door_count=1), "Son", _at(4200))["name"]
    assert fresh == last["name"]                              # FreeCAD reused the name ...
    assert _units(cad, third)["Son"] == "M1-D7"               # ... the ID is new (not D6)


def test_freecad_copies_get_their_own_numbers(cad):
    import FreeCAD
    doc = cad.new_project("E+ copy")
    name = cad.create_cabinet(doc, Cabinet(width=600, door_count=1), "Asıl", PLACE)["name"]
    document = FreeCAD.getDocument(doc)
    copy = document.copyObject(document.getObject(name), True)   # like Edit ▸ Copy + Paste
    assert copy.ProductionNumber == 1
    from mobilya.cad import numbering
    assert numbering.numbers(document, "D") == {name: 1, copy.Name: 2}
    assert numbering.freeze(document) and copy.ProductionNumber == 2 and document.getObject(name).ProductionNumber == 1
    assert _meta(doc, "MobilyaNextCabinetNumber") == "3"
    assert not numbering.freeze(document)          # idempotent: nothing more to write


def test_older_files_keep_their_ids_and_upgrade(cad, tmp_path):
    """A file made before E+ (no ProductionNumber, no counter): IDs from the internal names, frozen once."""
    import FreeCAD
    doc = cad.new_project("E+ old file")
    names = [cad.create_cabinet(doc, Cabinet(width=600, door_count=1), f"Eski {i + 1}", _at(700 * i))["name"]
             for i in range(3)]
    document = FreeCAD.getDocument(doc)
    cad.delete_cabinet(doc, names[0])          # an older file: Cabinet001 and Cabinet002 left (D2, D3)
    for name in names[1:]:
        document.getObject(name).removeProperty("ProductionNumber")
    document.Meta = {k: v for k, v in document.Meta.items() if not k.startswith("MobilyaNext")}
    assert _units(cad, doc) == {"Eski 2": "M1-D2", "Eski 3": "M1-D3"}
    path = tmp_path / "eski.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    # Opening it in the panel freezes the numbers (no Undo step) and starts the counter after them.
    result = run_task("select", {"document": reopened}, cad)
    document = FreeCAD.getDocument(reopened)
    assert [document.getObject(n).ProductionNumber for n in names[1:]] == [2, 3]
    assert _meta(reopened, "MobilyaNextCabinetNumber") == "4" and list(document.UndoNames) == []
    assert result["project"]["next_numbers"]["D"] == 4
    # FreeCAD names the next cabinet "Cabinet" again (D1 once), but it gets D4.
    fresh = cad.create_cabinet(reopened, Cabinet(width=500, door_count=1), "Yeni", _at(2800))["name"]
    assert fresh == names[0]
    assert _units(cad, reopened) == {"Eski 2": "M1-D2", "Eski 3": "M1-D3", "Yeni": "M1-D4"}
    # Undo of the next change does not take the frozen numbers away.
    cad.undo(reopened)
    assert [document.getObject(n).ProductionNumber for n in names[1:]] == [2, 3]


def test_solid_piece_numbers_and_json_round_trip(cad, tmp_path):
    from mobilya.domain.solid.model import SolidFurniture
    from mobilya.services.project_json import export_data, write_json
    doc = cad.new_project("E+ solid")
    pieces = [cad.create_solid(doc, asdict(SolidFurniture()), f"Masa {i + 1}", {**PLACE, "y": -1500, "x": 1500 * i})
              ["name"] for i in range(2)]
    cad.delete_solid(doc, pieces[0])
    fresh = cad.create_solid(doc, asdict(SolidFurniture()), "Masa 3", {**PLACE, "y": -1500, "x": 3000})["name"]
    assert fresh == pieces[0]
    numbers = {p["label"]: p["number"] for p in cad.inspect_solids(doc)}
    assert numbers == {"Masa 2": 2, "Masa 3": 3}
    cad.create_cabinet(doc, Cabinet(width=600, door_count=1), "Dolap", PLACE)
    names = [cad.create_cabinet(doc, Cabinet(width=600, door_count=1), f"D{i}", _at(700 * (i + 1)))["name"]
             for i in range(2)]
    cad.delete_cabinet(doc, names[0])               # cabinets D1, D3
    data = export_data(cad.inspect_project(doc), solids=cad.inspect_solids(doc))
    assert [c["id"] for c in data["cabinets"]] == ["M1-D1", "M1-D3"]
    assert [p["id"] for p in data["solid_pieces"]] == ["M1-S2", "M1-S3"]
    path = tmp_path / "proje.json"
    write_json(data, path)
    imported = run_task("import_json", {"path": str(path)}, cad)["document"]
    again = export_data(cad.inspect_project(imported), solids=cad.inspect_solids(imported))
    assert [c["id"] for c in again["cabinets"]] == ["M1-D1", "M1-D3"]
    assert [p["id"] for p in again["solid_pieces"]] == ["M1-S2", "M1-S3"]
    # The imported project's counter starts after the highest number: no gap number is reused.
    assert cad.inspect_project(imported)["next_numbers"] == {"D": 4, "S": 4}
    cad.create_cabinet(imported, Cabinet(width=600, door_count=1), "Yeni", _at(5000))
    assert _units(cad, imported)["Yeni"] == "M1-D4"
    with pytest.raises(Exception):
        cad.set_production_number(imported, cad.inspect_project(imported)["cabinets"][0]["name"], 3)


def test_techdraw_pages_get_an_isometric_view(cad):
    """E+ 8: the 3D view on the TechDraw page, seen like the PDF's (an L corner from its open side)."""
    import FreeCAD
    from mobilya.cad import techdraw
    from mobilya.domain.solid.model import SolidFurniture
    doc = cad.new_project("E+ techdraw")
    fc = FreeCAD.getDocument(doc)
    straight = cad.create_cabinet(doc, Cabinet(width=800, door_count=2), "Düz", PLACE)["name"]
    corner = cad.create_cabinet(doc, Cabinet(corner_type="l_shape", corner_side="right", width=900, corner_width=900,
                                             door_count=2, height=820, depth=560), "Köşe", _at(1500))["name"]
    piece = cad.create_solid(doc, asdict(SolidFurniture()), "Masa", {**PLACE, "y": -2000})["name"]
    for name, kind, sign in ((straight, "cabinet", 1), (corner, "cabinet", -1), (piece, "solid", 1)):
        result = run_task("techdraw", {"document": doc, "drawing": kind, "target": name, "project": "P",
                                       "code": "M1"}, cad)
        page = next(o for o in fc.Objects if o.TypeId == "TechDraw::DrawPage" and o.Label == result["path"])
        iso = next(v for v in page.Views if v.Name.startswith("MobilyaIsometric"))
        assert (iso.Direction.x, iso.Direction.y, iso.Direction.z) == (sign * 1.0, -1.0, 1.0)
        assert (iso.X, iso.Y) == techdraw.ISO_CENTRE and iso.ScaleType == "Custom"
        assert iso.Source == [fc.getObject(name)]
        if "Caption" in iso.PropertiesList:
            assert iso.Caption.startswith("Perspektif görünüm")
