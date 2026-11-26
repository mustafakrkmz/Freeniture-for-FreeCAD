"""Canvas templates (Freeniture Tuvali, phase 4): a design kept by name to start the next one from.

A canvas template is not a closed furniture type: it is a canvas design — the boundary, its spaces with their persistent
identities, the dividers and the relations that place them (distances, kept widths, shares, equal spaces, minimum
clearances), the functions (shelves, doors, drawers), the own panels, the depths, the top contour and the front
settings. Made again at another size, the relations do the work: equal spaces stay equal, a kept width keeps its width,
a share keeps its share; a size the relations cannot take is refused with the reason (the design's own checks). Every
part of a canvas made from a template can be changed, split, merged or deleted like any other.

A few templates come with Freeniture (``SHIPPED``, built by the design's own operations, so they are always valid); the
workshop's own live in ``<user data>/Freeniture/canvas_templates.json`` (format ``mobilya-canvas-templates``), written
atomically; an unreadable file is reported and never replaced, and a template is replaced only when asked. Pure Python.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Callable

from mobilya.domain.canvas import design as model
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

FILE_NAME = "canvas_templates.json"
FORMAT = "mobilya-canvas-templates"
VERSION = 1
MAX_NAME = 60
KEY = re.compile(r"[a-z0-9_]{1,48}")


@dataclass(frozen=True)
class Template:
    key: str
    name: str
    design: model.Design
    source: str = "own"         # shipped | own

    def summary(self) -> dict[str, Any]:
        leaves = self.design.leaves()
        return {"key": self.key, "name": self.name, "source": self.source,
                "size_mm": [self.design.width, self.design.height, self.design.depth],
                "spaces": len(leaves), "functions": sorted({s.function for s in leaves}),
                "sloped": bool(self.design.top)}


# ---------------------------------------------------------------------------------------------- shipped
def _tv_unit() -> model.Design:
    d = model.Design(1800, 600, 450, outer=(("left", 18), ("right", 18), ("bottom", 18), ("top", 18)))
    d = model.split_equal(d, "S1", "x", 3, "shared")
    d = model.set_function(d, "S2", "doors", hinge="left")
    d = model.set_function(d, "S4", "shelves", 1)
    return model.set_function(d, "S5", "doors", hinge="right")


def _wardrobe() -> model.Design:
    d = model.Design(2000, 2200, 600, outer=(("left", 18), ("right", 18), ("bottom", 18), ("top", 18), ("back", 8)))
    d = model.split(d, "S1", "x", "width_low", 1000, "shared")             # a hanging bay, 1000 clear
    d = model.split(d, "S2", "z", "width_high", 380, "shared")             # a shelf over the rail
    d = model.set_space(d, "S4", min_height=1400)                          # room to hang clothes
    d = model.set_function(d, "S4", "doors", hinge="left")
    d = model.set_function(d, "S5", "doors", hinge="left")
    d = model.split(d, "S3", "z", "from_low", 700, "shared")               # drawers below, shelves above
    d = model.set_function(d, "S6", "drawers", fronts=3)
    return model.set_function(d, "S7", "doors", fronts=1, shelves=4, hinge="right")


def _bookcase() -> model.Design:
    d = model.Design(1600, 2000, 350, outer=(("left", 18), ("right", 18), ("bottom", 18), ("top", 18), ("back", 8)))
    d = model.split(d, "S1", "x", "ratio", 0.6, "shared")
    d = model.split(d, "S2", "z", "from_low", 800, "shared")
    d = model.set_function(d, "S4", "doors", fronts=2, shelves=1)
    d = model.set_function(d, "S5", "shelves", 3)
    return model.set_function(d, "S3", "shelves", 5)


def _attic() -> model.Design:
    d = model.Design(2400, 2200, 600, outer=(("left", 18), ("right", 18), ("bottom", 18)),
                     top=((0, 1000), (1600, 2200), (2400, 2200)))
    d = model.split(d, "S1", "x", "from_low", 1600, "shared")              # the slope's corner
    d = model.split_equal(d, "S2", "x", 2, "shared")
    d = model.set_function(d, "S4", "shelves", 1)
    d = model.set_function(d, "S5", "shelves", 3)
    d = model.split(d, "S3", "z", "from_low", 720, "shared")
    d = model.set_function(d, "S6", "drawers", fronts=3)
    return model.set_function(d, "S7", "shelves", 4)


SHIPPED: dict[str, tuple[str, Callable[[], model.Design]]] = {
    "tv_unit": ("TV unit with three bays", _tv_unit),
    "wardrobe": ("Wardrobe with a hanging bay and drawers", _wardrobe),
    "bookcase": ("Bookcase with doors below", _bookcase),
    "attic": ("Cabinet under a sloped ceiling", _attic),
}


# ---------------------------------------------------------------------------------------------- the store
def _path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE_NAME


def _own(data_dir: Path) -> dict[str, dict[str, Any]]:
    path = _path(data_dir)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("format") != FORMAT or not isinstance(data.get("templates"), dict):
            raise ValueError(FORMAT)
        return {str(key): dict(item) for key, item in data["templates"].items()}
    except (OSError, ValueError, AttributeError, TypeError, json.JSONDecodeError) as exc:
        raise FurnitureError(tr("The canvas template file could not be read: {path}", path=str(path))) from exc


def _write(data_dir: Path, items: dict[str, dict[str, Any]]) -> None:
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"format": FORMAT, "version": VERSION, "templates": dict(sorted(items.items()))},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


def templates(data_dir: Path) -> list[Template]:
    """The shipped templates, then the workshop's own (a template that cannot be read is left out)."""
    found = [Template(key, tr(name), build(), "shipped") for key, (name, build) in SHIPPED.items()]
    for key, item in sorted(_own(data_dir).items()):
        try:
            found.append(Template(key, str(item.get("name") or key), model.Design.from_json(item["design"])))
        except (KeyError, TypeError, ValueError):
            continue
    return found


