"""Solid-wood outputs on paper: the drawing PDF (one A4 landscape sheet per piece, at a true
scale) and the solid-wood part of the production report (stock list, joints, checks, totals).

E+: the sheet has the front and side views above the top view on the left, and a column on the
right with the pictorial view ("Perspektif görünüm", not to scale) above the joint detail; the
notes shrink to fit their box (``solid_layout``), so nothing overlaps.
"""
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path

from mobilya import i18n
from mobilya.ui.qt import QMarginsF, QRectF, Qt, QUrl
from mobilya.ui.qt import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QTextDocument
from mobilya.ui.qt import font_points

from mobilya.domain.solid.checks import check_solid, figures
from mobilya.domain.production import compact_ids
from mobilya.domain.solid.model import SolidFurniture, fixing_name, kind_name, leg_shape_name, stretcher_name
from mobilya.domain.solid.joints import joint_name
from mobilya.domain.solid.species import WoodSpecies
from mobilya.domain.solid.stock import (
    LENGTH_ALLOWANCE, PLANING_ALLOWANCE, WIDTH_ALLOWANCE, group_stock, joint_summary, solid_hardware, stock_rows,
    totals,
)
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.ui.solid_drawings import (
    INSETS, detail_size_mm, extent, paint_joint_detail, paint_piece, paint_view, view_title,
)

DPI = 96
PX_PER_MM = DPI / 25.4
PAGE_W, PAGE_H = 297.0, 210.0
MARGIN = 10.0
TITLE_H = 34.0
STANDARD_SCALES = (1, 2, 5, 10, 15, 20, 25, 50, 100)
GAP_PX = 10
COLUMN_MIN, COLUMN_MAX = 62.0, 100.0     # mm: the column with the pictorial view and the joint detail
DETAIL_SHARE = 0.42                      # of that column for the joint detail


@dataclass(frozen=True)
class SolidSheet:
    label: str
    spec: SolidFurniture
    species: WoodSpecies
    code: str = ""              # production ID of the piece (stage E1), e.g. "M1-S2"
    others: dict = field(default_factory=dict, compare=False)   # D+: woods of parts with a species of their own

    @property
    def woods(self) -> dict:
        """Every wood of the piece by name (for the totals)."""
        return {self.spec.species: self.species, **self.others}


def outer_text(spec: SolidFurniture) -> str:
    """Overall size from the parts' envelope (a chair's raked back makes it deeper than its seat)."""
    return " × ".join(i18n.number(v) for v in spec.outer_size)


def _mm(value: float) -> float:
    return value * PX_PER_MM


def _border() -> QRectF:
    return QRectF(_mm(MARGIN), _mm(MARGIN), _mm(PAGE_W - 2 * MARGIN), _mm(PAGE_H - 2 * MARGIN))


def _span(spec: SolidFurniture, view: str) -> tuple[float, float]:
    (u0, u1), (v0, v1) = extent(spec, view)
    return u1 - u0, v1 - v0


def views_size(spec: SolidFurniture, denominator: int) -> tuple[float, float]:
    """Front + side (above) and the top view (below) at a scale, in device px."""
    front, side, top = _span(spec, "front"), _span(spec, "side"), _span(spec, "top")
    k = PX_PER_MM / denominator
    extra_w, extra_h = INSETS[0] + INSETS[2], INSETS[1] + INSETS[3]
    width = max(front[0] * k + extra_w + GAP_PX + side[0] * k + extra_w, top[0] * k + extra_w)
    return width, front[1] * k + extra_h + GAP_PX + top[1] * k + extra_h


def layout_scale(spec: SolidFurniture, width_px: float, height_px: float, reserve_px: float = 0.0) -> int:
    """Largest standard scale at which front + side (above) and top (below) fit, ``reserve_px`` kept free."""
    for denominator in STANDARD_SCALES:
        width, height = views_size(spec, denominator)
        if width + reserve_px <= width_px and height <= height_px:
            return denominator
    return STANDARD_SCALES[-1]


