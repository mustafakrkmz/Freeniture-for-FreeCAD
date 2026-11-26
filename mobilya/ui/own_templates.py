"""The workshop's own templates in the Freeniture panel (stage BP5).

``OwnTemplatesController`` belongs to ``MobilyaApp`` (``app.own_templates``):

- the **template list** of the cabinet page gets its own section after the built-in templates — "Own templates"
  with each template (its picture as the icon, the description as the tooltip), then "Save the design as a
  template…" and "Manage own templates…". Choosing a template opens ``UseDialog``: the template's picture, its
  width, height, depth and named values (each with its range), where it goes (like a cabinet: the next free place,
  a wall of the room, or a position), the result as text while typing (solved by the same pure-Python planner as the
  command), and **Create**, one Undo step through the command layer (``own_template_create``);
- ``SaveDialog`` ("Save as template"): what to keep (the selected cabinet with its bound parts, the selected bound
  part with what it stands on, the whole project), name, category and description, the parameters to offer (width,
  height and depth with their ranges, and the copies, steps and gaps of the bound parts), and the check — the
  template made again at its own sizes and compared board by board and joint by joint — with the faces outside and
  "Turn them into a box of faces"; **Save** writes the library through ``own_template_save``;
- ``ManageDialog`` ("Own templates"): every template with its picture; Use, Rename, Duplicate, Delete, Import and
  Export (files to share with another workshop; nothing replaced without asking);
- on the bound part page, a "Template ▾" menu in its button row: "Save as template…", "＋ Box of faces"
  (``BoxDialog``: a box of faces to design in when there is no cabinet) and "Own templates…".
"""
import logging
from typing import Any

from mobilya import units
from mobilya.domain.bound import templates as model
from mobilya.domain.bound.templates import CATEGORIES
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import own_templates as service
from mobilya.ui.fields import NoWheelCombo, NumberBox, ask, hint_label, tell
from mobilya.ui.own_template_drawings import outline_image, outline_pixmap
from mobilya.ui.qt import (
    QAbstractItemView, QCheckBox, QDialog, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QIcon, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QObject, QPixmap, QPushButton, QScrollArea, QSize, QSpinBox,
    Qt, QTimer, QVBoxLayout, QWidget,
)

LOG = logging.getLogger("mobilya")
PREFIX = "own:"
SAVE = "own:__save__"
MANAGE = "own:__manage__"
HEADER = "own:__header__"
HELP_USE = ("Your own template: give its sizes and values, then Create. The cabinets, the box of faces and the bound "
            "parts are made in one step (Edit ▸ Undo takes them away); the bound parts follow by their faces.")
HELP_SAVE = ("A template keeps the design as it is: the cabinet with its parts and part exceptions, the bound parts "
             "with their faces, panel models and joints. Before saving, Freeniture makes it again at its own sizes and "
             "compares every board and joint.")


def success_texts() -> dict[str, str]:
    return {"own_template_create": tr("Made from your own template; Edit ▸ Undo takes it away in one step."),
            "face_box_create": tr("Box of faces added: bind bound parts to its faces."),
            "face_box_update": tr("Reference volume changed; the bound parts that follow it are built again."),
            "face_box_adopt": tr("The object is a reference volume now: bind bound parts to its faces.")}


