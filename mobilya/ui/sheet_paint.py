"""Painting a drawing sheet (November 2026): the paper, its border and title block, and its views.

The same painting serves the sheet editor (any zoom) and the PDF (true size): ``paint_sheet`` draws a sheet with the
paper's top left at ``origin`` and ``k`` device units per paper millimetre and returns where everything went
(``Drawn``: each view's box, each section line and detail circle on its source) so the editor can pick and drag
them. Cabinet views are drawn as line drawings: the edges seen solid, the edges behind nearer boards and the holes,
connectors and grooves inside them as hidden lines, thin dashes (November 2026; a view can turn them off), sections with every cut
board hatched (``ui.hatch_paint``), details as the circle of their source drawn larger with the chains of measures.
"""
from dataclasses import dataclass, field
from datetime import datetime
import math
from pathlib import Path

from mobilya.errors import FurnitureError
from mobilya.i18n import number, tr
from mobilya.services import sections as S
from mobilya.services import sheets as SH
from mobilya.ui.hatch_paint import paint_hatch
from mobilya.ui.qt import (
    QBrush, QColor, QFont, QImage, QMarginsF, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen,
    QPointF, QPolygonF, QRectF, QSizeF, Qt, font_points,
)

INK = QColor("#1f2329")
THIN = QColor("#5f6873")
CUT = QColor("#b3261e")
DETAIL = QColor("#b3261e")
SELECT = QColor("#1f6fd1")
DIMENSION = QColor("#205d90")
BAND = QColor("#1f2329")
LINE_MM = 0.35                  # visible edges (paper mm)
OUTLINE_MM = 0.6                # November 2026: a view's outer edges, a pixel thicker on the screen (ISO 128 thick)
HIDDEN_INK = QColor("#9aa1aa")  # November 2026: hidden edges paler than the seen ones
CUT_MM = 0.5                    # cut outlines
THIN_MM = 0.18                  # beyond and title block rules
HIDDEN_MM = 0.25                # hidden edges: thin dashes (ISO 128-2, line type 02) …
HIDDEN_DASH = (3.0, 1.2)        # … 3 mm dashes, 1.2 mm gaps on the paper at every scale
HIDDEN_LEAST = 1.0              # paper mm: a hole smaller than this on the paper is left out (a dot, not a line)


@dataclass
class Drawn:
    """Device geometry of a painted sheet: view boxes, section lines (two points) and detail circles (centre,
    radius) on their source views, by view id; and the views that could not be drawn (id: reason)."""
    boxes: dict = field(default_factory=dict)
    lines: dict = field(default_factory=dict)
    dims: dict = field(default_factory=dict)        # November 2026: a measure's line (two points) by its id
    circles: dict = field(default_factory=dict)
    problems: dict = field(default_factory=dict)