def solid_layout(spec: SolidFurniture) -> dict[str, QRectF]:
    """Where everything goes (device px): views, pictorial, joint detail, title block and notes."""
    border = _border()
    full = QRectF(border.left() + 4, border.top() + 4, border.width() - 8, border.height() - _mm(TITLE_H) - 12)
    block = QRectF(border.right() - _mm(120), border.bottom() - _mm(TITLE_H), _mm(120), _mm(TITLE_H))
    denominator = layout_scale(spec, full.width(), full.height(), _mm(COLUMN_MIN) + GAP_PX)
    used, _ = views_size(spec, denominator)
    width = min(max(full.width() - used - GAP_PX, _mm(COLUMN_MIN)), _mm(COLUMN_MAX))
    column = QRectF(full.right() - width, full.top(), width, full.height())
    split = column.height() * (1 - DETAIL_SHARE)
    return {"border": border, "block": block, "scale": denominator,
            "views": QRectF(full.left(), full.top(), column.left() - GAP_PX - full.left(), full.height()),
            "pictorial": QRectF(column.left(), column.top(), column.width(), split - GAP_PX / 2),
            "detail": QRectF(column.left(), column.top() + split + GAP_PX / 2, column.width(),
                             column.height() - split - GAP_PX / 2),
            "notes": QRectF(border.left() + 8, block.top(), block.left() - border.left() - 20, block.height() - 4)}


def detail_scale(spec: SolidFurniture, width_px: float, height_px: float) -> int:
    width_mm, height_mm = detail_size_mm(spec)
    for denominator in STANDARD_SCALES:
        k = PX_PER_MM / denominator
        if width_mm * k + 24 <= width_px and height_mm * k + 56 <= height_px:
            return denominator
    return STANDARD_SCALES[-1]


def _title_block(painter: QPainter, rect: QRectF, rows: list[tuple[str, str]]) -> None:
    painter.save()
    painter.setPen(QPen(QColor("#263445"), 1.2))
    painter.drawRect(rect)
    row_h = rect.height() / len(rows)
    key_w = rect.width() * 0.26
    font = QFont("Segoe UI")
    for index, (key, value) in enumerate(rows):
        top = rect.top() + index * row_h
        if index:
            painter.drawLine(int(rect.left()), int(top), int(rect.right()), int(top))
        font.setPointSizeF(font_points(painter, 7))
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor("#697b8f"))
        painter.drawText(QRectF(rect.left() + 4, top, key_w - 6, row_h), Qt.AlignmentFlag.AlignVCenter, key)
        font.setPointSizeF(font_points(painter, 8.5 if index else 10))
        font.setBold(index == 0)
        painter.setFont(font)
        painter.setPen(QColor("#263445"))
        painter.drawText(QRectF(rect.left() + key_w, top, rect.width() - key_w - 4, row_h),
                         Qt.AlignmentFlag.AlignVCenter, value)
    painter.drawLine(int(rect.left() + key_w - 2), int(rect.top()), int(rect.left() + key_w - 2), int(rect.bottom()))
    painter.restore()


