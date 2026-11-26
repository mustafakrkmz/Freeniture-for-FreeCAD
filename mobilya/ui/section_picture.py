"""The cross-section of a board's machining, drawn (November 2026): what a groove, a rabbet, a hole, a chamfer, a
roundover or a cove takes out of the board, seen end on, with its sizes written on it.

``SectionPicture`` is the live picture beside the settings of an operation (it is drawn again on every change of a
value); ``kind_icon`` is the small picture of a kind on its button and in the list of a part's operations. The board
is drawn as a slice near the edge the operation is measured from: face B on top, face A below (a shelf seen from the
front: its top face is B), the edge on the left. A distance too long to draw to scale is broken (≈) and written. The
profile's own curve comes from ``domain.operations.profile_section``, so the picture, the 3D model and the drawings
show one shape.
"""
from typing import Any

from mobilya import i18n
from mobilya.domain.operations import PROFILE_KINDS, profile_section
from mobilya.i18n import tr
from .qt import (
    QBrush, QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPointF, QPolygonF, QRectF, QSize, QSizePolicy, Qt,
    QWidget,
)

WOOD = QColor("#e8cfa4")
WOOD_EDGE = QColor("#8a6a3a")
CUT = QColor("#d35400")
CUT_FILL = QColor(211, 84, 0, 70)
TEXT = QColor("#263445")
HINT = QColor("#697b8f")
ICON_SIZE = QSize(56, 34)
# A representative operation of every kind (for its icon): mm on an 18 mm board.
SAMPLES = {"groove": {"at": 8, "width": 8, "depth": 8}, "rabbet": {"width": 10, "depth": 9},
           "hole": {"at": 14, "diameter": 8, "depth": 12}, "chamfer": {"width": 7}, "roundover": {"width": 9},
           "cove": {"width": 9}}


def _n(value: float) -> str:
    return i18n.number(round(float(value), 1))


def paint_section(painter: QPainter, rect: QRectF, kind: str, values: dict, thickness: float = 18.0,
                  face: str = "A", into_edge: bool = False, labels: bool = True) -> None:
    """The board's slice with the operation cut out of it, fitted into ``rect``."""
    thickness = max(float(thickness or 18.0), 1.0)
    at = float(values.get("at", 0) or 0)
    width = float(values.get("width", 0) or 0)
    depth = float(values.get("depth", 0) or 0)
    diameter = float(values.get("diameter", 0) or 0)
    # How much of the board to show beside the edge, and a long distance broken to fit.
    shown_at, broken = at, False
    if kind in ("groove", "hole") and not into_edge and at > 2.5 * thickness:
        shown_at, broken = 2.0 * thickness, True
    if kind == "groove":
        reach = shown_at + width
    elif kind == "rabbet":
        reach = width
    elif kind == "hole":
        reach = depth if into_edge else shown_at + diameter / 2
    else:
        reach = width
    needed = max(reach + (1.2 if labels else 0.6) * thickness, 2.0 * thickness)
    margin_x, margin_top, margin_bottom = (2.0, 2.0, 2.0) if not labels else (14.0, 16.0, 18.0)
    room = max(rect.width() - 2 * margin_x, 10.0)
    scale = max(min(room / needed, (rect.height() - margin_top - margin_bottom) / thickness), 0.1)
    span = room / scale                 # the slice fills the width
    left = rect.left() + margin_x
    top = rect.top() + margin_top + ((rect.height() - margin_top - margin_bottom) - thickness * scale) / 2

    def p(c: float, t_from_b: float) -> QPointF:
        """c from the edge into the board, t down from face B."""
        return QPointF(left + c * scale, top + t_from_b * scale)

    def from_face(c: float, t: float) -> QPointF:
        """t into the board from the face the operation is on (A below, B on top)."""
        return p(c, thickness - t if face == "A" else t)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    board = QPolygonF([p(0, 0), p(span, 0), p(span, thickness), p(0, thickness)])
    painter.setPen(QPen(WOOD_EDGE, 1.2))
    painter.setBrush(QBrush(WOOD))
    painter.drawPolygon(board)
    # The board goes on to the right: a wavy cut line.
    painter.setPen(QPen(WOOD_EDGE, 1.0, Qt.PenStyle.DotLine))
    painter.drawLine(p(span, 0), p(span, thickness))
    removed: list[QPointF] = []
    if kind == "groove":
        removed = [from_face(shown_at, 0), from_face(shown_at + width, 0), from_face(shown_at + width, depth),
                   from_face(shown_at, depth)]
    elif kind == "rabbet":
        removed = [from_face(0, 0), from_face(width, 0), from_face(width, depth), from_face(0, depth)]
    elif kind == "hole" and not into_edge:
        removed = [from_face(shown_at - diameter / 2, 0), from_face(shown_at + diameter / 2, 0),
                   from_face(shown_at + diameter / 2, min(depth, thickness)),
                   from_face(shown_at - diameter / 2, min(depth, thickness))]
    elif kind == "hole":                # into the edge, at mid-thickness (or ``at`` from face A)
        centre = at if at else thickness / 2
        t_b = thickness - centre
        removed = [p(0, t_b - diameter / 2), p(depth, t_b - diameter / 2), p(depth, t_b + diameter / 2),
                   p(0, t_b + diameter / 2)]
    elif kind in PROFILE_KINDS and width > 0:
        removed = [from_face(c, t) for c, t in profile_section(kind, min(width, thickness), 16)]
    if removed:
        painter.setPen(QPen(CUT, 1.6))
        painter.setBrush(QBrush(CUT_FILL))
        painter.drawPolygon(QPolygonF(removed))
        if kind in PROFILE_KINDS:       # the finished edge: the profile's line over the board's colour, bold
            painter.setPen(QPen(CUT, 2.4))
            painter.drawPolyline(QPolygonF(removed[1:]))
    if broken:                          # ≈ on the face between the edge and the groove or hole
        mid = p(shown_at / 2, -2 / scale if scale else 0)
        painter.setPen(QPen(TEXT, 1.0))
        painter.drawText(QRectF(mid.x() - 10, mid.y() - 12, 20, 12), Qt.AlignmentFlag.AlignCenter, "≈")
    if labels:
        font = QFont(painter.font())
        font.setPointSizeF(7.5)
        painter.setFont(font)
        painter.setPen(HINT)
        painter.drawText(QRectF(rect.left(), top - 14, 14, 12), Qt.AlignmentFlag.AlignLeft, "B")
        painter.drawText(QRectF(rect.left(), top + thickness * scale + 2, 14, 12), Qt.AlignmentFlag.AlignLeft, "A")
        painter.setPen(TEXT)
        text = _size_text(kind, at, width, depth, diameter, into_edge)
        painter.drawText(QRectF(rect.left(), rect.bottom() - 14, rect.width(), 13),
                         Qt.AlignmentFlag.AlignHCenter, text)
        painter.setPen(HINT)
        painter.drawText(QRectF(left + span * scale - 60, top - 14, 60, 12), Qt.AlignmentFlag.AlignRight,
                         f"{_n(thickness)} mm")
    painter.restore()


