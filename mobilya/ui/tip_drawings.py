"""Small explanatory drawings made by code (stage G) for the illustrated tooltips and the lesson steps.

Every drawing is painted with QPainter on a logical 240 × 140 canvas, scaled to the space it gets. Colours come
from the palette it is shown with (ink and paper of the tooltip or the window), plus two accents chosen for both a
light and a dark theme, so the drawings read in either. Sizes written on them come from the domain's own constants
(``mobilya.domain.cabinet``, ``mobilya.domain.drilling``), never from a copy. No image files: nothing is copied from
a catalogue.
"""
from typing import Callable

from mobilya import i18n
from mobilya.domain import cabinet as C
from mobilya.domain import drilling as D
from mobilya.i18n import tr
from mobilya.ui.qt import (
    QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPalette, QPen, QPointF, QPolygonF, QRectF, Qt,
)

WIDTH, HEIGHT = 240.0, 140.0          # the logical canvas of every drawing


def _g(value: float) -> str:
    return i18n.number(value)


class Canvas:
    """A palette-aware pen on the logical canvas: boards, dimension lines, holes, words."""

    def __init__(self, painter: QPainter, rect: QRectF, palette: QPalette | None = None) -> None:
        self.p = painter
        palette = palette or QPalette()
        self.paper = palette.color(QPalette.ColorRole.Base)
        self.ink = palette.color(QPalette.ColorRole.Text)
        self.dark = self.paper.lightness() < 128
        self.accent = QColor("#ffa64d" if self.dark else "#c25e00")      # dimensions, what the tip is about
        self.blue = QColor("#8fc1f0" if self.dark else "#205d90")       # parts in focus
        self.green = QColor("#7dd69b" if self.dark else "#2e7d4f")
        self.fill = QColor(self.ink)
        self.fill.setAlpha(34)
        self.soft = QColor(self.ink)
        self.soft.setAlpha(120)
        scale = min(rect.width() / WIDTH, rect.height() / HEIGHT)
        self.scale = scale
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(rect.x() + (rect.width() - WIDTH * scale) / 2, rect.y() + (rect.height() - HEIGHT * scale) / 2)
        painter.scale(scale, scale)

    def done(self) -> None:
        self.p.restore()

    # ---------------------------------------------------------------------- pens
    def pen(self, color: QColor | None = None, width: float = 1.4, dash: bool = False) -> QPen:
        pen = QPen(color or self.ink)
        pen.setWidthF(width)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if dash:
            pen.setStyle(Qt.PenStyle.DashLine)
        return pen

    def tint(self, color: QColor, alpha: int = 70) -> QColor:
        tinted = QColor(color)
        tinted.setAlpha(alpha)
        return tinted

    # ---------------------------------------------------------------------- shapes
    def board(self, x: float, y: float, w: float, h: float, color: QColor | None = None, fill: QColor | None = None,
              width: float = 1.4) -> None:
        self.p.setPen(self.pen(color, width))
        self.p.setBrush(QBrush(fill if fill is not None else self.fill))
        self.p.drawRect(QRectF(x, y, w, h))

    def line(self, x1: float, y1: float, x2: float, y2: float, color: QColor | None = None, width: float = 1.4,
             dash: bool = False) -> None:
        self.p.setPen(self.pen(color, width, dash))
        self.p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def circle(self, cx: float, cy: float, r: float, color: QColor | None = None, fill: QColor | None = None,
               width: float = 1.3) -> None:
        self.p.setPen(self.pen(color, width))
        self.p.setBrush(QBrush(fill) if fill is not None else Qt.BrushStyle.NoBrush)
        self.p.drawEllipse(QPointF(cx, cy), r, r)

    def poly(self, points: list[tuple[float, float]], color: QColor | None = None, fill: QColor | None = None,
             width: float = 1.4) -> None:
        self.p.setPen(self.pen(color, width))
        self.p.setBrush(QBrush(fill) if fill is not None else Qt.BrushStyle.NoBrush)
        self.p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))

    def head(self, x: float, y: float, dx: float, dy: float, color: QColor, size: float = 4.0) -> None:
        length = (dx * dx + dy * dy) ** 0.5 or 1.0
        ux, uy = dx / length, dy / length
        points = [(x, y), (x - ux * size - uy * size * 0.55, y - uy * size + ux * size * 0.55),
                  (x - ux * size + uy * size * 0.55, y - uy * size - ux * size * 0.55)]
        self.poly(points, color, color, 1.0)

    def arrow(self, x1: float, y1: float, x2: float, y2: float, color: QColor | None = None, width: float = 1.6) -> None:
        color = color or self.accent
        self.line(x1, y1, x2, y2, color, width)
        self.head(x2, y2, x2 - x1, y2 - y1, color, 5.0)

    def dim(self, x1: float, y1: float, x2: float, y2: float, text: str, side: float = -7.0,
            color: QColor | None = None) -> None:
        """A dimension line between two points with arrowheads and its value; ``side`` moves the text off the line."""
        color = color or self.accent
        self.line(x1, y1, x2, y2, color, 1.1)
        self.head(x2, y2, x2 - x1, y2 - y1, color, 3.6)
        self.head(x1, y1, x1 - x2, y1 - y2, color, 3.6)
        horizontal = abs(x2 - x1) >= abs(y2 - y1)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        if horizontal:
            self.text(cx, cy + side, text, color=color, size=9, bold=True)
        else:
            self.text(cx + side * 1.6, cy, text, color=color, size=9, bold=True,
                      align="r" if side < 0 else "l")

    def text(self, x: float, y: float, text: str, color: QColor | None = None, size: float = 8.5, bold: bool = False,
             align: str = "c") -> None:
        font = QFont(self.p.font())
        font.setPixelSize(max(1, round(size)))
        font.setBold(bold)
        self.p.setFont(font)
        self.p.setPen(self.pen(color or self.ink, 1.0))
        flags = {"c": Qt.AlignmentFlag.AlignHCenter, "l": Qt.AlignmentFlag.AlignLeft,
                 "r": Qt.AlignmentFlag.AlignRight}[align] | Qt.AlignmentFlag.AlignVCenter
        box = {"c": QRectF(x - 120, y - 8, 240, 16), "l": QRectF(x, y - 8, 240, 16),
               "r": QRectF(x - 240, y - 8, 240, 16)}[align]
        self.p.drawText(box, int(flags), text)

    def grain(self, x: float, y: float, w: float, h: float, along: bool = True) -> None:
        pen = self.pen(self.soft, 0.9)
        self.p.setPen(pen)
        path = QPainterPath()
        if along:
            for i in range(1, 5):
                yy = y + h * i / 5
                path.moveTo(QPointF(x + 3, yy))
                path.cubicTo(QPointF(x + w * 0.35, yy - 3), QPointF(x + w * 0.65, yy + 3), QPointF(x + w - 3, yy))
        else:
            for i in range(1, 7):
                xx = x + w * i / 7
                path.moveTo(QPointF(xx, y + 3))
                path.cubicTo(QPointF(xx - 3, y + h * 0.35), QPointF(xx + 3, y + h * 0.65), QPointF(xx, y + h - 3))
        self.p.setBrush(Qt.BrushStyle.NoBrush)
        self.p.drawPath(path)

    def floor(self, x1: float, x2: float, y: float) -> None:
        self.line(x1, y, x2, y, self.soft, 1.2)
        for x in range(int(x1), int(x2), 9):
            self.line(x, y, x - 5, y + 5, self.soft, 0.8)


