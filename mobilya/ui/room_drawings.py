"""Room drawings painted from the domain: the plan (top view) and the wall elevations.

The plan shows the walls with their openings and door swings, every unit (base, tall, wall units
dashed), the appliances in grey, the worktops and the main dimensions. An elevation looks at one
wall from inside the room: the wall with its openings and markers, the units standing against it
with their fronts and appliances, and the dimensions a fitter needs (unit widths, worktop and wall
unit heights, window sill). Islands and peninsulas (K+) are drawn in the plan with the walkway in front of
them, and get an elevation of their own, seen from their front. Used by the Room tab and the room drawing
PDF.
"""
import math
from typing import Any, Iterable

from mobilya import units as measure      # stage F: "units" names the cabinets here
from mobilya.ui.qt import QBrush, QColor, QPainter, QPainterPath, QPen, QPointF, QPolygonF, QRectF, Qt

from mobilya.domain.appliances import appliance_fittings, kind_name, tone, unit_appliances
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.kitchen import (
    FreeRun, attachment, footprint, free_runs, rect_polygon, row_of, run_front, spec_of, to_plan, z_range,
)
from mobilya.domain.layout import worktop_outline, worktop_pieces
from mobilya.domain.room import MARKER_KINDS, Opening, Room, opening_name
from mobilya.i18n import tr
from mobilya.ui.drawings import DIMENSION, MUTED, OUTLINE, TEXT, _dimension, _font, _Frame

WALL_FILL = QColor("#c9cbce")
WALL_FACE = QColor("#eef0f2")
OPENING_FILL = QColor("#dcebf7")
OBSTACLE_FILL = QColor("#a9adb2")
UNIT_FILL = QColor("#ecd3ac")
TALL_FILL = QColor("#dcb98a")
FRONT_FILL = QColor("#f7f5f0")
APPLIANCE_FILL = QColor("#b9bdc3")
WORKTOP_FILL = QColor(140, 132, 122, 150)
SWING = QColor("#205d90")
MARKER_FILL = {"socket": QColor("#e6b800"), "water": QColor("#2673d9"), "waste": QColor("#7a4f26"),
               "gas": QColor("#f07818")}
MARKER_LETTER = {"socket": "socket|S", "water": "water|W", "waste": "waste|D", "gas": "gas|G"}
PLAN_MARGIN = 450.0          # mm of paper round the walls in the plan (room for the dimensions)


def marker_letter(kind: str) -> str:
    return tr(MARKER_LETTER[kind])


def _models(models: Iterable[dict[str, Any]]) -> list[tuple[dict[str, Any], Cabinet]]:
    result = []
    for model in models:
        try:
            result.append((model, spec_of(model)))
        except (KeyError, TypeError, ValueError):
            continue
    return result


def _polygon(frame: _Frame, points: Iterable[tuple[float, float]]) -> QPolygonF:
    return QPolygonF([frame.point(x, y) for x, y in points])


def plan_extent(room: Room | None, models: Iterable[dict[str, Any]]) -> tuple[float, float, float, float]:
    """(x0, x1, y0, y1) of the walls and units with a margin for the dimensions."""
    points = []
    if room is not None:
        x0, x1, y0, y1 = room.extent()
        points += [(x0, y0), (x1, y1)]
    for model, spec in _models(models):
        for polygon in footprint(model, spec):
            points += polygon
    if not points:
        points = [(0.0, 0.0), (1000.0, 1000.0)]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs) - PLAN_MARGIN, max(xs) + PLAN_MARGIN, min(ys) - PLAN_MARGIN, max(ys) + PLAN_MARGIN


def paint_room_plan(painter: QPainter, rect: QRectF, room: Room | None, models: Iterable[dict[str, Any]],
                    title: str = "", px_per_mm: float | None = None) -> None:
    models = list(models)
    x0, x1, y0, y1 = plan_extent(room, models)
    top = 18 if title else 0
    frame = _Frame(QRectF(rect.left(), rect.top() + top, rect.width(), rect.height() - top), (x0, x1), (y0, y1),
                   px_per_mm)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    if title:
        _font(painter, 9, True)
        painter.setPen(TEXT)
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 16), Qt.AlignmentFlag.AlignLeft, title)
    units = _models(models)
    # Floor units first, the worktops over them, the wall units (dashed outlines, they hang above) last.
    floor = [(m, s) for m, s in units if row_of(m) == "floor"]
    for model, spec in floor:
        _plan_unit(painter, frame, model, spec)
    _plan_worktops(painter, frame, [m for m, _ in units])
    for model, spec in floor:
        _plan_label(painter, frame, model, spec)
    for model, spec in units:
        if row_of(model) == "wall":
            _plan_unit(painter, frame, model, spec, dashed=True)
            _plan_label(painter, frame, model, spec, dashed=True)
    if room is not None:
        _plan_walls(painter, frame, room)
        _plan_chains(painter, frame, room, floor)
        _plan_walkways(painter, frame, room, models)
    painter.restore()


