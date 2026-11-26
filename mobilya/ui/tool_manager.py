"""The Cutter Manager (November 2026): the workshop's cutter library, the machine profile's tool table with pictures.

One list of every cutter, grouped (end mills, V cutters, ball noses, edge cutters, profile cutters, drills) with a
small picture; beside it the chosen cutter's values (only those of its kind) and its preview (``cutter_preview``: the
tool from the side and the cut it makes). New cutters come from a kind, from a DXF drawing (``services.cutter_dxf``:
the drawing is read, recognised and shown before it is taken), from the usual set (``cutters.standard_cutters``) or as
a copy; a cutter can be saved as a DXF to share it. Nothing is stored until Save: the result is ``profile`` (checked),
which the caller keeps (Freeniture's machine profile). Qt only.
"""
from dataclasses import replace
from pathlib import Path
from typing import Any

from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import cutters as C
from mobilya.services.machining import TOOL_KINDS, Tool
from mobilya.ui.cutter_preview import CutterPreview, cutter_icon
from mobilya.ui.fields import NoWheelCombo, NumberBox, hint_label, set_row_visible
from mobilya.ui.qt import (
    QCheckBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
    QPushButton, QSize, Qt, QVBoxLayout, QWidget,
)

ROLE = Qt.ItemDataRole.UserRole
GROUP_ORDER = ("endmill", "vbit", "ballnose", "chamfer", "roundover", "cove", "profile", "drill")
# the fields each kind shows (besides name, number, diameter, speeds and feeds)
FIELDS = {
    "endmill": ("radius", "length", "shank", "stepover"),
    "ballnose": ("length", "shank", "stepover"),
    "vbit": ("angle", "tip", "length", "shank"),
    "chamfer": ("angle", "tip", "shank"),
    "roundover": ("radius", "tip", "shank"),
    "cove": ("radius", "tip", "shank"),
    "profile": ("tip", "length", "shank", "stepover"),
    "drill": ("length", "shank"),
}


def new_tool(kind: str, number: int) -> Tool:
    """A cutter of a kind with starting values."""
    base = {"endmill": Tool(number, "endmill", 6.0, 18000, 3000.0, 600.0, 6.0),
            "drill": Tool(number, "drill", 5.0, 6000, 0.0, 1000.0, 0.0),
            "vbit": Tool(number, "vbit", 32.0, 18000, 4000.0, 1000.0, 6.0, 90.0),
            "ballnose": Tool(number, "ballnose", 12.0, 18000, 3000.0, 800.0, 4.0),
            "chamfer": Tool(number, "chamfer", 32.0, 18000, 5000.0, 1000.0, 6.0, 90.0),
            "roundover": Tool(number, "roundover", 24.7, 18000, 5000.0, 1000.0, 6.0, radius=6.0, tip=12.7),
            "cove": Tool(number, "cove", 28.7, 18000, 5000.0, 1000.0, 8.0, radius=8.0, tip=12.7),
            "profile": Tool(number, "profile", 20.0, 16000, 3000.0, 800.0, 4.0, name=tr("Profile cutter"),
                            profile=((3.0, 0.0), (6.0, 3.0), (10.0, 8.0)))}
    return base[kind]


