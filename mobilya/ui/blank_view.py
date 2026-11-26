"""The chosen package's box laid flat (November 2026): the blank's cut lines red, its creases blue and dashed, the
label's place on the first long panel; the sizes written under it. Drawn with QPainter."""
from typing import Any

from mobilya.i18n import tr
from .qt import QColor, QPainter, QPen, QPointF, QPolygonF, QRectF, QSizePolicy, Qt, QWidget

CUT = QColor("#d23c3c")
CREASE = QColor("#2f6fd0")
LABEL = QColor("#6b7a8c")
BOARD = QColor("#e9d8b4")


class BlankView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(320, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.blank: Any = None
        self.label_box: tuple[float, float, float, float] | None = None
        self.caption = ""

    def set_blank(self, blank: Any, label_box: tuple[float, float, float, float] | None = None,
                  caption: str = "") -> None:
        self.blank, self.label_box, self.caption = blank, label_box, caption
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.blank is None:
            painter.setPen(LABEL)
            painter.drawText(self.rect(), int(Qt.AlignmentFlag.AlignCenter), tr("Choose a package to see its box."))
            painter.end()
            return
        width, height = self.blank.size
        room = self.height() - 40
        scale = min((self.width() - 30) / width, room / height)
        ox = (self.width() - width * scale) / 2
        oy = 12 + (room - height * scale) / 2 + height * scale

        def point(x: float, y: float) -> QPointF:
            return QPointF(ox + x * scale, oy - y * scale)

        for outline in self.blank.cuts:
            painter.setPen(QPen(CUT, 1.4))
            painter.setBrush(BOARD)
            painter.drawPolygon(QPolygonF([point(x, y) for x, y in outline]))
        pen = QPen(CREASE, 1.0)
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        for x1, y1, x2, y2 in self.blank.creases:
            painter.drawLine(point(x1, y1), point(x2, y2))
        if self.label_box is not None:
            x, y, w, h = self.label_box
            painter.setPen(QPen(LABEL, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(point(x, y + h), point(x + w, y)))
        painter.setPen(QColor("#33404f"))
        painter.drawText(QRectF(0, self.height() - 26, self.width(), 22), int(Qt.AlignmentFlag.AlignCenter),
                         self.caption)
        painter.end()


__all__ = ["BlankView"]
