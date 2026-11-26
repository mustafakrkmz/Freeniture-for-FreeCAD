"""Painting hatches (November 2026): a cut board or fitting filled with its drafting hatch, in black on white.

``paint_hatch`` clips to the cut outline (less what is machined out of it) and draws the hatch of its kind
(``domain.hatches``): a .pat pattern (``domain.hatch_patterns``: the shipped DIN 919 ones or the workshop's own),
turned with the board so its 0° runs along the board's length, or the painter's own drawing of plywood (its plies,
from the board's real thickness), solid wood (growth rings across the grain, fibres along it) and glass. Sizes of a
pattern are paper millimetres: ``paper_px`` is the device size of one paper millimetre, ``model_px`` of one model
millimetre (the view's scale).
"""
import math

from mobilya.domain.hatch_patterns import OWN, Pattern, shipped
from mobilya.ui.qt import QColor, QPainter, QPainterPath, QPen, QPointF, Qt

LINE = QColor("#2b2f36")
_EPS = 1e-9


def _hash(a: int, b: int) -> float:
    value = math.sin(a * 12.9898 + b * 78.233) * 43758.5453
    return value - math.floor(value)


def paint_pattern(painter: QPainter, path: QPainterPath, pattern: Pattern, paper_px: float, turn: float = 0.0,
                  width: float = 0.5) -> None:
    """Draw a .pat pattern clipped to ``path`` (device coordinates, y down; the pattern's y up), turned ``turn``°."""
    box = path.boundingRect()
    corners = [(box.left() / paper_px, -box.top() / paper_px), (box.right() / paper_px, -box.top() / paper_px),
               (box.left() / paper_px, -box.bottom() / paper_px), (box.right() / paper_px, -box.bottom() / paper_px)]
    pen = QPen(LINE, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    for family in pattern.families:
        angle = math.radians(family.angle + turn)
        d = (math.cos(angle), math.sin(angle))
        n = (-d[1], d[0])
        ox, oy = family.origin
        step_x, step_y = family.delta
        # Lines k: through origin + k*(step_x*d + step_y*n), along d.
        across = [((cx - ox) * n[0] + (cy - oy) * n[1]) / step_y for cx, cy in corners]
        along = [(cx * d[0] + cy * d[1]) for cx, cy in corners]
        k0, k1 = math.floor(min(across)) - 1, math.ceil(max(across)) + 1
        t0, t1 = min(along), max(along)
        if k1 - k0 > 4000:
            continue
        length = sum(abs(x) for x in family.dashes)
        for k in range(k0, k1 + 1):
            px, py = ox + k * (step_x * d[0] + step_y * n[0]), oy + k * (step_x * d[1] + step_y * n[1])
            base = px * d[0] + py * d[1]                  # where the line's dash pattern starts, along d
            foot = (px - base * d[0], py - base * d[1])   # the line's point at t = 0

            def point(t: float) -> QPointF:
                return QPointF((foot[0] + t * d[0]) * paper_px, -(foot[1] + t * d[1]) * paper_px)
            if not family.dashes:
                painter.drawLine(point(t0), point(t1))
                continue
            t = base - math.ceil((base - t0) / length) * length if length > _EPS else t0
            guard = 0
            while t < t1 and guard < 20000:
                for dash in family.dashes:
                    if dash > _EPS:
                        if t + dash > t0:
                            painter.drawLine(point(max(t, t0)), point(min(t + dash, t1)))
                    elif abs(dash) <= _EPS:
                        if t0 <= t <= t1:
                            painter.drawPoint(point(t))
                    t += abs(dash)
                    guard += 1


def paint_hatch(painter: QPainter, path: QPainterPath, hatch: str, grain: str = "", thickness: str = "",
                paper_px: float = 3.78, model_px: float = 1.0, own: dict | None = None) -> None:
    """Fill ``path`` with the hatch of its kind (black on white). ``thickness``: "u" when the board's thickness runs
    across the picture (a standing board: its patterns turn 90°), "v" along it, "" lying in the plane."""
    box = path.boundingRect()
    painter.save()
    painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
    painter.fillRect(box, QColor("white"))
    turn = 90.0 if thickness == "u" else 0.0
    pattern = (own or {}).get(hatch[len(OWN):]) if hatch.startswith(OWN) else shipped(hatch)
    if pattern is not None:
        paint_pattern(painter, path, pattern, paper_px, turn)
    elif hatch == "plywood":
        _plywood(painter, box, thickness, paper_px, model_px)
    elif hatch == "solid":
        _solid(painter, box, grain, paper_px)
    elif hatch == "glass":
        _glass(painter, box, paper_px)
    else:
        paint_pattern(painter, path, shipped("generic"), paper_px, turn)
    painter.restore()


def _plywood(painter: QPainter, box, thickness: str, paper_px: float, model_px: float) -> None:
    """The plies parallel to the faces, from the board's real thickness (about 2.5 mm a ply, odd); every other ply
    runs across: short ticks."""
    painter.setPen(QPen(LINE, 0.5))
    across_u = thickness == "u"
    size = box.width() if across_u else box.height()
    plies = max(3, int(round(size / max(model_px * 2.5, 1.0))) | 1)
    step = size / plies
    left, top, right, bottom = box.left(), box.top(), box.right(), box.bottom()
    for k in range(1, plies):
        if across_u:
            painter.drawLine(QPointF(left + k * step, top), QPointF(left + k * step, bottom))
        else:
            painter.drawLine(QPointF(left, top + k * step), QPointF(right, top + k * step))
    gap = 1.6 * paper_px
    for k in range(1, plies, 2):
        pos = (left if across_u else top) + (k + 0.5) * step
        t, end = (top if across_u else left) + gap / 2, bottom if across_u else right
        while t < end:
            if across_u:
                painter.drawLine(QPointF(pos - step * 0.3, t), QPointF(pos + step * 0.3, t))
            else:
                painter.drawLine(QPointF(t, pos - step * 0.3), QPointF(t, pos + step * 0.3))
            t += gap


def _solid(painter: QPainter, box, grain: str, paper_px: float) -> None:
    painter.setPen(QPen(LINE, 0.45))
    spacing = 1.3 * paper_px
    left, top, right, bottom = box.left(), box.top(), box.right(), box.bottom()
    if grain == "across":                       # growth rings round a pith below the board
        centre = QPointF(left - box.width() * 0.4, bottom + box.height() * 1.5)
        radius = spacing
        far = math.hypot(right - centre.x(), top - centre.y())
        k = 0
        while radius < far:
            painter.drawEllipse(centre, radius, radius * 0.92)
            radius += spacing * (0.8 + 0.5 * _hash(k, 3))
            k += 1
        return
    along_u = grain != "v"
    pos, end = (top if along_u else left) + spacing / 2, bottom if along_u else right
    k = 0
    while pos < end:
        wave = QPainterPath()
        start, stop = (left, right) if along_u else (top, bottom)
        t, first = start, True
        while t <= stop + 3 * paper_px:
            offset = 0.35 * paper_px * math.sin(t / (3 * paper_px) + k)
            point = QPointF(t, pos + offset) if along_u else QPointF(pos + offset, t)
            if first:
                wave.moveTo(point)
                first = False
            else:
                wave.lineTo(point)
            t += paper_px
        painter.drawPath(wave)
        pos += spacing * (0.8 + 0.5 * _hash(k, 5))
        k += 1


def _glass(painter: QPainter, box, paper_px: float) -> None:
    painter.setPen(QPen(LINE, 0.45))
    step = 6 * paper_px
    y = box.top() + paper_px
    while y < box.bottom():
        x = box.left() + paper_px
        while x < box.right():
            for d in (0.0, 0.7, 1.4):
                painter.drawLine(QPointF(x + d * paper_px, y + 2 * paper_px), QPointF(x + (d + 1.2) * paper_px, y))
            x += step
        y += step


__all__ = ["paint_hatch", "paint_pattern"]
