"""Exploded view PDF: one A4 landscape page per cabinet, and one per kind of drawer.

Each page shows the cabinet pulled apart (an isometric picture made by the drawing sheets' own pictorial engine) with a
numbered balloon on every part, the parts list (number, production ID, name, cut size, material), the assembly order
with the joints of each step, and the title block of the technical drawing. The numbers are the exploded view's own
(``services.exploded``): stable with the parts' production IDs, the same as in the 3D view.

October 2026: on the cabinet's page every drawer is one balloon and one line (D1, D2, …: its front and box together,
their holes left out); each kind of drawer (the same box) follows on a page of its own, pulled apart with its parts'
numbers, holes and assembly.
"""
from dataclasses import dataclass, field, replace
from datetime import datetime
import math
from pathlib import Path

from mobilya.domain.material_names import shown as material_label
from mobilya import units
from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.exploded import (
    HOLE_COLORS, Drawer, ExplodeSettings, assembly_steps, circle, drawer_kinds, drawer_steps, drawers, explode,
    explode_drawer, exploded_holes, fitting_offsets,
)
from mobilya.services.pictorial import (
    CABINET_COLORS, FITTING_COLORS, Camera, _hex, box, cabinet_direction, cylinder, frustum, picture,
)
from mobilya.ui.drawing_pdf import DPI, PADDING_PX, PX_PER_MM, TITLE_H, _border, _title_block
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.ui.pictorial_paint import paint_pictorial
from mobilya.ui.qt import (
    QBrush, QColor, QFont, QMarginsF, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QPointF, QRectF,
    Qt, font_points,
)

TEXT = QColor("#263445")
MUTED = QColor("#697b8f")
BALLOON = QColor("#205d90")
TABLE_W = 112.0               # mm: the parts list on the right
BLOCK_W = 112.0               # mm: the title block (bottom right)
BALLOON_MM = 2.6              # radius of a number balloon
LEADER_MM = 9.0               # how far a balloon stands out from its part
HIGHLIGHT = ("#9fcdf5", "#5b9bd5")          # the part chosen in the tab
HOLE_MIN_MM = 1.2             # the smallest hole on the paper (its shape stays, seen at an angle)


@dataclass(frozen=True)
class ExplodedSheet:
    label: str
    cabinet: Cabinet
    code: str = ""                                  # the cabinet's production ID, e.g. "M1-D3"
    settings: ExplodeSettings = field(default_factory=ExplodeSettings)
    elevation: float = 0.0
    holes: bool = True                              # draw the holes of the drilling plan on the parts
    grouped: bool = True                            # every drawer one balloon and one line (D1, D2, …)
    drawers: tuple = ()                             # a drawer page: the drawers alike it shows (Drawer, …)

    @classmethod
    def of(cls, model: dict, code: str = "", settings: ExplodeSettings | None = None,
           holes: bool = True) -> "ExplodedSheet":
        """The page of a cabinet of the project: its stored settings unless ``settings`` is given (the tab's values
        not applied yet)."""
        if settings is None:
            settings = ExplodeSettings.read(model.get("explode", ""))
        return cls(model.get("label", model["name"]), Cabinet.of(model["parameters"]), code, settings,
                   float(model.get("placement", {}).get("z", 0.0)), holes)


def _mm(value: float) -> float:
    return value * PX_PER_MM


def pages_of(sheets: list[ExplodedSheet]) -> list[ExplodedSheet]:
    """Every cabinet's page followed by a page for each kind of its drawers (when the drawers are grouped)."""
    pages = []
    for sheet in sheets:
        pages.append(sheet)
        if sheet.grouped and not sheet.drawers:
            pages += [replace(sheet, drawers=tuple(kind)) for kind in drawer_kinds(sheet.cabinet)]
    return pages


