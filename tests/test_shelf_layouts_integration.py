"""November 2026 in real FreeCAD: shelves at gaps of my own build, keep their layout in the model and resize."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from tests.test_stage_c_integration import build

pytestmark = pytest.mark.integration


def test_a_shelf_layout_builds_reads_back_and_changes(cad):
    doc = cad.new_project()
    spec = Cabinet(width=1200, height=2000, depth=500, partition_count=1, door_count=0,
                   shelf_layouts=("300 = = 400", "= 900/3"), gap_drawers=(1001,))
    name, model = build(cad, doc, spec, "Layout")
    assert tuple(model["parameters"]["shelf_layouts"]) == spec.shelf_layouts
    rules = {p.role: p.position[2] for p in spec.parts() if p.group == "shelf"}
    built = {p["role"]: p["position_mm"][2] for p in model["parts"] if p["role"] in rules}
    assert built == pytest.approx(rules) and len(built) == 6
    assert min(built.values()) == pytest.approx(spec.plinth_height + spec.panel_thickness + 300, abs=0.01)
    step = replace(spec, shelf_layouts=("200 =", "="))
    cad.resize_cabinet(doc, name, step)
    model = cad.inspect_cabinet(doc, name)
    assert tuple(model["parameters"]["shelf_layouts"]) == ("200 =", "=")
    assert sum(1 for p in model["parts"] if p["group"] == "shelf") == 1
