"""The selected cabinet's part exceptions (stages O1, O2): a small list with buttons per exception. October 2026: it
folds (closed, its title says how many; open by itself when one is not applied) and stands under the form.

Applied exceptions say what is made differently from the rule and offer "Back to the rule"; an exception whose part
the rules have taken away ("orphan") or that cannot be applied now ("blocked") says why and offers "Remove" (an
orphan) or "Back to the rule". Each button changes the model at once, as one FreeCAD Undo step. "This part" opens the
part's page (stage O2); "Mark in 3D" outlines the changed parts in the 3D view.
"""
from mobilya.i18n import tr
from mobilya.services.overrides import ExceptionRow
from .qt import QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget, Signal

STATE_MARKS = {"applied": "✓", "orphan": "◌", "blocked": "⚠"}


class ExceptionsBox(QFrame):
    """``reset_requested(role, key, orphan)`` when a row's button is pressed; ``open_requested(role)`` for "This
    part"; ``marks_toggled(on)`` for the outline of the changed parts in 3D."""
    reset_requested = Signal(str, str, bool)
    open_requested = Signal(str)
    marks_toggled = Signal(bool)

    def __init__(self, marks: bool = True) -> None:
        super().__init__()
        self.setObjectName("exceptionsBox")
        self.setStyleSheet("QFrame#exceptionsBox { background: white; border: 1px solid #d7dee8; border-radius: 6px; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)
        self.title = QPushButton("")          # the fold: a click opens or closes the list
        self.title.setObjectName("link")
        self.title.setStyleSheet("font-weight: 650; text-align: left;")
        self.title.setCheckable(True)
        self.title.setToolTip(tr("Show or hide the settings made for single parts"))
        self.title.toggled.connect(self._fold)
        self._count_text = ""
        layout.addWidget(self.title)
        self.marks = QCheckBox(tr("✎ Mark in 3D"))
        self.marks.setToolTip(tr("Outline the parts made differently from the rule in the 3D view (their colour "
                                 "stays); the tree marks them with ✎"))
        self.marks.setChecked(marks)
        self.marks.toggled.connect(self.marks_toggled.emit)
        self.hint = QLabel(tr("Settings made for single parts after the rules. Click a part in the 3D view (or "
                              "'This part') to change it; each button changes the model at once and Edit ▸ Undo "
                              "brings it back."))
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        layout.addWidget(self.marks)            # under the hint: the title alone fits the narrow panel
        self.rows_host = QWidget()
        self.rows = QVBoxLayout(self.rows_host)
        self.rows.setContentsMargins(0, 2, 0, 0)
        self.rows.setSpacing(4)
        layout.addWidget(self.rows_host)
        self._fold(False)
        self.buttons: list[QPushButton] = []
        self.open_buttons: list[QPushButton] = []
        self.entries: list[ExceptionRow] = []
        self.hide()

    def set_rows(self, rows: list[ExceptionRow], enabled: bool = True) -> None:
        """Show these exceptions (none: the box hides)."""
        while self.rows.count():
            item = self.rows.takeAt(0)
            old = item.widget()
            if old is not None:             # hidden at once, deleted by Qt after the click that rebuilt the list
                old.hide()                  # (setParent(None) would free the clicked button inside its own click)
                old.deleteLater()
        self.buttons, self.open_buttons, self.entries = [], [], list(rows)
        waiting = sum(1 for row in rows if row.state != "applied")
        if waiting:
            self._count_text = tr("Part exceptions: {count} ({waiting} not applied)", count=len(rows),
                                  waiting=waiting)
        else:
            self._count_text = tr("Part exceptions: {count}", count=len(rows))
        for row in rows:
            self.rows.addWidget(self._row(row, enabled))
        if waiting and not self.title.isChecked():
            self.title.setChecked(True)         # one that is not applied is shown at once
        else:
            self._fold(self.title.isChecked())
        self.setVisible(bool(rows))

    def _fold(self, open_: bool) -> None:
        self.title.setText(("▾ " if open_ else "▸ ") + self._count_text)
        self.hint.setVisible(open_)
        self.marks.setVisible(open_)
        self.rows_host.setVisible(open_)

    def _row(self, row: ExceptionRow, enabled: bool) -> QWidget:
        widget = QWidget()
        line = QHBoxLayout(widget)
        line.setContentsMargins(0, 0, 0, 0)
        text = f"{STATE_MARKS.get(row.state, '')} {row.text}"
        if row.state == "orphan":
            text += "\n" + row.reason
        elif row.state == "blocked":
            text += "\n" + tr("Not applied: {reason}", reason=row.reason)
        label = QLabel(text)
        label.setWordWrap(True)
        if row.state != "applied":
            label.setObjectName("warning")
        line.addWidget(label, 1)
        orphan = row.state == "orphan"
        if not orphan or row.reason == tr("The part is left out by another exception."):
            opener = QPushButton(tr("This part"))        # an orphan of the rules has no part to show
            opener.setObjectName("link")
            opener.setToolTip(tr("Open the page of this part"))
            opener.setEnabled(enabled)
            opener.clicked.connect(lambda _=False, r=row.role: self.open_requested.emit(r))
            line.addWidget(opener)
            self.open_buttons.append(opener)
        button = QPushButton(tr("Remove") if orphan else tr("Back to the rule"))
        button.setObjectName("link")
        button.setToolTip(tr("Remove this exception for good") if orphan else
                          tr("Make this part as the rule makes it again"))
        button.setEnabled(enabled)
        button.clicked.connect(lambda _=False, r=row.role, k=row.key, o=orphan: self.reset_requested.emit(r, k, o))
        line.addWidget(button)
        self.buttons.append(button)
        return widget

    def set_enabled(self, enabled: bool) -> None:
        for button in self.buttons + self.open_buttons:
            button.setEnabled(enabled)
