"""Drilling plan PDF: every drilled face of every panel with a numbered hole table."""
from datetime import datetime
from pathlib import Path

from mobilya.domain.material_names import shown as material_label
from mobilya import i18n
from mobilya.ui.qt import QMarginsF, QRectF, Qt
from mobilya.ui.qt import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, font_points

from mobilya.domain.drilling import connector_name
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.services.drilling_export import DrilledCabinet
from mobilya.ui.drill_view import CATEGORY_COLORS, category, face_height_for, paint_face, paint_legend

DPI = 96
PAGE_W, PAGE_H = 794, 1123          # A4 portrait at 96 dpi
MARGIN = 40
ROW = 14
COLUMNS = (("No", 28), ("Hole", 150), ("Ø", 40), ("Depth", 62), ("X", 62), ("Y", 62), ("Note", 300))


class _Pages:
    def __init__(self, writer: QPdfWriter, painter: QPainter, title: str):
        self.writer, self.painter, self.title = writer, painter, title
        self.page = 0
        self.y = 0.0
        self._start()

    def _start(self) -> None:
        self.page += 1
        p = self.painter
        font = QFont("Segoe UI")
        font.setPointSizeF(font_points(p, 7))
        p.setFont(font)
        p.setPen(QColor("#697b8f"))
        p.drawText(QRectF(MARGIN, PAGE_H - MARGIN + 8, PAGE_W - 2 * MARGIN, 14), Qt.AlignmentFlag.AlignLeft,
                   tr("{project} · drilling plan · {date}", project=self.title, date=f"{datetime.now():%d.%m.%Y}"))
        p.drawText(QRectF(MARGIN, PAGE_H - MARGIN + 8, PAGE_W - 2 * MARGIN, 14), Qt.AlignmentFlag.AlignRight,
                   tr("Page {number}", number=self.page))
        self.y = MARGIN

    def need(self, height: float) -> None:
        if self.y + height > PAGE_H - MARGIN:
            self.writer.newPage()
            self._start()

    def text(self, text: str, size: float = 8, bold: bool = False, color: str = "#263445", height: float = 16,
             wrap: bool = False) -> None:
        font = QFont("Segoe UI")
        font.setPointSizeF(font_points(self.painter, size))
        font.setBold(bold)
        self.painter.setFont(font)
        flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        if wrap:
            flags |= Qt.TextFlag.TextWordWrap
            bound = self.painter.boundingRect(QRectF(MARGIN, 0, PAGE_W - 2 * MARGIN, 2000), flags, text)
            height = bound.height() + 4
        self.need(height)
        self.painter.setPen(QColor(color))
        self.painter.drawText(QRectF(MARGIN, self.y, PAGE_W - 2 * MARGIN, height), flags, text)
        self.y += height


def _hole_note(hole) -> str:
    bits = []
    if hole.through:
        bits.append(tr("through"))
    if hole.counter_diameter:
        bits.append(tr("countersink Ø{diameter}×{depth}", diameter=f"{hole.counter_diameter:g}",
                       depth=f"{hole.counter_depth:g}"))
    if hole.angled:
        bits.append(tr("15° pocket hole, with a jig"))
    if hole.optional:
        bits.append(tr("adjustment/pilot hole (optional)"))
    return ", ".join(bits)


