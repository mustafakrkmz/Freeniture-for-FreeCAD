"""The cutting sheet for solid-wood boards (stage D+): A4 landscape, three boards a page.

Each board is drawn from above, its length across the page with the grain arrow: the checked ends and the waney
edges hatched, the crosscuts (sections A, B …) as red dashed lines, the rip cuts as blue dashed lines, every part with
its production ID and rough size. Under it, the saw cuts in the order they are made. The first page sums up the
boards per species and thickness, the yield and the parts that come from the offcuts or need wider stock.
"""
from datetime import datetime
from pathlib import Path

from mobilya import i18n
from mobilya.ui.qt import QMarginsF, QPointF, QRectF, Qt
from mobilya.ui.qt import QBrush, QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, font_points

from mobilya.domain.solid.boards import BoardPlan, PlannedBoard, cut_steps, section_name
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.pdf_files import publish, temporary_pdf

DPI = 96
PX = DPI / 25.4
PAGE_W, PAGE_H = 297.0, 210.0
MARGIN = 10.0
PER_PAGE = 3
INK = QColor("#1d2633")
MUTED = QColor("#5d6b7a")
CROSS = QColor("#b3261e")
RIP = QColor("#205d90")
WOOD = QColor("#e4cfa6")
PART = QColor("#f7ecd6")
WASTE = QColor("#c9b594")


def _font(painter: QPainter, points: float, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, points))
    font.setBold(bold)
    painter.setFont(font)


def _text(painter: QPainter, rect: QRectF, text: str, points: float, bold: bool = False, color: QColor = INK,
          flags=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter) -> None:
    _font(painter, points, bold)
    painter.setPen(color)
    painter.drawText(rect, int(flags), text)


def paint_board(painter: QPainter, rect: QRectF, board: PlannedBoard, plan: BoardPlan) -> QRectF:
    """One board from above in ``rect`` (its length across); returns where the board itself went."""
    settings = plan.settings
    length, width = board.board.length, board.board.width
    scale = min(rect.width() / length, rect.height() / width)
    left = rect.left() + (rect.width() - length * scale) / 2
    top = rect.top()

    def box(x0: float, y0: float, x1: float, y1: float) -> QRectF:
        return QRectF(left + x0 * scale, top + y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale)
    outline = box(0, 0, length, width)
    painter.setPen(QPen(INK, 1.2))
    painter.setBrush(QBrush(WOOD))
    painter.drawRect(outline)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(WASTE, Qt.BrushStyle.BDiagPattern))
    e, m = settings.end_margin, settings.edge_margin
    for area in (box(0, 0, e, width), box(length - e, 0, length, width), box(e, 0, length - e, m),
                 box(e, width - m, length - e, width)):
        painter.drawRect(area)
    _font(painter, 6)
    for index, section in enumerate(board.sections):
        x0 = e + section.x
        for strip in section.strips:
            y0 = m + strip.y
            for piece, at in strip.parts:
                part = box(x0 + at, y0, x0 + at + piece.length, y0 + piece.width)
                painter.setPen(QPen(INK, 0.6))
                painter.setBrush(QBrush(PART))
                painter.drawRect(part)
                label = f"{piece.label} · {i18n.number(piece.length)} × {i18n.number(piece.width)}"
                metrics = painter.fontMetrics()
                if metrics.horizontalAdvance(label) > part.width() - 4:
                    label = piece.label
                if metrics.horizontalAdvance(label) <= part.width() - 2 and metrics.height() <= part.height():
                    painter.setPen(INK)
                    painter.drawText(part, int(Qt.AlignmentFlag.AlignCenter), label)
            if strip is not section.strips[-1]:      # the rip cut under this strip
                painter.setPen(QPen(RIP, 1, Qt.PenStyle.DashLine))
                y = y0 + strip.width + settings.kerf / 2
                painter.drawLine(QPointF(left + x0 * scale, top + y * scale),
                                 QPointF(left + (x0 + section.length) * scale, top + y * scale))
        x = x0 + section.length + settings.kerf / 2
        painter.setPen(QPen(CROSS, 1.2, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(left + x * scale, outline.top() - 3), QPointF(left + x * scale, outline.bottom() + 3))
        painter.setPen(CROSS)
        _font(painter, 7, True)
        painter.drawText(QRectF(left + x0 * scale, outline.bottom() + 1, section.length * scale, 12),
                         int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop), section_name(index))
        _font(painter, 6)
    painter.setPen(QPen(INK, 0.6))                    # the crosscut at the first end (the checked end off)
    x = e - settings.kerf / 2
    painter.drawLine(QPointF(left + x * scale, outline.top() - 3), QPointF(left + x * scale, outline.bottom() + 3))
    # Grain along the length.
    painter.setPen(QPen(MUTED, 1))
    y = outline.top() - 7
    painter.drawLine(QPointF(outline.left(), y), QPointF(outline.left() + 40, y))
    painter.drawLine(QPointF(outline.left() + 40, y), QPointF(outline.left() + 35, y - 3))
    painter.drawLine(QPointF(outline.left() + 40, y), QPointF(outline.left() + 35, y + 3))
    _text(painter, QRectF(outline.left() + 44, y - 6, 120, 12), tr("grain"), 6, color=MUTED)
    return outline


