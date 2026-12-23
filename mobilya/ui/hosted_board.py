"""A bound part placed in a cabinet, as a part of that cabinet (October 2026).

Once added, a shelf or a partition bound to a cabinet's faces is one of its parts: a click on its board selects the
cabinet and opens this page on the cabinet's side of the panel (its name, ID, size, material and joints, Rename and
Delete), not the bound part page. Its place and joints are changed on the bound part page only when asked for
(**Edit its place and joints…**). Every change goes through the command layer (one Undo step).

November 2026 (bound part revision, stage 2): the boards are moved right here, as a cabinet's own shelf on "This
part": each board's distance from its placing face ("From below 216 mm") with ▼▲ (32 mm) or a typed value, "Equal
gaps" and the number of boards (``services.bound_place``); no trip to the bound part page for that.
"""
from typing import Any

from mobilya.domain.material_names import shown as material_label
from mobilya.i18n import tr
from mobilya.services import bound_place
from mobilya.ui.fields import NumberBox, ask, hint_label
from mobilya.ui.qt import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, Qt, QVBoxLayout, QWidget

MAX_NAME = 80
# Where the boards are counted from (``bound_place.WORDS``), English source strings.
FROM_WORDS = {"below": "place|From below", "above": "place|From above", "left": "place|From the left",
              "right": "place|From the right", "front": "place|From the front", "back": "place|From the back"}
STEP_TIPS = ("Move it {step} mm towards its placing face", "Move it {step} mm away from its placing face")


