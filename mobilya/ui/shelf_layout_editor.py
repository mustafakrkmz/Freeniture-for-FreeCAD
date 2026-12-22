"""The shelves of each bay as gaps (November 2026): equal, measured, or a gap split equally, drawn.

``ShelfLayoutEditor`` edits ``Cabinet.shelf_layouts`` (see ``domain.shelf_layout``). For the bay chosen it shows a
picture of the bay to scale (every gap with its clear height; a click picks its row) beside one row per gap, the top
gap first as they stand: its size (0 = an equal share of the rest) and into how many equal gaps it is split. "＋ Shelf"
adds a gap at the top, ✕ takes one out, "Equal spacing" keeps the number of shelves and spaces them evenly, "Same in
every bay" copies the bay's layout to the others. The text under the rows is the layout as written ("300 = = 600/2")
and can be typed too. The form hands back the gaps the cabinet works out (``show_gaps``).
"""
from typing import Any

from mobilya import i18n
from mobilya.domain import shelf_layout
from mobilya.i18n import tr
from .fields import NumberBox, Segmented
from .qt import (
    QBrush, QColor, QFont, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPainter, QPen, QPushButton, QRectF, QSize,
    QSizePolicy, QSpinBox, Qt, QVBoxLayout, QWidget, Signal,
)

FIXED = QColor("#ffffff")
SHARE = QColor("#e7f0fb")
BOARD = QColor("#c9a46a")
EDGE = QColor("#5b6b7d")
MARK = QColor("#d35400")


class BayPicture(QWidget):
    """The gaps of one bay to scale, the lowest at the bottom, the shelves between them; ``gapClicked(token)``."""
    gapClicked = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.gaps: list[float] = []
        self.owners: list[int] = []         # the token each gap belongs to
        self.shares: set[int] = set()       # tokens that are an equal share
        self.thickness = 18.0
        self.problem = ""
        self.marked = -1
        self._rects: list[tuple[QRectF, int]] = []
        self.setMinimumSize(110, 180)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        return QSize(118, 240)

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        self._rects = []
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            area = QRectF(self.rect()).adjusted(4, 4, -4, -4)
            if not self.gaps or self.problem:
                painter.setPen(QColor("#b3261e"))
                painter.drawText(area, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                                 self.problem or "—")
                return
            total = sum(self.gaps) + self.thickness * (len(self.gaps) - 1)
            scale = area.height() / total if total > 0 else 0
            font = QFont(painter.font())
            font.setPointSizeF(8)
            painter.setFont(font)
            painter.setPen(QPen(EDGE, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(area)
            y = area.bottom()
            for k, gap in enumerate(self.gaps):
                height = gap * scale
                rect = QRectF(area.left() + 1, y - height, area.width() - 2, max(height, 1))
                token = self.owners[k] if k < len(self.owners) else -1
                self._rects.append((rect, token))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(SHARE if token in self.shares else FIXED))
                painter.drawRect(rect)
                if token == self.marked:
                    painter.setPen(QPen(MARK, 2))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(rect.adjusted(1, 1, -1, -1))
                painter.setPen(QColor("#263445"))
                painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), i18n.number(round(gap)))
                y -= height
                if k < len(self.gaps) - 1:
                    board = QRectF(area.left(), y - self.thickness * scale, area.width(), max(self.thickness * scale, 2))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(BOARD))
                    painter.drawRect(board)
                    y -= self.thickness * scale
        finally:
            painter.end()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        point = event.position() if hasattr(event, "position") else event.pos()
        for rect, token in self._rects:
            if rect.contains(point) and token >= 0:
                self.gapClicked.emit(token)
                return


