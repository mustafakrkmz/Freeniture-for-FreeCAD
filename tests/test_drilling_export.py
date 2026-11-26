import csv

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.presets import PRESETS_BY_KEY
from mobilya.errors import FurnitureError
from mobilya.services.drilling_export import (
    CSV_FIELDS, DrilledCabinet, ascii_name, export_cnc, export_hole_csv, face_dxf, hole_rows, read_dxf_entities,
)


def entries():
    return [DrilledCabinet.of("Alt Dolap 1", PRESETS_BY_KEY["kitchen_combo_base"].cabinet()),
            DrilledCabinet.of("Üst Dolap", PRESETS_BY_KEY["kitchen_wall"].cabinet(), 1450)]


def test_ascii_names_for_cam_software():
    assert ascii_name("Çekmece 1 Sağ Yan / iç yüz") == "Cekmece_1_Sag_Yan_ic_yuz"
    assert ascii_name("Tezgâh 1 / TEZGÂH") == "Tezgah_1_TEZGAH"
    from mobilya.services.gcode import ascii_comment
    assert ascii_comment("Tezgâh 1 (ön)") == "Tezgah 1 [on]"


def test_hole_rows_cover_every_hole_once():
    data = entries()
    rows = hole_rows(data)
    assert len(rows) == sum(len(e.plan.holes) for e in data)
    assert set(rows[0]) == set(CSV_FIELDS)


def test_dxf_has_outline_and_one_circle_per_straight_hole():
    entry = entries()[0]
    view = entry.plan.face_views("left")[0]
    entities = read_dxf_entities(face_dxf(view))
    outline = [e for e in entities if e["8"] == "OUTLINE"]
    circles = [e for e in entities if e["type"] == "CIRCLE" and e["8"].startswith("DRILL")]
    assert len(outline) == 4
    assert len(circles) == sum(1 for _, _, h in view.points if not h.angled)
    for (u, v, hole), circle in zip([p for p in view.points if not p[2].angled], circles):
        assert float(circle["10"]) == pytest.approx(u, abs=1e-3)
        assert float(circle["20"]) == pytest.approx(v, abs=1e-3)
        assert float(circle["40"]) * 2 == pytest.approx(hole.diameter)
    hinge_layers = {e["8"] for e in read_dxf_entities(face_dxf(entry.plan.face_views("door_1")[0]))}
    assert "DRILL_D35_Z13" in hinge_layers and "DRILL_D5_THROUGH" in hinge_layers


def test_pocket_holes_are_lines_not_circles():
    plan = DrilledCabinet.of("P", Cabinet(connector="pocket")).plan
    view = next(v for v in plan.face_views("bottom") if v.face == "Z-")
    entities = read_dxf_entities(face_dxf(view))
    assert any(e["type"] == "LINE" and e["8"] == "POCKET_15DEG" for e in entities)


def test_cnc_folder_and_csv_never_overwrite(tmp_path):
    data = entries()
    folder, files = export_cnc(data, tmp_path / "cnc")
    names = sorted(p.name for p in (tmp_path / "cnc").iterdir())
    assert "holes.csv" in names and "README.txt" in names
    assert files == len([n for n in names if n.endswith(".dxf")]) == sum(
        len(e.plan.face_views(r)) for e in data for r in e.plan.roles())
    assert all(n.isascii() for n in names)
    with pytest.raises(FurnitureError, match="zaten var"):
        export_cnc(data, tmp_path / "cnc")
    target = tmp_path / "delikler.csv"
    export_hole_csv(data, target)
    with target.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter=";"))
    assert len(rows) == sum(len(e.plan.holes) for e in data)
    assert any(r["purpose"] == "Menteşe kabı" and r["diameter"] == "35" for r in rows)
    with pytest.raises(FurnitureError, match="zaten var"):
        export_hole_csv(data, target)


def test_same_cabinet_names_do_not_collide(tmp_path):
    same = [DrilledCabinet.of("Dolap", Cabinet()), DrilledCabinet.of("Dolap", Cabinet())]
    _, files = export_cnc(same, tmp_path / "x")
    assert files == len(list((tmp_path / "x").glob("*.dxf")))