# ============================================================================ the drawings (tips)
def front_gap(c: Canvas) -> None:
    gap = C.Cabinet().front_gap
    c.board(40, 14, 160, 104, fill=c.tint(c.ink, 14))
    c.board(43, 17, 75, 98, c.blue, c.tint(c.blue, 40))
    c.board(122, 17, 75, 98, c.blue, c.tint(c.blue, 40))
    c.circle(110, 66, 2.2, c.ink, c.ink)
    c.circle(130, 66, 2.2, c.ink, c.ink)
    c.arrow(104, 40, 117, 40)
    c.arrow(136, 40, 123, 40)
    # Quality round (U24): the value above the carcass with a leader down the gap, never across the door edges.
    c.line(120, 13, 120, 34, c.accent, 0.9)
    c.text(120, 7, f"{_g(gap)} mm", c.accent, 10, True)
    c.arrow(26, 100, 39, 100)
    c.text(37, 88, f"{_g(gap / 2)} mm", c.accent, 9, True, align="r")


def overlay(c: Canvas) -> None:
    t, gap = 18.0, C.Cabinet().front_gap
    titles = {key: tr(C.OVERLAY_NAMES[key]) for key in C.DOOR_OVERLAYS}
    for index, key in enumerate(C.DOOR_OVERLAYS):
        x0 = 4 + index * 78
        side_x = x0 + 12
        c.board(side_x, 30, 16, 70)                          # the carcass side, seen from above
        c.line(side_x + 16, 100, side_x + 64, 100, c.soft, 1.0, True)
        cover = {"full": 16 - 2, "half": 8 - 2, "inset": -18}[key]
        if key == "inset":
            c.board(side_x + 16 + 2, 30, 46, 12, c.blue, c.tint(c.blue, 70))
        else:
            c.board(side_x + 16 - cover, 16, 48 + cover, 12, c.blue, c.tint(c.blue, 70))
        c.text(x0 + 38, 118, titles[key], size=8.5, bold=True)
    full, half = t - gap / 2, t / 2 - gap / 2
    c.text(120, 132, f"{_g(full)} · {_g(half)} · −{_g(gap)} mm", c.accent, 9, True)


def plinth(c: Canvas) -> None:
    height, setback = 100.0, C.Cabinet().plinth_setback
    c.floor(20, 225, 124)
    c.board(70, 10, 120, 74)                                  # the carcass side (section)
    c.board(70, 84, 120, 6)                                   # bottom
    c.board(190, 10, 7, 80, c.blue, c.tint(c.blue, 70))       # door
    c.board(70, 90, 8, 34)                                    # back part of the side to the floor
    c.board(160, 90, 7, 34, c.accent, c.tint(c.accent, 60))   # plinth board, set back
    c.dim(167, 100, 197, 100, f"{_g(setback)}", -7)
    c.dim(214, 90, 214, 124, f"{_g(height)}", 7)