CHAIN_OFFSET = 110.0        # mm outside the wall's inner face: the chain, inside the wall's total length (220 mm)


def _plan_chains(painter: QPainter, frame: _Frame, room: Room, floor: list[tuple[dict[str, Any], Cabinet]]) -> None:
    """Quality round (U10): the fitter's dimension chain along every wall: from the wall's start, each floor unit's
    width (fillers included) and every gap between them, to the wall's end."""
    _font(painter, 6)
    for wall in room.frames():
        spans = sorted((found.offset, found.end) for found in
                       (attachment(room, model, spec) for model, spec in floor)
                       if found is not None and found.wall == wall.number)
        if not spans:
            continue
        marks = sorted({0.0, round(wall.length, 3), *(round(v, 3) for span in spans for v in span)})
        marks = [v for v in marks if -1e-6 <= v <= wall.length + 1e-6]
        out = wall.outward
        offset = QPointF(out[0], -out[1]) * (frame.scale * CHAIN_OFFSET)
        for start, end in zip(marks, marks[1:]):
            if end - start < 1.0:
                continue
            _dimension(painter, frame.point(*wall.point(start, wall.thickness)),
                       frame.point(*wall.point(end, wall.thickness)), measure.size(end - start), offset)


def _plan_walkways(painter: QPainter, frame: _Frame, room: Room, models: list[dict[str, Any]]) -> None:
    """K+: the walkway in front of every island and peninsula, dimensioned to the run it faces."""
    import math
    for run in free_runs(room, models):
        unit = run.units[len(run.units) // 2]
        spec = unit.spec
        a = math.radians(run.rotation)
        n = (-math.sin(a), math.cos(a))
        start = to_plan(unit.model, spec.width / 2, -(spec.front_thickness + spec.worktop_overhang))
        best = None
        for number in range(1, len(room.walls) + 1):
            wall = room.frame(number)
            facing = (wall.outward[0] * n[0] + wall.outward[1] * n[1])
            if facing > -0.99:
                continue                      # only the wall in front of it
            along, out = wall.local(*start)
            if not 0 <= along <= wall.length:
                continue
            reach = run_front(room, models, number)
            gap = -out - reach
            if gap > 1 and (best is None or gap < best[0]):
                best = (gap, wall.point(along, -reach))
        if best is None:
            continue
        gap, end = best
        _font(painter, 6.5)
        _dimension(painter, frame.point(*start), frame.point(*end), measure.size(round(gap)), QPointF(0, 0))


def _plan_unit(painter: QPainter, frame: _Frame, model: dict[str, Any], spec: Cabinet, dashed: bool = False) -> None:
    low, high = z_range(model, spec)
    fill = TALL_FILL if row_of(model) == "floor" and high - low > 1400 else UNIT_FILL
    if spec.is_gap:
        fill = QColor(0, 0, 0, 0)
    pen = QPen(OUTLINE, 1.0, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush if dashed else QBrush(fill))
    for polygon in footprint(model, spec):
        painter.drawPolygon(_polygon(frame, polygon))
    for appliance in unit_appliances(spec):
        if appliance.mount == "cutout":
            continue
        x0, x1, y0, y1, _, _ = appliance.local
        painter.setPen(QPen(OUTLINE, 0.8, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine))
        painter.setBrush(Qt.BrushStyle.NoBrush if dashed else QBrush(QColor.fromRgbF(*tone(appliance.kind))))
        painter.drawPolygon(_polygon(frame, rect_polygon(model, (x0, x1, y0, y1))))


def plan_label(frame: _Frame, model: dict[str, Any], spec: Cabinet, metrics: Any,
               dashed: bool = False) -> tuple[QPointF, float, QRectF, str] | None:
    """Where a unit's name goes in the plan: (centre, angle, box around the centre, text).

    Floor units are named along their front edge, wall units along the wall: the two never meet, and
    the middle stays free for the hob and sink drawn on the worktop."""
    outline = spec.plan_outline()
    if not outline:
        return None
    x0, x1, y0, y1 = outline[0]
    middle = (x0 + x1) / 2
    front = frame.point(*to_plan(model, middle, y0))
    back = frame.point(*to_plan(model, middle, y1))
    depth = math.dist((front.x(), front.y()), (back.x(), back.y()))
    if depth < 1e-6:
        return None
    inward = QPointF((back.x() - front.x()) / depth, (back.y() - front.y()) / depth)
    kinds = [kind_name(a.kind) for a in unit_appliances(spec) if a.mount != "cutout"]
    text = kinds[0] if kinds and spec.is_gap else (model.get("label") or model.get("name", ""))
    height = metrics.height()
    shift = min(height * 0.9, depth / 2)
    anchor = back - inward * shift if dashed else front + inward * shift
    left = frame.point(*to_plan(model, x0, y0))
    right = frame.point(*to_plan(model, x1, y0))
    span = max(math.dist((left.x(), left.y()), (right.x(), right.y())) - 4, 20.0)
    shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, int(span))
    width = min(metrics.horizontalAdvance(shown) + 6, span + 4)
    angle = -float(model.get("placement", {}).get("rotation", 0.0))
    if 90 < (angle % 360) < 270:
        angle += 180
    return anchor, angle, QRectF(-width / 2, -height / 2, width, height), shown


