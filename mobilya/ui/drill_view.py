"""Drilled face drawings: a panel face seen from outside, numbered holes, edge names, origin."""
from mobilya.ui.qt import QPointF, QRectF, QSize, Qt
from mobilya.ui.qt import QBrush, QColor, QFont, QPainter, QPaintEvent, QPen, font_points
from mobilya.ui.qt import QSizePolicy, QWidget

from mobilya.domain.drilling import AXIS_INDEX, FaceView, Hole
from mobilya.i18n import tr

CATEGORY_COLORS = {
    "connector": QColor("#205d90"), "hinge": QColor("#b23a2b"), "pin": QColor("#2e7d32"),
    "slide": QColor("#c26a00"), "handle": QColor("#6a3d9a"), "screw": QColor("#5b6470"),
    "base": QColor("#00796b"), "groove": QColor("#8d6e63"), "profile": QColor("#d35400"),
    "design": QColor("#7b3fa0"), "opening": QColor("#c0392b"),
}
CATEGORY_NAMES = {"connector": "Connector", "hinge": "Hinge", "pin": "Shelf pin", "slide": "Slide",
                  "handle": "Handle", "screw": "Screw", "base": "Leg/leveller", "groove": "Groove"}
TEXT = QColor("#263445")
MUTED = QColor("#697b8f")


def category(hole: Hole) -> str:
    p = hole.purpose
    if p.startswith(("cam_", "dowel", "confirmat", "pocket", "angle")):
        return "connector"
    if p.startswith("hinge") or p == "bifold_cup":
        return "hinge"
    if p.startswith(("shelf_pin", "rafix", "hidden_support")):
        return "pin"
    if p.startswith("slide"):
        return "slide"
    if p in ("handle", "handle_clearance", "latch_plate"):
        return "handle"
    if p == "leveller_insert":
        return "base"
    return "screw"


def _font(painter: QPainter, size: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, size))
    font.setBold(bold)
    painter.setFont(font)


def face_height_for(view: FaceView, width: float, max_height: float) -> float:
    """Pixel height a face drawing needs at a given width (aspect kept, margins included)."""
    margin = 70
    scale = (width - margin) / max(view.width, 1)
    return min(max_height, view.height * scale + 64)