def back_groove(c: Canvas) -> None:
    depth, setback, back = C.BACK_GROOVE_DEPTH, C.BACK_GROOVE_SETBACK, 8.0
    k = 2.2                                                   # mm → canvas
    side_x, side_w = 60, 18 * k
    c.board(side_x, 6, side_w, 128)                           # the side, seen from above, rear edge at the bottom
    groove_y = 134 - (setback + back) * k
    c.board(side_x + side_w - depth * k, groove_y, depth * k, back * k + 1.5, c.soft, c.paper)
    c.board(side_x + side_w - (depth - C.BACK_GROOVE_PLAY) * k, groove_y + 0.7, 110, back * k,
            c.blue, c.tint(c.blue, 70))
    c.dim(side_x + side_w + 6, 134, side_x + side_w + 6, 134 - setback * k, _g(setback), 8)
    c.dim(side_x + side_w - depth * k, groove_y - 6, side_x + side_w, groove_y - 6, _g(depth), -7)
    c.line(30, 134, 215, 134, c.soft, 1.0, True)


def shelf_pins(c: Canvas) -> None:
    line, pitch = D.SYSTEM_LINE, D.SYSTEM_PITCH
    k = 1.3
    c.board(30, 6, 180, 128)                                  # inside face of a side; front edge on the left
    for row in range(-2, 3):
        y = 70 + row * pitch * k
        c.circle(30 + line * k, y, 3.0, c.ink, c.paper)
        c.circle(210 - line * k, y, 3.0, c.ink, c.paper)
    c.board(30, 70 - D.SHELF_PIN_DROP * k - 14, 180, 14 - 2, c.blue, c.tint(c.blue, 60))
    c.dim(30, 118, 30 + line * k, 118, _g(line), 9)
    c.dim(30 + line * k + 14, 70, 30 + line * k + 14, 70 + pitch * k, _g(pitch), 8)


def cam_lock(c: Canvas) -> None:
    a = D.MINIFIX_A
    k = 1.6
    c.board(24, 8, 18 * k, 120)                               # the side (mating face on its right)
    side_face = 24 + 18 * k
    c.board(side_face, 92, 170, 18 * k)                       # the bottom board, butting the side
    cam_x = side_face + a * k
    c.circle(cam_x, 92 + 18 * k / 2, D.MINIFIX_HOUSING * k / 2, c.accent, c.tint(c.accent, 60), 1.6)
    c.line(side_face - 8, 92 + 18 * k / 2, cam_x, 92 + 18 * k / 2, c.blue, 2.2)
    c.circle(side_face - 8, 92 + 18 * k / 2, 2.3, c.blue, c.blue)
    c.dim(side_face, 76, cam_x, 76, _g(a), -7)
    dowel_x = cam_x + 50
    c.board(dowel_x - D.DOWEL * k / 2, 92 - 10, D.DOWEL * k, 18 * k + 2, c.soft, c.tint(c.ink, 50), 1.0)
    c.text(dowel_x + 9, 72, f"Ø{_g(D.DOWEL)}", c.soft, 8, align="l")
    c.text(cam_x, 60, f"Ø{_g(D.MINIFIX_HOUSING)}", c.accent, 9, True)


def pilot(c: Canvas) -> None:
    k = 1.6
    c.board(20, 30, 18 * k, 100)                              # the side, drilled through
    edge = 20 + 18 * k
    c.board(edge, 56, 175, 18 * k)                            # the board whose edge takes the screw
    cy = 56 + 18 * k / 2
    c.board(20, cy - D.CONFIRMAT_THROUGH * k / 2, 18 * k, D.CONFIRMAT_THROUGH * k, c.soft, c.paper)
    c.poly([(20, cy - D.CONFIRMAT_HEAD[0] * k / 2), (20 + D.CONFIRMAT_HEAD[1] * k * 2, cy - D.CONFIRMAT_THROUGH * k / 2),
            (20 + D.CONFIRMAT_HEAD[1] * k * 2, cy + D.CONFIRMAT_THROUGH * k / 2), (20, cy + D.CONFIRMAT_HEAD[0] * k / 2)],
           c.soft, c.paper)
    pilot_end = edge + (D.CONFIRMAT_LENGTH - 18) * k + 10
    c.board(edge, cy - D.CONFIRMAT_PILOT * k / 2, pilot_end - edge, D.CONFIRMAT_PILOT * k, c.accent,
            c.tint(c.accent, 90))
    c.dim(edge, 36, pilot_end, 36, f"Ø{_g(D.CONFIRMAT_PILOT)}", -7)
    c.text(20 + 9 * k, 20, f"Ø{_g(D.CONFIRMAT_THROUGH)}", size=8.5, bold=True)


