"""The workshop's hole templates (October 2026): the library in ``<user data>/Freeniture/hole_templates.json`` and giving a
template to cabinets.

Until the workshop saves its own list, the library is the one Freeniture ships with: the "User template", Freeniture's
numbers for every connector to change (``domain.hole_templates.defaults``); Freeniture's own template is shown above
it and never kept in it. Once saved, the file is the whole list; a file of the first form (a template per connector)
is read as it was and saved in the new one. An unreadable file is reported, never silently replaced.
Giving a template to a cabinet writes a copy of it into the cabinet (``assigned``); its connectors stay. The panel
sends every changed cabinet in one model change (one Undo step).
"""
import json
from dataclasses import replace
from pathlib import Path
from typing import Iterable

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.hole_templates import HoleTemplate, defaults, library_from_json, library_to_json, read
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FILE_NAME = "hole_templates.json"


def _path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def library(data_dir: Path) -> list[HoleTemplate]:
    """The workshop's templates in their order (the shipped one until a list is saved)."""
    path = _path(data_dir)
    if not path.is_file():
        return defaults()
    try:
        return library_from_json(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The hole template file could not be read: {path} ({error})", path=str(path),
                                error=str(exc))) from exc


def save(data_dir: Path, templates: Iterable[HoleTemplate]) -> None:
    """The whole list, checked (names differ), written atomically."""
    templates = list(templates)
    data = library_to_json(templates)
    library_from_json(data)                 # the same checks as reading it back
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


def assigned(cabinet: Cabinet, template: HoleTemplate | None) -> Cabinet:
    """The cabinet with a copy of this template, or with none (Freeniture's rule); its connectors stay."""
    return replace(cabinet, hole_template=template.text() if template is not None else "")


def cabinet_template(cabinet: Cabinet) -> HoleTemplate | None:
    return read(cabinet.hole_template)


def changed(models: list[dict], template: HoleTemplate | None, names: Iterable[str] | None = None
            ) -> list[tuple[dict, Cabinet]]:
    """(model, cabinet with the template) of every cabinet (or those named) that changes; a ValueError naming the
    cabinet when the template does not fit it."""
    wanted = set(names) if names is not None else None
    result = []
    for model in models:
        if wanted is not None and model["name"] not in wanted:
            continue
        cabinet = Cabinet.of(model["parameters"])
        try:
            new = assigned(cabinet, template)
        except ValueError as exc:
            raise ValueError(tr("{cabinet}: {problem}", cabinet=model.get("label", model["name"]),
                                problem=str(exc))) from exc
        if new != cabinet:
            result.append((model, new))
    return result


__all__ = ["FILE_NAME", "assigned", "cabinet_template", "changed", "library", "save"]
