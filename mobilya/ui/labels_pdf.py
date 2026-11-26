"""Label sheets as PDF (stage E2): one label per produced piece, on A4 sheets or roll labels.

Each label shows the part ID large, the part name, cabinet/piece and project, the finished size,
material and thickness, a small banding diagram (thick lines on banded edges: L1 front/bottom,
L2 top, W1 left, W2 right) with the grain arrow, the hole count, a Code 128 barcode of the ID, a QR
code of the ID and the project, and optionally the company name and logo. Everything is painted
in millimetres relative to the label, so the same code serves every label size and the preview.
"""
from pathlib import Path

from mobilya import i18n
from mobilya.ui.qt import QMarginsF, QPointF, QRectF, QSizeF, Qt
from mobilya.ui.qt import (
    QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen, font_points,
)

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.ui.pdf_files import publish, temporary_pdf
from mobilya.services.barcodes import BarcodeError, code128_modules, qr_matrix
from mobilya.services.labels import ELEMENTS, TEXT_FIELDS, TEXT_SIZES, Label, LabelOptions

RESOLUTION = 600            # dpi: crisp bars and QR modules
INK = QColor("#111111")
MUTED = QColor("#555555")
BAND = QColor("#c0392b")
QR_QUIET = 2                # modules of white around the QR code inside the label


def _font(painter: QPainter, points: float, bold: bool = False) -> QFont:
    font = QFont("Segoe UI")
    font.setPointSizeF(font_points(painter, max(points, 3.5)))
    font.setBold(bold)
    painter.setFont(font)
    return font


def _text(painter: QPainter, rect: QRectF, text: str, points: float, bold: bool = False,
          color: QColor = INK, align=Qt.AlignmentFlag.AlignLeft) -> None:
    _font(painter, points, bold)
    painter.setPen(color)
    elided = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width()))
    painter.drawText(rect, int(align | Qt.AlignmentFlag.AlignVCenter), elided)


def paint_code128(painter: QPainter, rect: QRectF, text: str) -> bool:
    """Bars across the rectangle (quiet zones included); False when the text cannot be encoded."""
    try:
        modules = code128_modules(text)
    except BarcodeError:
        return False
    module = rect.width() / len(modules)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(Qt.GlobalColor.black)
    start = None
    for index, dark in enumerate(modules + [False]):
        if dark and start is None:
            start = index
        elif not dark and start is not None:
            painter.drawRect(QRectF(rect.left() + start * module, rect.top(), (index - start) * module, rect.height()))
            start = None
    painter.setBrush(Qt.BrushStyle.NoBrush)
    return True


def paint_qr(painter: QPainter, rect: QRectF, text: str) -> bool:
    """A square QR code in the rectangle (its quiet zone inside); False when the text is too long."""
    try:
        matrix = qr_matrix(text)
    except BarcodeError:
        return False
    count = len(matrix) + 2 * QR_QUIET
    side = min(rect.width(), rect.height())
    module = side / count
    left = rect.left() + (rect.width() - side) / 2 + QR_QUIET * module
    top = rect.top() + QR_QUIET * module
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(Qt.GlobalColor.black)
    for y, row in enumerate(matrix):
        x = 0
        while x < len(row):
            if row[x]:
                run = x
                while run < len(row) and row[run]:
                    run += 1
                # A hair of overlap avoids hairline gaps between modules in some PDF viewers.
                painter.drawRect(QRectF(left + x * module, top + y * module, (run - x) * module + 0.01,
                                        module + 0.01))
                x = run
            else:
                x += 1
    painter.setBrush(Qt.BrushStyle.NoBrush)
    return True