def edge_band(c: Canvas) -> None:
    c.board(30, 26, 180, 84)
    c.line(30, 26, 210, 26, c.accent, 5.0)
    c.line(30, 110, 210, 110, c.accent, 5.0)
    c.line(210, 26, 210, 110, c.accent, 5.0)
    c.text(120, 16, "L", c.accent, 10, True)
    c.text(222, 68, "W", c.accent, 10, True, "l")
    c.text(120, 68, f"{_g(C.CARCASS_BAND_THICKNESS)} · {_g(C.FRONT_BAND_THICKNESS)} mm", c.soft, 9)
    c.text(120, 128, "L 2 · W 1", c.ink, 9, True)


def grain(c: Canvas) -> None:
    c.board(24, 18, 140, 54)
    c.grain(24, 18, 140, 54, True)
    c.arrow(40, 84, 150, 84, c.accent)
    c.board(184, 18, 36, 104)
    c.grain(184, 18, 36, 104, False)
    c.arrow(232, 116, 232, 26, c.accent)


def worktop_overhang(c: Canvas) -> None:
    overhang, thickness = C.Cabinet().worktop_overhang, 38.0
    c.floor(10, 230, 128)
    c.board(40, 30, 140, 98)                                  # carcass side (section)
    c.board(180, 34, 8, 80, c.blue, c.tint(c.blue, 70))       # door
    c.board(30, 16, 158 + overhang * 0.9, 14, c.accent, c.tint(c.accent, 60))
    c.dim(188, 8, 188 + overhang * 0.9, 8, _g(overhang), -6)
    c.dim(20, 16, 20, 30, _g(thickness), -6)


def hinge(c: Canvas) -> None:
    k = 1.2
    c.board(30, 14, 130, 112, c.blue, c.tint(c.blue, 35))     # the back of the door; hinge edge on the left
    cup_x = 30 + D.HINGE_EDGE * k
    for y in (14 + 28, 14 + 112 - 28):
        c.circle(cup_x, y, D.HINGE_CUP * k / 2, c.accent, c.tint(c.accent, 60), 1.6)
        c.line(cup_x + D.HINGE_PLATE_SPREAD * k / 2 + 14, y - 10, cup_x + D.HINGE_PLATE_SPREAD * k / 2 + 14, y + 10,
               c.soft, 1.0, True)
    c.dim(30, 128, cup_x, 128, _g(D.HINGE_EDGE), 0)
    c.text(cup_x, 14 + 28, f"Ø{_g(D.HINGE_CUP)}", c.accent, 8.5, True)
    c.text(200, 40, "110°", c.ink, 11, True)
    c.p.setPen(c.pen(c.soft, 1.0, True))
    c.p.drawArc(QRectF(170, 50, 60, 60), 0, 110 * 16)


def slide(c: Canvas) -> None:
    clear = C.DRAWER_SLIDE_CLEARANCE
    k = 1.6
    c.board(20, 22, 12, 112)
    c.board(208, 22, 12, 112)
    c.board(32, 124, 176, 10)                                 # back
    c.board(32 + clear * k + 2, 30, 176 - 2 * clear * k - 4, 86, c.blue, c.tint(c.blue, 35))
    for x in (32 + 1, 208 - clear * k + 1):
        c.board(x, 32, clear * k - 2, 82, c.accent, c.tint(c.accent, 80), 1.0)
    c.dim(32, 14, 32 + clear * k, 14, "", 0)
    c.text(32 + clear * k + 6, 12, _g(clear), c.accent, 9, True, "l")
    c.dim(226, 32, 226, 114, "", 7)
    c.text(232, 72, "L", c.accent, 10, True, "l")


def handle_spacing(c: Canvas) -> None:
    spacing = C.Cabinet().handle_spacing
    k = 0.75
    c.board(40, 6, 120, 128, c.blue, c.tint(c.blue, 30))
    x = 160 - D.HANDLE_EDGE * k
    top, bottom = 70 - spacing * k / 2, 70 + spacing * k / 2
    c.p.setPen(c.pen(c.ink, 1.4))
    c.p.setBrush(QBrush(c.tint(c.ink, 60)))
    c.p.drawRoundedRect(QRectF(x - 3, top - 8, 6, bottom - top + 16), 3, 3)
    for y in (top, bottom):
        c.circle(x, y, 2.2, c.accent, c.accent)
    c.dim(x - 18, top, x - 18, bottom, _g(spacing), -6)
    c.dim(x, 124, 160, 124, _g(D.HANDLE_EDGE), -6)


def frame(c: Canvas) -> None:
    width = C.Cabinet().frame_width
    k = 0.55
    w = width * k
    c.board(70, 8, 100, 124, c.blue, c.tint(c.blue, 55))
    c.board(70 + w, 8 + w, 100 - 2 * w, 124 - 2 * w, c.soft, c.tint(c.ink, 12))
    c.line(70 + w, 8, 70 + w, 132, c.blue, 1.0)
    c.line(170 - w, 8, 170 - w, 132, c.blue, 1.0)
    c.dim(70, 138, 70 + w, 138, "", 0)
    c.text(60, 136, _g(width), c.accent, 9, True, "r")
    c.text(120, 70, f"{_g(C.Cabinet().frame_panel_thickness)} mm", c.soft, 9)