class HostedBoardPage(QWidget):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.name = ""                       # the bound part shown (its FreeCAD name)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.back_button = QPushButton(tr("← Back to the cabinet"))
        self.back_button.setObjectName("link")
        self.back_button.clicked.connect(app.close_part_page)
        layout.addWidget(self.back_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.title = QLabel("")
        self.title.setStyleSheet("font-weight: 650; font-size: 11pt;")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.where = hint_label("")
        layout.addWidget(self.where)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.info)
        self._build_place(layout)
        row = QHBoxLayout()
        self.label_input = QLineEdit()
        self.label_input.setMaxLength(MAX_NAME)
        self.label_input.setPlaceholderText(tr("Name of the part"))
        self.label_input.returnPressed.connect(self.rename)
        row.addWidget(self.label_input, 1)
        self.rename_button = QPushButton(tr("Rename"))
        self.rename_button.clicked.connect(self.rename)
        row.addWidget(self.rename_button)
        layout.addLayout(row)
        self.edit_button = QPushButton(tr("Edit its place and joints…"))
        self.edit_button.setMinimumHeight(36)
        self.edit_button.setToolTip(tr("Opens the bound part page for this board: the faces it is bound to, the gaps, "
                                       "how it lies, its copies and joints."))
        self.edit_button.clicked.connect(self.edit)
        layout.addWidget(self.edit_button)
        self.delete_button = QPushButton(tr("Delete this part"))
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(self.delete)
        layout.addWidget(self.delete_button)
        layout.addStretch(1)

    # ------------------------------------------------------------------ November 2026: the place of the boards
    def _build_place(self, layout: Any) -> None:
        self.place = None                    # the boards' place shown (bound_place.Place)
        self.place_box = QWidget()
        box = QVBoxLayout(self.place_box)
        box.setContentsMargins(0, 4, 0, 4)
        box.setSpacing(4)
        head = QLabel(tr("Place"))
        head.setStyleSheet("font-weight: 650;")
        box.addWidget(head)
        self.equal = QCheckBox(tr("Equal gaps"))
        self.equal.setToolTip(tr("The boards share the space with equal gaps; they follow it when the cabinet changes. "
                                 "Moving one board turns it off."))
        self.equal.toggled.connect(self.set_equal)
        box.addWidget(self.equal)
        count_row = QHBoxLayout()
        self.count_label = QLabel(tr("Copies"))
        count_row.addWidget(self.count_label)
        self.less_button = QPushButton("−")
        self.more_button = QPushButton("＋")
        self.count_value = QLabel("")
        self.count_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_value.setMinimumWidth(30)
        for button, text in ((self.less_button, tr("One board less")), (self.more_button, tr("One board more"))):
            button.setFixedSize(40, 34)
            button.setToolTip(text)
            button.setAccessibleName(text)
        self.less_button.clicked.connect(lambda: self.set_count(self.place.count - 1 if self.place else 1))
        self.more_button.clicked.connect(lambda: self.set_count(self.place.count + 1 if self.place else 1))
        count_row.addWidget(self.less_button)
        count_row.addWidget(self.count_value)
        count_row.addWidget(self.more_button)
        count_row.addStretch(1)
        box.addLayout(count_row)
        self.rows_host = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_host)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(3)
        box.addWidget(self.rows_host)
        self.rows: list[tuple[NumberBox, QPushButton, QPushButton]] = []
        self.place_note = hint_label("")
        box.addWidget(self.place_note)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        self.place_box.hide()
        layout.addWidget(self.place_box)

    def _show_place(self, model: dict[str, Any]) -> None:
        place = bound_place.place_of(self.app.project, model)
        self.place = place
        self.place_box.setVisible(place is not None)
        if place is None:
            return
        ready = self.app.cad is not None and not self.app._busy
        self.equal.blockSignals(True)
        self.equal.setChecked(place.equal)
        self.equal.blockSignals(False)
        for widget in (self.count_label, self.less_button, self.count_value, self.more_button):
            widget.setVisible(place.equal)
        self.count_value.setText(str(place.count))
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.rows = []
        word = tr(FROM_WORDS.get(place.word, FROM_WORDS["below"]))
        label = model.get("label", self.name)
        step = f"{bound_place.STEP:g}"
        for index, clearance in enumerate(place.clearances):
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            name = QLabel(f"{label} {index + 1}" if place.count > 1 else label)
            name.setMinimumWidth(60)
            line.addWidget(name)
            line.addWidget(QLabel(word))
            limit = place.limits[index] if index < len(place.limits) else None
            value = NumberBox(0.0, max(limit if limit is not None else 99999.0, clearance), 1, 1, " mm")
            value.use_length_unit()
            value.setValue(clearance)
            value.setAccessibleName(f"{name.text()}: {word}")
            value.editingFinished.connect(lambda i=index, field=value: self._typed(i, field))
            line.addWidget(value, 1)
            down, up = QPushButton("▼"), QPushButton("▲")
            for button, delta, text in ((down, -bound_place.STEP, STEP_TIPS[0]), (up, bound_place.STEP, STEP_TIPS[1])):
                button.setFixedSize(36, 34)
                tip = tr(text, step=step)
                button.setToolTip(tip)
                button.setAccessibleName(f"{name.text()}: {tip}")
                button.clicked.connect(lambda _=False, i=index, d=delta: self.move(i, d))
                line.addWidget(button)
            self.rows_layout.addWidget(row)
            row.show()                      # at once (a layout shows a new child only on the next event loop turn)
            self.rows.append((value, down, up))
        self.set_enabled(ready)
        if place.equal:
            self.place_note.setText(tr("Equal gaps of {gap} mm. ▼▲ move a board {step} mm, or type its distance and "
                                       "press Enter.", gap=f"{place.gap:g}", step=step))
        else:
            self.place_note.setText(tr("▼▲ move a board {step} mm, or type its distance and press Enter.", step=step))

    def set_enabled(self, ready: bool) -> None:
        """The buttons usable (Freeniture idle) or not (a change running); the place's ends kept in mind."""
        for button in (self.rename_button, self.edit_button, self.delete_button):
            button.setEnabled(ready)
        place = self.place
        if place is None:
            return
        self.equal.setEnabled(ready)
        self.less_button.setEnabled(ready and place.count > 1)
        self.more_button.setEnabled(ready)
        for index, (value, down, up) in enumerate(self.rows):
            clearance = place.clearances[index]
            limit = place.limits[index] if index < len(place.limits) else None
            value.setEnabled(ready)
            down.setEnabled(ready and clearance > 0.01)
            up.setEnabled(ready and (limit is None or clearance < limit - 0.01))

    def _say(self, text: str, ok: bool = True) -> None:
        self.status.setText(text if ok or not text else "⚠ " + text)
        self.status.setObjectName("hint" if ok else "error")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _apply(self, build: Any) -> bool:
        """A new layout built from the project (``bound_place``) sent as one change (one Undo step)."""
        model = self.model()
        if model is None or self.app._busy or self.app.cad is None:
            return False
        try:
            spec = build(self.app.project, model)
        except ValueError as exc:
            self._say(str(exc), False)
            self._show_place(model)
            return False
        self._say("")
        ok = bool(self.app._dispatch("bound_update", {**self.app._context(), "bound": self.name,
                                                      "spec": spec.to_json()}))
        current = self.model()
        if not ok and current is not None:
            self._show_place(current)
        return ok

    def move(self, index: int, delta: float) -> bool:
        return self._apply(lambda project, model: bound_place.moved(project, model, index, delta))

    def set_at(self, index: int, value: float) -> bool:
        return self._apply(lambda project, model: bound_place.at(project, model, index, value))

    def _typed(self, index: int, field: NumberBox) -> None:
        if self.place is None or index >= self.place.count or abs(field.value() - self.place.clearances[index]) < 0.05:
            return
        self.set_at(index, field.value())

    def set_equal(self, on: bool) -> bool:
        """Equal gaps on: the boards shared out again; off: they stay where they are, each at its own distance."""
        if self.place is None:
            return False
        first = self.place.clearances[0]
        if on:
            return self._apply(lambda project, model: bound_place.spread(project, model))
        return self._apply(lambda project, model: bound_place.at(project, model, 0, first))

    def set_count(self, count: int) -> bool:
        return self._apply(lambda project, model: bound_place.spread(project, model, count))

    def model(self) -> dict[str, Any] | None:
        return next((m for m in (self.app.project or {}).get("bound", []) or [] if m.get("name") == self.name), None)

    def show_board(self, model: dict[str, Any]) -> None:
        from mobilya.services.bound import rows as bound_rows
        from mobilya.services.bound_joints import joints_text
        self.name = model["name"]
        host = self.app.hosts(self.name) or model.get("host", "")
        cabinet = next((c for c in (self.app.project or {}).get("cabinets", []) if c["name"] == host), {})
        label = model.get("label", self.name)
        self.title.setText(label)
        self.where.setText(tr("Part of {cabinet}: on its cut list, labels, drawing and CNC files.",
                              cabinet=cabinet.get("label", host)))
        roles = {copy.get("role") for copy in model.get("copies", ())}
        bound = [m for m in (self.app.project or {}).get("bound", []) or [] if "error" not in m]
        lines = [f"{row.part_id or row.part_name} · {row.length:g} × {row.width:g} × {row.thickness:g} mm · "
                 f"{material_label(row.material)}" for row in bound_rows(bound, self.app.project_code()) if row.role in roles]
        joints = joints_text(model)
        if joints:
            lines.append(joints)
        if model.get("state") not in (None, "ok"):
            lines.append("⚠ " + (model.get("problems") or [tr("It cannot be built now.")])[0])
        self.info.setText("\n".join(lines))
        self.label_input.setText(label)
        self._show_place(model)
        ready = self.app.cad is not None and not self.app._busy
        for button in (self.rename_button, self.edit_button, self.delete_button):
            button.setEnabled(ready)

    def refresh(self) -> None:
        """After a change of the project: shown again, or closed when the part is gone."""
        if self.app.cabinet_stack.currentWidget() is not self:
            return
        model = self.model()
        if model is None:
            self.app.close_part_page()
        else:
            self.show_board(model)

    def rename(self) -> None:
        model = self.model()
        text = self.label_input.text().strip()
        if model is None or not text or text == model.get("label"):
            return
        self.app._dispatch("bound_update", {**self.app._context(), "bound": self.name, "spec": model["spec"],
                                            "label": text})

    def edit(self) -> None:
        """The bound part page for this board, as a click on it there opens it (every copy selected in 3D)."""
        name = self.name
        self.app.close_part_page()              # back on the cabinet later: its form, not this page
        choice = self.app.types.type_choice
        choice.setCurrentIndex(choice.findData("bound"))
        self.app.bound.clicks._open_part(name, [])

    def delete(self) -> None:
        model = self.model()
        if model is None:
            return
        if not ask(self.app._dialog_parent(), tr("Delete bound part"),
                   tr("Delete '{name}'? Bound parts standing on it keep their size. Edit ▸ Undo brings it back.",
                      name=model.get("label", self.name)), danger=True):
            return
        self.app._dispatch("bound_delete", {**self.app._context(), "bound": self.name})


__all__ = ["HostedBoardPage"]
