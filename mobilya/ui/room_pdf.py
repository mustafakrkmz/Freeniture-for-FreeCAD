"""Room drawing PDF: the plan and one elevation per wall, A4 landscape at true standard scales.

Painted from the domain with QPainter like the other drawings, so it works with or without
FreeCAD. Every page has a title block; the notes list the walls and openings (plan) or the units
on the wall with their production IDs (elevations). The file is created exclusively.
"""
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from mobilya import units as measure      # stage F: "units" names the cabinets here
from mobilya.ui.qt import QColor, QFont, QMarginsF, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QRectF, Qt
from mobilya.ui.qt import font_points

from mobilya.domain.room import MARKER_KINDS, Room, opening_name
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.services.kitchen import appliance_rows
from mobilya.domain.kitchen import free_runs
from mobilya.ui.room_drawings import elevation_extent, elevation_units, paint_room_plan, paint_run_elevation, \
    paint_wall_elevation, plan_extent, run_extent, run_units

DPI = 96
PX_PER_MM = DPI / 25.4
PAGE_W, PAGE_H = 297.0, 210.0
MARGIN = 10.0
TITLE_H = 30.0
SCALES = (10, 20, 25, 50, 100, 200)


def _mm(value: float) -> float:
    return value * PX_PER_MM


def _border() -> QRectF:
    return QRectF(_mm(MARGIN), _mm(MARGIN), _mm(PAGE_W - 2 * MARGIN), _mm(PAGE_H - 2 * MARGIN))


def _area() -> QRectF:
    border = _border()
    return QRectF(border.left() + 6, border.top() + 6, border.width() - 12, border.height() - _mm(TITLE_H) - 14)


def choose_scale(span_u: float, span_v: float, area: QRectF) -> int:
    """The largest standard scale at which a view of span_u × span_v mm fits the area (with its title)."""
    for denominator in SCALES:
        k = PX_PER_MM / denominator
        if span_u * k <= area.width() and span_v * k + 18 <= area.height():
            return denominator
    return SCALES[-1]


def _font(painter: QPainter, size: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, size))
    font.setBold(bold)
    painter.setFont(font)


def _title_block(painter: QPainter, rect: QRectF, rows: list[tuple[str, str]]) -> None:
    painter.save()
    painter.setPen(QPen(QColor("#263445"), 1.2))
    painter.drawRect(rect)
    row_h = rect.height() / len(rows)
    key_w = rect.width() * 0.28
    for index, (key, value) in enumerate(rows):
        top = rect.top() + index * row_h
        if index:
            painter.drawLine(int(rect.left()), int(top), int(rect.right()), int(top))
        _font(painter, 7)
        painter.setPen(QColor("#697b8f"))
        painter.drawText(QRectF(rect.left() + 4, top, key_w - 6, row_h), Qt.AlignmentFlag.AlignVCenter, key)
        _font(painter, 10 if index == 0 else 8.5, index == 0)
        painter.setPen(QColor("#263445"))
        painter.drawText(QRectF(rect.left() + key_w, top, rect.width() - key_w - 4, row_h),
                         Qt.AlignmentFlag.AlignVCenter, value)
    painter.drawLine(int(rect.left() + key_w - 2), int(rect.top()), int(rect.left() + key_w - 2), int(rect.bottom()))
    painter.restore()


def _plan_notes(room: Room | None, models: list[dict[str, Any]], types: Any = None) -> list[str]:
    notes = []
    if room is not None:
        walls = ", ".join(tr("wall {number} {length} mm", number=f.number, length=measure.size(f.length)) for f in room.frames())
        notes.append(tr("Walls: {walls}; height {height} mm.", walls=walls, height=measure.size(room.height)))
        markers: dict[str, list[str]] = {}
        for opening in room.openings:
            if opening.kind in MARKER_KINDS:
                # K+: the service points of one kind on one line, so a room with many stays readable.
                markers.setdefault(opening.kind, []).append(tr(
                    "wall {wall} {position}/{height}", wall=opening.wall, position=measure.size(opening.position),
                    height=measure.size(opening.elevation)))
            else:
                notes.append(tr("{name}: wall {wall}, {position} mm from its start, {width} mm wide.",
                                name=opening.name, wall=opening.wall, position=measure.size(opening.position),
                                width=measure.size(opening.width)))
        for kind, places in markers.items():
            notes.append(tr("{kind} (from the start of the wall / height, mm): {places}.", kind=opening_name(kind),
                            places=", ".join(places)))
    appliances = appliance_rows(models, types) if types else appliance_rows(models)
    if appliances:
        notes.append(tr("Appliances (grey): {names}.", names=", ".join(dict.fromkeys(r.appliance for r in appliances))))
    return notes