def _plan_label(painter: QPainter, frame: _Frame, model: dict[str, Any], spec: Cabinet, dashed: bool = False) -> None:
    _font(painter, 6.5)
    found = plan_label(frame, model, spec, painter.fontMetrics(), dashed)
    if found is None:
        return
    anchor, angle, box, shown = found
    painter.save()
    painter.translate(anchor)
    painter.rotate(angle)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor("white")))      # a white backing keeps the name readable over lines
    painter.drawRoundedRect(box, 2, 2)
    painter.setPen(MUTED if dashed else TEXT)
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, shown)
    painter.restore()


def _plan_worktops(painter: QPainter, frame: _Frame, models: list[dict[str, Any]]) -> None:
    try:
        pieces = worktop_pieces(models)
    except (ValueError, KeyError):
        return
    painter.setPen(QPen(QColor("#5f5850"), 1.0))
    for piece in pieces:
        painter.setBrush(QBrush(WORKTOP_FILL))
        if piece.framed:     # K+: a board at an angle or mitred: its real outline, its cut-outs turned with it
            painter.drawPolygon(_polygon(frame, piece.polygon()))
            painter.setBrush(QBrush(QColor("white")))
            for cutout in piece.cutouts:
                x0, x1, y0, y1 = cutout.local
                corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
                if getattr(cutout, "curved", False):        # November 2026: the ellipse, turned with the board
                    from mobilya.domain.cabinet import ellipse_points
                    corners = ellipse_points((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 0.0, 1.0)
                painter.drawPolygon(_polygon(frame, [piece.to_plan(x, y) for x, y in corners]))
            continue
        painter.drawRect(QRectF(frame.point(piece.x0, piece.y1), frame.point(piece.x1, piece.y0)))
        painter.setBrush(QBrush(QColor("white")))
        for cutout in piece.cutouts:
            box = QRectF(frame.point(cutout.x0, cutout.y1), frame.point(cutout.x1, cutout.y0))
            if getattr(cutout, "curved", False):            # November 2026: a round or elliptic cut-out
                painter.drawEllipse(box.normalized())
                if cutout.kind == "hob":
                    radius = min(box.width(), box.height()) * 0.18
                    painter.drawEllipse(box.normalized().center(), radius, radius)
            elif cutout.kind == "sink":
                painter.drawRoundedRect(box, 4, 4)
            else:
                painter.drawRect(box)
                for fx, fy in ((0.3, 0.3), (0.7, 0.3), (0.3, 0.7), (0.7, 0.7)):
                    radius = min(box.width(), box.height()) * 0.13
                    painter.drawEllipse(QPointF(box.left() + fx * box.width(), box.top() + fy * box.height()),
                                        radius, radius)


def _plan_walls(painter: QPainter, frame: _Frame, room: Room) -> None:
    painter.setPen(QPen(OUTLINE, 1.2))
    painter.setBrush(QBrush(WALL_FILL))
    for number in range(1, len(room.walls) + 1):
        painter.drawPolygon(_polygon(frame, room.outline(number)))
    for opening in room.openings:
        _plan_opening(painter, frame, room, opening)
    for wall in room.frames():
        # The length along the inner face, outside the wall; the wall's number in the middle.
        start, end = wall.point(0.0, wall.thickness), wall.point(wall.length, wall.thickness)
        out = wall.outward
        offset = QPointF(out[0], -out[1]) * (frame.scale * 220.0)
        _font(painter, 7)
        _dimension(painter, frame.point(*start), frame.point(*end), measure.size(wall.length), offset)
        middle = wall.point(wall.length / 2, wall.thickness / 2)
        _font(painter, 7.5, True)
        painter.setPen(TEXT)
        painter.drawText(QRectF(frame.point(*middle) - QPointF(40, 8), frame.point(*middle) + QPointF(40, 8)),
                         Qt.AlignmentFlag.AlignCenter, str(wall.number))


def _plan_opening(painter: QPainter, frame: _Frame, room: Room, opening: Opening) -> None:
    polygon = _polygon(frame, room.opening_rect(opening))
    if opening.kind in ("column", "boxout"):
        painter.setPen(QPen(OUTLINE, 1.0))
        painter.setBrush(QBrush(OBSTACLE_FILL, Qt.BrushStyle.BDiagPattern))
        painter.drawPolygon(polygon)
        return
    if opening.kind in MARKER_KINDS:
        wall = room.frame(opening.wall)
        centre = frame.point(*wall.point(opening.position, -60.0))
        painter.setPen(QPen(OUTLINE, 0.8))
        painter.setBrush(QBrush(MARKER_FILL[opening.kind]))
        painter.drawEllipse(centre, 6, 6)
        _font(painter, 5.5, True)
        painter.setPen(QColor("white") if opening.kind != "socket" else TEXT)
        painter.drawText(QRectF(centre - QPointF(6, 6), centre + QPointF(6, 6)), Qt.AlignmentFlag.AlignCenter,
                         marker_letter(opening.kind))
        return
    if opening.kind == "niche":
        painter.setPen(QPen(OUTLINE, 0.8, Qt.PenStyle.DashLine))
        painter.setBrush(QBrush(WALL_FACE))
        painter.drawPolygon(polygon)
        return
    painter.setPen(QPen(OUTLINE, 1.0))
    painter.setBrush(QBrush(OPENING_FILL if opening.kind == "window" else QColor("white")))
    painter.drawPolygon(polygon)
    wall = room.frame(opening.wall)
    start, end = opening.span()
    if opening.kind == "window":
        painter.setPen(QPen(OUTLINE, 0.8))
        for out in (wall.thickness * 0.4, wall.thickness * 0.6):
            painter.drawLine(frame.point(*wall.point(start, out)), frame.point(*wall.point(end, out)))
        return
    swing = room.door_swing(opening)
    path = QPainterPath(frame.point(*swing[1]))
    for x, y in swing[2:]:
        path.lineTo(frame.point(x, y))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(SWING, 0.9, Qt.PenStyle.DashLine))
    painter.drawPath(path)
    painter.setPen(QPen(SWING, 1.4))
    painter.drawLine(frame.point(*swing[0]), frame.point(*swing[-1]))


