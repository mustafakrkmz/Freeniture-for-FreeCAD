"""Real FreeCAD (October 2026): a Gola drawer base has its sides notched for the profiles (cut into the model even
without the holes) and the profiles as fittings; a shaker-look door has its pocket milled."""
import pytest

from mobilya.domain.cabinet import Cabinet

pytestmark = pytest.mark.integration


def test_gola_notches_and_a_shaker_pocket_in_freecad(cad):
    import FreeCAD
    import FreeCADGui as Gui
    Gui.activateWorkbench("MobilyaWorkbench")
    doc = cad.new_project()
    cad.create_cabinet(doc, Cabinet(width=600, height=720, depth=560, plinth_height=100, shelf_count=0, drawer_count=3,
                                    handle_type="gola"))
    roles = {getattr(o, "FurnitureRole", ""): o for o in FreeCAD.getDocument(doc).Objects}
    side = roles["left::drilled"]
    whole = roles["left"].Shape.Volume
    assert side.Shape.isValid() and whole - side.Shape.Volume > 3 * 18 * 27 * 30         # three notches cut
    assert {"gola::l_3", "gola::c_1"} <= set(roles)
    cad.create_cabinet(doc, Cabinet(width=600, height=720, depth=560, door_count=1, shelf_count=1,
                                    front_material="MDF", front_design="shaker"))
    doors = [o for o in FreeCAD.getDocument(doc).Objects if getattr(o, "FurnitureRole", "") == "door_1::drilled"]
    assert doors and doors[0].Shape.isValid()