class _Snapshot:
    """The panel's project as a command session reads it (no FreeCAD read while typing)."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.settings = app.settings
        self.prefs = app.prefs
        self.catalog = app.catalog
        self.light = False

    def project(self) -> dict[str, Any] | None:
        return self.app.project if self.app.document else None

    def cabinets(self) -> list[dict[str, Any]]:
        return list((self.project() or {}).get("cabinets", []))

    def room(self) -> Any:
        from mobilya.domain.room import Room
        data = (self.project() or {}).get("room")
        return Room.from_json(data["spec"]) if data and data.get("spec") else None

    def code(self) -> str:
        return self.app.project_code()


def _session(app: Any):
    from mobilya.api import Session
    return Session(app.cad, app.document, app.settings, app.catalog)


def _icon() -> QIcon:
    from mobilya.ui.commands import ICONS
    path = ICONS / "own_template.svg"
    return QIcon(str(path)) if path.is_file() else QIcon()


def _picture_label(outline: dict[str, Any], size: int = 150) -> QLabel:
    label = QLabel()
    label.setFixedSize(size, size)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setPixmap(QPixmap.fromImage(outline_image(outline, size, size, label.palette())))
    label.setToolTip(tr("The boards seen from the front"))
    return label


def _number_box(parameter: model.Parameter) -> QWidget:
    if parameter.kind == "count":
        box = QSpinBox()
        box.setRange(int(parameter.low), int(parameter.high))
        box.setValue(int(parameter.default))
        box.setMinimumHeight(34)
        box.setKeyboardTracking(False)
        return box
    box = NumberBox(parameter.low, parameter.high, 10, 1, " mm")
    box.use_length_unit()
    box.setValue(parameter.default)
    return box


def _size_text(template: model.OwnTemplate) -> str:
    """"1000 × 2000 × 600 mm · 2 bound parts" for a list line."""
    width, height, depth = template.size
    size = tr("{width} × {height} × {depth} mm", width=units.size(width), height=units.size(height),
              depth=units.size(depth))
    return f"{size} · {tr('{count} bound parts', count=len(template.parts))}"


def _range_text(parameter: model.Parameter) -> str:
    if parameter.kind == "count":
        return tr("{low}–{high}", low=f"{parameter.low:g}", high=f"{parameter.high:g}")
    return tr("{low}–{high}", low=units.size(parameter.low), high=units.size(parameter.high))


# ---------------------------------------------------------------------------------------------- using one
class UseDialog(QDialog):
    """Make an own template again: its values, where it goes, the result while typing, Create."""

    def __init__(self, app: Any, template: model.OwnTemplate, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app = app
        self.template = template
        self.result_ok = False
        self.setWindowTitle(tr("Own template: {name}", name=template.name))
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(_picture_label(template.outline), 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        title = QLabel(f"<b>{template.name}</b>")
        title.setTextFormat(Qt.TextFormat.RichText)
        words.addWidget(title)
        words.addWidget(hint_label(" · ".join(bit for bit in (template.category_name, template.preview) if bit)))
        if template.description:
            words.addWidget(hint_label(template.description))
        words.addStretch(1)
        top.addLayout(words, 1)
        layout.addLayout(top)
        form = QFormLayout()
        self.fields: dict[str, QWidget] = {}
        labels = template.part_labels()
        for parameter in template.parameters:
            box = _number_box(parameter)
            box.setToolTip(tr("From {range}", range=_range_text(parameter)))
            self.fields[parameter.key] = box
            box.valueChanged.connect(lambda *_: self._changed())
            form.addRow(f"{parameter.title(labels)} ({_range_text(parameter)})", box)
        self.label_input = QLineEdit()
        self.label_input.setMaxLength(80)
        self.label_input.setPlaceholderText(tr("e.g. {name} 2", name=template.name))
        form.addRow(tr("Name"), self.label_input)
        self.where = NoWheelCombo()
        if template.host == "cabinet":
            self.where.addItem(tr("Next free place (like a new cabinet)"), "auto")
            room = _Snapshot(app).room()
            for number in range(1, len(room.walls) + 1 if room is not None else 1):
                self.where.addItem(tr("Against wall {number}", number=number), number)
        else:
            self.where.addItem(tr("Beside the project"), "auto")
        self.where.addItem(tr("At a position"), "free")
        form.addRow(tr("Where"), self.where)
        self.position: dict[str, NumberBox] = {}
        row = QHBoxLayout()
        for key, text in (("x", "X"), ("y", "Y"), ("z", "Z")):
            box = NumberBox(-100000, 100000, 10, 1, " mm")
            box.use_length_unit()
            box.setToolTip(text)
            self.position[key] = box
            row.addWidget(QLabel(text))
            row.addWidget(box, 1)
            box.valueChanged.connect(lambda *_: self._changed())
        self.rotation = NoWheelCombo()
        for angle in (0, 90, 180, 270):
            self.rotation.addItem(f"{angle}°", float(angle))
        row.addWidget(self.rotation)
        self.position_row = QWidget()
        self.position_row.setLayout(row)
        form.addRow("", self.position_row)
        self.elevation = NumberBox(0, 5000, 10, 1, " mm")
        self.elevation.use_length_unit()
        self.elevation.setValue(template.cabinets[0].placement.get("z", 0.0) if template.cabinets else 0.0)
        self.elevation.setToolTip(tr("Height of the cabinet's underside above the floor (wall cabinets hang)."))
        self.elevation_label = QLabel(tr("Height above the floor"))
        form.addRow(self.elevation_label, self.elevation)
        self.position["z"].setValue(self.elevation.value())
        layout.addLayout(form)
        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        self.preview.setObjectName("modeBanner")
        layout.addWidget(self.preview)
        layout.addWidget(hint_label(tr(HELP_USE)))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.create_button = QPushButton(tr("＋ Create"))
        self.create_button.setObjectName("primary")
        self.create_button.setMinimumHeight(38)
        self.create_button.clicked.connect(self.create)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        buttons.addWidget(self.create_button)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.where.currentIndexChanged.connect(lambda *_: self._changed())
        self.rotation.currentIndexChanged.connect(lambda *_: self._changed())
        self.elevation.valueChanged.connect(lambda *_: self._changed())
        self.label_input.textChanged.connect(lambda *_: None)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh)
        self._changed()
        self.refresh()

    def values(self) -> dict[str, float]:
        return {key: float(box.value()) for key, box in self.fields.items()}

    def args(self) -> dict[str, Any]:
        # The template travels whole: the command does not have to find it in a library of its own.
        args: dict[str, Any] = {"template": self.template.to_json(), "values": self.values()}
        where = self.where.currentData()
        if self.label_input.text().strip():
            args["label"] = self.label_input.text().strip()
        if where == "free":
            args["placement"] = {"x": self.position["x"].value(), "y": self.position["y"].value(),
                                 "z": self.position["z"].value(), "rotation": float(self.rotation.currentData())}
        elif self.template.host == "cabinet":
            args["elevation"] = self.elevation.value()
            if isinstance(where, int):
                args["wall"] = where
            elif _Snapshot(self.app).room() is not None:
                args["wall"] = "auto"
        return args

    def _changed(self) -> None:
        free = self.where.currentData() == "free"
        self.position_row.setVisible(free)
        cabinet = self.template.host == "cabinet"
        self.elevation.setVisible(cabinet and not free)
        self.elevation_label.setVisible(cabinet and not free)
        self.create_button.setEnabled(False)
        self._timer.start()

    def refresh(self) -> None:
        """The result as text: solved like the command's dry run, against the project the panel shows."""
        from mobilya.api.commands.own_templates import built
        from mobilya.api.registry import ApiError
        try:
            result, place = built(_Snapshot(self.app), self.template, self.args())
        except (ApiError, ValueError, FurnitureError) as exc:
            self.preview.setText("⚠ " + str(exc))
            self.create_button.setEnabled(False)
            return
        text = service.summary(result)
        if result.warnings:
            text += "\n⚠ " + result.warnings[0]
        self.preview.setText(text)
        self.create_button.setEnabled(self.app.cad is not None and not self.app._busy)
        self.placement = place

    def create(self) -> bool:
        self._timer.stop()
        self.refresh()
        if not self.create_button.isEnabled():
            return False
        ok = self.app._dispatch("own_template_create", {**self.app._context(), "args": self.args()})
        if ok:
            self.result_ok = True
            self.accept()
        return ok


