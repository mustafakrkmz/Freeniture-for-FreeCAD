"""The workshop's own designs: kept in Freeniture's data folder, beside the shipped ones (``domain.catalog``).

``formniture_designs.json`` holds ``{"version": 1, "designs": {name: text}}``; a design is stored in its text form,
so a file written by a newer Formniture still reads (a design it cannot read is skipped and reported). Files are
written whole through a temporary file, never half. Pure Python.
"""
import json
import logging
from pathlib import Path

from mobilya.i18n import tr
from formniture.domain import catalog
from formniture.domain.design import Design, MAX_NAME, parse

LOG = logging.getLogger("mobilya")
FILE = "formniture_designs.json"
VERSION = 1


def _path(data_dir: Path) -> Path:
    return Path(data_dir) / FILE


def own_texts(data_dir: Path) -> dict[str, str]:
    """{name: text} of the workshop's own designs, as stored."""
    path = _path(data_dir)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        LOG.warning("Formniture: %s cannot be read", path)
        return {}
    designs = data.get("designs", {}) if isinstance(data, dict) else {}
    return {str(k): str(v) for k, v in designs.items() if isinstance(v, str)}


def own(data_dir: Path) -> dict[str, Design]:
    """The own designs that can be read."""
    result = {}
    for name, text in own_texts(data_dir).items():
        try:
            result[name] = parse(text)
        except ValueError as exc:
            LOG.warning("Formniture: own design %s skipped: %s", name, exc)
    return result


def every(data_dir: Path | None) -> list[tuple[str, str, Design, bool]]:
    """(key, shown name, design, own) of the shipped designs, then the own ones by name."""
    rows = [(key, catalog.shown_name(key), design, False) for key, design in catalog.shipped().items()]
    if data_dir is not None:
        rows += [(name, name, design, True) for name, design in sorted(own(data_dir).items(),
                                                                       key=lambda item: item[0].casefold())]
    return rows


def _write(data_dir: Path, designs: dict[str, str]) -> None:
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"version": VERSION, "designs": dict(sorted(designs.items()))},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


def save(data_dir: Path, name: str, design: Design, replace_existing: bool = False) -> str:
    """Keep a design under ``name`` (its name is set to it); returns the name. Refused (translated) when the name is
    empty, too long, a shipped design's or (unless ``replace_existing``) an own design's already."""
    name = " ".join(str(name).split())
    if not name:
        raise ValueError(tr("Give the design a name."))
    if len(name) > MAX_NAME:
        raise ValueError(tr("A design's name has at most {count} characters.", count=MAX_NAME))
    if name in catalog.SHIPPED or name.casefold() in {catalog.shown_name(k).casefold() for k in catalog.SHIPPED}:
        raise ValueError(tr("{name} is a design Formniture ships; choose another name.", name=name))
    designs = own_texts(data_dir)
    if name in designs and not replace_existing:
        raise ValueError(tr("There is already an own design named {name}.", name=name))
    from dataclasses import replace
    designs[name] = replace(design, name=name).text()
    _write(data_dir, designs)
    return name


def delete(data_dir: Path, name: str) -> None:
    designs = own_texts(data_dir)
    if name not in designs:
        raise ValueError(tr("There is no own design named {name}.", name=name))
    del designs[name]
    _write(data_dir, designs)


# ------------------------------------------------------------------------------------------------ own patterns
MOTIF_FILE = "formniture_motifs.json"      # November 2026: {"version": 1, "motifs": {name: lines}}


def own_motifs(data_dir: Path) -> dict:
    """{name: Motif} of the workshop's own patterns (``domain.motifs``); one that cannot be read is skipped."""
    from formniture.domain import motifs
    path = Path(data_dir) / MOTIF_FILE
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        LOG.warning("Formniture: %s cannot be read", path)
        return {}
    result = {}
    for name, item in (data.get("motifs", {}) if isinstance(data, dict) else {}).items():
        try:
            result[name] = motifs.from_data(name, item)
        except ValueError as exc:
            LOG.warning("Formniture: own pattern %s skipped: %s", name, exc)
    return result


def _write_motifs(data_dir: Path, found: dict) -> None:
    path = Path(data_dir) / MOTIF_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"version": VERSION, "motifs": {name: motif.data() for name, motif in
                                                                   sorted(found.items())}},
                                    ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def install_motifs(data_dir: Path | None) -> list:
    """The own patterns made known to the designs (the caches of built designs cleared)."""
    from formniture.domain import motifs
    found = list(own_motifs(data_dir).values()) if data_dir is not None else []
    motifs.register(found)
    return found


def save_motif(data_dir: Path, motif, replace_existing: bool = False) -> str:
    """Keep a pattern under its name; refused (translated) when the name is taken (unless ``replace_existing``)."""
    found = own_motifs(data_dir)
    if motif.name in found and not replace_existing:
        raise ValueError(tr("There is already a pattern named {name}.", name=motif.name))
    found[motif.name] = motif
    _write_motifs(data_dir, found)
    install_motifs(data_dir)
    return motif.name


def delete_motif(data_dir: Path, name: str) -> None:
    found = own_motifs(data_dir)
    if name not in found:
        raise ValueError(tr("There is no pattern named {name}.", name=name))
    del found[name]
    _write_motifs(data_dir, found)
    install_motifs(data_dir)


__all__ = ["FILE", "MOTIF_FILE", "delete", "delete_motif", "every", "install_motifs", "own", "own_motifs", "own_texts",
           "save", "save_motif"]
