"""2D workshop drawings painted from the domain model (no CAD kernel involved).

Used by the live drawing tab, the sheet-plan tab and the PDF report.
"""
import math
from typing import Any

from mobilya.domain.material_names import shown as material_label
from mobilya import i18n
from mobilya import units
from mobilya.ui.qt import QPointF, QRectF, Qt
from mobilya.ui.qt import QBrush, QColor, QFont, QPainter, QPen, QPolygonF, font_points

from mobilya.domain.cabinet import TOP_RAIL_ROLES, Cabinet, CabinetPart
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.fittings import Fitting, fittings
from mobilya.domain.layout import worktop_outline
from mobilya.i18n import tr
from mobilya.services.nesting import SheetLayout

GROUP_FILL = {
    "carcass": QColor("#d8a56a"), "shelf": QColor("#e6bb84"), "back": QColor("#efe8da"),
    "plinth": QColor("#5b5f66"), "front": QColor("#f3f1ec"), "drawer": QColor("#cdb994"),
    "filler": QColor("#ece8df"), "end_panel": QColor("#f3f1ec"), "bound": QColor("#e6bb84"),
    "metal": QColor("#b3b7bd"),             # November 2026: a bought metal drawer side
}


def _fill_of(part: CabinetPart) -> QColor:
    return GROUP_FILL.get("metal" if getattr(part, "bought", "") else part.group, QColor("#dddddd"))
WORKTOP_FILL = QColor("#8c847a")
OUTLINE = QColor("#3b3f45")
DIMENSION = QColor("#205d90")
TEXT = QColor("#263445")
MUTED = QColor("#697b8f")
OFFCUT = QColor("#3e8e5a")              # October 2026: a rest kept for the stock
# Space around each view for its title and dimension lines (left, top, right, bottom), device px.
ELEVATION_INSETS = (36, 22, 36, 32)
SECTION_INSETS = (26, 22, 34, 32)
PLAN_INSETS = (26, 40, 34, 32)      # E+: room above the plan for its title and the width dimension
PIECE_COLORS = [QColor(c) for c in ("#cfe0f1", "#d9ecd2", "#f6e1c4", "#e7d7ef", "#f4d3d3", "#d5ecec")]


class _Frame:
    """Maps model millimetres (u right, v up) into a device rectangle, keeping aspect."""

    def __init__(self, rect: QRectF, u_range: tuple[float, float], v_range: tuple[float, float],
                 px_per_mm: float | None = None):
        span_u, span_v = max(u_range[1] - u_range[0], 1), max(v_range[1] - v_range[0], 1)
        # A fixed scale (true-scale PDF drawings) or fit-to-rectangle (screen).
        self.scale = px_per_mm or min(rect.width() / span_u, rect.height() / span_v)
        self.u0, self.v0 = u_range[0], v_range[0]
        self.left = rect.left() + (rect.width() - span_u * self.scale) / 2
        self.bottom = rect.bottom() - (rect.height() - span_v * self.scale) / 2

    def point(self, u: float, v: float) -> QPointF:
        return QPointF(self.left + (u - self.u0) * self.scale, self.bottom - (v - self.v0) * self.scale)

    def rect(self, u: float, v: float, du: float, dv: float) -> QRectF:
        return QRectF(self.point(u, v + dv), self.point(u + du, v))


def _font(painter: QPainter, size: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, size))
    font.setBold(bold)
    painter.setFont(font)


def _dimension(painter: QPainter, a: QPointF, b: QPointF, text: str, offset: QPointF) -> None:
    pen = QPen(DIMENSION, 1)
    painter.setPen(pen)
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


def _part_rect(frame: _Frame, part: CabinetPart, u_axis: int, v_axis: int, mirror_u: float | None = None) -> QRectF:
    u, du = part.position[u_axis], part.size[u_axis]
    if mirror_u is not None:
        u = mirror_u - u - du
    return frame.rect(u, part.position[v_axis], du, part.size[v_axis])


def _part_path(frame: _Frame, part: CabinetPart, u_axis: int, v_axis: int) -> "QPainterPath":
    """November 2026: a part as a view sees it: its own shape or a bent board's cross-section face on, as far as its
    arcs reach otherwise (``sections.part_outline``)."""
    from mobilya.services.sections import part_outline
    from mobilya.ui.qt import QPainterPath, QPolygonF
    path = QPainterPath()
    path.addPolygon(QPolygonF([frame.point(a, b) for a, b in part_outline(part, u_axis, v_axis)]))
    path.closeSubpath()
    return path


def _near(part: CabinetPart, axis: int) -> float:
    """December 2026: where a part starts along an axis, a bent board's arcs with it (it stands as far forward as its
    arc, so the shelves behind the arc are painted before it; level with them it goes last)."""
    if part.bends or part.arc is not None:
        from mobilya.services.sections import part_extent
        return part_extent(part)[0][axis]
    return part.position[axis]


