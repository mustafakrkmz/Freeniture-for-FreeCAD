"""November 2026: help when something goes wrong. Every failure message says "Details are in the Freeniture log
file", but the file was nowhere to be found from the program. "Report a problem" (Help menu, and a link beside a
failure in the panel) copies a short report to the clipboard (the versions and the end of the log, to paste into an
e-mail) and opens the log file itself."""
import platform
import sys
from pathlib import Path
from typing import Any

from mobilya.i18n import language, tr

LOG_NAME = "mobilya.log"
REPORT_LINES = 150              # the end of the log that goes into the report
DETAILS = "Details are in the Freeniture log file."     # the end of every failure message that has a log entry


def log_path(settings: Any = None) -> Path:
    """Where the log is written (``settings.configure_logging``)."""
    if settings is None:
        from mobilya.settings import Settings
        settings = Settings.default()
    return settings.log_dir / LOG_NAME


def mentions_log(text: str) -> bool:
    """A failure message whose details are in the log (in the interface language)."""
    return bool(text) and tr(DETAILS) in text


def _freecad_version() -> str:
    try:
        import FreeCAD
        return ".".join(str(part) for part in FreeCAD.Version()[:3])
    except Exception:  # noqa: BLE001 - outside FreeCAD
        return "-"


def report(settings: Any = None) -> str:
    """The versions, the system and the end of the log, as plain text."""
    from mobilya import __version__
    from mobilya.ui.qt import QT6
    path = log_path(settings)
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-REPORT_LINES:]
    except OSError:
        lines = []
    head = [f"Freeniture {__version__}", f"FreeCAD {_freecad_version()}",
            f"Python {platform.python_version()} · Qt {'6' if QT6 else '5'} · {platform.platform()}",
            f"{tr('Language')}: {language()}", f"{tr('Log file')}: {path}", ""]
    return "\n".join(head + (lines or [tr("The log file is empty or missing.")]))


ISSUES = "https://github.com/mustafakrkmz/Freeniture-for-FreeCAD/issues"     # December 2026: where problems go


def report_problem(parent: Any = None, settings: Any = None) -> str:
    """Copy the report to the clipboard, open the log file, and say so; returns the report."""
    from mobilya.ui import fields
    from mobilya.ui.qt import QApplication, QDesktopServices, QUrl
    text = report(settings)
    QApplication.clipboard().setText(text)
    path = log_path(settings)
    opened = path.is_file() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    message = tr("The problem report (the versions and the last lines of the log) was copied. Open an issue at "
                 "{issues} and paste it there, with what you did just before. The log file: {path}", issues=ISSUES,
                 path=str(path))
    if not opened:
        message += "\n" + tr("The log file could not be opened here; its place is above.")
    if parent is not None:
        fields.tell(parent, tr("Report a problem"), message)
    return text


__all__ = ["DETAILS", "ISSUES", "log_path", "mentions_log", "report", "report_problem"]
