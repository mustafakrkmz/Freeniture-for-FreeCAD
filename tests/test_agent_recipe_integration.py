"""Real FreeCAD: the recipe's worked example (docs/agent_example_tv_unit.json, a 1800 TV unit with mitred framed doors
and a bound shelf) builds and writes every output the recipe promises."""
import json
from pathlib import Path

import pytest

from mobilya import api
from mobilya.api.runner import run_batch
from mobilya.settings import Settings

pytestmark = pytest.mark.integration

EXAMPLE = Path(__file__).resolve().parents[1] / "docs" / "agent_example_tv_unit.json"
FILES = ("TV1_kesim_listesi.csv", "TV1_bant_listesi.csv", "TV1_delik_plani.pdf", "TV1_delik_listesi.csv",
         "TV1_etiketler.pdf", "TV1_cizimler.pdf", "TV1_patlatilmis.pdf", "TV1_uretim_raporu.pdf", "TV1_proje.json",
         "TV1.FCStd")


def test_worked_example(cad, tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    session = api.Session(cad, None, Settings(out, tmp_path / "d"))
    job = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    check = run_batch(job, session, dry_run=True)
    assert check["ok"] and check["not_checked"] == 0 and not list(out.iterdir())
    report = run_batch(job, session)
    assert report["ok"], [r for r in report["results"] if not r["ok"]]
    for name in FILES:
        assert (out / name).stat().st_size > 0, name
    from tests.helpers import pdf_page_count
    assert pdf_page_count(out / "TV1_patlatilmis.pdf")[0] == 1               # one page per cabinet
    cnc = out / "TV1_CNC"
    assert (cnc / "README.txt").is_file() and list(cnc.glob("*.dxf")) and list(cnc.glob("*.nc"))
    rows = (out / "TV1_kesim_listesi.csv").read_text(encoding="utf-8-sig").splitlines()
    assert sum("45° gönye" in row for row in rows) == 8                    # 2 doors × 4 mitred frame boards
    shelf = next(row for row in rows if row.startswith("Raf;"))
    assert shelf.split(";")[2:4] == ["1764", "472"] and "TV1-B1-01" in shelf.split(";")
    created = next(r for r in report["results"] if r["command"] == "cabinet_create")["result"]
    assert {w["code"] for w in created["warnings"]} == {"door_width"}       # 897 mm doors: reported, not refused
