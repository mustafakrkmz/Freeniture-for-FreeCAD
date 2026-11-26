"""Workshop drawings of a solid-wood piece, painted from the domain (no CAD kernel involved).

Front, side and top views are projections of the parts' primitives; nearer parts are painted
over farther ones. The joint detail shows a rail end with its tenon (or dowels) and a section
through the leg with both mortises and the walls around them. Used by the live drawing, the
drawing PDF (at a true scale) and the production report.
"""
from dataclasses import replace
import math

from mobilya import i18n
from mobilya.ui.qt import QPointF, QPolygonF, QRectF, Qt
from mobilya.ui.qt import QBrush, QColor, QFont, QPainter, QPen, font_points

from mobilya.domain.solid.geometry import Box, Loft, Prism, Revolve
from mobilya.domain.solid.hull import Poly
from mobilya.domain.solid.joints import MORTISE_EXTRA, Joint
from mobilya.domain.solid.model import SolidFurniture, SolidPart
from mobilya.i18n import tr

GROUP_FILL = {"leg": QColor("#c99a66"), "apron": QColor("#d8ad7a"), "stretcher": QColor("#d8ad7a"),
              "rail": QColor("#d8ad7a"), "top": QColor("#e3bd8c"), "seat": QColor("#e3bd8c"),
              "shelf": QColor("#e6c49a"), "back": QColor("#d8ad7a")}
OUTLINE = QColor("#3b3f45")
DIMENSION = QColor("#205d90")
TEXT = QColor("#263445")
MUTED = QColor("#697b8f")
CUT = QColor("#ffffff")
# Space around a view for its title and dimension lines (left, top, right, bottom), device px.
INSETS = (34, 36, 34, 34)
VIEWS = ("front", "side", "top")
AXES = {"front": (0, 2), "side": (1, 2), "top": (0, 1)}
DEPTH_AXIS = {"front": 1, "side": 0, "top": 2}
DEPTH_SIGN = {"front": -1, "side": 1, "top": 1}   # painted far to near
DETAIL_RAIL = 50.0     # length of rail shown beside the leg in the joint detail, mm
DETAIL_GAP = 12.0      # between the rail end and the leg section, mm
DETAIL_MARGIN = 14.0   # around the leg section, mm


class Frame:
    """Maps model millimetres (u right, v up) into a device rectangle, keeping aspect."""

    def __init__(self, rect: QRectF, u_range: tuple[float, float], v_range: tuple[float, float],
                 px_per_mm: float | None = None):
        span_u, span_v = max(u_range[1] - u_range[0], 1), max(v_range[1] - v_range[0], 1)
        self.scale = px_per_mm or min(rect.width() / span_u, rect.height() / span_v)
        self.u0, self.v0 = u_range[0], v_range[0]
        self.left = rect.left() + (rect.width() - span_u * self.scale) / 2
        self.bottom = rect.bottom() - (rect.height() - span_v * self.scale) / 2

    def point(self, u: float, v: float) -> QPointF:
        return QPointF(self.left + (u - self.u0) * self.scale, self.bottom - (v - self.v0) * self.scale)

    def polygon(self, points) -> QPolygonF:
        return QPolygonF([self.point(u, v) for u, v in points])


def _font(painter: QPainter, size: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, size))
    font.setBold(bold)
    painter.setFont(font)


def _dimension(painter: QPainter, a: QPointF, b: QPointF, text: str, offset: QPointF) -> None:
    painter.setPen(QPen(DIMENSION, 1))
    a2, b2 = a + offset, b + offset
    painter.drawLine(a, a2)
    painter.drawLine(b, b2)
    painter.drawLine(a2, b2)
    for p in (a2, b2):
        painter.drawEllipse(p, 1.8, 1.8)
    mid = (a2 + b2) / 2
    metrics = painter.fontMetrics()
    width = metrics.horizontalAdvance(text) + 6
    box = QRectF(mid.x() - width / 2, mid.y() - metrics.height() / 2, width, metrics.height())
    painter.fillRect(box, QColor(255, 255, 255, 230))
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


def _mm(value: float) -> str:
    return i18n.number(round(value, 1))


def _inset(rect: QRectF, insets=INSETS) -> QRectF:
    return rect.adjusted(insets[0], insets[1], -insets[2], -insets[3])


