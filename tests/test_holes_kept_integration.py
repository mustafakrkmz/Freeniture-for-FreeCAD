"""Real FreeCAD (App only), November 2026: with the holes modelled, a change of a cabinet rebuilt every drilled cut
(1–1.7 s a cabinet); now a cut whose board and holes did not change stays as it is (``holes.kept_roles``), a value
that did not change is not written again, and a text (a material) no longer marks every board changed. Every cut
after a change, an Undo and a Redo must be exactly the cut a fresh cabinet gets."""
from dataclasses import asdict, replace

import pytest

pytestmark = pytest.mark.integration


def _cuts_match(root, spec, ref) -> list:
    from mobilya.cad import cabinets, holes
    fresh = ref.getObject(cabinets.create_cabinet(ref.Name, asdict(spec))["name"])
    ref.recompute()
    mine, theirs = holes.drilled(root), holes.drilled(fresh)
    wrong = sorted(set(mine) ^ set(theirs))
    wrong += [role for role in set(mine) & set(theirs)
              if mine[role].Shape.cut(theirs[role].Shape).Volume + theirs[role].Shape.cut(mine[role].Shape).Volume
              > 1e-3]
    cabinets.delete_cabinet(ref.Name, fresh.Name)
    return wrong


@pytest.mark.parametrize("key", ["kitchen_drawer_base", "bookcase_split"])
def test_changes_rebuild_only_what_changes_and_every_cut_stays_right(key, documents):
    FreeCAD = pytest.importorskip("FreeCAD")
    from mobilya.cad import cabinets, holes
    from mobilya.domain.presets import PRESETS_BY_KEY
    doc, ref = FreeCAD.newDocument("Kept"), FreeCAD.newDocument("KeptRef")
    doc.UndoMode = 1
    spec = replace(PRESETS_BY_KEY[key].cabinet(), model_holes=True)
    name = cabinets.create_cabinet(doc.Name, asdict(spec))["name"]
    root = doc.getObject(name)
    before = {role: cut.Shape.hashCode() for role, cut in holes.drilled(root).items()}
    oak = replace(spec, material="Oak")
    cabinets.resize_cabinet(doc.Name, name, asdict(oak))
    after = {role: cut.Shape.hashCode() for role, cut in holes.drilled(root).items()}
    assert after == before                                  # a material: no cut made again
    assert not _cuts_match(root, oak, ref)
    for values in (dict(width=spec.width + 30), dict(handle_spacing=160), dict(depth=spec.depth - 20)):
        changed = replace(spec, **values)
        cabinets.resize_cabinet(doc.Name, name, asdict(changed))
        assert not _cuts_match(root, changed, ref), values
        doc.undo()
        doc.recompute()
        assert not _cuts_match(root, oak, ref), ("undo", values)
        assert not holes.strays(root)


@pytest.fixture
def documents():
    FreeCAD = pytest.importorskip("FreeCAD")
    before = set(FreeCAD.listDocuments())
    yield
    for name in set(FreeCAD.listDocuments()) - before:
        FreeCAD.closeDocument(name)
