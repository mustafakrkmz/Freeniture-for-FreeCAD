"""Installation drawing views painted from the domain: the numbered plan and the fitter's wall elevations.

The wall elevation is the room drawing's elevation (``room_drawings``) with what a fitter needs on site added: the
installation numbers and production IDs, the chain and running dimensions of the floor and wall rows from the corner
the fitting starts at (closed to the wall length), the height ladder from the finished floor, the hanging rail with
its plug points and every service point with its height and distance (circled red when something is wrong there).
The numbers and dimensions come from ``services.installation``; nothing is worked out here.
"""
from typing import Any, Iterable

from mobilya import units as measure
from mobilya.ui.qt import QBrush, QColor, QPainter, QPen, QPointF, QRectF, Qt

from mobilya.domain.kitchen import FreeRun, to_plan
from mobilya.domain.room import Room
from mobilya.services.installation import Chain, Fitted, InstallPlan
from mobilya.ui.drawings import DIMENSION, MUTED, OUTLINE, TEXT, _dimension, _font, _Frame
from mobilya.ui.room_drawings import (
    WALL_FACE, _elevation_neighbours, _elevation_opening, _elevation_slopes, _elevation_unit, paint_room_plan,
    paint_run_elevation, plan_extent, run_extent, run_units,
)

RAIL = QColor("#b03a2e")
CONFLICT = QColor("#d0302a")
BALLOON_RADIUS = 7.0          # device px
CHAIN_GAP = 150.0             # mm below the floor (above the wall) for the chain row …
RUNNING_GAP = 330.0           # … the running row …
OVERALL_GAP = 640.0         # … and the wall's overall length
LADDER = 160.0                # mm right of the wall to the line of heights …
LADDER_ROOM = 1500.0          # … and the room for their names beside it


def balloon(painter: QPainter, centre: QPointF, number: int, code: str = "") -> None:
    """An installation number in a circle, the production ID under it."""
    painter.save()
    painter.setPen(QPen(DIMENSION, 1.2))
    painter.setBrush(QBrush(QColor("white")))
    painter.drawEllipse(centre, BALLOON_RADIUS, BALLOON_RADIUS)
    _font(painter, 6.5, True)
    painter.setPen(DIMENSION)
    box = QRectF(centre.x() - BALLOON_RADIUS, centre.y() - BALLOON_RADIUS, 2 * BALLOON_RADIUS, 2 * BALLOON_RADIUS)
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, str(number))
    if code:
        _font(painter, 5)
        metrics = painter.fontMetrics()
        width = metrics.horizontalAdvance(code) + 4
        under = QRectF(centre.x() - width / 2, centre.y() + BALLOON_RADIUS + 1, width, metrics.height())
        painter.fillRect(under, QColor(255, 255, 255, 220))
        painter.setPen(TEXT)
        painter.drawText(under, Qt.AlignmentFlag.AlignCenter, code)
    painter.restore()


# --- the wall elevation --------------------------------------------------------------------------------
def install_elevation_extent(room: Room, wall: int, plan: InstallPlan) -> tuple[float, float, float, float]:
    frame = room.frame(wall)
    own = plan.walls[wall]
    right = frame.length + LADDER + (LADDER_ROOM if own.levels else 0.0) + 60.0
    top = frame.height + (RUNNING_GAP + 160.0 if own.upper.has_units else 140.0)
    return -320.0, right, -(OVERALL_GAP + 120.0), top


def paint_install_elevation(painter: QPainter, rect: QRectF, room: Room, models: Iterable[dict[str, Any]], wall: int,
                            plan: InstallPlan, title: str = "", px_per_mm: float | None = None) -> None:
    models = list(models)
    wall_frame = room.frame(wall)
    own = plan.walls[wall]
    u0, u1, v0, v1 = install_elevation_extent(room, wall, plan)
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
    if room.slopes:
        _elevation_slopes(painter, frame, room, wall)
    for opening in room.on_wall(wall):
        _elevation_opening(painter, frame, wall_frame.height, opening)
    fitted = [f for f in plan.fitted if f.wall == wall]
    _elevation_neighbours(painter, frame, room, models, wall, {f.name for f in fitted})
    for unit in fitted:
        _elevation_unit(painter, frame, unit.model, unit.spec, unit.carcass[0])
    painter.setPen(QPen(OUTLINE, 2.0))                       # the finished floor, ±0
    painter.drawLine(frame.point(-250, 0), frame.point(wall_frame.length + 250, 0))
    _font(painter, 6.5, True)
    painter.setPen(TEXT)
    painter.drawText(QRectF(frame.point(-310, 0) - QPointF(0, 14), frame.point(-10, 0)),
                     Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, "±0")
    _rails(painter, frame, own.rails)
    _services(painter, frame, own.services)
    for unit in fitted:
        if unit.number:
            balloon(painter, _unit_centre(frame, unit), unit.number, unit.code)
    _font(painter, 6.5)
    _chain(painter, frame, own.floor, 0.0, -1)
    if own.upper.has_units:
        _chain(painter, frame, own.upper, wall_frame.height, 1)
    _font(painter, 7)
    closes = own.floor.closes and own.upper.closes
    text = measure.size(wall_frame.length) + (" ✓" if closes else f" ≠ Σ {measure.size(own.floor.total)}")
    _dimension(painter, frame.point(0, 0), frame.point(wall_frame.length, 0), text,
               QPointF(0, frame.scale * OVERALL_GAP))
    _ladder(painter, frame, wall_frame.length, own.levels)
    painter.restore()


