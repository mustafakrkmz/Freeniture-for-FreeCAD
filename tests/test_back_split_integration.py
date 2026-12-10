"""Real FreeCAD (November 2026): a split back is built as its pieces, also after save and reopen."""
import pytest

from mobilya.domain.cabinet import Cabinet

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=1200, height=2000, depth=560, partition_count=1, back_split="every", back_split_every=500)


def test_the_split_back_in_freecad(cad, tmp_path):
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Bölünmüş arkalık")["name"]
    parts = {p["role"]: p for p in cad.inspect_cabinet(doc, name)["parts"]}
    expected = {p.role: p for p in SPEC.parts()}
    for role in ("back", "back_2", "back_3"):
        assert parts[role]["valid"] and parts[role]["size_mm"] == pytest.approx(list(expected[role].size), abs=0.01)
    path = tmp_path / "arkalik.FCStd"
    cad.save_document(doc, path)
    again = cad.inspect_cabinet(cad.open_document(path), name)
    assert again["parameters"]["back_split"] == "every" and "back_3" in {p["role"] for p in again["parts"]}


def test_a_split_back_beside_a_bend_is_cut_only_where_the_arc_reaches(cad):
    """December 2026: the pieces the arc runs over are cut round it as valid solids, the others stay whole boxes."""
    from mobilya.cad import holes
    import FreeCAD
    spec = Cabinet(width=1200, height=2000, depth=560, back_split="sizes", back_split_sizes="100 =",
                   back_split_axis="width", bends=("top_left radius=150",))
    far = Cabinet(width=1200, height=2000, depth=560, back_split="count", back_split_count=3,
                  bends=("top_left radius=150",))
    doc = cad.new_project()
    for cabinet, shaped in ((spec, {"back", "back_2"}), (far, {"back"})):
        name = cad.create_cabinet(doc, cabinet, "Bükümlü bölünmüş arkalık")["name"]
        cuts = holes.drilled(FreeCAD.getDocument(doc).getObject(name))
        backs = {r for r in cuts if r == "back" or r.startswith("back_")}
        assert backs == shaped
        for role in backs:
            assert cuts[role].Shape.isValid() and len(cuts[role].Shape.Solids) == 1