def drawer_page_title(sheet: ExplodedSheet) -> str:
    names = ", ".join(d.name for d in sheet.drawers)
    if len(sheet.drawers) > 1:
        return tr("{names} ({count} alike)", names=names, count=len(sheet.drawers))
    return names


@dataclass(frozen=True)
class Mark:
    """A balloon: its text (a part number, or a drawer's mark) and the point it stands for."""
    text: str
    centre: tuple


def page_parts(sheet: ExplodedSheet) -> tuple[list, list[Mark], list[tuple[str, ...]]]:
    """(the parts drawn, the balloons, the rows of the parts list) of a cabinet page or a drawer page."""
    parts = explode(sheet.cabinet, sheet.settings, sheet.code)
    if sheet.drawers:
        numbers = {p.role: p.number for p in parts}
        parts = explode_drawer(sheet.cabinet, sheet.drawers[0], numbers, sheet.code)
        return parts, [Mark(str(p.number), p.centre) for p in parts], [_row(p) for p in parts]
    found: list[Drawer] = drawers(sheet.cabinet) if sheet.grouped else []
    inside = {role: drawer for drawer in found for role in drawer.roles}
    marks = [Mark(str(p.number), p.centre) for p in parts if p.role not in inside]
    rows = [_row(p) for p in parts if p.role not in inside]
    for drawer in found:
        members = [p for p in parts if p.role in drawer.roles]
        low = tuple(min(p.low[i] for p in members) for i in range(3))
        high = tuple(max(p.high[i] for p in members) for i in range(3))
        marks.append(Mark(drawer.mark, tuple((a + b) / 2 for a, b in zip(low, high))))
        face = next((p for p in members if p.group == "front"), members[0])
        rows.append((drawer.mark, face.part_id, tr("{drawer}: {count} parts, on its own page", drawer=drawer.name,
                                                   count=len(members)),
                     " × ".join(units.size(v) for v in face.size[:2]) + f" × {face.size[2]:g}", material_label(face.material)))
    return parts, marks, rows


def _row(part) -> tuple[str, ...]:
    return (str(part.number), part.part_id, part.name,
            " × ".join(units.size(v) for v in part.size[:2]) + f" × {part.size[2]:g}", material_label(part.material))


def sheet_layout() -> dict[str, QRectF]:
    border = _border()
    inner = border.adjusted(PADDING_PX, PADDING_PX, -PADDING_PX, -PADDING_PX)
    block = QRectF(inner.right() - _mm(BLOCK_W), inner.bottom() - _mm(TITLE_H), _mm(BLOCK_W), _mm(TITLE_H))
    table = QRectF(inner.right() - _mm(TABLE_W), inner.top(), _mm(TABLE_W), block.top() - inner.top() - PADDING_PX)
    steps = QRectF(inner.left(), block.top(), block.left() - inner.left() - 2 * PADDING_PX, block.height())
    view = QRectF(inner.left(), inner.top(), table.left() - inner.left() - 2 * PADDING_PX,
                  steps.top() - inner.top() - PADDING_PX)
    return {"border": border, "view": view, "table": table, "steps": steps, "block": block}