# --- wall elevations ------------------------------------------------------------------------
def elevation_units(room: Room, models: Iterable[dict[str, Any]], wall: int) -> list[tuple[dict[str, Any], Cabinet, float]]:
    """(model, spec, along of its carcass origin) of every unit standing against `wall`."""
    result = []
    for model, spec in _models(models):
        found = attachment(room, model, spec)
        if found is not None and found.wall == wall:
            result.append((model, spec, found.offset + spec.outer_left))
    return sorted(result, key=lambda item: item[2])


def run_units(run: FreeRun) -> list[tuple[dict[str, Any], Cabinet, float]]:
    """(model, spec, along of its carcass origin) of the units of an island or peninsula, from its left end as
    seen from its front."""
    import math
    a = math.radians(run.rotation)
    d = (math.cos(a), math.sin(a))
    first = run.units[0]
    origin = to_plan(first.model, -first.spec.outer_left, 0.0)
    result = []
    for unit in run.units:
        x, y = to_plan(unit.model, 0.0, 0.0)
        result.append((unit.model, unit.spec, (x - origin[0]) * d[0] + (y - origin[1]) * d[1]))
    return sorted(result, key=lambda item: item[2])


def run_extent(run: FreeRun) -> tuple[float, float, float, float]:
    units = run_units(run)
    length = max(along + spec.width + spec.outer_right for _, spec, along in units)
    height = max(spec.height + spec.worktop_thickness for _, spec, _ in units)
    return -320.0, length + 420.0, -360.0, height + 300.0


