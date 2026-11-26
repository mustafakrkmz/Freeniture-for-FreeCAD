"""Small pictures for the form's choices and sizes (November 2026): where the top and the bottom lie, which way a
board reaches past the carcass, and the height, width and depth of the cabinet. Drawn with QPainter (no files), sharp
on any screen; the choice's words stay its tooltip and its name for screen readers."""
from .qt import QColor, QIcon, QPainter, QPen, QPixmap, QPointF, QPolygonF, QRectF, Qt

BOARD = QColor("#d9bf8f")
EDGE = QColor("#7a6240")
ACCENT = QColor("#2563a8")
ACCENT_FILL = QColor("#9cc0e6")
PALE = QColor("#eef1f5")
PALE_EDGE = QColor("#aeb8c4")
SIZE = (44, 34)
SCALE = 3                      # drawn three times as large: sharp on high-density screens


def _canvas(width: int, height: int) -> tuple[QPixmap, QPainter]:
    pixmap = QPixmap(width * SCALE, height * SCALE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(SCALE, SCALE)
    return pixmap, painter


def _done(pixmap: QPixmap, painter: QPainter) -> QPixmap:
    painter.end()
    pixmap.setDevicePixelRatio(SCALE)
    return pixmap


def _board(painter: QPainter, rect: QRectF, kind: str = "board") -> None:
    fill, edge = {"board": (BOARD, EDGE), "accent": (ACCENT_FILL, ACCENT), "pale": (PALE, PALE_EDGE)}[kind]
    painter.setPen(QPen(edge, 1.1))
    painter.setBrush(fill)
    painter.drawRect(rect)


def _arrow(painter: QPainter, a: QPointF, b: QPointF, colour: QColor = ACCENT) -> None:
    """A dimension line from ``a`` to ``b`` with heads at both ends."""
    painter.setPen(QPen(colour, 1.4))
    painter.drawLine(a, b)
    painter.setBrush(colour)
    for tip, tail in ((a, b), (b, a)):
        dx, dy = tip.x() - tail.x(), tip.y() - tail.y()
        length = max((dx * dx + dy * dy) ** 0.5, 1e-6)
        ux, uy = dx / length, dy / length
        size = 3.6
        left = QPointF(tip.x() - ux * size - uy * size * 0.6, tip.y() - uy * size + ux * size * 0.6)
        right = QPointF(tip.x() - ux * size + uy * size * 0.6, tip.y() - uy * size - ux * size * 0.6)
        painter.drawPolygon(QPolygonF([tip, left, right]))


def mount_icon(board: str, mode: str) -> QIcon:
    """The cabinet from the front: ``board`` "top" or "bottom" (drawn blue) lying between the sides, over (under)
    both, or over (under) the left or the right side only."""
    pixmap, p = _canvas(*SIZE)
    t, x0, x1, y0, y1 = 4.0, 6.0, 38.0, 4.0, 30.0
    if board == "top":
        on_left, on_right = mode in ("over", "over_left"), mode in ("over", "over_right")
    else:
        on_left, on_right = mode in ("under", "under_left"), mode in ("under", "under_right")
    top_side = board == "top"
    # The sides: shortened where the board lies over (under) them.
    for left_side, on in ((True, on_left), (False, on_right)):
        x = x0 if left_side else x1 - t
        top = y0 + (t if on and top_side else 0.0)
        bottom = y1 - (t if on and not top_side else 0.0)
        _board(p, QRectF(x, top, t, bottom - top))
    # The other board, pale, between the sides.
    other_y = y1 - t if top_side else y0
    _board(p, QRectF(x0 + t, other_y, x1 - x0 - 2 * t, t), "pale")
    # The board itself.
    left = x0 if on_left else x0 + t
    right = x1 if on_right else x1 - t
    y = y0 if top_side else y1 - t
    _board(p, QRectF(left, y, right - left, t), "accent")
    return QIcon(_done(pixmap, p))


def overhang_icon(where: str, board: str = "top") -> QPixmap:
    """A board reaching past the carcass: ``where`` front, back (seen from the side), left or right (from the
    front)."""
    pixmap, p = _canvas(30, 24)
    t = 3.5
    y = 3.0 if board == "top" else 24 - 3.0 - t
    if where in ("left", "right"):
        _board(p, QRectF(8, 3 if board == "bottom" else 3 + t, t, 18 - t), "board")
        _board(p, QRectF(26 - 8 - t, 3 if board == "bottom" else 3 + t, t, 18 - t), "board")
        reach = QRectF(2, y, 26, t) if where == "left" else QRectF(4, y, 26, t)
        _board(p, reach, "accent")
        arrow_y = 24 - 4.0 if board == "top" else 4.0
        a, b = (QPointF(2, arrow_y), QPointF(8, arrow_y)) if where == "left" else (QPointF(22, arrow_y),
                                                                                 QPointF(28, arrow_y))
        _arrow(p, a, b)
    else:                       # seen from the left: the front on the left, the back on the right
        _board(p, QRectF(8, 3 if board == "bottom" else 3 + t, 14, 18 - t), "board")
        reach = QRectF(2, y, 20, t) if where == "front" else QRectF(8, y, 20, t)
        _board(p, reach, "accent")
        arrow_y = 24 - 4.0 if board == "top" else 4.0
        a, b = (QPointF(2, arrow_y), QPointF(8, arrow_y)) if where == "front" else (QPointF(22, arrow_y),
                                                                                  QPointF(28, arrow_y))
        _arrow(p, a, b)
    return _done(pixmap, p)


def size_icon(axis: str) -> QPixmap:
    """A box in a slant view with its height, width or depth marked."""
    pixmap, p = _canvas(30, 26)
    dx, dy = 7.0, 5.0                       # the slant of the depth
    front = QRectF(4, 9, 16, 14)
    back = front.translated(dx, -dy)
    p.setPen(QPen(PALE_EDGE, 1.0))
    p.setBrush(PALE)
    p.drawPolygon(QPolygonF([front.topLeft(), back.topLeft(), back.topRight(), front.topRight()]))
    p.drawPolygon(QPolygonF([front.topRight(), back.topRight(), back.bottomRight(), front.bottomRight()]))
    p.setPen(QPen(EDGE, 1.0))
    p.setBrush(BOARD)
    p.drawRect(front)
    if axis == "height":
        _arrow(p, QPointF(1.5, front.top()), QPointF(1.5, front.bottom()))
    elif axis == "width":
        _arrow(p, QPointF(front.left(), 25), QPointF(front.right(), 25))
    else:
        _arrow(p, QPointF(front.right() + 2.5, front.bottom() + 1.5),
               QPointF(back.right() + 2.5, back.bottom() + 1.5))
    return _done(pixmap, p)


def box_flaps_icon(style: str) -> QIcon:
    """November 2026: a cardboard box seen from above, its top flaps closing: FEFCO 0201 the two long flaps meet in
    the middle, 0202 they overlap a little (the overlap blue), 0203 each covers the whole top."""
    pixmap, p = _canvas(*SIZE)
    x0, x1, y0, y1 = 5.0, 39.0, 6.0, 28.0
    middle = (y0 + y1) / 2
    _board(p, QRectF(x0, y0, x1 - x0, y1 - y0), "pale")
    if style == "0203":
        _board(p, QRectF(x0, y0, x1 - x0, y1 - y0 - 3))
        _board(p, QRectF(x0 + 1.5, y0 + 3, x1 - x0 - 3, y1 - y0 - 3), "accent")
    elif style == "0202":
        _board(p, QRectF(x0, y0, x1 - x0, middle - y0 + 3))
        _board(p, QRectF(x0, middle - 3, x1 - x0, y1 - middle + 3), "accent")
    else:
        _board(p, QRectF(x0, y0, x1 - x0, middle - y0))
        _board(p, QRectF(x0, middle, x1 - x0, y1 - middle))
    return QIcon(_done(pixmap, p))


__all__ = ["box_flaps_icon", "mount_icon", "overhang_icon", "size_icon"]
