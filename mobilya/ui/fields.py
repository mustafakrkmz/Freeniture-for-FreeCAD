"""Input widgets that are safe and obvious for every user.

- The mouse wheel never changes a value: scrolling the form always scrolls the form.
- Big − / + buttons with workshop-sized steps (10 mm for dimensions) and press-and-hold repeat.
- Values are committed on Enter/leaving the field, so half-typed numbers do not flash errors.
"""
from html import escape
import math
import re
from typing import Any

from mobilya import units
from mobilya.i18n import tr
from mobilya.ui.qt import QEvent, QFrame, QLocale, QObject, QPoint, QScrollArea, Qt, QToolTip, QValidator, Signal
from mobilya.ui.qt import QSize, QWheelEvent
from mobilya.ui.qt import (
    QAbstractSpinBox, QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QMessageBox, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)


class NumberBox(QDoubleSpinBox):
    def __init__(self, minimum: float, maximum: float, step: float, decimals: int = 1, suffix: str = ""):
        super().__init__()
        self.setRange(minimum, maximum)
        self.setDecimals(decimals)
        self.setSingleStep(step)
        self.setSuffix(suffix)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setKeyboardTracking(False)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(34)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._length = False            # stage F: a size field (see use_length_unit)
        self.last_unreadable = ""       # quality round (U7): the last typed text that could not be read

    def use_length_unit(self) -> None:
        """Stage F: a size shown and typed in the unit chosen (mm or inches, ``mobilya.units``); the value stays
        in mm. Whatever the unit, "600 mm", "60 cm" or "23 5/8 in" can be typed. Call before NumberField."""
        self._length = True
        if units.imperial():
            self.setSuffix(units.MARK)
            self.setDecimals(max(self.decimals(), 2))
            self.setSingleStep(units.step(self.singleStep()))

    def _typed(self, text: str) -> float | None:
        core = text.strip()
        if self.suffix().strip() and core.endswith(self.suffix().strip()) and units.imperial():
            core = core[:-len(self.suffix().strip())]
        try:
            return units.parse(core)
        except ValueError:
            return None

    def validate(self, text: str, pos: int):  # noqa: D102 - Qt API
        if not getattr(self, "_length", False):
            return super().validate(text, pos)
        value = self._typed(text)
        if value is not None and self.minimum() - 1e-9 <= value <= self.maximum() + 1e-9:
            return QValidator.State.Acceptable, text, pos
        if not units.imperial():
            result = super().validate(text, pos)
            state = result[0] if isinstance(result, tuple) else result
            if state != QValidator.State.Invalid:
                return result
        # Half-typed sizes ("23 5/", "60 c") may still become one.
        if re.fullmatch(r"[0-9\s.,/'\"″-]*(m|mm|c|cm|i|in|inc|inç|inch|inches|f|ft)?\s*[″\"]?", text.strip().lower()):
            return QValidator.State.Intermediate, text, pos
        return QValidator.State.Invalid, text, pos

    def fixup(self, text: str) -> str:  # noqa: D102 - Qt API
        # Quality round (U7): Qt calls this for a typed size it cannot read, just before it puts the old value back;
        # the field says so in a short red line under it instead of keeping the old value silently. Only what the
        # user typed counts (not the box's own text), and only a text no unit reading can make a size of.
        typed = text.strip()
        own = (self.textFromValue(self.value()) + self.suffix()).strip()
        try:
            unreadable = self._length and typed and typed != own \
                and typed != self.textFromValue(self.value()).strip() and self._typed(text) is None
        except Exception:  # noqa: BLE001 - never in the way of Qt's own input handling
            unreadable = False
        if unreadable:
            self.last_unreadable = typed
            shown = self.textFromValue(self.value()) + (self.suffix() if units.imperial() else " mm")
            message = tr("'{typed}' could not be read; the value stays {value}. Write, for example, 600, 60 cm or "
                         "23 5/8 inç.", typed=typed, value=shown.strip())
            QToolTip.showText(self.mapToGlobal(QPoint(0, self.height())),
                              f"<span style='color:#a33a2b'>⚠ {escape(message)}</span>", self)
        fixed = super().fixup(text)
        return text if fixed is None else fixed            # PySide2 returns None

    def valueFromText(self, text: str) -> float:  # noqa: N802 - Qt API
        if getattr(self, "_length", False):
            value = self._typed(text)
            if value is None and not units.imperial():
                return super().valueFromText(text)
            return self.value() if value is None else value
        return super().valueFromText(text)

    def textFromValue(self, value: float) -> str:
        if getattr(self, "_length", False) and units.imperial():
            return units.inches(value)
        # 800 instead of "800,0"; 12,5 stays readable in the Turkish locale.
        locale = QLocale()
        # "2200", never "2.200": a group separator reads like a decimal point.
        locale.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator)
        text = locale.toString(float(value), "f", self.decimals())
        separator = locale.decimalPoint()
        if separator in text:
            text = text.rstrip("0").rstrip(separator)
        return text

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class NoWheelCombo(QComboBox):
    def __init__(self) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(34)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(10)

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


