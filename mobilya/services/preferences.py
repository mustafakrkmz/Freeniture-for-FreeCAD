"""The user's remembered output choices (CSV profile, label layout, machine profile, quote texts).

One small JSON file in the user data folder (next to ``materials.local.json``), outside the add-on,
so updates never reset it. Unknown or broken content falls back to the defaults: a preference
must never stop an export.
"""
import json
import logging
from pathlib import Path
from typing import Any

LOG = logging.getLogger("mobilya")
FILE_NAME = "preferences.json"


class Preferences:
    def __init__(self, folder: Path):
        self.path = folder / FILE_NAME
        self._data: dict[str, Any] = {}
        try:
            if self.path.is_file():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._data = data
        except (OSError, ValueError):
            LOG.exception("Preferences could not be read; defaults are used")

    def get(self, key: str, default: Any = None) -> Any:
        value = self._data.get(key, default)
        if default is not None and not isinstance(value, type(default)):
            return default
        return value

    def snapshot(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._data))

    def reset(self, key: str) -> None:
        """Forget a value: the default is used again."""
        if key in self._data:
            del self._data[key]
            self._write()

    def restore(self, data: dict[str, Any]) -> None:
        """Take a backup's values (November 2026): the values it has replace these, the others stay; the file as it
        was is kept as ``preferences.json.bak`` first."""
        try:
            if self.path.is_file():
                self.path.with_suffix(".json.bak").write_bytes(self.path.read_bytes())
        except OSError:
            LOG.exception("Preferences backup could not be written")
            raise
        self._data.update(json.loads(json.dumps(data)))
        self._write()

    def set(self, key: str, value: Any) -> None:
        """Remember a value now (written at once; a failed write is logged, never raised)."""
        if self._data.get(key) == value:
            return
        self._data[key] = value
        self._write()

    def _write(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self._data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            LOG.exception("Preferences could not be saved")


# November 2026: the settings backup. One JSON file with every remembered choice (the workshop's defaults, the
# company, the menu layout, the output choices); an older plain ``preferences.json`` is read as one too.
BACKUP_FORMAT = "freeniture-settings"
BACKUP_VERSION = 1


def backup_data(prefs: Preferences) -> dict[str, Any]:
    return {"format": BACKUP_FORMAT, "version": BACKUP_VERSION, "preferences": prefs.snapshot()}


def read_backup(path: Path) -> dict[str, Any]:
    """The preferences of a backup file (or of a plain preferences.json); a translated FurnitureError when it is not
    one."""
    from mobilya.errors import FurnitureError
    from mobilya.i18n import tr
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FurnitureError(tr("The settings file could not be read: {reason}", reason=str(exc))) from exc
    if isinstance(data, dict) and data.get("format") == BACKUP_FORMAT:
        data = data.get("preferences")
    if not isinstance(data, dict):
        raise FurnitureError(tr("This is not a Freeniture settings file."))
    return data


def preview(prefs: Preferences, data: dict[str, Any]) -> list[str]:
    """The keys a restore would change (added or different), sorted."""
    current = prefs.snapshot()
    return sorted(key for key, value in data.items() if current.get(key) != value)