def cutout(c: Canvas) -> None:
    edge = C.MIN_CUTOUT_EDGE
    c.board(10, 20, 220, 100, c.accent, c.tint(c.accent, 30))       # worktop from above, front at the bottom
    c.p.setPen(c.pen(c.ink, 1.4))
    c.p.setBrush(QBrush(c.paper))
    c.p.drawRoundedRect(QRectF(70, 46, 100, 54), 8, 8)
    c.circle(150, 60, 4, c.soft)
    c.dim(190, 100, 190, 120, _g(edge), 8)
    c.dim(190, 20, 190, 46, _g(edge), 8)
    c.text(120, 132, "▼", c.soft, 9)


# ============================================================================ the drawings (lessons)
def _cabinet(c: Canvas, x: float, y: float, w: float, h: float, doors: int = 1, drawers: int = 0,
             highlight: bool = False) -> None:
    c.board(x, y, w, h, c.blue if highlight else None, c.tint(c.ink, 12))
    top = y + 2
    for _ in range(drawers):
        c.board(x + 2, top, w - 4, h * 0.2 - 2, c.blue, c.tint(c.blue, 45))
        c.line(x + w / 2 - 6, top + h * 0.1 - 1, x + w / 2 + 6, top + h * 0.1 - 1, c.ink, 2.0)
        top += h * 0.2
    if doors:
        width = (w - 4) / doors
        for index in range(doors):
            c.board(x + 2 + index * width + (1 if index else 0), top, width - (1 if doors > 1 else 0), y + h - 2 - top,
                    c.blue, c.tint(c.blue, 35))


def template(c: Canvas) -> None:
    for index, (doors, drawers) in enumerate(((1, 0), (0, 3), (1, 1), (2, 0))):
        y = 10 + index * 31
        selected = index == 2
        c.board(20, y, 200, 26, c.accent if selected else c.soft, c.tint(c.accent, 40) if selected else c.paper)
        _cabinet(c, 26, y + 3, 22, 20, doors, drawers)
        c.line(58, y + 13, 58 + (120 if selected else 90), y + 13, c.ink if selected else c.soft, 3.0)
    c.arrow(232, 87, 222, 87)


def dimensions(c: Canvas) -> None:
    c.poly([(60, 30), (90, 12), (190, 12), (160, 30)], c.ink, c.tint(c.ink, 20))
    c.poly([(160, 30), (190, 12), (190, 110), (160, 128)], c.ink, c.tint(c.ink, 30))
    _cabinet(c, 60, 30, 100, 98, 1)
    c.dim(60, 136, 160, 136, "W", -0.1)
    c.dim(44, 30, 44, 128, "H", -4)
    c.dim(166, 132, 196, 114, "", 0)
    c.text(204, 128, "D", c.accent, 9, True)


def add(c: Canvas) -> None:
    _cabinet(c, 70, 20, 100, 100, 1)
    c.circle(186, 34, 16, c.green, c.tint(c.green, 60), 2)
    c.line(178, 34, 194, 34, c.paper, 3)
    c.line(186, 26, 186, 42, c.paper, 3)


def apply(c: Canvas) -> None:
    _cabinet(c, 50, 20, 80, 100, 1)
    c.dim(50, 128, 130, 128, "450", 9)
    c.line(130, 20, 150, 20, c.soft, 1, True)
    c.line(150, 20, 150, 120, c.soft, 1, True)
    c.line(130, 120, 150, 120, c.soft, 1, True)
    c.circle(190, 50, 18, c.green, c.tint(c.green, 60), 2)
    c.line(180, 50, 188, 58, c.paper, 3)
    c.line(188, 58, 201, 42, c.paper, 3)


def cut_list(c: Canvas) -> None:
    c.board(14, 10, 212, 120, c.soft, c.paper)
    c.board(14, 10, 212, 18, c.soft, c.tint(c.ink, 30))
    for row in range(1, 6):
        y = 28 + row * 17
        c.line(14, y, 226, y, c.soft, 0.8)
    for x in (90, 130, 170, 200):
        c.line(x, 10, x, 130, c.soft, 0.8)
    for row in range(5):
        y = 36 + row * 17
        c.line(22, y, 22 + 40 + (row % 3) * 10, y, c.ink, 2.5)
        c.line(96, y, 122, y, c.ink, 2.5)
        c.line(136, y, 160, y, c.ink, 2.5)
        c.line(176, y, 178 + 10 * (row % 2), y, c.accent, 3.5)


def doors(c: Canvas) -> None:
    _cabinet(c, 50, 10, 140, 120, 2, 1)
    c.arrow(30, 70, 50, 70)


def drawers(c: Canvas) -> None:
    _cabinet(c, 50, 10, 140, 120, 2, 2)
    c.arrow(30, 22, 50, 22)
    c.arrow(30, 46, 50, 46)


