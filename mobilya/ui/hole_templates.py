"""Hole templates (October 2026): the workshop's templates for the carcass joints and the shelf pins, made and given to
cabinets here.

Left only the names of the templates: Freeniture's own first (its rule, shown, not changed: Copy it to make one of
your own), then the workshop's. Right the selected template: its name, a **Connector** list (minifix, confirmat,
dowel, pocket screw, angle connector, shelf pin) and the chosen connector's rule in ranges a beginner fills in
("0–300 mm: 2", "300–500 mm: 3", "longer than 500 mm: 4"; as many ranges as wanted), how far the first and the last
stand from the ends, and a drawing of the selected cabinet's joints with their holes. **Save** keeps the list; **Give
to the selected cabinet** / **to every cabinet** writes a copy into the cabinets (one Undo step); Freeniture's
template given to a cabinet takes its copy away.
"""
from dataclasses import replace
from typing import Any

from mobilya import i18n
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.drilling import joint_lines, joint_positions
from mobilya.domain.hole_templates import (
    COUNT_RANGE, END_RANGE, KINDS, LENGTH_RANGE, MAX_STEPS, HoleRule, HoleTemplate, freeniture_rule,
    freeniture_template, kind_name, spacing_of, starting_rule, user_template,
)
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import hole_templates as service
from mobilya.ui.fields import NoWheelCombo, NumberBox
from mobilya.ui.qt import (
    QBrush, QCheckBox, QColor, QDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QPainter, QPen, QPointF, QPushButton, QRectF, QSizePolicy, QSpinBox, Qt, QVBoxLayout, QWidget,
)

PREVIEW_JOINTS = 2              # the selected cabinet's joints drawn (different lengths)
PREVIEW_ROWS = 6                # with a length in each range
FIXED = 0                       # the row of Freeniture's template: shown, not changed


def _number(value: float) -> str:
    return i18n.number(round(float(value), 1))


def what_the_length_is(kind: str) -> str:
    if kind == "shelf_pin":
        return tr("The length is the depth of the shelf; the first pin is measured from its front.")
    return tr("The length is the jointed board's size along the joint: the depth of a bottom, top or fixed shelf, "
              "the height of a partition. The first one is measured from its front edge.")


class HolePreview(QWidget):
    """The joints (board edges) of the selected cabinet, or sample lengths, with their connectors where the rule
    puts them."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[str, float, list[float]]] = []
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_rows(self, rows: list[tuple[str, float, list[float]]]) -> None:
        self.rows = rows
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(8, 6, -8, -6)
        if not self.rows:
            painter.setPen(QColor("#697b8f"))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, tr("Nothing to draw"))
            return
        longest = max(length for _, length, _ in self.rows)
        label_w = 190.0
        band = area.height() / len(self.rows)
        scale = (area.width() - label_w - 10) / longest
        for index, (label, length, positions) in enumerate(self.rows):
            top = area.top() + index * band + band * 0.25
            painter.setPen(QColor("#263445"))
            painter.drawText(QRectF(area.left(), top - 4, label_w - 8, band * 0.5 + 8),
                             int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), label)
            board = QRectF(area.left() + label_w, top, length * scale, band * 0.42)
            painter.setPen(QPen(QColor("#9a7b55"), 1))
            painter.setBrush(QBrush(QColor("#e8d6b9")))
            painter.drawRect(board)
            painter.setBrush(QBrush(QColor("#e07b1a")))
            painter.setPen(QPen(QColor("#8a4a0e"), 1))
            radius = max(3.0, min(6.0, board.height() / 4))
            for position in positions:
                painter.drawEllipse(QPointF(board.left() + position * scale, board.center().y()), radius, radius)
            painter.setPen(QColor("#205d90"))
            small = painter.font()
            small.setPointSizeF(max(6.5, small.pointSizeF() - 1.5))
            painter.setFont(small)
            below = QRectF(board.left(), board.bottom() + 1, board.width(), band * 0.3)
            if positions:
                painter.drawText(below, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                                 f"← {_number(positions[0])}")
                painter.drawText(below, int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop),
                                 f"{_number(length - positions[-1])} →")
            painter.setFont(self.font())


class RangeRow:
    """One range of the table: "from 300 mm | to [500 mm] | [3] | ✕"; its start is the previous range's end."""

    def __init__(self, high: float, count: int, changed: Any, remove: Any) -> None:
        self.low = QLabel("")
        self.high = NumberBox(*LENGTH_RANGE, 10, 0, " mm")
        self.high.setValue(high)
        self.high.valueChanged.connect(lambda *_: changed())
        self.count = QSpinBox()
        self.count.setRange(*COUNT_RANGE)
        self.count.setValue(count)
        self.count.setMinimumHeight(34)
        self.count.valueChanged.connect(lambda *_: changed())
        self.remove = QPushButton("✕")
        self.remove.setToolTip(tr("Take this range out"))
        self.remove.setFixedWidth(34)
        self.remove.clicked.connect(lambda: remove(self))

    def widgets(self) -> list[QWidget]:
        return [self.low, self.high, self.count, self.remove]

    def value(self) -> tuple[float, int]:
        return self.high.value(), self.count.value()


