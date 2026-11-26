from dataclasses import replace
import json

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from tests.helpers import freecad_run


@pytest.mark.integration
def test_real_cabinet_resize_recompute_save_reopen(cad, tmp_path):
    cad.inspect_environment()
    doc = cad.new_project()
    original = Cabinet()
    name = cad.create_cabinet(doc, original)["name"]
    before = cad.inspect_cabinet(doc, name)
    assert before["part_count"] == 7
    assert before["bbox_mm"] == pytest.approx([800, 560, 720])
    identities = {p["role"]: p["name"] for p in before["parts"]}
    changed = replace(original, width=900, shelf_count=3)
    cad.resize_cabinet(doc, name, changed)
    after = cad.inspect_cabinet(doc, name)
    assert after["bbox_mm"] == pytest.approx([900, 560, 720])
    assert after["part_count"] == 8
    assert all(p["name"] == identities[p["role"]] for p in after["parts"] if p["role"] in identities)
    assert all(p["valid"] and p["solid_count"] == 1 and p["parent"] == name for p in after["parts"])
    cad.resize_cabinet(doc, name, replace(changed, shelf_count=1))
    assert cad.inspect_cabinet(doc, name)["part_count"] == 6
    assert cad.undo(doc) == tr("Resize cabinet")
    assert cad.inspect_cabinet(doc, name)["part_count"] == 8
    path = tmp_path / "cabinet.FCStd"
    cad.save_document(doc, path)
    reopened = cad.reopen_document(doc, path)
    restored = cad.inspect_cabinet(reopened, name)
    assert restored["parameters"] == after["parameters"]
    assert restored["part_count"] == 8
    assert restored["bbox_mm"] == pytest.approx([900, 560, 720])
    # Native expression recompute works without the add-on doing anything.
    freecad_run(f"d = FreeCAD.getDocument({reopened!r})\nd.getObject({name!r}).Parameters.Width = 950\nd.recompute()")
    assert cad.inspect_cabinet(reopened, name)["bbox_mm"] == pytest.approx([950, 560, 720])
    report = {"before": before, "resized": after, "reopened": restored, "acceptance": "PASS"}
    path.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
