"""The cut list's own columns (November 2026): which columns the "My columns (Excel)" file has, in which order.

One list: the ticked columns at the top in the order of the file, the others under them. Tick a column to add it
(it goes to the end of the file), untick it to leave it out; drag a row, or use the arrows, to move it. "Default"
brings back the workshop list. The app keeps the choice in the preferences, for every project.
"""
from typing import Iterable

from mobilya.i18n import tr
from mobilya.services.cutlist import COLUMNS, DEFAULT_COLUMNS, clean_columns, column_of, column_title
from mobilya.ui.qt import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, Qt,
    QVBoxLayout, QWidget,
)

KEY = Qt.ItemDataRole.UserRole


class ColumnsDialog(QDialog):
    def __init__(self, chosen: Iterable[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Cut list columns"))
        self.resize(460, 560)
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Tick the columns the file should have; drag them (or use the arrows) into the order you "
                         "want. Every value gets its own cell. The choice is kept for every project."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        row = QHBoxLayout()
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setAlternatingRowColors(True)
        self.list.itemChanged.connect(self._ticked)
        self.list.model().rowsMoved.connect(lambda *_: self._show_order())
        self.list.currentRowChanged.connect(lambda *_: self._buttons())
        row.addWidget(self.list, 1)
        side = QVBoxLayout()
        self.up = QPushButton("▲")
        self.up.setToolTip(tr("Move up"))
        self.up.clicked.connect(lambda: self.move(-1))
        self.down = QPushButton("▼")
        self.down.setToolTip(tr("Move down"))
        self.down.clicked.connect(lambda: self.move(1))
        for button in (self.up, self.down):
            button.setFixedWidth(36)
            side.addWidget(button)
        side.addStretch()
        row.addLayout(side)
        layout.addLayout(row, 1)
        self.order = QLabel("")
        self.order.setObjectName("hint")
        self.order.setWordWrap(True)
        layout.addWidget(self.order)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.reset_button = buttons.addButton(tr("Default"), QDialogButtonBox.ButtonRole.ResetRole)
        self.reset_button.setToolTip(tr("The workshop list: {columns}",
                                        columns=" · ".join(column_title(k) for k in DEFAULT_COLUMNS)))
        self.reset_button.clicked.connect(lambda: self.set_columns(DEFAULT_COLUMNS))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        layout.addWidget(buttons)
        self.set_columns(clean_columns(chosen))

    # ------------------------------------------------------------------ the list
    def set_columns(self, keys: Iterable[str]) -> None:
        keys = list(keys)
        rest = [column.key for column in COLUMNS if column.key not in keys]
        self.list.blockSignals(True)
        self.list.clear()
        for key in keys + rest:
            item = QListWidgetItem(column_title(key))
            item.setData(KEY, key)
            tip = column_of(key).tip
            if tip:
                item.setToolTip(tr(tip))
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable
                          | Qt.ItemFlag.ItemIsDragEnabled)
            item.setCheckState(Qt.CheckState.Checked if key in keys else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self._show_order()

    def columns(self) -> tuple[str, ...]:
        """The ticked columns, top to bottom: the file's columns in its order."""
        return tuple(self.list.item(i).data(KEY) for i in range(self.list.count())
                     if self.list.item(i).checkState() == Qt.CheckState.Checked)

    def _ticked(self, item: QListWidgetItem) -> None:
        """A ticked column goes to the end of the ticked ones, an unticked one to the top of the others."""
        row = self.list.row(item)
        others = [i for i in range(self.list.count()) if i != row
                  and self.list.item(i).checkState() == Qt.CheckState.Checked]
        target = len(others)
        if target != row:
            self.list.blockSignals(True)
            taken = self.list.takeItem(row)
            self.list.insertItem(target, taken)
            self.list.blockSignals(False)
            self.list.setCurrentRow(target)
        self._show_order()

    def move(self, step: int) -> None:
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count():
            return
        self.list.blockSignals(True)
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.blockSignals(False)
        self.list.setCurrentRow(target)
        self._show_order()

    def _buttons(self) -> None:
        row = self.list.currentRow()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < self.list.count() - 1)

    def _show_order(self) -> None:
        keys = self.columns()
        self.ok_button.setEnabled(bool(keys))
        self.order.setText(tr("In the file: {columns}", columns=" · ".join(column_title(k) for k in keys))
                           if keys else tr("Tick at least one column."))
        self._buttons()


__all__ = ["ColumnsDialog"]