def exploded_solids(sheet: ExplodedSheet, parts, highlight: str = "") -> list:
    """The parts where the exploded view puts them, with their handles, latches and legs (``highlight``: a part's
    role drawn in the selection colour)."""
    from mobilya.domain.fittings import fittings
    solids = []
    by_role = {p.role: p for p in sheet.cabinet.parts()}
    shown = {p.role for p in parts}
    for part in parts:
        board = by_role[part.role]
        group = "metal" if board.bought else part.group          # November 2026: a bought metal drawer side
        colours = HIGHLIGHT if part.role == highlight else CABINET_COLORS.get(group, ("#e0ddd6", "#c8c4bb"))
        face, edge = (_hex(c) for c in colours)
        if board.shape or board.bends or board.arc is not None:     # November 2026: shaped, bent: as it is
            from mobilya.services.pictorial import part_solids
            solids += part_solids(board, face, edge, part.role, part.offset)
            continue
        axis = "XYZ".index(board.thickness_axis)
        solids.append(box(part.low, part.high, face, edge, axis, part.role))
    offsets = fitting_offsets(sheet.cabinet, parts, sheet.elevation)
    for fitting in fittings(sheet.cabinet, sheet.elevation):
        if sheet.drawers and fitting.host not in shown:
            continue                    # a drawer's page: its handle only
        offset = offsets.get(fitting.key, (0.0, 0.0, 0.0))
        color = tuple(fitting.tone) if fitting.tone else _hex(FITTING_COLORS.get(fitting.kind, "#4a4f57"))
        for index, solid in enumerate(s for whole in fitting.solids for s in whole.simple()):
            key = f"{fitting.key}:{index}"
            origin = tuple(o + d for o, d in zip(solid.origin, offset))
            if solid.kind == "box":
                solids.append(box(origin, tuple(o + s for o, s in zip(origin, solid.size)), color, key=key))
            else:
                solids.append(cylinder(origin, solid.direction, solid.size[0], solid.size[1], color, key))
    return solids


def _font(painter: QPainter, points: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, points))
    font.setBold(bold)
    painter.setFont(font)


def _mapper(camera: Camera, bounds, drawn: QRectF):
    """3D (cabinet mm) -> the point on the painted picture."""
    x0, y0, x1, _ = bounds
    scale = drawn.width() / max(x1 - x0, 1e-6)

    def point(p) -> QPointF:
        u, v = camera.project(p)
        return QPointF(drawn.left() + (u - x0) * scale, drawn.bottom() - (v - y0) * scale)
    return point


def hole_solids(holes, camera: Camera, least: float = 0.0) -> list:
    """The mouth of every hole turned towards the viewer as a thin disc just off its face, in its family's colour:
    painted with the parts in depth order, so a part in front hides it. ``least``: the smallest diameter drawn (mm of
    the model), so a small hole stays visible on a small picture."""
    solids = []
    for index, hole in enumerate(holes):
        mouth = tuple(-c for c in hole.direction)
        if sum(m * v for m, v in zip(mouth, camera.view)) <= 1e-3:
            continue                    # its face looks away
        diameter = max(hole.diameter, least)
        lift = max(0.3, diameter * 0.04)
        low = tuple(c + m * lift for c, m in zip(hole.centre, mouth))
        high = tuple(c + m * 2 * lift for c, m in zip(hole.centre, mouth))
        colour = _hex(HOLE_COLORS.get(hole.family, HOLE_COLORS["other"]))
        solids.append(frustum(circle(low, hole.direction, diameter), circle(high, hole.direction, diameter), colour,
                              True, f"hole:{index}"))
    return solids


def paint_exploded(painter: QPainter, rect: QRectF, sheet: ExplodedSheet, highlight: str = "",
                   balloons: bool = True, title: str = "", note: str = "") -> dict:
    """The exploded picture of one cabinet in ``rect``: parts, fittings, holes (when the sheet asks for them) and the
    numbered balloons. The PDF page and the tab of the outputs both paint it."""
    parts, marks, rows = page_parts(sheet)
    direction = cabinet_direction(sheet.cabinet)
    camera = Camera(direction)
    margin = _mm(LEADER_MM + BALLOON_MM * 2) if balloons else 0.0
    frame = rect.adjusted(margin, 0, -margin, -margin)
    # A drawer's holes are drawn on its own page; on the cabinet's page it is one piece.
    inside = {role for drawer in (drawers(sheet.cabinet) if sheet.grouped and not sheet.drawers else ())
              for role in drawer.roles}
    holes = exploded_holes(sheet.cabinet, [p for p in parts if p.role not in inside], sheet.elevation) \
        if sheet.holes else []
    discs = []
    if holes:
        # The model mm one paper mm stands for (the picture fits the frame), for the smallest hole that shows.
        span = max(max(p.high[i] for p in parts) - min(p.low[i] for p in parts) for i in range(3)) * 1.45
        least = HOLE_MIN_MM * span / max(min(frame.width(), frame.height()) / PX_PER_MM, 1.0)
        discs = hole_solids(holes, camera, least)
    image = picture(exploded_solids(sheet, parts, highlight) + discs, direction)
    drawn = paint_pictorial(painter, frame, image, title, note)
    point = _mapper(camera, image.bounds, drawn)
    placed = _balloons(painter, marks, point, drawn) if balloons else []
    return {"parts": parts, "picture": drawn, "balloons": placed, "holes": len(holes), "holes_shown": len(discs),
            "marks": marks, "rows": rows}