def _font(painter: QPainter, size: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(max(font_points(painter, size), 1.0))
    font.setBold(bold)
    painter.setFont(font)


def _mm_font(painter: QPainter, height: float, k: float, bold: bool = False) -> None:
    """A font about ``height`` paper mm high (1 mm is 2.835 pt at the paper's own size; ``k`` px per paper mm)."""
    _font(painter, height * 2.835 * k / 3.7795, bold)


def _pen(color: QColor, mm: float, k: float, style=Qt.PenStyle.SolidLine) -> QPen:
    pen = QPen(color, max(mm * k, 0.6), style)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    return pen


class _Map:
    """A view's own mm → device points on the painted sheet."""

    def __init__(self, view: SH.View, found: SH.Picture, origin: QPointF, k: float):
        self.view, self.found, self.origin, self.k = view, found, origin, k

    def __call__(self, u: float, v: float) -> QPointF:
        x, y = SH.to_paper(self.view, self.found, u, v)
        return QPointF(self.origin.x() + x * self.k, self.origin.y() + y * self.k)

    def polygon(self, points) -> QPolygonF:
        return QPolygonF([self(u, v) for u, v in points])

    def paper(self, x: float, y: float) -> QPointF:
        return QPointF(self.origin.x() + x * self.k, self.origin.y() + y * self.k)

    @property
    def model_px(self) -> float:
        return self.view.scale * self.k


def _path(m: _Map, outline, voids=()) -> QPainterPath:
    path = QPainterPath()
    path.addPolygon(m.polygon(outline))
    path.closeSubpath()
    for void in voids:
        hole = QPainterPath()
        hole.addPolygon(m.polygon(void))
        hole.closeSubpath()
        path = path.subtracted(hole)
    return path


# --- the contents of a view ----------------------------------------------------------------------------------------
def hidden_pen(k: float, around: float = 0.0) -> QPen:
    """Thin dashes of the same paper length at every zoom (the pattern is in pen widths). ``around``: the paper
    length (mm) of a small outline (a hole); its dashes are shortened so that at least ten go round it, else a hinge
    cup at 1:10 would be two arcs that read as a solid line."""
    pen = _pen(HIDDEN_INK, HIDDEN_MM, k)
    width = pen.widthF()
    dash, gap = HIDDEN_DASH
    if around:
        dash = max(0.45, min(dash, around / 10 * dash / (dash + gap)))
        gap = max(0.3, dash * gap / HIDDEN_DASH[0])
    pen.setDashPattern([dash * k / width, gap * k / width])
    return pen


def _around(polygon: QPolygonF, k: float) -> float:
    """The length of a closed outline on the paper (mm)."""
    points = [polygon[i] for i in range(polygon.count())]
    return sum(math.hypot(a.x() - b.x(), a.y() - b.y()) for a, b in zip(points, points[1:] + points[:1])) / k


def _dashed(painter: QPainter, polygon: QPolygonF, pen: QPen) -> None:
    """A closed outline in dashes laid from the paper's own origin: each straight edge drawn from its lower end with
    the pattern's phase taken from where it starts, so hidden edges that fall on one another (a back in its two
    grooves, a side behind a door) give the same dashes, not a solid line. A round outline (a hole) as it is."""
    count = polygon.count()
    if count > 8:
        painter.setPen(pen)
        painter.drawPolygon(polygon)
        return
    width = pen.widthF()
    period = sum(pen.dashPattern())
    for index in range(count):
        a, b = polygon[index], polygon[(index + 1) % count]
        dx, dy = b.x() - a.x(), b.y() - a.y()
        if abs(dx) >= abs(dy):
            if dx < 0:
                a, b = b, a
            start = a.x()
        else:
            if dy < 0:
                a, b = b, a
            start = a.y()
        laid = QPen(pen)
        laid.setDashOffset((start / width) % period if period else 0.0)
        painter.setPen(laid)
        painter.drawLine(a, b)


def _closed(polygon: QPolygonF) -> QPainterPath:
    path = QPainterPath()
    path.addPolygon(polygon)
    path.closeSubpath()
    return path


def _paint_boxes(painter: QPainter, m: _Map, boxes: list, shapes: dict | None = None, hidden: list = (),
                 dashed: bool = True) -> None:
    """The parts as rectangles (a board with a shape of its own seen face on as its outline), the farthest first.
    Each part's edges are solid where no nearer part covers them; with ``dashed`` (November 2026) the covered ones,
    and the holes and grooves (``hidden``, ``sections.Hidden``) inside the boards, are thin dashes, as ISO 128 draws
    hidden edges; a hole whose mouth faces the viewer is solid where it is seen. Without ``dashed`` the nearer parts
    hide the farther ones (as before)."""
    shapes = shapes or {}
    polygons = [(role, m.polygon(shapes.get(role) or ((a, b), (c, b), (c, d), (a, d))))
                for role, group, (a, b, c, d) in boxes]
    if not dashed:
        painter.setPen(_pen(INK, LINE_MM, m.k))
        painter.setBrush(QBrush(QColor("white")))
        for _, polygon in polygons:
            painter.drawPolygon(polygon)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        _paint_outline(painter, m, [polygon for _, polygon in polygons])
        return
    covered: list[QPainterPath] = [QPainterPath()] * len(polygons)    # what the nearer parts cover, per part
    nearer = QPainterPath()
    for index in range(len(polygons) - 1, -1, -1):
        covered[index] = nearer
        nearer = nearer.united(_closed(polygons[index][1])).simplified()
    whole = QPainterPath()
    whole.addRect(nearer.boundingRect().adjusted(-50, -50, 50, 50))
    index_of = {}
    for index, (role, _) in enumerate(polygons):
        index_of.setdefault(role, index)
    thin, dashes = _pen(INK, HIDDEN_MM, m.k), hidden_pen(m.k)
    least = HIDDEN_LEAST * m.k
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    # 1. the hidden edges: every part's outline where a nearer part covers it
    for index, (_, polygon) in enumerate(polygons):
        if covered[index].isEmpty() or not covered[index].intersects(polygon.boundingRect()):
            continue
        painter.save()
        painter.setClipPath(covered[index])
        _dashed(painter, polygon, dashes)
        painter.restore()
    # 2. the holes and grooves: dashed inside the boards; one open to the viewer solid where nothing covers it
    for feature in hidden:
        polygon = m.polygon(feature.outline)
        box = polygon.boundingRect()
        if max(box.width(), box.height()) < least:
            continue
        index = index_of.get(feature.role)
        small = hidden_pen(m.k, _around(polygon, m.k))
        if feature.open and index is not None:
            seen = whole.subtracted(covered[index])
            painter.save()
            painter.setClipPath(seen)
            painter.setPen(thin)
            painter.drawPolygon(polygon)
            painter.restore()
            if not covered[index].isEmpty() and covered[index].intersects(box):
                painter.save()
                painter.setClipPath(covered[index])
                _dashed(painter, polygon, small)
                painter.restore()
        else:
            _dashed(painter, polygon, small)
    # 3. the visible edges, solid, over the dashes
    painter.setPen(_pen(INK, LINE_MM, m.k))
    for index, (_, polygon) in enumerate(polygons):
        painter.save()
        if not covered[index].isEmpty():
            painter.setClipPath(whole.subtracted(covered[index]))
        painter.drawPolygon(polygon)
        painter.restore()
    painter.restore()
    _paint_outline(painter, m, [polygon for _, polygon in polygons], nearer)


def _paint_outline(painter: QPainter, m: _Map, polygons: list, whole: QPainterPath | None = None) -> None:
    """November 2026: the view's outer edges (the outline of all its parts together) thicker than the edges inside
    it, as ISO 128 draws visible outlines."""
    if whole is None:
        whole = QPainterPath()
        for polygon in polygons:
            whole = whole.united(_closed(polygon))
        whole = whole.simplified()
    if whole.isEmpty():
        return
    painter.save()
    pen = _pen(INK, OUTLINE_MM, m.k)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(whole)
    painter.restore()


METAL = QColor("#b4bcc6")
METAL_DARK = QColor("#7d8793")
WOOD = QColor("#efdcb4")


def _paint_fill(painter: QPainter, m: _Map, fill: S.Fill) -> None:
    """A fastener in its hole, drawn as it would look (a symbol, not the maker's own part): a fluted wooden dowel, a
    threaded screw or bolt, a cam with its slot, a pin, a hinge cup, an insert."""
    polygon = m.polygon(fill.outline)
    box = polygon.boundingRect()
    if box.width() < 0.8 or box.height() < 0.8:
        return
    painter.save()
    path = QPainterPath()
    path.addPolygon(polygon)
    path.closeSubpath()
    if fill.along == "slant":
        _paint_slanted(painter, m, fill, polygon)
        return
    dark = fill.kind == "pin" or (fill.head and fill.kind != "cam")
    colour = WOOD if fill.kind == "dowel" else METAL_DARK if dark else METAL
    painter.fillPath(path, QBrush(colour))
    painter.setClipPath(path, Qt.ClipOperation.IntersectClip)     # inside a detail's circle too
    line = max(0.12 * m.k, 0.5)
    painter.setPen(QPen(INK, line))
    pitch = max(2.0 * m.model_px, 2.5)                  # a thread every 2 mm of the part
    centre = box.center()
    if not fill.along:                                  # across the hole: the end of the fastener
        radius = min(box.width(), box.height()) / 2
        if fill.kind == "dowel":
            for angle in range(0, 360, 45):
                a = math.radians(angle)
                inner = QPointF(centre.x() + 0.55 * radius * math.cos(a), centre.y() + 0.55 * radius * math.sin(a))
                painter.drawLine(inner, QPointF(centre.x() + radius * math.cos(a), centre.y() + radius * math.sin(a)))
        elif fill.kind == "cam":                         # the cam's eccentric and the screwdriver slot
            painter.drawEllipse(QPointF(centre.x() + radius * 0.15, centre.y()), radius * 0.55, radius * 0.55)
            painter.drawLine(QPointF(centre.x() - radius, centre.y()), QPointF(centre.x() + radius, centre.y()))
        elif fill.kind in ("screw", "bolt", "insert"):
            painter.drawEllipse(centre, radius * 0.62, radius * 0.62)             # the core inside the thread
            if fill.head:
                half = radius * 0.5                     # the head's cross (Pozidriv)
                painter.drawLine(QPointF(centre.x() - half, centre.y()), QPointF(centre.x() + half, centre.y()))
                painter.drawLine(QPointF(centre.x(), centre.y() - half), QPointF(centre.x(), centre.y() + half))
        elif fill.kind == "cup":
            painter.drawEllipse(centre, radius * 0.85, radius * 0.85)
    else:
        along_u = fill.along == "u"
        length = box.width() if along_u else box.height()
        width = box.height() if along_u else box.width()

        def at(t: float, c: float) -> QPointF:          # t along the axis from its start, c across from one side
            return QPointF(box.left() + t, box.top() + c) if along_u else QPointF(box.left() + c, box.top() + t)
        if fill.kind == "dowel":                        # its flutes
            for c in (width / 3, 2 * width / 3):
                painter.drawLine(at(0, c), at(length, c))
        elif fill.kind in ("screw", "bolt", "insert") and not fill.head:
            core = width * 0.2
            painter.drawLine(at(0, core), at(length, core))
            painter.drawLine(at(0, width - core), at(length, width - core))
            t = 0.0
            while t < length:                           # the thread: slanted ticks across
                painter.drawLine(at(t, 0), at(min(t + pitch * 0.5, length), width))
                t += pitch
        elif fill.kind == "cam":                        # the slot across the cam
            painter.fillRect(QRectF(at(0, width * 0.42), at(length * 0.35, width * 0.58)).normalized(),
                             QBrush(METAL_DARK))
        elif fill.kind == "cup":
            wall = max(width * 0.08, 1.0)
            painter.drawRect(QRectF(at(0, wall), at(length - wall, width - wall)).normalized())
    painter.restore()
    painter.setPen(QPen(INK, line * 1.4))
    painter.drawPath(path)


def _paint_slanted(painter: QPainter, m: _Map, fill: S.Fill, polygon: QPolygonF) -> None:
    """November 2026: a screw in an angled hole (a pocket screw): its head dark, its shank threaded across its own
    axis (outline[0]→[1])."""
    path = _closed(polygon)
    painter.save()
    painter.fillPath(path, QBrush(METAL_DARK if fill.head else METAL))
    line = max(0.12 * m.k, 0.5)
    if not fill.head:
        a, b, c = polygon[0], polygon[1], polygon[2]
        ax, ay = b.x() - a.x(), b.y() - a.y()
        length = math.hypot(ax, ay) or 1.0
        wx, wy = c.x() - b.x(), c.y() - b.y()           # across the shank
        painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
        painter.setPen(QPen(INK, line))
        pitch = max(2.0 * m.model_px, 2.5)
        t = 0.0
        while t < length:
            p = QPointF(a.x() + ax * t / length, a.y() + ay * t / length)
            q = QPointF(p.x() + wx + ax * pitch * 0.5 / length, p.y() + wy + ay * pitch * 0.5 / length)
            painter.drawLine(p, q)
            t += pitch
    painter.restore()
    painter.setPen(QPen(INK, line * 1.4))
    painter.drawPath(path)


def _paint_bracket(painter: QPainter, m: _Map, fill: S.Fill) -> None:
    """November 2026: an angle connector's body in the inside corner, cut: metal, outlined."""
    path = _closed(m.polygon(fill.outline))
    painter.fillPath(path, QBrush(METAL))
    painter.setPen(QPen(INK, max(0.17 * m.k, 0.7)))
    painter.drawPath(path)


def _paint_section(painter: QPainter, m: _Map, found: S.Section, own: dict, fasteners: bool = True) -> None:
    painter.setPen(_pen(THIN, THIN_MM, m.k))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for a, b, c, d in found.beyond:
        painter.drawPolygon(m.polygon(((a, b), (c, b), (c, d), (a, d))))
    for face in found.faces:
        path = _path(m, face.outline, face.voids)
        paint_hatch(painter, path, face.hatch, face.grain, face.thickness, m.k, m.model_px, own)
        if face.coating and face.thickness in ("u", "v"):
            us, vs = [p[0] for p in face.outline], [p[1] for p in face.outline]
            painter.save()
            painter.setPen(_pen(INK, 0.35 if face.coating == "laminate" else 0.5, m.k))
            inset = 0.25 / m.model_px if m.model_px else 0
            if face.thickness == "u":
                for u in (min(us) + inset, max(us) - inset):
                    painter.drawLine(m(u, min(vs)), m(u, max(vs)))
            else:
                for v in (min(vs) + inset, max(vs) - inset):
                    painter.drawLine(m(min(us), v), m(max(us), v))
            painter.restore()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(BAND))
        for band in face.bands:
            rect = m.polygon(band).boundingRect()
            if rect.width() < 1.0:
                rect = QRectF(rect.center().x() - 0.5, rect.top(), 1.0, rect.height())
            if rect.height() < 1.0:
                rect = QRectF(rect.left(), rect.center().y() - 0.5, rect.width(), 1.0)
            painter.drawRect(rect)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(_pen(INK, CUT_MM, m.k))
        painter.drawPath(path)
    if fasteners:              # after every board: a screw reaching on into the next board is not hatched over
        for face in found.faces:
            for fill in face.fills:
                _paint_fill(painter, m, fill)
        for fill in found.extras:
            _paint_bracket(painter, m, fill)


