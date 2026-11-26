"""The machining of a part in "This part" (October 2026): its grooves, rabbets and holes, adding one, and templates.

November 2026: and its edge profiles (chamfer, roundover, cove), all of it drawn. Every operation of the part is a
line with the small picture of its cross-section, its words, ✎ (change it) and ✕ (take it off). The kind is chosen on
picture buttons; the settings show the cross-section live (``section_picture``), and every change of them is shown
on the part in the 3D view (``preview``: the operation's text, "" for none). A click on a groove, a profile or a hole
of the part's own in the 3D model opens it here to change (``edit``).

November 2026: ⧉ on a line copies that operation (``copied``, its text; "⧉ Copy all" every one of them) to put it
on other parts (the page's paste line); a click on the plain board sets the form to the face and the edge clicked,
and for a hole or a groove to the place clicked (``aim``).

The box never changes the model itself: it hands the new operations text to the page (``changed``), which runs it as
one part exception (one Undo step); a groove that would meet a connector hole comes back refused with the reason.
"""
from typing import Any

from mobilya.domain.operations import (
    EDGES, FACES, PROFILE_KINDS, Operation, describe, operations_text, parse_operations,
)
from mobilya.i18n import tr
from .fields import NoWheelCombo, NumberBox, NumberField
from .qt import (
    QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSize, QSizePolicy, Qt,
    QToolButton, QVBoxLayout, QWidget, Signal,
)
from .section_picture import SectionPicture, kind_icon

KINDS = ("groove", "rabbet", "hole", "chamfer", "roundover", "cove")
# Field -> (label, low, high, step, decimals, suffix, kinds that use it)
FIELDS = {
    "at": ("From the edge", 0, 3000, 1, 1, " mm", ("groove", "hole")),
    "width": ("Width", 0.5, 1000, 1, 1, " mm", ("groove", "rabbet", *PROFILE_KINDS)),
    "depth": ("Depth", 0.5, 1000, 1, 1, " mm", ("groove", "rabbet", "hole")),
    "diameter": ("Diameter", 1, 60, 1, 1, " mm", ("hole",)),
    "start": ("Start along the edge", 0, 5000, 1, 1, " mm", ("groove", "rabbet", "hole")),
    "length": ("Length (0 = to the end)", 0, 5000, 1, 1, " mm", ("groove", "rabbet")),
    "count": ("Holes in a row", 1, 100, 1, 0, "", ("hole",)),
    "pitch": ("Hole spacing", 1, 1000, 1, 1, " mm", ("hole",)),
}
# The size of a profile has its own name.
SIZE_LABELS = {"chamfer": "Chamfer size", "roundover": "Radius", "cove": "Radius"}
DEFAULTS = {"at": 10.0, "width": 8.0, "depth": 10.0, "diameter": 5.0, "start": 0.0, "length": 0.0, "count": 1,
            "pitch": 32.0}
PROFILE_DEFAULTS = {"chamfer": 3.0, "roundover": 6.0, "cove": 8.0}


def KIND_LABELS() -> dict[str, str]:  # noqa: N802 - a table translated when shown
    return {"groove": tr("Groove"), "rabbet": tr("Rabbet"), "hole": tr("Hole"), "chamfer": tr("Chamfer"),
            "roundover": tr("Roundover"), "cove": tr("Cove")}


def KIND_TIPS() -> dict[str, str]:  # noqa: N802 - a table translated when shown
    return {"groove": tr("A groove along an edge, on a large face (a back, a drawer bottom, a glass pane)"),
            "rabbet": tr("A step along an edge, on a large face"),
            "hole": tr("A hole or a row of holes, in a face or into an edge"),
            "chamfer": tr("The corner of an edge cut off at 45°"),
            "roundover": tr("The corner of an edge rounded (a radius)"),
            "cove": tr("A hollow quarter circle along the corner of an edge")}


