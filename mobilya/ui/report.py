"""Printable production report (PDF): drawings, cut list, banding, hardware, sheets, cost."""
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from mobilya.domain.material_names import shown as material_label
from mobilya import units
from mobilya.ui.qt import QAbstractTextDocumentLayout, QGuiApplication, QMarginsF, QPalette, QRectF, QSizeF, Qt, QUrl
from mobilya.ui.qt import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument

from mobilya.domain.cabinet import Cabinet, base_name, handle_name, overlay_name
from mobilya.domain.drilling import model_plan
from mobilya.domain.production import compact_ids
from mobilya.errors import FurnitureError
from mobilya.i18n import money as i18n_money, number, tr
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.services.cutlist import EXCEPTION_MARK, GRAIN_TEXT, exception_marks, is_marked, unit_ids
from mobilya.services.project import ProjectAnalysis, spec_of
from mobilya.ui.drawings import paint_cabinet, paint_sheet, shape_outlines, sheet_title

SHARPNESS = 3                   # pixels per drawing unit of the report's pictures (about 450 dpi on the page)
CSS = """
body { font-family: 'Segoe UI'; font-size: 8.5pt; color: #263445; }
h1 { font-size: 17pt; margin: 0 0 4px 0; }
h2 { font-size: 12pt; margin: 14px 0 4px 0; color: #205d90; }
h3 { font-size: 10pt; margin: 10px 0 3px 0; }
table { border-collapse: collapse; }
th { background: #e8edf4; text-align: left; padding: 3px 5px; white-space: nowrap; }
td { padding: 2px 5px; border-bottom: 1px solid #d7dee8; }
td.n { text-align: right; white-space: nowrap; }
td.k { white-space: nowrap; }
th.cap { background: white; font-size: 10pt; padding: 10px 0 3px 0; }
.muted { color: #697b8f; }
.warn { color: #9a5a00; }
"""


def money(value: float) -> str:
    """An amount the way the language writes it: "1.500,00" in Turkish, "1,500.00" in English."""
    return i18n_money(value)


def _number(value: float) -> str:
    return number(value)