def _unit_centre(frame: _Frame, unit: Fitted) -> QPointF:
    middle = (unit.carcass[0] + unit.carcass[1]) / 2
    if unit.group == "wall":
        return frame.point(middle, unit.z + unit.height * 0.5)
    plinth = float(unit.spec.plinth_height or 0.0)
    return frame.point(middle, unit.z + plinth + (min(unit.height, 900.0) - plinth) * 0.55)


def _chain(painter: QPainter, frame: _Frame, chain: Chain, base: float, direction: int) -> None:
    """The chain row (one dimension per unit, filler and gap) and the running row (distances from the corner) below
    the floor (``direction`` −1) or above the wall (+1)."""
    offset = QPointF(0, -direction * frame.scale * CHAIN_GAP)
    for segment in chain.segments:
        _dimension(painter, frame.point(segment.start, base), frame.point(segment.end, base),
                   measure.size(segment.width), offset)
    row = base + direction * RUNNING_GAP
    painter.setPen(QPen(DIMENSION, 0.8))
    painter.drawLine(frame.point(0, row), frame.point(chain.length, row))
    metrics = painter.fontMetrics()
    for mark in chain.marks:
        start, end = frame.point(mark, base + direction * (CHAIN_GAP + 40.0)), frame.point(mark, row)
        painter.setPen(QPen(DIMENSION, 0.6, Qt.PenStyle.DotLine))
        painter.drawLine(start, end)
        value = chain.running(mark)
        origin = abs(value) < 1e-6
        painter.setPen(QPen(DIMENSION, 1.0))
        painter.setBrush(QBrush(DIMENSION if origin else QColor("white")))
        painter.drawEllipse(end, 2.6 if origin else 1.8, 2.6 if origin else 1.8)
        text = measure.size(round(value, 1))
        width = metrics.horizontalAdvance(text) + 4
        painter.save()
        painter.translate(end)
        painter.rotate(-90)                 # x up the page: the value reads from the bottom up
        box = QRectF(-width - 4, -metrics.height() / 2, width, metrics.height()) if direction < 0 else \
            QRectF(4, -metrics.height() / 2, width, metrics.height())
        painter.fillRect(box, QColor(255, 255, 255, 230))
        painter.setPen(TEXT if not origin else DIMENSION)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()


def _rails(painter: QPainter, frame: _Frame, rails: Iterable[Any]) -> None:
    for rail in rails:
        painter.setPen(QPen(RAIL, 1.6, Qt.PenStyle.DashDotLine))
        painter.drawLine(frame.point(rail.start, rail.top), frame.point(rail.end, rail.top))
        painter.setPen(QPen(RAIL, 1.0))
        painter.setBrush(QBrush(QColor("white")))
        for plug in rail.plugs:
            centre = frame.point(plug, rail.top)
            painter.drawEllipse(centre, 3.0, 3.0)
            painter.drawLine(centre + QPointF(-2.1, -2.1), centre + QPointF(2.1, 2.1))
            painter.drawLine(centre + QPointF(-2.1, 2.1), centre + QPointF(2.1, -2.1))


def _services(painter: QPainter, frame: _Frame, points: Iterable[Any]) -> None:
    _font(painter, 5.5)
    metrics = painter.fontMetrics()
    for point in points:
        centre = frame.point(point.along, point.height)
        if point.problems:
            painter.setPen(QPen(CONFLICT, 1.6))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(centre, 10, 10)
        text = f"↑{measure.size(round(point.height))}  ↔{measure.size(round(point.running))}"
        box = QRectF(centre.x() + 9, centre.y() - metrics.height() / 2, metrics.horizontalAdvance(text) + 4,
                     metrics.height())
        painter.fillRect(box, QColor(255, 255, 255, 220))
        painter.setPen(CONFLICT if point.problems else TEXT)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