def this_part(c: Canvas) -> None:
    c.board(50, 10, 140, 120, None, c.tint(c.ink, 12))
    c.board(56, 16, 128, 108, c.soft, c.paper)
    c.board(56, 50, 128, 7)
    c.board(56, 84, 128, 7, c.accent, c.tint(c.accent, 90), 2.2)
    c.poly([(150, 92), (150, 112), (155, 107), (159, 116), (162, 114), (158, 106), (165, 106)], c.ink, c.paper, 1.2)
    c.arrow(120, 106, 120, 66)


def room(c: Canvas) -> None:
    c.board(20, 20, 200, 16, c.soft, c.tint(c.ink, 45))       # wall 1 seen from above
    c.line(20, 36, 20, 120, c.soft, 1, True)
    c.line(220, 36, 220, 120, c.soft, 1, True)
    c.dim(20, 12, 220, 12, "3000", -1)
    c.text(120, 28, "1", c.paper, 9, True)
    c.board(30, 36, 60, 34, c.blue, c.tint(c.blue, 35))
    c.board(90, 36, 40, 34, c.blue, c.tint(c.blue, 35))


def appliances(c: Canvas) -> None:
    c.board(20, 30, 200, 16, c.soft, c.tint(c.ink, 45))
    labels = ("sink", "dishwasher", "hob")
    for index, kind in enumerate(labels):
        x = 30 + index * 62
        c.board(x, 46, 60, 50, c.blue, c.tint(c.blue, 35))
        if kind == "sink":
            c.p.setPen(c.pen(c.ink, 1.3))
            c.p.setBrush(QBrush(c.paper))
            c.p.drawRoundedRect(QRectF(x + 10, 54, 40, 30), 5, 5)
        elif kind == "hob":
            for dx, dy in ((18, 62), (42, 62), (18, 82), (42, 82)):
                c.circle(x + dx, dy, 7, c.ink)
        else:
            c.board(x + 6, 52, 48, 38, c.soft, c.tint(c.ink, 20))
            c.circle(x + 30, 71, 10, c.soft)
    c.board(26, 44, 190, 56, c.accent, None, 1.0)


def hood(c: Canvas) -> None:
    c.floor(10, 230, 130)
    c.board(80, 84, 80, 46, c.blue, c.tint(c.blue, 35))
    c.board(76, 80, 88, 5, c.accent, c.tint(c.accent, 60))
    for dx in (95, 125, 145):
        c.line(dx - 6, 79, dx + 6, 79, c.ink, 2)
    c.poly([(90, 30), (150, 30), (160, 44), (80, 44)], c.ink, c.tint(c.ink, 40))
    c.board(110, 4, 20, 26, c.ink, c.tint(c.ink, 25))
    c.dim(178, 44, 178, 80, "650", 8)


def kitchen_plan(c: Canvas) -> None:
    c.board(10, 14, 220, 10, c.soft, c.tint(c.ink, 45))
    for index in range(4):
        c.board(14 + index * 52, 24, 52, 34, c.blue, c.tint(c.blue, 35))
    c.board(10, 24, 220, 38, c.accent, None, 1.4)
    c.p.setPen(c.pen(c.ink, 1.2))
    c.p.drawRoundedRect(QRectF(26, 30, 28, 20), 4, 4)
    for dx in (124, 140):
        c.circle(dx, 36, 5, c.ink)
        c.circle(dx, 50, 5, c.ink)
    c.board(14, 80, 208, 48, c.soft, c.paper)
    for index in range(4):
        c.board(18 + index * 50, 102, 48, 24, c.blue, c.tint(c.blue, 35))
    c.board(16, 98, 204, 4, c.accent, c.tint(c.accent, 80))
    c.board(120, 82, 40, 10, c.ink, c.tint(c.ink, 30))


def holes(c: Canvas) -> None:
    c.board(24, 14, 192, 112)
    points = [(40, 30), (40, 110), (200, 30), (200, 110), (70, 30), (70, 110), (120, 62), (120, 94)]
    for number, (x, y) in enumerate(points, 1):
        c.circle(x, y, 4.5, c.accent, c.paper, 1.5)
        c.text(x + 9, y - 7, str(number), c.ink, 8, True, "l")
    c.text(120, 132, "(0,0) ◣", c.soft, 8)


def labels(c: Canvas) -> None:
    c.board(30, 14, 180, 112, c.soft, c.paper)
    c.line(42, 32, 140, 32, c.ink, 4)
    c.line(42, 48, 120, 48, c.soft, 3)
    c.line(42, 60, 110, 60, c.soft, 3)
    for index in range(26):
        width = 1.2 if index % 3 else 2.4
        c.line(44 + index * 3.6, 84, 44 + index * 3.6, 112, c.ink, width)
    c.board(150, 70, 44, 44, c.ink, c.paper, 1)
    for x in range(3):
        for y in range(3):
            if (x + y) % 2 == 0 or x == y:
                c.board(154 + x * 13, 74 + y * 13, 10, 10, c.ink, c.ink, 0.5)
    c.board(160, 24, 34, 24, c.accent, None, 1.2)
    c.line(160, 24, 194, 24, c.accent, 3.0)