def paint_band_diagram(painter: QPainter, rect: QRectF, label: Label, k: float) -> None:
    """The part as a rectangle (length horizontal): banded edges thick, grain as an arrow."""
    if rect.width() < 6 * k or rect.height() < 4 * k:
        return
    width = rect.width() * 0.86
    height = min(rect.height() * 0.62, width * 0.6)
    box = QRectF(rect.center().x() - width / 2, rect.top() + (rect.height() - height) / 2, width, height)
    thin = QPen(QColor("#9aa3ad"), max(0.15 * k, 1.0))
    thick = QPen(BAND, max(0.7 * k, 2.0))
    thick.setCapStyle(Qt.PenCapStyle.FlatCap)
    l1, l2, w1, w2 = label.edges
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if label.outline:                   # stage BP4: a shaped board: its outline in the rectangle it is cut from
        length, width = label.size[0] or 1.0, label.size[1] or 1.0
        points = [QPointF(box.left() + u / length * box.width(), box.bottom() - v / width * box.height())
                  for u, v in label.outline]
        dashed = QPen(QColor("#c3c9cf"), max(0.12 * k, 1.0), Qt.PenStyle.DashLine)
        painter.setPen(dashed)
        painter.drawRect(box)
        bands = list(label.outline_bands) + [False] * len(points)
        for index, start in enumerate(points):
            painter.setPen(thick if bands[index] else thin)
            painter.drawLine(start, points[(index + 1) % len(points)])
    else:
        for banded, start, end in ((l1, box.bottomLeft(), box.bottomRight()), (l2, box.topLeft(), box.topRight()),
                                   (w1, box.topLeft(), box.bottomLeft()), (w2, box.topRight(), box.bottomRight())):
            painter.setPen(thick if banded else thin)
            painter.drawLine(start, end)
    if label.grain:
        pen = QPen(MUTED, max(0.18 * k, 1.0))
        painter.setPen(pen)
        centre = box.center()
        if label.grain == "length":
            a, b = QPointF(box.left() + width * 0.2, centre.y()), QPointF(box.right() - width * 0.2, centre.y())
        else:
            a, b = QPointF(centre.x(), box.bottom() - height * 0.2), QPointF(centre.x(), box.top() + height * 0.2)
        painter.drawLine(a, b)
        head = 1.0 * k
        path = QPainterPath()
        if label.grain == "length":
            path.moveTo(b)
            path.lineTo(b.x() - head, b.y() - head * 0.6)
            path.lineTo(b.x() - head, b.y() + head * 0.6)
        else:
            path.moveTo(b)
            path.lineTo(b.x() - head * 0.6, b.y() + head)
            path.lineTo(b.x() + head * 0.6, b.y() + head)
        path.closeSubpath()
        painter.fillPath(path, MUTED)
    if any(label.edges) and label.band_thickness:
        _text(painter, QRectF(rect.left(), box.bottom(), rect.width(), rect.bottom() - box.bottom()),
              f"{label.band_code} · {i18n.number(label.band_thickness)} mm" if label.band_code else
              f"{i18n.number(label.band_thickness)} mm", 4.5, color=BAND, align=Qt.AlignmentFlag.AlignHCenter)


def paint_label(painter: QPainter, rect: QRectF, label: Label, options: LabelOptions, k: float,
                logo: QImage | None = None) -> None:
    """One label in ``rect`` (device units); ``k`` = device units per millimetre.

    ``options.design`` (E+) chooses the text lines, their order and size and the drawings; the
    default design is the stage E2 label. Without a right column (no QR, banding drawing or
    company) the text takes the full width; without a barcode it takes the full height.
    """
    design = options.design
    if design.free:                       # E++: every field in its own box
        paint_free(painter, rect, label, options, k, logo)
        return
    width, height = rect.width() / k, rect.height() / k
    scale = min(height / 38.1, width / 63.5) ** 0.5   # text grows gently with the label
    pad = max(1.5, height * 0.045)
    gap = 1.0
    company_shown = design.company and bool(options.company or logo is not None)
    right = design.qr or design.band or company_shown
    qr_side = min(height - 2 * pad, width * 0.3) * (0.74 if height < 45 else 0.62) if right else 0.0
    left = rect.left() + pad * k
    top = rect.top() + pad * k
    right_column = qr_side * k
    text_width = rect.width() - 2 * pad * k - right_column - (gap * k if right else 0.0)
    bar_height = max(4.5, height * 0.17) * k if design.barcode else 0.0
    # Right column: QR code, banding diagram, company.
    if right:
        qr_rect = QRectF(rect.right() - pad * k - right_column, top, right_column, right_column)
        if design.qr:
            paint_qr(painter, qr_rect, label.qr_text)
        company_height = (3.2 * k) if company_shown else 0
        below = qr_rect.bottom() + gap * k if design.qr else top
        diagram = QRectF(qr_rect.left(), below, right_column, rect.bottom() - pad * k - company_height - below)
        if design.band:
            paint_band_diagram(painter, diagram, label, k)
        if company_height:
            brand = QRectF(qr_rect.left() - 6 * k, rect.bottom() - pad * k - company_height, right_column + 6 * k,
                           company_height)
            if logo is not None and not logo.isNull():
                target = QRectF(brand.left(), brand.top(), brand.height() * logo.width() / max(logo.height(), 1),
                                brand.height())
                if target.width() > brand.width() * 0.5:
                    target.setWidth(brand.width() * 0.5)
                painter.drawImage(target, logo)
                brand.setLeft(target.right() + 0.5 * k)
            if options.company:
                _text(painter, brand, options.company, 5 * scale, color=MUTED, align=Qt.AlignmentFlag.AlignRight)
    # Left column: text lines, then the barcode at the bottom.
    lines = [(text, size * scale, bold, MUTED if muted else INK) for text, size, bold, muted in design.lines(label)]
    available = rect.bottom() - pad * k - bar_height - (gap * k if design.barcode else 0.0) - top
    weights = sum(size for _, size, _, _ in lines)
    y = top
    for text, size, bold, color in lines:
        line_height = available * size / weights
        _text(painter, QRectF(left, y, text_width, line_height), text, size, bold, color)
        y += line_height
    if label.part_id and design.barcode:
        paint_code128(painter, QRectF(left, rect.bottom() - pad * k - bar_height, text_width, bar_height),
                      label.part_id)


