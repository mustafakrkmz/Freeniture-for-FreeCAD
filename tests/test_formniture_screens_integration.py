"""Pictures of Formniture in a real FreeCAD for a person to look at (not run by default: FORMNITURE_SCREENS names the
folder the pictures go to)."""
import os
from pathlib import Path

import pytest

from tests.test_formniture_integration import CABINET, _pick  # noqa: F401
from tests.test_stage_bp2_integration import choose, click, documents, gui, settle  # noqa: F401 (fixtures)

pytestmark = pytest.mark.integration
FOLDER = os.environ.get("FORMNITURE_SCREENS", "")


@pytest.mark.skipif(not FOLDER, reason="set FORMNITURE_SCREENS to a folder to take the pictures")
def test_pictures(gui, documents):
    import FreeCAD
    import FreeCADGui
    from formniture.ui import workbench as formniture
    app = gui.app()
    choose(app.solid.type_choice, "cabinet")
    app.new_project()
    app.form.set_spec(CABINET)
    app.label_input.setText("Formniture")
    app.create_cabinet()
    settle()
    window = FreeCADGui.getMainWindow()
    window.resize(1500, 950)
    folder = Path(FOLDER)
    folder.mkdir(parents=True, exist_ok=True)
    assert app.show_part_page(["door_1"])
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.6)
    window.grab().save(str(folder / "1_freeniture_part_page.png"))
    click(app.part_page.buttons["formniture"])
    settle(1.0)
    panel = formniture.panel()
    _pick(panel, "Cathedral")
    settle(1.5)
    FreeCADGui.activeDocument().activeView().viewFront()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.6)
    window.grab().save(str(folder / "2_formniture_editing.png"))
    view = FreeCADGui.activeDocument().activeView()
    view.saveImage(str(folder / "2b_view_front.png"), 1000, 800, "White")
    view.viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.6)
    view.saveImage(str(folder / "3_view_iso.png"), 1000, 800, "White")
    click(panel.all_button)
    settle(1.5)
    FreeCADGui.activeDocument().activeView().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.6)
    window.grab().save(str(folder / "4_back_in_freeniture.png"))
    FreeCADGui.activeDocument().activeView().saveImage(str(folder / "4b_view_iso.png"), 1000, 800, "White")
    doc = FreeCAD.getDocument(app.document)
    assert doc is not None
