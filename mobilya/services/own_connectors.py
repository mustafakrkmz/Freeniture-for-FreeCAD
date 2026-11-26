"""The workshop's own connectors (October 2026): the library in ``<user data>/Freeniture/connectors.json``.

Empty until the workshop describes one (Freeniture's own connectors are shown beside it, ``domain.connectors.builtin``,
and never kept in it). The file is the whole list, written atomically; an unreadable file is reported, never silently
replaced. A cabinet keeps a copy of the connector it uses (``Cabinet.own_connector``), so changing the library does not
change the cabinets made with it until the connector is chosen again.
"""
import json
from pathlib import Path
from typing import Iterable

from mobilya.domain.connectors import OwnConnector, library_from_json, library_to_json
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FILE_NAME = "connectors.json"


def _path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def library(data_dir: Path) -> list[OwnConnector]:
    """The workshop's connectors in their order."""
    path = _path(data_dir)
    if not path.is_file():
        return []
    try:
        return library_from_json(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The connector file could not be read: {path} ({error})", path=str(path),
                                error=str(exc))) from exc


def save(data_dir: Path, connectors: Iterable[OwnConnector]) -> None:
    """The whole list, checked (keys and names differ), written atomically."""
    data = library_to_json(list(connectors))
    library_from_json(data)                 # the same checks as reading it back
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


__all__ = ["FILE_NAME", "library", "save"]