def _tangents(painter: QPainter, frame: "_Frame", part: CabinetPart, u_axis: int, v_axis: int, viewer: int) -> None:
    """December 2026: a bent board's smooth edges (where its arc runs into the straight part or the run) a view sees,
    as thin lines (``sections.bend_tangents``; ``viewer``: -1/+1 where the viewer stands along the third axis)."""
    from mobilya.services.sections import bend_tangents
    lines = bend_tangents(part, 3 - u_axis - v_axis, viewer)
    if not lines:
        return
    painter.save()
    painter.setPen(QPen(OUTLINE, 0.5))
    for a, b in lines:
        painter.drawLine(frame.point(a[u_axis], a[v_axis]), frame.point(b[u_axis], b[v_axis]))
    painter.restore()


def shows_plan(cabinet: Cabinet) -> bool:
    """December 2026: the third view is a plan (the top taken off), not the side section: a corner unit, and a cabinet
    with a board bent round a vertical edge (its arc and kerfs are only seen from above)."""
    if cabinet.is_corner:
        return True
    from mobilya.domain.bends import bend_axes
    return any(3 - sum(bend_axes(p)) == 2 for p in cabinet.parts() if p.bends)


def _plain(part: CabinetPart) -> bool:
    return not part.shape and not part.bends and part.arc is None


def _inset(rect: QRectF, insets: tuple[int, int, int, int]) -> QRectF:
    left, top, right, bottom = insets
    return rect.adjusted(left, top, -right, -bottom)


def drawing_extent(cabinet: Cabinet) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """What a drawing has to show: every part, the legs/feet and the cabinet's own worktop."""
    low, high = (list(v) for v in cabinet.extent())
    low[2] = min(low[2], 0.0)
    for x0, x1, y0, y1, _ in worktop_outline(cabinet):
        low[0], high[0] = min(low[0], x0), max(high[0], x1)
        low[1], high[1] = min(low[1], y0), max(high[1], y1)
        high[2] = max(high[2], cabinet.height + cabinet.worktop_thickness)
    return tuple(low), tuple(high)


