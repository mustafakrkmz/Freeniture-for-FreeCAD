"""Sheet pages (E+): one A4 page per sheet of the sheet programs, for the machine operator.

The page says which sheet to lay on the machine (its ID as text, Code 128 and QR, so it can be
scanned and stuck on the sheet), shows the sheet from above with every part numbered in the
order it is cut out, and lists the parts: number, ID, name, saw size and what is still to be
done elsewhere (the other face, edge holes, pocket screws).
"""
from pathlib import Path

from mobilya.domain.material_names import shown as material_label
from mobilya import i18n
from mobilya.ui.qt import QMarginsF, QPointF, QRectF, Qt
from mobilya.ui.qt import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, font_points

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.ui.labels_pdf import paint_code128, paint_qr

RESOLUTION = 300
INK = QColor("#1d2633")
MUTED = QColor("#5d6b7a")
ACCENT = QColor("#205d90")
WARN = QColor("#9a5a00")
PART = QColor("#f6efe2")
SHEET = QColor("#e4dccb")
ORIGIN_CORNERS = {"bottom_left": (0, 0), "top_left": (0, 1), "bottom_right": (1, 0), "top_right": (1, 1)}


def _font(painter: QPainter, points: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, points))
    font.setBold(bold)
    painter.setFont(font)


def _text(painter: QPainter, rect: QRectF, text: str, points: float, bold: bool = False, color: QColor = INK,
          align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter) -> None:
    _font(painter, points, bold)
    painter.setPen(color)
    elided = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width()))
    painter.drawText(rect, int(align), elided)


