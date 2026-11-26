"""A view's settings on a drawing sheet (November 2026): what a double click on a view, a section or a detail opens.

Every kind: its scale (a standard one or typed, 1:3, 3:1), where it stands on the paper and whether its title shows.
A section or a detail also: its letter and whether the screws, dowels and connectors in its holes are drawn; a section
where its plane stands (mm along the cabinet's axis) and which way it is looked at; a detail its circle's size and
whether its chains of measures show. ``ViewDialog.view()`` gives the view as set; the sheet editor checks and keeps it.
"""
from dataclasses import replace

from mobilya.i18n import tr
from mobilya.services import sheets as SH
from mobilya.ui.fields import NumberBox, NumberField
from mobilya.ui.qt import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout, QWidget,
)

KIND_TEXTS = {"front": "Front view", "side": "Side view", "top": "Top view", "left": "Left side view"}


def view_title(view: SH.View, cabinet_label: str = "") -> str:
    if view.kind == "section":
        return tr("Section {name}–{name}", name=view.label)
    if view.kind == "detail":
        return tr("Detail {name}", name=view.label)
    words = tr(KIND_TEXTS[view.kind])
    return f"{words} · {cabinet_label}" if cabinet_label else words


class ViewDialog(QDialog):
    def __init__(self, view: SH.View, cabinet_label: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.original = view
        self.problem = ""
        self.setWindowTitle(view_title(view, cabinet_label))
        layout = QVBoxLayout(self)
        heading = QLabel(view_title(view, cabinet_label))
        heading.setStyleSheet("font-weight: 600; font-size: 11pt;")
        layout.addWidget(heading)
        form = QFormLayout()
        layout.addLayout(form)
        self.scale = QComboBox()
        self.scale.setEditable(True)
        for value in SH.SCALES:
            self.scale.addItem(SH.scale_text(value), value)
        self.scale.setEditText(SH.scale_text(view.scale))
        self.scale.setToolTip(tr("A standard scale from the list, or type one: 1:3, 3:1"))
        form.addRow(tr("Scale"), self.scale)
        self.label = QLineEdit(view.label)
        self.label.setMaxLength(3)
        if view.kind in ("section", "detail"):
            form.addRow(tr("Letter"), self.label)
        self.at = NumberBox(-20000, 20000, 1, 1, " mm")
        self.at.setValue(view.at)
        self.at.setToolTip(tr("Where the section's plane stands, along the cabinet's {axis} axis (from its corner)",
                              axis=view.axis or "X"))
        self.other_side = QCheckBox(tr("Look from the other side"))
        self.other_side.setChecked(False)
        if view.kind == "section":
            form.addRow(tr("Section at ({axis})", axis=view.axis), NumberField(self.at))
            form.addRow("", self.other_side)
        self.radius = NumberBox(2, 5000, 1, 1, " mm")
        self.radius.setValue(view.radius or 50)
        self.radius.setToolTip(tr("The radius of the detail's circle, in the drawing's own mm"))
        if view.kind == "detail":
            form.addRow(tr("Circle radius"), NumberField(self.radius))
        self.x = NumberBox(-2000, 3000, 1, 1, " mm")
        self.y = NumberBox(-2000, 3000, 1, 1, " mm")
        self.x.setValue(view.x)
        self.y.setValue(view.y)
        form.addRow(tr("On the paper: from the left"), NumberField(self.x))
        form.addRow(tr("On the paper: from the top"), NumberField(self.y))
        self.title = QCheckBox(tr("Show its title"))
        self.title.setChecked(view.title)
        form.addRow("", self.title)
        self.fasteners = QCheckBox(tr("Draw the screws, dowels and connectors in the holes"))
        self.fasteners.setChecked(view.fasteners)
        self.measures = QCheckBox(tr("Show the chains of measures"))
        self.measures.setChecked(view.measures)
        self.hidden = QCheckBox(tr("Hidden lines, dashed (edges behind, holes, connectors, grooves)"))
        self.hidden.setChecked(view.hidden)
        self.hidden.setToolTip(tr("As technical drawing rules draw them: what lies behind a nearer board or inside a "
                                  "board in thin dashes"))
        self.joints = QComboBox()
        for key, text in (("connector", tr("Connectors first (Minifix, screws)")), ("dowel", tr("Dowels first")),
                          ("nearest", tr("The nearest to the section"))):
            self.joints.addItem(text, key)
        self.joints.setCurrentIndex(max(0, self.joints.findData(view.joints)))
        self.joints.setToolTip(tr("Where the section does not go through a joint, the joint of each meeting nearest "
                                  "to it is drawn in it; this says which, where a Minifix and a dowel share a place"))
        if view.kind in ("section", "detail"):
            form.addRow("", self.fasteners)
        if view.kind == "section":
            form.addRow(tr("Joints shown"), self.joints)
        if view.kind == "detail":
            form.addRow("", self.measures)
        if view.kind in SH.BASE_KINDS or view.kind == "detail":
            form.addRow("", self.hidden)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #b3261e;")
        layout.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def view(self) -> SH.View:
        """The view as the dialog sets it; a translated ValueError when the scale cannot be read."""
        view = self.original
        scale = SH.parse_scale(self.scale.currentText())
        changes = {"scale": scale, "x": round(self.x.value(), 1), "y": round(self.y.value(), 1),
                   "title": self.title.isChecked()}
        if view.kind in SH.BASE_KINDS or view.kind == "detail":
            changes["hidden"] = self.hidden.isChecked()
        if view.kind in ("section", "detail"):
            changes.update(label=self.label.text().strip().upper() or view.label,
                           fasteners=self.fasteners.isChecked())
        if view.kind == "section":
            changes.update(at=round(self.at.value(), 1), look=-view.look if self.other_side.isChecked() else view.look,
                           joints=self.joints.currentData() or "connector")
        if view.kind == "detail":
            changes.update(radius=round(self.radius.value(), 1), measures=self.measures.isChecked())
        return replace(view, **changes)

    def _accept(self) -> None:
        try:
            self.view()
        except ValueError as exc:
            self.note.setText("⚠ " + str(exc))
            return
        self.accept()


__all__ = ["ViewDialog", "view_title"]
