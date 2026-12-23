"""What an export wrote, said plainly (November 2026).

The CNC programs and "Send to production" write a folder of files; the owner could not tell what was in it nor find it
again. ``format_items`` says beforehand what each CNC format writes (on the button's tooltip and the dialogs),
``describe_folder`` says afterwards what a folder holds, file by kind, and ``ExportSummary`` shows it in a small window
with "Open folder". The window is not modal: the work goes on while it is open.
"""
from pathlib import Path
from typing import Any, Callable, Iterable

from mobilya.i18n import tr
from mobilya.ui.qt import (
    QDesktopServices, QDialog, QHBoxLayout, QLabel, QListWidget, QPushButton, Qt, QUrl, QVBoxLayout, QWidget,
)

# The CNC formats in the order of the Holes tab, each with its short name on the button.
FORMAT_ORDER = ("gcode", "sheet", "flip", "dxf", "sheet_dxf", "svg", "edge", "horizontal", "mpr")


def format_names() -> dict[str, str]:
    """Short names of the formats for the button: "CNC programs (NC, sheets, DXF)…"."""
    return {"gcode": tr("NC"), "sheet": tr("sheets"), "flip": tr("second sides"), "dxf": "DXF", "svg": "SVG",
            "sheet_dxf": tr("sheet DXF"),
            "edge": tr("edges"), "horizontal": tr("horizontal"), "mpr": "MPR"}


def format_texts() -> dict[str, str]:
    """What each format writes, for the tooltip and the dialogs."""
    return {"dxf": tr("a DXF drawing per drilled face (outline, holes, grooves), for any CAM program"),
            "sheet_dxf": tr("a DXF drawing per sheet with every part in its place (outlines, holes, grooves), for any CAM "
                            "program"),
            "gcode": tr("an NC program per large face (holes, grooves), for a 3-axis router"),
            "svg": tr("an SVG picture per face with its holes and tool paths"),
            "sheet": tr("an NC program per sheet of the sheet plan (drills, grooves, then cuts the parts out) and "
                        "sheets.pdf, the operator's page for every sheet"),
            "flip": tr("an NC program for the other face of every part with work on both faces"),
            "edge": tr("NC programs for the holes in the panel edges (vertical clamp)"),
            "horizontal": tr("NC programs for the edge holes on a horizontal drilling unit"),
            "mpr": tr("woodWOP MPR programs (Homag), experimental")}


def format_kinds(formats: Iterable[str]) -> str:
    names = format_names()
    chosen = set(formats)
    return ", ".join(names[key] for key in FORMAT_ORDER if key in chosen) or "DXF"


def format_items(formats: Iterable[str]) -> list[str]:
    """One line per chosen format, then what every folder holds."""
    texts = format_texts()
    chosen = set(formats) or {"dxf"}
    lines = [texts[key] for key in FORMAT_ORDER if key in chosen]
    return lines + [tr("holes.csv, every hole as a list, and README.txt, how to clamp and run the programs")]


def cnc_button_text(formats: Iterable[str]) -> str:
    return tr("CNC programs ({kinds})…", kinds=format_kinds(formats))


def cnc_tooltip(formats: Iterable[str]) -> str:
    return tr("Writes a new folder with:") + "\n" + "\n".join(f"• {line}" for line in format_items(formats)) + \
        "\n" + tr("Tick the formats of your machine below; Machine profile… sets its tools and origin.")


def _count(files: list[Path], suffix: str) -> int:
    return sum(1 for path in files if path.suffix.lower() == suffix)