def _ladder(painter: QPainter, frame: _Frame, length: float, levels: Iterable[Any]) -> None:
    """Every height from the finished floor on one ordinate line right of the wall: a tick at each height, its value
    and name beside it (labels of heights close together are spread apart with a leader)."""
    levels = sorted(levels, key=lambda l: l.value)
    if not levels:
        return
    x = length + LADDER
    line = frame.point(x, 0)
    painter.setPen(QPen(DIMENSION, 1.0))
    painter.drawLine(line, frame.point(x, levels[-1].value))
    painter.setBrush(QBrush(DIMENSION))
    painter.drawEllipse(line, 2.6, 2.6)
    _font(painter, 6.5)
    metrics = painter.fontMetrics()
    step = metrics.height() + 1
    label_x = line.x() + 14
    room_px = frame.point(length + LADDER + LADDER_ROOM, 0).x() - label_x
    lowest = line.y() + metrics.height() / 2
    places = []
    for level in levels:                    # from the floor up: each label at its height or higher than the last
        y = min(frame.point(x, level.value).y(), lowest - step)
        places.append(y)
        lowest = y
    for level, y in zip(levels, places):
        tick = frame.point(x, level.value)
        colour = RAIL if level.key == "rail" else DIMENSION
        painter.setPen(QPen(MUTED, 0.6, Qt.PenStyle.DashLine))
        painter.drawLine(frame.point(length, level.value), tick)
        painter.setPen(QPen(colour, 1.0))
        painter.drawLine(tick + QPointF(-4, 0), tick + QPointF(4, 0))
        painter.drawLine(tick + QPointF(4, 0), QPointF(label_x - 2, y))
        text = metrics.elidedText(f"{measure.size(level.value)}  {level.name}", Qt.TextElideMode.ElideRight,
                                  int(max(room_px, 40)))
        box = QRectF(label_x, y - metrics.height() / 2, metrics.horizontalAdvance(text) + 4, metrics.height())
        painter.fillRect(box, QColor(255, 255, 255, 230))
        painter.setPen(colour if level.key == "rail" else TEXT)
        painter.drawText(box, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
    painter.setPen(TEXT)
    painter.drawText(QRectF(label_x, line.y() - metrics.height() / 2, 60, metrics.height()),
                     Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "±0")


# --- the numbered plan and the islands ----------------------------------------------------------------
def paint_install_plan(painter: QPainter, rect: QRectF, room: Room, models: Iterable[dict[str, Any]],
                       plan: InstallPlan, title: str = "", px_per_mm: float | None = None) -> None:
    """The room plan with every unit's installation number (floor units towards the front, wall units further
    back and to the right, so the two rows never cover each other)."""
    models = list(models)
    paint_room_plan(painter, rect, room, models, title, px_per_mm)
    x0, x1, y0, y1 = plan_extent(room, models)
    top = 18 if title else 0
    frame = _Frame(QRectF(rect.left(), rect.top() + top, rect.width(), rect.height() - top), (x0, x1), (y0, y1),
                   px_per_mm)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for unit in plan.numbered:
        spec = unit.spec
        shift = min(spec.width / 4, 150.0)
        if unit.group == "wall":
            local = (spec.width / 2 + shift, spec.depth * 0.5)
        else:
            local = (spec.width / 2 - shift, spec.depth * 0.5)
        balloon(painter, frame.point(*to_plan(unit.model, *local)), unit.number)
    painter.restore()


def paint_install_run(painter: QPainter, rect: QRectF, run: FreeRun, plan: InstallPlan, title: str = "",
                      px_per_mm: float | None = None) -> None:
    """An island or a peninsula seen from its front, with its installation numbers."""
    paint_run_elevation(painter, rect, run, title, px_per_mm)
    u0, u1, v0, v1 = run_extent(run)
    top = 18 if title else 0
    frame = _Frame(QRectF(rect.left(), rect.top() + top, rect.width(), rect.height() - top), (u0, u1), (v0, v1),
                   px_per_mm)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for model, spec, along in run_units(run):
        unit = plan.unit(model.get("name", ""))
        if unit is None or not unit.number:
            continue
        z = float(model.get("placement", {}).get("z", 0.0))
        plinth = float(spec.plinth_height or 0.0)
        balloon(painter, frame.point(along + spec.width / 2, z + plinth + (spec.height - plinth) * 0.55),
                unit.number, unit.code)
    painter.restore()


__all__ = ["balloon", "install_elevation_extent", "paint_install_elevation", "paint_install_plan",
           "paint_install_run"]
