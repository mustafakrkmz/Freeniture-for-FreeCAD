"""Catalogues and units (stage F): the unit sizes are shown in, the material libraries, the hardware library.

Three tabs, each with a plain sentence on what it does:

- **Units**: millimetres (default), inches with fractions or with decimals. Only what people read and type
  changes; the model, the files and the CNC programs stay in millimetres.
- **Materials**: the board libraries per country (Turkey, Europe and international, North America) to add to the material
  lists, with their sheets and sources. Prices stay the user's (Cost tab).
- **Hardware**: every hinge and runner system (maker, series, article numbers, source and edition), the
  systems new cabinets start with, "use for every cabinet of the project" (one Undo step), and library files:
  import a supplier's file (nothing is replaced without asking), export your own, remove your own.

The dialog changes the user's catalogue only through its buttons (each saves at once, like the appliance
catalogue); the unit, the libraries and the defaults are taken when the dialog is closed with OK.
"""
from pathlib import Path
from typing import Any

from mobilya import i18n
from mobilya import units
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import hardware_library as hl
from mobilya.services.materials import kind_name, material_libraries
from mobilya.ui.fields import NoWheelCombo, ask
from mobilya.ui.qt import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QRadioButton, QTableWidget, QTableWidgetItem, QTabWidget, Qt, QVBoxLayout, QWidget,
)


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("hint")
    label.setWordWrap(True)
    return label


def _table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table.horizontalHeader().setStretchLastSection(True)
    return table


