"""November 2026, in the real FreeCAD GUI: the cabinet size beside the cabinet, the tape measure snapping to the
corners of a real cabinet and measuring between them, its shortcuts free of FreeCAD's own."""
import pytest

from mobilya.i18n import tr

pytestmark = pytest.mark.integration

from tests.test_gui_integration import gui, ok, settle  # noqa: E402,F401 (fixtures)


def _corner_pixel(view, point):
    import FreeCAD
    x, y = view.getPointOnScreen(FreeCAD.Vector(*point))
    return int(x), int(y)


def test_the_tape_snaps_to_the_corners_and_measures(gui):
    FreeCADGui, workbench = gui
    from mobilya.domain.cabinet import Cabinet
    from mobilya.ui import measure
    controller = workbench.app()
    ok(controller, controller.new_project)
    controller.form.set_spec(Cabinet(width=600, height=720, depth=560, plinth_height=0, door_count=0, shelf_count=0))
    ok(controller, controller.create_cabinet)
    view = FreeCADGui.getDocument(controller.document).activeView()
    view.viewIsometric()
    view.fitAll()
    settle()
    # the cabinet size: drawn and said
    text = measure.show_sizes(controller)
    assert "600" in text and "720" in text and measure.sizes_shown()
    assert measure.show_sizes(controller) == "" and not measure.sizes_shown()        # pressed again: gone
    # the tape: the front top corners of the top, clicked a few pixels off, snap to the corners
    assert measure.set_tape(True) and measure.tape() is not None
    tool = measure.tape()
    left, right = (0.0, 0.0, 720.0), (600.0, 0.0, 720.0)
    x, y = _corner_pixel(view, left)
    picked = tool.pick((x + 3, y - 3))
    assert picked is not None and picked[1] == "end" and max(abs(a - b) for a, b in zip(picked[0], left)) < 0.01
    assert tool.click((x + 3, y - 3)) == ""                       # the first point
    x, y = _corner_pixel(view, right)
    message = tool.click((x - 3, y - 3))
    assert message.startswith(tr("Distance: {reading}", reading="")[:5]) and "600" in message
    assert tr("along {axis}", axis="X") in message
    assert tool.done and len(tool.done) == 1
    # a real mouse click on the view: it measures and selects nothing
    from mobilya.ui.qt import QPoint, QTest, Qt
    viewport = view.graphicsView().viewport()
    ratio = viewport.devicePixelRatioF() if hasattr(viewport, "devicePixelRatioF") else 1.0
    x, y = _corner_pixel(view, left)
    FreeCADGui.Selection.clearSelection()
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(x / ratio), int(viewport.height() - y / ratio)))
    settle(0.3)
    assert tool.first is not None and max(abs(a - b) for a, b in zip(tool.first, left)) < 0.01
    assert not FreeCADGui.Selection.getSelection()               # measuring selects nothing
    measure.set_tape(False)
    assert measure.tape() is None


def test_the_shortcuts_are_freecads_own_nowhere(gui):
    FreeCADGui, _ = gui
    taken = {}
    for name in FreeCADGui.Command.listAll():
        command = FreeCADGui.Command.get(name)
        shortcut = command.getShortcut() if command is not None else ""
        if shortcut:
            taken.setdefault(shortcut.replace(" ", ""), []).append(name)
    assert taken.get("M,S") == ["Mobilya_CabinetSize"] and taken.get("M,T") == ["Mobilya_Tape"]
