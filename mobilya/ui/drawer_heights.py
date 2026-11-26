"""Every drawer's own front height in the cabinet form (November 2026), drawn.

``DrawerHeightsEditor`` is one number box per drawer, the top drawer first as the fronts stand, beside a picture of
the drawer block: every front to scale with its height written on it. 0 is "the common share" (shown as such):
with a fixed drawer height that height, with a whole front of drawers an equal share of what the others leave.
"Split equally" puts every box back to the common share. The form hands the values (from the bottom up) to the
cabinet's ``drawer_heights`` and the heights it worked out back to the picture (``show_pitches``).
"""
from typing import Any

from mobilya import i18n
from mobilya.domain.cabinet import MAX_DRAWERS
from mobilya.i18n import tr
from .fields import NumberBox
from .qt import (
    QBrush, QColor, QFont, QGridLayout, QHBoxLayout, QLabel, QPainter, QPen, QPushButton, QRectF, QSize, QSizePolicy,
    Qt, QVBoxLayout, QWidget, Signal,
)

FRONT = QColor("#e9edf2")
EDGE = QColor("#5b6b7d")
MARK = QColor("#d35400")


class StackPicture(QWidget):
    """The drawer fronts to scale, the lowest at the bottom, each with its height; the one hovered in the boxes is
    marked."""

    def __init__(self) -> None:
        super().__init__()
        self.pitches: list[float] = []
        self.problem = ""
        self.marked = -1
        self.setMinimumSize(96, 150)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(104, 190)

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            area = QRectF(self.rect()).adjusted(4, 4, -4, -4)
            if not self.pitches or self.problem:
                painter.setPen(QColor("#b3261e"))
                painter.drawText(area, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                                 self.problem or "—")
                return
            total = sum(self.pitches)
            scale = area.height() / total if total > 0 else 0
            font = QFont(painter.font())
            font.setPointSizeF(8)
            painter.setFont(font)
            y = area.bottom()
            for k, pitch in enumerate(self.pitches):
                height = pitch * scale
                front = QRectF(area.left(), y - height + 1, area.width(), max(height - 2, 1))
                painter.setPen(QPen(MARK if k == self.marked else EDGE, 2 if k == self.marked else 1))
                painter.setBrush(QBrush(FRONT))
                painter.drawRoundedRect(front, 2, 2)
                painter.setPen(QColor("#263445"))
                painter.drawText(front, int(Qt.AlignmentFlag.AlignCenter), i18n.number(round(pitch)))
                y -= height
        finally:
            painter.end()


class DrawerHeightsEditor(QWidget):
    """``valueChanged()``; ``values()`` from the bottom up (0 = the common share)."""
    valueChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self.picture = StackPicture()
        outer.addWidget(self.picture)
        column = QVBoxLayout()
        column.setSpacing(3)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(3)
        self.boxes: list[NumberBox] = []
        self.labels: list[QLabel] = []
        for k in range(MAX_DRAWERS):            # row 0 is the top slot; the box of drawer k sits where it shows
            box = NumberBox(0, 3000, 10, 1, " mm")
            box.setSpecialValueText(tr("common share"))
            box.setMinimumHeight(26)
            box.setToolTip(tr("This drawer's front height; 0 = the common share"))
            box.valueChanged.connect(lambda *_: self.valueChanged.emit())
            label = QLabel("")
            for widget in (box, label):         # inside the editor from the start: never a window of its own
                widget.setParent(self)
            self.boxes.append(box)
            self.labels.append(label)
        self.grid = grid
        column.addLayout(grid)
        self.equal = QPushButton(tr("Split equally"))
        self.equal.setObjectName("link")
        self.equal.setToolTip(tr("Every drawer back to the common share"))
        self.equal.clicked.connect(self.split_equally)
        column.addWidget(self.equal, 0, Qt.AlignmentFlag.AlignLeft)
        column.addStretch(1)
        outer.addLayout(column, 1)
        self._count = 0
        self.set_count(3)

    def set_count(self, count: int) -> None:
        """Show one box per drawer, the top drawer first."""
        count = max(0, min(int(count), MAX_DRAWERS))
        if count == self._count:
            return
        for k in range(MAX_DRAWERS):
            self.grid.removeWidget(self.boxes[k])
            self.grid.removeWidget(self.labels[k])
            self.boxes[k].setVisible(k < count)
            self.labels[k].setVisible(k < count)
        for k in range(count):
            row = count - 1 - k
            words = tr("Drawer {number}", number=k + 1)
            if k == 0 and count > 1:
                words += " " + tr("(bottom)")
            elif k == count - 1 and count > 1:
                words += " " + tr("(top)")
            self.labels[k].setText(words)
            self.grid.addWidget(self.labels[k], row, 0)
            self.grid.addWidget(self.boxes[k], row, 1)
        self._count = count

    def count(self) -> int:
        return self._count

    def values(self) -> tuple:
        result = []
        for box in self.boxes[:self._count]:
            value = round(box.value(), 1)
            result.append(int(value) if float(value).is_integer() else value)
        return tuple(result)

    def set_values(self, values: tuple) -> None:
        for k, box in enumerate(self.boxes):
            box.blockSignals(True)
            box.setValue(float(values[k]) if k < len(values) else 0.0)
            box.blockSignals(False)

    def split_equally(self) -> None:
        self.set_values(())
        self.valueChanged.emit()

    def show_pitches(self, pitches: list[float] | None, problem: str = "") -> None:
        """The heights the cabinet works out (from the bottom up), or why it cannot."""
        self.picture.pitches = list(pitches or [])
        self.picture.problem = problem
        self.picture.update()

    def blockSignals(self, block: bool) -> bool:  # noqa: N802 - Qt naming
        for box in self.boxes:
            box.blockSignals(block)
        return super().blockSignals(block)


__all__ = ["DrawerHeightsEditor", "StackPicture"]
