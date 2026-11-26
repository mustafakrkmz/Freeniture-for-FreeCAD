"""Real FreeCAD (November 2026, stage 4): a door over a space of a split, a pair of doors over two spaces side by side
and a drawer in a space; the fronts and the drawer box are in the model where the domain puts them, also after save and
reopen, and their holes (hinge cups and plates, slide screws) are cut into valid solids."""
import pytest

from mobilya.domain.cabinet import Cabinet

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=1000, height=2000, depth=560, plinth_height=100, shelf_count=4, partition_count=1,
               door_count=0, splits=("B1G3 x = =", "B1G3.1 z = = ="), fixed_shelves=("shelf_b1_02", "shelf_b1_03"),
               space_doors=("B1G3.2", "B1G3.1.2-3 pair"), space_drawers=("B1G3.1.1",))
ROLES = ("door_s_b1g3_2", "door_s_b1g3_1_2to3", "door_s_b1g3_1_2to3_r", "drawer_s_b1g3_1_1_face",
         "drawer_s_b1g3_1_1_side_l", "drawer_s_b1g3_1_1_bottom")


def test_the_fronts_of_the_spaces_in_freecad(cad, tmp_path):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Kapaklı boşluklar")["name"]
    model = cad.inspect_cabinet(doc, name)
    parts = {p["role"]: p for p in model["parts"]}
    expected = {p.role: p for p in SPEC.parts()}
    for role in ROLES:
        assert parts[role]["valid"] and parts[role]["solid_count"] == 1, role
        assert parts[role]["size_mm"] == pytest.approx(list(expected[role].size), abs=0.01), role
    path = tmp_path / "kapakli.FCStd"
    cad.save_document(doc, path)
    again = cad.inspect_cabinet(cad.open_document(path), name)
    assert tuple(again["parameters"]["space_doors"]) == SPEC.space_doors
    assert tuple(again["parameters"]["space_drawers"]) == SPEC.space_drawers
    assert set(ROLES) <= {p["role"] for p in again["parts"]}


def test_their_holes_are_cut_into_the_model(cad):
    from dataclasses import replace
    import FreeCAD
    from mobilya.cad import holes
    doc = cad.new_project()
    name = cad.create_cabinet(doc, replace(SPEC, model_holes=True), "Delikli")["name"]
    root = FreeCAD.getDocument(doc).getObject(name)
    drilled, panels = holes.drilled(root), holes.panels(root)
    for role in ("door_s_b1g3_2", "door_s_b1g3_1_2to3_r", "upright_b1g3_1", "drawer_s_b1g3_1_1_side_l", "left"):
        shape = drilled[role].Shape
        assert shape.isValid() and len(shape.Solids) == 1, role
        assert shape.Volume < panels[role].Shape.Volume - 1.0, role
    assert not cad.inspect_cabinet(doc, name)["holes"]["stale"]


def test_the_example_bookcase_in_freecad(cad):
    """The template with drawers and doors in the split lower gaps builds with its holes cut."""
    from dataclasses import replace
    from mobilya.domain.presets import PRESETS_BY_KEY
    doc = cad.new_project()
    spec = replace(PRESETS_BY_KEY["bookcase_split"].cabinet(), model_holes=True)
    name = cad.create_cabinet(doc, spec, "Kitaplık")["name"]
    model = cad.inspect_cabinet(doc, name)
    parts = {p["role"]: p for p in model["parts"]}
    for role in ("upright_b1g1_1", "upright_b1g2_1", "door_s_b1g2_1", "drawer_s_b1g1_2_face"):
        assert parts[role]["valid"] and parts[role]["solid_count"] == 1, role
    assert not model["holes"]["stale"]