def _size_text(kind: str, at: float, width: float, depth: float, diameter: float, into_edge: bool) -> str:
    if kind == "groove":
        return tr("{width} wide × {depth} deep, {at} from the edge", width=_n(width), depth=_n(depth), at=_n(at))
    if kind == "rabbet":
        return tr("{width} wide × {depth} deep", width=_n(width), depth=_n(depth))
    if kind == "hole":
        return tr("Ø{diameter} × {depth} deep", diameter=_n(diameter), depth=_n(depth)) + \
            ("" if into_edge else " · " + tr("{at} from the edge", at=_n(at)))
    if kind == "chamfer":
        return tr("45° × {size} mm", size=_n(width))
    if kind in ("roundover", "cove"):
        return f"R{_n(width)}"
    return ""


class SectionPicture(QWidget):
    """The live cross-section of the operation being set."""

    def __init__(self) -> None:
        super().__init__()
        self.kind, self.values, self.thickness, self.face, self.into_edge = "groove", {}, 18.0, "A", False
        self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(240, 124)

    def show_operation(self, kind: str, values: dict, thickness: float = 18.0, face: str = "A",
                       into_edge: bool = False) -> None:
        self.kind, self.values, self.thickness, self.face, self.into_edge = \
            kind, dict(values), float(thickness or 18.0), face, into_edge
        self.setToolTip(_size_text(kind, *(float(values.get(k, 0) or 0) for k in ("at", "width", "depth",
                                                                                  "diameter")), into_edge))
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor("#fbfcfe"))
            paint_section(painter, QRectF(self.rect()).adjusted(2, 2, -2, -2), self.kind, self.values,
                          self.thickness, self.face, self.into_edge)
        finally:
            painter.end()


def kind_icon(kind: str, values: dict | None = None, thickness: float = 18.0, face: str = "A",
              into_edge: bool = False, size: QSize = ICON_SIZE) -> QIcon:
    """A small picture of an operation (its kind's sample when no values are given)."""
    pixmap = QPixmap(size)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    try:
        paint_section(painter, QRectF(0, 0, size.width(), size.height()), kind, values or SAMPLES[kind],
                      thickness if values else 18.0, face, into_edge, labels=False)
    finally:
        painter.end()
    return QIcon(pixmap)


__all__ = ["SectionPicture", "kind_icon", "paint_section"]
