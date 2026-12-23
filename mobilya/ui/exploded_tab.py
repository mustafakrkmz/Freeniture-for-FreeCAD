"""The "Exploded view" tab of the outputs: the parts of a cabinet pulled apart, numbered, with a live picture.

The tab shows the cabinet chosen in the panel (or the first one): how far it is pulled apart, its parts with their
numbers, production IDs and sizes, and a row to move one part its own way (X/Y/Z, or an angle and a distance).
The picture beside the list follows every value at once, before it is applied (the chosen part in blue, the holes of
the drilling plan on the parts); "Apply" stores it in the cabinet through the command layer (``cabinet_explode``: one
Undo step; the parts stay as they are). "3D preview" brings FreeCAD's 3D view forward and draws every cabinet of the
project pulled apart in it (view hook ``exploded``); "Save PDF" writes one page per cabinet (the command
``export_exploded_pdf`` writes the same pages from the stored settings).
"""
from pathlib import Path
from typing import Any

from mobilya import units
from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from mobilya.domain.material_names import shown as material_label
from mobilya.i18n import tr
from mobilya.services.exploded import (
    FACTOR_RANGE, ExplodeSettings, PartMove, explode, exploded_holes, fitting_offsets,
)
from mobilya.ui import fields
from mobilya.ui.fields import NoWheelCombo, NumberBox, NumberField, Segmented, hint_label
from mobilya.ui.qt import (
    QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView, QLabel, QPainter, QPushButton, QRectF, QSplitter, Qt,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

MODE_TEXTS = (("auto", "Automatic"), ("xyz", "X / Y / Z"), ("polar", "Angle and distance"))
VALUE_LABELS = {"xyz": ("X", "Y", "Z"), "polar": ("Angle in plan (°)", "Elevation (°)", "Distance")}


class ExplodedCanvas(QWidget):
    """The live exploded picture of the tab (the same painting as the PDF page)."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(260, 260)
        self.sheet = None
        self.highlight = ""
        self.drawn: dict = {}

    def set_sheet(self, sheet, highlight: str = "") -> None:
        self.sheet, self.highlight = sheet, highlight
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.white)
        if self.sheet is not None:
            from mobilya.ui.exploded_pdf import paint_exploded
            try:
                self.drawn = paint_exploded(painter, QRectF(self.rect()).adjusted(6, 6, -6, -6), self.sheet,
                                            self.highlight)
            except (TypeError, ValueError) as exc:
                painter.drawText(QRectF(self.rect()), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                                 str(exc))
        painter.end()


class ExplodedController:
    def __init__(self, app: Any) -> None:
        self.app = app
        self.tab = self._build()
        app.tabs.addTab(self.tab, tr("Exploded view"))
        self.preview.toggled.connect(lambda on: self.show_preview(on))
        self.holes.toggled.connect(lambda *_: self._live())
        self.factor.valueChanged.connect(lambda *_: self._live())
        for box in self.values:
            box.valueChanged.connect(lambda *_: self._live())

    # ------------------------------------------------------------------ building
    def _build(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        top = QHBoxLayout()
        self.title = QLabel("")
        self.title.setStyleSheet("font-weight: 600;")
        top.addWidget(self.title, 1)
        top.addWidget(QLabel(tr("Pull apart")))
        self.factor = NumberBox(FACTOR_RANGE[0], FACTOR_RANGE[1], 0.1, 2, " ×")
        self.factor.setToolTip(tr("How far every part moves from the centre of its cabinet (times its distance)"))
        top.addWidget(NumberField(self.factor))
        self.factor_button = QPushButton(tr("Apply"))
        self.factor_button.clicked.connect(self.apply_factor)
        top.addWidget(self.factor_button)
        self.preview = QCheckBox(tr("3D preview"))
        self.preview.setToolTip(tr("Show every cabinet of the project pulled apart in the 3D view (the model itself "
                                   "does not change)"))
        top.addWidget(self.preview)
        self.holes = QCheckBox(tr("Show the holes"))
        self.holes.setChecked(True)
        self.holes.setToolTip(tr("Draw the holes of the drilling plan on the parts, coloured by kind (the holes that "
                                 "meet in a joint share a colour)"))
        top.addWidget(self.holes)
        self.scope = NoWheelCombo()
        self.scope.addItem(tr("Selected cabinet"), "cabinet")
        self.scope.addItem(tr("All cabinets of the project"), "project")
        top.addWidget(fields.fit_contents(self.scope))
        self.pdf_button = QPushButton(tr("Save PDF"))
        self.pdf_button.setObjectName("primary")
        self.pdf_button.setToolTip(tr("One A4 page per cabinet: the exploded picture with numbered parts, the parts "
                                      "list with sizes and the assembly order"))
        self.pdf_button.clicked.connect(self.export_pdf)
        top.addWidget(self.pdf_button)
        layout.addLayout(top)
        headers = [tr("No"), tr("Part ID"), tr("Part"), tr("Size (L × W × T)"), tr("Material"), tr("Moves")]
        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._row_chosen)
        self.canvas = ExplodedCanvas()
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.table)
        split.addWidget(self.canvas)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        layout.addWidget(split, 1)
        row = QHBoxLayout()
        self.part_label = QLabel(tr("Choose a part in the list to move it its own way."))
        row.addWidget(self.part_label, 1)
        self.mode = Segmented()
        for key, text in MODE_TEXTS:
            self.mode.addItem(tr(text), key)
        self.mode.currentIndexChanged.connect(lambda *_: (self._mode_changed(), self._live()))
        row.addWidget(self.mode)
        self.values, self.value_labels = [], []
        for _ in range(3):
            label = QLabel("")
            box = NumberBox(-10000, 10000, 10, 1, "")
            self.value_labels.append(label)
            self.values.append(box)
            row.addWidget(label)
            row.addWidget(NumberField(box))
        self.part_button = QPushButton(tr("Apply to the part"))
        self.part_button.clicked.connect(self.apply_part)
        row.addWidget(self.part_button)
        layout.addLayout(row)
        layout.addWidget(hint_label(tr("Each cabinet is pulled apart from its own centre; X/Y/Z and the angle go along "
                                       "the cabinet's own axes and turn with it. The parts, holes and lists stay as "
                                       "they are: this is a picture of the cabinet.")))
        self._parts = []
        self._mode_changed()
        return tab

    # ------------------------------------------------------------------ the cabinet shown
    def _models(self) -> list[dict[str, Any]]:
        return [m for m in (self.app.project or {}).get("cabinets", []) if "error" not in m]

    def model(self) -> dict[str, Any] | None:
        models = self._models()
        chosen = next((m for m in models if m["name"] == self.app.selected), None)
        return chosen or (models[0] if models else None)

    @staticmethod
    def settings_of(model: dict[str, Any]) -> ExplodeSettings:
        return ExplodeSettings.read(model.get("explode", ""))

    def _parts_of(self, model: dict[str, Any]) -> list:
        return explode(Cabinet.of(model["parameters"]), self.settings_of(model), self.app.unit_id(model["name"]))

    def refresh(self) -> None:
        model = self.model()
        self.table.setRowCount(0)
        self._parts = []
        for widget in (self.factor_button, self.part_button, self.pdf_button, self.preview):
            widget.setEnabled(model is not None)
        if model is None:
            self.title.setText("")
            self.canvas.set_sheet(None)
            return
        try:
            self._parts = self._parts_of(model)
        except (TypeError, ValueError) as exc:
            self.title.setText(str(exc))
            return
        settings = self.settings_of(model)
        self.title.setText(tr("{cabinet} · {count} parts", cabinet=model.get("label", model["name"]),
                              count=len(self._parts)))
        self.factor.blockSignals(True)
        self.factor.setValue(settings.factor)
        self.factor.blockSignals(False)
        self.table.setRowCount(len(self._parts))
        for index, part in enumerate(self._parts):
            size = " × ".join(units.size(v) for v in part.size[:2]) + f" × {part.size[2]:g}"
            moves = tr("own way") if part.custom else tr("automatic")
            for column, text in enumerate((str(part.number), part.part_id, part.name, size, material_label(part.material),
                                              moves)):
                self.table.setItem(index, column, QTableWidgetItem(text))
        self._live()

    def _row_chosen(self) -> None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        part = self._parts[rows[0].row()] if rows and rows[0].row() < len(self._parts) else None
        if part is None:
            return
        self.part_label.setText(f"{part.number} · {part.name}")
        model = self.model()
        move = self.settings_of(model).parts.get(part.role) if model else None
        mode = move.mode if move is not None else "auto"
        self.mode.setCurrentIndex(self.mode.findData(mode))
        values = (move.x, move.y, move.z) if move is not None and mode == "xyz" else \
            (move.angle, move.elevation, move.distance) if move is not None and mode == "polar" else part.offset
        for box, value in zip(self.values, values):
            box.blockSignals(True)
            box.setValue(round(value, 1))
            box.blockSignals(False)
        self._mode_changed()
        self._live()

    def _mode_changed(self) -> None:
        mode = self.mode.currentData()
        labels = VALUE_LABELS.get(mode, ("", "", ""))
        for label, box, text in zip(self.value_labels, self.values, labels):
            label.setText(tr(text) if text not in ("X", "Y", "Z") else text)
            label.setVisible(mode != "auto")
            box.setVisible(mode != "auto")
            box.parentWidget().setVisible(mode != "auto")         # its −/+ field

    def chosen_part(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return self._parts[rows[0].row()] if rows and rows[0].row() < len(self._parts) else None

    def _typed_move(self) -> PartMove | None:
        """The move the row shows for the chosen part (None: automatic); a value out of range raises ValueError."""
        mode = self.mode.currentData()
        a, b, c = (box.value() for box in self.values)
        if mode == "xyz":
            return PartMove("xyz", a, b, c)
        if mode == "polar":
            return PartMove("polar", angle=a, elevation=b, distance=c)
        return None

    def pending_settings(self, model: dict[str, Any]) -> ExplodeSettings:
        """The cabinet's settings with what the tab shows now and is not applied yet (the factor, the chosen part)."""
        settings = self.settings_of(model)
        if model is not self.model():
            return settings
        settings = ExplodeSettings(self.factor.value(), settings.parts)
        part = self.chosen_part()
        if part is not None:
            try:
                settings = settings.with_part(part.role, self._typed_move())
            except ValueError:
                pass
        return settings

    def _sheet(self, model: dict[str, Any], settings: ExplodeSettings):
        from mobilya.ui.exploded_pdf import ExplodedSheet
        return ExplodedSheet.of(model, self.app.unit_id(model["name"]), settings, self.holes.isChecked())

    def _live(self) -> None:
        """The picture (and the 3D preview when it is on) follow the values at once."""
        model = self.model()
        if model is None:
            self.canvas.set_sheet(None)
            return
        part = self.chosen_part()
        try:
            self.canvas.set_sheet(self._sheet(model, self.pending_settings(model)), part.role if part else "")
        except (TypeError, ValueError):
            self.canvas.set_sheet(None)
        if self.preview.isChecked():
            self.show_preview(True, forward=False)

    # ------------------------------------------------------------------ changes (one Undo step each)
    def _store(self, model: dict[str, Any], settings: ExplodeSettings) -> bool:
        return self.app._dispatch("explode", {"document": self.app.document, "name": model["name"],
                                              "settings": settings.to_json()})

    def apply_factor(self) -> bool:
        model = self.model()
        if model is None:
            return False
        settings = self.settings_of(model)
        return self._store(model, ExplodeSettings(self.factor.value(), settings.parts))

    def apply_part(self) -> bool:
        model, part = self.model(), self.chosen_part()
        if model is None or part is None:
            self.app._message(tr("Choose a part in the list to move it its own way."), False)
            return False
        try:
            move = self._typed_move()
        except ValueError as exc:
            self.app._message(str(exc), False)
            return False
        return self._store(model, self.settings_of(model).with_part(part.role, move))

    # ------------------------------------------------------------------ the 3D view and the PDF
    def preview_data(self) -> list[dict[str, Any]]:
        """Every cabinet of the project pulled apart (the one in the tab as it shows now), for the view hook."""
        from mobilya.domain.fittings import fittings
        result = []
        for model in self._models():
            try:
                spec = Cabinet.of(model["parameters"])
                parts = explode(spec, self.pending_settings(model), self.app.unit_id(model["name"]))
            except (TypeError, ValueError):
                continue
            elevation = float(model.get("placement", {}).get("z", 0.0))
            offsets = fitting_offsets(spec, parts, elevation)
            holes = exploded_holes(spec, parts, elevation) if self.holes.isChecked() else []
            result.append({"name": model["name"], "placement": model.get("placement", {}), "parts": parts,
                           "spec": spec,        # November 2026: shaped and bent boards drawn as they are
                           "fittings": [(f, offsets.get(f.key, (0.0, 0.0, 0.0))) for f in fittings(spec, elevation)],
                           "holes": holes})
        return result

    def show_preview(self, on: bool, forward: bool = True) -> bool:
        """Draw (or take away) every cabinet pulled apart in FreeCAD's 3D view; on: the 3D view comes forward (the
        drawings and lists tab hides it). Says why when it cannot be drawn."""
        hook = self.app.view_hooks.get("exploded")
        if hook is None or not self.app.document:
            if on:
                self.app._message(tr("The 3D preview needs the project open in FreeCAD; the picture in this tab "
                                     "shows the exploded view meanwhile."), False)
            return False
        try:
            drawn = hook(self.app.document, self.preview_data() if on else None)
        except Exception as exc:  # noqa: BLE001 - the preview is a convenience; the tab works without it
            import logging
            logging.getLogger("mobilya").exception("The exploded preview failed")
            self.app._message(tr("The 3D preview could not be drawn: {reason}", reason=str(exc)), False)
            return False
        if on and drawn is False:
            self.app._message(tr("The 3D preview could not be drawn: the project has no 3D view."), False)
            return False
        if on and forward and self.app.view_hooks.get("show_3d") is not None:
            self.app.view_hooks["show_3d"]()
        return True

    def sheets(self) -> list:
        """The PDF's pages: what the tab shows (values not applied yet included)."""
        models = self._models() if self.scope.currentData() == "project" else [m for m in [self.model()] if m]
        return [self._sheet(m, self.pending_settings(m)) for m in models]

    def export_pdf(self) -> None:
        path = self.app._save_name(tr("Save exploded view as PDF"), tr("exploded_view"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_pdf_path(path)

    def export_pdf_path(self, path: Path) -> None:
        """Through the panel's own export (messages, errors, the "exported" signal), like the drawing PDF."""
        from mobilya.ui.exploded_pdf import write_exploded_pdf
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")

        def write() -> str:
            sheets = self.sheets()
            if not sheets:
                raise FurnitureError(tr("There is no cabinet to draw."))
            return write_exploded_pdf(sheets, path.resolve(), (self.app.project or {}).get("label", ""))
        self.app._offline_export(write, tr("Exploded view saved: {result}"), tr("Fix the values for the drawing: "))
