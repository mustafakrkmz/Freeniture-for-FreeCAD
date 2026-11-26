"""Real FreeCAD (November 2026): a cabinet whose gap between two fixed shelves is split by an intermediate upright, the
space beside it by an intermediate shelf: the boards are in the model where the domain puts them, also after save and
reopen, and a change of the splits rebuilds them."""
import pytest

from mobilya.domain.cabinet import Cabinet

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=900, height=720, depth=560, plinth_height=0, shelf_count=2,
               fixed_shelves=("shelf_01", "shelf_02"), splits=("B1G2 x = 300", "B1G2.1 z = ="))


def test_the_split_boards_in_freecad(cad, tmp_path):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Bölmeli")["name"]
    model = cad.inspect_cabinet(doc, name)
    parts = {p["role"]: p for p in model["parts"]}
    expected = {p.role: p for p in SPEC.parts()}
    for role in ("upright_b1g2_1", "ishelf_b1g2_1_1"):
        assert parts[role]["valid"] and parts[role]["solid_count"] == 1, role
        assert parts[role]["size_mm"] == pytest.approx(list(expected[role].size), abs=0.01), role
    assert model["parameters"]["splits"] == ["B1G2 x = 300", "B1G2.1 z = ="] or \
        tuple(model["parameters"]["splits"]) == SPEC.splits
    path = tmp_path / "bolmeli.FCStd"
    cad.save_document(doc, path)
    again = cad.inspect_cabinet(cad.open_document(path), name)
    assert tuple(again["parameters"]["splits"]) == SPEC.splits
    assert tuple(again["parameters"]["fixed_shelves"]) == SPEC.fixed_shelves
    assert "upright_b1g2_1" in {p["role"] for p in again["parts"]}


def test_changing_the_splits_rebuilds_the_boards(cad):
    from dataclasses import replace
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Bölmeli")["name"]
    cad.resize_cabinet(doc, name, replace(SPEC, splits=("B1G2 x = = =",)))
    roles = {p["role"] for p in cad.inspect_cabinet(doc, name)["parts"]}
    assert {"upright_b1g2_1", "upright_b1g2_2"} <= roles and "ishelf_b1g2_1_1" not in roles


def test_the_holes_of_the_split_boards_are_cut_into_the_model(cad):
    """Stage 2: the joints of the upright and the pins of the shelf beside it, cut into the 3D boards."""
    from dataclasses import replace
    import FreeCAD
    from mobilya.cad import holes
    doc = cad.new_project()
    name = cad.create_cabinet(doc, replace(SPEC, model_holes=True), "Delikli")["name"]
    root = FreeCAD.getDocument(doc).getObject(name)
    drilled, panels = holes.drilled(root), holes.panels(root)
    for role in ("upright_b1g2_1", "shelf_01", "shelf_02"):
        shape = drilled[role].Shape
        assert shape.isValid() and len(shape.Solids) == 1, role
        assert shape.Volume < panels[role].Shape.Volume - 1.0, role
    assert not cad.inspect_cabinet(doc, name)["holes"]["stale"]