def sheet(c: Canvas) -> None:
    c.board(10, 14, 220, 112, c.soft, c.tint(c.ink, 8))
    parts = [(12, 16, 90, 50), (104, 16, 90, 50), (196, 16, 32, 108), (12, 68, 60, 56), (74, 68, 60, 56),
             (136, 68, 58, 26), (136, 96, 58, 28)]
    for x, y, w, h in parts:
        c.board(x, y, w, h, c.blue, c.tint(c.blue, 40), 1.1)


def cnc(c: Canvas) -> None:
    sheet(c)
    c.p.setPen(c.pen(c.accent, 1.6, True))
    c.p.setBrush(Qt.BrushStyle.NoBrush)
    c.p.drawRect(QRectF(10, 12, 96, 56))
    c.poly([(98, 2), (114, 2), (110, 10), (102, 10)], c.ink, c.tint(c.ink, 50))
    c.line(106, 10, 106, 14, c.accent, 2.4)


def table(c: Canvas) -> None:
    c.floor(10, 230, 128)
    c.board(20, 22, 200, 12)
    c.grain(20, 22, 200, 12, True)
    c.board(36, 34, 14, 94)
    c.board(190, 34, 14, 94)
    c.board(50, 34, 140, 18, c.blue, c.tint(c.blue, 40))
    c.board(50, 96, 140, 8, c.soft, c.tint(c.ink, 20))


def tenon(c: Canvas) -> None:
    k = 2.0
    leg = 50 * k / 1.6
    x0, y0 = 120 - leg / 2, 70 - leg / 2
    c.board(x0, y0, leg, leg)                                 # the leg seen from above (section)
    c.board(10, y0 + leg - 18, x0 - 10, 12, c.blue, c.tint(c.blue, 40))
    c.board(x0 + 18, y0 + leg, 12, 140 - y0 - leg, c.blue, c.tint(c.blue, 40))
    c.poly([(x0, y0 + leg - 18), (x0 + leg - 14, y0 + leg - 18), (x0 + leg - 26, y0 + leg - 6), (x0, y0 + leg - 6)],
           c.accent, c.tint(c.accent, 80))
    c.poly([(x0 + 18, y0 + leg), (x0 + 18, y0 + 14), (x0 + 30, y0 + 26), (x0 + 30, y0 + leg)],
           c.accent, c.tint(c.accent, 80))
    c.text(x0 + leg + 26, y0 + 20, "45°", c.accent, 10, True, "l")


def stock(c: Canvas) -> None:
    for index, (w, h) in enumerate(((190, 18), (160, 18), (120, 16), (200, 14))):
        y = 14 + index * 30
        c.board(20, y, w, h)
        c.grain(20, y, w, h, True)
        c.board(26, y + 3, w - 18, h - 6, c.accent, None, 1.2)


def inch(c: Canvas) -> None:
    c.board(14, 40, 212, 60, c.ink, c.tint(c.ink, 15))
    for mm in range(0, 201, 5):
        x = 20 + mm
        c.line(x, 40, x, 40 + (12 if mm % 50 == 0 else 8 if mm % 10 == 0 else 5), c.ink, 0.9)
        if mm % 50 == 0:
            c.text(x, 60, str(mm), c.ink, 8)
    for eighth in range(0, int(200 / 25.4 * 8) + 1):
        x = 20 + eighth * 25.4 / 8
        tall = 14 if eighth % 8 == 0 else 9 if eighth % 4 == 0 else 6 if eighth % 2 == 0 else 4
        c.line(x, 100, x, 100 - tall, c.accent, 0.9)
        if eighth % 8 == 0:
            c.text(x, 80, f"{eighth // 8}″", c.accent, 8, True)
    c.text(120, 22, "1″ = 25.4 mm", c.ink, 11, True)
    c.text(120, 122, "23 5/8″ = 600.1 mm", c.accent, 10, True)


# ============================================================================ the drawings (bound parts, stage BP2)
def _open_cabinet(c: Canvas, x: float = 50, w: float = 140, shelf: bool = True) -> None:
    """An open cabinet seen from the front: sides, bottom, top and a shelf (8 units thick)."""
    c.board(x, 10, w, 120, None, c.tint(c.ink, 14))
    c.board(x + 8, 18, w - 16, 104, c.soft, c.paper)
    if shelf:
        c.board(x + 8, 70, w - 16, 7)


def bound_space(c: Canvas) -> None:
    _open_cabinet(c)
    c.line(58, 18, 182, 18, c.accent, 3.0)              # what closes the clicked space: above, below, left, right
    c.line(58, 70, 182, 70, c.accent, 3.0)
    c.line(58, 18, 58, 70, c.blue, 3.0)
    c.line(182, 18, 182, 70, c.blue, 3.0)
    c.circle(120, 44, 3.5, c.accent, c.accent)
    c.arrow(120, 39, 120, 23)
    c.arrow(120, 49, 120, 65)
    c.arrow(114, 44, 63, 44)
    c.arrow(126, 44, 177, 44)
    c.poly([(132, 50), (132, 68), (137, 63), (141, 72), (144, 70), (140, 62), (147, 62)], c.ink, c.paper, 1.2)


