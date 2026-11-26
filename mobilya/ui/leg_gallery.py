"""The legs as small pictures (November 2026): a gallery to choose a leg model from, and a picture of the chosen leg.

Each picture is the leg seen from the side, painted from the same solids as the 3D model (``domain.legs.shape``) in
its colour, so the gallery, the 3D view and the drawings show the same leg.
"""
import math
from typing import Any

from mobilya.domain.legs import FINISHES, GROUPS, MODELS, model_name, shape
from mobilya.i18n import tr
from mobilya.ui.qt import (
    QBrush, QButtonGroup, QColor, QGridLayout, QIcon, QLabel, QLinearGradient, QPainter, QPen, QPixmap, QPointF,
    QPolygonF, QRectF, QSize, QSizePolicy, Qt,
    QToolButton, QWidget, Signal,
)

ICON = QSize(56, 64)
COLUMNS = 4


def _outline(solid: tuple, at) -> QPolygonF:
    """A solid seen from the side (along X: depth across, height up) as a polygon on the picture."""
    kind, origin, size, direction = solid
    if kind == "box":
        y0, z0 = origin[1], origin[2]
        y1, z1 = y0 + size[1], z0 + size[2]
        return QPolygonF([at(y0, z0), at(y1, z0), at(y1, z1), at(y0, z1)])
    start, length = origin, size[1]
    end = [o + d * length for o, d in zip(start, direction)]
    widths = (size[0], size[2] if kind in ("cone", "frustum") else size[0])
    du, dv = end[1] - start[1], end[2] - start[2]
    norm = math.hypot(du, dv) or 1.0
    across = (-dv / norm, du / norm)
    points = []
    for point, width, sign in ((start, widths[0], 1), (end, widths[1], 1), (end, widths[1], -1),
                               (start, widths[0], -1)):
        half = width / 2 * sign
        points.append(at(point[1] + across[0] * half, point[2] + across[1] * half))
    return QPolygonF(points)


def leg_pixmap(model: str, height: float = 0.0, top: float = 0.0, bottom: float = 0.0, colour: str = "",
               accent: str = "", size: QSize = ICON, floor: bool = True, rods: int = 2) -> QPixmap:
    """The leg from the side on a transparent picture of `size`, standing on a floor line."""
    leg = MODELS[model]
    height = height or leg.heights[2]
    pieces = shape(model, 0.0, 0.0, height, top, bottom, rods)
    solids = [(piece, s) for piece, group in pieces for s in group]
    low_y = min(_outline(s, lambda y, z: QPointF(y, z)).boundingRect().left() for _, s in solids)
    high_y = max(_outline(s, lambda y, z: QPointF(y, z)).boundingRect().right() for _, s in solids)
    margin = 4.0
    room_w, room_h = size.width() - 2 * margin, size.height() - 2 * margin - (3 if floor else 0)
    scale = min(room_w / max(high_y - low_y, 1.0), room_h / max(height, 1.0))
    centre = (low_y + high_y) / 2
    base = size.height() - margin - (3 if floor else 0)

    def at(y: float, z: float) -> QPointF:
        return QPointF(size.width() / 2 + (y - centre) * scale, base - z * scale)

    picture = QPixmap(size)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    body = FINISHES[colour or leg.colours[0]].rgb
    tip = FINISHES[accent or (leg.accents[0] if leg.accents else leg.colours[0])].rgb
    if floor:                       # the underside of the cabinet the leg carries
        painter.fillRect(QRectF(margin, at(0, height).y() - 4, size.width() - 2 * margin, 4), QColor("#c9c4b8"))
    for piece, solid in solids:
        fill = QColor.fromRgbF(*(tip if piece == "tip" else body))
        outline = _outline(solid, at)
        painter.setPen(QPen(fill.darker(160), 1.0))
        if solid[0] in ("cylinder", "cone"):        # round: lighter on the left, darker on the right
            box = outline.boundingRect()
            light = QLinearGradient(box.left(), 0, box.right(), 0)
            light.setColorAt(0.0, fill.lighter(125))
            light.setColorAt(0.45, fill)
            light.setColorAt(1.0, fill.darker(135))
            painter.setBrush(QBrush(light))
        else:
            painter.setBrush(fill)
        painter.drawPolygon(outline)
        if solid[0] == "frustum":                  # square: the edge between two faces, seen corner on
            top_mid = (outline[0] + outline[3]) / 2
            bottom_mid = (outline[1] + outline[2]) / 2
            painter.setPen(QPen(fill.darker(140), 1.0))
            painter.drawLine(top_mid, bottom_mid)
    if floor:
        painter.setPen(QPen(QColor("#8a9099"), 1.5))
        painter.drawLine(QPointF(margin, base + 1.5), QPointF(size.width() - margin, base + 1.5))
    painter.end()
    return picture