# ---------------------------------------------------------------------------------------------- saving one
class SaveDialog(QDialog):
    """Save a design of the project as an own template (see the module text)."""

    def __init__(self, app: Any, scope: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app = app
        self.capture: service.Capture | None = None
        self.saved_key = ""
        self.setWindowTitle(tr("Save as template"))
        self.resize(640, 640)
        layout = QVBoxLayout(self)
        layout.addWidget(hint_label(tr(HELP_SAVE)))
        form = QFormLayout()
        self.scope = NoWheelCombo()
        # What to keep, the likeliest first: the cabinet (or box of faces) the selected bound part stands in, the
        # selected cabinet, the bound part with what it stands on, the whole project.
        cabinets = {c["name"]: c for c in (app.project or {}).get("cabinets", [])}
        on_bound_page = getattr(app.bound, "mode", "cabinet") == "bound"
        part = app.bound.selected if scope != "cabinet" else None
        model_ = next((m for m in app.bound.parts() if m.get("name") == part), {}) if part else {}
        choices: list[tuple[str, list[str]]] = []
        host = self._host_of(model_)
        if host in cabinets:
            choices.append((tr("{cabinet} and its bound parts", cabinet=cabinets[host].get("label", host)), [host]))
        box = self._box_of(model_)
        if box:
            choices.append((tr("{box} and its bound parts", box=box["label"]), [box["name"]]))
        if app.selected in cabinets and (not on_bound_page or not part or scope == "cabinet"):
            choices.append((tr("{cabinet} and its bound parts", cabinet=cabinets[app.selected].get("label",
                                                                                                 app.selected)),
                            [app.selected]))
        if part:
            choices.append((tr("{part} and the parts it stands on", part=model_.get("label", part)), [part]))
        for text, objects in choices:
            if self.scope.findData(objects) < 0:
                self.scope.addItem(text, objects)
        self.scope.addItem(tr("The whole project"), None)
        if scope == "project":
            self.scope.setCurrentIndex(self.scope.count() - 1)
        form.addRow(tr("What to keep"), self.scope)
        self.name_input = QLineEdit()
        self.name_input.setMaxLength(model.MAX_NAME)
        self.name_input.setPlaceholderText(tr("e.g. Wardrobe with partition"))
        form.addRow(tr("Name"), self.name_input)
        self.category = NoWheelCombo()
        self.category.setEditable(True)
        for key, text in CATEGORIES.items():
            self.category.addItem(tr(text), key)
        self.category.setCurrentIndex(self.category.findData("cabinet"))
        form.addRow(tr("Category"), self.category)
        self.description = QLineEdit()
        self.description.setMaxLength(model.MAX_DESCRIPTION)
        self.description.setPlaceholderText(tr("A sentence for the list (optional)"))
        form.addRow(tr("Description"), self.description)
        layout.addLayout(form)
        layout.addWidget(QLabel(f"<b>{tr('Values asked when it is made again')}</b>"))
        self.parameters_host = QWidget()
        self.parameters_grid = QGridLayout(self.parameters_host)
        self.parameters_grid.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.parameters_host)
        scroll.setMinimumHeight(140)
        layout.addWidget(scroll, 1)
        self.box_check = QCheckBox(tr("Turn the faces outside into a box of faces (the template stands in a box of "
                                      "its width, height and depth)"))
        self.box_check.setVisible(False)
        layout.addWidget(self.box_check)
        self.check_label = QLabel("")
        self.check_label.setWordWrap(True)
        self.check_label.setObjectName("modeBanner")
        layout.addWidget(self.check_label)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.save_button = QPushButton(tr("Save template"))
        self.save_button.setObjectName("primary")
        self.save_button.setMinimumHeight(38)
        self.save_button.clicked.connect(self.save)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        buttons.addWidget(self.save_button)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.rows: dict[str, dict[str, Any]] = {}
        self.scope.currentIndexChanged.connect(lambda *_: self.check(rebuild_rows=True))
        self.box_check.toggled.connect(lambda *_: self.check(rebuild_rows=True))
        self.name_input.textChanged.connect(lambda *_: self._controls())
        self.check(rebuild_rows=True)

    def _host_of(self, model_: dict[str, Any]) -> str:
        """The object a bound part stands in (the object of its placing face), through the parts it stands on."""
        parts = {m.get("name"): m for m in self.app.bound.parts()}
        name = ""
        for _ in range(len(parts) + 1):
            start = (((model_.get("spec") or {}).get("layout") or {}).get("start") or {}).get("face") or {}
            name = str(start.get("object", ""))
            if name not in parts:
                return name
            model_ = parts[name]
        return name

    def _box_of(self, model_: dict[str, Any]) -> dict[str, Any] | None:
        boxes = {b["name"]: b for b in (self.app.project or {}).get("face_boxes", []) or []}
        return boxes.get(self._host_of(model_)) if model_ else None

    def parameters(self) -> list[dict[str, Any]]:
        chosen = []
        for key, row in self.rows.items():
            if not row["check"].isChecked():
                continue
            item: dict[str, Any] = {"key": key, "min": row["min"].value(), "max": row["max"].value()}
            if row["label"].text().strip():
                item["label"] = row["label"].text().strip()
            chosen.append(item)
        return chosen

    def args(self) -> dict[str, Any]:
        text = self.category.currentText().strip()
        index = self.category.findText(text)
        category = (self.category.itemData(index) if index >= 0 else None) or text or "other"
        args: dict[str, Any] = {"name": self.name_input.text().strip() or tr("My template"),
                                "category": category[:model.MAX_CATEGORY],
                                "description": self.description.text().strip(),
                                "outside": "box" if self.box_check.isChecked() else "refuse",
                                "parameters": self.parameters()}
        objects = self.scope.currentData()
        if objects:
            args["objects"] = list(objects)
        return args

    def check(self, rebuild_rows: bool = False) -> None:
        """The template the choice would keep, made again and compared (against the project the panel shows)."""
        args = self.args()
        try:
            taken = [t.key for t in service.own(self.app.settings.data_dir)]
        except FurnitureError:
            taken = []
        self.capture = service.capture(self.app.project or {}, args.get("objects"), args["name"], "",
                                       args["category"], args["description"], args["outside"],
                                       args["parameters"] if not rebuild_rows else (), taken)
        self.box_check.setVisible(bool(self.capture.outside) and (self.capture.box_possible or
                                                                   self.box_check.isChecked()))
        if rebuild_rows:
            self._fill_rows()
        lines = []
        if self.capture.ok:
            lines.append("✓ " + tr("It rebuilds identically: {summary}", summary=self.capture.template.preview))
            lines += ["· " + note for note in self.capture.notes[:4]]
        else:
            lines += ["⚠ " + problem for problem in self.capture.problems[:3]]
            if self.capture.outside and not self.capture.box_possible and self.capture.box_reason:
                lines.append("· " + self.capture.box_reason)
        self.check_label.setText("\n".join(lines))
        self._controls()

    def _fill_rows(self) -> None:
        old = {key: (row["check"].isChecked(), row["label"].text(), row["min"].value(), row["max"].value())
               for key, row in self.rows.items()}
        while self.parameters_grid.count():
            item = self.parameters_grid.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.rows = {}
        for column, text in enumerate((tr("Offer"), tr("Name shown"), tr("Now"), tr("Smallest"), tr("Largest"))):
            self.parameters_grid.addWidget(QLabel(f"<b>{text}</b>"), 0, column)
        capture = self.capture
        if capture is None:
            return
        offered: list[model.Parameter] = []
        sizes = None
        if capture.template is not None:
            sizes = [p for p in capture.template.parameters if p.is_size]
        else:
            sizes = []
        offered = sizes + list(capture.candidates)
        labels = capture.template.part_labels() if capture.template is not None else {}
        for row_index, parameter in enumerate(offered, 1):
            check = QCheckBox()
            check.setChecked(parameter.is_size)
            check.setEnabled(not parameter.is_size)
            label = QLineEdit()
            label.setPlaceholderText(parameter.title(labels))
            low = _number_box(model.Parameter(parameter.key, parameter.kind, parameter.low, parameter.low,
                                              parameter.high, parameter.targets))
            high = _number_box(model.Parameter(parameter.key, parameter.kind, parameter.high, parameter.low,
                                               parameter.high, parameter.targets))
            now = QLabel(f"{parameter.default:g}" if parameter.kind == "count" else units.size(parameter.default))
            if parameter.key in old:
                checked, text, minimum, maximum = old[parameter.key]
                check.setChecked(checked or parameter.is_size)
                label.setText(text)
                low.setValue(minimum)
                high.setValue(maximum)
            self.parameters_grid.addWidget(check, row_index, 0)
            self.parameters_grid.addWidget(label, row_index, 1)
            self.parameters_grid.addWidget(now, row_index, 2)
            self.parameters_grid.addWidget(low, row_index, 3)
            self.parameters_grid.addWidget(high, row_index, 4)
            self.rows[parameter.key] = {"check": check, "label": label, "min": low, "max": high}
            check.toggled.connect(lambda *_: self.check())
            low.valueChanged.connect(lambda *_: self.check())
            high.valueChanged.connect(lambda *_: self.check())
        self.parameters_grid.setRowStretch(len(offered) + 1, 1)

    def _controls(self) -> None:
        ready = self.capture is not None and self.capture.ok and bool(self.name_input.text().strip())
        self.save_button.setEnabled(ready and self.app.cad is not None and self.app.document is not None)

    def save(self) -> bool:
        self.check()
        if not self.save_button.isEnabled():
            return False
        args = self.args()
        session = _session(self.app)
        try:
            try:
                session.execute("own_template_save", args, dry_run=True)
            except FurnitureError as exc:
                if getattr(exc, "code", "") != "exists":
                    raise
                if not ask(self, tr("Save as template"), tr("{problem} Replace it?", problem=str(exc))):
                    return False
                args["replace"] = True
            result = session.execute("own_template_save", args)
        except FurnitureError as exc:
            self.check_label.setText("⚠ " + str(exc))
            return False
        self.saved_key = result["key"]
        self.app._message(tr("Template saved: {name}. It is in the template list under 'Own templates'.",
                             name=result["name"]), True)
        self.app.own_templates.refresh_list()
        self.accept()
        return True