class DxfImportDialog(QDialog):
    """A DXF drawing read as a cutter: its picture, what it was recognised as, its name; turn it over or take the
    other side as the axis before taking it."""

    def __init__(self, path: Path, number: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Cutter from DXF"))
        self.resize(560, 470)
        self.path, self.number = Path(path), number
        self.tool: Tool | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(hint_label(tr("The cutter drawn from the side, in mm: the whole outline or one half beside "
                                       "its axis. Check the picture: the tip must be down.")))
        form = QFormLayout()
        self.name = QLineEdit(self.path.stem)
        self.name.textChanged.connect(self._read)
        form.addRow(tr("Name"), self.name)
        self.upside_down = QCheckBox(tr("The drawing stands on its shank (turn it over)"))
        self.upside_down.toggled.connect(self._read)
        form.addRow("", self.upside_down)
        self.other_side = QCheckBox(tr("The axis is on the other side"))
        self.other_side.toggled.connect(self._read)
        form.addRow("", self.other_side)
        layout.addLayout(form)
        self.preview = CutterPreview()
        layout.addWidget(self.preview, 1)
        self.found = QLabel("")
        self.found.setWordWrap(True)
        layout.addWidget(self.found)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.take_button = QPushButton(tr("Add the cutter"))
        self.take_button.setObjectName("primary")
        self.take_button.clicked.connect(self.accept)
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        buttons.addWidget(self.take_button)
        layout.addLayout(buttons)
        self._read()

    def _read(self, *_: Any) -> None:
        from mobilya.services.cutter_dxf import CutterDxfError, as_tool, read_cutter
        try:
            drawing = read_cutter(self.path, self.upside_down.isChecked(), self.other_side.isChecked())
        except CutterDxfError as exc:
            self.tool = None
            self.found.setObjectName("error")
            self.found.setText(str(exc))
            self.found.setStyleSheet("")
            self.take_button.setEnabled(False)
            self.preview.set_tool(None)
            return
        name = self.name.text().strip() or self.path.stem
        tool = as_tool(drawing, self.number, name)
        self.tool = tool
        problem = C.tool_problem(tool)
        words = [tr("Recognised as: {kind}", kind=C.describe(tool))]
        if drawing.shank:
            words.append(tr("shank Ø{shank}", shank=f"{drawing.shank:g}"))
        words += drawing.warnings
        if problem:
            words.append("⚠ " + problem)
        self.found.setObjectName("error" if problem else "hint")
        self.found.setText(" · ".join(words))
        self.found.setStyleSheet("")
        self.take_button.setEnabled(not problem)
        self.preview.set_tool(tool)


class ToolManager(QDialog):
    """The cutter library of a machine profile (``profile``: the profile with the changed tools after Save)."""

    def __init__(self, profile, parent: QWidget | None = None):
        super().__init__(parent)
        from mobilya.ui.app import STYLE
        self.setObjectName("mobilyaRoot")
        self.setStyleSheet(STYLE)
        self.setWindowTitle(tr("Cutter Manager"))
        self.resize(900, 640)
        self.profile = profile
        self.tools: list[Tool] = list(profile.tools)
        self.index = -1
        self._loading = False
        outer = QVBoxLayout(self)
        outer.addWidget(hint_label(tr("Every cutter of your machine in one place: end mills, V cutters, ball noses, "
                                      "edge cutters (chamfer, roundover, cove) and profile cutters drawn in a DXF. "
                                      "The CNC programs, the Formniture door designs and the edge profiles take "
                                      "their cutters from here by their shape.")))
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setIconSize(QSize(34, 34))
        self.list.setMinimumWidth(270)
        self.list.currentRowChanged.connect(self._chosen)
        left.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.new_button = QPushButton(tr("+ New"))
        menu = QMenu(self.new_button)
        for kind in GROUP_ORDER:
            menu.addAction(C.kind_text(kind), lambda k=kind: self.add(new_tool(k, self._next())))
        self.new_button.setMenu(menu)
        self.dxf_button = QPushButton(tr("From DXF…"))
        self.dxf_button.setToolTip(tr("Read a cutter drawn from the side in a DXF file (the maker's drawing)"))
        self.dxf_button.clicked.connect(self.choose_dxf)
        row.addWidget(self.new_button)
        row.addWidget(self.dxf_button)
        left.addLayout(row)
        row = QHBoxLayout()
        self.copy_button = QPushButton(tr("Duplicate"))
        self.copy_button.clicked.connect(self.duplicate)
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(self.delete)
        row.addWidget(self.copy_button)
        row.addWidget(self.delete_button)
        left.addLayout(row)
        self.standard_button = QPushButton(tr("Add the usual cutters"))
        self.standard_button.setToolTip(tr("End mills 3–20, V cutters 60/90/120°, ball noses, a chamfer, roundover "
                                           "R3/R6 and cove R8 cutter that the table does not have yet"))
        self.standard_button.clicked.connect(self.add_standard)
        left.addWidget(self.standard_button)
        body.addLayout(left)
        right = QVBoxLayout()
        self.form = QFormLayout()
        self.form.setSpacing(5)
        self.fields: dict[str, Any] = {}
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("optional; a profile cutter is called by it"))
        self.name.textEdited.connect(self._edited)
        self.form.addRow(tr("Name"), self.name)
        self.kind = NoWheelCombo()
        for kind in GROUP_ORDER:
            self.kind.addItem(C.kind_text(kind), kind)
        self.kind.activated.connect(self._kind_changed)
        self.form.addRow(tr("Kind"), self.kind)

        def number(key: str, label: str, low: float, high: float, step: float, decimals: int, suffix: str,
                   tip: str = "") -> None:
            box = NumberBox(low, high, step, decimals, suffix)
            box.setMinimumHeight(28)
            if tip:
                box.setToolTip(tip)
            box.valueChanged.connect(self._edited)
            self.fields[key] = box
            self.form.addRow(label, box)
        number("number", tr("Tool number (T)"), 1, 99999, 1, 0, "", tr("The number in the machine's tool changer"))
        number("diameter", tr("Diameter"), 0.1, 200, 0.5, 2, " mm")
        number("angle", tr("Angle"), 10, 170, 1, 1, "°", tr("The included angle between the cutting edges"))
        number("radius", tr("Radius"), 0, 60, 0.5, 2, " mm")
        number("tip", tr("Tip / pilot Ø"), 0, 100, 0.1, 2, " mm",
               tr("A V cutter's flat at the tip; an edge cutter's pilot or bearing"))
        number("length", tr("Cutting length"), 0, 300, 1, 1, " mm", tr("0: by its kind"))
        number("shank", tr("Shank Ø"), 0, 60, 0.5, 2, " mm", tr("0: by its diameter"))
        number("rpm", tr("Speed"), 100, 60000, 500, 0, " rpm")
        number("feed", tr("Feed"), 0, 60000, 100, 0, " mm/min")
        number("plunge", tr("Plunge"), 1, 60000, 100, 0, " mm/min")
        number("stepdown", tr("Step-down"), 0, 100, 0.5, 2, " mm", tr("Depth of one pass; a drill's peck"))
        number("stepover", tr("Step-over"), 0, 100, 5, 0, " %", tr("Between the rings of a pocket; 0: the program's"))
        self.notes = QLineEdit()
        self.notes.textEdited.connect(self._edited)
        self.form.addRow(tr("Notes"), self.notes)
        self.edge_words = hint_label("")
        self.form.addRow("", self.edge_words)
        right.addLayout(self.form)
        depth_row = QHBoxLayout()
        depth_row.addWidget(QLabel(tr("Preview depth")))
        self.depth = NumberBox(0.1, 100, 0.5, 1, " mm")
        self.depth.setMinimumHeight(28)
        self.depth.valueChanged.connect(lambda value: self.preview.set_tool(self.current(), value))
        depth_row.addWidget(self.depth)
        self.save_dxf_button = QPushButton(tr("Save as DXF…"))
        self.save_dxf_button.setToolTip(tr("The cutter's side view as a DXF, to share it or draw on it"))
        self.save_dxf_button.clicked.connect(self.choose_save_dxf)
        depth_row.addStretch(1)
        depth_row.addWidget(self.save_dxf_button)
        right.addLayout(depth_row)
        self.preview = CutterPreview()
        right.addWidget(self.preview, 1)
        body.addLayout(right, 1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        self.save_button = QPushButton(tr("Save"))
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save_button)
        outer.addLayout(buttons)
        self._fill(0)

    # ------------------------------------------------------------------ the list
    def _next(self) -> int:
        return C.next_number(self.tools, self.profile.horizontal)

    def _order(self) -> list[int]:
        return sorted(range(len(self.tools)), key=lambda i: (GROUP_ORDER.index(self.tools[i].kind)
                                                             if self.tools[i].kind in GROUP_ORDER else 99,
                                                             self.tools[i].number))

    def _fill(self, select: int | None = None) -> None:
        """The grouped list again; ``select``: the index into ``tools`` to choose."""
        self._loading = True
        try:
            self.list.clear()
            group = None
            row_of = {}
            for index in self._order():
                tool = self.tools[index]
                heading = C.kind_group(tool.kind)
                if heading != group:
                    group = heading
                    item = QListWidgetItem(heading)
                    item.setFlags(Qt.ItemFlag.NoItemFlags)
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                    self.list.addItem(item)
                item = QListWidgetItem(cutter_icon(tool, 34), self._text(tool))
                item.setData(ROLE, index)
                item.setToolTip(C.describe(tool))
                self.list.addItem(item)
                row_of[index] = self.list.count() - 1
        finally:
            self._loading = False
        if not self.tools:
            self.index = -1
            self._show(None)
            return
        target = select if select is not None and select in row_of else self._order()[0]
        self.list.setCurrentRow(row_of[target])

    @staticmethod
    def _text(tool: Tool) -> str:
        return f"T{tool.number}  {C.describe(tool)}"

    def _chosen(self, row: int) -> None:
        if self._loading or row < 0:
            return
        item = self.list.item(row)
        index = item.data(ROLE) if item is not None else None
        if index is None:
            return
        self.index = int(index)
        self._show(self.tools[self.index])

    def current(self) -> Tool | None:
        return self.tools[self.index] if 0 <= self.index < len(self.tools) else None

    # ------------------------------------------------------------------ the editor
    def _show(self, tool: Tool | None) -> None:
        self._loading = True
        try:
            for widget in (self.name, self.kind, self.notes, *self.fields.values()):
                widget.setEnabled(tool is not None)
            self.save_dxf_button.setEnabled(tool is not None and tool.kind != "drill")
            self.copy_button.setEnabled(tool is not None)
            self.delete_button.setEnabled(tool is not None)
            if tool is None:
                self.preview.set_tool(None)
                return
            self.name.setText(tool.name)
            self.kind.setCurrentIndex(self.kind.findData(tool.kind))
            for key, box in self.fields.items():
                box.setValue(float(getattr(tool, key)))
            self.notes.setText(tool.notes)
            shown = FIELDS.get(tool.kind, ())
            for key in ("angle", "radius", "tip", "length", "shank", "stepover"):
                set_row_visible(self.form, self.fields[key], key in shown)
            label = self.form.labelForField(self.fields["radius"])
            if label is not None:
                label.setText(tr("Corner radius") if tool.kind == "endmill" else tr("Radius"))
            for key in ("feed", "stepdown"):
                set_row_visible(self.form, self.fields[key], tool.kind != "drill" or key == "stepdown")
            self.edge_words.setText(self._edge_words(tool))
            self.depth.setValue(CutterPreview.default_depth(tool))
        finally:
            self._loading = False
        self.preview.set_tool(tool, self.depth.value())

    @staticmethod
    def _edge_words(tool: Tool) -> str:
        if tool.kind == "profile":
            return tr("Its edge: {count} points from the drawing (From DXF… draws another one).",
                      count=len(tool.profile))
        if tool.kind in ("roundover", "cove", "chamfer"):
            return tr("Freeniture's edge profiles of its size are milled with it.")
        if tool.shape:
            return tr("Formniture calls it {code}.", code=tool.shape)
        return ""

    def _read(self, tool: Tool) -> Tool:
        values = {key: box.value() for key, box in self.fields.items()}
        return replace(tool, name=self.name.text().strip(), number=int(values.pop("number")),
                       rpm=int(values.pop("rpm")), notes=self.notes.text().strip(), **values)

    def _edited(self, *_: Any) -> None:
        tool = self.current()
        if self._loading or tool is None:
            return
        changed = self._read(tool)
        self.tools[self.index] = changed
        item = self.list.currentItem()
        if item is not None:
            item.setText(self._text(changed))
            item.setIcon(cutter_icon(changed, 34))
            item.setToolTip(C.describe(changed))
        problem = C.tool_problem(changed)
        self._say("⚠ " + problem if problem else "", not problem)
        self.edge_words.setText(self._edge_words(changed))
        self.preview.set_tool(changed, self.depth.value())

    def _kind_changed(self, *_: Any) -> None:
        tool = self.current()
        if tool is None:
            return
        kind = self.kind.currentData()
        fresh = new_tool(kind, tool.number)
        self.tools[self.index] = replace(fresh, name=tool.name if kind == "profile" or tool.name else fresh.name,
                                         diameter=tool.diameter if kind != "profile" else fresh.diameter,
                                         profile=tool.profile if kind == "profile" and tool.profile else
                                         fresh.profile)
        self._fill(self.index)

    def _say(self, text: str, ok: bool = True) -> None:
        self.status.setObjectName("hint" if ok else "error")
        self.status.setText(text)
        self.status.setStyleSheet("")

    # ------------------------------------------------------------------ actions
    def add(self, tool: Tool) -> Tool:
        self.tools.append(tool)
        self._fill(len(self.tools) - 1)
        return tool

    def duplicate(self) -> Tool | None:
        tool = self.current()
        if tool is None:
            return None
        name = f"{tool.name} (2)" if tool.name else ""
        return self.add(replace(tool, number=self._next(), name=name))

    def delete(self) -> None:
        if self.current() is None:
            return
        del self.tools[self.index]
        self.index = -1
        self._fill()

    def add_standard(self) -> int:
        added = C.standard_cutters(replace(self.profile, tools=tuple(self.tools)))
        self.tools.extend(added)
        self._fill(len(self.tools) - 1 if added else None)
        self._say(tr("{count} cutters added: check their speeds and feeds against your cutters' data.",
                     count=len(added)) if added else tr("The table has the usual cutters already."))
        return len(added)

    def import_dxf(self, path: Path, name: str = "", upside_down: bool = False, other_side: bool = False) -> Tool:
        """A cutter read from a DXF straight into the list (``CutterDxfError`` when it cannot be read)."""
        from mobilya.services.cutter_dxf import as_tool, read_cutter
        drawing = read_cutter(Path(path), upside_down, other_side)
        tool = self.add(as_tool(drawing, self._next(), name or Path(path).stem))
        self._say(" · ".join([tr("Added from {file}", file=Path(path).name)] + drawing.warnings))
        return tool

    def choose_dxf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Cutter from DXF"), "", tr("DXF drawings (*.dxf)"))
        if not path:
            return
        dialog = DxfImportDialog(Path(path), self._next(), self)
        run = getattr(dialog, "exec", None) or dialog.exec_
        if run() and dialog.tool is not None:
            self.add(dialog.tool)
            self._say(tr("Added from {file}", file=Path(path).name))

    def save_dxf(self, path: Path) -> None:
        from mobilya.services.cutter_dxf import cutter_dxf
        tool = self.current()
        if tool is not None:
            Path(path).write_text(cutter_dxf(tool), encoding="ascii", errors="replace")

    def choose_save_dxf(self) -> None:
        tool = self.current()
        if tool is None:
            return
        stem = (tool.name or C.describe(tool).split(" · ")[0]).replace("/", "-")
        path, _ = QFileDialog.getSaveFileName(self, tr("Save as DXF…"), f"{stem}.dxf", tr("DXF drawings (*.dxf)"))
        if path:
            self.save_dxf(Path(path))
            self._say(tr("Saved: {file}", file=Path(path).name))

    def save(self) -> bool:
        try:
            self.profile = replace(self.profile, tools=tuple(self.tools)).check()
        except FurnitureError as exc:
            self._say(str(exc), False)
            return False
        self.accept()
        return True


def edit_cutters(profile, parent: QWidget | None = None):
    """Open the Cutter Manager on a profile; the saved profile, or None when it was cancelled."""
    dialog = ToolManager(profile, parent)
    run = getattr(dialog, "exec", None) or dialog.exec_
    return dialog.profile if run() else None


__all__ = ["DxfImportDialog", "ToolManager", "TOOL_KINDS", "edit_cutters", "new_tool"]