def swatch(finish: str, side: int = 14) -> QIcon:
    """A small square of a leg colour, for the colour lists."""
    picture = QPixmap(side, side)
    picture.fill(QColor.fromRgbF(*FINISHES[finish].rgb))
    return QIcon(picture)


class LegGallery(QWidget):
    """Every leg model as a picture button in a grid, grouped as the catalogue groups them (hidden, glides, furniture
    legs, solid wood and metal, luxury); a combo-box like API (currentData, findData, setCurrentIndex)."""

    currentIndexChanged = Signal(int)

    def __init__(self, title: str = "") -> None:
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(2)
        if title:                       # the row's label above the pictures: they take the whole width
            grid.addWidget(QLabel(title), 0, 0, 1, COLUMNS)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._keys: list[str] = []
        self._buttons: dict[str, QToolButton] = {}
        self._headings: dict[str, QLabel] = {}
        row = 1
        for group, heading_text in GROUPS.items():
            heading = QLabel(tr(heading_text))
            heading.setObjectName("hint")
            grid.addWidget(heading, row, 0, 1, COLUMNS)
            self._headings[group] = heading
            row += 1
            keys = [k for k, m in MODELS.items() if m.group == group]
            for index, key in enumerate(keys):
                button = QToolButton()
                button.setCheckable(True)
                button.setObjectName("leg")
                # A glide is 4–7 mm thin: its picture shows it thicker, the preview at its own size.
                button.setIcon(QIcon(leg_pixmap(key, 14.0 if key == "glide" else 0.0)))
                button.setIconSize(ICON)
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                button.setText(_short(tr(MODELS[key].short)))
                button.setToolTip(f"<b>{model_name(key)}</b><br>{tr(MODELS[key].note)}")
                button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
                self._group.addButton(button, len(self._keys))
                self._keys.append(key)
                self._buttons[key] = button
                grid.addWidget(button, row + index // COLUMNS, index % COLUMNS)
            row += (len(keys) + COLUMNS - 1) // COLUMNS
        self._buttons[self._keys[0]].setChecked(True)
        self._group.idClicked.connect(self.currentIndexChanged.emit)

    def buttons(self) -> list[QToolButton]:
        return list(self._buttons.values())

    def button(self, key: str) -> QToolButton:
        return self._buttons[key]

    def currentIndex(self) -> int:  # noqa: N802 - Qt naming
        return max(self._group.checkedId(), 0)

    def currentData(self) -> str:  # noqa: N802
        return self._keys[self.currentIndex()]

    def findData(self, key: Any) -> int:  # noqa: N802
        return self._keys.index(key) if key in self._keys else -1

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        if 0 <= index < len(self._keys) and index != self.currentIndex():
            self._group.button(index).setChecked(True)
            self.currentIndexChanged.emit(index)

    def offer(self, keys: set[str]) -> None:
        """Show only these models (behind a plinth: the hidden adjustable legs); a group without one is hidden."""
        for key, button in self._buttons.items():
            button.setVisible(key in keys)
        for group in GROUPS:
            self._headings[group].setVisible(any(MODELS[k].group == group and k in keys for k in self._keys))


def _short(name: str, width: int = 12) -> str:
    """A model's name on two lines at most under its picture."""
    words, lines = name.split(), [""]
    for word in words:
        if lines[-1] and len(lines[-1]) + 1 + len(word) > width:
            if len(lines) == 2:
                lines[-1] += "…"
                break
            lines.append(word)
        else:
            lines[-1] = f"{lines[-1]} {word}".strip()
    return "\n".join(lines)