class ShelfLayoutEditor(QWidget):
    """``valueChanged()``; ``layouts()`` one normalised text per bay from the left."""
    valueChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._layouts: list[str] = [shelf_layout.equal(2)]
        self._bay = 0
        self._sizes: list[list[float]] = []
        self._problem = ""
        self.boxes: list[QWidget] = []          # the inputs (the form's row widgets)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        self.bays = Segmented()
        self.bays.currentIndexChanged.connect(self._bay_changed)
        outer.addWidget(self.bays)
        body = QHBoxLayout()
        body.setSpacing(8)
        self.picture = BayPicture()
        self.picture.gapClicked.connect(self._focus_token)
        body.addWidget(self.picture)
        column = QVBoxLayout()
        column.setSpacing(4)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(6)
        self.grid.setVerticalSpacing(3)
        column.addLayout(self.grid)
        self._rows: list[tuple[QLabel, NumberBox, QSpinBox, QPushButton]] = []
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.add = QPushButton(tr("＋ Shelf"))
        self.add.setToolTip(tr("One more shelf: a new gap at the top shares the room left"))
        self.add.clicked.connect(self._add_gap)
        self.equal = QPushButton(tr("Equal spacing"))
        self.equal.setObjectName("link")
        self.equal.setToolTip(tr("The same number of shelves at equal spacing"))
        self.equal.clicked.connect(self._make_equal)
        self.copy = QPushButton(tr("Same in every bay"))
        self.copy.setObjectName("link")
        self.copy.setToolTip(tr("Every bay takes this bay's layout"))
        self.copy.clicked.connect(self._copy_to_all)
        for button in (self.add, self.equal, self.copy):
            buttons.addWidget(button)
        buttons.addStretch(1)
        column.addLayout(buttons)
        self.text = QLineEdit()
        self.text.setPlaceholderText("300 = = 600/2")
        self.text.setToolTip(tr("The gaps from the bottom: = an equal share of the rest, 300 a 300 mm gap, 600/3 "
                                "600 mm split into 3 equal gaps, =/2 an equal share split in two"))
        self.text.editingFinished.connect(self._text_typed)
        column.addWidget(self.text)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #b3261e;")
        self.note.setVisible(False)
        column.addWidget(self.note)
        column.addStretch(1)
        body.addLayout(column, 1)
        outer.addLayout(body)
        self.boxes = [self.text]
        self.set_count(1)

    # --- the form's side ------------------------------------------------------------------------------------------
    def set_count(self, count: int, shelves: int = 2) -> None:
        """One layout per bay: new bays get ``shelves`` at equal spacing, bays taken away are dropped."""
        count = max(1, int(count))
        if len(self._layouts) != count:
            self._layouts = (self._layouts + [shelf_layout.equal(shelves)] * count)[:count]
        if self.bays.count() != count:
            self._rebuild_bays(count)
        self.bays.setVisible(count > 1)
        self.copy.setVisible(count > 1)
        self._bay = min(self._bay, count - 1)
        self._show_bay()

    def layouts(self) -> tuple[str, ...]:
        return tuple(self._layouts)

    def set_layouts(self, layouts: tuple) -> None:
        self._layouts = [shelf_layout.normalise(text) for text in layouts] or [shelf_layout.equal(2)]
        self.set_count(len(self._layouts))
        self._show_bay()

    def show_gaps(self, sizes: list[list[float]] | None, thickness: float = 18.0, problem: str = "") -> None:
        """The clear gaps of every bay the cabinet works out (from the bottom), or why it cannot."""
        self._sizes = [list(s) for s in sizes or []]
        self._problem = problem
        self.picture.thickness = thickness
        self._paint()

    # --- inside ---------------------------------------------------------------------------------------------------
    def _rebuild_bays(self, count: int) -> None:
        index = self.bays.currentIndex()
        old = self.bays
        self.bays = Segmented()
        for k in range(count):
            self.bays.addItem(tr("Bay {number}", number=k + 1), k)
        self.bays.setCurrentIndex(min(max(index, 0), count - 1))
        self.bays.currentIndexChanged.connect(self._bay_changed)
        layout = self.layout()
        layout.replaceWidget(old, self.bays)
        old.deleteLater()

    def _bay_changed(self, index: int) -> None:
        self._bay = max(0, index)
        self._show_bay()

    def _tokens(self) -> list[shelf_layout.Gap]:
        return list(shelf_layout.tokens(self._layouts[self._bay]))

    def _show_bay(self) -> None:
        tokens = self._tokens()
        while len(self._rows) < len(tokens):
            self._make_row()
        for k, (label, size, parts, remove) in enumerate(self._rows):
            shown = k < len(tokens)
            for widget in (label, size, parts, remove):
                widget.setVisible(shown)
            if not shown:
                continue
            row = len(tokens) - 1 - k            # the top gap first
            for column, widget in enumerate((label, size, parts, remove)):
                self.grid.addWidget(widget, row, column)
            words = tr("Gap {number}", number=k + 1)
            if k == 0 and len(tokens) > 1:
                words += " " + tr("(bottom)")
            elif k == len(tokens) - 1 and len(tokens) > 1:
                words += " " + tr("(top)")
            label.setText(words)
            for widget, value in ((size, tokens[k].size or 0.0), (parts, tokens[k].parts)):
                widget.blockSignals(True)
                widget.setValue(value)
                widget.blockSignals(False)
            remove.setEnabled(len(tokens) > 1)
        self.text.setText(self._layouts[self._bay])
        self._paint()

    def _make_row(self) -> None:
        k = len(self._rows)
        label = QLabel("")
        size = NumberBox(0, 3000, 10, 1, " mm")
        size.setSpecialValueText(tr("equal share"))
        size.setMinimumHeight(26)
        size.setToolTip(tr("The clear height of this gap; 0 = an equal share of the room left"))
        size.valueChanged.connect(lambda *_, k=k: self._row_changed(k))
        parts = QSpinBox()
        parts.setRange(1, shelf_layout.MAX_PARTS)
        parts.setPrefix("÷ ")
        parts.setMinimumHeight(26)
        parts.setToolTip(tr("Split this gap into so many equal gaps (shelves inside it)"))
        parts.valueChanged.connect(lambda *_, k=k: self._row_changed(k))
        remove = QPushButton("✕")
        remove.setObjectName("link")
        remove.setFixedWidth(32)
        remove.setToolTip(tr("Take this gap out (one shelf fewer)"))
        remove.setAccessibleName(tr("Take this gap out (one shelf fewer)"))     # made after the panel named its buttons
        remove.clicked.connect(lambda *_, k=k: self._remove(k))
        for widget in (label, size, parts, remove):     # inside the editor from the start: never a window of its own
            widget.setParent(self)
        self._rows.append((label, size, parts, remove))
        self.boxes += [size, parts]

    def _set(self, tokens: list[shelf_layout.Gap]) -> None:
        if not any(gap.fill for gap in tokens):
            tokens = tokens + [shelf_layout.Gap(None)]
        self._layouts[self._bay] = " ".join(gap.text() for gap in tokens)
        self._show_bay()
        self.valueChanged.emit()

    def _row_changed(self, k: int) -> None:
        tokens = self._tokens()
        if k >= len(tokens):
            return
        _, size, parts, _ = self._rows[k]
        value = round(size.value(), 1)
        tokens[k] = shelf_layout.Gap(value if value > 0 else None, int(parts.value()))
        self._set(tokens)

    def _remove(self, k: int) -> None:
        tokens = self._tokens()
        if len(tokens) > 1 and k < len(tokens):
            del tokens[k]
            self._set(tokens)

    def _add_gap(self) -> None:
        self._set(self._tokens() + [shelf_layout.Gap(None)])

    def _make_equal(self) -> None:
        self._layouts[self._bay] = shelf_layout.equal(shelf_layout.shelf_count(self._layouts[self._bay]))
        self._show_bay()
        self.valueChanged.emit()

    def _copy_to_all(self) -> None:
        self._layouts = [self._layouts[self._bay]] * len(self._layouts)
        self._show_bay()
        self.valueChanged.emit()

    def _text_typed(self) -> None:
        typed = self.text.text().strip()
        if typed == self._layouts[self._bay]:
            return
        try:
            self._layouts[self._bay] = shelf_layout.normalise(typed)
        except ValueError as exc:
            self.note.setText("⚠ " + str(exc))
            self.note.setVisible(True)
            return
        self.note.setVisible(False)
        self._show_bay()
        self.valueChanged.emit()

    def _focus_token(self, token: int) -> None:
        if 0 <= token < len(self._rows):
            self.picture.marked = token
            self.picture.update()
            self._rows[token][1].setFocus()
            self._rows[token][1].selectAll()

    def _paint(self) -> None:
        tokens = self._tokens()
        owners = [k for k, gap in enumerate(tokens) for _ in range(gap.parts)]
        sizes = self._sizes[self._bay] if self._bay < len(self._sizes) else []
        self.picture.gaps = sizes if len(sizes) == len(owners) else []
        self.picture.owners = owners
        self.picture.shares = {k for k, gap in enumerate(tokens) if gap.fill}
        self.picture.problem = self._problem
        self.picture.update()

    def blockSignals(self, block: bool) -> bool:  # noqa: N802 - Qt naming
        for box in self.boxes:
            box.blockSignals(block)
        return super().blockSignals(block)


__all__ = ["BayPicture", "ShelfLayoutEditor"]
