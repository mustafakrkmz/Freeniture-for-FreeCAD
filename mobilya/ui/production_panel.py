"""The "Production" tab of the outputs (stage E): part IDs, edge-banding list and later outputs.

``ProductionController`` belongs to ``MobilyaApp`` like ``SolidController``: it adds one tab with
short sections, each explained in plain words, and shows an option only where it matters. Model
changes (the project code is stored in the FreeCAD document) go through the app's ``_dispatch``;
every export is computed from the domain model and never overwrites a file.
"""
import logging
from pathlib import Path
from typing import Any

from mobilya import i18n
from mobilya.domain.production import DEFAULT_PROJECT_CODE, MAX_PROJECT_CODE, clean_project_code, compact_ids
from mobilya.domain.solid.stock import stock_rows
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.cutlist import (
    CutlistRow, band_rows, band_summary, export_band_csv, from_model, group_rows, spec_rows,
)
from mobilya.services.labels import (
    DEFAULT_LAYOUT, LAYOUTS, Label, LabelDesign, LabelLayout, LabelOptions, cabinet_labels, custom_layout,
    solid_labels,
)
from mobilya.ui.fields import NoWheelCombo, NumberBox, NumberField, fit_contents
from mobilya.ui.labels_pdf import label_image, write_labels_pdf
from mobilya.ui.qt import (
    QAbstractItemView, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QObject, QPixmap, QPushButton, QScrollArea, QSpinBox, Qt, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

LOG = logging.getLogger("mobilya")


def success_texts() -> dict[str, str]:
    return {"project_code": tr("Project code saved in the project file."),
            "import_json": tr("Project imported into a new document: {path}"),
            "techdraw": tr("TechDraw page created: {path}. Edit it in FreeCAD and export it with FreeCAD's own PDF, "
                           "SVG or DXF export.")}


def _number(value: float) -> str:
    return i18n.number(value)


def section(title: str, help_text: str) -> tuple[QFrame, QVBoxLayout]:
    """A titled block with a one-line explanation, used for every production output."""
    frame = QFrame()
    frame.setObjectName("sectionBody")
    layout = QVBoxLayout(frame)
    heading = QLabel(title)
    heading.setStyleSheet("font-weight: 650; font-size: 10.5pt;")
    layout.addWidget(heading)
    hint = QLabel(help_text)
    hint.setObjectName("hint")
    hint.setWordWrap(True)
    layout.addWidget(hint)
    return frame, layout


def table(headers: list[str], stretch: int = 1) -> QTableWidget:
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setAlternatingRowColors(True)
    widget.verticalHeader().setVisible(False)
    header = widget.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return widget


def fill(widget: QTableWidget, rows: list[list[str]], numeric: set[int] = frozenset()) -> None:
    widget.setRowCount(len(rows))
    for index, cells in enumerate(rows):
        for column, text in enumerate(cells):
            item = QTableWidgetItem(text)
            if column in numeric:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            widget.setItem(index, column, item)


def band_headers() -> list[str]:
    return [tr("Part ID"), tr("Part"), tr("Cabinet"), tr("Qty"), tr("Finished size"), tr("Banded edges"),
            tr("Band"), tr("Metres")]


class ProductionController(QObject):
    def __init__(self, app: Any) -> None:
        super().__init__()
        self.app = app
        self.tab = self._build_tab()
        app.tabs.addTab(self.tab, tr("Production"))
        # The form may have changed while another tab was shown (the "cabinet in the form" labels).
        app.tabs.currentChanged.connect(lambda index: self.refresh() if app.tabs.widget(index) is self.tab else None)
        self.refresh()

    # ------------------------------------------------------------------ layout
    def _build_tab(self) -> QWidget:
        content = QWidget()
        self.layout = QVBoxLayout(content)
        self.layout.addWidget(self._build_ids())
        self.layout.addWidget(self._build_banding())
        self.layout.addWidget(self._build_labels())
        self.layout.addWidget(self._build_techdraw())
        self.layout.addWidget(self._build_json())
        self.layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        return scroll

    def _build_ids(self) -> QWidget:
        frame, layout = section(tr("Part IDs"), tr(
            "Every part gets a short ID such as M1-D3-07: the project code, the cabinet (D) or solid-wood piece (S) "
            "number and the part number. The same ID is printed on the cut list, the labels, the CNC files, the "
            "drilling plan and the drawings, so a part can always be found again. IDs never change when you add, "
            "delete or rename other cabinets."))
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Project code")))
        self.code_input = QLineEdit()
        self.code_input.setMaxLength(MAX_PROJECT_CODE)
        self.code_input.setPlaceholderText(DEFAULT_PROJECT_CODE)
        self.code_input.setMaximumWidth(120)
        self.code_input.setToolTip(tr("Letters and digits, at most {count}; stored in the project file.",
                                      count=MAX_PROJECT_CODE))
        self.code_input.editingFinished.connect(self._code_edited)
        row.addWidget(self.code_input)
        self.code_example = QLabel("")
        self.code_example.setObjectName("hint")
        row.addWidget(self.code_example, 1)
        layout.addLayout(row)
        return frame

    def _build_banding(self) -> QWidget:
        frame, layout = section(tr("Edge banding"), tr(
            "What the edge bander needs: which edges of each part get a band and how many metres of each band type "
            "to prepare. L1 is the front (visible) long edge, L2 the other long edge, W1 and W2 the ends."))
        row = QHBoxLayout()
        self.band_scope = NoWheelCombo()
        self.band_scope.addItem(tr("Whole project"), "project")
        self.band_scope.addItem(tr("Selected cabinet"), "cabinet")
        self.band_scope.currentIndexChanged.connect(lambda *_: self.refresh())
        row.addWidget(QLabel(tr("Scope")))
        row.addWidget(fit_contents(self.band_scope))     # quality round (U9)
        row.addStretch()
        self.band_button = QPushButton(tr("Edge-banding list CSV"))
        self.band_button.clicked.connect(self.export_banding)
        row.addWidget(self.band_button)
        layout.addLayout(row)
        self.band_table = table(band_headers())
        self.band_table.setMinimumHeight(120)
        layout.addWidget(self.band_table)
        self.band_totals = QLabel("")
        self.band_totals.setWordWrap(True)
        layout.addWidget(self.band_totals)
        return frame

    # ------------------------------------------------------------------ state
    def controls(self) -> None:
        idle = not self.app._busy
        self.code_input.setEnabled(idle)
        self.band_button.setEnabled(idle and self.band_table.rowCount() > 0)
        self.labels_button.setEnabled(idle and self._label_count > 0)
        ready = idle and self.app.cad is not None and self.app.document is not None
        self.page_buttons["cabinet"].setEnabled(ready and self.app.selected is not None)
        self.page_buttons["solid"].setEnabled(ready and getattr(self.app.solid, "selected", None) is not None)
        self.json_import_button.setEnabled(idle and self.app.cad is not None)
        self.json_export_button.setEnabled(idle and bool(self.app.project and (
            self.app.project.get("cabinets") or self.app.project.get("solids"))))
        self.page_buttons["project"].setEnabled(ready and bool(self.app.project and (
            self.app.project.get("cabinets") or self.app.project.get("solids"))))

    def on_result(self, result: dict[str, Any]) -> None:
        self._show_code()

    def _show_code(self) -> None:
        code = self.app.project_code()
        if not self.code_input.hasFocus():
            self.code_input.setText(code)
        self.code_example.setText(tr("e.g. {example}", example=f"{code}-D1-01, {code}-D1-501, {code}-S1-01"))

    def _code_edited(self) -> None:
        code = clean_project_code(self.code_input.text())
        self.code_input.setText(code)
        if code == self.app.project_code():
            return
        if self.app.document and self.app.cad is not None:
            self.app._dispatch("project_code", {**self.app._context(), "code": code})
        else:
            self.app._offline_code = code
            self.app._refresh_analysis()
        self._show_code()

    # ------------------------------------------------------------------ edge banding
    def cut_rows(self, scope: str) -> list[CutlistRow]:
        if scope == "project":
            return list(self.app.analysis.rows) if self.app.analysis else []
        model = self.app._selected_model()
        return from_model(model, self.app.unit_id(model["name"])) + self.app.hosted_rows(model) if model else []

    def _band_rows(self) -> list[CutlistRow]:
        try:
            return group_rows(self.cut_rows(self.band_scope.currentData()))
        except (ValueError, RuntimeError):
            LOG.exception("Edge-banding list failed")
            return []

    def refresh(self) -> None:
        self._show_code()
        self._refresh_labels()
        rows = self._band_rows()
        fill(self.band_table, [[compact_ids(r.part_id), r.part_name, r.cabinet, str(r.quantity),
                                f"{_number(r.length)} × {_number(r.width)}", r.edges, i18n.decimals(r.band_type),
                                i18n.number(r.metres, ".2f")] for r in band_rows(rows)], {3, 7})
        totals = band_summary(rows)
        self.band_totals.setText("\n".join(
            tr("{band} {material}: {metres} m on {edges} edges · prepare {order} m (+10% for trimming)",
               band=i18n.decimals(t.band_type), material=t.material, metres=f"{t.metres:.2f}", edges=t.edges,
               order=f"{t.to_order:.2f}") for t in totals) or tr("No part has an edge band."))
        self.controls()

    def export_banding(self) -> None:
        path = self.app._save_name(tr("Edge-banding list CSV"), tr("edge_banding"), ".csv", "CSV (*.csv)")
        if path:
            self.export_banding_path(path)

    def export_banding_path(self, path: Path) -> None:
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")
        self.app._offline_export(lambda: export_band_csv(self._band_rows(), path.resolve()),
                                 tr("Edge-banding list saved: {result}"), "")

    # ------------------------------------------------------------------ labels (stage E2)
    def _build_labels(self) -> QWidget:
        frame, layout = section(tr("Labels"), tr(
            "One label per part to stick on it after cutting: part ID, name, size, material, which edges get a band, "
            "the grain direction and the number of holes, with a barcode and a QR code any phone or scanner reads. "
            "Print on A4 label sheets or on a roll label printer."))
        self._label_count = 0
        prefs = self.app.prefs
        form = QFormLayout()
        self.label_scope = NoWheelCombo()
        self.label_scope.addItem(tr("All parts of the project"), "project")
        self.label_scope.addItem(tr("Cabinet in the form"), "cabinet")
        self.label_scope.addItem(tr("Solid-wood piece in the form"), "piece")
        self.label_scope.addItem(tr("Only one material"), "material")
        self.label_scope.currentIndexChanged.connect(lambda *_: self._labels_changed())
        form.addRow(tr("Which parts"), self.label_scope)
        self.label_material = NoWheelCombo()
        self.label_material.currentIndexChanged.connect(lambda *_: self._labels_changed())
        self.material_row = QLabel(tr("Material"))
        form.addRow(self.material_row, self.label_material)
        self.label_layout = NoWheelCombo()
        for key, preset in LAYOUTS.items():
            self.label_layout.addItem(preset.title, key)
        self.label_layout.addItem(tr("Custom A4 sheet…"), "custom")
        self.label_layout.setCurrentIndex(max(0, self.label_layout.findData(prefs.get("label_layout", DEFAULT_LAYOUT))))
        self.label_layout.currentIndexChanged.connect(lambda *_: self._labels_changed(remember=True))
        form.addRow(tr("Label size"), self.label_layout)
        layout.addLayout(form)

        self.custom_box = QWidget()
        grid = QGridLayout(self.custom_box)
        grid.setContentsMargins(0, 0, 0, 0)
        saved = prefs.get("label_custom", {})
        self.custom_inputs: dict[str, Any] = {}
        specs = (("columns", tr("Columns"), 1, 10, 1, 0, ""), ("rows", tr("Rows"), 1, 20, 1, 0, ""),
                 ("left", tr("Left margin"), 0, 50, 0.5, 2, " mm"), ("right", tr("Right margin"), 0, 50, 0.5, 2, " mm"),
                 ("top", tr("Top margin"), 0, 50, 0.5, 2, " mm"), ("bottom", tr("Bottom margin"), 0, 50, 0.5, 2, " mm"),
                 ("gap_x", tr("Gap between columns"), 0, 20, 0.5, 2, " mm"),
                 ("gap_y", tr("Gap between rows"), 0, 20, 0.5, 2, " mm"))
        defaults = {"columns": 3, "rows": 7, "left": 7.25, "right": 7.17, "top": 15.15, "bottom": 15.15,
                    "gap_x": 2.54, "gap_y": 0.0}
        for index, (key, text, low, high, step, decimals, suffix) in enumerate(specs):
            box = NumberBox(low, high, step, decimals, suffix)
            value = saved.get(key, defaults[key])
            box.setValue(float(value) if isinstance(value, (int, float)) else defaults[key])
            box.valueChanged.connect(lambda *_: self._labels_changed(remember=True))
            self.custom_inputs[key] = box
            grid.addWidget(QLabel(text), index // 2, (index % 2) * 2)
            grid.addWidget(NumberField(box), index // 2, (index % 2) * 2 + 1)
        layout.addWidget(self.custom_box)

        options = QFormLayout()
        self.skip_input = QSpinBox()
        self.skip_input.setRange(1, 200)
        self.skip_input.setToolTip(tr("On a sheet that was partly used, start at this label (counted row by row)."))
        self.skip_input.valueChanged.connect(lambda *_: self._labels_changed())
        self.skip_label = QLabel(tr("Start at label"))
        options.addRow(self.skip_label, self.skip_input)
        self.company_input = QLineEdit(prefs.get("label_company", ""))
        self.company_input.setPlaceholderText(tr("optional"))
        self.company_input.editingFinished.connect(lambda: self._labels_changed(remember=True))
        options.addRow(tr("Company name"), self.company_input)
        logo_row = QHBoxLayout()
        self.logo_path = prefs.get("label_logo", "")
        self.logo_label = QLabel("")
        self.logo_label.setObjectName("hint")
        logo_row.addWidget(self.logo_label, 1)
        choose = QPushButton(tr("Choose…"))
        choose.clicked.connect(self.choose_logo)
        clear = QPushButton(tr("Remove"))
        clear.clicked.connect(lambda: self.set_logo(""))
        logo_row.addWidget(choose)
        logo_row.addWidget(clear)
        options.addRow(tr("Logo"), logo_row)
        layout.addLayout(options)

        preview_row = QHBoxLayout()
        self.label_preview = QLabel()
        self.label_preview.setMinimumHeight(120)
        preview_row.addWidget(self.label_preview)
        self.design_button = QPushButton(tr("Label fields…"))
        self.design_button.setToolTip(tr("Choose which lines the label shows, their order and size; kept for next "
                                         "time"))
        self.design_button.clicked.connect(self.edit_label_design)
        preview_row.addWidget(self.design_button, 0, Qt.AlignmentFlag.AlignTop)
        preview_row.addStretch()
        layout.addLayout(preview_row)
        action_row = QHBoxLayout()
        self.label_summary = QLabel("")
        self.label_summary.setWordWrap(True)
        action_row.addWidget(self.label_summary, 1)
        self.labels_button = QPushButton(tr("Labels PDF"))
        self.labels_button.setObjectName("primary")
        self.labels_button.clicked.connect(self.export_labels)
        action_row.addWidget(self.labels_button)
        layout.addLayout(action_row)
        self._show_logo()
        return frame

    def layout_choice(self) -> LabelLayout:
        key = self.label_layout.currentData()
        if key != "custom":
            return LAYOUTS[key]
        values = {name: box.value() for name, box in self.custom_inputs.items()}
        return custom_layout(int(values["columns"]), int(values["rows"]), values["left"], values["top"],
                             values["right"], values["bottom"], values["gap_x"], values["gap_y"])

    def label_options(self) -> LabelOptions:
        layout = self.layout_choice()
        skip = 0 if layout.roll else min(self.skip_input.value() - 1, layout.per_page - 1)
        return LabelOptions(layout, self.company_input.text().strip(), self.logo_path, skip, self.label_design)

    @property
    def label_design(self) -> LabelDesign:
        """E+: the user's saved label fields (the standard label until changed)."""
        return LabelDesign.from_json(self.app.prefs.get("label_design", {}))

    def set_label_design(self, design: LabelDesign) -> None:
        self.app.prefs.set("label_design", design.to_json())
        self._refresh_labels()

    def edit_label_design(self) -> None:
        from mobilya.ui.label_design_dialog import LabelDesignDialog
        try:
            options = self.label_options()
            labels = self.labels()
        except (FurnitureError, ValueError):
            options, labels = LabelOptions(design=self.label_design), []
        dialog = LabelDesignDialog(self.label_design, options, labels[0] if labels else None,
                                   self.app._dialog_parent())
        run = getattr(dialog, "exec", None) or dialog.exec_      # PySide2 (FreeCAD 1.0) has only exec_()
        if run():
            self.set_label_design(dialog.design)

    def _project_name(self) -> str:
        return (self.app.project or {}).get("label") or tr("Furniture project")

    def _solid_rows(self, scope: str) -> list:
        try:
            sheets = self.app.solid.sheets("form" if scope == "piece" else "project")
        except ValueError:
            return []
        return [row for sheet in sheets for row in stock_rows(sheet.spec, sheet.label, sheet.code)]

    def labels(self) -> list[Label]:
        """The labels of the chosen parts, in cut-list order."""
        scope = self.label_scope.currentData()
        project = self._project_name()
        if scope == "piece":
            return solid_labels(self._solid_rows(scope), project)
        if scope == "cabinet":
            model = self.app._selected_model()
            if model is not None:       # the cabinet with the bound parts placed in it, as on its cut list
                rows = from_model(model, self.app.unit_id(model["name"])) + self.app.hosted_rows(model)
            else:
                rows = spec_rows(self.app._spec(), self.app._label(), self.app.form_unit_id())
            return cabinet_labels(rows, project, self.app.catalog.edge_bands)
        rows = list(self.app.analysis.rows) if self.app.analysis else []
        labels = cabinet_labels(rows, project, self.app.catalog.edge_bands) + \
            solid_labels(self._solid_rows("project"), project)
        if scope == "material":
            wanted = self.label_material.currentData()
            labels = [label for label in labels if label.material == wanted]
        return labels

    def _labels_changed(self, remember: bool = False) -> None:
        if remember:
            prefs = self.app.prefs
            prefs.set("label_layout", self.label_layout.currentData())
            prefs.set("label_custom", {name: box.value() for name, box in self.custom_inputs.items()})
            prefs.set("label_company", self.company_input.text().strip())
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        if not hasattr(self, "labels_button"):
            return
        scope = self.label_scope.currentData()
        self.custom_box.setVisible(self.label_layout.currentData() == "custom")
        self.material_row.setVisible(scope == "material")
        self.label_material.setVisible(scope == "material")
        if scope == "material":
            self._fill_materials()
        try:
            options = self.label_options()
            labels = self.labels()
        except (FurnitureError, ValueError) as exc:
            self._label_count = 0
            self.label_summary.setText("⚠ " + str(exc))
            self.label_preview.clear()
            self.controls()
            return
        roll = options.layout.roll
        self.skip_input.setVisible(not roll)
        self.skip_label.setVisible(not roll)
        self.skip_input.setMaximum(options.layout.per_page)
        self._label_count = len(labels)
        if labels:
            self.label_summary.setText(tr("{count} labels · {pages} pages · {layout}", count=len(labels),
                                          pages=options.pages(len(labels)), layout=options.layout.title))
            self.label_preview.setPixmap(QPixmap.fromImage(label_image(labels[0], options, 4.0)))
        else:
            self.label_summary.setText(tr("There are no parts to label."))
            self.label_preview.clear()
        self.controls()

    def _fill_materials(self) -> None:
        current = self.label_material.currentData()
        rows = list(self.app.analysis.rows) if self.app.analysis else []
        names = sorted({row.material for row in rows} | {row.species for row in self._solid_rows("project")},
                       key=str.casefold)
        self.label_material.blockSignals(True)
        self.label_material.clear()
        for name in names:
            self.label_material.addItem(name, name)
        self.label_material.setCurrentIndex(max(0, self.label_material.findData(current)))
        self.label_material.blockSignals(False)

    def choose_logo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self.app._dialog_parent(), tr("Choose a logo"), "",
                                              tr("Images (*.png *.jpg *.jpeg)"))
        if path:
            self.set_logo(path)

    def set_logo(self, path: str) -> None:
        self.logo_path = path
        self.app.prefs.set("label_logo", path)
        self._show_logo()
        self._refresh_labels()

    def _show_logo(self) -> None:
        self.logo_label.setText(Path(self.logo_path).name if self.logo_path else tr("none"))

    def export_labels(self) -> None:
        path = self.app._save_name(tr("Labels PDF"), tr("labels"), ".pdf", "PDF (*.pdf)")
        if path:
            self.export_labels_path(path)

    def export_labels_path(self, path: Path) -> None:
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")

        def write() -> str:
            return write_labels_pdf(self.labels(), path.resolve(), self.label_options(), self._project_name())
        self.app._offline_export(write, tr("Labels saved: {result}"), tr("Fix the label settings: "))

    # ------------------------------------------------------------------ TechDraw pages (stage E5)
    def _build_techdraw(self) -> QWidget:
        frame, layout = section(tr("FreeCAD drawing pages (TechDraw)"), tr(
            "Makes a native FreeCAD drawing page: front, top and side views at a standard scale, the overall "
            "dimensions and a title block filled from the project. Add or move dimensions in TechDraw as you like "
            "and export the page with FreeCAD's own PDF, SVG or DXF export. The quick PDF drawing in the Drawing tab "
            "needs no TechDraw."))
        row = QHBoxLayout()
        self.page_buttons: dict[str, QPushButton] = {}
        for kind, text in (("cabinet", tr("Selected cabinet")), ("solid", tr("Selected solid-wood piece")),
                           ("project", tr("Whole project"))):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, k=kind: self.create_page(k))
            self.page_buttons[kind] = button
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        self.techdraw_note = QLabel("")
        self.techdraw_note.setObjectName("hint")
        self.techdraw_note.setWordWrap(True)
        layout.addWidget(self.techdraw_note)
        if self.app.cad is not None and not _techdraw_available():
            self.techdraw_note.setText(tr("TechDraw is not available in this FreeCAD; use the drawing PDF instead."))
        return frame

    def create_page(self, kind: str) -> bool:
        app = self.app
        if kind == "cabinet":
            target, code = app.selected, app.unit_id(app.selected)
        elif kind == "solid":
            target = getattr(app.solid, "selected", None)
            code = app.solid.unit_id(target)
        else:
            target, code = None, app.project_code()
        return app._dispatch("techdraw", {**app._context(), "drawing": kind, "target": target,
                                          "project": (app.project or {}).get("label", ""), "code": code,
                                          "author": app.prefs.get("label_company", "")})

    # ------------------------------------------------------------------ open project data (stage E6)
    def _build_json(self) -> QWidget:
        frame, layout = section(tr("Project files"), tr(
            "The whole project as files: the production report (every part, list and drawing in one PDF), the 3D "
            "model as STEP for other CAD programs, and the open project data (JSON): every cabinet and piece with its "
            "parameters, every part with its ID, sizes, material, edge bands, grain, holes and grooves, the worktops, "
            "hardware and costs. Other programs can read it (the format is described in project.schema.json), and "
            "Freeniture can rebuild the project from it in a new document with the same part IDs."))
        row = QHBoxLayout()
        row.addWidget(self.app.report_button)
        row.addWidget(self.app.step_button)
        row.addStretch()
        layout.addLayout(row)
        row = QHBoxLayout()
        self.json_export_button = QPushButton(tr("Export project JSON"))
        self.json_export_button.clicked.connect(self.export_json)
        self.json_import_button = QPushButton(tr("Import project JSON…"))
        self.json_import_button.setToolTip(tr("Rebuilds the project in a new FreeCAD document; the open project is "
                                              "not changed."))
        self.json_import_button.clicked.connect(self.import_json)
        row.addWidget(self.json_export_button)
        row.addWidget(self.json_import_button)
        row.addStretch()
        layout.addLayout(row)
        return frame

    def project_data(self) -> dict[str, Any]:
        from mobilya.services.project_json import export_data, labour_data, quote_data
        app = self.app
        project = app.project or {}
        if not project.get("cabinets") and not project.get("solids"):
            raise FurnitureError(tr("Create or open a project with at least one cabinet or piece first."))
        quote = getattr(app, "quote_panel", None)
        data = export_data({**project, "code": app.project_code()}, app.analysis, app.catalog,
                           project.get("solids", []),
                           labour_data(quote.lines) if quote is not None else None,
                           quote_data(quote.quote) if quote is not None and quote.quote is not None else None)
        return data

    def export_json(self) -> None:
        path = self.app._save_name(tr("Export project JSON"), tr("project"), ".json", "JSON (*.json)")
        if path:
            self.export_json_path(path)

    def export_json_path(self, path: Path) -> None:
        from mobilya.services.project_json import write_json
        if path.suffix.lower() != ".json":
            path = path.with_suffix(".json")
        self.app._offline_export(lambda: write_json(self.project_data(), path.resolve()),
                                 tr("Project data saved: {result}"), "")

    def import_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self.app._dialog_parent(), tr("Import project JSON…"),
                                              str(self.app.settings.output_dir), "JSON (*.json)")
        if path:
            self.import_json_path(Path(path))

    def import_json_path(self, path: Path) -> bool:
        return self.app._dispatch("import_json", {"path": str(path.resolve())})

def _techdraw_available() -> bool:
    try:
        from mobilya.cad.techdraw import available
    except ImportError:   # pragma: no cover
        return False
    return available()
