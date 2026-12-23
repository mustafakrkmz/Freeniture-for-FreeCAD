"""The CNC programs on one simple screen (November 2026).

The owner could not find where the operator's sheet pages and the per-sheet programs came from: they were a tick among
eight on the Holes tab and a button called "CNC files (DXF)". This window says at a glance what will be made, for which
cabinets, for which machine (with "Change…"), where it goes, and has one main button. The rarer formats (second sides,
edge and horizontal programs, SVG pictures, the experimental woodWOP files) and the Cutter Manager stay, folded under
"More options". The ticks are the Holes tab's own (``app.cnc_checks``): both places always show the same choice.
"""
from datetime import datetime
from pathlib import Path
from typing import Any

from mobilya.i18n import tr
from mobilya.ui.qt import (
    QButtonGroup, QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton,
    QVBoxLayout, QWidget,
)

PREF_FOLDER = "cnc_folder"
MAIN = ("sheet", "sheet_dxf", "gcode", "dxf")
MORE = ("flip", "edge", "horizontal", "svg", "mpr")


def main_texts() -> dict[str, tuple[str, str]]:
    """(title, what it makes) of the three usual outputs."""
    return {"sheet": (tr("Sheet programs"), tr("one program per sheet (.nc) that drills and cuts the parts out, and "
                                               "the sheet pages PDF for the operator")),
            "sheet_dxf": (tr("DXF drawing per sheet"), tr("one drawing per sheet with every part in its place (outlines, "
                                                          "holes, grooves), for your own CAM program")),
            "gcode": (tr("Drilling programs per part"), tr("one program per large face of every part (.nc)")),
            "dxf": (tr("DXF drawings per part"), tr("one drawing per drilled face, for your own CAM program"))}


def more_texts() -> dict[str, str]:
    return {"flip": tr("Second sides (with the sheet programs: the other face of parts machined on both faces)"),
            "edge": tr("Edge programs (holes in the panel edges, vertical clamp)"),
            "horizontal": tr("Horizontal drilling (edge holes on a horizontal drilling unit)"),
            "svg": tr("SVG pictures of every face"),
            "mpr": tr("woodWOP MPR (Homag) — experimental, try it on the machine first")}


def machine_text(profile: Any) -> str:
    """The machine in one line: "Standard · GRBL 1.1 · mm · zero lower left"."""
    controllers = {"grbl": "GRBL 1.1", "linuxcnc": "LinuxCNC / Mach3", "fanuc": tr("ISO, FANUC style")}
    origins = {"bottom_left": tr("lower left"), "top_left": tr("upper left"), "bottom_right": tr("lower right"),
               "top_right": tr("upper right")}
    name = tr("Standard") if profile.name == "Standard" else profile.name
    return tr("{name} · {controller} · {units} · zero {origin}", name=name,
              controller=controllers.get(profile.dialect, profile.dialect), units=profile.units,
              origin=origins.get(profile.origin, profile.origin))


