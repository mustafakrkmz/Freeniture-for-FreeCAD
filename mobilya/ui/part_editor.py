""""This part": the settings one part offers, as plain fields (stage D+, solid-wood pieces).

The editor is generic: it shows a list of parts and, for the chosen one, a field per ``Adjustable`` the service
offers (a tick box for "leave this part out", a number with − / + for lengths, a list for choices, an editable list
for a wood). "Apply to this part" sends only the settings that differ from what the part has now, as one model
change and one FreeCAD Undo step; a value equal to the rule takes the exception away. The service refuses what cannot
be made, with the reason. The exception list under it (``ExceptionsBox``) brings parts back to the rule.
"""
from typing import Any

from mobilya.domain.overrides import Adjustable
from mobilya.i18n import tr
from .fields import NoWheelCombo, NumberBox, NumberField
from .qt import QCheckBox, QFormLayout, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget, Signal


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return tr("yes") if value else tr("no")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


class PartEditor(QFrame):
    """``part_chosen(role)`` when another part is picked; ``apply_requested(role, [(key, value), ...])``."""
    part_chosen = Signal(str)
    apply_requested = Signal(str, list)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("partEditor")
        self.setStyleSheet("QFrame#partEditor { background: white; border: 1px solid #d7dee8; border-radius: 6px; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)
        title = QLabel(tr("This part"))
        title.setStyleSheet("font-weight: 650;")
        layout.addWidget(title)
        hint = QLabel(tr("Change one part only, after the rules: one leg longer for an uneven floor, one rail "
                         "higher, a stretcher left out, a part in another wood. Each change is one Undo step."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.part_choice = NoWheelCombo()
        self.part_choice.currentIndexChanged.connect(self._chosen)
        layout.addWidget(self.part_choice)
        self.fields_host = QWidget()
        self.form = QFormLayout(self.fields_host)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        layout.addWidget(self.fields_host)
        self.apply_button = QPushButton(tr("Apply to this part"))
        self.apply_button.setMinimumHeight(36)
        self.apply_button.clicked.connect(self._apply)
        layout.addWidget(self.apply_button)
        self.widgets: dict[str, Any] = {}
        self.settings: list[Adjustable] = []
        self.species_names: list[str] = []
        self.hide()

    # ------------------------------------------------------------------ filling
    def set_parts(self, parts: list[tuple[str, str]], keep: str | None = None) -> None:
        """(role, name) of every part of the selected piece; none hides the editor."""
        self.part_choice.blockSignals(True)
        self.part_choice.clear()
        for role, name in parts:
            self.part_choice.addItem(name, role)
        index = self.part_choice.findData(keep) if keep else -1
        self.part_choice.setCurrentIndex(max(0, index))
        self.part_choice.blockSignals(False)
        self.setVisible(bool(parts))

    @property
    def role(self) -> str | None:
        return self.part_choice.currentData()

    def _chosen(self, *_: Any) -> None:
        if self.role:
            self.part_chosen.emit(self.role)

    def set_settings(self, settings: list[Adjustable], enabled: bool = True) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)
        self.widgets, self.settings = {}, list(settings)
        for item in settings:
            widget = self._widget(item)
            self.widgets[item.key] = widget
            label = "" if item.kind == "flag" else item.label
            if label:
                self.form.addRow(label, widget)
            else:
                self.form.addRow(widget)
            notes = []
            if item.changed:
                notes.append(tr("Rule: {value}", value=_text(item.rule)) + ("" if item.kind == "flag" else
                                                                            f" {item.unit}".rstrip()))
            if item.state != "applied" and item.reason:
                notes.append("⚠ " + item.reason)
            elif item.note:
                notes.append(item.note)
            if notes:
                note = QLabel(" · ".join(notes))
                note.setObjectName("warning" if item.state != "applied" else "hint")
                note.setWordWrap(True)
                self.form.addRow(note)
        self.apply_button.setEnabled(enabled and bool(settings))

    def _widget(self, item: Adjustable) -> QWidget:
        if item.kind == "flag":
            box = QCheckBox(item.label)
            box.setChecked(bool(item.current))
            return box
        if item.kind == "length":
            low = item.minimum if item.minimum is not None else -10000
            high = item.maximum if item.maximum is not None else 10000
            box = NumberBox(min(low, item.current or 0), max(high, item.current or 0), item.step or 1, 1,
                            f" {item.unit}" if item.unit else "")
            box.setValue(float(item.current or 0))
            box.setToolTip(tr("From {low} to {high} {unit}", low=_text(low), high=_text(high), unit=item.unit))
            return NumberField(box)
        combo = NoWheelCombo()
        combo.setEditable(item.kind == "text")
        if item.kind == "choice":
            for value, text in item.choices:
                combo.addItem(text, value)
            combo.setCurrentIndex(max(0, combo.findData(item.current)))
        else:
            combo.addItems(self.species_names)
            combo.setCurrentText(str(item.current or ""))
        return combo

    def values(self) -> dict[str, Any]:
        result = {}
        for item in self.settings:
            widget = self.widgets[item.key]
            if item.kind == "flag":
                result[item.key] = widget.isChecked()
            elif item.kind == "length":
                value = round(widget.box.value(), 1)
                result[item.key] = int(value) if float(value).is_integer() else value
            elif item.kind == "choice":
                result[item.key] = widget.currentData()
            else:
                result[item.key] = widget.currentText().strip()
        return result

    def changes(self) -> list[tuple[str, Any]]:
        """The settings that differ from what the part has now."""
        current = {item.key: item.current for item in self.settings}
        result = []
        for key, value in self.values().items():
            now = current.get(key)
            same = value == now or (isinstance(value, (int, float)) and isinstance(now, (int, float))
                                    and not isinstance(value, bool) and abs(value - now) < 0.05)
            if not same:
                result.append((key, value))
        return result

    def _apply(self) -> None:
        if self.role:
            self.apply_requested.emit(self.role, self.changes())

    def set_enabled(self, enabled: bool) -> None:
        self.apply_button.setEnabled(enabled and bool(self.settings))
        self.part_choice.setEnabled(enabled)
