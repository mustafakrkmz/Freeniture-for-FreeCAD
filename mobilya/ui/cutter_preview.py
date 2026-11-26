"""The cutter preview (November 2026): a cutter of the library seen from the side and the cut it makes in a board.

Left: the whole tool to scale, its cutting part in steel blue and its shank in grey, its axis, the diameter and the
cutting length; right: a board in section with the cut at the chosen depth (a pass along a line or, for an edge
cutter, the edge it profiles), with the width at the face and the depth. Used by the Cutter Manager, the machine
profile and Formniture's pass editor; ``cutter_icon`` is the same picture small, for lists. Qt only.
"""
import math

from mobilya.i18n import tr
from mobilya.services import cutters as C
from mobilya.ui.qt import (
    QBrush, QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPointF, QPolygonF, QRectF, QSize, QSizePolicy, Qt, QWidget,
    font_points,
)

STEEL = QColor("#7f9bb8")
STEEL_EDGE = QColor("#2f4a66")
SHANK = QColor("#c3c8cf")
WOOD = QColor("#e9d6b0")
WOOD_EDGE = QColor("#8a6d3b")
CUT = QColor("#ffffff")
TEXT = QColor("#263445")
AXIS = QColor("#b23a2b")
BOARD = 18.0


def _font(painter: QPainter, size: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, size))
    font.setBold(bold)
    painter.setFont(font)


def _fit(rect: QRectF, width: float, height: float, margin: float = 6.0):
    """(scale, origin) placing a (width × height) mm box in the rect, centred, y up."""
    usable = rect.adjusted(margin, margin, -margin, -margin)
    scale = min(usable.width() / max(width, 1e-6), usable.height() / max(height, 1e-6))
    left = usable.left() + (usable.width() - width * scale) / 2
    bottom = usable.bottom() - (usable.height() - height * scale) / 2
    return scale, left, bottom


def paint_tool(painter: QPainter, rect: QRectF, tool, labels: bool = True) -> None:
    """The tool from the side: tip down, axis upright."""
    right = C.silhouette(tool)
    if not right:
        return
    edge_count = len(C.edge(tool))
    reach = max(r for r, _ in right)
    top = right[-1][1]
    scale, left, bottom = _fit(rect, 2 * reach, top, 12.0 if labels else 2.0)
    axis = left + reach * scale

    def at(r: float, h: float) -> QPointF:
        return QPointF(axis + r * scale, bottom - h * scale)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    cutting = right[:edge_count]
    shank = right[edge_count - 1:]
    for part, fill in ((shank, SHANK), (cutting, STEEL)):
        outline = [at(-r, h) for r, h in reversed(part)] + [at(r, h) for r, h in part]
        if part is cutting:
            outline = [at(0.0, part[0][1])] + outline + [at(0.0, part[0][1])]
        painter.setPen(QPen(STEEL_EDGE, 1.0))
        painter.setBrush(QBrush(fill))
        painter.drawPolygon(QPolygonF(outline))
    if labels:
        pen = QPen(AXIS, 0.8, Qt.PenStyle.DashDotLine)
        painter.setPen(pen)
        painter.drawLine(at(0.0, -2.0), at(0.0, top + 2.0))
        _font(painter, 7.5)
        painter.setPen(TEXT)
        length = C.cutting_length(tool)
        tip_top = at(0.0, length)
        painter.drawText(QRectF(rect.left(), tip_top.y() - 16, rect.width(), 14), Qt.AlignmentFlag.AlignHCenter,
                         f"Ø{tool.diameter:g}")
        painter.drawText(QRectF(axis + reach * scale + 2, bottom - length * scale / 2 - 7,
                                rect.right() - axis - reach * scale, 14),
                         Qt.AlignmentFlag.AlignLeft, f"{length:g}")
    painter.restore()