def describe_cnc(folder: Path) -> list[str]:
    """The files of a CNC folder by kind: "12 NC programs (.nc)", "sheets.pdf: …"."""
    folder = Path(folder)
    files = [path for path in folder.rglob("*") if path.is_file()]
    lines = []
    for suffix, text in ((".nc", tr("{count} NC programs (.nc)")), (".dxf", tr("{count} DXF drawings (.dxf)")),
                         (".svg", tr("{count} SVG pictures (.svg)")), (".mpr", tr("{count} woodWOP programs (.mpr)"))):
        count = _count(files, suffix)
        if count:
            lines.append(text.format(count=count))
    names = {path.name for path in files if path.parent == folder}
    if "sheets.pdf" in names:
        lines.append(tr("sheets.pdf: the operator's page for every sheet (sheet ID, barcode, the parts in cutting "
                        "order, the program's name)"))
    if "holes.csv" in names:
        lines.append(tr("holes.csv: every hole as a list"))
    if "README.txt" in names:
        lines.append(tr("README.txt: how to clamp the panels and run the programs"))
    return lines


def describe_folder(folder: Path) -> list[str]:
    """Every file of a folder by name (the production folder); a folder in it (the CNC programs) by kind."""
    lines = []
    for path in sorted(Path(folder).iterdir(), key=lambda p: (p.is_dir(), p.name.casefold())):
        if path.is_dir():
            lines.append(tr("{name}/ folder:", name=path.name))
            lines += [f"    {line}" for line in describe_cnc(path)]
        elif path.is_file() and not path.name.startswith("."):
            lines.append(path.name)
    return lines


def open_folder(folder: Path) -> bool:
    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))


class ExportSummary(QDialog):
    """The files an export wrote, its folder, its warnings and "Open folder" (``extra``: one more button, e.g. the
    machine profile when no sheet program could be written)."""

    def __init__(self, parent: QWidget | None, title: str, heading: str, folder: Path, lines: list[str],
                 warnings: Iterable[str] = (), extra: tuple[str, Callable[[], Any]] | None = None) -> None:
        super().__init__(parent)
        from mobilya.ui.app import STYLE
        self.setObjectName("mobilyaRoot")
        self.setStyleSheet(STYLE)
        self.setWindowTitle(title)
        self.folder = Path(folder)
        self.resize(640, 420)
        layout = QVBoxLayout(self)
        self.heading = QLabel(heading)
        self.heading.setStyleSheet("font-weight: 650; font-size: 11pt;")
        self.heading.setWordWrap(True)
        layout.addWidget(self.heading)
        where = QLabel(str(self.folder))
        where.setObjectName("hint")
        where.setWordWrap(True)
        where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(where)
        self.files = QListWidget()
        self.files.addItems(lines)
        layout.addWidget(self.files, 1)
        found = [text for text in warnings if text]
        more = "\n" + tr("… and {count} more (README.txt and the log).", count=len(found) - 6) if len(found) > 6 else ""
        self.warnings = QLabel("\n".join(f"⚠ {text}" for text in found[:6]) + more)
        self.warnings.setObjectName("warning")
        self.warnings.setWordWrap(True)
        self.warnings.setVisible(bool(found))
        layout.addWidget(self.warnings)
        row = QHBoxLayout()
        self.extra_button = None
        if extra is not None:
            self.extra_button = QPushButton(extra[0])
            self.extra_button.clicked.connect(lambda: (self.accept(), extra[1]()))
            row.addWidget(self.extra_button)
        row.addStretch(1)
        self.open_button = QPushButton(tr("Open folder"))
        self.open_button.setObjectName("primary")
        self.open_button.clicked.connect(lambda: (open_folder(self.folder), self.accept()))
        row.addWidget(self.open_button)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        layout.addLayout(row)
        self.open_button.setDefault(True)


def show_summary(parent: QWidget | None, title: str, heading: str, folder: Path, lines: list[str],
                 warnings: Iterable[str] = (), extra=None, show: bool = True) -> ExportSummary:
    """The summary window, shown without stopping the work (``show`` False: built only, for tests)."""
    dialog = ExportSummary(parent, title, heading, folder, lines, warnings, extra)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    if show:
        dialog.show()
        dialog.raise_()
    return dialog


__all__ = ["ExportSummary", "cnc_button_text", "cnc_tooltip", "describe_cnc", "describe_folder", "format_items",
           "format_kinds", "open_folder", "show_summary"]