# ---------------------------------------------------------------------------------------------- the library
class ManageDialog(QDialog):
    """Every own template with its picture: use, rename, duplicate, delete, import, export."""

    def __init__(self, app: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(tr("Own templates"))
        self.resize(720, 520)
        layout = QVBoxLayout(self)
        layout.addWidget(hint_label(tr(
            "Your workshop's templates, kept on this computer (the user data folder). Export them to share with "
            "another workshop; an import never replaces one of yours without asking.")))
        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.setIconSize(QSize(56, 56))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.currentItemChanged.connect(lambda *_: self._selected())
        self.list.itemDoubleClicked.connect(lambda *_: self.use())
        body.addWidget(self.list, 3)
        side = QVBoxLayout()
        self.details = QLabel("")
        self.details.setWordWrap(True)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.details.setMinimumWidth(220)
        side.addWidget(self.details, 1)
        self.buttons: dict[str, QPushButton] = {}
        for key, text, action in (("use", tr("Use…"), self.use), ("rename", tr("Rename…"), self.rename),
                                  ("duplicate", tr("Duplicate"), self.duplicate), ("delete", tr("Delete"), self.delete),
                                  ("import", tr("Import…"), self.import_file),
                                  ("export", tr("Export…"), self.export_file)):
            button = QPushButton(text)
            button.clicked.connect(lambda _checked=False, run=action: run())
            if key == "delete":
                button.setObjectName("danger")
            self.buttons[key] = button
            side.addWidget(button)
        body.addLayout(side, 2)
        layout.addLayout(body, 1)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        layout.addLayout(row)
        self.fill()

    def templates(self) -> list[model.OwnTemplate]:
        try:
            return service.own(self.app.settings.data_dir)
        except FurnitureError as exc:
            self.details.setText("⚠ " + str(exc))
            return []

    def fill(self, key: str = "") -> None:
        current = key or self.current_key()
        self.list.blockSignals(True)
        self.list.clear()
        for template in self.templates():
            item = QListWidgetItem(QIcon(outline_pixmap(template.outline, 56, self.list.palette())),
                                   f"{template.name}\n{template.category_name} · {_size_text(template)}")
            item.setData(Qt.ItemDataRole.UserRole, template.key)
            item.setToolTip(template.description or template.preview)
            self.list.addItem(item)
            if template.key == current:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self.list.blockSignals(False)
        self._selected()

    def current_key(self) -> str:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else ""

    def current(self) -> model.OwnTemplate | None:
        return model.find(self.templates(), self.current_key())

    def _selected(self) -> None:
        template = self.current()
        for key in ("use", "rename", "duplicate", "delete"):
            self.buttons[key].setEnabled(template is not None)
        self.buttons["export"].setEnabled(self.list.count() > 0)
        if template is None:
            self.details.setText(tr("No own template yet: build a cabinet with bound parts, then 'Save as "
                                    "template…'.") if not self.list.count() else "")
            return
        labels = template.part_labels()
        lines = [f"<b>{template.name}</b>", template.category_name, template.description, template.preview,
                 "<br>".join(f"{p.title(labels)}: {_range_text(p)}" for p in template.parameters)]
        if template.made_from:
            lines.append(tr("Saved from: {project}", project=template.made_from))
        if template.created:
            lines.append(template.created.replace("T", " "))
        self.details.setText("<br>".join(line for line in lines if line))

    def _run(self, command: str, args: dict[str, Any]) -> dict[str, Any] | None:
        try:
            return _session(self.app).execute(command, args)
        except FurnitureError as exc:
            tell(self, tr("Own templates"), str(exc))
            return None

    def use(self) -> None:
        template = self.current()
        if template is not None:
            self.accept()
            self.app.own_templates.open_use(template.key)

    def rename(self) -> None:
        template = self.current()
        if template is None:
            return
        text, ok = QInputDialog.getText(self, tr("Rename"), tr("New name"), QLineEdit.EchoMode.Normal, template.name)
        if ok and text.strip() and text.strip() != template.name:
            if self._run("own_template_rename", {"key": template.key, "name": text.strip()}) is not None:
                self.fill(template.key)
                self.app.own_templates.refresh_list()

    def duplicate(self) -> None:
        template = self.current()
        if template is not None:
            result = self._run("own_template_duplicate", {"key": template.key})
            if result is not None:
                self.fill(result["key"])
                self.app.own_templates.refresh_list()

    def delete(self, confirm: bool = True) -> None:
        template = self.current()
        if template is None:
            return
        if confirm and not ask(self, tr("Delete"), tr("Delete the own template '{name}'? What was made from it stays "
                                                      "in its projects.", name=template.name), danger=True):
            return
        if self._run("own_template_delete", {"key": template.key}) is not None:
            self.fill()
            self.app.own_templates.refresh_list()

    def import_file(self, path: str | None = None) -> None:
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, tr("Import own templates"), str(self.app.settings.output_dir),
                                                  tr("Own template file (*.json)"))
        if not path:
            return
        report = self._run("own_template_import", {"path": path, "dry_run": True})
        if report is None:
            return
        args: dict[str, Any] = {"path": path}
        if report["conflicts"]:
            names = ", ".join(report["conflicts"])
            if ask(self, tr("Import own templates"), tr("These templates differ from yours with the same key: {names}. "
                                                        "Keep both (the imported ones as copies)?", names=names)):
                args["copies"] = True
        result = self._run("own_template_import", args)
        if result is not None:
            self.fill()
            self.app.own_templates.refresh_list()
            self.app._message(tr("Own templates imported: {added} new, {copied} as copies, {conflicts} left as they "
                                 "were.", added=len(result["added"]), copied=len(result["copied"]),
                                 conflicts=len(result["conflicts"])), True)

    def export_file(self, path: str | None = None) -> None:
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, tr("Export own templates"),
                                                  str(self.app.settings.output_dir / "own_templates.json"),
                                                  tr("Own template file (*.json)"))
        if not path:
            return
        from pathlib import Path
        args: dict[str, Any] = {"path": path}
        if Path(path).exists():
            if not ask(self, tr("Export own templates"), tr("'{name}' already exists. Replace it (the old file is kept "
                                                            "as .bak)?", name=Path(path).name)):
                return
            args["overwrite"] = True
        result = self._run("own_template_export", args)
        if result is not None:
            self.app._message(tr("Own templates exported: {path}", path=result["path"]), True)