def _table(pages: _Pages, view) -> None:
    p = pages.painter
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(p, 7))

    def header() -> None:
        pages.need(ROW * 2)
        font.setBold(True)
        p.setFont(font)
        p.fillRect(QRectF(MARGIN, pages.y, PAGE_W - 2 * MARGIN, ROW), QColor("#e8edf4"))
        x = MARGIN + 3
        p.setPen(QColor("#263445"))
        for name, width in COLUMNS:
            p.drawText(QRectF(x, pages.y, width, ROW), Qt.AlignmentFlag.AlignVCenter, tr(name))
            x += width
        pages.y += ROW
        font.setBold(False)
        p.setFont(font)

    header()
    for number, (u, v, hole) in enumerate(view.points, 1):
        if pages.y + ROW > PAGE_H - MARGIN:
            pages.need(PAGE_H)
            header()
        x = MARGIN + 3
        cells = (str(number), hole.name, i18n.number(hole.diameter), i18n.number(hole.depth), i18n.number(round(u, 2)),
                 i18n.number(round(v, 2)), _hole_note(hole))
        p.setPen(QPen(QColor("#e3e8ef")))
        p.drawLine(int(MARGIN), int(pages.y + ROW), int(PAGE_W - MARGIN), int(pages.y + ROW))
        for index, ((_, width), text) in enumerate(zip(COLUMNS, cells)):
            p.setPen(CATEGORY_COLORS[category(hole)] if index == 1 else QColor("#263445"))
            p.drawText(QRectF(x, pages.y, width - 4, ROW), Qt.AlignmentFlag.AlignVCenter, text)
            x += width
        pages.y += ROW
    for u0, v0, u1, v1, groove in view.grooves:
        pages.need(ROW)
        x = MARGIN + 3
        cells = ("—", groove.name, i18n.number(groove.width), i18n.number(groove.depth), i18n.number(round(u0, 2)),
                 i18n.number(round(v0, 2)), tr("groove {width} mm wide, {length} mm long",
                                               width=i18n.number(groove.width), length=i18n.number(groove.length)))
        for index, ((_, width), text) in enumerate(zip(COLUMNS, cells)):
            p.setPen(CATEGORY_COLORS["groove"] if index == 1 else QColor("#263445"))
            p.drawText(QRectF(x, pages.y, width - 4, ROW), Qt.AlignmentFlag.AlignVCenter, text)
            x += width
        pages.y += ROW
    for cut in getattr(view, "designs", ()):            # November 2026: a Formniture design, pass by pass
        if cut.kind == "floor":
            continue
        from mobilya.services.design_cnc import cut_name
        from formniture.domain.tools import describe, parse
        pages.need(ROW)
        x = MARGIN + 3
        u, v, _ = cut.vertices[0]
        cells = ("—", "Formniture: " + cut_name(cut), cut.tool, tr("through") if cut.through else
                 i18n.number(cut.depth), i18n.number(round(u, 2)), i18n.number(round(v, 2)),
                 describe(parse(cut.tool)) + (" · " + tr("square corners") if cut.sharp else ""))
        for index, ((_, width), text) in enumerate(zip(COLUMNS, cells)):
            p.setPen(CATEGORY_COLORS["design"] if index == 1 else QColor("#263445"))
            p.drawText(QRectF(x, pages.y, width - 4, ROW), Qt.AlignmentFlag.AlignVCenter, text)
            x += width
        pages.y += ROW
    for u0, v0, u1, v1, profile in getattr(view, "profiles", ()):     # November 2026: chamfers, roundovers, coves
        pages.need(ROW)
        x = MARGIN + 3
        cells = ("—", profile.name, i18n.number(profile.size), i18n.number(profile.size), i18n.number(round(u0, 2)),
                 i18n.number(round(v0, 2)), profile.tool)
        for index, ((_, width), text) in enumerate(zip(COLUMNS, cells)):
            p.setPen(CATEGORY_COLORS["profile"] if index == 1 else QColor("#263445"))
            p.drawText(QRectF(x, pages.y, width - 4, ROW), Qt.AlignmentFlag.AlignVCenter, text)
            x += width
        pages.y += ROW
    pages.y += 8


def write_drilling_pdf(entries: list[DrilledCabinet], target: Path, project: str = "") -> str:
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if not any(entry.plan.holes for entry in entries):
        raise FurnitureError(tr("There are no holes; the drilling plan cannot be made."))
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(DPI)
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                         QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
        writer.setTitle(tr("Drilling plan — {project}", project=project) if project else tr("Drilling plan"))
        writer.setCreator("FreeCAD Freeniture")
        painter = QPainter(writer)
        try:
            title = project or tr("Furniture project")
            pages = _Pages(writer, painter, title)
            pages.text(tr("Drilling plan — {project}", project=title), 16, True, height=30)
            pages.text(tr("Each face is seen from OUTSIDE; (0,0) is the lower-left corner, X to the right, Y up, "
                          "dimensions in mm. The numbers match the table. Check the fitting dimensions against your "
                          "own catalogue."),
                       8, color="#697b8f", wrap=True)
            pages.need(22)
            paint_legend(painter, QRectF(MARGIN, pages.y, PAGE_W - 2 * MARGIN, 18))
            pages.y += 26
            first = True
            for entry in entries:
                if not entry.plan.holes:
                    continue
                names = {p.role: p for p in entry.cabinet.parts()}
                if not first:
                    pages.need(PAGE_H)  # every further cabinet starts on a new page; the first one under the legend
                first = False
                pages.text(entry.label, 13, True, height=24)
                joints = getattr(entry, "joints", None)     # stage BP3: a bound part names its joints
                pages.text(tr("Joints: {connector} · {holes} holes · {parts} drilled parts",
                              connector=joints if joints is not None else connector_name(entry.cabinet.connector, entry.cabinet),
                              holes=len(entry.plan.holes), parts=len(entry.plan.roles())), 8, color="#697b8f",
                           wrap=joints is not None)
                for issue in entry.plan.issues:
                    pages.text("⚠ " + issue.message, 8, color="#8a5300", wrap=True)
                pages.y += 4
                for role in entry.plan.roles():
                    part = names[role]
                    length, width, thickness = part.cut_dimensions
                    part_id = entry.part_id(role)   # stage E1: the same ID as on the cut list and the labels
                    for view in entry.plan.shown_views(role):
                        height = face_height_for(view, PAGE_W - 2 * MARGIN, 330)
                        pages.need(height + ROW * 3)
                        size = "×".join(i18n.number(v) for v in (length, width, thickness))
                        title = ((f"{part_id}  " if part_id else "") +
                                 f"{part.display_name} — {view.name}   ·   {size} "
                                 f"{material_label(part.material)}   ·   " + tr("{count} holes", count=len(view.points))
                                 + (" · " + tr("{count} grooves", count=len(view.grooves)) if view.grooves else "")
                                 + (" · " + tr("{count} edge profiles", count=len(view.profiles))
                                    if view.profiles else "")
                                 + (" · " + tr("Formniture design") if view.designs else ""))
                        paint_face(painter, QRectF(MARGIN, pages.y, PAGE_W - 2 * MARGIN, height), view, title)
                        pages.y += height + 4
                        _table(pages, view)
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)
