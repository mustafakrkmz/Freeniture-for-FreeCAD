"""Stage BP4 in the panel: a sloped ceiling in the room step, and a bound part between faces at an angle — the board
text ("yamuk 1600/1000 × 600 × 18 mm"), the outline drawing, the corner choices, one Undo step, the narrow panel."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")

import pytest

from mobilya.domain.bound.spec import FaceRef
from mobilya.domain.room import Slope
from mobilya.i18n import tr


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
    w.panel.resize(420, 760)
    w.new_project()
    yield w
    w._catalog_dirty = False
    for widget in (w.panel, w.outputs):
        widget.close()
        widget.deleteLater()


def _mode(window, mode: str):
    choice = window.types.type_choice
    choice.setCurrentIndex(choice.findData(mode))


def _attic(window) -> str:
    """The room step: a closed room with a sloped ceiling over wall 1 (knee wall 1000 mm, 45°)."""
    _mode(window, "room")
    kitchen = window.kitchen
    kitchen.shape.setCurrentIndex(kitchen.shape.findData("closed"))
    for (field, *_), length in zip(kitchen.wall_rows, (3600, 2400, 3600, 2400)):
        field.box.setValue(length)
    kitchen.slope_check.setChecked(True)
    assert not kitchen.slope_row.isHidden()
    kitchen.slope_wall.setCurrentIndex(kitchen.slope_wall.findData(1))
    kitchen.slope_knee.setValue(1000)
    kitchen.slope_angle.setValue(45)
    count = len(window.cad.transactions)
    kitchen.apply_room()
    assert window.cad.transactions[count:] == ["Create room"]
    room = kitchen.room()
    assert room.slopes == (Slope(1, 1000, 45),)
    return window.project["room"]["name"]


def test_the_room_step_makes_a_sloped_ceiling_and_loads_it_back(window):
    _attic(window)
    kitchen = window.kitchen
    kitchen.slope_angle.setValue(40)
    count = len(window.cad.transactions)
    kitchen.apply_room()
    assert window.cad.transactions[count:] == ["Change room"] and kitchen.room().slopes[0].angle == 40
    kitchen._load_room(kitchen.room())
    assert kitchen.slope_check.isChecked() and kitchen.slope_angle.value() == 40
    kitchen.slope_check.setChecked(False)
    kitchen.apply_room()
    assert kitchen.room().slopes == ()


def test_a_partition_under_the_slope_shows_its_shape_and_corners(window):
    room = _attic(window)
    _mode(window, "bound")
    bound = window.bound
    bound._enter_create_mode()
    bound.start.set_face(FaceRef(room, "wall_4", "-y"))
    bound.start.gap.setValue(800)
    bound.span_a.first.set_face(FaceRef(room, "wall_1", "-y"))
    bound.span_a.kind.setCurrentIndex(bound.span_a.kind.findData("size"))
    bound.span_a.size.setValue(600)
    bound.span_b.first.set_face(FaceRef(room, "floor", "+z"))
    bound.span_b.kind.setCurrentIndex(bound.span_b.kind.findData("face"))
    bound.span_b.second.set_face(FaceRef(room, "slope_1", "-z"))
    text = bound.preview.text()
    assert text.startswith(tr("{shape} {length} × {width} × {thickness} mm", shape=tr("trapezoid"),
                              length="1600/1000", width="600", thickness="18")), text
    shape = bound.shape
    assert not shape.isHidden() and not shape.drawing.isHidden() and len(shape.drawing.points) == 4
    assert not shape.choices["b2"].isHidden() and shape.choices["a1"].isHidden()
    assert tr("Sloped ceiling {number}", number=1) in shape.labels["b2"].text()
    # Both drawings paint the outline (the shape box and the joints' drawing).
    for drawing in (shape.drawing, bound.joints.drawing):
        drawing.resize(380, 160)
        image = drawing.grab().toImage()
        middle = image.height() // 2
        assert image.width() > 100 and len({image.pixel(x, middle) for x in range(0, image.width(), 4)}) > 2
    # Square at the nearest point: the board is a plain rectangle under the slope.
    shape.choices["b2"].setCurrentIndex(shape.choices["b2"].findData("square"))
    assert bound.spec().corners == (("b2", "square"),)
    assert "600 × 1000 × 18 mm" in bound.preview.text() or "1000 × 600 × 18 mm" in bound.preview.text()
    shape.choices["b2"].setCurrentIndex(shape.choices["b2"].findData("cut"))
    bound.label_input.setText("Bölme")
    count = len(window.cad.transactions)
    bound.create_part()
    assert window.cad.transactions[count:] == ["Create bound part"]
    assert tr("trapezoid") in bound.part_list.item(0).text()
    # Up to the point: a direction without a size of its own.
    bound.span_a.sense.setCurrentIndex(bound.span_a.sense.findData("point"))
    assert not bound.span_a.size.isEnabled()


def test_the_shape_box_fits_the_narrow_panel(window):
    room = _attic(window)
    _mode(window, "bound")
    bound = window.bound
    bound._enter_create_mode()
    bound.advanced.setChecked(True)                                  # the shape: under 'Advanced'
    bound.start.set_face(FaceRef(room, "wall_4", "-y"))
    bound.span_a.first.set_face(FaceRef(room, "wall_1", "-y"))
    bound.span_a.kind.setCurrentIndex(bound.span_a.kind.findData("size"))
    bound.span_b.first.set_face(FaceRef(room, "floor", "+z"))
    bound.span_b.kind.setCurrentIndex(bound.span_b.kind.findData("face"))
    bound.span_b.second.set_face(FaceRef(room, "slope_1", "-z"))
    window.panel.show()
    window.panel.resize(420, 760)
    from mobilya.ui.qt import QApplication
    QApplication.processEvents()
    assert bound.shape.isVisible()
    assert bound.shape.sizeHint().width() <= 420 and bound.shape.width() <= 420
    window.panel.hide()


def test_the_wall_elevations_show_what_the_slope_cuts_off(qt_app):
    from dataclasses import replace
    from mobilya.domain.room import preset
    from mobilya.ui.qt import QColor, QImage, QPainter, QRectF
    from mobilya.ui.room_drawings import paint_wall_elevation
    room = replace(preset("closed", (3600, 2400, 3600, 2400), height=2600), slopes=(Slope(1, 1000, 45),))
    images = []
    for current in (room, replace(room, slopes=())):
        image = QImage(720, 520, QImage.Format.Format_ARGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        paint_wall_elevation(painter, QRectF(0, 0, 720, 520), current, [], 2)
        painter.end()
        images.append(image)
    # Wall 2 meets the knee wall at its start: the sloped room shows white where the slope cut the wall's corner.
    differs = sum(1 for x in range(0, 720, 6) for y in range(0, 520, 6) if images[0].pixel(x, y) != images[1].pixel(x, y))
    assert differs > 50