def _circle(cu: float, cv: float, r: float, steps: int = 36) -> list[tuple[float, float]]:
    return [(cu + r * math.cos(2 * math.pi * i / steps), cv + r * math.sin(2 * math.pi * i / steps))
            for i in range(steps)]


def projection(primitive, view: str) -> list[tuple[float, float]]:
    """Outline of a primitive in a view, in model mm (u, v)."""
    u_axis, v_axis = AXES[view]
    if isinstance(primitive, Box):
        if view == "side":
            return primitive.section()
        (x0, y0, z0), (x1, y1, z1) = primitive.bounds()
        low, high = (x0, y0, z0), (x1, y1, z1)
        return [(low[u_axis], low[v_axis]), (high[u_axis], low[v_axis]), (high[u_axis], high[v_axis]),
                (low[u_axis], high[v_axis])]
    if isinstance(primitive, Prism) and view == "side":
        return list(primitive.outline)
    if isinstance(primitive, Loft) and view != "top":
        return primitive.outline(0 if view == "side" else 1)
    if isinstance(primitive, Revolve):
        if view == "top":
            return _circle(primitive.cx, primitive.cy, primitive.radius)
        centre = primitive.cx if view == "front" else primitive.cy
        right = [(centre + r, z) for r, z in primitive.profile]
        left = [(centre - r, z) for r, z in reversed(primitive.profile)]
        return right + left
    if isinstance(primitive, Poly):
        return _hull2d([(p[u_axis], p[v_axis]) for p in primitive.points])
    low, high = primitive.bounds()
    return [(low[u_axis], low[v_axis]), (high[u_axis], low[v_axis]), (high[u_axis], high[v_axis]),
            (low[u_axis], high[v_axis])]


