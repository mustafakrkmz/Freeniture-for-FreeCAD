"""Installation drawing PDF (montaj resmi): the fitter's sheet, the numbered plan and one elevation per wall.

A4 landscape at true standard scales, painted from the domain with QPainter like the room drawing PDF, so it works
with or without FreeCAD; the same frame and title block (``room_pdf``). Page 1 is the installation sheet: the order
of work, what to check, the heights from the finished floor, what to take to the site and the units in installation
order with the warnings. Then the plan with the numbers, every wall with units, every island and peninsula. The
file is created exclusively (``pdf_files``). A project without a room gets one sentence instead (``needs_room``).
"""
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from mobilya import i18n
from mobilya import units as measure
from mobilya.ui.qt import QColor, QMarginsF, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QRectF, Qt

from mobilya.domain.kitchen import free_runs
from mobilya.domain.room import Room
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.installation import HANGER_RAIL_DROP, InstallPlan, install_plan
from mobilya.ui.installation_drawings import (
    install_elevation_extent, paint_install_elevation, paint_install_plan, paint_install_run,
)
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.ui.room_drawings import plan_extent, run_extent
from mobilya.ui.room_pdf import DPI, TITLE_H, _area, _border, _font, _mm, _page, _title_block, choose_scale

INK = QColor("#263445")
WARN = QColor("#b3261e")
HEAD = QColor("#205d90")
MUTED_INK = QColor("#697b8f")


class _Flow:
    """Text flowing down a column: headings, wrapped paragraphs; stops (and says so) at the column's foot."""

    def __init__(self, painter: QPainter, rect: QRectF):
        self.painter, self.rect, self.y = painter, rect, rect.top()
        self.full = False

    def _box(self, text: str, indent: float = 0.0) -> QRectF:
        flags = int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap)
        return self.painter.boundingRect(QRectF(self.rect.left() + indent, self.y, self.rect.width() - indent, 10000),
                                         flags, text)

    def heading(self, text: str) -> None:
        if self.full:
            return
        self.y += 4 if self.y > self.rect.top() else 0
        _font(self.painter, 8.5, True)
        box = self._box(text)
        if box.bottom() > self.rect.bottom():
            self.full = True
            return
        self.painter.setPen(HEAD)
        self.painter.drawText(box, Qt.AlignmentFlag.AlignLeft, text)
        self.y = box.bottom() + 1
        self.painter.setPen(QPen(HEAD, 0.8))
        self.painter.drawLine(int(self.rect.left()), int(self.y), int(self.rect.right()), int(self.y))
        self.y += 3

    def item(self, text: str, mark: str = "•", colour: QColor = INK, size: float = 7.0) -> bool:
        if self.full:
            return False
        _font(self.painter, size)
        indent = self.painter.fontMetrics().horizontalAdvance(mark + "  ")
        box = self._box(text, indent)
        if box.bottom() > self.rect.bottom():
            self.full = True
            return False
        self.painter.setPen(colour)
        self.painter.drawText(QRectF(self.rect.left(), self.y, indent, box.height()), Qt.AlignmentFlag.AlignLeft, mark)
        self.painter.drawText(box, int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap), text)
        self.y = box.bottom() + 1.5
        return True

    def items(self, texts: list[str], numbered: bool = False, colour: QColor = INK) -> None:
        for index, text in enumerate(texts):
            if not self.item(text, f"{index + 1}." if numbered else "•", colour):
                rest = len(texts) - index
                self.full = False
                _font(self.painter, 6.5)
                self.painter.setPen(MUTED_INK)
                self.painter.drawText(QRectF(self.rect.left(), self.rect.bottom() - 10, self.rect.width(), 10),
                                      Qt.AlignmentFlag.AlignLeft, tr("… and {count} more", count=rest))
                self.full = True
                return


def _from_corner(plan: InstallPlan, unit: Any) -> float:
    chain = plan.walls[unit.wall].floor
    return min(chain.running(unit.start), chain.running(unit.end))