def fit_contents(combo: QComboBox) -> QComboBox:
    """Quality round (U9): a combo of the wide outputs window shows its longest choice in full ("All cabinets of the
    project", "Generic (all columns)") instead of a cut "Projedeki tüm dol"."""
    combo.setMinimumContentsLength(0)
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    return combo


class NumberField(QWidget):
    """[−] [ value ] [+] around a NumberBox."""

    def set_icon(self, pixmap: Any, text: str = "") -> None:
        """November 2026: a small picture of what the number is, in front of the field."""
        label = QLabel()
        label.setPixmap(pixmap)
        label.setToolTip(text)
        label.setAccessibleName(text)
        self.layout().insertWidget(0, label)
        self.icon = label

    def __init__(self, box: NumberBox):
        super().__init__()
        self.box = box
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.minus = self._button("−", -1)
        self.plus = self._button("+", 1)
        layout.addWidget(self.minus)
        layout.addWidget(box, 1)
        layout.addWidget(self.plus)

    def _button(self, text: str, direction: int) -> QToolButton:
        button = QToolButton()
        button.setText(text)
        button.setObjectName("stepper")
        button.setFixedSize(34, 34)
        button.setAutoRepeat(True)
        button.setAutoRepeatDelay(400)
        button.setAutoRepeatInterval(90)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        step = self.box.singleStep()
        button.setToolTip(tr("{action} ({step}{unit}); hold to repeat",
                             action=tr("Decrease") if direction < 0 else tr("Increase"), step=f"{step:g}",
                             unit=self.box.suffix()))
        button.clicked.connect(lambda: self.box.stepBy(direction))
        return button

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802 - Qt naming
        super().setEnabled(enabled)
        self.box.setEnabled(enabled)


class NumberRow(QWidget):
    """One small number box per bay (bay widths, shelves per bay), side by side; the count follows the bays."""

    valueChanged = Signal()

    def __init__(self, minimum: float, maximum: float, step: float, decimals: int, suffix: str = "",
                 slots: int = 5, length: bool = False) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.boxes: list[NumberBox] = []
        for index in range(slots):
            box = NumberBox(minimum, maximum, step, decimals, suffix)
            if length:          # stage F: sizes in the unit chosen
                box.use_length_unit()
            box.setMinimumWidth(48)
            box.setToolTip(tr("Bay {number}", number=index + 1))
            box.valueChanged.connect(lambda *_: self.valueChanged.emit())
            layout.addWidget(box, 1)
            self.boxes.append(box)
        self._count = slots

    def count(self) -> int:
        return self._count

    def set_count(self, count: int) -> None:
        self._count = count
        for index, box in enumerate(self.boxes):
            box.setVisible(index < count)

    def values(self) -> tuple:
        result = []
        for box in self.boxes[:self._count]:
            value = box.value()
            result.append(int(value) if float(value).is_integer() else value)
        return tuple(result)

    def set_values(self, values: tuple) -> None:
        for box, value in zip(self.boxes, values):
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)

    def blockSignals(self, block: bool) -> bool:  # noqa: N802 - Qt naming
        for box in self.boxes:
            box.blockSignals(block)
        return super().blockSignals(block)


