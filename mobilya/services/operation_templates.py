"""The workshop's own machining templates (October 2026): a named set of grooves, rabbets and holes to put on any board.

A template is the text of a part's operations (``domain.operations``), in the board's own terms (faces A/B, edges
L1/L2/S1/S2), so it fits every board it is put on. Templates live in ``<user data>/Freeniture/operation_templates.json``
(format ``mobilya-operation-templates``); an unreadable file is reported, never silently replaced, and a template with
the same name and other operations is replaced only when asked.
"""
import json
from pathlib import Path

from mobilya.domain.operations import normalise_text
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FILE_NAME = "operation_templates.json"
FORMAT = "mobilya-operation-templates"
MAX_NAME = 60


def _path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def templates(data_dir: Path) -> dict[str, str]:
    """{name: operations text}, by name."""
    path = _path(data_dir)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("format") != FORMAT or not isinstance(data.get("templates"), dict):
            raise ValueError(FORMAT)
        return {str(name): normalise_text(text) for name, text in sorted(data["templates"].items())}
    except (OSError, ValueError, AttributeError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The machining template file could not be read: {path}", path=str(path))) from exc


def _write(data_dir: Path, items: dict[str, str]) -> None:
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"format": FORMAT, "templates": dict(sorted(items.items()))}, ensure_ascii=False,
                                    indent=1), encoding="utf-8")
    temporary.replace(path)


def check_name(name: str) -> str:
    name = str(name or "").strip()
    if not 0 < len(name) <= MAX_NAME:
        raise ValueError(tr("A template name has 1–{count} characters.", count=MAX_NAME))
    return name


def save(data_dir: Path, name: str, text: str, replace_existing: bool = False) -> str:
    """Add a template; "added", "replaced" or "unchanged"."""
    name, text = check_name(name), normalise_text(text)
    items = templates(data_dir)
    current = items.get(name)
    if current == text:
        return "unchanged"
    if current is not None and not replace_existing:
        raise FurnitureError(tr("A machining template '{name}' already exists with other operations; nothing was "
                                "replaced.", name=name))
    items[name] = text
    _write(data_dir, items)
    return "replaced" if current is not None else "added"


def delete(data_dir: Path, name: str) -> None:
    items = templates(data_dir)
    if name not in items:
        raise FurnitureError(tr("There is no machining template '{name}'.", name=name))
    del items[name]
    _write(data_dir, items)


def combined(current: str, template: str) -> str:
    """A part's operations with a template's added after them (the same operation is not added twice)."""
    from mobilya.domain.operations import parse_operations, operations_text
    mine = list(parse_operations(current)) if current else []
    for operation in parse_operations(template):
        if operation not in mine:
            mine.append(operation)
    return operations_text(mine)
