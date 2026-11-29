"""Send to production (October 2026; November 2026: every output, for one cabinet or the whole project).

A short window lists what goes into the folder, each with a line saying what it is (ticks remembered), the cabinet or
the whole project (the usual case in a workshop) and the folder a new production folder is made in. ``send`` writes
them through the exports the tabs of the drawings and lists already have, numbered in the order of the work (drawing,
assembly, report, cut list, sheet plan, banding, labels, drilling, holes, the CNC programs, then the fitter's and the
customer's files); the tabs' own choices (scopes) are given back afterwards. Nothing here computes an output itself.
"""
from datetime import datetime
from pathlib import Path
from typing import Any

from mobilya.i18n import tr
from mobilya.services.drilling_export import ascii_name
from mobilya.ui.qt import (
    QButtonGroup, QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QRadioButton, QVBoxLayout, QWidget,
)

PREF_ITEMS = "production_items"
PREF_SCOPE = "production_scope"
PREF_FOLDER = "production_folder"


def items(app: Any) -> list[tuple[str, str, str, bool]]:
    """(key, title, what it is, ticked at first) of every output, in the order of the work."""
    from mobilya.ui.output_summary import format_kinds
    return [
        ("drawing", tr("Drawing PDF"), tr("At a true scale: front, inside, side section, a 3D view and a sheet for "
                                          "every part"), True),
        ("assembly", tr("Assembly guide PDF"), tr("Step by step, with the hardware and the parts of each step"), True),
        ("exploded", tr("Exploded view PDF"), tr("The parts pulled apart and numbered"), False),
        ("report", tr("Production report PDF"), tr("Every list in one document: parts, sheet plan, banding, hardware "
                                                   "and cost"), True),
        ("cutlist", tr("Cut list CSV"), tr("For the panel saw or a cutting program, in the format of the Cut list "
                                           "tab"), True),
        ("sheetplan", tr("Sheet plan PDF"), tr("How the parts lie on the sheets for the saw, a page per sheet"), True),
        ("banding", tr("Edge-banding list CSV"), tr("Which edges get a band and how many metres of each"), True),
        ("labels", tr("Labels PDF"), tr("A label per part: ID, size, edge bands and barcode"), True),
        ("drilling", tr("Drilling plan PDF"), tr("A numbered hole drawing and table for every panel face"), True),
        ("holes", tr("Hole list CSV"), tr("Every hole as a list"), True),
        ("cnc", f"{tr('CNC programs')} ({format_kinds(app.cnc_formats())})",
         tr("In the formats ticked on the Holes tab: {kinds}", kinds=format_kinds(app.cnc_formats())), True),
        ("sheets", tr("Sheet programs and sheet pages"), tr("For a CNC router that cuts the parts out of the sheets: "
                                                            "an NC program per sheet and sheets.pdf for the operator"),
         "sheet" in app.cnc_formats()),
        ("installation", tr("Installation drawing PDF"), tr("For the fitter: the order of work and every wall with "
                                                            "its measurements"), True),
        ("quote", tr("Quote PDF"), tr("For the customer; it takes the next quote number"), False),
        ("step", tr("3D model (STEP)"), tr("For other CAD programs"), False),
        ("json", tr("Project data (JSON)"), tr("Every cabinet and part with its values, for other programs"), False),
    ]


def unavailable(app: Any, key: str) -> str:
    """Why an output cannot be made now ("" when it can)."""
    if key in ("cutlist", "step") and (app.cad is None or not app.document):
        return tr("needs the FreeCAD document")
    if key == "installation":
        kitchen = getattr(app, "kitchen", None)
        if kitchen is None or kitchen.room() is None:
            return tr("needs a room (Room tab)")
    return ""


def remembered(app: Any) -> set[str]:
    stored = app.prefs.get(PREF_ITEMS, None)
    if isinstance(stored, list):
        return {str(key) for key in stored}
    return {key for key, *_, ticked in items(app) if ticked}


# Each output's number in the folder: the order of the work, the same whatever is ticked.
NUMBERS = {"drawing": "01", "assembly": "02", "exploded": "03", "report": "04", "cutlist": "05", "sheetplan": "06",
           "banding": "07", "labels": "08", "drilling": "09", "holes": "10", "installation": "11", "quote": "12",
           "step": "13", "json": "14"}