def paint_run_elevation(painter: QPainter, rect: QRectF, run: FreeRun, title: str = "",
                        px_per_mm: float | None = None) -> None:
    """K+: an island or a peninsula seen from its front: its units, fronts, decor panels, worktop and sizes."""
    u0, u1, v0, v1 = run_extent(run)
    top = 18 if title else 0
    frame = _Frame(QRectF(rect.left(), rect.top() + top, rect.width(), rect.height() - top), (u0, u1), (v0, v1),
                   px_per_mm)
    units = run_units(run)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    if title:
        _font(painter, 9, True)
        painter.setPen(TEXT)
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 16), Qt.AlignmentFlag.AlignLeft, title)
    length = u1 - 420.0
    painter.setPen(QPen(OUTLINE, 1.2))
    painter.drawLine(frame.point(-200, 0), frame.point(length + 200, 0))          # the floor
    for model, spec, along in units:
        _elevation_unit(painter, frame, model, spec, along)
    _font(painter, 7)
    _dimension(painter, frame.point(0, 0), frame.point(length, 0), measure.size(length), QPointF(0, frame.scale * 300))
    for model, spec, along in units:
        start, end = along - spec.outer_left, along + spec.width + spec.outer_right
        _dimension(painter, frame.point(start, 0), frame.point(end, 0), measure.size(end - start),
                   QPointF(0, frame.scale * 150))
    heights = sorted({round(spec.height + spec.worktop_thickness, 1) for _, spec, _ in units if spec.worktop_thickness})
    for index, value in enumerate(heights):
        x = length + 120 + 90 * index
        _dimension(painter, frame.point(x, 0), frame.point(x, value), measure.size(value), QPointF(0, 0))
    painter.restore()


def elevation_extent(room: Room, wall: int) -> tuple[float, float, float, float]:
    frame = room.frame(wall)
    return -320.0, frame.length + 420.0, -360.0, frame.height + 140.0


def paint_wall_elevation(painter: QPainter, rect: QRectF, room: Room, models: Iterable[dict[str, Any]], wall: int,
                         title: str = "", px_per_mm: float | None = None) -> None:
    wall_frame = room.frame(wall)
    u0, u1, v0, v1 = elevation_extent(room, wall)
    top = 18 if title else 0
    frame = _Frame(QRectF(rect.left(), rect.top() + top, rect.width(), rect.height() - top), (u0, u1), (v0, v1),
                   px_per_mm)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    if title:
        _font(painter, 9, True)
        painter.setPen(TEXT)
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 16), Qt.AlignmentFlag.AlignLeft, title)
    painter.setPen(QPen(OUTLINE, 1.2))
    painter.setBrush(QBrush(WALL_FACE))
    painter.drawRect(frame.rect(0, 0, wall_frame.length, wall_frame.height))
    if room.slopes:                      # stage BP4: what the sloped ceilings cut off this wall
        _elevation_slopes(painter, frame, room, wall)
    for opening in room.on_wall(wall):
        _elevation_opening(painter, frame, wall_frame.height, opening)
    units = elevation_units(room, models, wall)
    _elevation_neighbours(painter, frame, room, models, wall, {m.get("name") for m, _, _ in units})
    for model, spec, along in units:
        _elevation_unit(painter, frame, model, spec, along)
    _elevation_dimensions(painter, frame, room, wall, units)
    painter.restore()


