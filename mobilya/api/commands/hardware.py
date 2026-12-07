"""Catalogues (stage F): the supplier hardware library, choosing a system for cabinets, material libraries.

``hardware_list`` / ``hardware_describe`` read the user's catalogue (the shipped libraries of Blum, Hettich,
Grass, Samet plus the workshop's own), ``hardware_choose`` drills one cabinet or every cabinet of the project for
a hinge or runner system in one Undo step, ``hardware_import`` / ``hardware_export`` exchange library files
(the user's catalogue file is changed only by an import, never silently), ``material_libraries`` lists the board
libraries per country.
"""
from dataclasses import asdict
from typing import Any

from mobilya.domain import suppliers
from mobilya.i18n import tr
from mobilya.services import hardware_library as hl
from .. import preview
from ..files import plan, resolve, write
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import name_schema, overwrite_schema, path_schema
from .common import build_cabinet

TITLE = "Change hardware"


def _kind_schema() -> dict[str, Any]:
    return {"type": "string", "enum": list(suppliers.KINDS),
            "description": tr("hinge or runner (drawer runner); without it both.")}


def _key_schema(kind: str) -> dict[str, Any]:
    what = tr("Hinge system") if kind == "hinge" else tr("Drawer runner system")
    return {"type": "string", "description": tr("{what}: a key from hardware_list, or \"\" for Freeniture's generic "
                                                "hardware.", what=what)}


# ---------------------------------------------------------------------------------------------- reading
@command("hardware_list", "List the hardware library",
         "Every hinge and drawer runner system of the user's catalogue (Blum, Hettich, Grass, Samet from their public "
         "catalogues, and the workshop's own): key, maker, series, angles or lengths, article numbers, the "
         "catalogues the values come from (with edition) and whether it is the user's own.",
         access=READ, properties=lambda: {"kind": _kind_schema(), "brand": {
             "type": "string", "description": tr("Only this maker, e.g. Blum.")}},
         examples=({"kind": "hinge", "brand": "Blum"},))
def hardware_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    rows = hl.rows(session.catalog, args.get("kind"), args.get("brand", ""))
    return {"systems": rows, "brands": sorted({row["brand"] for row in rows}, key=str.casefold)}


def _system(session: Any, key: str, kind: str | None = None) -> Any:
    for each in ([kind] if kind else suppliers.KINDS):
        found = session.catalog.system(each, key)
        if found is not None:
            return found
    raise ApiError(tr("Unknown hardware system: {key}. Choose one from the hardware library.", key=key), "not_found")


@command("hardware_describe", "Describe a hardware system",
         "All values of one system as the library file stores it: drilling (cup, dowels, plate holes; runner "
         "holes), the overlay rule, lengths and depths, article numbers and sources.",
         access=READ, required=("key",),
         properties=lambda: {"key": {"type": "string", "description": tr("Key of the system (from hardware_list).")},
                             "kind": _kind_schema()},
         examples=({"key": "blum_clip_top_blumotion_110_inserta"},))