class CheckRow(QWidget):
    """One check box per bay ("1", "2", …); at least one always stays ticked."""

    valueChanged = Signal()

    def __init__(self, slots: int = 5) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.boxes: list[QCheckBox] = []
        for index in range(slots):
            box = QCheckBox(str(index + 1))
            box.setToolTip(tr("Bay {number}", number=index + 1))
            box.setMinimumHeight(30)
            box.toggled.connect(lambda checked, i=index: self._toggled(i, checked))
            layout.addWidget(box)
            self.boxes.append(box)
        layout.addStretch()
        self._count = slots

    def _toggled(self, index: int, checked: bool) -> None:
        if not checked and not any(box.isChecked() for box in self.boxes[:self._count]):
            self.boxes[index].blockSignals(True)
            self.boxes[index].setChecked(True)      # the last ticked bay cannot be emptied
            self.boxes[index].blockSignals(False)
            return
        self.valueChanged.emit()

    def count(self) -> int:
        return self._count

    def set_count(self, count: int) -> None:
        self._count = count
        for index, box in enumerate(self.boxes):
            box.setVisible(index < count)
        if not any(box.isChecked() for box in self.boxes[:count]):
            for box in self.boxes[:count]:
                box.blockSignals(True)
                box.setChecked(True)
                box.blockSignals(False)

    def values(self) -> tuple:
        """Ticked bay numbers (1 = left)."""
        return tuple(i + 1 for i, box in enumerate(self.boxes[:self._count]) if box.isChecked())

    def set_values(self, values: tuple) -> None:
        for index, box in enumerate(self.boxes):
            box.blockSignals(True)
            box.setChecked(not values or index + 1 in values)
            box.blockSignals(False)

    def blockSignals(self, block: bool) -> bool:  # noqa: N802 - Qt naming
        for box in self.boxes:
            box.blockSignals(block)
        return super().blockSignals(block)


TILE_FRAME = 12          # a tile's border and padding on both sides of its picture or word (app.STYLE #choiceTile)


def tile_width(text: str, picture: float) -> int:
    """November 2026: the narrowest a tile may be: its picture or its word, whichever is wider, in the tile's font
    (9 pt, bold when chosen: the chosen word must fit too)."""
    from mobilya.ui.qt import QFont, QFontMetrics
    font = QFont()
    font.setPointSizeF(9.0)
    font.setWeight(QFont.Weight.DemiBold)
    words = max((QFontMetrics(font).horizontalAdvance(line) for line in text.splitlines() or [""]), default=0)
    return int(math.ceil(max(picture, words))) + TILE_FRAME


