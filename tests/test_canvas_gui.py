"""The canvas page (in-memory FreeCAD): draw a boundary, select a space, split it, drag a line with a live preview (a
place that does not fit is never sent), share a space out equally, give a space its depth and its own panel."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.canvas.design import Design, layout
from mobilya.ui.qt import QPointF, Qt, QtTest


@pytest.fixture(scope="module")
def qt_app():
    from mobilya.ui.qt import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.panel.resize(420, 900)
    w.new_project()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _open(window):
    choice = window.solid.type_choice
    choice.setCurrentIndex(choice.findData("canvas"))
    return window.canvas


def _design(window):
    model = next(m for m in window.project["canvases"])
    return Design.from_json(model["design"])


def _pixel(view, x, z):
    scale, dx, dy = view._frame()
    return QPointF(dx + x * scale, dy + (view._shown().height - z) * scale).toPoint()


def test_draw_split_drag_and_share_out_equally(window):
    canvas = _open(window)
    assert not canvas.page.isHidden() and window.cabinet_page.isHidden() and window.bound.page.isHidden()
    assert not canvas.new_box.isHidden()                       # no canvas yet: the new one is offered
    canvas.new_size["width"].setValue(1800)
    canvas.new_size["height"].setValue(600)
    canvas.new_size["depth"].setValue(450)
    canvas.create_button.click()
    assert window.cad.transactions[-1] == "Create canvas" and canvas.selected == "Canvas"
    assert canvas.new_box.isHidden() and canvas.view.design is not None
    view = canvas.view
    view.resize(400, 200)
    QtTest.QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=_pixel(view, 900, 300))
    assert view.selection == ("space", "S1") and canvas.context.currentIndex() == 1
    canvas.equal_buttons["x"].click()                          # a shared panel in the middle (a share of 0.5)
    design = _design(window)
    assert design.divider("D1").kind == "shared" and layout(design).lines["D1"].at.value == 900
    # Drag the line: the preview follows; released, one step puts the left space's clear width where it was dropped.
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=_pixel(view, 900, 300))
    assert view.selection == ("divider", "D1") and canvas.context.currentIndex() == 2
    view.drag_to("D1", 1200, 300)
    assert layout(view.preview).lines["D1"].at.value == 1200 and window.cad.transactions[-1] == "Change canvas"
    count = len(window.cad.transactions)
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=_pixel(view, 1200, 300))
    assert len(window.cad.transactions) == count + 1
    design = _design(window)
    assert design.divider("D1").rule == "width_low" and layout(design).lines["D1"].at.value == 1200
    # Pushed past where the right space still fits, it stops there and says why; released, it goes there.
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=_pixel(view, 1200, 300))
    view.drag_to("D1", 1790, 300)
    stop = layout(view.preview).lines["D1"].at.value
    assert not view._wrong and 1700 < stop < 1790 and "50 mm" in view._gesture["words"]
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=_pixel(view, 1790, 300))
    assert len(window.cad.transactions) == count + 2 and layout(_design(window)).lines["D1"].at.value == stop
    view.drag_to("D1", 1200, 300)                             # back where it was for the next steps
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=_pixel(view, 1200, 300))
    assert layout(_design(window)).lines["D1"].at.value == 1200
    # The right space shared out into three equal spaces, side by side.
    view.select("space", "S3")
    canvas.equal_count.setValue(3)
    canvas.equal_buttons["x"].click()
    design = _design(window)
    widths = [round(layout(design).regions[s].clear[0][1].value - layout(design).regions[s].clear[0][0].value, 1)
              for s in ("S4", "S6", "S7")]
    assert len(set(widths)) == 1
    # Its own depth and panel, typed: one step each.
    view.select("space", "S6")
    canvas.space_depth.setValue(300)
    canvas.space_button.click()
    assert _design(window).space("S6").depth == 300
    view.select("space", "S2")
    assert not canvas.edge_checks["right"].isEnabled()        # the shared panel D1 is its right side
    canvas.edge_checks["top"].setChecked(True)
    assert dict(_design(window).space("S2").edges) == {"top": 18}
    keys = {m.get("canvas_key") for m in window.project["bound"]}
    assert {"D1", "D2", "D3", "S2:top"} <= keys
    # The line typed exactly in another rule's terms: it stays where it is until applied.
    view.select("divider", "D1")
    canvas.rule.setCurrentIndex(canvas.rule.findData("from_low"))
    assert canvas.value.value() == 1200
    canvas.value.setValue(1000)
    canvas.place_button.click()
    assert layout(_design(window)).lines["D1"].at.value == 1000


def test_doors_drawers_and_the_front_settings_on_the_page(window):
    canvas = _open(window)
    canvas.new_size["width"].setValue(1200)
    canvas.new_size["height"].setValue(720)
    canvas.new_size["depth"].setValue(560)
    canvas.create_button.click()
    view = canvas.view
    view.resize(400, 240)
    view.select("space", "S1")
    canvas.equal_buttons["x"].click()
    view.select("space", "S2")
    canvas.function.setCurrentIndex(canvas.function.findData("doors"))       # shelves and doors, both 0 at first
    assert canvas.shelf_count.value() == 0 and canvas.door_count.value() == 0 and canvas.hinge.isHidden()
    canvas.door_count.setValue(2)
    assert canvas.hinge.isHidden()                             # two doors hang on their outer sides
    canvas.door_count.setValue(1)
    assert not canvas.hinge.isHidden()
    canvas.hinge.setCurrentIndex(canvas.hinge.findData("left"))
    canvas.shelf_count.setValue(1)
    canvas.function_button.click()
    space = _design(window).space("S2")
    assert (space.function, space.fronts, space.hinge, space.shelves) == ("doors", 1, "left", 1)
    view.select("space", "S3")
    canvas.function.setCurrentIndex(canvas.function.findData("drawers"))
    assert canvas.hinge.isHidden() and canvas.shelf_count.isHidden() and canvas.drawer_count.maximum() == 8
    canvas.drawer_count.setValue(3)
    canvas.function_button.click()
    keys = {m.get("canvas_key") for m in window.project["bound"]}
    assert {"S2:door1", "S3:drawer1", "S3:drawer3_bottom"} <= keys
    # Refused (eight drawers leave boxes too low): the design stays as it was and the page says why.
    count = len(window.cad.transactions)
    canvas.drawer_count.setValue(8)
    canvas.function_button.click()
    assert len(window.cad.transactions) == count and "çekmece kutusu" in canvas.status.text()
    view.select("", "")                                        # nothing selected: the furniture as a whole
    canvas.fronts_box.set_expanded(True)
    assert canvas.context.currentIndex() == 0 and not canvas.fronts_box.body.isHidden()
    canvas.fit.setCurrentIndex(canvas.fit.findData("inset"))
    canvas.handle.setCurrentIndex(canvas.handle.findData("knob"))
    canvas.fronts_button.click()
    assert _design(window).fronts.fit == "inset" and _design(window).fronts.handle == "knob", canvas.status.text()
    view.grab()                                                # the fronts are drawn without an error


def test_the_boundary_box_a_sloped_top_and_templates_on_the_page(window):
    canvas = _open(window)
    index = canvas.new_template.findData("attic")
    assert index > 0
    canvas.new_template.setCurrentIndex(index)
    assert canvas.new_size["width"].value() == 2400 and not canvas.new_sides["left"].isEnabled()
    canvas.new_size["width"].setValue(2600)
    canvas.create_button.click()
    assert window.cad.transactions[-1] == "Create canvas"
    design = _design(window)
    assert design.width == 2600 and design.top[-1] == (2600, 2200)
    canvas.boundary_box.set_expanded(True)
    assert not canvas.boundary_box.body.isHidden() and canvas.top_text.text().startswith("0:1000")
    canvas.view.resize(400, 300)
    canvas.view.grab()                                         # the sloped boundary is drawn
    canvas.top_text.setText("0:1400; 1600:2200; 2600:2200")
    canvas.top_button.click()
    assert _design(window).top[0] == (0, 1400)
    canvas.size_boxes["depth"].setValue(500)
    canvas.resize_button.click()
    assert _design(window).depth == 500
    canvas.top_text.setText("0:abc")
    canvas.top_button.click()
    assert "nokta" in canvas.status.text()                     # read back as a list of points, or refused
    canvas.template_name.setText("Çatı dolabım")
    canvas.template_button.click()
    from mobilya.services import canvas_templates
    keys = [t.key for t in canvas_templates.templates(window.settings.data_dir)]
    assert "cati_dolabim" in keys, canvas.status.text()
    canvas.new_box.show()
    canvas.refresh()
    assert canvas.new_template.findData("cati_dolabim") > 0


def test_the_page_scrolls_when_it_is_taller_than_the_panel(window, qt_app):
    canvas = _open(window)
    window.panel.resize(420, 600)
    window.panel.show()
    canvas.new_size["width"].setValue(1200)
    canvas.create_button.click()
    canvas.view.select("", "")
    canvas.fronts_box.set_expanded(True)
    canvas.boundary_box.set_expanded(True)
    canvas.start_box.set_expanded(True)
    qt_app.processEvents()
    bar = canvas.scroll.verticalScrollBar()
    assert bar.maximum() > 0                                   # more than the panel shows: it scrolls
    bar.setValue(bar.maximum())
    qt_app.processEvents()
    assert bar.value() == bar.maximum()
    assert canvas.status.parent() is not canvas.scroll.widget()   # the status line stays in sight
    window.panel.hide()