def _image(width: int, height: int) -> tuple[QImage, QPainter]:
    """A white picture of ``width`` × ``height`` drawing units, painted at ``SHARPNESS`` times as many pixels (with
    smooth lines), so the drawings stay crisp and dark when the page shows them at print size."""
    image = QImage(width * SHARPNESS, height * SHARPNESS, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.scale(SHARPNESS, SHARPNESS)
    return image, painter


def _img(name: str, image: QImage, width: int = 640) -> str:
    # Both sizes: Qt5 would reserve the original height when only the width is given.
    return f"<img src='img://{name}' width='{width}' height='{round(image.height() * width / image.width())}'>"


def _table(headers: list[str], rows: list[list[str]], numeric: set[int] = frozenset(),
           wrap: set[int] | None = None, caption: str = "") -> str:
    """A table of the report. Headers, numbers and sizes never break over two lines: a saw operator must not read
    a width of 552 printed as "55" over "2". Only the columns in ``wrap`` (names, descriptions) may wrap; without
    ``wrap`` every column that is not numeric may. A line break in a cell starts a new line. The header rows (the
    ``caption`` first, when given) repeat on every page the table runs over and never stay alone at a page foot."""
    def cell(index: int, text: str) -> str:
        content = escape(text).replace("\n", "<br>")
        if index in numeric:
            return f"<td class='n'>{content}</td>"
        if wrap is not None and index not in wrap:
            return f"<td class='k'>{content}</td>"
        return f"<td>{content}</td>"
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    title = f"<tr><th class='cap' colspan='{len(headers)}'>{escape(caption)}</th></tr>" if caption else ""
    body = "".join("<tr>" + "".join(cell(i, c) for i, c in enumerate(row)) + "</tr>" for row in rows)
    return f"<table width='100%'><thead>{title}<tr>{head}</tr></thead>{body}</table>"


def _supplier(material: str) -> str:
    """A decor colour's makers' decors (the supplier's names) on a line of its own; "" for any other board."""
    from mobilya.domain.material_names import supplier
    names = supplier(material)
    return "<br><span class='muted'>" + escape(tr("Supplier's name: {names}", names=names)) + "</span>" if names else ""


def _base_text(cabinet: Cabinet) -> str:
    if not cabinet.plinth_height:
        return "–"
    if cabinet.on_feet:                 # November 2026: the legs by their model
        from mobilya.domain.legs import model_name
        return f"{model_name(cabinet.leg_model)} {number(cabinet.plinth_height)}"
    return f"{base_name(cabinet.base_type)} {number(cabinet.plinth_height)}"


def _shelves(cabinet: Cabinet) -> int:
    """Shelves of every bay (the two boards of an L shelf count once)."""
    return sum(1 for p in cabinet.parts() if p.group == "shelf" and not p.role.endswith("_b"))


def _fronts_text(cabinet: Cabinet) -> str:
    if not cabinet.has_fronts:
        return "–"
    style = tr("framed") if cabinet.door_count and cabinet.door_style == "framed" else ""
    return ", ".join(filter(None, [overlay_name(cabinet.door_overlay), style, handle_name(cabinet.handle_type)]))


def build_document(analysis: ProjectAnalysis | None, project: dict[str, Any], show_fronts: bool = True
                   ) -> QTextDocument:
    document = QTextDocument()
    font = QFont("Segoe UI")
    font.setPointSizeF(8.5)
    document.setDefaultFont(font)
    document.setDefaultStyleSheet(CSS)
    html = [f"<h1>{escape(project.get('label') or tr('Furniture project'))}</h1>",
            f"<p class='muted'>{datetime.now():%d.%m.%Y %H:%M} · "
            f"{escape(project.get('file') or tr('FreeCAD document not saved yet'))}</p>"]
    bound = list(getattr(analysis, "bound", None) or []) if analysis is not None else []
    if analysis is None or not (analysis.models or bound):
        document.setHtml("".join(html))
        return document
    if analysis.models:
        html.append(f"<h2>{tr('Cabinets')}</h2>")
        html.append(_table(
            [tr("Cabinet"), units.header(tr("W × H × D (mm)")), tr("Shelves"), tr("Doors"), tr("Drawers"), tr("Base"),
             tr("Fronts"), tr("Position X/Z"), tr("Parts")],
            [[m.get("label", m["name"]), units.sizes((spec_of(m).width, spec_of(m).height, spec_of(m).depth)),
              str(_shelves(spec_of(m))), str(spec_of(m).total_doors),
              str(spec_of(m).total_drawers), _base_text(spec_of(m)), _fronts_text(spec_of(m)),
              f"{units.size(m.get('placement', {}).get('x', 0))} / {units.size(m.get('placement', {}).get('z', 0))}",
              str(m["part_count"])]
             for m in analysis.models], numeric={2, 3, 4, 8}, wrap={0, 5, 6}))
        html.append("<p>" + tr("Total {parts} parts · board area {area} m²", parts=analysis.part_count,
                               area=f"{analysis.panel_area_m2:.2f}") + "</p>")
        for index, model in enumerate(analysis.models):
            # Modest pixel size keeps drawing text legible once scaled into the page.
            image, painter = _image(1000, 440)
            paint_cabinet(painter, QRectF(8, 8, 984, 424), spec_of(model), show_fronts,
                          model.get("placement", {}).get("z", 0.0))
            painter.end()
            name = f"cabinet{index}"
            document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(f"img://{name}"), image)
            html.append(f"<h3>{escape(model.get('label', model['name']))}</h3><p>{_img(name, image)}</p>")
    if bound:                                   # stage BP1: the bound parts
        html.append(_bound_html(bound, analysis.project_code))
        if not analysis.models:
            html.append("<p>" + tr("Total {parts} parts · board area {area} m²", parts=analysis.part_count,
                                   area=f"{analysis.panel_area_m2:.2f}") + "</p>")
    if analysis.warnings:
        html.append(f"<h2>{tr('Design warnings')}</h2><ul>" + "".join(
            f"<li class='warn'>{escape(label)}: {escape(w.message)}</li>" for label, w in analysis.warnings) + "</ul>")

    html.append(f"<h2>{tr('Cut list')}</h2><p class='muted'>" + (tr(
        "Dimensions in inches (thicknesses in mm). Length/width are finished sizes; the cut size subtracts the edge "
        "band thickness. Band: number of banded edges along the length/width.") if units.imperial() else tr(
        "Dimensions in mm. Length/width are finished sizes; the cut size subtracts the edge band thickness. Band: "
        "number of banded edges along the length/width.")) + "</p>")
    materials = sorted({(r.material, r.thickness) for r in analysis.grouped}, key=lambda k: (k[0].casefold(), -k[1]))
    # Stage O2: a mark column for the parts made differently from the rule, only when the project has some.
    marks = exception_marks(analysis.models, analysis.rows, unit_ids(analysis.models, analysis.project_code)
                            if analysis.project_code else None)
    if marks:
        html.append("<p class='muted'>" + escape(tr("{mark} = made differently from the rule (part exception).",
                                                    mark=EXCEPTION_MARK)) + "</p>")
    for material, thickness in materials:
        rows = [r for r in analysis.grouped if r.material == material and r.thickness == thickness]
        headers = [tr("Part"), tr("Cabinet"), tr("Qty"), tr("cut|Length"), tr("cut|Width"), tr("Band L/W"), tr("Grain"),
                   tr("Cut length"), tr("Cut width"), tr("Part ID")]
        # The part IDs of one cabinet stay on one line (never broken at a hyphen); each cabinet gets its own line.
        cells = [[r.part_name, r.cabinet, str(r.quantity), units.size(r.length), units.size(r.width),
                  f"{r.band_length}/{r.band_width}" + (f" ({number(r.band_thickness)})" if r.band_thickness else ""),
                  GRAIN_TEXT()[r.grain], units.size(r.cut_length), units.size(r.cut_width),
                  compact_ids(r.part_id).replace(" · ", "\n")] for r in rows]
        if marks:
            headers.append(EXCEPTION_MARK)
            for row, line in zip(rows, cells):
                line.append(EXCEPTION_MARK if is_marked(row, marks) else "")
        # The material heading is the first header row: it never stays alone at the foot of a page, and it repeats
        # with the column headers on every page the table runs over.
        html.append(_table(headers, cells, numeric={2, 3, 4, 7, 8}, wrap={0, 1, 9},
                           caption=f"{material_label(material)} {number(thickness)} mm"))
    if analysis.band_totals:
        html.append(f"<h3>{tr('Edge band')}</h3>" + _table(
            [tr("Band"), tr("Metres")], [[f"PVC {number(t)} mm", number(m, ".2f")] for t, m in sorted(analysis.band_totals.items())], {1}))

    html.append(f"<h2>{tr('Holes')}</h2><p class='muted'>" +
                tr("A detailed, numbered drilling plan and the CNC files are exported from the Holes tab.") + "</p>")
    drill_rows = []
    for model in analysis.models:
        spec = spec_of(model)
        plan = model_plan(model, spec)              # stage BP3: with the holes of bound parts' joints
        names = {p.role: p.display_name for p in spec.parts()}
        for role in plan.roles():
            holes = plan.for_role(role)
            faces = len({h.face for h in holes})
            drill_rows.append([model.get("label", model["name"]), names[role], str(len(holes)), str(faces)])
    html.append(_table([tr("Cabinet"), tr("Part"), tr("Holes"), tr("Faces")], drill_rows, {2, 3}))
    html.append(f"<h2>{tr('Hardware')}</h2>")
    html.append(_table([tr("Item"), tr("Quantity"), tr("Unit")],
                       [[h.name, str(h.quantity), h.unit] for h in analysis.hardware], {1}))
    html.append(_appliance_hint(analysis, project.get("appliance_types")))
    html.append(f"<h3>{tr('Drilling and assembly notes')}</h3><ul>" +
                "".join(f"<li>{escape(n)}</li>" for n in analysis.drilling) + "</ul>")

    layouts = analysis.nesting.layouts
    html.append(f"<h2>{tr('Sheet plan')}</h2>" + (
        "<p class='muted'>" + tr("Guillotine cuts; saw kerf {kerf} mm, edge trim {trim} mm.",
                                 kerf=f"{layouts[0].kerf:g}", trim=f"{layouts[0].trim:g}") + "</p>" if layouts else ""))
    for problem in analysis.nesting.oversized:
        html.append("<p class='warn'>" + escape(tr("Part that does not fit on a sheet: {part}", part=problem)) + "</p>")
    # November 2026: per board the waste and the offcuts worth keeping (green on the sheets).
    from mobilya.services.nesting import offcuts, summaries
    from mobilya.ui.drawings import sheet_summary_text
    found = sorted(summaries(analysis.nesting).items())
    if found:                   # December 2026: a decor colour's supplier names under it, for the sheet order
        html.append("<ul>" + "".join(f"<li>{escape(sheet_summary_text(m, t, s))}{_supplier(m)}</li>"
                                     for (m, t), s in found) + "</ul>")
    for index, layout in enumerate(layouts, 1):
        image, painter = _image(1000, int(1000 * layout.sheet_width / layout.sheet_length) + 30)
        paint_sheet(painter, QRectF(4, 4, 992, image.height() / SHARPNESS - 8), layout,
                    sheet_title(layout, index, len(layouts)),
                    shape_outlines(analysis.rows), offcuts(layout))
        painter.end()
        name = f"sheet{index}"
        document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(f"img://{name}"), image)
        html.append(f"<p>{_img(name, image)}</p>")

    cost = analysis.cost
    html.append(f"<h2>{tr('Cost estimate')}</h2>")
    html.append(_table(
        [tr("Item"), tr("Description"), tr("Quantity"), tr("Unit price"), tr("Amount")],
        [[line.category, line.description + ("" if line.included else " (" + tr("not included") + ")"),
          f"{number(line.quantity)} {line.unit}", money(line.unit_price) if line.unit_price else "—",
          (money(line.total) if line.included else "—") if line.priced else "—"]
         for line in cost.lines], {2, 3, 4}))
    html.append("<p><b>" + escape(tr("Total: {total} {currency}", total=money(cost.total), currency=cost.currency))
                + "</b>" + (" <span class='warn'>" + tr("({count} items have no price)", count=len(cost.unpriced))
                            + "</span>" if cost.unpriced else "")
                + "</p><p class='muted'>" + tr("Prices come from your catalog; labour and VAT are not included.")
                + "</p>")
    document.setHtml("".join(html))
    return document