def _hull2d(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Convex hull (monotone chain): the outline of a convex solid seen along an axis."""
    points = sorted(set((round(u, 6), round(v, 6)) for u, v in points))
    if len(points) <= 2:
        return points

    def turn(o, a, b) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in points:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(points):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def extent(spec: SolidFurniture, view: str) -> tuple[tuple[float, float], tuple[float, float]]:
    us, vs = [], []
    for part in spec.parts():
        for primitive in _visible(part):
            for u, v in projection(primitive, view):
                us.append(u)
                vs.append(v)
    return (min(us), max(us)), (min(vs), max(vs))


def _visible(part: SolidPart) -> list:
    return [p for p in part.body if p not in part.tenons]


def _depth(part: SolidPart, view: str) -> float:
    low, high = part.bounds()
    axis = DEPTH_AXIS[view]
    return DEPTH_SIGN[view] * (low[axis] + high[axis]) / 2


def view_size(spec: SolidFurniture, view: str, px_per_mm: float) -> tuple[float, float]:
    (u0, u1), (v0, v1) = extent(spec, view)
    return (u1 - u0) * px_per_mm + INSETS[0] + INSETS[2], (v1 - v0) * px_per_mm + INSETS[1] + INSETS[3]


def paint_view(painter: QPainter, rect: QRectF, spec: SolidFurniture, view: str, title: str = "",
               px_per_mm: float | None = None, dimensions: bool = True) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    inner = _inset(rect)
    u_range, v_range = extent(spec, view)
    frame = Frame(inner, u_range, v_range, px_per_mm)
    for part in sorted(spec.parts(), key=lambda p: _depth(p, view)):
        fill = GROUP_FILL.get(part.group, GROUP_FILL["apron"])
        painter.setPen(QPen(OUTLINE, 0.8))
        painter.setBrush(QBrush(fill))
        for primitive in _visible(part):
            painter.drawPolygon(frame.polygon(projection(primitive, view)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    _font(painter, 7.5)
    if dimensions:
        _view_dimensions(painter, frame, spec, view, u_range, v_range)
    if title:
        _font(painter, 8, True)
        painter.setPen(TEXT)
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 16), Qt.AlignmentFlag.AlignHCenter, title)
    painter.restore()


def _view_dimensions(painter: QPainter, frame: Frame, spec: SolidFurniture, view: str,
                     u_range: tuple[float, float], v_range: tuple[float, float]) -> None:
    (u0, u1), (v0, v1) = u_range, v_range
    _dimension(painter, frame.point(u0, v1), frame.point(u1, v1), _mm(u1 - u0), QPointF(0, -12))
    _dimension(painter, frame.point(u0, v0), frame.point(u0, v1), _mm(v1 - v0), QPointF(-18, 0))
    if view in ("front", "side") and not spec.is_chair:
        # Leg spacing at the floor and the apron height: what the workshop marks out first.
        x0, y0, x1, y1 = spec.leg_box
        if getattr(spec, "splayed", False):     # D+: the feet stand wider than the tops of the legs
            dx, dy = spec.lean(0.0)
            x0, y0, x1, y1 = x0 - dx, y0 - dy, x1 + dx, y1 + dy
        low, high = (x0, x1) if view == "front" else (y0, y1)
        _dimension(painter, frame.point(low, 0), frame.point(high, 0), _mm(high - low), QPointF(0, 16))
        _dimension(painter, frame.point(u1, spec.apron_bottom), frame.point(u1, spec.leg_top),
                   _mm(spec.apron_height), QPointF(16, 0))
    elif view == "side" and spec.is_chair:
        _dimension(painter, frame.point(u1, 0), frame.point(u1, spec.seat_height), _mm(spec.seat_height),
                   QPointF(16, 0))


def paint_piece(painter: QPainter, rect: QRectF, spec: SolidFurniture) -> None:
    """The live drawing: front and side views above, top view and joint detail below."""
    half_w, half_h = rect.width() / 2, rect.height() / 2
    cells = [QRectF(rect.left(), rect.top(), half_w, half_h), QRectF(rect.left() + half_w, rect.top(), half_w, half_h),
             QRectF(rect.left(), rect.top() + half_h, half_w, half_h),
             QRectF(rect.left() + half_w, rect.top() + half_h, half_w, half_h)]
    scale = min(_fit_scale(spec, view, cell) for view, cell in zip(VIEWS, cells))
    for view, cell in zip(VIEWS, cells):
        paint_view(painter, cell, spec, view, view_title(view), scale)
    paint_joint_detail(painter, cells[3], spec)


def _fit_scale(spec: SolidFurniture, view: str, rect: QRectF) -> float:
    (u0, u1), (v0, v1) = extent(spec, view)
    inner = _inset(rect)
    return max(1e-3, min(inner.width() / max(u1 - u0, 1), inner.height() / max(v1 - v0, 1)))


def view_title(view: str) -> str:
    return {"front": tr("Front view"), "side": tr("Side view"), "top": tr("Top view")}[view]


# ---------------------------------------------------------------------- joint detail
def detail_joint(spec: SolidFurniture) -> Joint | None:
    """The joint shown in the detail: a through, wedged or keyed stretcher tenon when the piece has one (D+), else the
    front apron (or seat rail) into the front left leg."""
    joints = spec.joints()
    for joint in joints:
        if joint.style in ("tusk", "wedged", "through") and joint.end is not None and joint.end.height == 2:
            return joint
    for rail in ("apron_front", "seat_rail_front"):
        for joint in joints:
            if joint.rail == rail and joint.host == "leg_fl":
                return joint
    return joints[0] if joints else None


def detail_size_mm(spec: SolidFurniture) -> tuple[float, float]:
    """Model extent of the detail (two drawings side by side), for choosing its scale."""
    joint = detail_joint(spec)
    if joint is None or joint.end is None:
        return 100.0, 100.0
    h0, h1 = joint.end.height_range
    a = _host_size(spec, joint)
    extra = joint.detail("projection")
    height = max(h1 - h0 + 2 * joint.detail("key_length") / 4, a) if joint.style == "tusk" else max(h1 - h0, a)
    return (a + DETAIL_RAIL + extra) + DETAIL_GAP + (a + 2 * DETAIL_MARGIN), height + 40


def _host_size(spec: SolidFurniture, joint: Joint) -> float:
    """The host's depth along the rail (the leg size, a trestle post's thickness)."""
    if joint.end is None or (getattr(spec, "splayed", False) and joint.host.startswith("leg")):
        return spec.leg_size            # a splayed leg is as deep as it is thick at every height
    low, high = spec.assembly().part(joint.host).bounds()
    return round(high[joint.end.axis] - low[joint.end.axis], 3)


def paint_joint_detail(painter: QPainter, rect: QRectF, spec: SolidFurniture, px_per_mm: float | None = None,
                       title: str = "") -> None:
    joint = detail_joint(spec)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    _font(painter, 8, True)
    painter.setPen(TEXT)
    caption = title or tr("Joint detail")
    painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 16), Qt.AlignmentFlag.AlignHCenter, caption)
    if joint is None or joint.end is None:
        painter.restore()
        return
    _font(painter, 7)
    painter.setPen(MUTED)
    text = joint.describe()
    if painter.fontMetrics().horizontalAdvance(text) <= rect.width():
        painter.drawText(QRectF(rect.left(), rect.top() + 16, rect.width(), 14), Qt.AlignmentFlag.AlignHCenter, text)
    else:                               # D+: a keyed or wedged tenon says more; two lines
        painter.drawText(QRectF(rect.left(), rect.top() + 16, rect.width(), 28),
                         Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap, text)
    inner = _inset(rect, (12, 34, 12, 30))
    width_mm, height_mm = detail_size_mm(spec)
    scale = px_per_mm or min(inner.width() / width_mm, inner.height() / height_mm)
    used = width_mm * scale
    left = inner.left() + max(0.0, (inner.width() - used) / 2)
    host = _host_size(spec, joint)
    left_w = (host + DETAIL_RAIL + joint.detail("projection")) * scale
    _paint_rail_end(painter, QRectF(left, inner.top(), left_w, inner.height()), spec, joint, scale)
    _paint_leg_section(painter, QRectF(left + left_w + DETAIL_GAP * scale, inner.top(),
                                       (host + 2 * DETAIL_MARGIN) * scale, inner.height()), spec, joint, scale)
    painter.restore()


def _paint_rail_end(painter: QPainter, rect: QRectF, spec: SolidFurniture, joint: Joint, scale: float) -> None:
    """Elevation of the rail end: the leg on the left, the rail with its tenon (dashed inside the leg)."""
    end = joint.end
    h0, h1 = end.height_range
    a = _host_size(spec, joint)
    rail_len = DETAIL_RAIL
    if joint.style in ("through", "wedged", "tusk"):
        _paint_through_end(painter, rect, joint, a, scale)
        return
    frame = Frame(rect, (-a, rail_len), (h0 - 20, h1 + 20), scale)
    painter.setPen(QPen(OUTLINE, 1))
    painter.setBrush(QBrush(GROUP_FILL["leg"]))
    top = h1 if end.flush_top else h1 + 20
    # D+: a splayed leg leans out; the rail's shoulder is cut to its slope.
    slope = 0.0
    if getattr(spec, "splayed", False) and end.height == 2:
        slope = math.tan(math.radians(spec.splay_x if end.axis == 0 else spec.splay_y))
    lean = lambda v: -(h1 - v) * slope  # noqa: E731
    painter.drawPolygon(frame.polygon([(-a + lean(h0 - 20), h0 - 20), (lean(h0 - 20), h0 - 20), (lean(top), top),
                                       (-a + lean(top), top)]))
    painter.setBrush(QBrush(GROUP_FILL["apron"]))
    painter.drawPolygon(frame.polygon([(lean(h0), h0), (rail_len, h0), (rail_len, h1), (lean(h1), h1)]))
    dashed = QPen(OUTLINE, 1, Qt.PenStyle.DashLine)
    painter.setPen(dashed)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    _font(painter, 7)
    if joint.kind == "dowel":
        for v in _dowel_heights(joint):
            r = joint.thickness / 2
            painter.drawRect(QRectF(frame.point(-joint.length, v + r), frame.point(joint.rail_depth, v - r)))
        _dimension(painter, frame.point(-joint.length, h0 - 20), frame.point(0, h0 - 20), i18n.number(joint.length),
                   QPointF(0, 14))
        return
    shoulders = joint.shoulders
    main_low = h0 + shoulders[1]
    main_high = main_low + joint.width
    painter.drawPolygon(frame.polygon([(-joint.length, main_low), (0, main_low), (0, main_high),
                                       (-joint.length, main_high)]))
    if joint.haunch[0]:
        painter.drawPolygon(frame.polygon([(-joint.haunch[1], main_high), (0, main_high), (0, h1),
                                           (-joint.haunch[1], h1)]))
    mortise = joint.length + MORTISE_EXTRA
    painter.setPen(QPen(MUTED, 0.8, Qt.PenStyle.DotLine))
    painter.drawLine(frame.point(-mortise, main_low), frame.point(-mortise, main_high))
    _dimension(painter, frame.point(-joint.length, h0 - 20), frame.point(0, h0 - 20), i18n.number(joint.length),
               QPointF(0, 14))
    _dimension(painter, frame.point(rail_len, main_low), frame.point(rail_len, main_high), i18n.number(joint.width),
               QPointF(16, 0))
    if shoulders[1]:
        _dimension(painter, frame.point(rail_len, h0), frame.point(rail_len, main_low), i18n.number(shoulders[1]),
                   QPointF(34, 0))
    if joint.haunch[0]:
        _dimension(painter, frame.point(rail_len, main_high), frame.point(rail_len, h1), i18n.number(joint.haunch[0]),
                   QPointF(34, 0))


def _paint_through_end(painter: QPainter, rect: QRectF, joint: Joint, a: float, scale: float) -> None:
    """D+: a tenon through the leg (u = 0 at the shoulder, the leg from 0 to −a): flush, wedged with its kerfs, wedges
    and flared mortise, or standing out with its key."""
    end = joint.end
    h0, h1 = end.height_range
    m0, m1 = joint.span
    out = joint.detail("projection")
    reveal = joint.detail("key_length") and (joint.detail("key_length") - (m1 - m0)) / 2
    frame = Frame(rect, (-a - out, DETAIL_RAIL), (min(h0, m0 - reveal) - 12, max(h1, m1 + reveal) + 12), scale)
    painter.setPen(QPen(OUTLINE, 1))
    painter.setBrush(QBrush(GROUP_FILL["leg"]))
    painter.drawPolygon(frame.polygon([(-a, h0 - 20), (0, h0 - 20), (0, h1 + 20), (-a, h1 + 20)]))
    painter.setBrush(QBrush(GROUP_FILL["apron"]))
    painter.drawPolygon(frame.polygon([(0, h0), (DETAIL_RAIL, h0), (DETAIL_RAIL, h1), (0, h1)]))
    _font(painter, 7)
    flare = joint.detail("flare")
    depth = joint.detail("kerf_depth")
    start = -(a - depth) if flare else -a
    tenon = [(0, m0), (start, m0), (-a, m0 - flare), (-a, m1 + flare), (start, m1), (0, m1)]
    if out:
        tenon = [(0, m0), (-a - out, m0), (-a - out, m1), (0, m1)]
        painter.setBrush(QBrush(GROUP_FILL["apron"]))
        painter.drawPolygon(frame.polygon([(-a, m0), (-a - out, m0), (-a - out, m1), (-a, m1)]))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(OUTLINE, 1, Qt.PenStyle.DashLine))
    painter.drawPolygon(frame.polygon(tenon))
    if flare:
        inset, kerf = joint.detail("kerf_inset"), joint.detail("kerf")
        painter.setPen(QPen(OUTLINE, 0.8))
        painter.setBrush(QBrush(GROUP_FILL["shelf"].darker(125)))
        for base, sign in ((m0 + inset, -1), (m1 - inset, 1)):
            if sign < 0:
                wedge = [(start, base), (start, base + kerf), (-a, base + kerf), (-a, base - flare)]
            else:
                wedge = [(start, base - kerf), (start, base), (-a, base + flare), (-a, base - kerf)]
            painter.drawPolygon(frame.polygon(wedge))
        painter.setPen(QPen(DIMENSION, 1))
        _dimension(painter, frame.point(start, h1 + 20), frame.point(-a, h1 + 20), i18n.number(depth), QPointF(0, -10))
        painter.setPen(MUTED)
        painter.drawText(QRectF(rect.left() - 20, frame.point(-a, h0 - 20).y() + 28, rect.width() + 40, 14),
                         Qt.AlignmentFlag.AlignHCenter,
                         tr("wedges {angle}°, flare {flare} mm", angle=f"{joint.detail('wedge_angle'):g}",
                            flare=f"{flare:g}"))
    if out:
        key_width = joint.detail("key_width")
        low, high = m0 - reveal, m1 + reveal
        taper = math.tan(math.radians(joint.detail("key_angle")))

        def edge(h: float) -> float:
            return -a - (key_width - (high - h) * taper)
        painter.setPen(QPen(OUTLINE, 1))
        painter.setBrush(QBrush(GROUP_FILL["shelf"].darker(125)))
        painter.drawPolygon(frame.polygon([(-a, low), (edge(low), low), (edge(high), high), (-a, high)]))
        painter.setPen(QPen(DIMENSION, 1))
        _dimension(painter, frame.point(-a, m0 - reveal), frame.point(-a - out, m0 - reveal), i18n.number(out),
                   QPointF(0, 12))
        painter.setPen(MUTED)
        painter.drawText(QRectF(rect.left() - 20, frame.point(0, h1 + 20).y() - 16, rect.width() + 40, 14),
                         Qt.AlignmentFlag.AlignHCenter,
                         tr("key {angle}°, drawn {draw} mm into the leg", angle=f"{joint.detail('key_angle'):g}",
                            draw=f"{joint.detail('draw'):g}"))
    painter.setPen(QPen(DIMENSION, 1))
    _dimension(painter, frame.point(DETAIL_RAIL, m0), frame.point(DETAIL_RAIL, m1), i18n.number(m1 - m0),
               QPointF(16, 0))
    _dimension(painter, frame.point(-a, h0 - 20), frame.point(0, h0 - 20), i18n.number(a), QPointF(0, 14))


def _dowel_heights(joint: Joint) -> list[float]:
    from mobilya.domain.solid.joints import dowel_positions
    h0, h1 = joint.end.height_range
    return dowel_positions(h0, h1, joint.thickness)


def _paint_leg_section(painter: QPainter, rect: QRectF, spec: SolidFurniture, joint: Joint, scale: float) -> None:
    """Plan section through the leg at the rail: the mortises from both rails and the walls around them."""
    host = joint.host
    part = spec.assembly().part(host)
    low, high = part.bounds()
    a, b = round(high[0] - low[0], 3), round(high[1] - low[1], 3)     # a square leg, a trestle post a × b
    if getattr(spec, "splayed", False) and host.startswith("leg"):     # D+: the section where the rail joins
        from mobilya.domain.solid.model import host_extent
        end = joint.end
        x_range = host_extent(spec, replace(end, across=0))
        y_range = host_extent(spec, replace(end, across=1))
        low = (x_range[0], y_range[0], low[2])
        a = b = spec.leg_size
    frame = Frame(rect, (-DETAIL_MARGIN, a + DETAIL_MARGIN), (-DETAIL_MARGIN, b + DETAIL_MARGIN), scale)
    painter.setPen(QPen(OUTLINE, 1))
    painter.setBrush(QBrush(GROUP_FILL["leg"]))
    painter.drawPolygon(frame.polygon([(0, 0), (a, 0), (a, b), (0, b)]))
    painter.setBrush(QBrush(CUT))
    for other in spec.joints():
        if other.host != host or other.end is None or other.end.height != 2:
            continue
        if getattr(spec, "splayed", False) and (other.end.height_range[1] <= joint.end.height_range[0] or
                                                other.end.height_range[0] >= joint.end.height_range[1]):
            continue                    # D+: a splayed leg stands elsewhere at another height
        end = other.end
        depth = other.length + (0 if other.kind == "dowel" or other.style in ("through", "wedged", "tusk")
                                else MORTISE_EXTRA)
        across = (other.across[0] - low[end.across], other.across[1] - low[end.across])
        start = end.shoulder - low[end.axis]
        reach = (start - depth, start) if end.sign < 0 else (start, start + depth)
        ranges = {end.axis: reach, end.across: across}
        u, v = ranges.get(0, (0, 0)), ranges.get(1, (0, 0))
        painter.drawPolygon(frame.polygon([(u[0], v[0]), (u[1], v[0]), (u[1], v[1]), (u[0], v[1])]))
    # D+: mitred tenons drawn in their shared mortise, the mitre between their tips.
    mitred = [j for j in spec.joints() if j.host == host and j.style == "mitred"]
    if mitred:
        painter.setPen(QPen(OUTLINE, 1))
        painter.setBrush(QBrush(GROUP_FILL["apron"]))
        for other in mitred:
            points = [(p[0] - low[0], p[1] - low[1]) for p in other.tenons[0].points[:len(other.tenons[0].points) // 2]]
            painter.drawPolygon(frame.polygon(points))
        painter.setBrush(QBrush(CUT))
    _font(painter, 7)
    walls = joint.walls
    _dimension(painter, frame.point(0, 0), frame.point(a, 0), i18n.number(a), QPointF(0, 14))
    if all(math.isfinite(w) for w in walls):
        painter.setPen(MUTED)
        below = frame.point(0, 0).y() + 22
        painter.drawText(QRectF(rect.left() - 40, below, rect.width() + 80, 14), Qt.AlignmentFlag.AlignHCenter,
                         tr("walls {outer} / {inner} mm", outer=f"{walls[0]:g}", inner=f"{walls[1]:g}"))
