"""Real FreeCAD (October 2026): a wardrobe with a hanging rail and a pull-out basket, and a wall unit with a lift-up
flap, are built with their fittings as objects of their own; a rebuild without them takes them away."""
import pytest

from mobilya.domain.cabinet import Cabinet

pytestmark = pytest.mark.integration


def _roles(doc):
    import FreeCAD
    return {getattr(o, "FurnitureRole", ""): o for o in FreeCAD.getDocument(doc).Objects}


def test_interior_fittings_in_freecad(cad):
    import FreeCADGui as Gui
    Gui.activateWorkbench("MobilyaWorkbench")
    doc = cad.new_project()
    spec = Cabinet(width=1000, height=2200, depth=600, plinth_height=80, partition_count=1, door_count=1,
                   bay_shelves=(1, 5), gap_fittings="1001:rail;2001:basket")
    made = cad.create_cabinet(doc, spec)
    roles = _roles(doc)
    assert {"gap_1_1::rail", "gap_2_1::basket"} <= set(roles)
    rail = roles["gap_1_1::rail"]
    assert rail.Shape.isValid() and rail.Shape.BoundBox.ZMax < 1131 - 30       # clear of the shelf above
    from dataclasses import replace
    cad.resize_cabinet(doc, made["name"], replace(spec, gap_fittings=()))
    assert not {"gap_1_1::rail", "gap_2_1::basket"} & set(_roles(doc))
    wall = cad.create_cabinet(doc, Cabinet(width=900, height=360, depth=330, door_count=1, shelf_count=0,
                                           hinge_side="top"))
    assert wall and {"door_1::lift_left", "door_1::lift_right"} <= set(_roles(doc))