class HoleTemplatesDialog(QDialog):
    def __init__(self, controller: Any, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(tr("Hole templates"))
        self.resize(1040, 760)
        self._loading = False
        self.dirty = False
        try:
            library = service.library(controller.settings.data_dir)
        except FurnitureError as exc:
            library = []
            self._error = str(exc)
        else:
            self._error = ""
        self.templates: list[HoleTemplate] = [freeniture_template(), *library]
        try:                                    # the workshop's own connectors take a rule too (own:<key>)
            from mobilya.services import own_connectors
            self.own_connectors = own_connectors.library(controller.settings.data_dir)
        except FurnitureError:
            self.own_connectors = []
        self.kinds = [*KINDS, *(c.kind for c in self.own_connectors)]
        layout = QVBoxLayout(self)
        hint = QLabel(tr("A template says, for each kind of connector, how many go into a joint by its length and how "
                         "far the first and the last stand from its ends; the others are spread evenly between them. "
                         "Choose the connector in the list, write its ranges, and give the template to a cabinet or "
                         "to every cabinet in one click. The cabinet's connector stays its own."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        body = QHBoxLayout()
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._show)
        left.addWidget(self.list, 1)
        buttons = QHBoxLayout()
        self.new_button = QPushButton(tr("＋ New"))
        self.new_button.clicked.connect(self.new)
        self.copy_button = QPushButton(tr("Copy"))
        self.copy_button.clicked.connect(self.copy)
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.clicked.connect(self.delete)
        for button in (self.new_button, self.copy_button, self.delete_button):
            buttons.addWidget(button)
        left.addLayout(buttons)
        body.addLayout(left, 2)

        right = QVBoxLayout()
        box = QGroupBox(tr("The template"))
        form = QFormLayout(box)
        self.name = QLineEdit()
        self.name.textEdited.connect(lambda *_: self._changed())
        form.addRow(tr("Name"), self.name)
        self.fixed_note = QLabel(tr("Freeniture's own rule: what a cabinet without a template drills. It cannot be "
                                    "changed; Copy it and the copy is yours to change."))
        self.fixed_note.setObjectName("hint")
        self.fixed_note.setWordWrap(True)
        form.addRow(self.fixed_note)
        self.kind = NoWheelCombo()
        for kind in self.kinds:
            self.kind.addItem(kind_name(kind, self.connector_of(kind)), kind)
        self.kind.currentIndexChanged.connect(lambda *_: self._show_rule())
        form.addRow(tr("Connector"), self.kind)
        self.kind_note = QLabel("")
        self.kind_note.setObjectName("hint")
        self.kind_note.setWordWrap(True)
        form.addRow(self.kind_note)
        self.ranges_host = QWidget()
        self.ranges = QGridLayout(self.ranges_host)
        self.ranges.setContentsMargins(0, 0, 0, 0)
        for column, words in enumerate((tr("Starts at"), tr("Ends at"), tr("How many"))):
            heading = QLabel(words)
            heading.setObjectName("hint")
            self.ranges.addWidget(heading, 0, column)
        self.range_rows: list[RangeRow] = []
        self.longer_low = QLabel("")
        self.longer_words = QLabel(tr("and longer"))
        self.longer = QSpinBox()
        self.longer.setRange(0, COUNT_RANGE[1])
        self.longer.setMinimumHeight(34)
        self.longer.valueChanged.connect(lambda *_: self._changed())
        form.addRow(tr("Ranges"), self.ranges_host)
        self.add_range_button = QPushButton(tr("＋ Add a range"))
        self.add_range_button.clicked.connect(self.add_range)
        form.addRow("", self.add_range_button)
        self.start = NumberBox(*END_RANGE, 1, 1, " mm")
        self.start.valueChanged.connect(lambda *_: self._changed())
        self.start_label = QLabel("")
        form.addRow(self.start_label, self.start)
        self.end = NumberBox(*END_RANGE, 1, 1, " mm")
        self.end.valueChanged.connect(lambda *_: self._changed())
        self.end_label = QLabel("")
        form.addRow(self.end_label, self.end)
        self.dowels = QCheckBox(tr("A dowel beside every cam lock"))
        self.dowels.toggled.connect(lambda *_: self._changed())
        form.addRow("", self.dowels)
        self.summary = QLabel("")
        self.summary.setObjectName("hint")
        self.summary.setWordWrap(True)
        form.addRow(self.summary)
        right.addWidget(box)
        preview_box = QGroupBox(tr("The joints of the selected cabinet with this template"))
        preview_layout = QVBoxLayout(preview_box)
        self.preview = HolePreview()
        preview_layout.addWidget(self.preview)
        right.addWidget(preview_box, 1)
        body.addLayout(right, 5)
        layout.addLayout(body, 1)

        self.status = QLabel(self._error)
        self.status.setWordWrap(True)
        self.status.setObjectName("error" if self._error else "")
        layout.addWidget(self.status)
        bottom = QHBoxLayout()
        self.save_button = QPushButton(tr("Save the templates"))
        self.save_button.clicked.connect(self.save)
        bottom.addWidget(self.save_button)
        bottom.addStretch()
        self.cabinet_button = QPushButton(tr("Give to the selected cabinet"))
        self.cabinet_button.clicked.connect(lambda: self.give(False))
        self.all_button = QPushButton(tr("Give to every cabinet"))
        self.all_button.setObjectName("primary")
        self.all_button.clicked.connect(lambda: self.give(True))
        self.close_button = QPushButton(tr("Close"))
        self.close_button.clicked.connect(self.reject)
        for button in (self.cabinet_button, self.all_button, self.close_button):
            bottom.addWidget(button)
        layout.addLayout(bottom)
        self._fill_list(self._start_row())
        self._enable()

    # ------------------------------------------------------------------ data
    def _selected_cabinet(self) -> tuple[dict | None, Cabinet | None]:
        selected = getattr(self.controller, "_selected_model", None)
        model = selected() if callable(selected) else None
        return model, (Cabinet.of(model["parameters"]) if model is not None else None)

    def _start_row(self) -> int:
        """The template of the selected cabinet: Freeniture's without a copy, the library's when it has the same,
        else the cabinet's copy added to the list (another computer, changed since)."""
        _, cabinet = self._selected_cabinet()
        own = service.cabinet_template(cabinet) if cabinet is not None else None
        if own is None:
            return FIXED if cabinet is not None or len(self.templates) == 1 else 1
        for index, template in enumerate(self.templates):
            if index != FIXED and template == own:
                return index
        if any(t.name.casefold() == own.name.casefold() for t in self.templates):
            own = replace(own, name=self._free_name(own.name))
        self.templates.append(own)
        return len(self.templates) - 1

    def _fill_list(self, row: int) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for template in self.templates:
            self.list.addItem(template.name)
        self.list.item(FIXED).setToolTip(self.fixed_note.text())
        self.list.blockSignals(False)
        self.list.setCurrentRow(max(0, min(row, len(self.templates) - 1)))

    def current(self) -> HoleTemplate | None:
        """The selected template; None for Freeniture's (a cabinet given it keeps no copy)."""
        row = self.list.currentRow()
        return self.templates[row] if FIXED < row < len(self.templates) else None

    def fixed(self) -> bool:
        return self.list.currentRow() == FIXED

    def kind_key(self) -> str:
        return self.kind.currentData() or KINDS[0]

    def connector_of(self, kind: str) -> Any:
        """The workshop's connector of an own kind (own:<key>), else None."""
        return next((c for c in self.own_connectors if c.kind == kind), None)

    def _shown_rule(self, template: HoleTemplate, kind: str) -> HoleRule:
        return template.rule(kind) or freeniture_rule(kind, self.connector_of(kind))

    def _show(self, row: int) -> None:
        template = self.templates[row] if 0 <= row < len(self.templates) else None
        self._loading = True
        try:
            if template is not None:
                self.name.setText(template.name)
            for index, kind in enumerate(self.kinds):       # a kind the template leaves to Freeniture says so
                words = kind_name(kind, self.connector_of(kind))
                if template is not None and row != FIXED and template.rule(kind) is None:
                    words = tr("{connector} (Freeniture's rule)", connector=words)
                self.kind.setItemText(index, words)
        finally:
            self._loading = False
        self._show_rule()

    def _show_rule(self) -> None:
        """The chosen connector's rule of the selected template in the table."""
        row = self.list.currentRow()
        template = self.templates[row] if 0 <= row < len(self.templates) else None
        kind = self.kind_key()
        self._loading = True
        try:
            for item in list(self.range_rows):
                self._drop_row(item)
            if template is not None:
                rule = self._shown_rule(template, kind)
                for high, count in rule.steps:
                    self._add_row(high, count)
                self.longer.setMinimum(0 if rule.longer == 0 else COUNT_RANGE[0])
                self.longer.setSpecialValueText(tr("one every {spacing} mm at most",
                                                   spacing=f"{spacing_of(kind, self.connector_of(kind)):g}"))
                self.longer.setValue(rule.longer)
                self.start.setValue(rule.start)
                self.end.setValue(rule.end)
                self.dowels.setChecked(rule.dowels)
        finally:
            self._loading = False
        if kind == "shelf_pin":
            self.start_label.setText(tr("First pin from the front of the shelf"))
            self.end_label.setText(tr("Last pin from the back of the shelf"))
        else:
            self.start_label.setText(tr("First one from the start (front edge)"))
            self.end_label.setText(tr("Last one from the end (back edge)"))
        note = what_the_length_is(kind)
        if template is not None and not self.fixed() and template.rule(kind) is None:
            note += " " + tr("This template has no rule of its own for it, so Freeniture's rule drills it; change a "
                             "value and the rule is the template's.")
        self.kind_note.setText(note)
        self._layout_ranges()
        self._refresh(template)
        self._enable()

    def _layout_ranges(self) -> None:
        """The table again: each range from the end of the one before; the last row "and longer"."""
        for item in self.range_rows:
            for widget in item.widgets():
                self.ranges.removeWidget(widget)
        for widget in (self.longer_low, self.longer_words, self.longer):
            self.ranges.removeWidget(widget)
        low = 0.0
        for index, item in enumerate(self.range_rows, start=1):
            item.low.setText(f"{_number(low)} mm")
            for column, widget in enumerate(item.widgets()):
                self.ranges.addWidget(widget, index, column)
            low = item.high.value()
        last = len(self.range_rows) + 1
        self.longer_low.setText(f"{_number(low)} mm")
        self.longer_words.setText(tr("and longer") if self.range_rows else tr("every length"))
        self.ranges.addWidget(self.longer_low, last, 0)
        self.ranges.addWidget(self.longer_words, last, 1)
        self.ranges.addWidget(self.longer, last, 2)

    def _add_row(self, high: float, count: int) -> None:
        self.range_rows.append(RangeRow(high, count, self._changed, self.remove_range))

    def _drop_row(self, item: RangeRow) -> None:
        self.range_rows.remove(item)
        for widget in item.widgets():
            self.ranges.removeWidget(widget)
            widget.setParent(None)
            widget.deleteLater()

    def add_range(self) -> None:
        """One more range after the last: 200 mm longer, one connector more."""
        if len(self.range_rows) >= MAX_STEPS:
            return
        if self.range_rows:
            high, count = self.range_rows[-1].value()
            high, count = min(high + 200, LENGTH_RANGE[1]), min(count + 1, COUNT_RANGE[1])
        else:
            high, count = 400.0, 2
        self._add_row(high, count)
        if self.longer.value() and self.longer.value() <= count:
            self._loading = True
            self.longer.setValue(min(count + 1, COUNT_RANGE[1]))
            self._loading = False
        self._layout_ranges()
        self._changed()

    def remove_range(self, item: RangeRow) -> None:
        self._drop_row(item)
        self._layout_ranges()
        self._changed()

    def _built_rule(self) -> HoleRule:
        return HoleRule(tuple(item.value() for item in self.range_rows), self.longer.value(), self.start.value(),
                        self.end.value(), self.dowels.isChecked())

    def _changed(self) -> None:
        if self._loading:
            return
        row = self.list.currentRow()
        if not FIXED < row < len(self.templates):
            return
        self._layout_ranges()
        kind = self.kind_key()
        try:
            template = self.templates[row].with_rule(kind, self._built_rule())
            template = replace(template, name=self.name.text())
        except ValueError as exc:
            self.say(str(exc), False)
            self._enable(valid=False)
            return
        clash = next((t for i, t in enumerate(self.templates) if i != row and t.name.casefold() ==
                      template.name.casefold()), None)
        if clash is not None:
            self.say(tr("Another template is called {name}; give this one another name.", name=template.name), False)
            self._enable(valid=False)
            return
        had_rule = self.templates[row].rule(kind) is not None
        self.templates[row] = template
        self.list.item(row).setText(template.name)
        if not had_rule:
            self._show(row)                      # the kind's rule is the template's now: its words in the list
        self.dirty = True
        self.say("")
        self._refresh(template)
        self._enable()

    def _refresh(self, template: HoleTemplate | None) -> None:
        kind = self.kind_key()
        self.dowels.setVisible(kind == "minifix")
        if template is None:
            self.summary.setText("")
            self.preview.set_rows([])
            return
        rule = self._shown_rule(template, kind)
        connector = self.connector_of(kind)
        self.summary.setText(rule.describe(kind, connector))
        spacing = spacing_of(kind, connector)

        def positions(length: float) -> list[float]:
            found = rule.positions(length, spacing)
            if found is not None:
                return found
            if kind == "shelf_pin":
                return [length / 2]
            if connector is not None:
                return joint_positions("own", length, connector.end, connector.spacing)
            return joint_positions(kind, length)

        _, cabinet = self._selected_cabinet()
        rows = []
        if cabinet is not None and kind != "shelf_pin":
            seen = set()
            for role, _, length in joint_lines(cabinet):
                if round(length) in seen or len(rows) >= PREVIEW_JOINTS:
                    continue
                seen.add(round(length))
                found = positions(length)
                part = next((p.display_name for p in cabinet.parts() if p.role == role), role)
                rows.append((tr("{part}: {length} mm → {count}", part=part, length=_number(length),
                                count=len(found)), length, found))
        samples = [high for high, _ in rule.steps]
        samples.append((rule.steps[-1][0] + 200) if rule.steps else 560.0)       # one longer than the last range
        for length in samples:
            if len(rows) >= PREVIEW_ROWS:
                break
            found = positions(length)
            rows.append((tr("{length} mm → {count}", length=_number(length), count=len(found)), length, found))
        self.preview.set_rows(rows)

    def _enable(self, valid: bool = True) -> None:
        editable = FIXED < self.list.currentRow() < len(self.templates)
        model, _ = self._selected_cabinet()
        cabinets = bool((getattr(self.controller, "project", None) or {}).get("cabinets"))
        self.copy_button.setEnabled(0 <= self.list.currentRow() < len(self.templates))
        self.delete_button.setEnabled(editable)
        self.fixed_note.setVisible(not editable)
        self.save_button.setEnabled(valid and not self._error)
        self.cabinet_button.setEnabled(valid and model is not None)
        self.all_button.setEnabled(valid and cabinets)
        for widget in (self.name, self.ranges_host, self.add_range_button, self.start, self.end, self.dowels):
            widget.setEnabled(editable)
        self.longer.setEnabled(editable)

    def say(self, text: str, ok: bool = True) -> None:
        self.status.setText(text)
        self.status.setObjectName("" if ok else "error")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    # ------------------------------------------------------------------ actions
    def _free_name(self, base: str) -> str:
        names = {t.name.casefold() for t in self.templates}
        name, number = base, 2
        while name.casefold() in names:
            name, number = f"{base} {number}", number + 1
        return name

    def new(self) -> None:
        """A new template: Freeniture's numbers for every connector, to change."""
        self.templates.append(user_template(self._free_name(tr("New template"))))
        self.dirty = True
        self._fill_list(len(self.templates) - 1)

    def copy(self) -> None:
        """A copy of the selected template (of Freeniture's: its rule for every connector, with numbers of its own
        on the longer joints)."""
        row = self.list.currentRow()
        if not 0 <= row < len(self.templates):
            return
        template = self.templates[row]
        if row == FIXED:
            template = HoleTemplate(template.name, {kind: starting_rule(kind) for kind in KINDS})
        self.templates.append(replace(template, name=self._free_name(template.name)))
        self.dirty = True
        self._fill_list(len(self.templates) - 1)

    def delete(self) -> None:
        row = self.list.currentRow()
        if not FIXED < row < len(self.templates):
            return
        del self.templates[row]
        self.dirty = True
        self._fill_list(row)
        self.say(tr("Deleted from the list; Save the templates to keep the change. Cabinets keep their copy."))

    def save(self) -> bool:
        try:
            service.save(self.controller.settings.data_dir, self.templates[FIXED + 1:])
        except (OSError, ValueError) as exc:
            self.say(tr("The templates could not be saved: {error}", error=str(exc)), False)
            return False
        self.dirty = False
        self.say(tr("{count} hole templates saved.", count=len(self.templates) - 1))
        refresh = getattr(self.controller, "hole_templates_changed", None)
        if callable(refresh):
            refresh()
        return True

    def give(self, every: bool) -> None:
        """The selected template to the selected cabinet or to every cabinet (Freeniture's: their copies go)."""
        template = self.current()
        model, _ = self._selected_cabinet()
        names = None if every else ([model["name"]] if model is not None else [])
        try:
            count = self.controller.apply_hole_template(template, names)
        except ValueError as exc:
            self.say(str(exc), False)
            return
        if count:
            self.say(tr("The hole template went to {count} cabinets in one step (Edit ▸ Undo takes it back).",
                        count=count))
        elif count == 0:
            self.say(tr("Nothing to change: the cabinets have this template already."), True)
        self._refresh(self.templates[self.list.currentRow()] if self.list.currentRow() >= 0 else None)
        self._enable()

    def reject(self) -> None:  # noqa: D102 - asks before unsaved templates are lost
        if self.dirty and not self._error:
            from mobilya.ui.qt import QMessageBox
            answer = QMessageBox.question(self, tr("Hole templates"), tr("Save the changed templates?"),
                                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard |
                                          QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                return
            if answer == QMessageBox.StandardButton.Save and not self.save():
                return
        super().reject()


__all__ = ["HolePreview", "HoleTemplatesDialog"]