def drawing_notes(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> list[str]:
    notes = [tr("{kind}, {species}; grain along the length of every part.", kind=kind_name(spec.kind),
                species=spec.species)]
    legs = leg_shape_name(spec.leg_shape)
    if spec.kind == "trestle":          # D+
        notes.append(tr("Posts {thickness} × {width} mm on feet {foot} mm high, bearers {bearer} mm high under the "
                        "top.", thickness=f"{spec.leg_size:g}", width=f"{spec.post_width:g}",
                        foot=f"{spec.foot_height:g}", bearer=f"{spec.apron_height:g}"))
    else:
        notes.append(tr("Legs {size} × {size} mm, {shape}.", size=f"{spec.leg_size:g}", shape=legs.lower()))
    if spec.splayed:
        front, side = spec.saw_angles()
        notes.append(tr("The legs lean out {x}° at the ends and {y}° at the front and back. Saw the top and the foot "
                        "of each leg level: {front}° off square on the faces seen from the front, {side}° on those "
                        "seen from the side; the aprons' shoulders are cut at the same angles.",
                        x=f"{spec.splay_x:g}", y=f"{spec.splay_y:g}", front=f"{front:.1f}", side=f"{side:.1f}"))
    joints = ", ".join(f"{count} × {text}" for text, count, _ in joint_summary(spec.joints()))
    notes.append(tr("Joints ({kind}): {joints}.", kind=joint_name(spec.joint).lower(), joints=joints))
    if spec.kind == "trestle":
        notes.append(tr("Top {thickness} mm from {count} planks, screwed to the bearers from below: one screw near "
                        "the middle of each bearer in a round hole, the others in slots, so the top can move.",
                        thickness=f"{spec.top_thickness:g}", count=spec.plank_count))
        if spec.stretcher_tenon == "tusk":
            notes.append(tr("The keyed tenons are not glued: knock the keys out and the table comes apart."))
    elif not spec.is_chair:
        notes.append(tr("Top {thickness} mm from {count} planks; {fixing}, never glued to the aprons.",
                        thickness=f"{spec.top_thickness:g}", count=spec.plank_count,
                        fixing=fixing_name(spec.top_fixing).lower()))
        if spec.has_shelf:
            notes.append(tr("Slatted shelf at {height} mm on rails all round.", height=f"{spec.shelf_height:g}"))
        elif spec.has_stretchers:
            notes.append(tr("Stretchers: {layout}.", layout=stretcher_name(spec.stretcher_layout).lower()))
    from mobilya.domain.solid.exceptions import exception_notes
    notes += exception_notes(spec)          # D+: what is made differently from the rule
    warnings = check_solid(spec, species, others)
    for warning in warnings[:3]:
        notes.append("⚠ " + warning.message)
    return notes


def _paint_sheet(painter: QPainter, sheet: SolidSheet, project: str, page: int, pages: int) -> dict:
    """Paint one sheet; returns what went where (device px), for the layout checks."""
    from mobilya.services.pictorial import picture, solid_solids
    from mobilya.ui.drawing_pdf import paint_notes
    from mobilya.ui.pictorial_paint import paint_pictorial
    spec = sheet.spec
    layout = solid_layout(spec)
    border = layout["border"]
    painter.setPen(QPen(QColor("#263445"), 1.6))
    painter.drawRect(border)
    area = layout["views"]
    denominator = layout["scale"]
    k = PX_PER_MM / denominator
    extra_w, extra_h = INSETS[0] + INSETS[2], INSETS[1] + INSETS[3]
    front, side, top = _span(spec, "front"), _span(spec, "side"), _span(spec, "top")
    used_w, used_h = views_size(spec, denominator)
    left, top_y = area.left() + (area.width() - used_w) / 2, area.top() + (area.height() - used_h) / 2
    front_rect = QRectF(left, top_y, front[0] * k + extra_w, front[1] * k + extra_h)
    side_rect = QRectF(front_rect.right() + GAP_PX, top_y, side[0] * k + extra_w, front_rect.height())
    top_rect = QRectF(left, front_rect.bottom() + GAP_PX, front_rect.width(), top[1] * k + extra_h)
    paint_view(painter, front_rect, spec, "front", view_title("front"), k)
    paint_view(painter, side_rect, spec, "side", view_title("side"), k)
    paint_view(painter, top_rect, spec, "top", view_title("top"), k)
    picture_rect = paint_pictorial(painter, layout["pictorial"], picture(solid_solids(spec)), tr("Perspective view"),
                                   tr("isometric, not to scale"))
    detail_rect = layout["detail"]
    detail = detail_scale(spec, detail_rect.width(), detail_rect.height())
    paint_joint_detail(painter, detail_rect, spec, PX_PER_MM / detail, tr("Joint detail (1:{scale})", scale=detail))
    block = layout["block"]
    _title_block(painter, block, [
        (tr("Piece"), f"{sheet.label}   ·   {sheet.code}" if sheet.code else sheet.label),
        (tr("Project"), project or tr("Furniture project")),
        (tr("Outside size"), outer_text(spec) + " mm"),
        (tr("Scale"), f"1:{denominator}   ·   {tr('dimensions in mm')}"),
        (tr("Date / Page"), f"{datetime.now():%d.%m.%Y}   ·   {page}/{pages}"),
    ])
    notes = paint_notes(painter, layout["notes"], drawing_notes(spec, sheet.species, sheet.others))
    return {"views": [front_rect, side_rect, top_rect], "pictorial": layout["pictorial"], "picture": picture_rect,
            "detail": detail_rect, "notes": notes, "block": block}


def _check_target(target: Path) -> None:
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))


def write_solid_drawing_pdf(sheets: list[SolidSheet], target: Path, project: str = "") -> str:
    _check_target(target)
    if not sheets:
        raise FurnitureError(tr("There is no solid-wood piece to draw."))
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Technical drawing — {project}", project=project) if project else tr("Technical drawing"))
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        try:
            for index, sheet in enumerate(sheets, 1):
                if index > 1:
                    writer.newPage()
                _paint_sheet(painter, sheet, project, index, len(sheets))
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)


# ---------------------------------------------------------------------- production report
def _table(headers: list[str], rows: list[list[str]], numeric: set[int] = frozenset()) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td class='n'>{escape(c)}</td>" if i in numeric else f"<td>{escape(c)}</td>"
                         for i, c in enumerate(row)) + "</tr>"
        for row in rows)
    return f"<table width='100%'><tr>{head}</tr>{body}</table>"


def _size(values: tuple[float, float, float]) -> str:
    return " × ".join(i18n.number(v) for v in values)


def _money(value: float) -> str:
    return i18n.money(value)