def _bound_html(models: list, project_code: str) -> str:
    """Stage BP1: every bound part with its board, pieces, the faces it is bound to and its state."""
    from mobilya.services import bound as service
    units = service.unit_ids(models, project_code)
    rows = []
    for model in models:
        labels = model.get("labels") or {}
        faces = " · ".join(labels[slot] for slot in ("start", "a1", "a2", "b1", "b2") if labels.get(slot))
        state = service.state_text(model)
        if model.get("orphans"):
            state += ": " + "; ".join(model["orphans"])
        rows.append([units.get(model["name"], ""), model.get("label", model["name"]), service.model_summary(model),
                     faces, state])
    return f"<h2>{tr('Bound parts')}</h2>" + _table([tr("Unit"), tr("Name"), tr("Board"), tr("Faces"), tr("State")],
                                                  rows, set())


def _appliance_hint(analysis: ProjectAnalysis, types: Any = None) -> str:
    """Stage K: the appliances are bought, not made; the report names them and points to the appliance list."""
    from mobilya.domain.appliances import DEFAULT_APPLIANCES
    from mobilya.services.kitchen import appliance_rows
    rows = appliance_rows(analysis.models, types or DEFAULT_APPLIANCES, project_code=analysis.project_code)
    if not rows:
        return ""
    labels = {m["name"]: m.get("label", m["name"]) for m in analysis.models}
    return (f"<h3>{tr('Appliances')}</h3><p class='muted'>" + tr(
        "Bought, not made: not in the cut list, the sheet plan or the cost. The appliance list (Room tab) gives "
        "their sizes and niches for ordering.") + "</p>" + _table(
        [tr("Appliance"), tr("Cabinet"), tr("Size (mm)"), tr("Fits in")],
        [[r.appliance, labels.get(r.unit, r.unit), r.size, r.fit] for r in rows]))