def hardware_describe(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    system = _system(session, args["key"], args.get("kind"))
    return {"system": system.to_json(), **hl.system_row(system, session.catalog)}


# ---------------------------------------------------------------------------------------------- choosing
def _targets(session: Any, args: dict[str, Any]) -> list[dict[str, Any]]:
    if args.get("all"):
        models = session.cabinets()
        if not models:
            raise ApiError(tr("The project has no cabinets yet."), "not_found")
        return models
    if not args.get("name"):
        raise ValueError(tr("Give the cabinet (name) or all: true for every cabinet of the project."))
    return [session.cabinet(args["name"])]


def _planned(session: Any, args: dict[str, Any]) -> list[tuple[dict[str, Any], Any, Any]]:
    """(model, current spec, new spec) of every cabinet the choice changes; refused as a whole."""
    if args.get("hinge") is None and args.get("runner") is None:
        raise ValueError(tr("Choose a hinge system, a runner system or both."))
    result = []
    for model in _targets(session, args):
        spec = build_cabinet(model["parameters"], None)
        if spec.is_gap:              # an appliance slot has no hinges or drawers of its own
            continue
        hinge = args.get("hinge") if spec.door_count or spec.niche_door or args.get("hinge") == "" else None
        runner = args.get("runner") if spec.drawer_count or args.get("runner") == "" else None
        try:
            chosen = hl.choose(spec, session.catalog, hinge, runner)
        except Exception as exc:
            raise ValueError(tr("{cabinet}: {reason}", cabinet=model.get("label", model["name"]), reason=exc)) from exc
        result.append((model, spec, chosen))
    return result


def _check_choose(session: Any, args: dict[str, Any]) -> None:
    _planned(session, args)


@command("hardware_choose", "Choose hardware for cabinets",
         "Drills one cabinet (name) or every cabinet of the project (all) for a supplier's hinge and/or drawer runner "
         "system: the hinge cups, dowels and plate holes, the runners' drawer boxes and holes, the hardware list with "
         "the article numbers and its prices follow. \"\" goes back to Freeniture's generic hardware. Nothing else of "
         "the cabinets changes; what a system cannot do (an opening angle, a slide length, a shallow carcass) is "
         "refused for all with the reason. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, check=_check_choose,
         properties=lambda: {"name": name_schema(), "all": {"type": "boolean", "default": False, "description": tr(
             "Every cabinet of the project (cabinets without doors keep their hinge system, without drawers their "
             "runner system).")}, "hinge": _key_schema("hinge"), "runner": _key_schema("runner")},
         examples=({"name": "Cabinet001", "hinge": "blum_clip_top_blumotion_110_inserta"},
                   {"all": True, "hinge": "hettich_sensys_8645i_tb45_press", "runner": "hettich_actro_5d_l"}))
def hardware_choose(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    planned = [(model, spec, chosen) for model, spec, chosen in _planned(session, args) if chosen != spec]
    if dry_run:
        units = preview.project_units(session)
        return {"cabinets": [{"name": model["name"], "label": model.get("label", ""), **preview.cabinet_preview(
            chosen, model.get("label", ""), units.get(model["name"], ""),
            float(model.get("placement", {}).get("z", 0.0)))} for model, _, chosen in planned],
            "changed": [model["name"] for model, *_ in planned]}
    if not planned:                   # already drilled for these systems: no Undo step
        return {"document": session.document, "changed": []}
    session.require_cad().change_units(session.document, [{"name": model["name"], "spec": asdict(chosen)}
                                                          for model, _, chosen in planned], TITLE)
    return {"document": session.document, "changed": [model["name"] for model, *_ in planned],
            "warnings": {model["name"]: preview.warnings(chosen) for model, _, chosen in planned}}


# ---------------------------------------------------------------------------------------------- files
@command("hardware_import", "Import a hardware library",
         "Adds the systems of a library file (format mobilya-hardware-library, as data/hardware/*.json) to the "
         "user's catalogue, which updates never overwrite. A system whose key is already there with other values "
         "is left as it is unless replace is given; the result lists what was added, replaced and left. A dry run "
         "only reports.",
         access=EXPORT, required=("path",),
         properties=lambda: {"path": path_schema(".json"), "replace": {"type": "boolean", "default": False,
                                                                       "description": tr(
             "Replace systems that are already in the catalogue with other values.")}},
         examples=({"path": "supplier.json"},))
def hardware_import(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.materials import save_catalog
    path = resolve(session, args["path"])
    library = hl.read_file(path)
    result = hl.import_library(session.catalog, library, bool(args.get("replace")))
    if not dry_run and (result.added or result.replaced):
        save_catalog(result.catalog, session.settings.catalog_overrides)
        session._catalog = result.catalog
    return {"library": library.name, "added": list(result.added), "replaced": list(result.replaced),
            "conflicts": list(result.conflicts), "unchanged": list(result.unchanged), "summary": result.summary,
            "saved": not dry_run and bool(result.added or result.replaced)}


@command("hardware_export", "Export a hardware library",
         "Writes the user's own systems (or the given keys) as a library file another workshop can import. An "
         "existing file is never touched unless overwrite.",
         access=EXPORT, required=("path",),
         properties=lambda: {"path": path_schema(".json"), "keys": {"type": "array", "items": {"type": "string"},
                                                                    "description": tr(
             "Keys of the systems to write; without it the user's own and changed systems.")},
                             "name": {"type": "string", "description": tr("Name of the library.")},
                             "overwrite": overwrite_schema()},
         examples=({"path": "my_hardware.json", "keys": ["blum_clip_top_blumotion_110_inserta"]},))
def hardware_export(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    library = hl.library_of(session.catalog, args.get("keys"), args.get("name", ""))
    path = resolve(session, args["path"], (".json",))
    keys = [s.key for s in library.hinges + library.runners]
    if dry_run:
        return {**plan(path, bool(args.get("overwrite"))), "systems": keys}
    _, backup = write(path, bool(args.get("overwrite")), lambda target: hl.write_library(library, target))
    return {"path": str(path), "backup": backup, "systems": keys}


@command("material_libraries", "List the material libraries",
         "The board libraries per country (Turkey, Europe and international, North America): makers' products and "
         "the common sheets with their real sizes and thicknesses (never prices), their sources, and which libraries "
         "the user has chosen. With code: the sheets of that library.",
         access=READ, properties=lambda: {"code": {"type": "string", "description": tr(
             "A library code (tr, eu, na): list its sheets.")}},
         examples=({"code": "tr"},))
def material_libraries(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.materials import kind_name, material_libraries as libraries
    chosen = list(session.catalog.libraries)
    result: dict[str, Any] = {"chosen": chosen, "libraries": [
        {"code": lib.code, "name": tr(lib.name), "note": tr(lib.note), "sheets": len(lib.sheets),
         "bands": list(lib.bands), "sources": [s.text for s in lib.sources]} for lib in libraries()]}
    code = args.get("code")
    if code:
        lib = next((lib for lib in libraries() if lib.code == code), None)
        if lib is None:
            raise ApiError(tr("Unknown material library: {code}", code=code), "not_found")
        result["sheets"] = [{"material": s.material, "thickness": s.thickness, "length": s.length, "width": s.width,
                             "grain": s.grain, "brand": s.brand, "kind": s.kind, "kind_name": kind_name(s.kind),
                             "source": s.source} for s in lib.sheets]
    return result


__all__ = ["hardware_choose", "hardware_describe", "hardware_export", "hardware_import", "hardware_list",
           "material_libraries"]
