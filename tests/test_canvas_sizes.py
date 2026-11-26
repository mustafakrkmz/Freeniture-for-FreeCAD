"""Sizes on the canvas (October 2026): the outer width and height always, the length of every board behind a check box
that is remembered; a size is written inside the furniture, clear of the boards crossing it."""
from mobilya.domain.canvas.design import layout
from mobilya.ui.canvas_view import board_sizes, label_place
from mobilya.ui.qt import QImage, QPainter, QPointF, Qt, QtTest
from tests.test_canvas_gui import _design, _open, qt_app, window  # noqa: F401 - fixtures


def _furniture(window):
    """1800 × 720 split in two by an upright, its left space by a shelf panel."""
    canvas = _open(window)
    canvas.new_size["width"].setValue(1800)
    canvas.new_size["height"].setValue(720)
    canvas.create_button.click()
    view = canvas.view
    view.resize(520, 300)

    def pixel(x, z):
        scale, dx, dy = view._frame()
        return QPointF(dx + x * scale, dy + (view._shown().height - z) * scale).toPoint()

    QtTest.QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=pixel(900, 300))
    canvas.equal_buttons["x"].click()
    QtTest.QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=pixel(400, 300))
    canvas.equal_buttons["z"].click()
    return canvas, view


def _written(view) -> int:
    image = QImage(view.size(), QImage.Format.Format_RGB32)
    painter = QPainter(image)
    try:
        return view._paint_sizes(painter, view.design, view._solved)
    finally:
        painter.end()


def test_outer_sizes_always_and_board_sizes_by_the_check_box(window):
    canvas, view = _furniture(window)
    design = _design(window)
    sizes = board_sizes(design, layout(design))
    lengths = sorted(length for _, _, length in sizes)
    assert lengths == sorted([720, 720, 1800, 1800, 684, 873])      # sides, bottom and top, the upright, the panel
    assert canvas.sizes.isChecked() and view.show_sizes and _written(view) == 2 + len(sizes)
    canvas.sizes.setChecked(False)
    assert not view.show_sizes and _written(view) == 2 and window.prefs.get("canvas_sizes") is False
    # The outer box stays inside the widget with room for its dimensions below and on the left.
    box = view._rect(0, design.width, 0, design.height)
    assert box.left() >= 24 and box.bottom() <= view.height() - 24


def test_a_size_sits_inside_the_furniture_clear_of_crossing_boards(window):
    _, view = _furniture(window)
    design = _design(window)
    sizes = board_sizes(design, layout(design))
    right = next(i for i, (r, d, _) in enumerate(sizes) if d == "v" and r[1] >= design.width - 1e-6)
    top = next(i for i, (r, d, _) in enumerate(sizes) if d == "h" and r[3] >= design.height - 1e-6)
    assert label_place(design, sizes, right, 20)[1] == -1 and label_place(design, sizes, top, 20)[1] == -1
    bottom = next(i for i, (r, d, _) in enumerate(sizes) if d == "h" and r[2] <= 1e-6)
    along, side = label_place(design, sizes, bottom, 20)
    upright = next(r for r, d, length in sizes if d == "v" and length == 684)
    assert side == 1 and not upright[0] - 30 <= along <= upright[1] + 30     # not on the upright standing on it
