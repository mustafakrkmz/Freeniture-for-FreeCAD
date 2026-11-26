"""Real FreeCAD (November 2026): a board's own shape cut from its native box as one exact solid, and a shape drawn
in the Sketcher on the board's face taken back as its shape (an arc kept as an arc), through save and reopen."""
import math

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import overrides as ov

pytestmark = pytest.mark.integration

SPEC = Cabinet(width=800, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=2)
SLOT = "outline 0,0 702,0 702,552 400,552 400,500 300,500 300,552 0,552"      # a slot in the side's back edge


def _root(doc, name):
    import FreeCAD
    return FreeCAD.getDocument(doc).getObject(name)


def test_a_shape_is_an_exact_solid_cut_from_the_native_box(cad, tmp_path):
    from mobilya.cad import holes
    doc = cad.new_project()
    spec = ov.change(SPEC, [("left", "shape", SLOT), ("shelf_01", "shape", "round corner=S2L2 radius=40; "
                                                                           "hollow edge=L1 rise=20")])
    name = cad.create_cabinet(doc, spec, "Biçim")["name"]
    cuts = holes.drilled(_root(doc, name))
    assert {"left", "shelf_01"} <= set(cuts)
    base = holes.panels(_root(doc, name))["left"]
    shape = cuts["left"].Shape
    assert shape.isValid() and len(shape.Solids) == 1
    holes_volume = 0.0 if not spec.model_holes else None
    if holes_volume is not None:
        assert base.Shape.Volume - shape.Volume == pytest.approx(100 * 52 * 18, rel=1e-6)
    shelf = cuts["shelf_01"].Shape
    assert shelf.isValid() and len(shelf.Solids) == 1
    model = cad.inspect_cabinet(doc, name)
    assert not model["holes"]["stale"]
    path = tmp_path / "bicim.FCStd"
    cad.save_document(doc, path)
    reopened = cad.open_document(path)
    again = cad.inspect_cabinet(reopened, name)
    assert {(o["role"], o["key"]) for o in again["parameters"]["overrides"]} >= {("left", "shape"),
                                                                                ("shelf_01", "shape")}
    assert not again["holes"]["stale"]


def test_a_shape_drawn_in_the_sketcher_becomes_the_boards_shape(cad):
    import FreeCAD
    import Part
    from mobilya.cad import holes, shape_sketch
    doc = cad.new_project()
    name = cad.create_cabinet(doc, SPEC, "Çizim")["name"]
    result = cad.open_shape_sketch(doc, name, "left", edit=False)
    root = _root(doc, name)
    sketch = shape_sketch.find(FreeCAD.getDocument(doc), root, "left")
    assert sketch is not None and result["sketch"] == sketch.Label
    assert sum(1 for k in range(sketch.GeometryCount) if not sketch.getConstruction(k)) == 4
    # Draw: a half-round cable cut-out in the back edge (an arc) instead of the plain rectangle.
    for k in reversed(range(sketch.GeometryCount)):
        if not sketch.getConstruction(k):
            sketch.delGeometry(k)
    V = FreeCAD.Vector
    r = 50.0
    sketch.addGeometry([Part.LineSegment(V(0, 0, 0), V(702, 0, 0)), Part.LineSegment(V(702, 0, 0), V(702, 552, 0)),
                        Part.LineSegment(V(702, 552, 0), V(400, 552, 0)),
                        Part.ArcOfCircle(Part.Circle(V(350, 552, 0), V(0, 0, 1), r), math.pi, 2 * math.pi),
                        Part.LineSegment(V(300, 552, 0), V(0, 552, 0)), Part.LineSegment(V(0, 552, 0), V(0, 0, 0))],
                       False)
    FreeCAD.getDocument(doc).recompute()
    taken = cad.take_shape_sketch(doc, name, "left")
    assert taken["shape"].startswith("outline") and "400,552,-1" in taken["shape"]     # the arc kept as an arc
    assert shape_sketch.find(FreeCAD.getDocument(doc), _root(doc, name), "left") is None
    spec = Cabinet(**cad.inspect_cabinet(doc, name)["parameters"])
    left = next(p for p in spec.parts() if p.role == "left")
    from mobilya.domain.board_shape import area
    assert area(left.shape) == pytest.approx(702 * 552 - math.pi * r * r / 2, rel=1e-4)
    cut = holes.drilled(_root(doc, name))["left"].Shape
    base = holes.panels(_root(doc, name))["left"].Shape
    assert cut.isValid() and base.Volume - cut.Volume == pytest.approx(math.pi * r * r / 2 * 18, rel=1e-3)
