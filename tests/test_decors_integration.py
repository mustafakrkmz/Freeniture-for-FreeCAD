"""Real FreeCAD 1.0 (November 2026): a cabinet made of a maker's decor is drawn in the decor's colour, the material
lists find a decor by a word anywhere in its name (the completer of FreeCAD's Qt), and no photo is needed for that."""
from dataclasses import replace

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.services import decors
from tests.test_stage_o2_integration import gui, settle  # noqa: F401 - fixtures

pytestmark = pytest.mark.integration


def test_a_decor_cabinet_in_its_colour_and_the_searchable_list(gui):
    import FreeCAD
    from mobilya.cad import holes
    from mobilya.cad.edge_colors import rgb
    _, workbench = gui
    controller = workbench.app()
    decor = next(d for d in decors.decors() if d.brand == "Kastamonu Entegre")
    controller.prefs.set(decors.PREFERENCE, False)          # no download in a test: the colour alone
    try:
        controller.new_project()
        controller.form.set_spec(replace(Cabinet(width=600, height=720, depth=560, door_count=1, shelf_count=1),
                                         material=decor.material))
        controller.label_input.setText("Dekor")
        controller.create_cabinet()
        name = controller.selected
        assert name, controller.log.toPlainText()
        controller.paint_edge_bands()
        settle(0.3)
        root = FreeCAD.getDocument(controller.document).getObject(name)
        left = {**holes.panels(root), **holes.drilled(root)}["left"]
        assert tuple(round(v, 2) for v in tuple(left.ViewObject.ShapeColor)[:3]) == \
            tuple(round(v, 2) for v in rgb(decor.hex))
        combo = controller.form.material_inputs["material"]
        assert combo.count() > 700 and combo.currentText() == decor.material
        completer = combo.completer()
        completer.setCompletionPrefix(decor.name.split()[0])
        assert completer.completionCount() >= 1
    finally:
        controller.prefs.set(decors.PREFERENCE, True)
        FreeCAD.closeDocument(controller.document)