def _block(painter: QPainter, rect: QRectF, board: PlannedBoard, plan: BoardPlan, group) -> None:
    b = board.board
    title = tr("Board {number}: {species} {thickness} mm, {length} × {width} mm", number=board.number,
               species=b.species, thickness=f"{b.thickness:g}", length=f"{b.length:g}", width=f"{b.width:g}")
    title += "   ·   " + (tr("to buy") if board.to_buy else tr("in stock"))
    title += "   ·   " + tr("yield {share}", share=f"{board.yield_share:.0%}")
    _text(painter, QRectF(rect.left(), rect.top(), rect.width(), 14), title, 8.5, True)
    drawing = QRectF(rect.left() + 4, rect.top() + 26, rect.width() * 0.62, rect.height() - 40)
    paint_board(painter, drawing, board, plan)
    steps = cut_steps(board, plan.settings)
    text = "\n".join(f"{number}. {step}" for number, step in enumerate(steps, 1))
    area = QRectF(rect.left() + rect.width() * 0.64, rect.top() + 18, rect.width() * 0.36, rect.height() - 20)
    flags = Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap
    for points in (7, 6.5, 6, 5.5, 5, 4.5):
        _font(painter, points)
        if painter.fontMetrics().boundingRect(area.toRect(), int(flags), text).height() <= area.height():
            break
    painter.setPen(INK)
    painter.drawText(area, int(flags), text)


def _summary(painter: QPainter, rect: QRectF, plan: BoardPlan, project: str) -> float:
    _text(painter, QRectF(rect.left(), rect.top(), rect.width(), 18),
          tr("Cutting plan for the boards — {project}", project=project or tr("Furniture project")), 12, True)
    lines = []
    for group in plan.groups:
        bought = sum(1 for b in group.boards if b.to_buy)
        lines.append(tr("{species} {thickness} mm: {count} boards ({buy} to buy), yield {share} (net parts in the "
                        "boards)", species=group.species, thickness=f"{group.thickness:g}", count=len(group.boards),
                        buy=bought, share=f"{group.yield_share:.0%}"))
        for piece in group.too_big:
            lines.append("⚠ " + tr("{part} ({length} × {width} mm) fits no board: buy wider stock or glue it up.",
                                   part=piece.label, length=f"{piece.length:g}", width=f"{piece.width:g}"))
    if plan.offcuts:
        lines.append(tr("From the offcuts: {parts}.", parts=", ".join(
            f"{row.quantity} × {row.part_name}" for row in plan.offcuts)))
    s = plan.settings
    lines.append(tr("Rough sizes as in the stock list; grain along every part. Checked ends {ends} mm, waney edges "
                    "{edges} mm, saw kerf {kerf} mm. Crosscut first (red), then rip (blue), then cut the strips to "
                    "length.", ends=f"{s.end_margin:g}", edges=f"{s.edge_margin:g}", kerf=f"{s.kerf:g}"))
    _font(painter, 7.5)
    flags = Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap
    text = "\n".join(lines)
    box = QRectF(rect.left(), rect.top() + 22, rect.width(), rect.height())
    needed = painter.fontMetrics().boundingRect(box.toRect(), int(flags), text).height()
    painter.setPen(INK)
    painter.drawText(box, int(flags), text)
    return rect.top() + 22 + needed + 10


def write_board_plan_pdf(plan: BoardPlan, target: Path, project: str = "") -> str:
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if not plan.groups:
        raise FurnitureError(tr("There is no solid-wood piece to list."))
    boards = [(group, board) for group in plan.groups for board in group.boards]
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Cutting plan for the boards — {project}", project=project or tr("Furniture project")))
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        try:
            paint_pages(painter, plan, boards, project, writer.newPage)
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)


def paint_pages(painter: QPainter, plan: BoardPlan, boards: list, project: str, new_page) -> int:
    """Every page; ``new_page`` starts the next one. Returns the number of pages."""
    frame = QRectF(MARGIN * PX, MARGIN * PX, (PAGE_W - 2 * MARGIN) * PX, (PAGE_H - 2 * MARGIN) * PX)
    footer = 14
    top = _summary(painter, frame, plan, project)
    slot = (frame.height() - footer) / PER_PAGE
    pages = 1
    index = 0
    y = max(top, frame.top())
    while index < len(boards):
        if y + slot > frame.bottom() - footer + 1:
            _footer(painter, frame, pages)
            new_page()
            pages += 1
            y = frame.top()
        group, board = boards[index]
        _block(painter, QRectF(frame.left(), y, frame.width(), slot - 6), board, plan, group)
        y += slot
        index += 1
    _footer(painter, frame, pages)
    return pages


def _footer(painter: QPainter, frame: QRectF, page: int) -> None:
    _text(painter, QRectF(frame.left(), frame.bottom() - 12, frame.width(), 12),
          f"{datetime.now():%d.%m.%Y}   ·   {tr('Page {number}', number=page)}", 7, color=MUTED,
          flags=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
