"""November 2026 in real FreeCAD: the project's drawing sheets are kept in the file and drawn from its cabinets."""
from pathlib import Path

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P
from mobilya.services import sheets as SH

pytestmark = pytest.mark.integration


def test_sheets_are_kept_in_the_project_file_and_read_back(cad, tmp_path):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, P["kitchen_base"].cabinet(), "Alt")["name"]
    sheet = SH.Sheets().new_sheet("A3", "landscape")
    sheet = sheet.with_view(SH.View("V1", "front", name, 80, 130, 0.1))
    sheet = sheet.with_view(SH.View("V2", "section", name, 170, 130, 0.1, "V1", "X", 300, -1, label="A"))
    sheets = SH.Sheets().with_sheet(sheet)
    cad.set_drawing_sheets(doc, sheets.text())
    path = tmp_path / "pafta.FCStd"
    cad.save_document(doc, path)
    reopened = cad.open_document(path)
    project = cad.inspect_project(reopened)
    assert SH.Sheets.read(project["sheets"]) == sheets
    model = next(m for m in project["cabinets"] if m["name"] == name)
    from mobilya.domain.cabinet import Cabinet
    found = SH.picture(sheet, sheet.view("V2"), {name: Cabinet(**model["parameters"])}, models={name: model})
    assert {"top", "bottom", "door_1"} <= {f.role for f in found.section.faces}
