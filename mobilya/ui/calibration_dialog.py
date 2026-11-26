"""Labour calibration (E+): measured times against the estimate, and the factors the user accepts.

One row per measured operation: how many records, the measured hours, today's estimate and its
difference, the suggested factor and the estimate it would give. Each row has a tick (on when
the factor makes the estimate closer); "Apply the ticked factors" stores them with the prices,
"Cancel" changes nothing. Lines of the files that could not be used are listed below the table.

E++: when the time sheets were written per cabinet, a second table proposes factors per cabinet
type and per material of an operation (on top of the operation's factor: ticking one ticks its
operation too). The summary gives how far the estimate is off row by row, now and with the ticks.
"""
from mobilya import i18n
from mobilya.i18n import tr
from mobilya.services.labour import LabourSettings, operation_name
from mobilya.services.labour_calibration import MIN_RECORDS, Calibration, GroupSuggestion, apply
from mobilya.ui.qt import (
    QCheckBox, QDialog, QDialogButtonBox, QHeaderView, QLabel, QPlainTextEdit, Qt, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)


def _hours(minutes: float) -> str:
    return i18n.number(minutes / 60, ".2f")


def _percent(value: float) -> str:
    return f"{value:+.0f} %"


def columns() -> list[str]:
    return [tr("Use"), tr("Operation"), tr("Records"), tr("Measured h"), tr("Estimate now h"), tr("Difference"),
            tr("Suggested factor"), tr("New estimate h"), tr("New difference")]


def group_columns() -> list[str]:
    """E++: the table of type and material factors."""
    return [tr("Use"), tr("Operation"), tr("Cabinet type or material"), tr("Records"), tr("Measured h"),
            tr("Estimate now h"), tr("Difference"), tr("Suggested factor"), tr("New estimate h"), tr("New difference")]