def _balloons(painter: QPainter, marks: list[Mark], point, drawn: QRectF) -> list[QRectF]:
    """A numbered balloon on a leader line from the middle of every part (or drawer), pointing away from the picture's
    centre."""
    middle = drawn.center()
    radius = _mm(BALLOON_MM)
    placed = []
    _font(painter, 6.5, True)
    for mark in marks:
        anchor = point(mark.centre)
        dx, dy = anchor.x() - middle.x(), anchor.y() - middle.y()
        length = math.hypot(dx, dy) or 1.0
        reach = _mm(LEADER_MM)
        centre = QPointF(anchor.x() + dx / length * reach, anchor.y() + dy / length * reach)
        painter.setPen(QPen(BALLOON, 0.7))
        painter.drawLine(anchor, centre)
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawEllipse(centre, radius, radius)
        painter.setPen(TEXT)
        circle = QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius)
        painter.drawText(circle, Qt.AlignmentFlag.AlignCenter, mark.text)
        placed.append(circle)
    return placed


def _table(painter: QPainter, rect: QRectF, rows: list[tuple[str, ...]]) -> None:
    """No · ID · part · cut size (L × W × T) · material, in the largest size that fits."""
    headers = (tr("No"), tr("Part ID"), tr("Part"), tr("Size (L × W × T)"), tr("Material"))
    shares = (0.07, 0.17, 0.33, 0.24, 0.19)
    row_h = min(_mm(5.0), rect.height() / (len(rows) + 1))
    points = max(4.0, min(7.0, row_h / PX_PER_MM * 1.6))
    painter.save()
    painter.setPen(QPen(TEXT, 0.8))
    painter.drawRect(QRectF(rect.left(), rect.top(), rect.width(), row_h * (len(rows) + 1)))
    for index, cells in enumerate([headers, *rows]):
        top = rect.top() + index * row_h
        if index:
            painter.setPen(QPen(QColor("#c9d1db"), 0.5))
            painter.drawLine(QPointF(rect.left(), top), QPointF(rect.right(), top))
        _font(painter, points, index == 0)
        painter.setPen(TEXT if index else MUTED)
        left = rect.left()
        for share, text in zip(shares, cells):
            width = rect.width() * share
            cell = QRectF(left + 2, top, width - 4, row_h)
            painter.drawText(cell, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                             painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(cell.width())))
            left += width
    painter.restore()


def _steps(painter: QPainter, rect: QRectF, steps: list[tuple[str, str]]) -> None:
    """The assembly order: numbered steps, each with its parts and joints."""
    painter.save()
    painter.setPen(QPen(TEXT, 0.8))
    painter.drawRect(rect)
    lines = [(tr("Assembly order"), True)] + [(f"{index}. {title}: {what}" if what else f"{index}. {title}", False)
                                             for index, (title, what) in enumerate(steps, 1)]
    for points in (7.0, 6.5, 6.0, 5.5, 5.0):
        _font(painter, points)
        height = painter.fontMetrics().height() * 1.15
        if height * len(lines) <= rect.height() - 4:
            break
    top = rect.top() + 2
    for text, bold in lines:
        _font(painter, points, bold)
        painter.setPen(TEXT)
        cell = QRectF(rect.left() + 4, top, rect.width() - 8, height)
        painter.drawText(cell, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                         painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(cell.width())))
        top += height
    painter.restore()