# ---------------------------------------------------------------------------------------------- a box of faces
class BoxDialog(QDialog):
    """A new box of faces: its width, height and depth, and where it stands."""

    def __init__(self, app: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(tr("Box of faces"))
        layout = QVBoxLayout(self)
        layout.addWidget(hint_label(tr(
            "A box of faces is the space a design without a cabinet stands in: six faces looking into it, its front "
            "towards you. Bind bound parts to its faces (sides, top, shelves), then save it as your own template.")))
        form = QFormLayout()
        self.size: dict[str, NumberBox] = {}
        for key, value in (("width", 1000.0), ("height", 2000.0), ("depth", 600.0)):
            box = NumberBox(model.BOX_RANGE[0], model.BOX_RANGE[1], 10, 1, " mm")
            box.use_length_unit()
            box.setValue(value)
            self.size[key] = box
            form.addRow(tr(model.SIZE_LABELS[key]), box)
        layout.addLayout(form)
        row = QHBoxLayout()
        row.addStretch(1)
        self.create_button = QPushButton(tr("＋ Add box of faces"))
        self.create_button.setObjectName("primary")
        self.create_button.clicked.connect(self.create)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        row.addWidget(self.create_button)
        row.addWidget(close)
        layout.addLayout(row)

    def create(self) -> bool:
        size = {key: box.value() for key, box in self.size.items()}
        ok = self.app._dispatch("face_box_create", {**self.app._context(), "args": {"size": size}})
        if ok:
            self.accept()
        return ok


# ---------------------------------------------------------------------------------------------- the controller
class OwnTemplatesController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.dialog: QDialog | None = None          # the dialog open now (tests drive it)
        self._previous = app.preset_selector.currentIndex()      # a cabinet template (the first is a heading)
        self.selector = app.preset_selector
        self.selector.currentIndexChanged.connect(self._remember)
        self.refresh_list()
        self._bound_buttons()

    # ------------------------------------------------------------------ the template list
    def refresh_list(self) -> None:
        """The own section of the template list (after the built-in templates)."""
        selector = self.selector
        selector.blockSignals(True)
        current = selector.currentData()
        while selector.count() > self.app.form.builtin_count:
            selector.removeItem(selector.count() - 1)
        try:
            templates = service.own(self.app.settings.data_dir)
            problem = ""
        except FurnitureError as exc:
            templates, problem = [], str(exc)
        selector.insertSeparator(selector.count())
        selector.addItem(_icon(), tr("— Own templates —"), HEADER)
        self._disable(selector.count() - 1)
        for template in templates:
            selector.addItem(QIcon(outline_pixmap(template.outline, 32, selector.palette())),
                             f"{template.name} ({template.category_name})", PREFIX + template.key)
            selector.setItemData(selector.count() - 1, template.description or template.preview,
                                 Qt.ItemDataRole.ToolTipRole)
        if problem:
            selector.addItem("⚠ " + problem, HEADER)
            self._disable(selector.count() - 1)
        selector.addItem(tr("Save the design as a template…"), SAVE)
        selector.addItem(tr("Manage own templates…"), MANAGE)
        index = selector.findData(current)
        selector.setCurrentIndex(index if index >= 0 and not str(current).startswith(PREFIX) else self._previous)
        selector.blockSignals(False)

    def _disable(self, index: int) -> None:
        model_ = self.selector.model()
        item = model_.item(index) if hasattr(model_, "item") else None
        if item is not None:
            item.setEnabled(False)

    def _remember(self, index: int) -> None:
        from mobilya.domain.presets import PRESETS_BY_KEY
        if self.selector.itemData(index) in PRESETS_BY_KEY:       # a cabinet's template, not an action or a heading
            self._previous = index

    def restore(self) -> None:
        """The list back on the cabinet template chosen before (an action, a heading or a free piece was picked)."""
        self.selector.blockSignals(True)
        self.selector.setCurrentIndex(self._previous)
        self.selector.blockSignals(False)

    def chosen(self, key: Any) -> bool:
        """The template list's choice; True when it was one of the own section (handled here)."""
        if not isinstance(key, str) or not key.startswith(PREFIX):
            return False
        self.restore()
        if key == SAVE:
            self.open_save()
        elif key == MANAGE:
            self.open_manage()
        elif key != HEADER:
            self.open_use(key[len(PREFIX):])
        return True

    # ------------------------------------------------------------------ dialogs
    def _show(self, dialog: QDialog) -> int:
        self.dialog = dialog
        try:
            return (dialog.exec if hasattr(dialog, "exec") else dialog.exec_)()
        finally:
            self.dialog = None

    def open_use(self, key: str) -> None:
        try:
            template = service.get(self.app.settings.data_dir, key)
        except FurnitureError as exc:
            self.app._message(str(exc), False)
            return
        self._show(UseDialog(self.app, template, self.app._dialog_parent()))

    def open_save(self, scope: str | None = None) -> None:
        if not self.app.document:
            self.app._message(tr("Open or create a project first."), False)
            return
        self._show(SaveDialog(self.app, scope, self.app._dialog_parent()))

    def open_manage(self) -> None:
        self._show(ManageDialog(self.app, self.app._dialog_parent()))

    def open_box(self) -> None:
        if not self.app.document:
            self.app._message(tr("Open or create a project first."), False)
            return
        self._show(BoxDialog(self.app, self.app._dialog_parent()))

    # ------------------------------------------------------------------ the bound part page
    def _bound_buttons(self) -> None:
        """"Template ▾" in the bound part page's button row: Save as template…, ＋ Box of faces, Own templates…
        (a menu, so the page keeps its height and width)."""
        bound = getattr(self.app, "bound", None)
        if bound is None:
            return
        self.menu_button = QPushButton(tr("Template ▾"))
        self.menu_button.setToolTip(tr("Keep this design as your own template, add a box of faces to design in, or "
                                       "open your own templates"))
        self.menu_button.clicked.connect(self._open_menu)
        self.menu = QMenu(self.menu_button)
        self.save_action = self.menu.addAction(tr("Save as template…"))
        self.save_action.setToolTip(tr("Keep this design (the bound parts with what they stand in) as your own "
                                       "template, to make it again at other sizes"))
        self.save_action.triggered.connect(lambda _=False: self.open_save())
        self.box_action = self.menu.addAction(tr("＋ Box of faces"))
        self.box_action.setToolTip(tr("A box of six faces to design in without a cabinet"))
        self.box_action.triggered.connect(lambda _=False: self.open_box())
        self.manage_action = self.menu.addAction(tr("Own templates…"))
        self.manage_action.triggered.connect(lambda _=False: self.open_manage())
        outer = bound.page.layout()
        for index in range(outer.count()):
            row = outer.itemAt(index).layout()
            if row is not None and row.indexOf(bound.new_button) >= 0:
                row.insertWidget(row.indexOf(bound.rebuild_button), self.menu_button)
                break
        else:                                   # the row was changed (another stage): under the list, then
            outer.insertWidget(max(outer.indexOf(bound.state_label), 0), self.menu_button)

    def _open_menu(self) -> None:
        button = self.menu_button
        (self.menu.exec if hasattr(self.menu, "exec") else self.menu.exec_)(
            button.mapToGlobal(button.rect().bottomLeft()))

    def controls(self) -> None:
        if hasattr(self, "menu_button"):
            ready = self.app.cad is not None and not self.app._busy and self.app.document is not None
            self.menu_button.setEnabled(not self.app._busy)
            self.save_action.setEnabled(ready)
            self.box_action.setEnabled(ready)


__all__ = ["BoxDialog", "ManageDialog", "OwnTemplatesController", "SaveDialog", "UseDialog", "success_texts"]