class Segmented(QWidget):
    """A row of large toggle buttons; combo-box compatible API (data/index)."""

    currentIndexChanged = Signal(int)

    TILE = {False: (52, 38, 66), True: (40, 29, 52)}     # icon width, height, tile height: large, compact

    LEAST_COLUMNS = 3       # November 2026: tiles flow onto more rows in a narrow panel, at least this many to a row

    def __init__(self, vertical: bool = False, tiles: int = 0, compact: bool = False) -> None:
        super().__init__()
        self._columns = tiles               # November 2026: tiles (addTile), so many to a row
        self._row = not tiles and not vertical      # … a row of words: one row, two when the panel is narrow
        self._shown_columns = tiles         # … fewer while the panel is too narrow for them (``resizeEvent``)
        self._compact = compact             # … smaller pictures for the minor choices (a side, how many pieces)
        self._layout = QGridLayout(self) if tiles or self._row else QVBoxLayout(self)
        self._own_layout = self._layout     # a layout set from outside (bound_panel._fit_choices) is left as it is
        if tiles or self._row:              # the grid does not hold the row wide: ``minimumSizeHint`` says how narrow
            from mobilya.ui.qt import QLayout
            self._layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(4 if tiles else 0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._data: list[Any] = []
        self._group.idClicked.connect(self._clicked)

    def addItem(self, text: str, data: Any = None) -> None:  # noqa: N802
        button = QPushButton(text)
        button.setCheckable(True)
        button.setObjectName("segment")
        button.setMinimumHeight(34)
        index = len(self._data)
        self._data.append(data)
        self._group.addButton(button, index)
        if self._row:                                   # side by side, as wide as the row lets them
            self._layout.addWidget(button, 0, index)
            self._layout.setColumnStretch(index, 1)
            self._shown_columns = index + 1
        elif isinstance(self._layout, QGridLayout):      # laid out in two columns (bound_panel._fit_choices)
            columns = self._columns or 2
            self._layout.addWidget(button, index // columns, index % columns)
        else:
            self._layout.addWidget(button, 1)
        if index == 0:
            button.setChecked(True)

    def addTile(self, icon: Any, text: str, data: Any = None, tip: str = "") -> None:  # noqa: N802
        """November 2026: a choice as a tile: its picture with a word under it (the long words are its tooltip and
        the name a screen reader reads). Made with ``Segmented(tiles=n)``: n tiles to a row."""
        from mobilya.ui.qt import QToolButton
        columns = self._columns or 4
        button = QToolButton()
        button.setText(text)
        button.setCheckable(True)
        button.setObjectName("choiceTile")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        width, height, tall = self.TILE[self._compact]
        if icon is not None:
            # November 2026: the picture's empty sides are trimmed (``choice_icons``): the tile is as wide as its
            # drawing or its word needs, so the panel can be narrower.
            from mobilya.ui.choice_icons import drawn_width
            width = min(width, math.ceil(drawn_width(icon, height)) or width)
            button.setIcon(icon)
            button.setIconSize(QSize(width, height))
        button.setToolTip(tip or text)
        button.setAccessibleName(tip or text)
        button.setMinimumHeight(tall)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        button.setMinimumWidth(tile_width(text, width if icon is not None else 0))
        index = len(self._data)
        self._data.append(data)
        self._group.addButton(button, index)
        self._layout.addWidget(button, index // columns, index % columns)
        for column in range(min(index + 1, columns)):
            self._layout.setColumnStretch(column, 1)
        if index == 0:
            button.setChecked(True)
        if self._shown_columns != self._columns:
            self.relayout()

    # November 2026: the tiles (and a row of words) flow onto more rows when the panel is made narrower than them.
    def _flows(self) -> bool:
        return bool(self._columns or self._row) and self._layout is self._own_layout             and isinstance(self._layout, QGridLayout)

    def _shown(self) -> list:
        return [b for b in self.buttons() if not b.isHidden()]

    def _most(self) -> int:
        """The most to a row: the tiles' columns, or every word of a row."""
        return self._columns or max(1, len(self._shown()))

    def _least(self) -> int:
        """The fewest to a row: three tiles (fewer when there are fewer), a row of words on two rows at most."""
        count = max(1, len(self._shown()))
        return min(self._columns, self.LEAST_COLUMNS, count) if self._columns else (count + 1) // 2

    def _needs(self, columns: int) -> int:
        """How wide the shown buttons are with so many to a row (each column as wide as its widest)."""
        widest = [0] * columns
        for index, button in enumerate(self._shown()):
            least = button.minimumWidth() or button.minimumSizeHint().width()
            widest[index % columns] = max(widest[index % columns], least)
        return sum(widest) + (columns - 1) * self._layout.spacing()

    def _columns_for(self, width: int) -> int:
        columns, least = self._most(), self._least()
        while columns > least and self._needs(columns) > width:
            columns -= 1
        return columns

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        hint = super().minimumSizeHint()
        if self._flows() and self._data:
            hint.setWidth(self._needs(self._least()))
        return hint

    def resizeEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        if self._flows():
            columns = self._columns_for(event.size().width())
            if columns != self._shown_columns:
                self._shown_columns = columns
                self.relayout()
                self.updateGeometry()

    def addIconItem(self, icon: Any, text: str, data: Any = None, size: tuple[int, int] = (44, 34)) -> None:  # noqa: N802
        """November 2026: a choice shown by its picture; its words are the tooltip and the name a screen reader
        reads."""
        self.addItem("", data)
        button = self._group.button(len(self._data) - 1)
        button.setObjectName("segmentIcon")     # chosen: a light ground and a frame, the picture stays readable
        button.setIcon(icon)
        button.setIconSize(QSize(*size))
        button.setToolTip(text)
        button.setAccessibleName(text)
        button.setMinimumHeight(size[1] + 10)

    def buttons(self) -> list[QPushButton]:
        return [self._group.button(i) for i in range(len(self._data))]

    def count(self) -> int:
        return len(self._data)

    def currentIndex(self) -> int:  # noqa: N802
        return max(self._group.checkedId(), 0)

    def currentData(self) -> Any:  # noqa: N802
        return self._data[self.currentIndex()] if self._data else None

    def findData(self, data: Any) -> int:  # noqa: N802
        return self._data.index(data) if data in self._data else -1

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        if 0 <= index < len(self._data) and index != self.currentIndex():
            self._group.button(index).setChecked(True)
            self.currentIndexChanged.emit(index)

    def set_available(self, available: set) -> None:
        """Show only the choices that make sense now; a hidden current choice moves to the first shown one."""
        for data, button in zip(self._data, self.buttons()):
            button.setVisible(data in available)
        self.relayout()
        if self.currentData() not in available:
            first = next((i for i, data in enumerate(self._data) if data in available), 0)
            self.setCurrentIndex(first)

    def relayout(self) -> None:
        """Tiles: the shown ones close up, row by row (a hidden tile leaves no hole in the grid), so many to a row as
        the panel's width lets (``_shown_columns``)."""
        if not self._flows():
            return
        columns = max(1, min(self._shown_columns or self._most(), self._most()))
        shown = self._shown()
        for button in self.buttons():
            self._layout.removeWidget(button)
        for index, button in enumerate(shown):
            self._layout.addWidget(button, index // columns, index % columns)
        for button in self.buttons():
            if button.isHidden():
                self._layout.addWidget(button, len(shown) // columns + 1, 0)
                button.hide()
        for column in range(max(self._columns, len(self._data))):
            self._layout.setColumnStretch(column, 1 if column < columns else 0)

    def _clicked(self, index: int) -> None:
        self.currentIndexChanged.emit(index)


class SwatchTiles(Segmented):
    """November 2026: a colour chosen by its sample, small tiles with the colour's name under them; the API of the
    colour lists it replaces (``clear``, ``addItem(icon, text, data)``), so a model's colours fill it again."""

    def __init__(self, columns: int = 4) -> None:
        super().__init__(tiles=columns, compact=True)

    def clear(self) -> None:
        for button in self.buttons():
            self._group.removeButton(button)
            self._layout.removeWidget(button)
            button.deleteLater()
        self._data.clear()

    def addItem(self, icon: Any, text: str = "", data: Any = None) -> None:  # noqa: N802
        """The word under the sample is its short name (``choice_icons``: "Stainless") or the name without its brackets
        ("Gold (brass)": "Gold"); the whole name is the tooltip."""
        from mobilya.ui.choice_icons import short
        self.addTile(icon, short("finish", data) or text.split(" (")[0], data, text)


def set_row_visible(form: Any, widget: QWidget, visible: bool) -> None:
    """Show or hide a row of a form (``QFormLayout``) by its field. Qt 6.4 and later do it themselves. FreeCAD 1.0's
    Qt 5 keeps the spacing of a row whose widgets are only hidden (6 px a row: a few dozen hidden rows open a hand's
    breadth of empty panel), so there the row's widgets leave the layout and come back to the same row, which stays
    in its place, empty (an empty row takes no room)."""
    if hasattr(form, "setRowVisible"):
        form.setRowVisible(widget, visible)
        return
    place = getattr(widget, "_row_place", None)
    if visible and place is not None:
        row, role, label, label_role = place
        if label is not None:
            form.setWidget(row, label_role, label)
        form.setWidget(row, role, widget)
        widget._row_place = None
    elif not visible and place is None:
        row, role = form.getWidgetPosition(widget)
        if row >= 0:
            label = form.labelForField(widget)
            label_role = form.getWidgetPosition(label)[1] if label is not None else None
            if label is not None:
                form.removeWidget(label)
            form.removeWidget(widget)
            widget._row_place = (row, role, label, label_role)
    label = row_label(form, widget)
    widget.setVisible(visible)
    if label is not None:
        label.setVisible(visible)


def row_label(form: Any, widget: QWidget) -> QWidget | None:
    """The label of a form row, also while the row is hidden (``set_row_visible``)."""
    place = getattr(widget, "_row_place", None)
    return place[2] if place else form.labelForField(widget)


PIN_SECONDS = 0.8          # how long an opened step is held at the top while the panel's layout settles


def scroll_to_top(scroll: QScrollArea, widget: QWidget) -> None:
    """October 2026: an opened step at the top of its scroll area, its fields below it in sight; called once the other
    steps have closed (the next turn of the event loop). November 2026: also the last steps, whatever step was opened -
    an empty room under the form lets the scroll area reach it; and held there while the layout still settles (rows
    shown, the scroll bar appearing changes the width, wrapped words the height)."""
    import time
    scroll._pin = (widget, time.monotonic() + PIN_SECONDS)
    bar = scroll.verticalScrollBar()
    if not getattr(scroll, "_pin_hooked", False):
        scroll._pin_hooked = True
        scroll._pin_watch = _PinWatch(scroll)
        bar.rangeChanged.connect(lambda *_: _repin(scroll))
        bar.actionTriggered.connect(lambda *_: setattr(scroll, "_pin", None))     # the user scrolls: let go
    widget.installEventFilter(scroll._pin_watch)        # the step moved (the steps above it settled): again
    _place(scroll, widget)


class _PinWatch(QObject):
    def __init__(self, scroll: QScrollArea) -> None:
        super().__init__(scroll)
        self.scroll = scroll

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        pin = getattr(self.scroll, "_pin", None)
        if event.type() == QEvent.Type.Move and pin is not None and pin[0] is watched:
            _repin(self.scroll)
        return False


def _repin(scroll: QScrollArea) -> None:
    import time
    pin = getattr(scroll, "_pin", None)
    if pin is None or getattr(scroll, "_placing", False):
        return
    widget, until = pin
    if time.monotonic() > until:
        scroll._pin = None
        return
    try:
        _place(scroll, widget)
    except RuntimeError:            # the step was deleted (a rebuilt panel)
        scroll._pin = None


def _place(scroll: QScrollArea, widget: QWidget) -> None:
    content = scroll.widget()
    if content is None or widget is None:
        return
    layout = content.layout()
    room = getattr(scroll, "_top_room", None)
    if room is None and isinstance(layout, QVBoxLayout):
        room = scroll._top_room = QWidget()
        room.setObjectName("topRoom")
        layout.addWidget(room)

    def height() -> int:                        # as the scroll area sizes it: wrapped labels by the width
        width = scroll.viewport().width()
        return content.heightForWidth(width) if content.hasHeightForWidth() else content.sizeHint().height()

    def settle(extra: int) -> None:
        if room is not None:
            room.setFixedHeight(extra)
        if layout is not None:
            layout.activate()
        if scroll.widgetResizable():            # its new height now, not after the layout's own turn
            content.resize(scroll.viewport().width(), max(height(), scroll.viewport().height()))

    scroll._placing = True
    try:
        settle(0)
        top = widget.mapTo(content, QPoint(0, 0)).y()
        settle(max(0, top + scroll.viewport().height() - height()))
        bar = scroll.verticalScrollBar()
        if scroll.widgetResizable():            # a hidden page gets its resize event later: its range now
            bar.setRange(0, max(0, content.height() - scroll.viewport().height()))
        bar.setValue(min(top, bar.maximum()))
    finally:
        scroll._placing = False


class Section(QWidget):
    """Collapsible numbered step: header shows a one-line summary when closed."""

    toggled = Signal(bool)

    def __init__(self, number: int, title: str, expanded: bool = True):
        super().__init__()
        self.setObjectName("section")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.header = QPushButton()
        self.header.setObjectName("sectionHeader")
        # A long summary must not widen the panel: the header takes the width it is given.
        self.header.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.header.installEventFilter(self)
        self.header.setCheckable(True)
        self.header.setChecked(expanded)
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header.toggled.connect(self._toggle)
        self.number, self.title = number, title
        self.summary = ""
        outer.addWidget(self.header)
        self.body = QWidget()
        self.body.setObjectName("sectionBody")
        outer.addWidget(self.body)
        self.body.setVisible(expanded)
        self._render()

    def set_summary(self, text: str) -> None:
        self.summary = text
        self._render()

    def is_expanded(self) -> bool:
        return self.header.isChecked()

    def set_expanded(self, expanded: bool) -> None:
        self.header.setChecked(expanded)

    def _render(self) -> None:
        arrow = "▾" if self.header.isChecked() else "▸"
        summary = f"   —   {self.summary}" if self.summary and not self.header.isChecked() else ""
        text = f"{arrow}  {self.number}. {self.title}{summary}"
        self.header.setToolTip(text if summary else "")
        room = self.header.width() - 28
        if summary and self.header.isVisible() and room > 40:
            text = self.header.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, room)
        self.header.setText(text)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        if watched is self.header and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            if self.header.minimumWidth():      # FreeCAD 1.1's style: as wide as the text, so the page was cut
                self.header.setMinimumWidth(0)
            self._render()
        return super().eventFilter(watched, event)

    def _toggle(self, expanded: bool) -> None:
        self.body.setVisible(expanded)
        self._render()
        self.toggled.emit(expanded)


def hint_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("hint")
    label.setWordWrap(True)
    return label


class Note(QLabel):
    """A hint line of a form (a row of its own) that takes no room while it has nothing to say: its row is hidden
    while the text is empty (October 2026)."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self.setObjectName("hint")
        self.setWordWrap(True)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt API
        super().setText(text)
        parent = self.parentWidget()
        form = parent.layout() if parent is not None else None
        if form is not None and hasattr(form, "labelForField"):
            set_row_visible(form, self, bool(text.strip()))


def help_area(label: QLabel) -> QScrollArea:
    """The yellow help box: up to about six lines, then it scrolls; a long help text is never cut off."""
    label.setMaximumHeight(16777215)
    label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    area = QScrollArea()
    area.setWidget(label)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setMaximumHeight(118)
    area.setMinimumHeight(48)
    return area


def ask(parent: QWidget | None, title: str, text: str, danger: bool = False) -> bool:
    """A yes/no question with buttons in the interface language; for a deletion "No" is the default."""
    from mobilya.i18n import tr
    box = QMessageBox(QMessageBox.Icon.Question, title, text,
                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, parent)
    box.button(QMessageBox.StandardButton.Yes).setText(tr("Yes"))
    box.button(QMessageBox.StandardButton.No).setText(tr("button|No"))   # "No" alone is a row number
    box.setDefaultButton(QMessageBox.StandardButton.No if danger else QMessageBox.StandardButton.Yes)
    return (box.exec if hasattr(box, "exec") else box.exec_)() == QMessageBox.StandardButton.Yes


def tell(parent: QWidget | None, title: str, text: str) -> None:
    """A warning with an "OK" button in the interface language."""
    from mobilya.i18n import tr
    box = QMessageBox(QMessageBox.Icon.Warning, title, text, QMessageBox.StandardButton.Ok, parent)
    box.button(QMessageBox.StandardButton.Ok).setText(tr("OK"))
    (box.exec if hasattr(box, "exec") else box.exec_)()


class CascadeMenu(QPushButton):
    """November 2026: a list chosen through a menu with a submenu per group (hovering a group opens its templates
    beside it), over a combo box that stays the list (hidden): its headings (disabled items whose text is "— … —")
    become the submenus, its separators lines, its other items the choices. Choosing one sets the combo and emits its
    ``activated`` as a click in the list would; everything reading the combo works as before."""

    def __init__(self, combo: QComboBox, empty: str = ""):
        super().__init__()
        from mobilya.ui.qt import QMenu
        self.combo, self.empty = combo, empty
        self.setObjectName("cascade")
        self.setMinimumHeight(34)
        self.menu_ = QMenu(self)
        self.menu_.setToolTipsVisible(True)
        self.menu_.aboutToShow.connect(self.rebuild)
        self.setMenu(self.menu_)
        combo.currentIndexChanged.connect(lambda _: self.sync())
        model = combo.model()
        for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset):
            signal.connect(lambda *_: self.sync())
        self.sync()

    @staticmethod
    def heading(text: str) -> str:
        """A heading's name ("" for a choice)."""
        text = text.strip()
        return text[1:-1].strip() if len(text) > 2 and text[0] == "—" and text[-1] == "—" else ""

    def _separator(self, index: int) -> bool:
        return self.combo.itemData(index, Qt.ItemDataRole.AccessibleDescriptionRole) == "separator"

    def groups(self) -> list[tuple[str, list[int]]]:
        """(heading, the rows under it) in the list's order; rows before any heading under ""; -1 a line."""
        result: list[tuple[str, list[int]]] = [("", [])]
        for index in range(self.combo.count()):
            if self._separator(index):
                result[-1][1].append(-1)
                continue
            name = self.heading(self.combo.itemText(index))
            if name:
                result.append((name, []))
            else:
                result[-1][1].append(index)
        return [(name, rows) for name, rows in result if any(r >= 0 for r in rows)]

    def rebuild(self) -> None:
        self.menu_.clear()
        current = self.combo.currentIndex()
        model = self.combo.model()
        for name, rows in self.groups():
            target = self.menu_.addMenu(name) if name else self.menu_
            target.setToolTipsVisible(True)
            rows = [r for k, r in enumerate(rows) if r >= 0 or (0 < k < len(rows) - 1 and rows[k - 1] >= 0)]
            for row in rows:
                if row < 0:
                    target.addSeparator()
                    continue
                icon = self._dot() if row == current else self.combo.itemIcon(row)
                action = target.addAction(icon, self.combo.itemText(row))
                action.setToolTip(self.combo.itemData(row, Qt.ItemDataRole.ToolTipRole) or "")
                item = model.item(row) if hasattr(model, "item") else None
                action.setEnabled(item is None or item.isEnabled())
                if row == current:                  # the chosen one: a dot and bold, no tick box
                    font = action.font()
                    font.setBold(True)
                    action.setFont(font)
                action.triggered.connect(lambda _=False, r=row: self.choose(r))
                if row == current and name:
                    target.menuAction().setIcon(self._dot())

    def _dot(self):
        from mobilya.ui.qt import QColor, QIcon, QPainter, QPixmap
        pixmap = QPixmap(10, 10)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#205d90"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(1, 1, 8, 8)
        painter.end()
        return QIcon(pixmap)

    def choose(self, row: int) -> None:
        self.combo.setCurrentIndex(row)
        self.combo.activated.emit(row)

    def sync(self) -> None:
        """The button reads the chosen item ("Kitchen ▸ Kitchen base cabinet"), or ``empty`` on a heading."""
        index = self.combo.currentIndex()
        text = self.combo.itemText(index) if index >= 0 else ""
        if not text or self.heading(text) or self._separator(index):
            self.setText(self.empty)
            self.setToolTip("")
            return
        group = next((name for name, rows in self.groups() if index in rows), "")
        self.setText(f"{group} ▸ {text}" if group else text)
        self.setToolTip(self.combo.itemData(index, Qt.ItemDataRole.ToolTipRole) or "")

    # November 2026: a long choice ("Empty starts ▸ Empty carcass (…)") no longer holds the panel wide: in a narrow
    # panel its middle is left out on the button (text() and the tooltip keep it whole).
    LEAST = 140

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt API
        hint = super().minimumSizeHint()
        hint.setWidth(min(hint.width(), self.LEAST))
        return hint

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        from mobilya.ui.qt import QStyle, QStyleOptionButton, QStylePainter
        option = QStyleOptionButton()
        self.initStyleOption(option)
        room = self.width() - (self.sizeHint().width() - self.fontMetrics().horizontalAdvance(self.text()))
        if self.fontMetrics().horizontalAdvance(self.text()) > room:
            option.text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideMiddle, max(room, 24))
        QStylePainter(self).drawControl(QStyle.ControlElement.CE_PushButton, option)


class InfoNote(QLabel):
    """November 2026: a long explanation as one short line ("ⓘ How it works"), the whole text its tooltip; a warning
    (a text starting with ⚠) is shown whole."""

    def __init__(self, text: str = "", short: str = ""):
        super().__init__()
        self.setObjectName("hint")
        self.setWordWrap(True)
        self._short = short
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt API
        self.full = text
        warning = text.lstrip().startswith("⚠")
        self.setObjectName("warning" if warning else "hint")
        self.setToolTip("" if warning else text)
        from mobilya.i18n import tr
        super().setText(text if warning or not text else "ⓘ  " + (self._short or tr("How it works (point here)")))
        self.style().unpolish(self)
        self.style().polish(self)

    def text(self) -> str:
        return self.full