class CncDialog(QDialog):
    """What will be made, for what, for which machine, where; one main button. ``sheets`` ticks the sheet programs
    (from the Sheet plan tab); ``only`` ticks one output alone for this time (the Holes tab keeps its ticks)."""

    def __init__(self, app: Any, parent: QWidget | None = None, sheets: bool = False,
                 only: str = "") -> None:
        super().__init__(parent)
        from mobilya.ui.app import STYLE
        self.app = app
        self.only = only
        self.setObjectName("mobilyaRoot")
        self.setStyleSheet(STYLE)
        self.setWindowTitle(tr("CNC programs"))
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)

        layout.addWidget(self._heading(tr("1. What will be made")))
        self.checks: dict[str, QCheckBox] = {}
        for key, (title, text) in main_texts().items():
            box = QCheckBox(title)
            box.setStyleSheet("font-weight: 600;")
            box.setChecked(key == only if only else app.cnc_checks[key].isChecked() or (sheets and key == "sheet"))
            self.checks[key] = box
            layout.addWidget(box)
            hint = QLabel(text)                 # what it makes, under its tick
            hint.setObjectName("hint")
            hint.setWordWrap(True)
            hint.setContentsMargins(24, 0, 0, 4)
            layout.addWidget(hint)
        self.more_button = QPushButton(tr("More options ▸"))
        self.more_button.setObjectName("link")
        self.more_button.setFlat(True)
        self.more_button.setCheckable(True)
        self.more_button.toggled.connect(self._more)
        more_row = QHBoxLayout()
        more_row.addWidget(self.more_button)
        more_row.addStretch(1)
        layout.addLayout(more_row)
        self.more = QFrame()
        more = QVBoxLayout(self.more)
        more.setContentsMargins(18, 0, 0, 0)
        for key, text in more_texts().items():
            box = QCheckBox(text)
            box.setChecked(app.cnc_checks[key].isChecked() and not only)
            self.checks[key] = box
            more.addWidget(box)
        cutters = QPushButton(tr("Cutter Manager…"))
        cutters.setToolTip(tr("Every cutter with its picture; profile cutters from a DXF"))
        cutters.clicked.connect(app.edit_cutters)
        row = QHBoxLayout()
        row.addWidget(cutters)
        row.addStretch(1)
        more.addLayout(row)
        from mobilya.ui.qt import QSizePolicy
        self.more.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)   # never squeezed
        self.more.hide()
        layout.addWidget(self.more)

        layout.addWidget(self._heading(tr("2. For")))
        model = app._selected_model()
        cabinets = [m for m in (app.project or {}).get("cabinets", []) if "error" not in m]
        scope_row = QHBoxLayout()
        self.scope_group = QButtonGroup(self)
        self.whole = QRadioButton(tr("The whole project ({count} cabinets)", count=len(cabinets)))
        self.cabinet = QRadioButton(tr("The selected cabinet: {name}", name=model.get("label") or model["name"])
                                    if model else tr("The selected cabinet (none selected)"))
        self.cabinet.setEnabled(model is not None)
        for button in (self.whole, self.cabinet):
            self.scope_group.addButton(button)
            scope_row.addWidget(button)
        scope_row.addStretch(1)
        layout.addLayout(scope_row)
        cabinet_first = app.drill_scope.currentData() == "form" and model is not None and not sheets and not only
        (self.cabinet if cabinet_first else self.whole).setChecked(True)

        layout.addWidget(self._heading(tr("3. Machine")))
        machine_row = QHBoxLayout()
        self.machine = QLabel("")
        self.machine.setWordWrap(True)
        machine_row.addWidget(self.machine, 1)
        change = QPushButton(tr("Change…"))
        change.setToolTip(tr("Origin corner, units, controller, tools, feeds and how the parts are held on the sheet"))
        change.clicked.connect(self._change_machine)
        machine_row.addWidget(change)
        layout.addLayout(machine_row)

        layout.addWidget(self._heading(tr("4. Where")))
        folder_row = QHBoxLayout()
        self.folder = QLineEdit(str(app.prefs.get(PREF_FOLDER, "") or app.settings.output_dir))
        folder_row.addWidget(self.folder, 1)
        choose = QPushButton(tr("Choose…"))
        choose.clicked.connect(self._choose)
        folder_row.addWidget(choose)
        layout.addLayout(folder_row)

        self.summary = QLabel("")
        self.summary.setObjectName("hint")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.warning = QLabel(tr("⚠ Dry-run every program on your machine first (in the air)."))
        self.warning.setObjectName("warning")
        layout.addWidget(self.warning)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.make_button = QPushButton(tr("Make the CNC programs"))
        self.make_button.setObjectName("primary")
        self.make_button.setDefault(True)
        self.make_button.clicked.connect(self.accept)
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(self.make_button)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        for box in self.checks.values():
            box.toggled.connect(self._changed)
        self.scope_group.buttonToggled.connect(lambda *_: self._changed())
        if any(self.checks[key].isChecked() for key in MORE):
            self.more_button.setChecked(True)
        self._show_machine()
        self._changed()

    @staticmethod
    def _heading(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("font-weight: 650; margin-top: 6px;")
        return label

    def _more(self, on: bool) -> None:
        self.more.setVisible(on)
        self.more_button.setText(tr("More options ▾") if on else tr("More options ▸"))
        self.layout().activate()                         # the window grows by the options shown
        hint = self.sizeHint()
        self.resize(max(self.width(), hint.width()), max(self.height() if not on else 0, hint.height()))

    def _show_machine(self) -> None:
        self.machine.setText(machine_text(self.app.machine_profile))

    def _change_machine(self) -> None:
        self.app.edit_machine_profile()
        self._show_machine()

    def _choose(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Choose a folder for the CNC programs"), self.folder.text())
        if folder:
            self.folder.setText(folder)

    def formats(self) -> tuple[str, ...]:
        chosen = {key for key, box in self.checks.items() if box.isChecked()}
        if "sheet" not in chosen:
            chosen.discard("flip")              # second sides belong to the sheet programs
        from mobilya.services.drilling_export import FORMATS
        return tuple(key for key in FORMATS if key in chosen)

    def scope(self) -> str:
        return "form" if self.cabinet.isChecked() else "project"

    def target(self) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return Path(self.folder.text().strip() or str(self.app.settings.output_dir)) / \
            f"CNC_{self.app._project_stem()}_{stamp}"

    def _changed(self) -> None:
        from mobilya.ui.output_summary import format_items
        formats = self.formats()
        self.checks["flip"].setEnabled(self.checks["sheet"].isChecked())
        self.make_button.setEnabled(bool(formats))
        self.warning.setVisible(bool({"gcode", "sheet", "edge", "horizontal", "flip", "mpr"} & set(formats)))
        if not formats:
            self.summary.setText(tr("Tick at least one output."))
            return
        # what is ticked is seen above; the folder's name and what every folder also holds
        self.summary.setText(tr("A new folder (CNC_project_date) with:") + " " + format_items(formats)[-1])

    def apply(self) -> None:
        """The choices back to the Holes tab (its ticks and scope) and the folder remembered."""
        for key, box in self.checks.items() if not self.only else ():
            self.app.cnc_checks[key].setChecked(box.isChecked())
        scope = self.app.drill_scope
        scope.setCurrentIndex(max(scope.findData(self.scope()), 0))
        self.app.prefs.set(PREF_FOLDER, self.folder.text().strip())


__all__ = ["CncDialog", "machine_text", "main_texts", "more_texts"]