def _elevation_slopes(painter: QPainter, frame: _Frame, room: Room, wall: int, steps: int = 60) -> None:
    """Stage BP4: the ceiling over the wall's inner face; above it (cut off by a slope) left white, the slope a line."""
    wall_frame = room.frame(wall)
    profile = []
    for k in range(steps + 1):
        along = wall_frame.length * k / steps
        x, y = wall_frame.point(along)
        profile.append((along, min(wall_frame.height, room.ceiling_at(x, y))))
    if all(z >= wall_frame.height - 1e-6 for _, z in profile):
        return
    cut = [frame.point(u, z) for u, z in profile] + [frame.point(wall_frame.length, wall_frame.height),
                                                     frame.point(0.0, wall_frame.height)]
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor("white")))
    painter.drawPolygon(QPolygonF(cut))
    painter.setPen(QPen(OUTLINE, 1.2))
    painter.drawPolyline(QPolygonF([frame.point(u, z) for u, z in profile]))


def _elevation_neighbours(painter: QPainter, frame: _Frame, room: Room, models: Iterable[dict[str, Any]], wall: int,
                          own: set) -> None:
    """Units of the other walls seen in the corners of this one (their side or an L corner's second arm)."""
    wall_frame = room.frame(wall)
    for model, spec in _models(models):
        if model.get("name") in own:
            continue
        points = [wall_frame.local(x, y) for polygon in footprint(model, spec) for x, y in polygon]
        if not points:
            continue
        a0, a1 = max(min(p[0] for p in points), 0.0), min(max(p[0] for p in points), wall_frame.length)
        o0, o1 = min(p[1] for p in points), max(p[1] for p in points)
        if a1 - a0 < 1 or o1 < -800 or o0 > -1:
            continue
        low, high = z_range(model, spec)
        painter.setPen(QPen(MUTED, 0.8, Qt.PenStyle.DashLine))
        painter.setBrush(QBrush(QColor(236, 211, 172, 120)))
        painter.drawRect(frame.rect(a0, low, a1 - a0, high - low))
        if spec.worktop_thickness:
            painter.setBrush(QBrush(WORKTOP_FILL))
            painter.drawRect(frame.rect(a0, high, a1 - a0, spec.worktop_thickness))