def paint_cut(painter: QPainter, rect: QRectF, tool, depth: float) -> str:
    """The board in section with the cut at ``depth``; returns the words under it ("" when it cannot be shown)."""
    if tool.kind == "drill" or depth <= 0:
        return ""
    edge_kind = tool.kind in ("roundover", "cove", "chamfer")
    try:
        section = C.section(tool, depth, 2.0)
    except (ValueError, IndexError, ZeroDivisionError):
        return ""
    offset = C.edge_placement(tool, depth)[0] if edge_kind else 0.0
    section = [(u + offset, w) for u, w in section]
    reach = max(abs(u) for u, _ in section)
    width = max(4 * reach, 3 * depth, 30.0) if not edge_kind else max(3 * reach, 40.0)
    board = max(BOARD, depth + 4.0)
    x0 = -width / 2 if not edge_kind else -width + reach
    scale, left, bottom = _fit(rect, width, board + 4.0, 10.0)

    def at(u: float, w: float) -> QPointF:
        return QPointF(left + (u - x0) * scale, bottom - (w + board) * scale)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    board_right = x0 + width if not edge_kind else 0.0
    wood = QRectF(at(x0, 0.0), at(board_right, -board)).normalized()
    painter.setPen(QPen(WOOD_EDGE, 1.0))
    painter.setBrush(QBrush(WOOD))
    painter.drawRect(wood)
    painter.setClipRect(wood.adjusted(-0.5, -1.0, 0.5, 0.5))
    painter.setPen(QPen(STEEL_EDGE, 1.2))
    painter.setBrush(QBrush(CUT))
    painter.drawPolygon(QPolygonF([at(u, w) for u, w in section]))
    painter.setClipping(False)
    painter.restore()
    if edge_kind:
        return tr("edge profile {size} mm, the axis {offset} mm outside the edge", size=f"{depth:g}",
                  offset=f"{offset:g}")
    across = 2 * (C.formniture_tool(tool).half_width(depth))
    return tr("{width} mm wide at the face, {depth} mm deep", width=f"{across:.1f}".rstrip("0").rstrip("."),
              depth=f"{depth:g}")


def cutter_icon(tool, size: int = 40) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    try:
        paint_tool(painter, QRectF(1, 1, size - 2, size - 2), tool, labels=False)
    finally:
        painter.end()
    return QIcon(pixmap)


class CutterPreview(QWidget):
    """The tool and its cut, side by side."""

    def __init__(self, parent: QWidget | None = None, compact: bool = False):
        super().__init__(parent)
        self.tool = None
        self.depth = 0.0
        self.words = ""
        self.compact = compact
        self.setMinimumHeight(110 if compact else 190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_tool(self, tool, depth: float | None = None) -> None:
        self.tool = tool
        if depth is not None:
            self.depth = depth
        elif tool is not None:
            self.depth = self.default_depth(tool)
        self.update()

    @staticmethod
    def default_depth(tool) -> float:
        if tool.kind in ("roundover", "cove"):
            return tool.radius
        if tool.kind == "chamfer":
            return min(3.0, C.cutting_length(tool))
        if tool.kind == "profile":
            return C.cutting_length(tool)
        return round(min(5.0, C.cutting_length(tool)), 1)

    def sizeHint(self) -> QSize:
        return QSize(320, 120 if self.compact else 200)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor("#fbfcfd"))
            if self.tool is None:
                return
            area = QRectF(self.rect()).adjusted(4, 4, -4, -4)
            split = area.width() * (0.38 if not self.compact else 0.32)
            paint_tool(painter, QRectF(area.left(), area.top(), split, area.height()), self.tool,
                       labels=not self.compact)
            cut_area = QRectF(area.left() + split + 6, area.top(), area.width() - split - 6, area.height() - 16)
            self.words = paint_cut(painter, cut_area, self.tool, self.depth)
            _font(painter, 7.5)
            painter.setPen(TEXT)
            painter.drawText(QRectF(cut_area.left(), cut_area.bottom(), cut_area.width(), 16),
                             Qt.AlignmentFlag.AlignHCenter, self.words or C.describe(self.tool))
        finally:
            painter.end()


__all__ = ["CutterPreview", "cutter_icon", "paint_cut", "paint_tool"]