def _dimension(painter: QPainter, a: QPointF, b: QPointF, text: str, offset: QPointF, k: float) -> None:
    painter.setPen(_pen(DIMENSION, 0.18, k))
    a2, b2 = a + offset, b + offset
    painter.drawLine(a, a2)
    painter.drawLine(b, b2)
    painter.drawLine(a2, b2)
    for p in (a2, b2):
        painter.drawEllipse(p, 0.5 * k, 0.5 * k)
    mid = (a2 + b2) / 2
    metrics = painter.fontMetrics()
    width = metrics.horizontalAdvance(text) + 4
    box = QRectF(mid.x() - width / 2, mid.y() - metrics.height() / 2, width, metrics.height())
    painter.fillRect(box, QColor(255, 255, 255, 235))
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


def _detail_measures(painter: QPainter, m: _Map, found: S.Section, window: tuple) -> None:
    us, vs = S.detail_measures(found, window)
    u0, v0, u1, v1 = window
    _mm_font(painter, 2.2, m.k)
    for a, b in zip(us, us[1:]):
        _dimension(painter, m(a, v0), m(b, v0), number(round(b - a, 1)), QPointF(0, 5 * m.k), m.k)
    for a, b in zip(vs, vs[1:]):
        _dimension(painter, m(u1, a), m(u1, b), number(round(b - a, 1)), QPointF(5 * m.k, 0), m.k)