def paint_face(painter: QPainter, rect: QRectF, view: FaceView, title: str = "", numbered: bool = True,
               selected: int = 0) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _font(painter, 8.5, True)
    painter.setPen(TEXT)
    painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 16), Qt.AlignmentFlag.AlignLeft,
                     title or view.name)
    area = rect.adjusted(34, 30, -34, -26)
    scale = min(area.width() / max(view.width, 1), area.height() / max(view.height, 1))
    w, h = view.width * scale, view.height * scale
    left = area.left() + (area.width() - w) / 2
    bottom = area.top() + (area.height() + h) / 2
    panel = QRectF(left, bottom - h, w, h)
    painter.setPen(QPen(QColor("#3b3f45"), 1))
    painter.setBrush(QBrush(QColor("#f6efe4")))
    painter.drawRect(panel)
    _font(painter, 7)
    painter.setPen(MUTED)
    painter.drawText(QRectF(panel.left(), panel.bottom() + 2, w, 14), Qt.AlignmentFlag.AlignHCenter,
                     tr("{side} edge  ·  {length} mm", side=view.edges["bottom"], length=f"{view.width:g}"))
    painter.drawText(QRectF(panel.left(), panel.top() - 15, w, 14), Qt.AlignmentFlag.AlignHCenter,
                     tr("{side} edge", side=view.edges["top"]))
    painter.save()
    painter.translate(panel.left() - 4, panel.center().y())
    painter.rotate(-90)
    painter.drawText(QRectF(-h / 2, -14, h, 14), Qt.AlignmentFlag.AlignHCenter,
                     tr("{side} edge  ·  {length} mm", side=view.edges["left"], length=f"{view.height:g}"))
    painter.restore()
    painter.save()
    painter.translate(panel.right() + 4, panel.center().y())
    painter.rotate(90)
    painter.drawText(QRectF(-h / 2, -14, h, 14), Qt.AlignmentFlag.AlignHCenter,
                     tr("{side} edge", side=view.edges["right"]))
    painter.restore()
    # Origin marker: (0,0) at the lower-left corner, X right, Y up.
    origin = QPointF(panel.left(), panel.bottom())
    painter.setPen(QPen(QColor("#b23a2b"), 1.4))
    painter.drawLine(origin, origin + QPointF(22, 0))
    painter.drawLine(origin, origin + QPointF(0, -22))
    painter.drawText(QRectF(origin.x() + 2, origin.y() - 16, 40, 14), Qt.AlignmentFlag.AlignLeft, "0,0")
    u_index, v_index = AXIS_INDEX[view.u_axis], AXIS_INDEX[view.v_axis]
    # Milled grooves (a back in a groove): a hatched band, drawn under the holes.
    color = CATEGORY_COLORS["groove"]
    for u0, v0, u1, v1, _groove in view.grooves:
        band = QRectF(QPointF(left + u0 * scale, bottom - v1 * scale), QPointF(left + u1 * scale, bottom - v0 * scale))
        painter.setPen(QPen(color, 1))
        painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 90), Qt.BrushStyle.BDiagPattern))
        painter.drawRect(band)
    # November 2026: edge profiles (chamfer, roundover, cove): an orange band along the edge, its long side solid.
    color = CATEGORY_COLORS["profile"]
    for u0, v0, u1, v1, _profile in getattr(view, "profiles", ()):
        band = QRectF(QPointF(left + u0 * scale, bottom - v1 * scale), QPointF(left + u1 * scale, bottom - v0 * scale))
        painter.setPen(QPen(color, 1.4, Qt.PenStyle.DashLine))
        painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 110), Qt.BrushStyle.Dense5Pattern))
        painter.drawRect(band)
    paint_designs(painter, view, left, bottom, scale)
    placed: list[QRectF] = []
    for number, (u, v, hole) in enumerate(view.points, 1):
        centre = QPointF(left + u * scale, bottom - v * scale)
        color = CATEGORY_COLORS[category(hole)]
        pen = QPen(color, 2.2 if number == selected else 1.1)
        if hole.optional:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 60)))
        radius = max(hole.diameter / 2 * scale, 2.2)
        if hole.angled:
            du = hole.direction[u_index] * (-1 if view.flip_u else 1)
            dv = hole.direction[v_index]
            end = centre + QPointF(du * hole.depth * scale, -dv * hole.depth * scale)
            painter.drawLine(centre, end)
            painter.drawEllipse(centre, radius, radius)
        else:
            painter.drawEllipse(centre, radius, radius)
            if hole.through:
                painter.drawLine(centre + QPointF(-radius, -radius), centre + QPointF(radius, radius))
            if hole.counter_diameter:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                outer = max(hole.counter_diameter / 2 * scale, radius + 1.5)
                painter.drawEllipse(centre, outer, outer)
        if numbered:
            painter.setPen(TEXT)
            _font(painter, 6.5, number == selected)
            label = _label_rect(painter, centre, radius, str(number), placed)
            if label is not None:
                placed.append(label)
                painter.drawText(label, Qt.AlignmentFlag.AlignCenter, str(number))
            _font(painter, 7)
    painter.restore()