def file_names() -> dict[str, tuple[str, str]]:
    """(stem, suffix) of each output's file."""
    return {"drawing": (tr("drawing"), ".pdf"), "assembly": (tr("assembly_guide"), ".pdf"),
            "exploded": (tr("exploded_view"), ".pdf"), "report": (tr("production_report"), ".pdf"),
            "cutlist": (tr("cut_list"), ".csv"), "sheetplan": (tr("sheet_plan"), ".pdf"),
            "banding": (tr("edge_banding"), ".csv"), "labels": (tr("labels"), ".pdf"),
            "drilling": (tr("drilling_plan"), ".pdf"), "holes": (tr("hole_list"), ".csv"),
            "installation": (tr("installation_drawing"), ".pdf"), "quote": (tr("quote"), ".pdf"),
            "step": (tr("model_3d"), ".step"), "json": (tr("project"), ".json")}


def path_of(folder: Path, key: str) -> Path:
    stem, suffix = file_names()[key]
    return folder / f"{NUMBERS[key]}_{ascii_name(stem)}{suffix}"


def _scopes(app: Any, scope: str) -> list[tuple[Any, str]]:
    """Every tab's scope box and its value for this send (the cabinet in the form, or the whole project)."""
    cabinet = scope == "cabinet"
    boxes = [(app.drawing_scope, "form" if cabinet else "project"), (app.drill_scope, "form" if cabinet else "project"),
             (app.cut_scope, "cabinet" if cabinet else "project")]
    production = getattr(app, "production", None)
    if production is not None:
        boxes += [(production.label_scope, "cabinet" if cabinet else "project"),
                  (production.band_scope, "cabinet" if cabinet else "project")]
    for name in ("assembly", "exploded"):
        controller = getattr(app, name, None)
        if controller is not None and hasattr(controller, "scope"):
            boxes.append((controller.scope, "cabinet" if cabinet else "project"))
    return boxes


def send(app: Any, folder: Path, keys: set[str], scope: str, model: dict | None) -> None:
    """Write the chosen outputs into ``folder`` (made already) through the tabs' own exports."""
    from mobilya.services.project import analyze
    from mobilya.ui.report import write_pdf
    boxes = _scopes(app, scope)
    kept = [(box, box.currentIndex()) for box, _ in boxes]
    for box, data in boxes:
        box.setCurrentIndex(max(box.findData(data), 0))
    project = app.project or {}
    analysis = app.analysis
    if scope == "cabinet" and model is not None:      # the cabinet with the bound parts placed in it, as its cut list
        from mobilya.services.bound import root_host
        bound = [m for m in project.get("bound", []) or [] if "error" not in m]
        hosted = [m for m in bound if root_host(bound, m) == model["name"]]
        analysis = analyze([model], app.catalog, [], app.project_code(), hosted)
    try:
        if "drawing" in keys:
            app.export_drawing_path(path_of(folder, "drawing"))
        if "assembly" in keys and getattr(app, "assembly", None) is not None:
            app.assembly.export_pdf_path(path_of(folder, "assembly"))
        if "exploded" in keys and getattr(app, "exploded", None) is not None:
            app.exploded.export_pdf_path(path_of(folder, "exploded"))
        if "report" in keys:
            if scope == "cabinet":
                report = path_of(folder, "report")
                data = {**project, "appliance_types": app.catalog.appliances}
                app._offline_export(lambda: write_pdf(analysis, data, report, app.draw_fronts.isChecked()),
                                    tr("Production report saved: {result}"), "")
            else:
                app.export_report_path(path_of(folder, "report"))
        if "cutlist" in keys and not unavailable(app, "cutlist"):
            app.export_path(path_of(folder, "cutlist"))
        if "sheetplan" in keys:
            app.export_sheet_plan_path(path_of(folder, "sheetplan"), analysis if scope == "cabinet" else None)
        if "banding" in keys and getattr(app, "production", None) is not None:
            app.production.export_banding_path(path_of(folder, "banding"))
        if "labels" in keys and getattr(app, "production", None) is not None:
            app.production.export_labels_path(path_of(folder, "labels"))
        if "drilling" in keys:
            app.export_drilling_pdf_path(path_of(folder, "drilling"))
        if "holes" in keys:
            app.export_hole_list_path(path_of(folder, "holes"))
        formats = tuple(app.cnc_formats()) if "cnc" in keys else ()
        if "sheets" in keys:
            formats = tuple(dict.fromkeys(formats + app.sheet_formats()))
        if formats:
            app.export_cnc_path(folder / "CNC", formats)
        if "installation" in keys and not unavailable(app, "installation"):
            app.kitchen.export_install_pdf_path(path_of(folder, "installation"))
        if "quote" in keys and getattr(app, "quote_panel", None) is not None:
            app.quote_panel.export_quote_path(path_of(folder, "quote"))
        if "step" in keys and not unavailable(app, "step"):
            app.export_step_path(path_of(folder, "step"))
        if "json" in keys and getattr(app, "production", None) is not None:
            app.production.export_json_path(path_of(folder, "json"))
    finally:
        for box, index in kept:
            box.setCurrentIndex(index)