def _paint_worktop(painter: QPainter, frame: "_Frame", cabinet: Cabinet) -> None:
    """The cabinet's own share of the run's worktop, as a dark band on top (front view)."""
    painter.save()
    painter.setPen(QPen(OUTLINE, 0.8))
    painter.setBrush(QBrush(WORKTOP_FILL))
    for x0, x1, _, _, _ in worktop_outline(cabinet):
        painter.drawRect(frame.rect(x0, cabinet.height, x1 - x0, cabinet.worktop_thickness))
    cutout = cabinet.cutout_outline()
    if cutout is not None:      # the sink/hob opening, seen through the worktop edge
        painter.setPen(QPen(QColor("#f3f1ec"), 1.2, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(frame.rect(cutout[0], cabinet.height, cutout[1] - cutout[0], cabinet.worktop_thickness))
    painter.restore()


def paint_elevation(painter: QPainter, rect: QRectF, cabinet: Cabinet, show_fronts: bool = True,
                    title: str = "", px_per_mm: float | None = None, elevation: float = 0.0,
                    extra: tuple = ()) -> None:
    """Front view (looking at -Y): painter's order from the back to the fronts. ``extra``: more boards in the
    cabinet's frame (the bound parts placed in it)."""
    title = title or tr("Front view")
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _font(painter, 8.5, True)
    painter.setPen(TEXT)
    painter.drawText(rect.adjusted(0, 0, 0, 0), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter, title)
    _font(painter, 8)
    low, high = drawing_extent(cabinet)
    frame = _Frame(_inset(rect, ELEVATION_INSETS), (low[0], high[0]), (0, high[2]), px_per_mm)
    parts = [p for p in cabinet.parts() + tuple(extra) if show_fronts or p.group != "front"]
    plan = drilling_plan(cabinet, elevation)
    # Stage K: the grey appliance stand-ins go between the carcass and the fronts (a fridge behind its door).
    appliances = [f for f in fittings(cabinet, elevation, plan) if f.group == "appliance"]
    designs = getattr(cabinet, "front_machining", dict)() if show_fronts else {}
    for part in sorted(parts, key=lambda p: (-_near(p, 1), bool(p.bends))):     # a bent board over boards level with it
        if appliances and part.position[1] < 0:
            _paint_fittings(painter, frame, appliances, 0, 2)
            appliances = []
        r = _part_rect(frame, part, 0, 2)
        painter.setPen(QPen(OUTLINE, 0.8))
        fill = QColor(_fill_of(part))
        if part.group == "drawer" and not show_fronts:
            fill.setAlpha(220)
        painter.setBrush(QBrush(fill))
        if _plain(part):
            painter.drawRect(r)
        else:                           # November 2026: a shaped or bent board as it is
            painter.drawPath(_part_path(frame, part, 0, 2))
            _tangents(painter, frame, part, 0, 2, -1)
        if part.group == "front":
            _hinge_cups(painter, part, frame, plan)
            if part.role in designs and part.thickness_axis == "Y":     # an L corner's second door: edge-on
                paint_front_design(painter, frame.point, part.position[0], part.position[2], designs[part.role])
    if appliances:     # nothing stands in front of them
        _paint_fittings(painter, frame, appliances, 0, 2)
    if show_fronts:
        shaped = {p.role: p for p in parts if p.group == "front" and not _plain(p)}
        for leaf in cabinet.door_leaves():
            if leaf.axis == "X":     # the second door of an L corner is seen edge-on
                painter.save()
                if leaf.role in shaped:      # December 2026: a door of its own shape: the lines on it, not past it
                    painter.setClipPath(_part_path(frame, shaped[leaf.role], 0, 2), Qt.ClipOperation.IntersectClip)
                _opening_lines(painter, frame.rect(leaf.position[0], leaf.position[2], leaf.size[0], leaf.size[2]),
                               leaf.hinge_side)
                painter.restore()
    _paint_worktop(painter, frame, cabinet)
    if cabinet.duct_diameter and not show_fronts:      # K+: the hood's duct through the boards above it
        from mobilya.domain.drilling import duct_boards, duct_centre
        from mobilya.domain.cabinet import DUCT_CLEARANCE
        boards = duct_boards(cabinet)
        if boards:
            x, _ = duct_centre(cabinet)
            radius = (cabinet.duct_diameter + DUCT_CLEARANCE) / 2
            low = min(b.position[2] for b in boards)
            painter.setPen(QPen(DIMENSION, 1.0, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(frame.rect(x - radius, low, 2 * radius, cabinet.height - low))
            painter.setPen(DIMENSION)
            top = cabinet.height - cabinet.panel_thickness       # the label just under the top panel
            painter.drawText(frame.rect(x - radius, top - 70, 2 * radius, 70), Qt.AlignmentFlag.AlignCenter,
                             f"Ø{i18n.number(cabinet.duct_diameter + DUCT_CLEARANCE)}")
    # With the fronts: handles and legs; without: what is behind the fronts (latches) and the legs.
    visible = [f for f in fittings(cabinet, elevation, plan)
               if f.group == "base" or (f.group == "front") == show_fronts and f.group != "appliance"]
    _paint_fittings(painter, frame, visible, 0, 2)
    if cabinet.overrides:               # stage O2: the parts made differently from the rule, with a legend
        paint_exception_marks(painter, rect, frame, cabinet, parts, elevation, show_fronts, title)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    top_left, bottom_left = frame.point(0, cabinet.height), frame.point(0, 0)
    bottom_right = frame.point(cabinet.width, 0)
    _dimension(painter, bottom_left, bottom_right, units.size(cabinet.width), QPointF(0, 18))
    _dimension(painter, bottom_left, top_left, units.size(cabinet.height), QPointF(-22, 0))
    if cabinet.drawer_count and show_fronts:
        faces = [p for p in parts if p.role.endswith("_face")]
        for face in faces:
            low = frame.point(cabinet.width, face.position[2] - cabinet.front_gap / 2)
            high = frame.point(cabinet.width, face.position[2] + face.size[2] + cabinet.front_gap / 2)
            _dimension(painter, low, high, units.size(face.size[2] + cabinet.front_gap), QPointF(20, 0))
    elif cabinet.has_upper_zone and not show_fronts:
        # The clear shelf spacing of every bay, under its lowest shelf.
        painter.setPen(MUTED)
        for bay in range(cabinet.bay_count):
            shelf = next((p for p in parts if p.group == "shelf" and p.bay == bay), None)
            if shelf is None:
                continue
            gap = cabinet.bay_shelf_gap(bay)
            if cabinet.overrides:       # O1: a shelf moved or left out; the room under the lowest one as built
                from mobilya.domain.expressions import evaluate
                low = evaluate(cabinet._shelf_bounds(max(bay, 0))[0], cabinet.expression_values())
                gap = shelf.position[2] - low
            point = frame.point(shelf.position[0] + shelf.size[0] / 2, shelf.position[2] - gap / 2)
            room = shelf.size[0] * frame.scale - 4
            # E+: a label never runs over the next bay: smaller, then without "mm", else left out.
            shown = units.size(round(gap, 1)) + units.mm_suffix()
            for size, text in ((8, shown), (6.5, shown), (6.5, units.size(round(gap)))):
                _font(painter, size)
                if painter.fontMetrics().horizontalAdvance(text) <= room:
                    painter.drawText(QRectF(point.x() - room / 2, point.y() - 8, room, 16),
                                     Qt.AlignmentFlag.AlignCenter, text)
                    break
            _font(painter, 8)
    painter.restore()


MARK_FILL = QColor("#ee780d")       # the ✎ badge of a part made differently from the rule (stage O2)
MARK = "✎"


def _badge(painter: QPainter, centre: QPointF, size: float) -> None:
    """An orange disc with a white pencil stroke (drawn, so it needs no symbol font on screen or in a PDF)."""
    painter.setPen(QPen(QColor("white"), max(size / 12, 0.6)))
    painter.setBrush(QBrush(MARK_FILL))
    painter.drawEllipse(centre, size / 2, size / 2)
    pen = QPen(QColor("white"), max(size / 6, 1.0))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    reach = size * 0.24
    painter.drawLine(QPointF(centre.x() - reach, centre.y() + reach), QPointF(centre.x() + reach, centre.y() - reach))
    painter.setPen(QPen(QColor("white"), max(size / 14, 0.6)))
    painter.drawLine(QPointF(centre.x() - reach * 1.25, centre.y() + reach * 1.25),
                     QPointF(centre.x() - reach * 0.75, centre.y() + reach * 1.25))


DESIGN_PEN = QColor("#7b3fa0")      # November 2026: a front's Formniture design


def paint_front_design(painter: QPainter, point, x0: float, z0: float, machining, face: str = "A",
                       mirrored: bool = False, dashed: bool = False) -> None:
    """The cuts of a Formniture design on a front seen from the room (``point``: (x, z) → QPointF, the front's lower
    left at (x0, z0)): the tools' centre lines, an opening in red. ``mirrored``: the back seen from behind."""
    from formniture.domain import paths as P
    from mobilya.ui.qt import QPolygonF
    painter.save()
    for sweep in machining.sweeps:
        if sweep.face != face:
            continue
        points = P.sample(sweep.path, 1.0)
        if sweep.path.closed:
            points.append(points[0])
        polygon = QPolygonF([point(x0 + (machining.width - x if mirrored else x), z0 + y) for x, y in points])
        pen = QPen(QColor("#c0392b") if sweep.kind == "cutout" else DESIGN_PEN, 0.9)
        if dashed:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(polygon)
    painter.restore()


def paint_exception_marks(painter: QPainter, rect: QRectF, frame: "_Frame", cabinet: Cabinet, parts: list,
                          elevation: float = 0.0, show_fronts: bool = True, title: str = "") -> int:
    """A small ✎ badge on every visible part (one per door) made differently from the rule, and a legend at the
    top left; nothing without applied exceptions. Returns the number of badges."""
    from mobilya.domain.cabinet import FRAME_ROLE
    from mobilya.services.overrides import marked_roles
    roles = marked_roles(cabinet, elevation)
    if not roles:
        return 0
    fronts = [p for p in parts if p.group == "front"] if show_fronts else []

    def hidden(part: CabinetPart) -> bool:
        """Behind the fronts: at its middle height, at least half of its width is covered by a front."""
        if part.group == "front" or not fronts:
            return False
        low, high, z = part.position[0], part.position[0] + part.size[0], part.position[2] + part.size[2] / 2
        covered = sum(max(0.0, min(high, f.position[0] + f.size[0]) - max(low, f.position[0])) for f in fronts
                      if f.position[2] <= z <= f.position[2] + f.size[2] and f.position[1] < part.position[1])
        return covered >= 0.5 * max(high - low, 1e-6)

    units: dict[str, QRectF] = {}
    for part in parts:
        if part.role not in roles or hidden(part):
            continue
        frame_part = FRAME_ROLE.fullmatch(part.role)
        key = frame_part.group(1) if frame_part else part.role
        r = _part_rect(frame, part, 0, 2)
        units[key] = units[key].united(r) if key in units else r
    painter.save()
    _font(painter, 7, True)
    size = painter.fontMetrics().height() * 1.15
    for r in units.values():                 # inside the part's top right corner (a thin shelf: on it, not the side)
        across, down = min(size * 1.1, r.width() / 2), min(size * 0.75, r.height() / 2)
        _badge(painter, QPointF(r.right() - across, r.top() + down), size)
    _font(painter, 7)
    text = tr("made differently from the rule (part exception)")
    metrics = painter.fontMetrics()
    width = size + 4 + metrics.horizontalAdvance(text)
    _font(painter, 8.5, True)
    title_width = painter.fontMetrics().horizontalAdvance(title)
    _font(painter, 7)
    top = rect.top() if width < (rect.width() - title_width) / 2 - 6 else rect.top() + metrics.height() * 1.6
    _font(painter, 7, True)
    _badge(painter, QPointF(rect.left() + size / 2, top + size / 2), size)
    _font(painter, 7)
    painter.setPen(TEXT)
    painter.drawText(QRectF(rect.left() + size + 4, top, rect.width() - size - 4, size),
                     Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
    painter.restore()
    return len(units)


FITTING_FILL = {"bar": QColor("#4a4f57"), "knob": QColor("#4a4f57"), "profile": QColor("#9aa1aa"),
                "latch": QColor("#30343a"), "leg": QColor("#2b2d31"), "leveller": QColor("#2b2d31"),
                "glass": QColor(178, 214, 232, 170),
                "appliance": QColor("#b9bdc3")}


def _opening_lines(painter: QPainter, r: QRectF, side: str) -> None:
    """Opening lines of a door: the apex points at the hinge side; a sliding door's double arrow across it."""
    painter.save()
    painter.setPen(QPen(MUTED, 0.8, Qt.PenStyle.DashLine))
    if side == "sliding":
        y, half = r.center().y(), min(r.width() * 0.3, 40.0)
        left, right = QPointF(r.center().x() - half, y), QPointF(r.center().x() + half, y)
        painter.setPen(QPen(MUTED, 0.8))
        painter.drawLine(left, right)
        tip = min(half / 3, 6.0)
        for point, way in ((left, 1), (right, -1)):
            painter.drawLine(point, QPointF(point.x() + way * tip, y - tip / 2))
            painter.drawLine(point, QPointF(point.x() + way * tip, y + tip / 2))
        painter.restore()
        return
    if side in ("top", "bottom"):        # a flap: the apex at its top or bottom edge
        hinge_y, free_y = (r.top(), r.bottom()) if side == "top" else (r.bottom(), r.top())
        painter.drawLine(QPointF(r.left(), free_y), QPointF(r.center().x(), hinge_y))
        painter.drawLine(QPointF(r.right(), free_y), QPointF(r.center().x(), hinge_y))
        painter.restore()
        return
    hinge_x, free_x = (r.left(), r.right()) if side == "left" else (r.right(), r.left())
    painter.drawLine(QPointF(free_x, r.top()), QPointF(hinge_x, r.center().y()))
    painter.drawLine(QPointF(free_x, r.bottom()), QPointF(hinge_x, r.center().y()))
    painter.restore()


def _hinge_cups(painter: QPainter, part: CabinetPart, frame: "_Frame", plan) -> None:
    """Hidden hinge cups seen through the front, at their drilled positions."""
    painter.save()
    painter.setPen(QPen(MUTED, 0.8, Qt.PenStyle.DashLine))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for cup in (h for h in plan.for_role(part.role) if h.purpose == "hinge_cup" and h.face[0] == "Y"):
        radius = cup.diameter / 2 * frame.scale
        painter.drawEllipse(frame.point(part.position[0] + cup.origin[0], part.position[2] + cup.origin[2]),
                            radius, radius)
    painter.restore()


def _paint_fittings(painter: QPainter, frame: "_Frame", items: list[Fitting], u_axis: int, v_axis: int) -> None:
    """Handles, profiles, latches and legs projected onto the view plane, from the same solids as the 3D model."""
    painter.save()
    for fitting in items:
        painter.setPen(QPen(OUTLINE, 0.6))
        fill = QColor.fromRgbF(*fitting.tone) if fitting.tone else FITTING_FILL.get(fitting.kind, OUTLINE)
        painter.setBrush(QBrush(fill))
        for solid in fitting.solids:
            low, high = solid.bounds()
            normal = 3 - u_axis - v_axis
            if solid.kind in ("cylinder", "cone") and abs(solid.direction[normal]) > 0.5:
                radius = solid.widest / 2 * frame.scale
                painter.drawEllipse(frame.point(solid.origin[u_axis], solid.origin[v_axis]), radius, radius)
            elif solid.kind in ("cone", "frustum", "cylinder") and abs(solid.direction[normal]) < 0.5:
                painter.drawPolygon(_side_outline(frame, solid, u_axis, v_axis))
            else:
                painter.drawRect(frame.rect(low[u_axis], low[v_axis], high[u_axis] - low[u_axis],
                                            high[v_axis] - low[v_axis]))
    painter.restore()


def _side_outline(frame: "_Frame", solid, u_axis: int, v_axis: int) -> QPolygonF:
    """November 2026: a cylinder, a cone or a frustum seen from the side: the four corners of its outline (a slanted
    rod of a hairpin leg, a tapered leg)."""
    start, length = solid.origin, solid.size[1]
    end = [o + d * length for o, d in zip(start, solid.direction)]
    widths = (solid.size[0], solid.size[2] if solid.kind in ("cone", "frustum") else solid.size[0])
    du, dv = end[u_axis] - start[u_axis], end[v_axis] - start[v_axis]
    norm = math.hypot(du, dv) or 1.0
    across = (-dv / norm, du / norm)
    points = []
    for (point, width), sign in (((start, widths[0]), 1), ((end, widths[1]), 1), ((end, widths[1]), -1),
                                 ((start, widths[0]), -1)):
        half = width / 2 * sign
        points.append(frame.point(point[u_axis] + across[0] * half, point[v_axis] + across[1] * half))
    return QPolygonF(points)


def paint_section(painter: QPainter, rect: QRectF, cabinet: Cabinet, title: str = "",
                  px_per_mm: float | None = None, extra: tuple = ()) -> None:
    """Section through the cabinet seen from the right (front on the left)."""
    title = title or tr("Side section")
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _font(painter, 8.5, True)
    painter.setPen(TEXT)
    painter.drawText(rect, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter, title)
    _font(painter, 8)
    near, far = section_span(cabinet)
    _, high = drawing_extent(cabinet)
    frame = _Frame(_inset(rect, SECTION_INSETS), (near, far), (0, high[2]), px_per_mm)
    front = -near
    total_depth = far - near
    cut_x = section_x(cabinet)
    parts = [p for p in cabinet.parts() + tuple(extra) if p.position[1] + p.size[1] > near + 1e-6]
    side = next((p for p in parts if p.role in ("left", "right")), None)
    painter.setPen(QPen(MUTED, 0.6))
    painter.setBrush(QBrush(QColor("#f7f0e6")))
    if side is not None:
        if _plain(side):
            painter.drawRect(_part_rect(frame, side, 1, 2))
        else:                           # November 2026: a shaped or bent side as it is
            painter.drawPath(_part_path(frame, side, 1, 2))
    else:       # stage K: an appliance slot has no sides; its outline is drawn instead
        painter.setPen(QPen(MUTED, 0.8, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(frame.rect(0, 0, cabinet.depth, cabinet.height))
    # November 2026: the boards the section cuts are hatched by their material (``domain.hatches``).
    from mobilya.domain.hatches import material_hatch
    from mobilya.ui.qt import QPainterPath
    from mobilya.ui.hatch_paint import paint_hatch
    from mobilya.services.sections import part_cut
    from mobilya.ui.qt import QPolygonF
    for part in parts:
        if part.role in ("left", "right"):
            continue
        cut = None if _plain(part) else part_cut(part, 0, cut_x, 1, 2)      # November 2026: shaped, bent
        if cut is None and not part.position[0] - 1e-6 <= cut_x <= part.position[0] + part.size[0] + 1e-6:
            continue
        for outline in (cut if cut is not None else [None]):
            path = QPainterPath()
            if outline is None:
                path.addRect(_part_rect(frame, part, 1, 2))
            else:
                path.addPolygon(QPolygonF([frame.point(a, b) for a, b in outline]))
                path.closeSubpath()
            hatch, _ = material_hatch(part.material)
            grain = {"X": "across", "Y": "u", "Z": "v"}.get(part.grain_axis, "")
            paint_hatch(painter, path, hatch, grain, {"Y": "u", "Z": "v"}.get(part.thickness_axis, ""), 3.78,
                        frame.scale)
            painter.setPen(QPen(OUTLINE, 0.9))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
    # Legs/feet seen beyond the section and the edge profiles it cuts (handles stand outside the view).
    _paint_fittings(painter, frame, [f for f in fittings(cabinet) if f.kind in ("leg", "leveller", "profile",
                                                                              "appliance")], 1, 2)
    for x0, x1, y0, y1, axis in worktop_outline(cabinet):
        if x0 <= cut_x <= x1 and axis == "X":
            painter.setPen(QPen(OUTLINE, 0.9))
            painter.setBrush(QBrush(WORKTOP_FILL))
            painter.drawRect(frame.rect(y0, cabinet.height, y1 - y0, cabinet.worktop_thickness))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if cabinet.end_panel_back or cabinet.worktop_back_overhang:     # K+: from the worktop's front to its back
        _dimension(painter, frame.point(near, 0), frame.point(far, 0), units.size(total_depth), QPointF(0, 18))
    else:
        _dimension(painter, frame.point(-front, 0), frame.point(cabinet.depth, 0), units.size(total_depth),
                   QPointF(0, 18))
    _dimension(painter, frame.point(cabinet.depth, 0), frame.point(cabinet.depth, cabinet.height),
               units.size(cabinet.height), QPointF(20, 0))
    if cabinet.plinth_height:
        _dimension(painter, frame.point(-front, 0), frame.point(-front, cabinet.plinth_height),
                   units.size(cabinet.plinth_height), QPointF(-14, 0))
    painter.restore()


def section_x(cabinet: Cabinet) -> float:
    """Where the side section cuts: through the shelves, in front of the second arm of an L corner."""
    if cabinet.corner_type == "l_shape":
        free = (cabinet.width - cabinet.depth - cabinet.front_thickness) / 2
        return free if cabinet.corner_side == "right" else cabinet.width - free
    return 0.37 * cabinet.width


def section_span(cabinet: Cabinet) -> tuple[float, float]:
    """(front, back) of the side section along Y: the fronts (or the worktop overhang) to the back."""
    near = -float(cabinet.front_thickness if cabinet.has_fronts and not cabinet.inset else 0)
    # October 2026: every part in front of the carcass, e.g. the overlay fronts of drawers between the shelves.
    near = min([near] + [p.position[1] for p in cabinet.parts()])
    far = float(cabinet.outer_back)               # K+: a decor back panel
    for _, _, y0, y1, axis in worktop_outline(cabinet):
        if axis == "X":
            near = min(near, y0)
            far = max(far, y1)                    # K+: a worktop reaching beyond the back
    return near, far


def plan_span(cabinet: Cabinet) -> tuple[tuple[float, float], tuple[float, float]]:
    """((x0, x1), (y0, y1)) a plan view has to show."""
    low, high = drawing_extent(cabinet)
    return (low[0], high[0]), (low[1], high[1])


def paint_plan(painter: QPainter, rect: QRectF, cabinet: Cabinet, title: str = "",
               px_per_mm: float | None = None, extra: tuple = ()) -> None:
    """Plan view seen from above with the top taken off (corner units: both arms, both doors)."""
    title = title or tr("Plan view")
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _font(painter, 8.5, True)
    painter.setPen(TEXT)
    painter.drawText(rect, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter, title)
    _font(painter, 8)
    (x0, x1), (y0, y1) = plan_span(cabinet)
    # Seen from above with the wall (+Y) at the top of the view and the room below.
    frame = _Frame(_inset(rect, PLAN_INSETS), (x0, x1), (y0, y1), px_per_mm)
    hidden = {"top", "top_b", *TOP_RAIL_ROLES}
    parts = [p for p in cabinet.parts() + tuple(extra) if p.role not in hidden and p.group != "shelf"]
    for part in sorted(parts, key=lambda p: p.position[2] + p.size[2]):
        painter.setPen(QPen(OUTLINE, 0.8))
        painter.setBrush(QBrush(_fill_of(part)))
        if _plain(part):
            painter.drawRect(frame.rect(part.position[0], part.position[1], part.size[0], part.size[1]))
        else:                           # November 2026: a shaped bottom, a bent side seen from above
            painter.drawPath(_part_path(frame, part, 0, 1))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(MUTED, 0.8, Qt.PenStyle.DashLine))
    for wx0, wx1, wy0, wy1, _ in worktop_outline(cabinet):
        painter.drawRect(frame.rect(wx0, wy0, wx1 - wx0, wy1 - wy0))
    cutout = cabinet.cutout_outline()
    if cutout is not None:
        box = frame.rect(cutout[0], cutout[2], cutout[1] - cutout[0], cutout[3] - cutout[2])
        if cabinet.cutout_curved:       # November 2026: a round or elliptic cut-out
            painter.drawEllipse(box.normalized())
        else:
            painter.drawRect(box)
    _dimension(painter, frame.point(0, cabinet.depth), frame.point(cabinet.width, cabinet.depth),
               units.size(cabinet.width), QPointF(0, -14))
    if cabinet.corner_type == "l_shape":
        edge = cabinet.width if cabinet.corner_side == "right" else 0.0
        offset = 20 if cabinet.corner_side == "right" else -20
        _dimension(painter, frame.point(edge, cabinet.depth),
                   frame.point(edge, cabinet.depth - cabinet.corner_width), units.size(cabinet.corner_width),
                   QPointF(offset, 0))
    painter.restore()


def paint_cabinet(painter: QPainter, rect: QRectF, cabinet: Cabinet, show_fronts: bool = True,
                  elevation: float = 0.0, extra: tuple = ()) -> None:
    """The live drawing: the front view and the side section (a corner unit's or a bent vertical edge's plan, December
    2026: ``shows_plan``); ``extra``: the bound boards
    placed in the cabinet, in its frame (November 2026)."""
    elevation_width = rect.width() * 0.6
    paint_elevation(painter, QRectF(rect.left(), rect.top(), elevation_width, rect.height()), cabinet, show_fronts,
                    elevation=elevation, extra=extra)
    other = QRectF(rect.left() + elevation_width, rect.top(), rect.width() - elevation_width, rect.height())
    if shows_plan(cabinet):
        paint_plan(painter, other, cabinet, extra=extra)
    else:
        paint_section(painter, other, cabinet, extra=extra)


def shape_outlines(rows) -> dict:
    """Stage BP4: {part ID: (outline, length, width)} of the boards cut to a shape (the sheet plan draws them in the
    rectangle they are cut from)."""
    found = {}
    for row in rows or ():
        if getattr(row, "outline", ()):
            for part_id in str(row.part_id).split(","):
                if part_id.strip():
                    found[part_id.strip()] = (row.outline, row.length, row.width)
    return found


def _paint_shape(painter: QPainter, frame, layout: SheetLayout, placement, shape, color: QColor) -> None:
    """Stage BP4: a shaped board inside its reserved rectangle (the rest of the rectangle is offcut)."""
    outline, length, width = shape
    points = []
    for u, v in outline:
        fu, fv = (u / length if length else 0.0), (v / width if width else 0.0)
        x, y = (placement.x + fv * placement.size_x, placement.y + fu * placement.size_y) if placement.rotated else \
            (placement.x + fu * placement.size_x, placement.y + fv * placement.size_y)
        points.append(frame.point(x, layout.sheet_width - y))
    painter.setPen(QPen(OUTLINE, 0.8))
    painter.setBrush(QBrush(color))
    painter.drawPolygon(QPolygonF(points))


def paint_sheet(painter: QPainter, rect: QRectF, layout: SheetLayout, title: str = "", outlines: dict | None = None,
                offcuts: Any = ()) -> None:
    """Sheet seen from above: X = sheet length (grain), Y = sheet width. Stage BP4: ``outlines`` (``shape_outlines``)
    draws a shaped board's true outline in its rectangle, the rest of the rectangle hatched as offcut. ``offcuts``:
    (x, y, length, width) of the rests kept for the stock, drawn dashed green with their size."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _font(painter, 8.5, True)
    painter.setPen(TEXT)
    painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 18), Qt.AlignmentFlag.AlignLeft, title)
    _font(painter, 7)
    frame = _Frame(rect.adjusted(2, 20, -2, -2), (0, layout.sheet_length), (0, layout.sheet_width))
    sheet = frame.rect(0, 0, layout.sheet_length, layout.sheet_width)
    painter.setPen(QPen(OUTLINE, 1))
    painter.setBrush(QBrush(QColor("#f1ece3"), Qt.BrushStyle.SolidPattern))
    painter.drawRect(sheet)
    painter.setBrush(QBrush(QColor("#c9bfae"), Qt.BrushStyle.BDiagPattern))
    painter.drawRect(sheet)
    usable = frame.rect(layout.trim, layout.trim, layout.sheet_length - 2 * layout.trim,
                        layout.sheet_width - 2 * layout.trim)
    painter.setPen(QPen(MUTED, 0.6, Qt.PenStyle.DashLine))
    painter.setBrush(QBrush(QColor("#f7f4ee")))
    painter.drawRect(usable)
    colors: dict[str, QColor] = {}
    for placement in layout.placements:
        color = colors.setdefault(placement.label, PIECE_COLORS[len(colors) % len(PIECE_COLORS)])
        # Sheet Y grows downward on screen so the plan reads like the physical sheet.
        r = frame.rect(placement.x, layout.sheet_width - placement.y - placement.size_y,
                       placement.size_x, placement.size_y)
        painter.setPen(QPen(OUTLINE, 0.8))
        shape = (outlines or {}).get(placement.key)
        if shape is not None:               # stage BP4: the rectangle is reserved, the board is its outline
            painter.setBrush(QBrush(color.lighter(125), Qt.BrushStyle.BDiagPattern))
            painter.drawRect(r)
            _paint_shape(painter, frame, layout, placement, shape, color)
        else:
            painter.setBrush(QBrush(color))
            painter.drawRect(r)
        text = f"{placement.label}\n{units.size(placement.size_x)}×{units.size(placement.size_y)}"
        if r.width() > 46 and r.height() > 22:
            painter.setPen(TEXT)
            painter.drawText(r.adjusted(2, 1, -2, -1), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)
    for x, y, length, width in offcuts:
        r = frame.rect(x, layout.sheet_width - y - width, length, width)
        painter.setPen(QPen(OFFCUT, 1.4, Qt.PenStyle.DashLine))
        painter.setBrush(QBrush(QColor("#e4f2e8")))
        painter.drawRect(r)
        if r.width() > 46 and r.height() > 22:
            painter.setPen(OFFCUT.darker(140))
            painter.drawText(r.adjusted(2, 1, -2, -1), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             tr("Offcut") + "\n" + f"{units.size(length)}×{units.size(width)}")
    painter.restore()


def sheet_summary_text(material: str, thickness: float, found) -> str:
    """One board of the saw plan: its sheets, waste, offcuts worth keeping and the largest one (November 2026)."""
    text = tr("{material} {thickness} mm: {count} sheets · waste {waste} m² ({percent}%) · offcuts {offcuts} m² in "
              "{pieces} pieces", material=material_label(material), thickness=f"{thickness:g}", count=found.sheets,
              waste=i18n.number(round(found.waste, 2)), percent=f"{found.waste_share * 100:.0f}",
              offcuts=i18n.number(round(found.offcuts, 2)), pieces=found.offcut_count)
    if found.offcut_count:
        text += " · " + tr("largest {length}×{width}", length=units.size(found.largest[0]),
                           width=units.size(found.largest[1]))
    return text


def sheet_title(layout: SheetLayout, index: int, total: int) -> str:
    title = tr("Sheet {index}/{total} · {material} {thickness} mm · {length}×{width} · {percent}% used",
               index=index, total=total, material=material_label(layout.material), thickness=f"{layout.thickness:g}",
               length=units.size(layout.sheet_length), width=units.size(layout.sheet_width),
               percent=f"{layout.utilization * 100:.0f}")
    if getattr(layout, "stock_code", ""):
        title += " · " + (tr("offcut {code} from the stock", code=layout.stock_code) if layout.offcut
                          else tr("sheet {code} from the stock", code=layout.stock_code))
    return title
