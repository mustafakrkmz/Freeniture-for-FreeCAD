"""The door seen from the front, painted from the design's machining (the panel's preview and the catalogue's
pictures): the cuts as the tools leave them on the face, deeper ones darker, a V cut with its bottom line, a cut-out
see-through, the back's cuts dashed. QPainter only, so it also works for a door not in the model.
"""
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.qt import (
    QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPointF, QRectF, QSizePolicy, Qt, QWidget,
)
from formniture.domain import paths as P

BOARD = QColor("#efe4d2")           # painted MDF, before the paint
EDGE = QColor("#263445")
CUT = QColor("#c9b08a")
DEEP = QColor("#a98c63")
GLASS = QColor("#d9e9f2")
BACK = QColor("#7d8fa3")
BOTTOM = QColor("#6e5a3d")


def _shade(depth: float, thickness: float) -> QColor:
    """Deeper cuts darker."""
    t = max(0.0, min(1.0, depth / max(thickness * 0.6, 1.0)))
    return QColor(int(CUT.red() + (DEEP.red() - CUT.red()) * t), int(CUT.green() + (DEEP.green() - CUT.green()) * t),
                  int(CUT.blue() + (DEEP.blue() - CUT.blue()) * t))


def _path(path: P.Path, place) -> QPainterPath:
    points = P.sample(path, 0.3)
    shape = QPainterPath()
    shape.moveTo(place(points[0]))
    for point in points[1:]:
        shape.lineTo(place(point))
    if path.closed:
        shape.closeSubpath()
    return shape


def paint(painter: Any, rect: QRectF, machining: Any, show_back: bool = True) -> None:
    """The door filling ``rect`` (kept in proportion, centred)."""
    width, height = machining.width, machining.height
    scale = min(rect.width() / width, rect.height() / height)
    left = rect.left() + (rect.width() - width * scale) / 2
    bottom = rect.top() + (rect.height() + height * scale) / 2

    def place(point) -> QPointF:
        return QPointF(left + point[0] * scale, bottom - point[1] * scale)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    door = QRectF(left, bottom - height * scale, width * scale, height * scale)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(BOARD)
    painter.drawRect(door)
    painter.setClipRect(door)
    thickness = machining.thickness
    for floor in machining.floors:
        if floor.face != "A":
            continue
        through = floor.depth >= thickness
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(GLASS if through else _shade(floor.depth, thickness).lighter(112))
        painter.drawPath(_path(floor.region, place))
    for sweep in machining.sweeps:
        if sweep.face != "A":
            continue
        through = sweep.depth >= thickness
        pen = QPen(GLASS if through else _shade(sweep.depth, thickness))
        pen.setWidthF(max(1.0, 2 * sweep.tool.half_width(min(sweep.depth, thickness)) * scale))
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin if sweep.sharp else Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(_path(sweep.path, place))
    for sweep in machining.sweeps:          # the bottom of a V or a ball-nose cut: the line the eye follows
        if sweep.face == "A" and sweep.tool.kind in ("V", "B") and sweep.kind in ("line", "groove"):
            pen = QPen(BOTTOM)
            pen.setWidthF(max(0.8, 0.6 * scale))
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            painter.setPen(pen)
            painter.drawPath(_path(sweep.path, place))
    if machining.edge is not None:
        size = machining.edge[1]
        pen = QPen(_shade(size, thickness))
        pen.setWidthF(max(0.8, 0.8 * scale))
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(left + size * scale, bottom - (height - size) * scale, (width - 2 * size) * scale,
                                (height - 2 * size) * scale))
    if show_back:
        for sweep in machining.sweeps:
            if sweep.face != "B":
                continue
            pen = QPen(BACK)
            pen.setStyle(Qt.PenStyle.DashLine)
            pen.setWidthF(1.0)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for offset in (sweep.tool.half_width(sweep.depth), -sweep.tool.half_width(sweep.depth)):
                try:
                    painter.drawPath(_path(P.offset(sweep.path, offset) if sweep.path.closed else sweep.path,
                                           place))
                except P.OffsetError:
                    pass
    painter.setClipping(False)
    painter.setPen(QPen(EDGE, 1.2))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(door)
    painter.restore()


def thumbnail(machining: Any, size: int = 96) -> QIcon:
    """A catalogue picture of the design on a door."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    paint(painter, QRectF(4, 4, size - 8, size - 8), machining, show_back=False)
    painter.end()
    return QIcon(pixmap)


class DesignView(QWidget):
    """The panel's picture of the door being designed; the reason in red when the design does not fit it."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("designView")
        self.machining: Any = None
        self.reason = ""
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def show_machining(self, machining: Any, reason: str = "") -> None:
        self.machining, self.reason = machining, reason
        self.setToolTip(reason)
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        area = QRectF(self.rect()).adjusted(8, 8, -8, -26)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        if self.machining is not None:
            paint(painter, area, self.machining)
            painter.setPen(QPen(QColor("#697b8f")))
            painter.drawText(QRectF(0, self.height() - 22, self.width(), 18), Qt.AlignmentFlag.AlignCenter,
                             f"{self.machining.width:g} × {self.machining.height:g} × {self.machining.thickness:g} mm")
        if self.reason:
            painter.setPen(QPen(QColor("#a33a2b")))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             self.reason if self.machining is None else "")
        elif self.machining is None:
            painter.setPen(QPen(QColor("#697b8f")))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, tr("No design"))
        painter.end()


__all__ = ["DesignView", "paint", "thumbnail"]