def _elevation_notes(room: Room, models: list[dict[str, Any]], wall: int, units: dict[str, str]) -> list[str]:
    notes = []
    for model, spec, along in elevation_units(room, models, wall):
        code = units.get(model.get("name", ""), "")
        name = model.get("label") or model.get("name", "")
        notes.append(tr("{name}{code}: {width} mm, {start} mm from the start of the wall.", name=name,
                        code=f" ({code})" if code else "", width=measure.size(spec.width),
                        start=measure.size(along - spec.outer_left)))
    for opening in room.on_wall(wall):
        if opening.kind == "window":
            notes.append(tr("{name}: {width} × {height} mm, sill {sill} mm.", name=opening.name,
                            width=measure.size(opening.width), height=measure.size(opening.height),
                            sill=measure.size(opening.elevation)))
    return notes


def _run_notes(run: Any, units: dict[str, str]) -> list[str]:
    """K+: the units of an island or peninsula with their IDs, and its seating side."""
    notes = []
    for model, spec, along in run_units(run):
        code = units.get(model.get("name", ""), "")
        name = model.get("label") or model.get("name", "")
        notes.append(tr("{name}{code}: {width} mm, {start} mm from its left end.", name=name,
                        code=f" ({code})" if code else "", width=measure.size(spec.width),
                        start=measure.size(along - spec.outer_left)))
    seats = max(u.spec.worktop_back_overhang for u in run.units)
    if seats:
        notes.append(tr("Seating side: the worktop reaches {overhang} mm beyond the back.",
                        overhang=measure.size(seats)))
    return notes


def _page(painter: QPainter, title: str, project: str, content: str, denominator: int, page: int, pages: int,
          notes: list[str], draw) -> None:
    border = _border()
    painter.setPen(QPen(QColor("#263445"), 1.6))
    painter.drawRect(border)
    draw(_area(), PX_PER_MM / denominator)
    block = QRectF(border.right() - _mm(115), border.bottom() - _mm(TITLE_H), _mm(115), _mm(TITLE_H))
    _title_block(painter, block, [(tr("Drawing"), title), (tr("Project"), project or tr("Furniture project")),
                                  (tr("Content"), content),
                                  (tr("Scale"), f"1:{denominator}   ·   {tr('dimensions in mm')}"),
                                  (tr("Date / Page"), f"{datetime.now():%d.%m.%Y}   ·   {page}/{pages}")])
    _font(painter, 7)
    painter.setPen(QColor("#263445"))
    box = QRectF(border.left() + 8, block.top(), block.left() - border.left() - 20, block.height())
    text = tr("Notes:") + "\n" + "\n".join("• " + n for n in notes[:9])
    painter.drawText(box, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, text)


def write_room_pdf(room: Room | None, models: Iterable[dict[str, Any]], target: Path, project: str = "",
                   units: dict[str, str] | None = None, types: Any = None) -> str:
    """The plan and an elevation of every wall that has units or openings; returns the path."""
    models = list(models)
    units = units or {}
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if room is None and not models:
        raise FurnitureError(tr("There is no room or cabinet to draw."))
    walls = [] if room is None else [n for n in range(1, len(room.walls) + 1)
                                     if room.on_wall(n) or elevation_units(room, models, n)]
    runs = free_runs(room, models) if room is not None else []          # K+: islands and peninsulas
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Room drawing — {project}", project=project) if project else tr("Room drawing"))
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        pages = 1 + len(walls) + len(runs)
        try:
            x0, x1, y0, y1 = plan_extent(room, models)
            denominator = choose_scale(x1 - x0, y1 - y0, _area())
            _page(painter, tr("Room drawing"), project, tr("Plan (seen from above)"), denominator, 1, pages,
                  _plan_notes(room, models, types),
                  lambda area, k: paint_room_plan(painter, area, room, models, tr("Plan (seen from above)"), k))
            for index, wall in enumerate(walls, 2):
                writer.newPage()
                u0, u1, v0, v1 = elevation_extent(room, wall)
                denominator = choose_scale(u1 - u0, v1 - v0, _area())
                title = tr("Wall {number} seen from the room", number=wall)
                _page(painter, tr("Room drawing"), project, title, denominator, index, pages,
                      _elevation_notes(room, models, wall, units),
                      lambda area, k, w=wall, t=title: paint_wall_elevation(painter, area, room, models, w, t, k))
            for index, run in enumerate(runs, 2 + len(walls)):
                writer.newPage()
                u0, u1, v0, v1 = run_extent(run)
                denominator = choose_scale(u1 - u0, v1 - v0, _area())
                title = tr("Island seen from the front") if run.kind == "island" else \
                    tr("Peninsula seen from the front")
                _page(painter, tr("Room drawing"), project, title, denominator, index, pages,
                      _run_notes(run, units),
                      lambda area, k, r=run, t=title: paint_run_elevation(painter, area, r, t, k))
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)