def paint_designs(painter: QPainter, view: FaceView, left: float, bottom: float, scale: float) -> None:
    """November 2026: a front's Formniture design on the face: the pockets' floors shaded, every tool's centre line
    (true arcs sampled), an opening in red; under the holes."""
    cuts = getattr(view, "designs", ())
    if not cuts:
        return
    from formniture.domain import paths as P
    from mobilya.ui.qt import QPolygonF
    painter.save()
    for cut in sorted(cuts, key=lambda c: c.kind != "floor"):
        points = P.sample(P.Path(tuple(cut.vertices), cut.closed), 0.5 / max(scale, 1e-6))
        polygon = QPolygonF([QPointF(left + u * scale, bottom - v * scale) for u, v in points])
        color = CATEGORY_COLORS["opening" if cut.through else "design"]
        if cut.kind == "floor":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 45)))
            painter.drawPolygon(polygon)
            continue
        painter.setPen(QPen(color, 1.3 if cut.kind != "groove" else 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if cut.closed:
            painter.drawPolygon(polygon)
        else:
            painter.drawPolyline(polygon)
    painter.restore()


def _label_rect(painter: QPainter, centre: QPointF, radius: float, text: str,
                placed: list[QRectF]) -> QRectF | None:
    """First free spot around the hole for its number; numbers never overlap each other."""
    width = painter.fontMetrics().horizontalAdvance(text) + 2
    height = 9.0
    gap = radius + 1
    candidates = [(gap, -gap - height), (gap, gap), (-gap - width, -gap - height), (-gap - width, gap),
                  (gap + 6, -height / 2), (-gap - width - 6, -height / 2), (-width / 2, -gap - height - 6),
                  (-width / 2, gap + 6), (gap + 12, -gap - height - 6), (-gap - width - 12, gap + 6)]
    for dx, dy in candidates:
        rect = QRectF(centre.x() + dx, centre.y() + dy, width, height)
        if not any(rect.intersects(other) for other in placed):
            return rect
    # Very crowded: still number it (the table resolves any doubt).
    dx, dy = candidates[0]
    return QRectF(centre.x() + dx, centre.y() + dy, width, height)


def paint_legend(painter: QPainter, rect: QRectF) -> None:
    painter.save()
    _font(painter, 7)
    x = rect.left()
    for key, english in CATEGORY_NAMES.items():
        name = tr(english)
        color = CATEGORY_COLORS[key]
        painter.setPen(QPen(color, 1.2))
        painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 60)))
        painter.drawEllipse(QPointF(x + 5, rect.center().y()), 4, 4)
        painter.setPen(TEXT)
        painter.drawText(QRectF(x + 12, rect.top(), 80, rect.height()), Qt.AlignmentFlag.AlignVCenter, name)
        x += 22 + painter.fontMetrics().horizontalAdvance(name)
    pen = QPen(MUTED, 1, Qt.PenStyle.DashLine)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QPointF(x + 5, rect.center().y()), 4, 4)
    painter.setPen(TEXT)
    painter.drawText(QRectF(x + 12, rect.top(), 260, rect.height()), Qt.AlignmentFlag.AlignVCenter,
                     tr("dashed: adjustment/pilot hole   ⊘ crossed: through hole"))
    painter.restore()


class DrillFaces(QWidget):
    """All drilled faces of one panel, stacked; height follows the width."""

    MAX_FACE = 420

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.views: list[FaceView] = []
        self.title = ""
        self.message = tr("Choose a panel.")
        self.selected: tuple[str, int] | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_views(self, views: list[FaceView], title: str = "", message: str = "") -> None:
        self.views, self.title, self.message = list(views), title, message or tr("This panel has no holes.")
        self.selected = None
        self._resize()
        self.update()

    def select(self, face: str, number: int) -> None:
        self.selected = (face, number)
        self.update()

    def _heights(self, width: int) -> list[float]:
        return [face_height_for(view, width - 16, self.MAX_FACE) for view in self.views]

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return int(max(160, sum(self._heights(width)) + 28 + 12 * len(self.views)))

    def sizeHint(self) -> QSize:  # noqa: N802
        width = max(self.width(), 500)
        return QSize(width, self.heightForWidth(width))

    def _resize(self) -> None:
        self.setMinimumHeight(self.heightForWidth(max(self.width(), 300)))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._resize()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("white"))
        if not self.views:
            painter.setPen(MUTED)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.message)
            painter.end()
            return
        paint_legend(painter, QRectF(8, 4, self.width() - 16, 18))
        top = 28.0
        for view, height in zip(self.views, self._heights(self.width())):
            number = self.selected[1] if self.selected and self.selected[0] == view.face else 0
            title = tr("{title} — {face} ({count} holes)", title=self.title, face=view.name, count=len(view.points))
            paint_face(painter, QRectF(8, top, self.width() - 16, height), view, title, True, number)
            top += height + 12
        painter.end()