def stock_headers() -> list[str]:
    return [tr("Part"), tr("Piece"), tr("Qty"), tr("Net L × W × T"), tr("Rough L × W × T"), tr("Species"),
            tr("Note"), tr("Part ID")]


def report_html(sheets: list[SolidSheet], document: QTextDocument, currency: str, waste: float) -> str:
    """The solid-wood chapters of the production report (images are added to ``document``)."""
    if not sheets:
        return ""
    html = [f"<h2>{tr('Solid-wood pieces')}</h2>"]
    species = {name: wood for s in sheets for name, wood in s.woods.items()}
    html.append(_table(
        [tr("Piece"), tr("Type"), tr("L × W × H (mm)"), tr("Species"), tr("Parts"), tr("Weight")],
        [[s.label, kind_name(s.spec.kind), outer_text(s.spec),
          s.spec.species, str(len(s.spec.parts())),
          next(f.value for f in figures(s.spec, s.species, s.others) if f.key == "weight")] for s in sheets], {4}))
    all_rows = []
    hardware: dict[str, list] = {}
    for index, sheet in enumerate(sheets):
        image = QImage(1000, 640, QImage.Format.Format_ARGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        paint_piece(painter, QRectF(8, 8, 984, 624), sheet.spec)
        painter.end()
        name = f"solid{index}"
        document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(f"img://{name}"), image)
        html.append(f"<h3>{escape(sheet.label)}</h3><p><img src='img://{name}' width='640' height='410'></p>")
        rows = stock_rows(sheet.spec, sheet.label, sheet.code)

        all_rows += rows
        html.append(f"<p><b>{tr('Joints')}</b>: " + escape("; ".join(
            f"{count} × {text}" for text, count, _ in joint_summary(sheet.spec.joints()))) + "</p>")
        html.append("<ul>" + "".join(
            f"<li{'' if f.ok else ' class=warn'}>{escape(f.label)}: {escape(f.value)}</li>"
            for f in figures(sheet.spec, sheet.species, sheet.others)) + "</ul>")
        warnings = check_solid(sheet.spec, sheet.species, sheet.others)
        if warnings:
            html.append("<ul>" + "".join(f"<li class='warn'>{escape(w.message)}</li>" for w in warnings) + "</ul>")
        for item in solid_hardware(sheet.spec):
            known = hardware.setdefault(item.key, [item.name, 0, item.unit])
            known[1] += item.quantity
    html.append(f"<h2>{tr('Stock list (solid wood)')}</h2><p class='muted'>" + tr(
        "Net: finished blank with its tenons. Rough: + {length} mm length, + {width} mm width, thickness rounded up to "
        "a sawn board with {planing} mm for planing. Grain along the length.", length=f"{LENGTH_ALLOWANCE:g}",
        width=f"{WIDTH_ALLOWANCE:g}", planing=f"{PLANING_ALLOWANCE:g}") + "</p>")
    html.append(_table(stock_headers(), [[r.part_name, r.piece, str(r.quantity), _size(r.net), _size(r.rough),
                                          r.species, r.note, compact_ids(r.part_id)] for r in group_stock(all_rows)],
                       {2}))
    html.append(f"<h3>{tr('Timber to buy')}</h3>")
    lines = []
    total_cost = 0.0
    feet = i18n.language() == "en"           # quality round (U13): board feet are an American unit, as on the screen
    for total in totals(all_rows, species, waste):
        priced = total.species.price > 0
        total_cost += total.cost
        lines.append([total.species.name, *(i18n.number(v, ".4f") for v in (total.net_m3, total.rough_m3,
                                                                             total.purchase_m3)),
                      *([i18n.number(total.board_feet, ".1f")] if feet else []), f"{total.yield_share:.0%}",
                      i18n.number(total.weight, ".1f"),
                      _money(total.species.price) if priced else "—", _money(total.cost) if priced else "—"])
    headers = [tr("Species"), tr("Net m³"), tr("Rough m³"), tr("Buy m³ (+{waste} %)", waste=f"{waste * 100:g}"),
               *([tr("Board feet")] if feet else []), tr("Yield"), tr("Weight kg"), tr("Price / m³"), tr("Amount")]
    html.append(_table(headers, lines, set(range(1, len(headers)))))
    html.append("<p><b>" + escape(tr("Solid wood total: {total} {currency}", total=_money(total_cost),
                                     currency=currency)) + "</b></p>")
    if hardware:
        html.append(f"<h3>{tr('Hardware (solid wood)')}</h3>")
        html.append(_table([tr("Item"), tr("Quantity"), tr("Unit")],
                           [[name, str(quantity), unit] for name, quantity, unit in hardware.values()], {1}))
    return "".join(html)

