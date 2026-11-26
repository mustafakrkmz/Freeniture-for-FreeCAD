"""Reference volumes (dummy blocks) on the bound part page: a "Reference volume ▾" menu beside "Template ▾".

A reference volume is a box of faces (``cad.face_box``): the volume a design is derived from. The menu makes one
(size, place, turn, name, outer or inner, shown or hidden), takes a box drawn in FreeCAD as one, edits it, shows or
hides it, starts a bound part on it (the click flow: click one of its faces), selects every bound part that follows
it in 3D and lists every face each one is bound to. Every model change goes through the command layer
(``face_box_create`` / ``_update`` / ``_adopt``: one Undo step each; the bound parts follow in the same step).
"""
from typing import Any

from mobilya.domain.bound import templates as model
from mobilya.i18n import tr
from mobilya.services import bound as bound_service
from mobilya.ui.fields import NumberBox, Segmented, hint_label
from mobilya.ui.qt import (
    QAbstractItemView, QCheckBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLineEdit, QMenu,
    QObject, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

MODE_TEXTS = (("outer", "Outer boundary: the furniture fills it"), ("inner", "Inner space: kept free, boards round it"))
PLACE_KEYS = (("x", "X"), ("y", "Y"), ("z", "Z"))
ACTIONS = (("create", "Create reference volume…", "A box to derive the furniture from: its size, place and use"),
           ("adopt", "Use the selected object as reference volume",
            "A box drawn in FreeCAD (Part ▸ Cube) selected in the 3D view or the tree"),
           ("add", "Add a bound part to it", "Click one of its faces in the 3D view: the click flow starts"),
           ("toggle", "Show / hide reference volume", "Hidden it stays a reference; choose it in the tree"),
           ("edit", "Edit reference volume…", "Size, place, turn, name and use; the bound parts follow"),
           ("select", "Show its bound parts", "Select every bound part that follows it in the 3D view"),
           ("inspect", "Inspect reference relations…", "Every face each bound part is bound to"))


def boxes(app: Any) -> list[dict[str, Any]]:
    return list((app.project or {}).get("face_boxes", []) or [])


class VolumeDialog(QDialog):
    """A new reference volume, or one to change: name, outer or inner, size, place and turn, shown or hidden."""

    def __init__(self, app: Any, box: dict[str, Any] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app, self.box = app, box
        self.setWindowTitle(tr("Reference volume"))
        layout = QVBoxLayout(self)
        layout.addWidget(hint_label(tr(
            "A reference volume is the volume the furniture is derived from; it is never cut or listed. Bind bound "
            "parts to its faces (left, right, top, bottom, back, front): when it changes, they follow.")))
        form = QFormLayout()
        self.label = QLineEdit((box or {}).get("label", ""))
        self.label.setMaxLength(80)
        form.addRow(tr("Name"), self.label)
        self.mode = Segmented(vertical=True)
        for key, text in MODE_TEXTS:
            self.mode.addItem(tr(text), key)
        self.mode.setCurrentIndex(max(self.mode.findData((box or {}).get("mode", "outer")), 0))
        form.addRow(tr("Use"), self.mode)
        self.size: dict[str, NumberBox] = {}
        values = dict(zip(model.SIZE_KEYS, (box or {}).get("size", (800.0, 720.0, 560.0))))
        for key in model.SIZE_KEYS:
            field = NumberBox(model.BOX_RANGE[0], model.BOX_RANGE[1], 10, 1, " mm")
            field.use_length_unit()
            field.setValue(float(values[key]))
            self.size[key] = field
            form.addRow(tr(model.SIZE_LABELS[key]), field)
        place = (box or {}).get("placement") or {}
        self.place: dict[str, NumberBox] = {}
        for key, text in PLACE_KEYS:
            field = NumberBox(-100000, 100000, 10, 1, " mm")
            field.use_length_unit()
            field.setValue(float(place.get(key, 0.0)))
            self.place[key] = field
            form.addRow(tr("Position {axis}", axis=text), field)
        self.rotation = NumberBox(-360, 360, 90, 1, " °")
        self.rotation.setValue(float(place.get("rotation", 0.0)))
        form.addRow(tr("Turn about the vertical"), self.rotation)
        self.visible = QCheckBox(tr("Shown in the 3D view"))
        self.visible.setChecked(bool((box or {}).get("visible", True)))
        form.addRow("", self.visible)
        layout.addLayout(form)
        row = QHBoxLayout()
        row.addStretch(1)
        self.apply_button = QPushButton(tr("＋ Create") if box is None else tr("Apply"))
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(self.apply)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        row.addWidget(self.apply_button)
        row.addWidget(close)
        layout.addLayout(row)

    def values(self) -> dict[str, Any]:
        placement = {key: field.value() for key, field in self.place.items()}
        placement["rotation"] = self.rotation.value() % 360
        return {"size": {key: field.value() for key, field in self.size.items()}, "placement": placement,
                "label": self.label.text().strip() or None, "mode": self.mode.currentData(),
                "visible": self.visible.isChecked()}

    def apply(self) -> bool:
        values = self.values()
        if self.box is None:
            visible = values.pop("visible")
            ok = self.app._dispatch("face_box_create", {**self.app._context(), "args": values})
            if ok and not visible:
                created = boxes(self.app)[-1:] or [{}]
                if created[0].get("name"):
                    self.app._dispatch("face_box_update", {**self.app._context(),
                                                           "args": {"name": created[0]["name"], "visible": False}})
        else:
            ok = self.app._dispatch("face_box_update", {**self.app._context(),
                                                        "args": {"name": self.box["name"], **values}})
        if ok:
            self.accept()
        return ok


class RelationsDialog(QDialog):
    """Every bound part that follows a reference volume and every face it is bound to (found now or not)."""

    def __init__(self, app: Any, box: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app, self.box = app, box
        self.setWindowTitle(tr("Reference relations · {volume}", volume=box.get("label", box["name"])))
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        self.rows = bound_service.relations(app.project, box["name"])
        parts = bound_service.dependents(app.project, box["name"])
        layout.addWidget(hint_label(
            tr("{count} bound parts follow this reference volume (bound to its faces, or to a part that is).",
               count=len(parts)) if parts else tr("No bound part follows this reference volume yet.")))
        headers = [tr("Bound part"), tr("Face"), tr("Bound to"), tr("Found")]
        self.table = QTableWidget(len(self.rows), len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for index, row in enumerate(self.rows):
            found = tr("yes") if row["found"] else tr("no — it keeps its last place")
            for column, text in enumerate((row["label"], row["slot_text"], row["face_text"], found)):
                self.table.setItem(index, column, QTableWidgetItem(text))
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.select_button = QPushButton(tr("Select them in 3D"))
        self.select_button.clicked.connect(lambda: ReferenceVolumes.select_parts(app, box))
        self.select_button.setEnabled(bool(parts))
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        buttons.addWidget(self.select_button)
        buttons.addWidget(close)
        layout.addLayout(buttons)


class ReferenceVolumes(QObject):
    """The "Reference volume" menu of the bound part page: inside "Template ▾" (in place of its "＋ Box of faces"), so
    the page keeps its width; its own button only when that menu is not there."""

    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.dialog: QDialog | None = None
        bound = app.bound
        own = getattr(app, "own_templates", None)
        self.menu_button = None
        if own is not None and hasattr(own, "menu"):
            self.menu = own.menu.addMenu(tr("Reference volume"))
            self.menu.setToolTip(tr("Create, use, edit, show or hide a reference volume (dummy block) and see what "
                                    "follows it"))
            own.menu.insertMenu(own.box_action, self.menu)
            own.box_action.setVisible(False)            # "Create reference volume…" makes it, with its use and place
            self.menu.aboutToShow.connect(self.controls)
        else:
            self.menu_button = QPushButton(tr("Reference volume ▾"))
            self.menu_button.clicked.connect(self._open_menu)
            self.menu = QMenu(self.menu_button)
        self.actions = {}
        for key, text, tip in ACTIONS:
            action = self.menu.addAction(tr(text))
            action.setToolTip(tr(tip))
            action.triggered.connect(lambda _=False, k=key: self.run(k))
            self.actions[key] = action
        if self.menu_button is None:
            return
        outer = bound.page.layout()
        for index in range(outer.count()):
            row = outer.itemAt(index).layout()
            if row is not None and row.indexOf(bound.new_button) >= 0:
                row.insertWidget(row.indexOf(bound.rebuild_button), self.menu_button)
                break
        else:
            outer.insertWidget(max(outer.indexOf(bound.state_label), 0), self.menu_button)

    def _open_menu(self) -> None:
        self.controls()
        button = self.menu_button
        (self.menu.exec if hasattr(self.menu, "exec") else self.menu.exec_)(
            button.mapToGlobal(button.rect().bottomLeft()))

    def controls(self) -> None:
        ready = self.app.cad is not None and not self.app._busy and self.app.document is not None
        have = bool(boxes(self.app))
        if self.menu_button is not None:
            self.menu_button.setEnabled(not self.app._busy)
        for key, action in self.actions.items():
            action.setEnabled(ready and (key in ("create", "adopt") or have))

    # ------------------------------------------------------------------ which volume
    def chosen(self) -> dict[str, Any] | None:
        """The volume the bound part being edited stands in, the only one, or the one the user picks."""
        found = boxes(self.app)
        if not found:
            self.app._message(tr("There is no reference volume in the project yet: create one first."), False)
            return None
        bound = self.app.bound
        current = bound._selected_model() if hasattr(bound, "_selected_model") else None
        if current:
            used = bound_service.spec_of(current).objects()
            hosted = [b for b in found if b["name"] in used]
            if hosted:
                return hosted[0]
        if len(found) == 1:
            return found[0]
        labels = [f"{b.get('label', b['name'])} ({b['name']})" for b in found]
        text, ok = QInputDialog.getItem(self.app._dialog_parent(), tr("Reference volume"), tr("Which one?"), labels,
                                        0, False)
        return found[labels.index(text)] if ok and text in labels else None

    def _show(self, dialog: QDialog) -> int:
        self.dialog = dialog
        try:
            return (dialog.exec if hasattr(dialog, "exec") else dialog.exec_)()
        finally:
            self.dialog = None

    # ------------------------------------------------------------------ the actions
    def run(self, key: str) -> bool:
        app = self.app
        if key == "create":
            return bool(self._show(VolumeDialog(app, None, app._dialog_parent())))
        if key == "adopt":
            return self.adopt()
        box = self.chosen()
        if box is None:
            return False
        if key == "edit":
            return bool(self._show(VolumeDialog(app, box, app._dialog_parent())))
        if key == "toggle":
            return app._dispatch("face_box_update", {**app._context(), "args": {
                "name": box["name"], "visible": not box.get("visible", True)}})
        if key == "select":
            return self.select_parts(app, box)
        if key == "inspect":
            self._show(RelationsDialog(app, box, app._dialog_parent()))
            return True
        if key == "add":
            app.bound.new_button.click()
            app._message(tr("Click a face of {volume} in the 3D view (through it, to the face you want): the board for "
                            "it is shown before it is made.", volume=box.get("label", box["name"])), True)
            return True
        return False

    def adopt(self, name: str | None = None, mode: str = "outer") -> bool:
        """The object selected in FreeCAD (or ``name``) made a reference volume."""
        app = self.app
        if name is None:
            hook = app.view_hooks.get("selection")
            names = list(hook(app.document)) if hook is not None and app.document else []
            if len(names) != 1:
                app._message(tr("Select one box (Part ▸ Cube) in the 3D view or the tree first."), False)
                return False
            name = names[0]
        return app._dispatch("face_box_adopt", {**app._context(), "args": {"object": name, "mode": mode}})

    @staticmethod
    def select_parts(app: Any, box: dict[str, Any]) -> bool:
        """Every board of every bound part that follows the volume, selected in the 3D view."""
        models = bound_service.dependents(app.project, box["name"])
        names = tuple(copy.get("name", "") for m in models for copy in m.get("copies", ()) if copy.get("name"))
        hook = app.view_hooks.get("bound_select")
        if hook is not None and app.document:
            hook(app.document, names)
        app._message(tr("{count} bound parts follow {volume}.", count=len(models), volume=box.get("label", box["name"]))
                     if models else tr("No bound part follows this reference volume yet."), bool(models))
        return bool(models)


__all__ = ["ACTIONS", "MODE_TEXTS", "ReferenceVolumes", "RelationsDialog", "VolumeDialog", "boxes"]