def template(data_dir: Path, key: str) -> Template:
    found = next((t for t in templates(data_dir) if t.key == key), None)
    if found is None:
        raise FurnitureError(tr("There is no canvas template '{key}'.", key=key))
    return found


def key_of(name: str) -> str:
    """A template's key from its name: small letters, digits and _ (Turkish letters plain)."""
    plain = str(name).translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")).lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:48] or "template"


def check_name(name: str) -> str:
    name = str(name or "").strip()
    if not 0 < len(name) <= MAX_NAME:
        raise ValueError(tr("A template name has 1–{count} characters.", count=MAX_NAME))
    return name


def save(data_dir: Path, name: str, design: model.Design, replace_existing: bool = False) -> tuple[str, str]:
    """Keep a design as a template: (key, "added" | "replaced" | "unchanged")."""
    name = check_name(name)
    key = key_of(name)
    if key in SHIPPED:
        raise FurnitureError(tr("'{name}' is the name of a template that comes with Freeniture; choose another.",
                                name=name))
    items = _own(data_dir)
    text = design.text()
    current = items.get(key)
    if current is not None and current.get("design") == text and current.get("name") == name:
        return key, "unchanged"
    if current is not None and not replace_existing:
        raise FurnitureError(tr("A canvas template '{name}' already exists; nothing was replaced.", name=name))
    items[key] = {"name": name, "design": text}
    _write(data_dir, items)
    return key, ("replaced" if current is not None else "added")


def delete(data_dir: Path, key: str) -> None:
    if key in SHIPPED:
        raise FurnitureError(tr("A template that comes with Freeniture cannot be deleted."))
    items = _own(data_dir)
    if key not in items:
        raise FurnitureError(tr("There is no canvas template '{key}'.", key=key))
    del items[key]
    _write(data_dir, items)


def made(found: Template, size: dict[str, float] | None = None) -> model.Design:
    """The template's design at another size (the relations keep their meaning); refused with the reason when a space
    would not fit. Its history starts again: the identities are the template's."""
    size = size or {}
    design = model.resize(found.design, size.get("width"), size.get("height"), size.get("depth"))
    from dataclasses import replace
    return replace(design, history=(f"from template {found.key}",))


__all__ = ["SHIPPED", "Template", "delete", "key_of", "made", "save", "template", "templates"]