def bound_align(c: Canvas) -> None:
    c.board(14, 104, 212, 16, c.soft, c.tint(c.ink, 30))     # the part whose face the board is placed on
    c.line(14, 104, 226, 104, c.accent, 2.6)                 # the placing face
    c.line(14, 78, 226, 78, c.accent, 1.2, True)             # the placing plane: the face moved by the gap
    c.dim(20, 104, 20, 78, "", 0)
    for x, top, word in ((40, 64, "align|Beyond"), (100, 71, "align|Centred"), (160, 78, "align|Before")):
        c.board(x, top, 48, 14, c.blue, c.tint(c.blue, 70))
        c.text(x + 24, 44, tr(word), c.ink, 9, True)


def bound_shelf(c: Canvas) -> None:
    _open_cabinet(c)
    c.board(58, 40, 124, 7, c.accent, c.tint(c.accent, 70), 1.6)      # the new shelf, in the middle of the space
    c.dim(196, 18, 196, 40, "=", 0)
    c.dim(196, 47, 196, 70, "=", 0)


def bound_copies(c: Canvas) -> None:
    _open_cabinet(c)
    for top in (29.7, 51.3):
        c.board(58, top, 124, 7, c.accent, c.tint(c.accent, 70), 1.6)
    for low, high in ((18, 29.7), (36.7, 51.3), (58.3, 70)):
        c.dim(196, low, 196, high, "", 0)
    c.text(214, 44, "= = =", c.accent, 9, True)


def bound_follow(c: Canvas) -> None:
    _open_cabinet(c, 30, 140)
    c.line(170, 10, 210, 10, c.soft, 1.0, True)
    c.line(210, 10, 210, 130, c.soft, 1.0, True)
    c.line(170, 130, 210, 130, c.soft, 1.0, True)
    c.board(38, 40, 124, 7, c.accent, c.tint(c.accent, 70), 1.6)
    c.board(162, 40, 40, 7, c.accent, c.tint(c.accent, 25), 1.0)
    c.arrow(150, 100, 200, 100)
    c.arrow(150, 56, 196, 56, c.blue)


DRAWINGS: dict[str, Callable[[Canvas], None]] = {
    # tips
    "front_gap": front_gap, "overlay": overlay, "plinth": plinth, "back_groove": back_groove,
    "shelf_pins": shelf_pins, "cam_lock": cam_lock, "pilot": pilot, "edge_band": edge_band, "grain": grain,
    "worktop_overhang": worktop_overhang, "hinge": hinge, "slide": slide, "handle_spacing": handle_spacing,
    "frame": frame, "cutout": cutout,
    # lessons
    "template": template, "dimensions": dimensions, "add": add, "apply": apply, "cut_list": cut_list,
    "doors": doors, "drawers": drawers, "this_part": this_part, "room": room, "worktop": cutout,
    "appliances": appliances, "hood": hood, "kitchen_plan": kitchen_plan, "holes": holes, "labels": labels,
    "sheet": sheet, "cnc": cnc, "table": table, "tenon": tenon, "stock": stock, "inch": inch,
    # bound parts (stage BP2): tips and the lesson
    "bound_space": bound_space, "bound_align": bound_align, "bound_shelf": bound_shelf, "bound_copies": bound_copies,
    "bound_follow": bound_follow,
}


def paint(name: str, painter: QPainter, rect: QRectF, palette: QPalette | None = None) -> None:
    """Paint one drawing into ``rect``; an unknown name paints nothing."""
    drawing = DRAWINGS.get(name)
    if drawing is None:
        return
    canvas = Canvas(painter, rect, palette)
    try:
        drawing(canvas)
    finally:
        canvas.done()


def render(name: str, width: int = 240, height: int = 140, palette: QPalette | None = None) -> QImage:
    """The drawing on its own background (tests, the guide's pictures)."""
    palette = palette or QPalette()
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(palette.color(QPalette.ColorRole.Base))
    painter = QPainter(image)
    paint(name, painter, QRectF(0, 0, width, height), palette)
    painter.end()
    return image


def themed_palette(dark: bool) -> QPalette:
    """A plain light or dark palette (tests and pictures check both themes with it)."""
    palette = QPalette()
    paper, ink = (QColor("#262a30"), QColor("#e8ecf1")) if dark else (QColor("#ffffff"), QColor("#263445"))
    for role in (QPalette.ColorRole.Base, QPalette.ColorRole.Window, QPalette.ColorRole.ToolTipBase):
        palette.setColor(role, paper)
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ToolTipText):
        palette.setColor(role, ink)
    return palette


# Stage BP5: the drawings of the "Your own template" lesson live with the templates' pictures.
from mobilya.ui.own_template_drawings import DRAWINGS as _OWN_TEMPLATE_DRAWINGS  # noqa: E402

DRAWINGS.update(_OWN_TEMPLATE_DRAWINGS)
