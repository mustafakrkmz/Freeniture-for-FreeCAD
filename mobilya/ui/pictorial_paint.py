"""Paints a pictorial view (``services/pictorial.py``) into a rectangle of a drawing sheet (E+).

The picture keeps its proportions, is centred under its title and drawn with thin outlines, so it
reads like the workshop drawings around it. Used by the cabinet and solid-wood drawing PDFs.
"""
from mobilya.ui.qt import QPointF, QRectF, Qt
from mobilya.ui.qt import QBrush, QColor, QFont, QPainter, QPen, QPolygonF, font_points

from mobilya.services.pictorial import OUTLINE, Picture

TEXT = QColor("#263445")
MUTED = QColor("#697b8f")
TITLE_PX = 18           # room for the title above the picture
LINE_PX = 0.55          # outline width in device px at 96 dpi (thin, like a workshop drawing)


def _color(rgb) -> QColor:
    return QColor.fromRgbF(*(min(1.0, max(0.0, c)) for c in rgb))


def paint_pictorial(painter: QPainter, rect: QRectF, picture: Picture, title: str = "", note: str = "") -> QRectF:
    """The picture fitted into ``rect`` under ``title`` (``note`` in small letters below the title).

    Returns the rectangle the picture itself takes (for tests and layout checks).
    """
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    top = rect.top()
    if title:
        font = QFont("Segoe UI")
        font.setPointSizeF(font_points(painter, 8.5))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(TEXT)
        painter.drawText(QRectF(rect.left(), top, rect.width(), TITLE_PX), Qt.AlignmentFlag.AlignHCenter, title)
        top += TITLE_PX
    if note:
        font = QFont("Segoe UI")
        font.setPointSizeF(font_points(painter, 7))
        painter.setFont(font)
        painter.setPen(MUTED)
        painter.drawText(QRectF(rect.left(), top - 4, rect.width(), 14), Qt.AlignmentFlag.AlignHCenter, note)
        top += 10
    area = QRectF(rect.left() + 4, top + 4, rect.width() - 8, rect.bottom() - top - 8)
    x0, y0, x1, y1 = picture.bounds
    width, height = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
    scale = min(area.width() / width, area.height() / height) if area.width() > 0 and area.height() > 0 else 0
    left = area.left() + (area.width() - width * scale) / 2
    bottom = area.bottom() - (area.height() - height * scale) / 2

    def point(p) -> QPointF:
        return QPointF(left + (p[0] - x0) * scale, bottom - (p[1] - y0) * scale)

    outline = QPen(_color(OUTLINE), LINE_PX)
    outline.setCapStyle(Qt.PenCapStyle.RoundCap)
    outline.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    for polygon in picture.polygons:
        points = [point(p) for p in polygon.points]
        fill = _color(polygon.fill)
        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(fill, LINE_PX * 0.8))      # covers the hairline seams between neighbouring facets
        painter.drawPolygon(QPolygonF(points))
        painter.setPen(outline)
        for index, stroke in enumerate(polygon.edges):
            if stroke:
                painter.drawLine(points[index], points[(index + 1) % len(points)])
    painter.restore()
    return QRectF(left, bottom - height * scale, width * scale, height * scale)