class KindChooser(QWidget):
    """The kinds as picture buttons (two rows of three); used like a combo box (``currentData``, ``findData``,
    ``setCurrentIndex``, ``currentIndexChanged``)."""
    currentIndexChanged = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: list[QToolButton] = []
        for index, key in enumerate(KINDS):
            button = QToolButton()
            button.setCheckable(True)
            button.setText(KIND_LABELS()[key])
            button.setIcon(kind_icon(key))
            button.setIconSize(QSize(56, 34))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setToolTip(KIND_TIPS()[key])
            button.setAccessibleName(KIND_LABELS()[key])
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setStyleSheet("QToolButton { padding: 2px; } QToolButton:checked { background: #fde3cf; "
                                 "color: #263445; border: 1px solid #d35400; border-radius: 4px; }")
            self.group.addButton(button, index)
            self.buttons.append(button)
            grid.addWidget(button, index // 3, index % 3)
        self.buttons[0].setChecked(True)
        for index, button in enumerate(self.buttons):
            button.clicked.connect(lambda _=False, k=index: self.currentIndexChanged.emit(k))

    def currentData(self) -> str:  # noqa: N802 - like QComboBox
        return KINDS[max(0, self.group.checkedId())]

    def currentIndex(self) -> int:  # noqa: N802
        return max(0, self.group.checkedId())

    def findData(self, key: str) -> int:  # noqa: N802
        return KINDS.index(key) if key in KINDS else -1

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        if 0 <= index < len(KINDS) and index != self.currentIndex():
            self.buttons[index].setChecked(True)
            self.currentIndexChanged.emit(index)


class OperationsBox(QWidget):
    """``changed(text)``: the part's operations after an add, a change or a removal ("" = none; "!reason" when the
    form's values make no operation); ``preview(text)``: the operation being set, to show on the part ("" = none);
    ``save_template(name, text)``; ``delete_template(name)``; ``copied(text)``: operations to put on other parts."""
    changed = Signal(str)
    preview = Signal(str)
    copied = Signal(str)
    save_template = Signal(str, str)
    delete_template = Signal(str)

    def __init__(self, text: str, names: dict[str, str], templates: dict[str, str] | None = None,
                 various: bool = False, thickness: float = 18.0) -> None:
        super().__init__()
        self.text = text or ""
        self.names = {code: names.get(code, code) for code in FACES + EDGES}
        self.templates = dict(templates or {})
        self.thickness = float(thickness or 18.0)
        self.operations = list(parse_operations(self.text)) if self.text and not various else []
        self.editing: int | None = None             # the operation the form changes (None: a new one)
        self.spot: Any = None                       # the place clicked on the board (``aim``)
        self.various = various
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.remove_buttons: list[QPushButton] = []
        self.edit_buttons: list[QPushButton] = []
        self.copy_buttons: list[QPushButton] = []
        self.rows: list[QFrame] = []
        if various:
            hint = QLabel(tr("The selected parts have different operations: select one part to change them."))
            hint.setObjectName("hint")
            hint.setWordWrap(True)
            layout.addWidget(hint)
        for index, operation in enumerate(self.operations):
            layout.addWidget(self._line(index, operation))
        self.copy_all = QPushButton("⧉  " + tr("Copy all"))
        self.copy_all.setObjectName("link")
        self.copy_all.setToolTip(tr("Copy every operation of this part, to paste them on other parts"))
        self.copy_all.clicked.connect(lambda: self.copied.emit(self.text))
        self.copy_all.setVisible(len(self.operations) > 1)
        layout.addWidget(self.copy_all, 0, Qt.AlignmentFlag.AlignRight)
        if not self.operations and not various:
            none = QLabel(tr("No groove, rabbet, hole or edge profile of its own."))
            none.setObjectName("hint")
            layout.addWidget(none)
        layout.addWidget(self._add_form())
        templates = self._template_row()
        templates.setEnabled(not various)
        layout.addWidget(templates)

    # ------------------------------------------------------------------ the part's operations
    def _line(self, index: int, operation: Operation) -> QFrame:
        frame = QFrame()
        frame.setObjectName("opLine")
        row = QHBoxLayout(frame)
        row.setContentsMargins(2, 2, 2, 2)
        row.setSpacing(6)
        icon = QLabel()
        icon.setPixmap(kind_icon(operation.kind, _values(operation), self.thickness, operation.face,
                                 operation.kind == "hole" and operation.face in EDGES).pixmap(QSize(56, 34)))
        icon.setFixedSize(58, 36)
        row.addWidget(icon)
        label = QLabel(describe(operation, self.names))
        label.setWordWrap(True)
        row.addWidget(label, 1)
        edit = QPushButton("✎")
        edit.setToolTip(tr("Change this operation (or click it in the 3D view)"))
        edit.setFixedWidth(32)
        edit.clicked.connect(lambda _=False, k=index: self.edit(k))
        self.edit_buttons.append(edit)
        row.addWidget(edit)
        copy = QPushButton("⧉")
        copy.setToolTip(tr("Copy this operation, to paste it on other parts"))
        copy.setFixedWidth(32)
        copy.clicked.connect(lambda _=False, op=operation: self.copied.emit(op.text()))
        self.copy_buttons.append(copy)
        row.addWidget(copy)
        remove = QPushButton("✕")
        remove.setToolTip(tr("Take this operation off the part"))
        remove.setFixedWidth(32)
        remove.clicked.connect(lambda _=False, k=index: self._remove(k))
        self.remove_buttons.append(remove)
        row.addWidget(remove)
        self.rows.append(frame)
        return frame

    def edit(self, index: int) -> bool:
        """Open one operation of the part in the form: its values set, "Apply the change" and "Remove" instead of
        "Add" (a click on it in the 3D view lands here)."""
        if not 0 <= index < len(self.operations) or self.various:
            return False
        operation = self.operations[index]
        self.editing = index
        self._loading = True
        self.kind.setCurrentIndex(self.kind.findData(operation.kind))
        self._kind_changed()
        self.face.setCurrentIndex(max(0, self.face.findData(operation.face)))
        self.edge.setCurrentIndex(max(0, self.edge.findData(operation.edge)))
        for key, box in self.boxes.items():
            if operation.kind in FIELDS[key][6]:
                box.setValue(float(getattr(operation, key)))
        self._loading = False
        self._kind_changed()
        for k, frame in enumerate(self.rows):
            frame.setStyleSheet("QFrame#opLine { background: #fde3cf; border: 1px solid #d35400; border-radius: "
                                "4px; } QFrame#opLine QLabel { color: #263445; }" if k == index else "")
        self.form_title.setText(tr("Change: {operation}", operation=describe(operation, self.names)))
        self.add_button.setText("✓  " + tr("Apply the change"))
        self.cancel_button.show()
        self.delete_button.show()
        self._changed_values()
        return True

    def stop_editing(self) -> None:
        self.editing = None
        for frame in self.rows:
            frame.setStyleSheet("")
        self.form_title.setText(tr("Add an operation"))
        self.add_button.setText("＋  " + tr("Add to the part"))
        self.cancel_button.hide()
        self.delete_button.hide()
        self.preview.emit("")

    # ------------------------------------------------------------------ the form
    def _add_form(self) -> QWidget:
        host = QFrame()
        host.setObjectName("opForm")
        host.setStyleSheet("QFrame#opForm { background: #f6f8fb; border: 1px solid #e1e6ee; border-radius: 6px; } "
                           "QFrame#opForm > QLabel { color: #263445; }")
        column = QVBoxLayout(host)
        column.setContentsMargins(6, 5, 6, 6)
        column.setSpacing(5)
        self.form_title = QLabel(tr("Add an operation"))
        self.form_title.setStyleSheet("font-weight: 600;")
        self.form_title.setWordWrap(True)
        column.addWidget(self.form_title)
        self.spot_label = QLabel("")
        self.spot_label.setWordWrap(True)
        self.spot_label.setStyleSheet("color: #a04000;")
        self.spot_label.hide()
        column.addWidget(self.spot_label)
        self._loading = False
        self.kind = KindChooser()
        column.addWidget(self.kind)
        self.picture = SectionPicture()
        column.addWidget(self.picture)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        self.face = NoWheelCombo()
        self.edge = NoWheelCombo()
        for code in EDGES:
            self.edge.addItem(f"{code} · {self.names[code]}", code)
        grid.addWidget(QLabel(tr("On")), 0, 0)
        grid.addWidget(self.face, 0, 1)
        self.edge_label = QLabel(tr("From the edge"))
        grid.addWidget(self.edge_label, 1, 0)
        grid.addWidget(self.edge, 1, 1)
        self.boxes: dict[str, NumberBox] = {}
        self.fields: dict[str, NumberField] = {}
        self.labels: dict[str, QLabel] = {}
        for row, (key, (label, low, high, step, decimals, suffix, _)) in enumerate(FIELDS.items(), 2):
            box = NumberBox(low, high, step, decimals, suffix)
            box.setValue(DEFAULTS[key])
            box.setMinimumHeight(28)
            box.valueChanged.connect(self._changed_values)
            self.boxes[key] = box
            self.fields[key] = NumberField(box)
            self.labels[key] = QLabel(tr(label))
            grid.addWidget(self.labels[key], row, 0)
            grid.addWidget(self.fields[key], row, 1)
        column.addLayout(grid)
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.add_button = QPushButton("＋  " + tr("Add to the part"))
        self.add_button.setMinimumHeight(32)
        self.add_button.setObjectName("primary")
        self.add_button.clicked.connect(self._add)
        buttons.addWidget(self.add_button, 1)
        self.delete_button = QPushButton("✕  " + tr("Remove"))
        self.delete_button.setObjectName("danger")
        self.delete_button.setMinimumHeight(32)
        self.delete_button.setToolTip(tr("Take this operation off the part"))
        self.delete_button.clicked.connect(lambda: self._remove(self.editing) if self.editing is not None else None)
        self.delete_button.hide()
        buttons.addWidget(self.delete_button)
        self.cancel_button = QPushButton(tr("Cancel"))
        self.cancel_button.setObjectName("link")
        self.cancel_button.setMinimumHeight(32)
        self.cancel_button.clicked.connect(self.stop_editing)
        self.cancel_button.hide()
        buttons.addWidget(self.cancel_button)
        column.addLayout(buttons)
        self.kind.currentIndexChanged.connect(self._kind_picked)
        self.face.currentIndexChanged.connect(self._kind_changed)
        self.edge.currentIndexChanged.connect(self._changed_values)
        self._kind_changed()
        host.setEnabled(not self.various)
        return host

    def _kind_picked(self, *_: Any) -> None:
        """A new kind: a profile starts from its usual size; the place clicked stays chosen."""
        kind = self.kind.currentData()
        if kind in PROFILE_KINDS and not self._loading:
            self.boxes["width"].blockSignals(True)
            self.boxes["width"].setValue(min(PROFILE_DEFAULTS[kind], max(0.5, self.thickness - 2)))
            self.boxes["width"].blockSignals(False)
        if self.spot is not None and self.editing is None and not self._loading:
            self.aim(self.spot)
            return
        self._kind_changed()

    def aim(self, spot: Any, preview: bool = True) -> bool:
        """The form set to the place a click chose on the board (``services.part_editor.BoardSpot``): its face and
        edge; a hole there (into the edge when the edge itself was clicked), a groove centred on it. Not while an
        operation is being changed."""
        if spot is None or self.various or self.editing is not None:
            return False
        self.spot = spot
        kind = self.kind.currentData()
        self._loading = True
        into_edge = kind == "hole" and spot.on_edge
        self._kind_changed()
        self.face.setCurrentIndex(max(0, self.face.findData(spot.edge if into_edge else spot.face)))
        self._kind_changed()
        self.edge.setCurrentIndex(max(0, self.edge.findData(spot.edge)))
        if kind == "hole":
            self.boxes["start"].setValue(spot.along)
            self.boxes["at"].setValue(spot.across if into_edge else spot.at)
        elif kind == "groove" and not spot.on_edge:
            self.boxes["at"].setValue(max(0.0, round(spot.at - self.boxes["width"].value() / 2, 1)))
        self._loading = False
        self.spot_label.setText("📍 " + tr("Where you clicked: {face}, {edge}", face=self.names[spot.face],
                                           edge=self.names[spot.edge]))
        self.spot_label.show()
        self._changed_values(emit=preview)
        return True

    def _kind_changed(self, *_: Any) -> None:
        kind = self.kind.currentData()
        chosen = self.face.currentData()
        self.face.blockSignals(True)
        self.face.clear()
        for code in FACES + (EDGES if kind == "hole" else ()):
            self.face.addItem(f"{code} · {self.names[code]}", code)
        index = self.face.findData(chosen)
        self.face.setCurrentIndex(max(0, index))
        self.face.blockSignals(False)
        into_edge = kind == "hole" and self.face.currentData() in EDGES
        self.edge.setVisible(not into_edge)
        self.edge_label.setVisible(not into_edge)
        self.edge_label.setText(tr("Along the edge") if kind in PROFILE_KINDS + ("rabbet",) else tr("From the edge"))
        for key, (label, *_, kinds) in FIELDS.items():
            shown = kind in kinds and not (into_edge and key == "at")
            self.fields[key].setVisible(shown)
            self.labels[key].setVisible(shown)
            self.labels[key].setText(tr(SIZE_LABELS[kind]) if key == "width" and kind in PROFILE_KINDS
                                     else tr(label))
        self._changed_values()

    def _form_values(self) -> dict[str, float]:
        kind = self.kind.currentData()
        values = {key: float(box.value()) for key, box in self.boxes.items() if kind in FIELDS[key][6]}
        if "count" in values:
            values["count"] = int(values["count"])
        if kind == "hole" and self.face.currentData() in EDGES:
            values.pop("at", None)
        return values

    def _changed_values(self, *_: Any, emit: bool = True) -> None:
        """The picture and the 3D preview follow every change of the form."""
        if self._loading or not hasattr(self, "picture"):
            return
        kind = self.kind.currentData()
        face = self.face.currentData() or "A"
        self.picture.show_operation(kind, self._form_values(), self.thickness, face if face in FACES else "A",
                                    kind == "hole" and face in EDGES)
        if not emit:
            return
        try:
            self.preview.emit(self.operation().text())
        except ValueError:
            self.preview.emit("")

    def operation(self) -> Operation:
        """The operation the form describes (checked)."""
        kind = self.kind.currentData()
        values = self._form_values()
        face = self.face.currentData()
        text = " ".join([kind, f"face={face}", f"edge={self.edge.currentData()}"] +
                        [f"{key}={value:g}" for key, value in values.items()
                         if not (key in ("start", "length") and not value)])
        return parse_operations(text)[0]

    def _add(self) -> None:
        try:
            operation = self.operation()
        except ValueError as exc:
            self.add_button.setToolTip(str(exc))
            self.changed.emit(f"!{exc}")
            return
        if self.editing is not None:
            mine = list(self.operations)
            mine[self.editing] = operation
            self.changed.emit(operations_text(mine))
            return
        self.changed.emit(operations_text(self.operations + [operation]))

    def _remove(self, index: int) -> None:
        self.changed.emit(operations_text(self.operations[:index] + self.operations[index + 1:]))

    # ------------------------------------------------------------------ templates
    def _template_row(self) -> QWidget:
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setHorizontalSpacing(6)
        self.template_choice = NoWheelCombo()
        for name, text in self.templates.items():
            self.template_choice.addItem(name, text)
            self.template_choice.setItemData(self.template_choice.count() - 1, "; ".join(
                describe(op, self.names) for op in parse_operations(text)), 3)      # Qt.ToolTipRole
        self.apply_template = QPushButton(tr("Put on the part"))
        self.apply_template.setToolTip(tr("Add the template's operations to the part's own"))
        self.apply_template.clicked.connect(self._apply_template)
        self.remove_template = QPushButton("✕")
        self.remove_template.setFixedWidth(32)
        self.remove_template.setToolTip(tr("Remove this template (parts keep their operations)"))
        self.remove_template.clicked.connect(
            lambda: self.delete_template.emit(self.template_choice.currentText()) if self.templates else None)
        grid.addWidget(QLabel(tr("Template")), 0, 0)
        grid.addWidget(self.template_choice, 0, 1)
        grid.addWidget(self.apply_template, 0, 2)
        grid.addWidget(self.remove_template, 0, 3)
        for widget in (self.template_choice, self.apply_template, self.remove_template):
            widget.setEnabled(bool(self.templates))
        self.template_name = QLineEdit()
        self.template_name.setPlaceholderText(tr("Name of a new template"))
        self.save_button = QPushButton(tr("Keep as a template"))
        self.save_button.setToolTip(tr("Keep this part's operations under a name, to put them on other parts"))
        self.save_button.setEnabled(bool(self.operations))
        self.save_button.clicked.connect(
            lambda: self.save_template.emit(self.template_name.text().strip(), self.text))
        grid.addWidget(self.template_name, 1, 0, 1, 2)
        grid.addWidget(self.save_button, 1, 2, 1, 2)
        return host

    def _apply_template(self) -> None:
        text = self.template_choice.currentData()
        if not text:
            return
        mine = list(self.operations)
        for operation in parse_operations(text):
            if operation not in mine:
                mine.append(operation)
        self.changed.emit(operations_text(mine))


def _values(operation: Operation) -> dict[str, float]:
    return {key: getattr(operation, key) for key in ("at", "width", "depth", "diameter")}


__all__ = ["FIELDS", "KIND_LABELS", "KindChooser", "OperationsBox"]