def paint_sheet(painter: QPainter, sheet: ExplodedSheet, project: str, page: int, pages: int) -> dict:
    """One page; returns what went where (device px), for the layout checks."""
    layout = sheet_layout()
    painter.setPen(QPen(TEXT, 1.6))
    painter.drawRect(layout["border"])
    exploded = paint_exploded(painter, layout["view"], sheet,
                              title=drawer_page_title(sheet) if sheet.drawers else tr("Exploded view"),
                              note=tr("isometric, not to scale"))
    parts = exploded["parts"]
    _table(painter, layout["table"], exploded["rows"])
    if sheet.drawers:
        steps = drawer_steps(sheet.cabinet, parts, len(sheet.drawers), sheet.elevation)
    else:
        steps = assembly_steps(sheet.cabinet, parts, sheet.elevation, sheet.grouped)
    _steps(painter, layout["steps"], steps)
    width, depth, height = sheet.cabinet.outer_size
    _title_block(painter, layout["block"], [
        (tr("Cabinet"), f"{sheet.label}   ·   {sheet.code}" if sheet.code else sheet.label),
        (tr("Project"), project or tr("Furniture project")),
        (tr("Outside size"), f"{units.size(width)} × {units.size(height)} × {units.size(depth)}{units.mm_suffix()}"),
        (tr("Drawing"), tr("Drawer: exploded view and assembly") if sheet.drawers else
         tr("Exploded view and assembly")),
        (tr("Date / Page"), f"{datetime.now():%d.%m.%Y}   ·   {page}/{pages}"),
    ])
    if sheet.holes and exploded["holes"]:
        _hole_key(painter, layout["view"])
    return {"layout": layout, "picture": exploded["picture"], "balloons": exploded["balloons"], "parts": len(parts),
            "holes": exploded["holes"], "holes_shown": exploded["holes_shown"]}


HOLE_NAMES = {"minifix": "Minifix", "dowel": "Dowel", "confirmat": "Confirmat", "screw": "Screw",
              "hinge": "Hinge", "shelf_pin": "Shelf pin", "slide": "Slide", "other": "Other holes"}


def _hole_key(painter: QPainter, view: QRectF) -> None:
    """The colours of the hole families, in a row at the bottom left of the picture."""
    painter.save()
    _font(painter, 6.0)
    left, y = view.left() + 2, view.bottom() - _mm(3.0)
    radius = _mm(1.2)
    for family, name in HOLE_NAMES.items():
        colour = QColor(HOLE_COLORS[family])
        painter.setPen(QPen(colour.darker(150), 0.5))
        painter.setBrush(QBrush(colour))
        painter.drawEllipse(QPointF(left + radius, y), radius, radius)
        painter.setPen(TEXT)
        text = tr(name)
        width = painter.fontMetrics().horizontalAdvance(text)
        painter.drawText(QPointF(left + 2 * radius + 3, y + radius), text)
        left += 2 * radius + width + 12
    painter.restore()


def write_exploded_pdf(sheets: list[ExplodedSheet], target: Path, project: str = "") -> str:
    """One page per cabinet."""
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if not sheets:
        raise FurnitureError(tr("There is no cabinet to draw."))
    sheets = pages_of(sheets)
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Exploded view — {project}", project=project) if project else tr("Exploded view"))
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        try:
            for index, sheet in enumerate(sheets, 1):
                if index > 1:
                    writer.newPage()
                paint_sheet(painter, sheet, project, index, len(sheets))
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)


__all__ = ["ExplodedSheet", "HOLE_NAMES", "Mark", "page_parts", "pages_of", "exploded_solids", "hole_solids", "paint_exploded", "paint_sheet", "sheet_layout",
           "write_exploded_pdf"]