def _elevation_opening(painter: QPainter, frame: _Frame, height: float, opening: Opening) -> None:
    start, end = opening.span()
    low, high = opening.z_range(height)
    box = frame.rect(start, low, end - start, high - low)
    if opening.kind in MARKER_KINDS:
        centre = box.center()
        painter.setPen(QPen(OUTLINE, 0.8))
        painter.setBrush(QBrush(MARKER_FILL[opening.kind]))
        painter.drawEllipse(centre, 6, 6)
        _font(painter, 5.5, True)
        painter.setPen(QColor("white") if opening.kind != "socket" else TEXT)
        painter.drawText(QRectF(centre - QPointF(6, 6), centre + QPointF(6, 6)), Qt.AlignmentFlag.AlignCenter,
                         marker_letter(opening.kind))
        return
    if opening.kind in ("column", "boxout"):
        painter.setPen(QPen(OUTLINE, 1.0))
        painter.setBrush(QBrush(OBSTACLE_FILL, Qt.BrushStyle.BDiagPattern))
        painter.drawRect(box)
    elif opening.kind == "niche":
        painter.setPen(QPen(OUTLINE, 0.9, Qt.PenStyle.DashLine))
        painter.setBrush(QBrush(QColor("#e1e4e8")))
        painter.drawRect(box)
    elif opening.kind == "window":
        painter.setPen(QPen(OUTLINE, 1.0))
        painter.setBrush(QBrush(OPENING_FILL))
        painter.drawRect(box)
        painter.drawLine(QPointF(box.center().x(), box.top()), QPointF(box.center().x(), box.bottom()))
    else:
        painter.setPen(QPen(OUTLINE, 1.0))
        painter.setBrush(QBrush(QColor("white")))
        painter.drawRect(box)
        hinge_x = box.left() if opening.hinge == "left" else box.right()
        free_x = box.right() if opening.hinge == "left" else box.left()
        painter.setPen(QPen(SWING, 0.8, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(free_x, box.top()), QPointF(hinge_x, box.center().y()))
        painter.drawLine(QPointF(hinge_x, box.center().y()), QPointF(free_x, box.bottom()))
    _font(painter, 6.5)
    painter.setPen(MUTED)
    painter.drawText(box.adjusted(2, 2, -2, -2), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter,
                     opening.name)


def _elevation_unit(painter: QPainter, frame: _Frame, model: dict[str, Any], spec: Cabinet, along: float) -> None:
    z = float(model.get("placement", {}).get("z", 0.0))
    if not spec.is_gap:
        painter.setPen(QPen(OUTLINE, 1.0))
        painter.setBrush(QBrush(UNIT_FILL))
        painter.drawRect(frame.rect(along - spec.filler_left, z, spec.width + spec.filler_left + spec.filler_right,
                                    spec.height))
    for part in spec.parts():
        if part.group in ("front", "plinth") or part.role in ("filler_left", "filler_right", "filler_top",
                                                               "end_panel_left", "end_panel_right"):
            fill = QColor("#5b5f66") if part.group == "plinth" else FRONT_FILL
            painter.setPen(QPen(OUTLINE, 0.8))
            painter.setBrush(QBrush(fill))
            painter.drawRect(frame.rect(along + part.position[0], z + part.position[2], part.size[0], part.size[2]))
    for fitting in appliance_fittings(spec):
        (fx0, _, fz0), (fx1, _, fz1) = fitting.bounds()
        # Behind a furniture door, a decor panel or the cabinet doors under a sink: drawn as hidden lines.
        hidden = (fitting.key == "cutout::appliance" or (fitting.key.startswith("niche_") and spec.niche_door)
                  or (spec.is_gap and bool(spec.door_count)))
        painter.setPen(QPen(OUTLINE, 0.8, Qt.PenStyle.DashLine if hidden else Qt.PenStyle.SolidLine))
        painter.setBrush(Qt.BrushStyle.NoBrush if hidden else QBrush(QColor.fromRgbF(*fitting.tone) if fitting.tone
                                                                       else APPLIANCE_FILL))
        painter.drawRect(frame.rect(along + fx0, z + fz0, fx1 - fx0, fz1 - fz0))
        _font(painter, 6)
        dark = not hidden and bool(fitting.tone) and sum(fitting.tone) < 1.5     # light text on a dark appliance
        painter.setPen(QColor("#ffffff") if dark else TEXT)
        painter.drawText(frame.rect(along + fx0, z + fz0, fx1 - fx0, fz1 - fz0), Qt.AlignmentFlag.AlignCenter,
                         fitting.label.split(" (")[0])
    rects = [r for r in worktop_outline(spec) if r[4] == "X"]
    if rects:
        x0, x1 = min(r[0] for r in rects), max(r[1] for r in rects)
        painter.setPen(QPen(QColor("#5f5850"), 0.8))
        painter.setBrush(QBrush(WORKTOP_FILL))
        painter.drawRect(frame.rect(along + x0, z + spec.height, x1 - x0, spec.worktop_thickness))


def _elevation_dimensions(painter: QPainter, frame: _Frame, room: Room, wall: int,
                          units: list[tuple[dict[str, Any], Cabinet, float]]) -> None:
    wall_frame = room.frame(wall)
    _font(painter, 7)
    _dimension(painter, frame.point(0, 0), frame.point(wall_frame.length, 0), measure.size(wall_frame.length),
               QPointF(0, frame.scale * 300))
    floor = [(m, s, a) for m, s, a in units if row_of(m) == "floor"]
    for model, spec, along in floor:
        start, end = along - spec.outer_left, along + spec.width + spec.outer_right
        _dimension(painter, frame.point(start, 0), frame.point(end, 0), measure.size(end - start),
                   QPointF(0, frame.scale * 150))
    heights = set()
    for model, spec, _ in units:
        z = float(model.get("placement", {}).get("z", 0.0))
        if row_of(model) == "floor" and spec.worktop_thickness:
            heights.add(round(z + spec.height + spec.worktop_thickness, 1))
        elif row_of(model) == "wall":
            heights.add(round(z, 1))
    for opening in room.on_wall(wall, ("window",)):
        heights.add(round(opening.elevation, 1))
    for index, value in enumerate(sorted(heights)):
        x = wall_frame.length + 120 + 90 * index
        _dimension(painter, frame.point(x, 0), frame.point(x, value), measure.size(value), QPointF(0, 0))


__all__ = ["paint_room_plan", "paint_wall_elevation", "plan_extent", "elevation_extent", "elevation_units",
           "marker_letter", "opening_name", "paint_run_elevation", "run_extent", "run_units"]