class CatalogueDialog(QDialog):
    def __init__(self, app: Any, parent: QWidget | None = None, only: str = ""):
        """``only="hardware"``: the hardware library alone (the settings centre has the unit and the material
        libraries on its own pages and opens this window from its hardware page)."""
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(tr("Hardware library") if only == "hardware" else tr("Catalogues and units"))
        self.resize(900, 600)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.unit_buttons: dict[str, QRadioButton] = {}
        self.library_boxes: dict[str, QCheckBox] = {}
        if only != "hardware":
            self.tabs.addTab(self._units_tab(), tr("Units"))
            self.tabs.addTab(self._materials_tab(), tr("Materials"))
        self.tabs.addTab(self._hardware_tab(), tr("Hardware"))
        self.tabs.tabBar().setVisible(self.tabs.count() > 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.rules_button = buttons.addButton(tr("Production rules…"), QDialogButtonBox.ButtonRole.ActionRole)
        self.rules_button.setToolTip(tr("Your production rules and rule sets (hinges, cam locks, joints)"))
        self.rules_button.clicked.connect(lambda: app.open_production_rules())
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("OK"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._fill_systems()

    # ------------------------------------------------------------------ units
    def _units_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(_hint(tr(
            "Sizes of cabinets and parts are shown and typed in this unit: in the panel, the cut list, the labels, "
            "the drawings, the report and the quote. Board and edge-band thicknesses, fittings and every hole stay "
            "in millimetres (they are sold and drilled by them); the model, the JSON data, the DXF and G-code files "
            "are always millimetres. You can always type a unit: 600 mm, 60 cm, 23 5/8 in.")))
        self.unit_group = QButtonGroup(self)
        for code in units.UNITS:
            button = QRadioButton(units.unit_name(code))
            button.setMinimumHeight(30)
            self.unit_group.addButton(button)
            self.unit_buttons[code] = button
            layout.addWidget(button)
        self.unit_buttons[units.unit()].setChecked(True)
        layout.addStretch()
        return tab

    def unit(self) -> str:
        return next((code for code, button in self.unit_buttons.items() if button.isChecked()), units.unit())

    # ------------------------------------------------------------------ materials
    def _materials_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(_hint(tr(
            "Add the board products of a country to the material lists, with the sheet sizes and thicknesses their "
            "makers give. The materials you have stay as they are; prices are always yours (Cost tab).")))
        chosen = set(self.app.catalog.libraries)
        row = QHBoxLayout()
        for library in material_libraries():
            box = QCheckBox(tr("{name} ({count} sheets)", name=tr(library.name), count=len(library.sheets)))
            box.setChecked(library.code in chosen)
            box.setToolTip(tr(library.note))
            box.toggled.connect(lambda _on, code=library.code: self._show_library(code))
            self.library_boxes[library.code] = box
            row.addWidget(box)
        row.addStretch()
        layout.addLayout(row)
        self.library_note = _hint("")
        layout.addWidget(self.library_note)
        self.sheet_table = _table([tr("Material"), tr("Thickness (mm)"), units.header(tr("Sheet size (mm)")),
                                   tr("Maker"), tr("Type"), tr("Source")])
        layout.addWidget(self.sheet_table, 1)
        first = next(iter(self.library_boxes), None)
        if first:
            self._show_library(next((c for c in self.library_boxes if c in chosen), first))
        return tab

    def _show_library(self, code: str) -> None:
        library = next(lib for lib in material_libraries() if lib.code == code)
        self.library_note.setText(tr(library.note) + "\n" + tr("Sources: {sources}",
                                                               sources="; ".join(s.text for s in library.sources)))
        self.sheet_table.setRowCount(len(library.sheets))
        for row, sheet in enumerate(library.sheets):
            cells = [sheet.material, i18n.number(sheet.thickness), units.sizes((sheet.length, sheet.width), " × "),
                     sheet.brand, kind_name(sheet.kind), sheet.source]
            for column, text in enumerate(cells):
                self.sheet_table.setItem(row, column, QTableWidgetItem(text))

    def libraries(self) -> list[str]:
        if not self.library_boxes:                  # the hardware library alone: the libraries stay
            return list(self.app.catalog.libraries)
        return [code for code, box in self.library_boxes.items() if box.isChecked()]

    # ------------------------------------------------------------------ hardware
    def _hardware_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(_hint(tr(
            "Hinges and drawer runners of the makers, with their article numbers and the catalogue each value comes "
            "from. Choose a system in a cabinet's steps (Doors, Drawers), here for new cabinets, or for every cabinet "
            "of the project at once. A supplier's library file adds its systems; your own are kept on this computer "
            "and an update never changes them.")))
        self.system_table = _table([tr("Type"), tr("Maker"), tr("Series"), tr("Article numbers"), tr("Source"),
                                    tr("Yours")])
        self.system_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.system_table.horizontalHeader().setStretchLastSection(False)
        self.system_table.itemSelectionChanged.connect(self._system_selected)
        layout.addWidget(self.system_table, 1)
        self.system_details = _hint("")
        self.system_details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.system_details)
        files = QHBoxLayout()
        self.import_button = QPushButton(tr("Import a library file…"))
        self.import_button.setToolTip(tr("A supplier's or another workshop's hardware library (.json)"))
        self.import_button.clicked.connect(self.import_file)
        self.export_button = QPushButton(tr("Export my systems…"))
        self.export_button.clicked.connect(self.export_file)
        self.remove_button = QPushButton(tr("Remove my system"))
        self.remove_button.setToolTip(tr("Only your own or changed systems; a changed shipped system goes back to "
                                         "the shipped values"))
        self.remove_button.clicked.connect(self.remove_selected)
        for button in (self.import_button, self.export_button, self.remove_button):
            files.addWidget(button)
        files.addStretch()
        layout.addLayout(files)
        defaults = QFormLayout()
        self.default_inputs = {"hinge": NoWheelCombo(), "runner": NoWheelCombo()}
        defaults.addRow(tr("Hinges for new cabinets"), self.default_inputs["hinge"])
        defaults.addRow(tr("Runners for new cabinets"), self.default_inputs["runner"])
        layout.addLayout(defaults)
        project_row = QHBoxLayout()
        self.project_button = QPushButton(tr("Use for every cabinet of the project"))
        self.project_button.setToolTip(tr("Drills every cabinet of the project for these hinges and runners; one "
                                          "Undo step"))
        self.project_button.clicked.connect(self.use_for_project)
        self.project_button.setEnabled(bool((self.app.project or {}).get("cabinets")) and self.app.cad is not None)
        project_row.addWidget(self.project_button)
        project_row.addStretch()
        layout.addLayout(project_row)
        return tab

    def _fill_systems(self, keep: str = "") -> None:
        catalog = self.app.catalog
        self._rows = hl.rows(catalog)
        self.system_table.setRowCount(len(self._rows))
        for row, item in enumerate(self._rows):
            cells = [hl.kind_name(item["kind"]), item["brand"], item["series"], ", ".join(item["articles"][:3])
                     + (" …" if len(item["articles"]) > 3 else ""), "; ".join(item["sources"][:1]),
                     tr("Yes") if item["own"] else ""]
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                cell.setData(Qt.ItemDataRole.UserRole, item["key"])
                self.system_table.setItem(row, column, cell)
            if item["key"] == keep:
                self.system_table.selectRow(row)
        for kind, combo in self.default_inputs.items():
            current = combo.currentData() if combo.count() else self.app.prefs.get(f"{kind}_system", "")
            combo.clear()
            combo.addItem(tr("Freeniture standard (no maker)"), "")
            for system in sorted(catalog.systems(kind), key=lambda s: (s.brand.casefold(), s.title.casefold())):
                combo.addItem(system.title, system.key)
            combo.setCurrentIndex(max(0, combo.findData(current)))
        self._system_selected()

    def selected_row(self) -> dict[str, Any] | None:
        rows = self.system_table.selectionModel().selectedRows() if self.system_table.selectionModel() else []
        return self._rows[rows[0].row()] if rows else None

    def _system_selected(self) -> None:
        item = self.selected_row()
        self.remove_button.setEnabled(bool(item and item["own"]))
        if item is None:
            self.system_details.setText(tr("Pick a system to see where its values come from."))
            return
        details = [item["title"], tr("Sources: {sources}", sources="; ".join(item["sources"]) or "–")]
        if item["note"]:
            details.append(item["note"])
        self.system_details.setText("\n".join(details))

    def defaults(self) -> dict[str, str]:
        return {kind: combo.currentData() or "" for kind, combo in self.default_inputs.items()}

    # --- library files ----------------------------------------------------------------------
    def import_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Import a library file…"), str(self.app.settings.output_dir),
                                              tr("Hardware library (*.json)"))
        if path:
            self.import_path(Path(path))

    def import_path(self, path: Path, replace_existing: bool | None = None) -> hl.ImportResult | None:
        """Read a library file into the catalogue; systems already there with other values only after asking."""
        try:
            library = hl.read_file(path)
            result = hl.import_library(self.app.catalog, library)
            if result.conflicts:
                if replace_existing is None:
                    replace_existing = ask(self, tr("Import a library file…"), tr(
                        "{count} system(s) of this file are already in your catalogue with other values: {keys}. "
                        "Replace them with the file's values?", count=len(result.conflicts),
                        keys=", ".join(result.conflicts)))
                if replace_existing:
                    result = hl.import_library(self.app.catalog, library, replace_existing=True)
            if result.added or result.replaced:
                self.app.set_catalog(result.catalog)
        except FurnitureError as exc:
            self.app._message(str(exc), False)
            return None
        self.app._message(tr("Library {name}: {summary}", name=library.name, summary=result.summary), True)
        self._fill_systems()
        return result

    def export_file(self) -> None:
        target = self.app.settings.output_dir / f"{tr('hardware_library')}.json"
        path, _ = QFileDialog.getSaveFileName(self, tr("Export my systems…"), str(target),
                                              tr("Hardware library (*.json)"))
        if path:
            self.export_path(Path(path))

    def export_path(self, path: Path) -> Path | None:
        try:
            written = hl.write_library(hl.library_of(self.app.catalog), path)
        except FurnitureError as exc:
            self.app._message(str(exc), False)
            return None
        self.app._message(tr("Hardware library saved: {path}", path=written), True)
        return written

    def remove_selected(self) -> None:
        item = self.selected_row()
        if item is None or not item["own"]:
            return
        if not ask(self, tr("Remove my system"), tr("Remove {system} from your catalogue? Cabinets drawn with it keep "
                                                    "their own copy.", system=item["title"]), danger=True):
            return
        self.app.set_catalog(self.app.catalog.without_system(item["kind"], item["key"]))
        self._fill_systems()

    def use_for_project(self) -> None:
        values = self.defaults()
        self.app.choose_hardware_for_project(values["hinge"], values["runner"])


__all__ = ["CatalogueDialog"]