def _company(painter: QPainter, brand: QRectF, options: LabelOptions, scale: float, k: float,
             logo: QImage | None) -> None:
    if logo is not None and not logo.isNull():
        target = QRectF(brand.left(), brand.top(), brand.height() * logo.width() / max(logo.height(), 1),
                        brand.height())
        if target.width() > brand.width() * 0.5:
            target.setWidth(brand.width() * 0.5)
        painter.drawImage(target, logo)
        brand.setLeft(target.right() + 0.5 * k)
    if options.company:
        _text(painter, brand, options.company, 5 * scale, color=MUTED, align=Qt.AlignmentFlag.AlignRight)


POINT_MM = 25.4 / 72


def paint_free(painter: QPainter, rect: QRectF, label: Label, options: LabelOptions, k: float,
               logo: QImage | None = None) -> None:
    """E++: a label with freely placed fields: each shown element in its box (``LabelDesign.box``), text at the
    size the design gives it (smaller only when its box is too low for it), left-aligned and shortened with "…"."""
    design = options.design
    size = (rect.width() / k, rect.height() / k)
    scale = min(size[1] / 38.1, size[0] / 63.5) ** 0.5
    company_shown = design.company and bool(options.company or logo is not None)
    base = {key: (points, bold, muted) for key, points, bold, muted in TEXT_FIELDS}
    sizes = {item.key: item.size for item in design.fields}
    texts = design.texts(label)
    for key in ELEMENTS:
        if not design.shown(key, company_shown):
            continue
        x, y, w, h = design.box(key, size, company_shown)
        box = QRectF(rect.left() + x * k, rect.top() + y * k, w * k, h * k)
        if key == "barcode":
            if label.part_id:
                paint_code128(painter, box, label.part_id)
        elif key == "qr":
            paint_qr(painter, box, label.qr_text)
        elif key == "band":
            paint_band_diagram(painter, box, label, k)
        elif key == "company":
            _company(painter, box, options, scale, k, logo)
        else:
            points, bold, muted = base[key]
            points = min(points * TEXT_SIZES[sizes[key]] * scale, h / POINT_MM / 1.2)
            _text(painter, box, texts[key], points, bold, MUTED if muted else INK)


def load_logo(path: str) -> QImage | None:
    if not path:
        return None
    image = QImage(path)
    return None if image.isNull() else image


def write_labels_pdf(labels: list[Label], target: Path, options: LabelOptions, title: str = "") -> str:
    """Every label in order; never overwrites a file. Returns the path."""
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise FurnitureError(tr("An absolute .pdf output path is required."))
    if target.exists():
        raise FurnitureError(tr("The PDF file already exists; choose another name."))
    if not labels:
        raise FurnitureError(tr("There are no parts to label."))
    layout = options.layout
    layout.check()
    target.parent.mkdir(parents=True, exist_ok=True)
    with temporary_pdf(target) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setResolution(RESOLUTION)
        page = QPageSize(QSizeF(*layout.page), QPageSize.Unit.Millimeter, "", QPageSize.SizeMatchPolicy.ExactMatch)
        writer.setPageLayout(QPageLayout(page, QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0),
                                         QPageLayout.Unit.Millimeter))
        writer.setTitle(title or tr("Part labels"))
        writer.setCreator("FreeCAD Freeniture")
        k = RESOLUTION / 25.4
        logo = load_logo(options.logo)
        painter = QPainter(writer)
        try:
            for index, label in enumerate(labels):
                slot = index + options.skip
                if index and slot % layout.per_page == 0:
                    writer.newPage()
                x, y = layout.position(slot)
                rect = QRectF(x * k, y * k, layout.label[0] * k, layout.label[1] * k)
                paint_label(painter, rect, label, options, k, logo)
        finally:
            painter.end()
            del painter, writer
        publish(temporary, target)
    return str(target)


def label_image(label: Label, options: LabelOptions, pixels_per_mm: float = 6.0) -> QImage:
    """A preview of one label (white background, thin outline) for the interface."""
    width, height = options.layout.label
    image = QImage(int(width * pixels_per_mm) + 2, int(height * pixels_per_mm) + 2, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    try:
        rect = QRectF(1, 1, width * pixels_per_mm, height * pixels_per_mm)
        paint_label(painter, rect, label, options, pixels_per_mm, load_logo(options.logo))
        painter.setPen(QPen(QColor("#b8c2cc"), 1))
        painter.drawRect(rect)
    finally:
        painter.end()
    return image
