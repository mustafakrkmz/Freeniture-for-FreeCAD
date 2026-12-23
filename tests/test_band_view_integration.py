"""Real FreeCAD GUI: "Show edge bands" draws a strip on every banded edge, follows a change, a hidden door and an
open one, and leaves nothing behind."""
import os
from pathlib import Path

import pytest

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.overrides import Override
from tests.test_xray_integration import _front_view, _part, _settle

pytestmark = pytest.mark.integration


def test_the_banded_edges_are_drawn_on_the_model_and_go_again(cad):
    import FreeCAD
    import FreeCADGui as Gui
    from pivy import coin  # noqa: F401 - RootNode needs it loaded
    from mobilya.services.edge_bands import banded_faces
    from mobilya.ui import band_view, open_close, workbench, xray
    Gui.activateWorkbench("MobilyaWorkbench")
    _settle(200)
    app = workbench.app()
    doc = cad.new_project()
    spec = Cabinet(width=800, height=720, depth=560, door_count=2, shelf_count=2,
                   overrides=(Override("shelf_01", "band_short", 2),))
    cad.create_cabinet(doc, spec)
    _front_view(doc)
    wanted = {p.role for p in spec.parts() if banded_faces(p)}
    side, door = _part(doc, "left"), _part(doc, "door_1")
    before = side.ViewObject.Transparency, side.ViewObject.RootNode.getNumChildren()
    messages = []
    app._message = lambda text, ok=True: messages.append(text)
    try:
        assert band_view.set_bands_shown(app, True)
        _settle(300)
        assert len(band_view._state["nodes"]) == len(wanted)
        assert side.ViewObject.Transparency == band_view.SEE_THROUGH
        assert band_view._state["key"] is not None and band_view._state["key"].isVisible() and "0" in messages[-1]
        action = Gui.Command.get(band_view.COMMAND).getAction()[0]
        assert action.isChecked()
        shots = os.environ.get("BAND_SHOTS")
        if shots:
            view = Gui.getDocument(doc).activeView()
            view.viewIsometric()
            view.fitAll()
            _settle(200)
            view.saveImage(str(Path(shots) / "bands_closed.png"), 1100, 850, "White")
            view.graphicsView().grab().save(str(Path(shots) / "bands_key.png"))
            open_close.toggle()
            _settle(200)
            view.fitAll()
            view.saveImage(str(Path(shots) / "bands_open.png"), 1100, 850, "White")
            open_close.toggle()
        door.ViewObject.Visibility = False
        _settle(500)
        assert len(band_view._state["nodes"]) == len(wanted) - 1            # a hidden door's strips go with it
        door.ViewObject.Visibility = True
        FreeCAD.getDocument(doc).saveAs(str(Path(FreeCAD.getUserAppDataDir()) / "bands.FCStd"))
        _settle(300)
        assert side.ViewObject.Transparency == band_view.SEE_THROUGH        # on again after a save
        assert not band_view.set_bands_shown(app, False)
        _settle(300)
        assert not band_view._state["nodes"] and band_view._state["key"] is None and not action.isChecked()
        assert (side.ViewObject.Transparency, side.ViewObject.RootNode.getNumChildren()) == before
        assert not xray.layers().original
    finally:
        del app._message
        band_view.set_bands_shown(app, False)
        FreeCAD.closeDocument(doc)