def _table(rows: int, headers: list[str], stretch: int) -> QTableWidget:
    table = QTableWidget(rows, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return table


def _factor_text(factor: float, now: float, clamped: bool) -> str:
    text = f"× {i18n.number(factor)}" + (f"  ({tr('was')} × {i18n.number(now)})" if now != 1 else "")
    return text + (" ⚠" if clamped else "")


class CalibrationDialog(QDialog):
    def __init__(self, calibration: Calibration, settings: LabourSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Measured times"))
        self.resize(940, 560)
        self.calibration = calibration
        self.settings = settings
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Your measured times against Freeniture's estimate. A factor multiplies the estimated work of "
                         "that operation (setup times stay as you set them). Difference: how far the estimate is "
                         "below (−) or above (+) what you measured. Tick the factors you want and apply them; "
                         "nothing changes otherwise."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.table = _table(len(calibration.suggestions), columns(), 1)
        self.ticks: dict[str, QCheckBox] = {}
        for row, item in enumerate(calibration.suggestions):
            tick = QCheckBox()
            tick.setChecked(abs(item.error_after) < abs(item.error_before) and item.factor != item.factor_now)
            tick.toggled.connect(lambda on, op=item.operation: self._operation_ticked(op, on))
            self.ticks[item.operation] = tick
            self.table.setCellWidget(row, 0, tick)
            values = [operation_name(item.operation), str(item.rows), _hours(item.measured), _hours(item.before),
                      _percent(item.error_before), _factor_text(item.factor, item.factor_now, item.clamped),
                      _hours(item.after), _percent(item.error_after)]
            for column, text in enumerate(values, 1):
                cell = QTableWidgetItem(text)
                if column >= 2:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if item.clamped and column == 6:
                    cell.setToolTip(tr("Limited to 0.2–5: check the measured times of this operation."))
                self.table.setItem(row, column, cell)
        layout.addWidget(self.table, 1)
        self.group_ticks: dict[tuple[str, str, str], QCheckBox] = {}
        self.groups = None
        if calibration.groups:          # E++: per cabinet type and per material
            note = QLabel(tr("Per cabinet type and per material (from time sheets per cabinet, at least {count} "
                             "records each). These factors come on top of the operation's factor above.",
                             count=MIN_RECORDS))
            note.setObjectName("hint")
            note.setWordWrap(True)
            layout.addWidget(note)
            self.groups = _table(len(calibration.groups), group_columns(), 2)
            for row, group in enumerate(calibration.groups):
                tick = QCheckBox()
                tick.setChecked(abs(group.error_after) < abs(group.error_before) and group.factor != group.factor_now)
                tick.toggled.connect(lambda on, g=group: self._group_ticked(g, on))
                self.group_ticks[self._key(group)] = tick
                self.groups.setCellWidget(row, 0, tick)
                kind = tr("type") if group.dimension == "kind" else tr("material")
                values = [operation_name(group.operation), f"{group.name} ({kind})", str(group.rows),
                          _hours(group.measured), _hours(group.before), _percent(group.error_before),
                          _factor_text(group.factor, group.factor_now, group.clamped), _hours(group.after),
                          _percent(group.error_after)]
                for column, text in enumerate(values, 1):
                    cell = QTableWidgetItem(text)
                    if column >= 3:
                        cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.groups.setItem(row, column, cell)
            layout.addWidget(self.groups, 1)
            for group in calibration.groups:          # a ticked group needs its operation's factor
                if self.group_ticks[self._key(group)].isChecked() and group.operation in self.ticks:
                    self.ticks[group.operation].setChecked(True)
        self.summary = QLabel("")
        self.summary.setStyleSheet("font-weight: 600;")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        if calibration.problems:
            problems = QPlainTextEdit("\n".join(calibration.problems))
            problems.setReadOnly(True)
            problems.setMaximumHeight(80)
            layout.addWidget(QLabel(tr("Lines that were not used:")))
            layout.addWidget(problems)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        self.apply_button = buttons.addButton(tr("Apply the ticked factors"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_button.setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._summary()

    @staticmethod
    def _key(group: GroupSuggestion) -> tuple[str, str, str]:
        return group.operation, group.dimension, group.value

    def _operation_ticked(self, operation: str, on: bool) -> None:
        if not on:                      # without its operation's factor a group factor would be off
            for group in self.calibration.groups:
                if group.operation == operation:
                    self.group_ticks[self._key(group)].setChecked(False)
        self._summary()

    def _group_ticked(self, group: GroupSuggestion, on: bool) -> None:
        if on and group.operation in self.ticks:
            self.ticks[group.operation].setChecked(True)
        self._summary()

    def chosen(self) -> dict[str, float]:
        return {item.operation: item.factor for item in self.calibration.suggestions
                if self.ticks[item.operation].isChecked()}

    def chosen_groups(self) -> list[GroupSuggestion]:
        return [group for group in self.calibration.groups if self.group_ticks[self._key(group)].isChecked()]

    def result_settings(self) -> LabourSettings:
        return apply(self.settings, self.chosen(), self.chosen_groups())

    def _summary(self, *_) -> None:
        chosen = self.chosen()
        if self.calibration.groups and self.calibration.measurements:
            before = self.calibration.error(self.settings)
            new = self.calibration.error(self.result_settings())
            self.summary.setText(tr("Row by row, the estimate is off by {before} % now and by {after} % with the "
                                    "ticked factors.", before=f"{before:.0f}", after=f"{new:.0f}"))
        else:
            measured = sum(s.measured for s in self.calibration.suggestions)
            after = sum(s.after if s.operation in chosen else s.before for s in self.calibration.suggestions)
            before = self.calibration.total_error(after=False)
            new = abs(after - measured) / measured * 100 if measured else 0.0
            self.summary.setText(tr("All measured operations: the estimate is off by {before} % now and by {after} % "
                                    "with the ticked factors.", before=f"{before:.0f}", after=f"{new:.0f}"))
        self.apply_button.setEnabled(bool(chosen) or bool(self.chosen_groups()))