def paint_view(painter: QPainter, sheet: SH.Sheet, view: SH.View, found: SH.Picture, origin: QPointF, k: float,
               own: dict | None = None, title: bool = True) -> QRectF:
    """One view on the sheet; returns its device box."""
    m = _Map(view, found, origin, k)
    painter.save()
    if found.clip is not None:
        (cu, cv), r = found.clip
        centre, radius = m(cu, cv), r * m.model_px
        clip = QPainterPath()
        clip.addEllipse(centre, radius, radius)
        painter.save()
        painter.setClipPath(clip)
    if found.section is not None:
        _paint_section(painter, m, found.section, own or {}, view.fasteners)
    else:
        _paint_boxes(painter, m, found.boxes, found.shapes, found.hidden, view.hidden)
    if found.clip is not None:
        painter.restore()
        painter.setPen(_pen(INK, THIN_MM, k))
        painter.drawEllipse(centre, radius, radius)
        if found.section is not None and view.measures:
            (cu, cv), r = found.clip
            _detail_measures(painter, m, found.section, (cu - r * 0.72, cv - r * 0.72, cu + r * 0.72, cv + r * 0.72))
    u0, v0, u1, v1 = found.extent
    box = QRectF(m(u0, v1), m(u1, v0)).normalized()
    if title and view.title and view.label:
        _mm_font(painter, 3.5, k, True)
        painter.setPen(INK)
        words = f"{view.label}–{view.label}" if view.kind == "section" else view.label
        if abs(view.scale - _main_scale(sheet)) > 1e-9:
            words += f"  ({SH.scale_text(view.scale)})"
        painter.drawText(QRectF(box.left() - 40 * k, box.top() - 9 * k, box.width() + 80 * k, 7 * k),
                         Qt.AlignmentFlag.AlignCenter, words)
    painter.restore()
    return box