def paint_sheet_plan(painter: QPainter, rect: QRectF, sheet, origin: str = "bottom_left") -> None:
    """The sheet from above (X along its length, Y up), parts numbered in cutting order."""
    order = {part.part_id: number for number, part in enumerate(sheet.cut_order(), 1)}
    scale = min(rect.width() / sheet.length, rect.height() / sheet.width)
    width, height = sheet.length * scale, sheet.width * scale
    left, bottom = rect.left() + (rect.width() - width) / 2, rect.top() + (rect.height() + height) / 2

    def at(x: float, y: float) -> QPointF:
        return QPointF(left + x * scale, bottom - y * scale)

    def box(x0: float, y0: float, x1: float, y1: float) -> QRectF:
        return QRectF(at(x0, y1), at(x1, y0))

    thin = max(rect.width() / 900, 0.5)
    painter.setPen(QPen(INK, thin * 1.6))
    painter.setBrush(SHEET)
    painter.drawRect(box(0, 0, sheet.length, sheet.width))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(MUTED, thin, Qt.PenStyle.DashLine))
    painter.drawRect(box(sheet.trim, sheet.trim, sheet.length - sheet.trim, sheet.width - sheet.trim))
    from mobilya.services.sheet_cnc import label_box
    for part in sheet.parts:
        r = box(*part.rect)
        painter.setPen(QPen(INK, thin))
        painter.setBrush(PART)
        painter.drawRect(r)
        painter.setBrush(QColor("#e67e22"))
        painter.setPen(Qt.PenStyle.NoPen)
        for area in part.areas:
            if getattr(area, "curved", False):          # November 2026: a round or elliptic cut-out
                painter.drawEllipse(box(area.x0, area.y0, area.x1, area.y1).normalized())
            else:
                painter.drawRect(box(area.x0, area.y0, area.x1, area.y1))
        painter.setBrush(QColor("#2d6fb3"))
        for bore in part.bores:
            radius = max(bore.diameter / 2 * scale, thin)
            painter.drawEllipse(at(bore.x, bore.y), radius, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
    for part in sheet.parts:          # E++: the labels after every part (parts may lie in a worktop's cut-out)
        r = box(*label_box(sheet, part))
        side = min(r.width(), r.height())
        number_size = max(5.0, min(16.0, side / (RESOLUTION / 72) * 0.45))
        badge = QRectF(r.center().x() - side * 0.3, r.center().y() - side * 0.3, side * 0.6, side * 0.36)
        _text(painter, badge, str(order[part.part_id]), number_size, True, ACCENT, Qt.AlignmentFlag.AlignCenter)
        id_rect = QRectF(r.left() + 2, r.center().y() + side * 0.06, r.width() - 4, side * 0.22)
        _text(painter, id_rect, part.part_id, max(4.0, number_size * 0.42), False, INK, Qt.AlignmentFlag.AlignCenter)
    # The machine origin of the profile: a red corner mark.
    cx, cy = ORIGIN_CORNERS.get(origin, (0, 0))
    corner = at(cx * sheet.length, cy * sheet.width)
    mark = rect.width() / 40
    painter.setPen(QPen(QColor("#c0392b"), thin * 3))
    painter.drawLine(corner, QPointF(corner.x() + (mark if cx == 0 else -mark), corner.y()))
    painter.drawLine(corner, QPointF(corner.x(), corner.y() + (-mark if cy == 0 else mark)))
    _text(painter, QRectF(left, bottom + 2, width, rect.width() / 40), tr("Sheet length {length} mm (X)",
                                                                           length=f"{sheet.length:g}"),
          7, False, MUTED, Qt.AlignmentFlag.AlignCenter)


def _page(painter: QPainter, k: float, sheet, total: int, profile, rows: list, first: int, page_rows: int) -> int:
    """One page of a sheet; returns how many table rows were drawn."""
    margin = 10 * k
    page_w, page_h = 297 * k, 210 * k
    _text(painter, QRectF(margin, margin, 150 * k, 9 * k),
          tr("Sheet {index}/{total} · {id}", index=sheet.index, total=total, id=sheet.sheet_id), 16, True)
    hold = tr("tabs") if profile.sheet_hold == "tabs" else tr("onion skin")
    _text(painter, QRectF(margin, margin + 9 * k, 190 * k, 6 * k),
          tr("{material} {thickness} mm · {length} × {width} mm · {count} parts · hold: {hold}",
             material=material_label(sheet.material), thickness=f"{sheet.thickness:g}", length=f"{sheet.length:g}",
             width=f"{sheet.width:g}", count=len(sheet.parts), hold=hold), 9, False, MUTED)
    _text(painter, QRectF(margin, margin + 15 * k, 190 * k, 5 * k),
          tr("Program: {file}", file=f"{sheet.stem}.nc"), 9, False, INK)
    paint_code128(painter, QRectF(page_w - margin - 95 * k, margin, 70 * k, 13 * k), sheet.sheet_id)
    _text(painter, QRectF(page_w - margin - 95 * k, margin + 13 * k, 70 * k, 5 * k), sheet.sheet_id, 9, True,
          INK, Qt.AlignmentFlag.AlignCenter)
    paint_qr(painter, QRectF(page_w - margin - 22 * k, margin - 1 * k, 22 * k, 22 * k), sheet.sheet_id)
    top = margin + 24 * k
    plan = QRectF(margin, top, 172 * k, page_h - top - margin - 12 * k)
    paint_sheet_plan(painter, plan, sheet, profile.origin)
    table = QRectF(margin + 177 * k, top, page_w - 2 * margin - 177 * k, plan.height())
    columns = [(tr("No"), 0.08), (tr("Part ID"), 0.27), (tr("Part"), 0.43), (tr("Saw size"), 0.22)]
    row_h = 4.6 * k
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#e8edf4"))
    painter.drawRect(QRectF(table.left(), table.top(), table.width(), row_h))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    x = table.left()
    for name, share in columns:
        _text(painter, QRectF(x + 1 * k, table.top(), table.width() * share - 2 * k, row_h), name, 7.5, True)
        x += table.width() * share
    y = table.top() + row_h
    drawn = 0
    for number, part, notes in rows[first:]:
        needed = row_h * (1 + len(notes) * 0.8)
        if y + needed > table.bottom() or drawn >= page_rows:
            break
        x = table.left()
        size = f"{i18n.number(part.size_x)} × {i18n.number(part.size_y)}"
        for (_, share), value, bold in zip(columns, (str(number), part.part_id, part.name, size),
                                           (True, True, False, False)):
            _text(painter, QRectF(x + 1 * k, y, table.width() * share - 2 * k, row_h), value, 7.5, bold)
            x += table.width() * share
        y += row_h
        for note in notes:
            _text(painter, QRectF(table.left() + table.width() * 0.08 + 1 * k, y, table.width() * 0.9, row_h * 0.8),
                  "↳ " + note, 6.5, False, WARN)
            y += row_h * 0.8
        painter.setPen(QPen(QColor("#d7dee8"), max(k * 0.15, 1)))
        painter.drawLine(QPointF(table.left(), y), QPointF(table.right(), y))
        drawn += 1
    footer = QRectF(margin, page_h - margin - 10 * k, page_w - 2 * margin, 5 * k)
    _text(painter, footer, tr("Numbers = cutting order: small parts first. The red corner is the machine origin. "
                              "Dry-run the program on your machine first (in the air)."), 8, False, MUTED)
    return drawn


def part_notes(sheet, second_sides=()) -> dict[str, list[str]]:
    """E++: what the page adds under a part: its second-side program, or the cut-out it lies in."""
    from mobilya.services.sheet_cnc import drops
    notes: dict[str, list[str]] = {}
    if not getattr(sheet, "parts", None):
        return notes
    for host, items in drops(sheet).items():
        for _, guests in items:
            for guest in guests:
                notes.setdefault(guest, []).append(tr("inside the cut-out of {host}: cut out before it", host=host))
    for flip in second_sides:
        if flip.sheet_id == sheet.sheet_id:
            notes.setdefault(flip.part_id, []).append(
                tr("second side: {file}, turn it over about {axis}", file=f"{flip.job.stem}.nc",
                   axis=flip.axis.upper()))
    return notes


def write_sheet_pdf(sheets: list, profile, target: Path, title: str = "", second_sides=()) -> str:
    """Every sheet on its own page (more when its part list is long); never overwrites a file.

    E++ ``second_sides``: the ``FlipJob``s written, named under their parts."""
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if not sheets:
        raise FurnitureError(tr("There are no sheets to print."))
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(RESOLUTION)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(title or tr("Sheet pages"))
        writer.setCreator("FreeCAD Freeniture")
        k = RESOLUTION / 25.4
        painter = QPainter(writer)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            first_page = True
            for sheet in sheets:
                extra = part_notes(sheet, second_sides)
                rows = [(number, part, [note.text() for note in part.left_out] + extra.get(part.part_id, []))
                        for number, part in enumerate(sheet.cut_order(), 1)]
                start = 0
                while start < len(rows) or start == 0:
                    if not first_page:
                        writer.newPage()
                    first_page = False
                    drawn = _page(painter, k, sheet, len(sheets), profile, rows, start, 999)
                    start += max(drawn, 1)
                    if start >= len(rows):
                        break
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)
