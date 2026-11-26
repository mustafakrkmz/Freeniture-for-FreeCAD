"""Supplier hardware libraries in the user's catalog (stage F): list, import, export, choose for cabinets.

A workshop adds a supplier with a library file (``suppliers.LIBRARY_FORMAT``, the format of the shipped
``data/hardware/*.json``). Importing never replaces anything silently: a system whose key is already in the
catalog with other values is reported and left as it is unless ``replace`` is given; what is imported goes
into the local catalog (``materials.local.json``), which updates never overwrite. Export writes a new file
(an existing one is refused). Pure Python.
"""
from dataclasses import dataclass, replace
import json
from pathlib import Path
from typing import Any, Iterable

from mobilya.domain import suppliers
from mobilya.domain.cabinet import Cabinet
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services.materials import Catalog

KINDS = suppliers.KINDS
KIND_NAMES = {"hinge": "Hinge", "runner": "Drawer runner"}


@dataclass(frozen=True)
class ImportResult:
    catalog: Catalog
    added: tuple = ()               # keys new in the catalog
    replaced: tuple = ()            # keys whose values were replaced (only with replace=True)
    conflicts: tuple = ()           # keys already in the catalog with other values, left as they were
    unchanged: tuple = ()           # keys already there with the same values

    @property
    def summary(self) -> str:
        return tr("{added} added, {replaced} replaced, {conflicts} left as they were (already in the catalog with "
                  "other values), {unchanged} already there.", added=len(self.added), replaced=len(self.replaced),
                  conflicts=len(self.conflicts), unchanged=len(self.unchanged))


def kind_name(kind: str) -> str:
    return tr(KIND_NAMES[kind])


def system_row(system: Any, catalog: Catalog) -> dict[str, Any]:
    """What the library lists show of a system (and the command layer returns)."""
    shipped = suppliers.shipped(system.kind).get(system.key)
    row = {"kind": system.kind, "key": system.key, "brand": system.brand, "series": system.series,
           "title": system.title, "own": shipped != system, "shipped": shipped is not None,
           "sources": [s.text for s in system.sources], "note": tr(system.note) if system.note else "",
           "articles": [a.code for a in system.articles]}
    if system.kind == "hinge":
        row.update(angles=list(system.angles), fits=sorted({a.fit for a in system.articles if a.fit}),
                   overlay_rule=bool(system.arms))
    else:
        row.update(mount=system.mount, lengths=list(system.lengths), load=system.load)
    return row


def rows(catalog: Catalog, kind: str | None = None, brand: str = "") -> list[dict[str, Any]]:
    kinds = [kind] if kind else list(KINDS)
    result = [system_row(s, catalog) for k in kinds for s in catalog.systems(k)]
    if brand:
        result = [row for row in result if row["brand"].casefold() == brand.casefold()]
    return sorted(result, key=lambda row: (KINDS.index(row["kind"]), row["brand"].casefold(), row["key"]))


def import_library(catalog: Catalog, library: suppliers.Library, replace_existing: bool = False) -> ImportResult:
    """The catalog with a library's systems added; existing keys with other values only with ``replace_existing``."""
    added, replaced, conflicts, unchanged = [], [], [], []
    for kind in KINDS:
        for system in library.systems(kind):
            current = catalog.system(kind, system.key)
            if current is None:
                added.append(system.key)
            elif current == system:
                unchanged.append(system.key)
                continue
            elif replace_existing:
                replaced.append(system.key)
            else:
                conflicts.append(system.key)
                continue
            catalog = catalog.with_system(system)
    return ImportResult(catalog, tuple(added), tuple(replaced), tuple(conflicts), tuple(unchanged))


def read_file(path: Path) -> suppliers.Library:
    try:
        return suppliers.load_library(path)
    except OSError as exc:
        raise FurnitureError(tr("The hardware library could not be read: {path}", path=path)) from exc
    except ValueError as exc:
        raise FurnitureError(str(exc)) from exc


def library_of(catalog: Catalog, keys: Iterable[str] | None = None, name: str = "") -> suppliers.Library:
    """A library of the given systems (default: the user's own and changed ones)."""
    if keys is None:
        hinges, runners = catalog.own_systems("hinge"), catalog.own_systems("runner")
    else:
        keys = list(keys)
        hinges = [s for s in catalog.hinges if s.key in keys]
        runners = [s for s in catalog.runners if s.key in keys]
        missing = sorted(set(keys) - {s.key for s in hinges + runners})
        if missing:
            raise FurnitureError(tr("Unknown hardware system: {key}. Choose one from the hardware library.",
                                    key=missing[0]))
    if not hinges and not runners:
        raise FurnitureError(tr("There is nothing to export: the catalog has no systems of your own yet."))
    sources = []
    for system in hinges + runners:
        for source in system.sources:
            if source not in sources:
                sources.append(source)
    return suppliers.Library(name or tr("My hardware library"), tuple(hinges), tuple(runners), tuple(sources))


def write_library(library: suppliers.Library, target: Path) -> Path:
    """Write a library file; an existing file is never overwritten."""
    if target.suffix.lower() != ".json":
        target = target.with_suffix(".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(library.to_json(), ensure_ascii=False, indent=1) + "\n")
    except FileExistsError as exc:
        raise FurnitureError(tr("The file already exists: {path}", path=target)) from exc
    return target


def choose(spec: Cabinet, catalog: Catalog, hinge: str | None = None, runner: str | None = None) -> Cabinet:
    """The cabinet drilled for other systems: a key from the catalog, "" for Freeniture's generic hardware, None to
    keep the current one. Nothing else is changed: the domain refuses what does not fit (an opening angle the
    hinge does not have, a slide length the runner does not come in, a carcass too shallow, drawer sides too
    thick) with its own message."""
    values = {}
    for kind, key in (("hinge", hinge), ("runner", runner)):
        if key is None:
            continue
        if key == "":
            values[f"{kind}_system"] = None
            continue
        system = catalog.system(kind, key)
        if system is None:
            raise FurnitureError(tr("Unknown hardware system: {key}. Choose one from the hardware library.", key=key))
        values[f"{kind}_system"] = system
    try:
        return replace(spec, **values)
    except ValueError as exc:
        raise FurnitureError(str(exc)) from exc


def newer_systems(spec: Cabinet, catalog: Catalog) -> list[Any]:
    """The catalog's versions of the systems a cabinet was drawn with, where they differ from its copy."""
    found = []
    for kind, system in (("hinge", spec.hinge_system), ("runner", spec.runner_system)):
        current = suppliers.newer(system, catalog.systems(kind))
        if current is not None:
            found.append(current)
    return found


def catalogue_keys() -> set[str]:
    """Stage F texts that reach ``tr()`` through tables and the shipped libraries (for the catalog test)."""
    from mobilya.services.materials import SHEET_KINDS, material_libraries
    from mobilya.units import UNIT_NAMES
    keys = set(suppliers.MOUNT_NAMES.values()) | set(KIND_NAMES.values()) | set(SHEET_KINDS.values())
    keys |= set(UNIT_NAMES.values())
    for library in suppliers.shipped_libraries():
        keys |= {library.note} | {s.note for kind in KINDS for s in library.systems(kind) if s.note}
        for runner in library.runners:          # November 2026: a metal drawer box's heights and colours
            if runner.box is not None:
                keys |= {h.name for h in runner.box.heights} | {c[1] for c in runner.box.colours}
    for library in material_libraries():
        keys |= {library.name, library.note}
    return {k for k in keys if k}