def _main_scale(sheet: SH.Sheet) -> float:
    base = [v.scale for v in sheet.views if v.kind in SH.BASE_KINDS]
    return base[0] if base else (sheet.views[0].scale if sheet.views else 0.1)


def _arrow(painter: QPainter, tip: QPointF, dx: float, dy: float, size: float) -> None:
    base = QPointF(tip.x() - dx * size, tip.y() - dy * size)
    side = QPointF(-dy * size * 0.4, dx * size * 0.4)
    painter.drawPolygon(QPolygonF([tip, base + side, base - side]))


ARROW_MM = (2.5, 0.9)           # November 2026: a measure's arrowhead, length and width (ISO 129, filled)
DIM_TEXT_MM = 2.5               # its figures' height


def _arrowhead(painter: QPainter, tip: QPointF, back: QPointF, k: float) -> None:
    """A filled arrowhead at ``tip``, its body towards ``back`` (a unit vector)."""
    length, half = ARROW_MM[0] * k, ARROW_MM[1] / 2 * k
    base = QPointF(tip.x() + back.x() * length, tip.y() + back.y() * length)
    normal = QPointF(-back.y() * half, back.x() * half)
    painter.drawPolygon(QPolygonF([tip, base + normal, base - normal]))


def _paint_dims(painter: QPainter, sheet: SH.Sheet, pictures: dict, origin: QPointF, k: float, chosen: set,
                drawn: Drawn) -> None:
    """November 2026: the measures (ISO 129): thin extension lines from a millimetre off the measured points to two
    beyond the measure's line, the line with a filled arrowhead at each end, the figures over it (a vertical
    measure's read from the right)."""
    for dim in sheet.dims:
        view, found = sheet.view(dim.view), pictures.get(dim.view)
        if view is None or not isinstance(found, SH.Picture):
            continue
        m = _Map(view, found, origin, k)
        colour = SELECT if dim.id in chosen else INK
        pen = _pen(colour, THIN_MM, k)
        painter.save()
        painter.setPen(pen)
        painter.setBrush(QBrush(colour))
        (la, lb) = dim.line()
        qa, qb = m(*la), m(*lb)
        for p, q in ((m(*dim.a), qa), (m(*dim.b), qb)):
            dx, dy = q.x() - p.x(), q.y() - p.y()
            length = math.hypot(dx, dy)
            if length > 0.5:
                ux, uy = dx / length, dy / length
                gap = min(1.0 * k, length)
                painter.drawLine(QPointF(p.x() + ux * gap, p.y() + uy * gap),
                                 QPointF(q.x() + ux * 2 * k, q.y() + uy * 2 * k))
        painter.drawLine(qa, qb)
        dx, dy = qb.x() - qa.x(), qb.y() - qa.y()
        length = math.hypot(dx, dy)
        if length > 0.5:
            ux, uy = dx / length, dy / length
            _arrowhead(painter, qa, QPointF(ux, uy), k)
            _arrowhead(painter, qb, QPointF(-ux, -uy), k)
            angle = math.degrees(math.atan2(dy, dx))
            if angle >= 90:
                angle -= 180
            elif angle < -90:
                angle += 180
            painter.translate((qa + qb) / 2)
            painter.rotate(angle)
            _mm_font(painter, DIM_TEXT_MM, k)
            painter.setPen(colour)
            height = DIM_TEXT_MM * 1.6 * k
            painter.drawText(QRectF(-60 * k, -height - 0.6 * k, 120 * k, height),
                             int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom),
                             SH.dim_text(dim.value()))
        painter.restore()
        drawn.dims[dim.id] = (qa, qb)


