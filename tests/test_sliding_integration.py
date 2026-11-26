"""Real FreeCAD (October 2026): a sliding wardrobe is built with its doors in two channels, the double track and the
flush pulls as fittings, the inside behind the track, and its doors slide in the 3D view only."""
import pytest

from mobilya.domain.presets import PRESETS_BY_KEY
from tests.test_xray_integration import _front_view, _part, _settle

pytestmark = pytest.mark.integration


def test_a_sliding_wardrobe_in_freecad(cad):
    import FreeCAD
    import FreeCADGui as Gui
    from mobilya.ui import open_close
    Gui.activateWorkbench("MobilyaWorkbench")
    doc = cad.new_project()
    spec = PRESETS_BY_KEY["sliding_wardrobe"].cabinet()
    cad.create_cabinet(doc, spec)
    _front_view(doc)
    document = FreeCAD.getDocument(doc)
    rear, front = _part(doc, "door_1"), _part(doc, "door_2")
    assert rear.Placement.Base.y - front.Placement.Base.y == spec.sliding_spec.pitch      # two channels
    assert _part(doc, "partition_1").Placement.Base.y == spec.sliding_spec.track_depth     # behind the track
    roles = {getattr(o, "FurnitureRole", "") for o in document.Objects}
    assert {"bottom::track", "top::track", "door_1::pull", "door_2::pull"} <= roles
    assert not any(role.endswith("::handle") for role in roles)
    undo = document.UndoCount
    Gui.Selection.clearSelection()
    assert open_close.toggle() == "opened" and open_close.open_count(document) == 2
    assert rear.ViewObject.RootNode.getChild(0).getTypeId().getName() == "Transform"
    assert open_close.toggle() == "closed" and document.UndoCount == undo
    _settle()