def paginate(document: QTextDocument, writer: QPdfWriter) -> tuple:
    """Lay the document out in pages of the writer: (scale, paint rectangle, footer height, page body size)."""
    screen = QGuiApplication.primaryScreen()
    scale = writer.resolution() / (screen.logicalDotsPerInchY() if screen else 96.0)
    rect = writer.pageLayout().paintRectPixels(writer.resolution())
    footer = writer.resolution() * 0.3
    body = QSizeF(rect.width() / scale, (rect.height() - footer) / scale)
    document.setPageSize(body)
    return scale, rect, footer, body


def a4_writer(target: Path) -> QPdfWriter:
    """The A4 portrait page of the report (14 mm margins, 150 dpi)."""
    writer = QPdfWriter(str(target))
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                     QMarginsF(14, 14, 14, 14), QPageLayout.Unit.Millimeter))
    writer.setResolution(150)
    if writer.logicalDpiY() != writer.resolution():  # PySide2 reports 72 dpi whatever is set
        writer.setResolution(writer.logicalDpiY())
    return writer


def _print(document: QTextDocument, writer: QPdfWriter) -> None:
    """Paint the document page by page with page numbers, the same on Qt5 and Qt6.

    ``QTextDocument.print_`` writes blank pages with PySide2 (FreeCAD 1.0). The text is laid out at
    screen resolution and scaled to the PDF; black text on white paper whatever the desktop theme.
    """
    scale, rect, footer, body = paginate(document, writer)
    pages = document.pageCount()
    context = QAbstractTextDocumentLayout.PaintContext()
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Text, QColor("black"))
    context.palette = palette
    painter = QPainter(writer)
    try:
        for index in range(pages):
            if index:
                writer.newPage()
            top = index * body.height()
            painter.save()
            painter.scale(scale, scale)
            painter.setClipRect(QRectF(0, 0, body.width(), body.height()))
            painter.translate(0, -top)
            context.clip = QRectF(0, top, body.width(), body.height())
            document.documentLayout().draw(painter, context)
            painter.restore()
            painter.setPen(QColor("#6b7785"))
            painter.drawText(QRectF(0, rect.height() - footer, rect.width(), footer),
                             int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), f"{index + 1} / {pages}")
    finally:
        painter.end()


def write_pdf(analysis: ProjectAnalysis | None, project: dict[str, Any], target: Path, show_fronts: bool = True
              ) -> str:
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if not (analysis and (analysis.models or getattr(analysis, "bound", None))):
        raise FurnitureError(tr("The report needs at least one cabinet in the project."))
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = a4_writer(temporary)
        writer.setTitle(project.get("label") or tr("Furniture project"))
        writer.setCreator("FreeCAD Freeniture")
        document = build_document(analysis, project, show_fronts)
        try:
            _print(document, writer)
        finally:
            del writer
        publish(temporary, target)
    return str(target)