def unit_rows(plan: InstallPlan) -> list[tuple[int, str]]:
    rows = []
    for unit in plan.numbered:
        head = f"{unit.code}  {unit.label}" if unit.code else unit.label
        if unit.wall is None:
            where = tr("island or peninsula, {width} mm wide", width=measure.size(unit.spec.width))
        else:
            where = tr("wall {wall}, {distance} mm from the corner, {width} mm wide", wall=unit.wall,
                       distance=measure.size(round(_from_corner(plan, unit), 1)), width=measure.size(unit.spec.width))
        rows.append((unit.number, f"{head} — {where}"))
    return rows


def _levels(plan: InstallPlan) -> list[str]:
    seen: dict[tuple[str, float], str] = {}
    for wall in plan.walls.values():
        for level in wall.levels:
            seen.setdefault((level.key, level.value), level.name)
    order = sorted(seen, key=lambda k: k[1])
    return [f"{seen[k]}: {measure.size(k[1])} mm" for k in order]


def _supplies(plan: InstallPlan) -> list[str]:
    rows = []
    for supply in plan.supplies:
        quantity = i18n.number(supply.quantity)
        text = f"{quantity} {supply.unit}  {supply.name}" + (f" ({supply.note})" if supply.note else "")
        rows.append(text + (" *" if supply.source == "standard" else ""))
    return rows


def paint_sheet(painter: QPainter, area: QRectF, plan: InstallPlan) -> None:
    """Page 1: the installation sheet in three columns."""
    gap = 14
    width = (area.width() - 2 * gap) / 3
    columns = [QRectF(area.left() + i * (width + gap), area.top(), width, area.height()) for i in range(3)]
    first = _Flow(painter, columns[0])
    first.heading(tr("Order of work"))
    first.items(plan.steps, numbered=True)
    first.heading(tr("Check before fitting"))
    first.items(plan.checks)
    second = _Flow(painter, columns[1])
    second.heading(tr("Heights from the finished floor"))
    second.items(_levels(plan))
    second.heading(tr("For the installation"))
    second.items(_supplies(plan))
    if any(s.source == "standard" for s in plan.supplies):
        second.item(tr("* Hanging standard: the rail's top edge {drop} mm under the top of the wall units; check it "
                       "against the hanger's datasheet.", drop=measure.size(HANGER_RAIL_DROP)), "", MUTED_INK, 6.5)
    third = _Flow(painter, columns[2])
    third.heading(tr("Units in installation order"))
    for number, text in unit_rows(plan):
        if not third.item(text, f"{number}."):
            break
    if plan.warnings:
        third.heading(tr("Warnings"))
        third.items(plan.warnings, colour=WARN)


def _wall_notes(plan: InstallPlan, wall: int) -> list[str]:
    own = plan.walls[wall]
    notes = [tr("Running dimensions from the left end of the wall (0); they close to its length {length} mm.",
                length=measure.size(own.length)) if own.origin == "start" else
             tr("Running dimensions from the right end of the wall (0); they close to its length {length} mm.",
                length=measure.size(own.length))]
    if own.rails:
        tops = ", ".join(measure.size(t) for t in sorted({r.top for r in own.rails}))
        plugs = "  |  ".join(" · ".join(measure.size(round(own.floor.running(p))) for p in
                                        sorted(r.plugs, key=own.floor.running)) for r in own.rails)
        notes.append(tr("Hanging rail (red), top edge {height} mm; plugs from the corner: {plugs}.", height=tops,
                        plugs=plugs))
    if own.services:
        points = ", ".join(f"{p.name} {measure.size(round(p.running))}/{measure.size(round(p.height))}" +
                           (" (" + tr("behind {unit}", unit=p.behind) + ")" if p.behind else "") for p in own.services)
        notes.append(tr("Service points (from the corner / height, mm): {points}.", points=points))
    notes += [problem for point in own.services for problem in point.problems]
    return notes


