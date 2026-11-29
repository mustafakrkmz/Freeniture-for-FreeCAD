"""A bound part placed in a cabinet, as a part of that cabinet (October 2026).

Once added, a shelf or a partition bound to a cabinet's faces is one of its parts: a click on its board selects the
cabinet and opens this page on the cabinet's side of the panel (its name, ID, size, material and joints, Rename and
Delete), not the bound part page. Its place and joints are changed on the bound part page only when asked for
(**Edit its place and joints…**). Every change goes through the command layer (one Undo step).
"""
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.fields import ask, hint_label
from mobilya.ui.qt import QHBoxLayout, QLabel, QLineEdit, QPushButton, Qt, QVBoxLayout, QWidget

MAX_NAME = 80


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

    def model(self) -> dict[str, Any] | None:
        return next((m for m in (self.app.project or {}).get("bound", []) or [] if m.get("name") == self.name), None)

    def show_board(self, model: dict[str, Any]) -> None:
        from mobilya.services.bound import rows as bound_rows
        from mobilya.services.bound_joints import joints_text
        self.name = model["name"]
        cabinet = next((c for c in (self.app.project or {}).get("cabinets", []) if c["name"] == model.get("host")),
                       {})
        label = model.get("label", self.name)
        self.title.setText(label)
        self.where.setText(tr("Part of {cabinet}: on its cut list, labels, drawing and CNC files.",
                              cabinet=cabinet.get("label", model.get("host", ""))))
        roles = {copy.get("role") for copy in model.get("copies", ())}
        bound = [m for m in (self.app.project or {}).get("bound", []) or [] if "error" not in m]
        lines = [f"{row.part_id or row.part_name} · {row.length:g} × {row.width:g} × {row.thickness:g} mm · "
                 f"{row.material}" for row in bound_rows(bound, self.app.project_code()) if row.role in roles]
        joints = joints_text(model)
        if joints:
            lines.append(joints)
        if model.get("state") not in (None, "ok"):
            lines.append("⚠ " + (model.get("problems") or [tr("It cannot be built now.")])[0])
        self.info.setText("\n".join(lines))
        self.label_input.setText(label)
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
