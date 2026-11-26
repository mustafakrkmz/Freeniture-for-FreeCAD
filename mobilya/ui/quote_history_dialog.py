"""The quote history (E+): every numbered quote, its status, and what to do with an old one.

One row per quote (newest first): number, date, customer, project, total and status. The status
is a plain choice (taslak / gönderildi / kabul / ret) saved at once. Buttons: write the PDF of the
chosen quote again (same number, date and prices), copy it as a new quote (new number, today's
date), or take its customer and notes into the form for a new quote of the current project. The
number prefix sits at the bottom with a short explanation (most users keep ``T``).
"""
from pathlib import Path
from typing import Any

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.quote_history import STATUSES, status_names
from mobilya.ui.fields import NoWheelCombo
from mobilya.ui.qt import (
    QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, Qt,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from mobilya.ui.report import money



def columns() -> list[str]:
    return [tr("Quote no"), tr("Date"), tr("Customer"), tr("Project"), tr("Total"), tr("Status")]


class QuoteHistoryDialog(QDialog):
    def __init__(self, controller: Any, parent: QWidget | None = None):
        super().__init__(parent)
        self.controller = controller
        self.history = controller.history
        self.setWindowTitle(tr("Quote history"))
        self.resize(820, 460)
        layout = QVBoxLayout(self)
        hint = QLabel(tr("Every quote PDF is kept here with its number. Set the status when you send it and when "
                         "the customer answers. An old quote never changes: copy it to make a new one."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.table = QTableWidget(0, len(columns()))
        self.table.setHorizontalHeaderLabels(columns())
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table, 1)
        self.empty = QLabel(tr("No quotes yet: the Quote PDF button makes the first one."))
        self.empty.setObjectName("hint")
        layout.addWidget(self.empty)
        actions = QHBoxLayout()
        self.pdf_button = QPushButton(tr("PDF again"))
        self.pdf_button.setToolTip(tr("The chosen quote as it was made: same number, date and prices"))
        self.pdf_button.clicked.connect(self.write_again)
        self.copy_button = QPushButton(tr("Copy as a new quote"))
        self.copy_button.setToolTip(tr("Same items and prices with a new number and today's date (e.g. when the "
                                       "old one has expired)"))
        self.copy_button.clicked.connect(self.copy_selected)
        self.form_button = QPushButton(tr("Use customer and notes"))
        self.form_button.setToolTip(tr("Puts the customer and the notes of the chosen quote into the form, for a "
                                       "new quote of the current project"))
        self.form_button.clicked.connect(self.use_in_form)
        for button in (self.pdf_button, self.copy_button, self.form_button):
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        prefix_row = QHBoxLayout()
        prefix_row.addWidget(QLabel(tr("Number prefix")))
        self.prefix = QLineEdit(controller.prefix)
        self.prefix.setMaxLength(6)
        self.prefix.setMaximumWidth(90)
        self.prefix.setToolTip(tr("Letters and digits, at most 6 (T = teklif). Numbers start again at 1 each year."))
        self.prefix.editingFinished.connect(self._prefix_changed)
        prefix_row.addWidget(self.prefix)
        self.next_label = QLabel("")
        self.next_label.setObjectName("hint")
        prefix_row.addWidget(self.next_label, 1)
        layout.addLayout(prefix_row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Close"))
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        self.quotes = []
        self.reload()

    # -------------------------------------------------------------- data
    def reload(self, select: str = "") -> None:
        self.quotes = self.history.quotes()
        names = status_names()
        self.table.setRowCount(len(self.quotes))
        for row, stored in enumerate(self.quotes):
            values = [stored.number, f"{stored.day:%d.%m.%Y}", stored.customer or "—", stored.project or "—",
                      f"{money(stored.total)} {stored.currency}"]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 4:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if column == 0 and stored.copied_from:
                    item.setToolTip(tr("Copy of {number}", number=stored.copied_from))
                self.table.setItem(row, column, item)
            combo = NoWheelCombo()
            for key in STATUSES:
                combo.addItem(names[key], key)
            combo.setCurrentIndex(combo.findData(stored.status))
            combo.currentIndexChanged.connect(lambda _, number=stored.number, box=combo: self._status(number, box))
            self.table.setCellWidget(row, 5, combo)
            if stored.number == select:
                self.table.selectRow(row)
        self.empty.setVisible(not self.quotes)
        self.next_label.setText(tr("next: {number}", number=self.history.next_number(self.controller.prefix)))
        self._selection_changed()

    def selected(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return self.quotes[rows[0].row()] if rows else None

    def _selection_changed(self) -> None:
        chosen = self.selected() is not None
        for button in (self.pdf_button, self.copy_button, self.form_button):
            button.setEnabled(chosen)

    def _message(self, text: str, ok: bool) -> None:
        self.controller.app._message(text, ok)

    def _status(self, number: str, combo) -> None:
        try:
            self.history.set_status(number, combo.currentData())
        except FurnitureError as exc:
            self._message(str(exc), False)
            self.reload(number)
            return
        self._message(tr("Quote {number}: {status}", number=number, status=combo.currentText()), True)

    def _prefix_changed(self) -> None:
        self.prefix.setText(self.controller.set_prefix(self.prefix.text()))
        self.reload()

    # -------------------------------------------------------------- actions
    def _target(self, number: str) -> Path | None:
        app = self.controller.app
        app.settings.output_dir.mkdir(parents=True, exist_ok=True)
        default = app.settings.output_dir / f"{tr('quote')}_{number}.pdf"
        path, _ = QFileDialog.getSaveFileName(self, tr("Quote PDF"), str(default), "PDF (*.pdf)")
        return Path(path) if path else None

    def write_again(self, path: Path | None = None) -> str | None:
        stored = self.selected()
        if stored is None:
            return None
        path = path or self._target(stored.number)
        if path is None:
            return None
        try:
            written = self.controller.write_stored(stored, path.with_suffix(".pdf").resolve())
        except (FurnitureError, OSError) as exc:
            self._message(str(exc), False)
            return None
        self._message(tr("Quote saved: {result}", result=f"{stored.number} → {written}"), True)
        return written

    def copy_selected(self, path: Path | None = None) -> str | None:
        stored = self.selected()
        if stored is None:
            return None
        path = path or self._target(self.history.next_number(self.controller.prefix))
        if path is None:
            return None
        try:
            from mobilya.ui.quote_pdf import check_quote_target
            target = path.with_suffix(".pdf").resolve()
            check_quote_target(target)
            copy = self.history.duplicate(stored.number, self.controller.prefix)
            written = self.controller.write_stored(copy, target)
        except (FurnitureError, OSError) as exc:
            self._message(str(exc), False)
            return None
        self._message(tr("Quote {number} copied as {copy}: {path}", number=stored.number, copy=copy.number,
                         path=written), True)
        self.reload(copy.number)
        return copy.number

    def use_in_form(self) -> None:
        stored = self.selected()
        if stored is None:
            return
        self.controller.customer.setText(stored.customer)
        self.controller.notes.setText(stored.notes)
        self._message(tr("The customer and notes of {number} are in the form; the next PDF gets a new number.",
                         number=stored.number), True)
        self.accept()
