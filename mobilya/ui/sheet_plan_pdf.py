"""The sheet plan as a PDF of its own (November 2026): for the panel saw, one A4 landscape page per sheet.

The Sheet plan tab drew the sheets on the screen and the production report printed them among everything else; a
workshop without a CNC router wants only these pages at the saw. Each page has the sheet as the tab draws it
(``drawings.paint_sheet``: every part with its ID and size, the offcuts worth keeping dashed green), the project and
the page number; the first page also has the summary of every board (sheets, waste, offcuts).
"""
from datetime import datetime
from pathlib import Path

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.drawings import paint_sheet, sheet_title
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.ui.qt import QColor, QFont, QMarginsF, QPageLayout, QPageSize, QPainter, QPdfWriter, QRectF, Qt
from mobilya.ui.qt import font_points

DPI = 96
PX = DPI / 25.4
PAGE_W, PAGE_H = 297.0, 210.0
MARGIN = 10.0
INK = QColor("#1d2633")
MUTED = QColor("#5d6b7a")


def _text(painter: QPainter, rect: QRectF, text: str, points: float, bold: bool = False, color: QColor = INK,
          flags=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter) -> None:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, points))
    font.setBold(bold)
    painter.setFont(font)
    painter.setPen(color)
    painter.drawText(rect, int(flags), text)


def write_sheet_plan_pdf(layouts: list, target: Path, project: str = "", outlines: dict | None = None,
                         offcuts: dict | None = None, summary: str = "") -> str:
    """``layouts``: the nested sheets (``SheetLayout``); ``outlines``: the shaped boards' outlines; ``offcuts``: layout
    index → the offcuts kept; ``summary``: the lines above the first sheet. Never replaces a file."""
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if not layouts:
        raise FurnitureError(tr("The sheet plan needs a cabinet in the project."))
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Sheet plan — {project}", project=project or tr("Furniture project")))
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        try:
            frame = QRectF(MARGIN * PX, MARGIN * PX, (PAGE_W - 2 * MARGIN) * PX, (PAGE_H - 2 * MARGIN) * PX)
            for index, layout in enumerate(layouts):
                if index:
                    writer.newPage()
                head = QRectF(frame.left(), frame.top(), frame.width(), 8 * PX)
                _text(painter, head, tr("Sheet plan") + (f" · {project}" if project else ""), 13, True)
                _text(painter, head, datetime.now().strftime("%d.%m.%Y"), 9, color=MUTED,
                      flags=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                top = head.bottom() + 2 * PX
                if index == 0 and summary:
                    lines = summary.count("\n") + 1
                    box = QRectF(frame.left(), top, frame.width(), lines * 5 * PX)
                    _text(painter, box, summary, 9, color=MUTED,
                          flags=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap)
                    top = box.bottom() + 2 * PX
                footer = 6 * PX
                room = QRectF(frame.left(), top, frame.width(), frame.bottom() - footer - top)
                ratio = layout.sheet_width / layout.sheet_length
                height = min(room.height(), room.width() * ratio + 24)
                width = min(room.width(), (height - 24) / ratio) if ratio else room.width()
                paint_sheet(painter, QRectF(room.left(), room.top(), width, height), layout,
                            sheet_title(layout, index + 1, len(layouts)), outlines or {},
                            (offcuts or {}).get(index, ()))
                _text(painter, QRectF(frame.left(), frame.bottom() - footer, frame.width(), footer),
                      tr("Page {page} of {pages}", page=index + 1, pages=len(layouts)), 8, color=MUTED,
                      flags=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)


__all__ = ["write_sheet_plan_pdf"]
