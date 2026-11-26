"""Real FreeCAD (November 2026): a top over the left side only and a bottom under the right side only are built and
their holes cut into valid solids."""
import pytest

from mobilya.domain.cabinet import Cabinet

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=600, height=720, depth=560, plinth_height=100, base_type="legs", top_mount="over_left",
               bottom_mount="under_right", model_holes=True)


def test_one_side_mounts_in_freecad(cad):
    import FreeCAD
    from mobilya.cad import holes
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Tek yan")["name"]
    model = cad.inspect_cabinet(doc, name)
    parts = {p["role"]: p for p in model["parts"]}
    expected = {p.role: p for p in SPEC.parts()}
    for role in ("left", "right", "top", "bottom"):
        assert parts[role]["size_mm"] == pytest.approx(list(expected[role].size), abs=0.01), role
    root = FreeCAD.getDocument(doc).getObject(name)
    drilled, panels = holes.drilled(root), holes.panels(root)
    for role in ("left", "right", "top", "bottom"):
        shape = drilled[role].Shape
        assert shape.isValid() and len(shape.Solids) == 1, role
        assert shape.Volume < panels[role].Shape.Volume - 1.0, role
