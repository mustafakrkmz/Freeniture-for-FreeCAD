"""Real FreeCAD (App only) acceptance for the November 2026 door fixes (``test_formniture_doors_fixed``):

* the many touching tools of an arch's line and pocket fused in one go came back broken on some door widths (no
  shape at 301 mm, a few mm³ at 318 mm, a part of the cut at 369 mm for the Cathedral): the door was left uncut, cut
  in part, or the cabinet could not be built; the fuse is now checked and done one tool at a time when it fails;
* an arc tighter than the cutter (a small corner radius, the lowered shoulders of a narrow Cathedral) could not be
  turned (OCC "command not done"): each side of its axis is turned on its own;
* the second door of an L corner is cut on its face to the room, exactly as a loose door of its size."""
from dataclasses import asdict

import pytest

pytestmark = pytest.mark.integration

CORNER = dict(corner_type="l_shape", width=900, corner_width=900, height=720, depth=560, door_count=2)


def _removed(design, width, height) -> tuple:
    from formniture.domain.build import build
    from formniture.ui.view3d import door_shape
    machining = build(design, width, height, 18)
    shape = door_shape(machining)
    return machining, shape, width * 18 * height - shape.Volume


def _map(machining, step: float = 1.0) -> float:
    """What the depth map says is removed (no square V corners)."""
    total, y = 0.0, step / 2
    while y < machining.height:
        x = step / 2
        while x < machining.width:
            total += machining.depth_at("A", x, y) * step * step
            x += step
        y += step
    return total


@pytest.mark.parametrize("key, width", [("Arched", 301), ("Arched", 318), ("Cathedral", 369), ("Cathedral", 177),
                                        ("Arched", 162)])
def test_designs_once_broken_on_some_widths_are_cut_whole(key, width):
    pytest.importorskip("FreeCAD")
    from formniture.domain.catalog import shipped
    machining, shape, removed = _removed(shipped()[key], width, 717)
    assert shape.isValid() and len(shape.Solids) == 1
    assert removed == pytest.approx(_map(machining, 2.0), rel=0.01)


@pytest.mark.parametrize("text", ["design frame=40 corner=3; line tool=V90 depth=5",
                                  "design frame=40 corner=4; pocket tool=E12 depth=4"])
def test_an_arc_tighter_than_the_cutter_is_cut(text):
    pytest.importorskip("FreeCAD")
    from formniture.domain.design import parse
    machining, shape, removed = _removed(parse(text), 200, 300)
    assert shape.isValid() and removed == pytest.approx(_map(machining, 0.5), rel=0.002)


@pytest.mark.parametrize("side", ["left", "right"])
def test_the_l_corner_s_second_door_is_cut_on_its_face_to_the_room(side, documents):
    FreeCAD = pytest.importorskip("FreeCAD")
    from mobilya.cad import cabinets, holes
    from mobilya.domain.cabinet import Cabinet
    from mobilya.domain.formniture_link import front_face
    from mobilya.domain.overrides import Override
    from formniture.domain.catalog import SHIPPED
    from formniture.domain.design import normalise
    from formniture.ui.view3d import door_shape
    text = normalise(SHIPPED["Arched"])
    cabinet = Cabinet(**CORNER, corner_side=side, overrides=(Override("door_1", "design", text),
                                                              Override("door_2", "design", text)))
    doc = FreeCAD.newDocument("FormnitureCorner")
    root = doc.getObject(cabinets.create_cabinet(doc.Name, asdict(cabinet))["name"])
    doc.recompute()
    part = {p.role: p for p in cabinet.parts()}["door_2"]
    cut, box = holes.drilled(root)["door_2"], holes.panels(root)["door_2"]
    assert cut is not box and cut.Shape.isValid() and len(cut.Shape.Solids) == 1
    loose = door_shape(cabinet.front_machining()["door_2"], front_face(cabinet, part))
    bound = box.Shape.BoundBox
    loose.translate(FreeCAD.Vector(bound.XMin, bound.YMin, bound.ZMin))
    assert cut.Shape.cut(loose).Volume + loose.cut(cut.Shape).Volume < 1.0       # the same solid, in its place


@pytest.fixture
def documents():
    FreeCAD = pytest.importorskip("FreeCAD")
    before = set(FreeCAD.listDocuments())
    yield
    for name in set(FreeCAD.listDocuments()) - before:
        FreeCAD.closeDocument(name)