def _paint_marks(painter: QPainter, sheet: SH.Sheet, pictures: dict, origin: QPointF, k: float, selected: set,
                 drawn: Drawn) -> None:
    """The section lines and detail circles on their sources."""
    for view in sheet.views:
        source = sheet.view(view.source) if view.source else None
        if source is None or source.id not in pictures or not isinstance(pictures[source.id], SH.Picture):
            continue
        found = pictures[source.id]
        m = _Map(source, found, origin, k)
        chosen = view.id in selected
        if view.kind == "section":
            vertical, at = SH.line_of(view, source)
            u0, v0, u1, v1 = found.extent
            reach = 6.0 / source.scale
            a, b = (m(at, v0 - reach), m(at, v1 + reach)) if vertical else (m(u0 - reach, at), m(u1 + reach, at))
            painter.setPen(_pen(SELECT if chosen else CUT, 0.5 if chosen else 0.35, k, Qt.PenStyle.DashDotLine))
            painter.drawLine(a, b)
            drawn.lines[view.id] = (a, b)
            # Arrows at both ends the way it is looked at: +axis is right on u, up on v (the view's own axes; on the
            # left side view +Y is to the left).
            if vertical:
                dx, dy = float(view.look * SH.u_sign(source)), 0.0
            else:
                dx, dy = 0.0, -float(view.look)
            painter.setPen(_pen(CUT, 0.25, k))
            painter.setBrush(QBrush(CUT))
            _mm_font(painter, 3.5, k, True)
            for end in (a, b):
                stem = QPointF(end.x() + dx * 7 * k, end.y() + dy * 7 * k)
                painter.drawLine(end, stem)
                _arrow(painter, stem, dx, dy, 2.6 * k)
                painter.setPen(CUT)
                painter.drawText(QRectF(stem.x() + dx * 3 * k - 4 * k, stem.y() + dy * 3 * k - 4 * k, 8 * k, 8 * k),
                                 Qt.AlignmentFlag.AlignCenter, view.label)
                painter.setPen(_pen(CUT, 0.25, k))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        elif view.kind == "detail":
            centre, radius = m(*view.centre), view.radius * m.model_px
            painter.setPen(_pen(SELECT if chosen else DETAIL, 0.35, k, Qt.PenStyle.DashLine))
            painter.drawEllipse(centre, radius, radius)
            drawn.circles[view.id] = (centre, radius)
            _mm_font(painter, 3.5, k, True)
            painter.setPen(DETAIL)
            painter.drawText(QRectF(centre.x() - radius * 0.75 - 5 * k, centre.y() - radius * 0.75 - 5 * k,
                                    8 * k, 8 * k), Qt.AlignmentFlag.AlignCenter, view.label)


