"""Stage BP5: the pictures of the own templates — the code-drawn outline of a template's boards (lists, the template
choice, the dialogs) and two drawings for the "Your own template" lesson (``tip_drawings.DRAWINGS``).

The outline is the template's boards seen from the front (``services.own_templates.outline``: rectangles in mm),
scaled into the space given, in the colours of the palette it is shown with: the carcass and the shelves of a cabinet
in the ink's tints, the bound parts in the bound boards' wood colour, a box of faces as a dashed blue frame, the
fronts as thin outlines (the inside stays visible).
"""
from typing import Any

from mobilya.ui.qt import QBrush, QColor, QImage, QPainter, QPalette, QPen, QPixmap, QRectF, Qt

WOOD = QColor(214, 184, 135)          # the bound boards' colour in 3D (cad.bound.COLOR)
BOX = QColor("#3a8ad6")


def paint_outline(painter: QPainter, rect: QRectF, outline: dict[str, Any], palette: QPalette | None = None) -> None:
    """The template's boards seen from the front, fitted into ``rect`` (nothing when there is no outline)."""
    boards = (outline or {}).get("boards") or []
    width, height = ((outline or {}).get("size") or [0, 0])[:2]
    if not boards or width <= 0 or height <= 0:
        return
    palette = palette or QPalette()
    ink = palette.color(QPalette.ColorRole.Text)
    margin = 2.0
    scale = min((rect.width() - 2 * margin) / width, (rect.height() - 2 * margin) / height)
    left = rect.x() + (rect.width() - width * scale) / 2
    bottom = rect.y() + (rect.height() + height * scale) / 2
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for x, z, w, h, kind in boards:
        box = QRectF(left + x * scale, bottom - (z + h) * scale, max(w * scale, 0.8), max(h * scale, 0.8))
        pen = QPen(ink)
        pen.setCosmetic(True)
        pen.setWidthF(0.8)
        if kind == "box":
            pen = QPen(BOX)
            pen.setCosmetic(True)
            pen.setWidthF(1.2)
            pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        elif kind == "front":
            pen.setStyle(Qt.PenStyle.DotLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        elif kind == "bound":
            painter.setPen(pen)
            painter.setBrush(QBrush(WOOD))
        else:
            fill = QColor(ink)
            fill.setAlpha(28 if kind == "back" else 70)
            painter.setPen(pen)
            painter.setBrush(QBrush(fill))
        painter.drawRect(box)
    painter.restore()


def outline_image(outline: dict[str, Any], width: int = 96, height: int = 96, palette: QPalette | None = None,
                  background: bool = True) -> QImage:
    palette = palette or QPalette()
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(palette.color(QPalette.ColorRole.Base) if background else QColor(0, 0, 0, 0))
    painter = QPainter(image)
    paint_outline(painter, QRectF(0, 0, width, height), outline, palette)
    painter.end()
    return image


def outline_pixmap(outline: dict[str, Any], size: int = 48, palette: QPalette | None = None) -> QPixmap:
    return QPixmap.fromImage(outline_image(outline, size, size, palette, background=False))


# ---------------------------------------------------------------------------------------------- lesson drawings
def own_template(c: Any) -> None:
    """A cabinet with its bound shelves and partition, kept as a template (a bookmark ribbon)."""
    c.board(30, 14, 100, 112, None, c.tint(c.ink, 14))
    c.board(36, 20, 88, 100, c.soft, c.paper)
    c.board(78, 20, 6, 100, c.accent, c.tint(c.accent, 90))
    for y in (46, 72, 98):
        c.board(36, y, 42, 5, c.accent, c.tint(c.accent, 90))
    c.poly([(150, 30), (210, 30), (210, 110), (180, 92), (150, 110)], c.blue, c.tint(c.blue, 45), 1.6)
    c.arrow(132, 70, 148, 70)


def own_template_make(c: Any) -> None:
    """The same design made again wider and higher: the bound parts follow."""
    c.board(14, 54, 60, 72, None, c.tint(c.ink, 14))
    c.board(42, 54, 4, 72, c.accent, c.tint(c.accent, 90))
    for y in (72, 90, 108):
        c.board(17, y, 25, 3, c.accent, c.tint(c.accent, 90))
    c.arrow(82, 90, 104, 90)
    c.board(110, 14, 118, 112, None, c.tint(c.ink, 14))
    c.board(167, 14, 4, 112, c.accent, c.tint(c.accent, 90))
    for y in (36, 58, 80, 102):
        c.board(113, y, 54, 3, c.accent, c.tint(c.accent, 90))
    c.dim(110, 132, 228, 132, "W", -6)


DRAWINGS = {"own_template": own_template, "own_template_make": own_template_make}

__all__ = ["DRAWINGS", "outline_image", "outline_pixmap", "paint_outline"]
