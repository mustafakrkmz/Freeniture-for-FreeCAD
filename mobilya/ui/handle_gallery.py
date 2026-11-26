"""The handles as small pictures (November 2026): a gallery to choose a handle model from, and a picture of the chosen
handle.

Each picture is the handle seen from the front on a piece of door, painted from the same solids as the 3D model
(``domain.handles.shape``) in its colour, with the shadow it casts; the gallery, the 3D view and the drawings show the
same handle.
"""
from typing import Any

from mobilya.domain.handles import GROUPS, MODELS, finish_of, model_name, shape
from mobilya.domain.legs import FINISHES
from mobilya.i18n import tr
from mobilya.ui.leg_gallery import _short
from mobilya.ui.qt import (
    QButtonGroup, QColor, QGridLayout, QIcon, QLabel, QLinearGradient, QPainter, QPen, QPixmap, QPointF,
    QRadialGradient, QRectF, QSize, QSizePolicy, Qt, QToolButton, QWidget, Signal,
)

ICON = QSize(64, 40)
COLUMNS = 4
DOOR = QColor("#ece6da")            # the front the handle stands on


def picture_spacing(key: str, spacing: float = 0.0) -> float:
    """The spacing a picture shows: the one asked for, else the model's usual (128 mm when it has it)."""
    model = MODELS[key]
    if model.kind == "knob":
        return 0.0
    if spacing:
        return float(spacing)
    return 128.0 if 128 in model.spacings else float(model.spacings[len(model.spacings) // 2])


def _extent(piece: tuple) -> tuple[float, float, float, float, float]:
    """(a0, a1, c0, c1, front d) of a solid seen from the front."""
    kind, (a, c, d), size, axis = piece
    if kind == "box":
        return a, a + size[0], c, c + size[1], d + size[2]
    width = max(size[0], size[2]) if kind == "cone" else size[0]
    if axis == "a":
        return a, a + size[1], c - width / 2, c + width / 2, d + width / 2
    return a - width / 2, a + width / 2, c - width / 2, c + width / 2, d + size[1]


def handle_pixmap(key: str, spacing: float = 0.0, finish: str = "", size: QSize = ICON) -> QPixmap:
    """The handle from the front on a transparent picture of `size`, standing on a piece of door."""
    model = MODELS[key]
    pieces = shape(key, picture_spacing(key, spacing))
    boxes = [_extent(p) for p in pieces]
    low_a, high_a = min(b[0] for b in boxes), max(b[1] for b in boxes)
    low_c, high_c = min(b[2] for b in boxes), max(b[3] for b in boxes)
    margin = 5.0
    scale = min((size.width() - 2 * margin) / max(high_a - low_a, 1.0),
                (size.height() - 2 * margin) / max(high_c - low_c, 1.0), 1.6)
    mid_a, mid_c = (low_a + high_a) / 2, (low_c + high_c) / 2

    def at(a: float, c: float) -> QPointF:
        return QPointF(size.width() / 2 + (a - mid_a) * scale, size.height() / 2 - (c - mid_c) * scale)

    picture = QPixmap(size)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#d3cabb"), 1.0))
    painter.setBrush(DOOR)
    painter.drawRoundedRect(QRectF(1, 1, size.width() - 2, size.height() - 2), 4, 4)
    colour = QColor.fromRgbF(*FINISHES[finish_of(model, finish)].rgb)
    order = sorted(zip(pieces, boxes), key=lambda item: item[1][4])
    for piece, (a0, a1, c0, c1, front) in order:           # the shadows first, longer for what stands out more
        shift = min(front * scale * 0.12, 4.0)
        rect = QRectF(at(a0, c1), at(a1, c0)).translated(shift, shift)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 45))
        _shape(painter, piece, rect)
    for piece, (a0, a1, c0, c1, _) in order:
        rect = QRectF(at(a0, c1), at(a1, c0))
        kind, _, _, axis = piece
        painter.setPen(QPen(colour.darker(170), 0.8))
        if kind == "box" or axis == "a":        # lit from above: lighter at the top, a rounded bar more so
            light = QLinearGradient(0, rect.top(), 0, rect.bottom())
            light.setColorAt(0.0, colour.lighter(150 if axis == "a" else 120))
            light.setColorAt(0.5, colour)
            light.setColorAt(1.0, colour.darker(140 if axis == "a" else 115))
            painter.setBrush(light)
        else:                                   # seen end on: a round face, its light on the upper left
            light = QRadialGradient(rect.center() - QPointF(rect.width() / 5, rect.height() / 5), rect.width() / 1.4)
            light.setColorAt(0.0, colour.lighter(155))
            light.setColorAt(1.0, colour.darker(135))
            painter.setBrush(light)
        _shape(painter, piece, rect)
    painter.end()
    return picture