# --- the paper -----------------------------------------------------------------------------------------------------
def _title_block(painter: QPainter, sheet: SH.Sheet, origin: QPointF, k: float, info: dict) -> None:
    width, height = sheet.size
    left, top = width - SH.MARGIN - SH.TITLE_W, height - SH.MARGIN - SH.TITLE_H
    rows = [(tr("Sheet name"), sheet.name), (tr("Product name"), sheet.field("product") or info.get("project", "")),
            (tr("Product code"), sheet.field("code") or info.get("code", "")),
            (tr("Drawn by"), sheet.field("drawn")), (tr("Checked by"), sheet.field("checked"))]
    widths = (38.0, 30.0, 62.0, 50.0)
    x = [left]
    for w in widths:
        x.append(x[-1] + w)
    row_h = SH.TITLE_H / len(rows)

    def point(px: float, py: float) -> QPointF:
        return QPointF(origin.x() + px * k, origin.y() + py * k)

    def rect(a: float, b: float, c: float, d: float) -> QRectF:
        return QRectF(point(a, b), point(c, d))
    painter.setPen(_pen(INK, 0.35, k))
    painter.setBrush(QBrush(QColor("white")))
    painter.drawRect(rect(left, top, left + SH.TITLE_W, top + SH.TITLE_H))
    painter.setPen(_pen(INK, THIN_MM, k))
    for xi in x[1:-1]:
        painter.drawLine(point(xi, top), point(xi, top + SH.TITLE_H))
    for r in range(1, len(rows)):
        painter.drawLine(point(x[1], top + r * row_h), point(x[3], top + r * row_h))
    painter.drawLine(point(x[0], top + SH.TITLE_H * 0.45), point(x[1], top + SH.TITLE_H * 0.45))
    painter.drawLine(point(x[3], top + SH.TITLE_H * 0.45), point(x[4], top + SH.TITLE_H * 0.45))
    _mm_font(painter, 2.2, k)
    painter.setPen(INK)
    for r, (key, value) in enumerate(rows):
        painter.drawText(rect(x[1] + 1, top + r * row_h, x[2] - 1, top + (r + 1) * row_h),
                         Qt.AlignmentFlag.AlignCenter, key.upper())
        painter.drawText(rect(x[2] + 1, top + r * row_h, x[3] - 1, top + (r + 1) * row_h),
                         Qt.AlignmentFlag.AlignCenter, value)
    painter.drawText(rect(x[0], top, x[1], top + SH.TITLE_H * 0.2), Qt.AlignmentFlag.AlignCenter, tr("Scale").upper())
    _mm_font(painter, 3.2, k, True)
    painter.drawText(rect(x[0], top + SH.TITLE_H * 0.2, x[1], top + SH.TITLE_H * 0.45), Qt.AlignmentFlag.AlignCenter,
                     SH.scale_text(_main_scale(sheet)))
    _mm_font(painter, 2.2, k)
    painter.drawText(rect(x[3], top, x[4], top + SH.TITLE_H * 0.45), Qt.AlignmentFlag.AlignCenter,
                     (tr("Note").upper() + ("\n" + sheet.field("note") if sheet.field("note") else "")))
    painter.drawText(rect(x[3], top + SH.TITLE_H * 0.45, x[4], top + SH.TITLE_H * 0.72), Qt.AlignmentFlag.AlignCenter,
                     info.get("date") or datetime.now().strftime("%d.%m.%Y"))
    painter.drawText(rect(x[3], top + SH.TITLE_H * 0.72, x[4], top + SH.TITLE_H), Qt.AlignmentFlag.AlignCenter,
                     info.get("company", ""))
    logo = info.get("logo", "")
    if logo and Path(logo).is_file():
        image = QImage(logo)
        if not image.isNull():
            area = rect(x[0] + 1.5, top + SH.TITLE_H * 0.45 + 1.5, x[1] - 1.5, top + SH.TITLE_H - 1.5)
            size = image.size().scaled(area.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRectF(area.left() + (area.width() - size.width()) / 2,
                            area.top() + (area.height() - size.height()) / 2, size.width(), size.height())
            painter.drawImage(target, image)


def paint_sheet(painter: QPainter, sheet: SH.Sheet, pictures: dict, origin: QPointF, k: float,
                selected="", info: dict | None = None, own: dict | None = None,
                show_boxes: bool = False) -> Drawn:
    """The sheet with its paper's top left at ``origin``, ``k`` device units per paper mm. ``pictures``: view id →
    ``Picture`` or the reason it cannot be drawn. ``selected``: the chosen view's or measure's id, or several (a set,
    November 2026)."""
    info = info or {}
    chosen = {selected} if isinstance(selected, str) else set(selected)
    chosen.discard("")
    drawn = Drawn()
    width, height = sheet.size
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    paper = QRectF(origin.x(), origin.y(), width * k, height * k)
    painter.fillRect(paper, QColor("white"))
    painter.setPen(_pen(INK, 0.5, k))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(QRectF(origin.x() + SH.MARGIN * k, origin.y() + SH.MARGIN * k, (width - 2 * SH.MARGIN) * k,
                            (height - 2 * SH.MARGIN) * k))
    for view in sheet.views:
        found = pictures.get(view.id)
        if not isinstance(found, SH.Picture):
            drawn.problems[view.id] = str(found or "")
            continue
        box = paint_view(painter, sheet, view, found, origin, k, own)
        drawn.boxes[view.id] = box
        if show_boxes or view.id in chosen:
            painter.setPen(_pen(SELECT, 0.25 if view.id in chosen else 0.12, k, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(box.adjusted(-2 * k, -2 * k, 2 * k, 2 * k))
    _paint_marks(painter, sheet, pictures, origin, k, chosen, drawn)
    _paint_dims(painter, sheet, pictures, origin, k, chosen, drawn)
    _title_block(painter, sheet, origin, k, info)
    painter.restore()
    return drawn


def pictures_of(sheet: SH.Sheet, cabinets: dict, materials=(), models: dict | None = None) -> dict:
    """Every view's picture (or the reason it cannot be drawn)."""
    result = {}
    for view in sheet.views:
        try:
            result[view.id] = SH.picture(sheet, view, cabinets, materials, models)
        except (TypeError, ValueError) as exc:
            result[view.id] = str(exc)
    return result


# --- the PDF -------------------------------------------------------------------------------------------------------
PAGE_IDS = {"A4": QPageSize.PageSizeId.A4, "A3": QPageSize.PageSizeId.A3, "A2": QPageSize.PageSizeId.A2,
            "A1": QPageSize.PageSizeId.A1, "A0": QPageSize.PageSizeId.A0}


def write_sheets_pdf(sheets: list[SH.Sheet], target: Path, cabinets: dict, materials=(), models: dict | None = None,
                     info: dict | None = None, own: dict | None = None) -> str:
    """One page per sheet at its paper size, true scale."""
    from mobilya.ui.drawing_pdf import DPI, PX_PER_MM
    from mobilya.ui.pdf_files import publish, temporary_pdf
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    sheets = [s for s in sheets if s.views]
    if not sheets:
        raise FurnitureError(tr("No sheet has a view yet: place a front, side or top view on a sheet first."))
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setCreator("FreeCAD Freeniture")
        writer.setTitle(tr("Drawing sheets — {project}", project=(info or {}).get("project", "")))
        painter = None
        try:
            for index, sheet in enumerate(sheets):
                orientation = QPageLayout.Orientation.Landscape if sheet.orientation == "landscape" else \
                    QPageLayout.Orientation.Portrait
                layout = QPageLayout(QPageSize(PAGE_IDS[sheet.paper]), orientation, QMarginsF(0, 0, 0, 0),
                                     QPageLayout.Unit.Millimeter)
                if index == 0:
                    writer.setPageLayout(layout)
                    painter = QPainter(writer)
                else:
                    writer.setPageLayout(layout)
                    writer.newPage()
                paint_sheet(painter, sheet, pictures_of(sheet, cabinets, materials, models), QPointF(0, 0),
                            PX_PER_MM, info=info, own=own)
        finally:
            if painter is not None:
                painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)


__all__ = ["Drawn", "paint_sheet", "paint_view", "pictures_of", "write_sheets_pdf"]