def _plan_notes(plan: InstallPlan) -> list[str]:
    notes = [tr("The numbers are the installation order: tall units, base units, then wall units (dashed), each "
                "from the corner outward.")]
    notes += plan.footing
    if plan.warnings:
        notes.append(tr("Warnings: {count}; see the installation sheet.", count=len(plan.warnings)))
    return notes


def write_installation_pdf(room: Room | None, models: Iterable[dict[str, Any]], target: Path, project: str = "",
                           units: dict[str, str] | None = None, types: Any = None) -> str:
    """The installation sheet, the numbered plan, every wall with units and every island; returns the path."""
    models = list(models)
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    plan = install_plan(room, models, units or {})          # a project without a room: one sentence, no file
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    walls = sorted(plan.walls)
    runs = [run for run in free_runs(room, models) if any(plan.unit(u.name) and plan.unit(u.name).number
                                                          for u in run.units)]
    title = tr("Installation drawing")
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Installation drawing — {project}", project=project) if project else title)
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        pages = 2 + len(walls) + len(runs)
        try:
            _sheet_page(painter, plan, project, pages)
            writer.newPage()
            x0, x1, y0, y1 = plan_extent(room, models)
            denominator = choose_scale(x1 - x0, y1 - y0, _area())
            heading = tr("Plan with the installation numbers")
            _page(painter, title, project, heading, denominator, 2, pages, _plan_notes(plan),
                  lambda area, k: paint_install_plan(painter, area, room, models, plan, heading, k))
            for index, wall in enumerate(walls, 3):
                writer.newPage()
                u0, u1, v0, v1 = install_elevation_extent(room, wall, plan)
                denominator = choose_scale(u1 - u0, v1 - v0, _area())
                heading = tr("Wall {number}: installation", number=wall)
                _page(painter, title, project, heading, denominator, index, pages, _wall_notes(plan, wall),
                      lambda area, k, w=wall, t=heading: paint_install_elevation(painter, area, room, models, w, plan,
                                                                                 t, k))
            for index, run in enumerate(runs, 3 + len(walls)):
                writer.newPage()
                u0, u1, v0, v1 = run_extent(run)
                denominator = choose_scale(u1 - u0, v1 - v0, _area())
                heading = tr("Island seen from the front") if run.kind == "island" else \
                    tr("Peninsula seen from the front")
                _page(painter, title, project, heading, denominator, index, pages, plan.footing,
                      lambda area, k, r=run, t=heading: paint_install_run(painter, area, r, plan, t, k))
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)


def _sheet_page(painter: QPainter, plan: InstallPlan, project: str, pages: int) -> None:
    border = _border()
    painter.setPen(QPen(INK, 1.6))
    painter.drawRect(border)
    block = QRectF(border.right() - _mm(115), border.bottom() - _mm(TITLE_H), _mm(115), _mm(TITLE_H))
    area = QRectF(border.left() + 10, border.top() + 10, border.width() - 20, block.top() - border.top() - 16)
    paint_sheet(painter, area, plan)
    _title_block(painter, block, [(tr("Drawing"), tr("Installation drawing")),
                                  (tr("Project"), project or tr("Furniture project")),
                                  (tr("Content"), tr("Installation sheet")),
                                  (tr("Scale"), tr("dimensions in mm")),
                                  (tr("Date / Page"), f"{datetime.now():%d.%m.%Y}   ·   1/{pages}")])
    _font(painter, 7)
    painter.setPen(INK)
    box = QRectF(border.left() + 8, block.top(), block.left() - border.left() - 20, block.height())
    painter.drawText(box, int(Qt.AlignmentFlag.AlignBottom) | int(Qt.TextFlag.TextWordWrap),
                     tr("Heights are from the finished floor at its highest point; running dimensions from the corner "
                        "marked 0 on every wall. Check every wall before fitting."))


__all__ = ["write_installation_pdf", "paint_sheet", "unit_rows"]