def _shape(painter: QPainter, piece: tuple, rect: QRectF) -> None:
    kind, _, _, axis = piece
    if kind == "box":
        painter.drawRoundedRect(rect, 1.2, 1.2)
    elif axis == "a":
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
    else:
        painter.drawEllipse(rect)


class HandleGallery(QWidget):
    """Every handle model as a picture button in a grid, the bar handles and the knobs apart; a combo-box like API
    (currentData, findData, setCurrentIndex) like the leg gallery."""

    currentIndexChanged = Signal(int)

    LEAST_COLUMNS = 3       # November 2026: a narrow panel shows three pictures to a row instead of four

    def __init__(self, title: str = "") -> None:
        super().__init__()
        from mobilya.ui.qt import QLayout
        grid = QGridLayout(self)
        grid.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)  # ``minimumSizeHint`` says how narrow
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(2)
        if title:
            grid.addWidget(QLabel(title), 0, 0, 1, COLUMNS)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._keys: list[str] = []
        self._buttons: dict[str, QToolButton] = {}
        self._grid, self._title, self._columns = grid, title, COLUMNS
        self._groups: list[tuple[QLabel, list[str]]] = []
        row = 1
        for group, heading_text in GROUPS.items():
            heading = QLabel(tr(heading_text))
            heading.setObjectName("hint")
            grid.addWidget(heading, row, 0, 1, COLUMNS)
            row += 1
            keys = [k for k, m in MODELS.items() if m.kind == group]
            self._groups.append((heading, keys))
            for index, key in enumerate(keys):
                button = QToolButton()
                button.setCheckable(True)
                button.setObjectName("leg")
                button.setIcon(QIcon(handle_pixmap(key)))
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

    # November 2026: three pictures to a row when the panel is too narrow for four.
    def _needs(self, columns: int) -> int:
        widest = max(button.minimumSizeHint().width() for button in self._buttons.values())
        return columns * widest + (columns - 1) * self._grid.horizontalSpacing()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        hint = super().minimumSizeHint()
        hint.setWidth(self._needs(self.LEAST_COLUMNS))
        return hint

    def resizeEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        columns = COLUMNS if self._needs(COLUMNS) <= event.size().width() else self.LEAST_COLUMNS
        if columns != self._columns:
            self._columns = columns
            self._flow()
            self.updateGeometry()

    def _flow(self) -> None:
        grid, columns = self._grid, self._columns
        for heading, keys in self._groups:
            grid.removeWidget(heading)
            for key in keys:
                grid.removeWidget(self._buttons[key])
        row = 1
        for heading, keys in self._groups:
            grid.addWidget(heading, row, 0, 1, columns)
            row += 1
            for index, key in enumerate(keys):
                grid.addWidget(self._buttons[key], row + index // columns, index % columns)
            row += (len(keys) + columns - 1) // columns
        for column in range(COLUMNS):
            grid.setColumnStretch(column, 1 if column < columns else 0)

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

    def select(self, key: str) -> None:
        """Show `key` chosen without telling anyone (loading a cabinet)."""
        index = self.findData(key)
        if index >= 0:
            self._group.button(index).setChecked(True)
