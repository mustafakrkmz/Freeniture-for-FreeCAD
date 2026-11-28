"""Real FreeCAD, what the lists count (October 2026): a board cut to a shape in no cabinet gets its own sheet."""
from dataclasses import asdict

import pytest

from mobilya import api
from mobilya.domain.cabinet import Cabinet
from mobilya.settings import Settings

pytestmark = pytest.mark.integration


@pytest.fixture
def session(cad, tmp_path):
    session = api.Session(cad, None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Listeler", "code": "LS"})
    return session


def _rows(session):
    from mobilya.services.project import analyze
    session.changed()
    project = session.project()
    return project, analyze(project["cabinets"], session.catalog, project.get("worktops"), "LS",
                            project.get("bound")).rows


def test_a_board_cut_to_a_shape_has_its_own_drawing_sheet_with_its_real_edges(session, tmp_path):
    """An attic partition under the slope (a trapezoid, in no cabinet): a sheet at the end of the project's drawing,
    its face drawn as cut with every edge's length, its ID coded."""
    from mobilya.services.bound import rows as bound_rows
    from mobilya.ui.drawing_pdf import board_sheet
    from mobilya.ui.qt import QImage, QPainter
    from tests.helpers import pdf_page_count
    from tests.test_stage_bp4_integration import attic, partition_spec
    run = session.execute
    run("project_new", {"label": "Çatı", "code": "CT"})
    run("room_create", {"room": attic().to_json()})
    room = session.project()["room"]["name"]
    run("bound_create", {"spec": partition_spec(room), "label": "Bölme"})
    session.changed()
    row = next(r for r in bound_rows(session.project()["bound"], "CT"))
    assert row.outline and len(row.outline) == 4 and row.part_id.startswith("CT-B")       # a trapezoid
    image = QImage(1123, 794, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    try:
        drawn = board_sheet(painter, row, "Çatı", 1, 1)
    finally:
        painter.end()
    assert len(drawn["edges"]) == 4 and drawn["coded"]
    lengths = sorted(float(e.replace(",", ".")) for e in drawn["edges"])
    assert lengths[-1] > max(row.length, row.width) - 1e-6 or lengths[-1] == pytest.approx(max(row.length, row.width))
    result = run("export_drawing_pdf", {"path": str(tmp_path / "cizim.pdf")})
    assert result["boards"] == 1 and pdf_page_count(result["path"])[0] == 1                 # no cabinet: its sheet only


def test_the_cut_list_csv_gives_a_shaped_board_its_corners_edges_and_band(session, tmp_path):
    import csv
    from tests.test_stage_bp4_integration import attic, partition_spec
    run = session.execute
    run("project_new", {"label": "Çatı", "code": "CT"})
    run("room_create", {"room": attic().to_json()})
    spec = partition_spec(session.project()["room"]["name"])
    run("bound_create", {"spec": {**spec, "bands": ["b2"]}, "label": "Bölme"})        # the edge along the slope
    path = run("export_cutlist_csv", {"path": str(tmp_path / "liste.csv")})["path"]
    with open(path, encoding="utf-8-sig") as stream:
        row = next(r for r in csv.DictReader(stream, delimiter=";") if r["part_id"].startswith("CT-B"))
    corners = row["outline"].split()
    lengths = row["edge_lengths"].split()
    assert row["shape"] and len(corners) == len(lengths) >= 3 and all("/" in c for c in corners)
    assert sum(length.endswith("*") for length in lengths) == 1 and row["band_code"]       # the slope's edge banded