def folder_name(app: Any, scope: str, model: dict | None) -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    parts = [ascii_name(tr("production")), app._project_stem()]
    if scope == "cabinet" and model is not None:
        parts.append(ascii_name(model.get("label") or model["name"]))
    return "_".join(parts + [stamp])


class SendDialog(QDialog):
    """What goes in, for what, and where; the ticks, the scope and the folder are remembered."""

    def __init__(self, app: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        from mobilya.ui.app import STYLE
        self.app = app
        self.setObjectName("mobilyaRoot")
        self.setStyleSheet(STYLE)
        self.setWindowTitle(tr("Send to production"))
        layout = QVBoxLayout(self)
        intro = QLabel(tr("Every file the workshop needs, in one new folder. Tick what goes in."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        model = app._selected_model()
        cabinets = [m for m in (app.project or {}).get("cabinets", []) if "error" not in m]
        scope_row = QHBoxLayout()
        self.scope_group = QButtonGroup(self)
        self.whole = QRadioButton(tr("The whole project ({count} cabinets)", count=len(cabinets)))
        self.cabinet = QRadioButton(tr("The selected cabinet: {name}", name=model.get("label") or model["name"])
                                    if model else tr("The selected cabinet (none selected)"))
        self.cabinet.setEnabled(model is not None)
        self.whole.setEnabled(bool(cabinets))
        for button in (self.whole, self.cabinet):
            self.scope_group.addButton(button)
            scope_row.addWidget(button)
        scope_row.addStretch(1)
        layout.addLayout(scope_row)
        wanted = app.prefs.get(PREF_SCOPE, "project")
        (self.cabinet if (wanted == "cabinet" and model is not None) or not cabinets else self.whole).setChecked(True)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        self.checks: dict[str, QCheckBox] = {}
        ticked = remembered(app)
        entries = items(app)
        half = (len(entries) + 1) // 2
        for index, (key, title, text, _) in enumerate(entries):
            reason = unavailable(app, key)
            box = QCheckBox(title + (f"  ({reason})" if reason else ""))
            box.setToolTip(text)
            box.setChecked(key in ticked and not reason)
            box.setEnabled(not reason)
            self.checks[key] = box
            grid.addWidget(box, index % half, index // half)
        layout.addLayout(grid)
        ticks = QHBoxLayout()
        every = QPushButton(tr("Tick all"))
        every.clicked.connect(lambda: self._tick(True))
        none = QPushButton(tr("Tick none"))
        none.clicked.connect(lambda: self._tick(False))
        ticks.addWidget(every)
        ticks.addWidget(none)
        ticks.addStretch(1)
        layout.addLayout(ticks)
        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel(tr("Folder")))
        self.folder = QLineEdit(str(app.prefs.get(PREF_FOLDER, "") or app.settings.output_dir))
        folder_row.addWidget(self.folder, 1)
        choose = QPushButton(tr("Choose…"))
        choose.clicked.connect(self._choose)
        folder_row.addWidget(choose)
        layout.addLayout(folder_row)
        self.hint = QLabel("")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        row = QHBoxLayout()
        row.addStretch(1)
        self.send_button = QPushButton(tr("Send to production"))
        self.send_button.setObjectName("primary")
        self.send_button.setDefault(True)
        self.send_button.clicked.connect(self.accept)
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        row.addWidget(self.send_button)
        row.addWidget(cancel)
        layout.addLayout(row)
        for box in self.checks.values():
            box.toggled.connect(self._changed)
        self.scope_group.buttonToggled.connect(lambda *_: self._changed())
        self._changed()

    def _tick(self, on: bool) -> None:
        for box in self.checks.values():
            if box.isEnabled():
                box.setChecked(on)

    def _choose(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Choose a folder"), self.folder.text())
        if folder:
            self.folder.setText(folder)

    def scope(self) -> str:
        return "cabinet" if self.cabinet.isChecked() else "project"

    def chosen(self) -> set[str]:
        return {key for key, box in self.checks.items() if box.isChecked() and box.isEnabled()}

    def _changed(self) -> None:
        count = len(self.chosen())
        model = self.app._selected_model()
        name = folder_name(self.app, self.scope(), model)
        self.hint.setText(tr("{count} outputs into a new folder: {name}", count=count, name=name))
        self.send_button.setEnabled(count > 0)

    def remember(self) -> None:
        prefs = self.app.prefs
        prefs.set(PREF_ITEMS, sorted(key for key, box in self.checks.items() if box.isChecked()))
        prefs.set(PREF_SCOPE, self.scope())
        prefs.set(PREF_FOLDER, self.folder.text().strip())


__all__ = ["SendDialog", "file_names", "folder_name", "items", "path_of", "remembered", "send", "unavailable"]
