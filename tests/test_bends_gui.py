"""November 2026 in the panel (in-memory FreeCAD): a cabinet's edges bent on the cube of bent edges: an edge clicked
on the cube, its radius, the board that bends, where it ends, formers and a lining; the kerfs set (and kept as the
default of new bends); a radius tighter than the kerfs close or two bent edges meeting at a corner refused in the
window; the bends taken off again."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.presets import PRESETS_BY_KEY as P


@pytest.fixture
def window(qt_app, tmp_path):  # noqa: F811
    from mobilya.settings import Settings
    from mobilya.ui.app import MobilyaApp
    from tests.api_fakes import ApiCad
    w = MobilyaApp(Settings(output_dir=tmp_path, data_dir=tmp_path / "data"), cad=ApiCad())
    w.panel.resize(420, 760)
    w.new_project()
    w.form.set_spec(P["kitchen_wall"].cabinet())
    w.create_cabinet()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


from tests.test_stage_bp1_gui import qt_app  # noqa: E402,F401 (fixture)


def _spec(window):
    from mobilya.domain.cabinet import Cabinet
    return Cabinet(**next(c for c in window.project["cabinets"] if c["name"] == window.selected)["parameters"])


def _click(view, edge):
    from mobilya.ui.qt import QPointF, QtTest, Qt
    view.resize(420, 420)
    point = view.edge_point(edge)
    QtTest.QTest.mouseClick(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point.toPoint())


def test_an_edge_clicked_on_the_cube_is_bent_with_its_settings(window):
    assert window.can("bends")                          # the toolbar's Bent edges… button
    dialog = window.bend_dialog()
    _click(dialog.cube, "top_left")
    assert dialog.chosen == "top_left" and not dialog.on.isChecked()
    dialog.on.setChecked(True)
    dialog.radius.setValue(20)
    assert "⚠" in dialog.words.text() and not dialog.buttons.button(dialog.buttons.StandardButton.Ok).isEnabled()
    dialog.radius.setValue(150)
    dialog.ending.setCurrentIndex(dialog.ending.findData("measure"))
    dialog.extend.setValue(30)
    dialog.board.setCurrentIndex(dialog.board.findData("top"))
    dialog.support.setValue(2)
    dialog.cover.setValue(3)
    assert dialog.cube.radii == {"top_left": 150}
    _click(dialog.cube, "front_left")                   # meets the bent top left edge at a corner
    dialog.on.setChecked(True)
    assert "⚠" in dialog.problem.text()
    dialog.on.setChecked(False)
    assert not dialog.problem.text()
    dialog.set_kerf((6.0, 8.5, 2.0), default=True)
    assert window.apply_bends(dialog.texts(), dialog.kerf, dialog.kerf_default)
    spec = _spec(window)
    assert spec.bends == ("top_left radius=150 extend=30 board=top support=2 cover=3",)
    assert (spec.kerf_pitch, window.prefs.get("kerfs")) == (8.5, [6.0, 8.5, 2.0])
    parts = {p.role: p for p in spec.parts()}
    assert parts["top"].bends and parts["bend_cover_top_left"].arc is not None and "bend_support_top_left_2" in parts
    again = window.bend_dialog()
    assert again.chosen == "top_left" and again.on.isChecked() and again.support.value() == 2
    again.clear()
    assert window.apply_bends(again.texts(), again.kerf)
    assert _spec(window).bends == ()


def test_this_part_opens_the_cube_at_the_board_s_edge(window):
    window.apply_bends(("top_front radius=120 extend=40",), (6.0, 10.0, 2.0))
    assert window.show_part_page(["top"])
    button = window.part_page.controls["bend"]
    opened = []
    window.open_bends = lambda edge="": opened.append(edge) or True
    window.part_page.bend_requested.disconnect()
    window.part_page.bend_requested.connect(window.open_bends)
    button.click()
    assert opened == ["top_front"]


def test_the_cube_turns_and_draws_the_round_edges(qt_app):  # noqa: F811
    from mobilya.ui.bend_cube import CubeView
    from mobilya.ui.qt import QImage
    view = CubeView((600, 720, 320))
    view.resize(400, 400)
    view.set_state({"top_left": 150, "front_right": 80}, "top_left")
    image = QImage(400, 400, QImage.Format.Format_ARGB32)
    view.render(image)
    before = view.edge_point("top_left")
    view.turn(0.4, 0.5)
    assert view.edge_point("top_left") != before
    assert view.edge_at(view.edge_point("front_right")) == "front_right"
