"""Real FreeCAD (November 2026): a side bent round the cabinet's front edge is one valid solid (its straight box, the
arc with its kerfs and the run past it), with the holes modelled or not, through save and reopen."""
from dataclasses import replace
import math

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P

pytestmark = pytest.mark.integration

BENT = replace(P["kitchen_base"].cabinet(), bends=("front_left radius=150 extend=40",))


def _root(doc, name):
    import FreeCAD
    return FreeCAD.getDocument(doc).getObject(name)


@pytest.mark.parametrize("model_holes", [False, True])
def test_a_bent_side_is_one_solid_with_its_arc_kerfs_and_run(cad, tmp_path, model_holes):
    from mobilya.cad import holes
    doc = cad.new_project()
    spec = replace(BENT, model_holes=model_holes)
    name = cad.create_cabinet(doc, spec, "Kavis")["name"]
    shown = holes.drilled(_root(doc, name))
    left = shown["left"]
    assert left.TypeId == "Part::MultiFuse"
    shape = left.Shape
    assert shape.isValid() and len(shape.Solids) == 1
    part = next(p for p in spec.parts() if p.role == "left")
    bend = part.bends[0]
    height = part.size[2]
    tube = math.pi / 4 * (bend.radius ** 2 - (bend.radius - 18) ** 2) * height
    from mobilya.domain.bends import kerf_area, kerf_outlines
    kerfs = sum(kerf_area(outline) for outline in kerf_outlines(bend, part)) * height    # as the bent board has them
    expected = holes.panels(_root(doc, name))["left"].Shape.Volume + tube - kerfs + 40 * 18 * height
    if not model_holes:
        assert shape.Volume == pytest.approx(expected, rel=2e-3)
        # December 2026: no kerf reaches into the skin; just above it every kerf is as wide as the cutter
        skin = bend.thickness - bend.kerfs.depth
        span = bend.span(part)
        ring = holes._quarter(bend.t, bend.a, bend.centre(part), bend.corner(part), bend.radius,
                              bend.radius - skin, span)
        assert shape.common(ring).Volume == pytest.approx(ring.Volume, rel=1e-4)
        above = holes._quarter(bend.t, bend.a, bend.centre(part), bend.corner(part), bend.radius - skin,
                               bend.radius - skin - 0.2, span)
        lost = above.Volume - shape.common(above).Volume
        assert lost == pytest.approx(bend.kerfs.count * bend.kerfs.width * 0.2 * height, rel=0.03)
    box = shape.BoundBox                                   # the arc reaches the cabinet's front, the run along it
    assert box.YMin == pytest.approx(0, abs=1e-3) and box.XMax == pytest.approx(190, abs=1e-3)
    assert {"bottom", "shelf_01", "top"} <= set(shown)     # cut round the bend
    model = cad.inspect_cabinet(doc, name)
    assert not model["holes"]["stale"]
    path = tmp_path / "kavis.FCStd"
    cad.save_document(doc, path)
    again = cad.inspect_cabinet(cad.open_document(path), name)
    assert again["parameters"]["bends"] == ["front_left radius=150 extend=40"] or \
        tuple(again["parameters"]["bends"]) == ("front_left radius=150 extend=40",)
    assert not again["holes"]["stale"]


WALL = P["kitchen_wall"].cabinet()


@pytest.mark.parametrize("bends", [("top_left radius=150 extend=40 support=2 cover=3",),
                                   ("top_left radius=150 board=top extend=30", "bottom_right radius=120"),
                                   ("top_front radius=150 extend=40", "bottom_back radius=100"),
                                   ("top_left radius=150 extend=far",)])
def test_the_top_and_bottom_edges_bend_into_valid_solids(cad, bends):
    """Real FreeCAD: a side bent into the top, the top bent down into the side (a run doweled to the side), a top
    bent down at its front, a run to the far side, a lining and formers in the arc: every board one valid solid."""
    from mobilya.cad import holes
    doc = cad.new_project()
    spec = replace(WALL, bends=bends, model_holes=True)
    name = cad.create_cabinet(doc, spec, "Kavis")["name"]
    root = _root(doc, name)
    shown = holes.drilled(root)
    for part in spec.parts():
        if part.bends or part.arc is not None or part.shape:
            shape = shown[part.role].Shape
            assert shape.isValid() and len(shape.Solids) == 1, part.role
    for part in (p for p in spec.parts() if p.bends):
        box = shown[part.role].Shape.BoundBox
        bend = part.bends[0]
        far = [box.XMin, box.YMin, box.ZMin] if bend.s2 > 0 else [box.XMax, box.YMax, box.ZMax]
        corner_a = bend.corner(part)[1]
        assert far[bend.a] == pytest.approx(corner_a, abs=1e-3)      # the arc reaches the cabinet's corner
    lining = next((p for p in spec.parts() if p.arc is not None), None)
    if lining is not None:
        assert shown[lining.role].Shape.Volume == pytest.approx(
            math.pi / 4 * (lining.arc.outer ** 2 - lining.arc.inner ** 2) * lining.size[1], rel=1e-3)
    assert not cad.inspect_cabinet(doc, name)["holes"]["stale"]
