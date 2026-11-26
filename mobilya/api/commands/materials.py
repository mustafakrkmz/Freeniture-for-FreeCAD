"""Materials by name and colour (November 2026): "sağ dikmeyi meşe rengi suntalam yap".

A material is a type and a colour ("Suntalam" + "Meşe" = "Suntalam Meşe"), as sheets are ordered: the cut list, the
sheet plan and the prices take it as its own sheet, and the render its look (``services.board_materials``: its colour,
its decor photo). ``part_material`` puts a material on a part or on the whole cabinet from what is said
(``services.part_words``); ``materials_list`` and ``material_save`` read and keep the material library.
"""
from pathlib import Path
from typing import Any

from mobilya.i18n import tr
from mobilya.services import board_materials as bm
from mobilya.services import part_words
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import name_schema


def _library(session: Any) -> list:
    return list(session.catalog.board_materials)


def _keep(session: Any, materials: list) -> None:
    from dataclasses import replace
    from mobilya.services.materials import save_catalog
    catalog = replace(session.catalog, board_materials=bm.checked(materials))
    save_catalog(catalog, session.settings.catalog_overrides)
    session._catalog = catalog


@command("materials_list", "List the materials",
         "The material library: every board material as a type and a colour (Suntalam Meşe, MDF Lam Antrasit…), its "
         "display colour, grain, the maker's decor code and decor photo. A part's material is one of these names "
         "(part_material puts one on a part or on the whole cabinet by what is said).", access=READ, examples=({},))
def materials_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    library = _library(session)
    return {"types": bm.types(library), "colours": sorted({m.colour for m in library if m.colour}),
            "materials": [m.to_json() for m in library]}


@command("material_save", "Save a material",
         "Adds a board material to the library (or changes one with replace): a type and a colour (its name is "
         "\"<type> <colour>\" unless given), the colour it is drawn in (#rrggbb), whether it has a grain, the maker's "
         "decor code and a decor photo (a .jpg or .png of the decor — a maker's swatch is the most lifelike render; it "
         "is copied into the data folder) with how many mm of the board one photo shows.",
         access=EXPORT, required=("material",),
         properties=lambda: {"material": {"type": "object", "required": ["type"], "properties": {
             "type": {"type": "string", "minLength": 1, "description": tr("Suntalam, MDF Lam, MDF Lake…")},
             "colour": {"type": "string", "description": tr("Meşe, Antrasit, Ceviz…")},
             "name": {"type": "string", "description": tr("The name (\"<type> <colour>\" when left out).")},
             "hex": {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"},
             "grain": {"type": "boolean"}, "code": {"type": "string"},
             "photo": {"type": "string", "description": tr("A .jpg or .png of the decor.")},
             "size": {"type": "number", "minimum": 0, "maximum": 10000,
                      "description": tr("How many mm of the board one photo shows (1000 when left out).")},
             "hatch": {"type": "string", "enum": ["", "chipboard", "mdf", "hdf", "plywood", "solid", "metal",
                                                  "plastic", "glass", "generic"],
                       "description": tr("Its hatch where a section cuts it; empty = from its type and name.")}}},
             "replace": {"type": "boolean", "default": False}},
         examples=({"material": {"type": "Suntalam", "colour": "Sonoma Meşe", "hex": "#c9a77c", "grain": True}},))
def material_save(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    given = dict(args["material"])
    library = _library(session)
    material = bm.BoardMaterial(given.get("name", ""), given["type"], given.get("colour", ""), given.get("hex", ""),
                                given.get("code", ""), bool(given.get("grain", False)),
                                size=float(given.get("size", 0.0) or 0.0), hatch=str(given.get("hatch", "") or "")).check()
    current = bm.find(library, material.name)
    if current is not None and not args.get("replace"):
        raise ApiError(tr("{name} is already in the material library; give replace to change it.",
                          name=material.name), "exists")
    if dry_run:
        return {"material": material.to_json(), "result": "replaced" if current else "added"}
    if given.get("photo"):
        from dataclasses import replace
        from mobilya.services.render import store_photo
        material = replace(material, photo=store_photo(session.settings.data_dir, Path(given["photo"]),
                                                       material.name))
    _keep(session, [m for m in library if m is not current] + [material])
    return {"material": material.to_json(), "result": "replaced" if current else "added"}


def _parts_of(session: Any, name: str) -> tuple[dict[str, Any], list[tuple[str, str, str]]]:
    model = session.cabinet(name)
    from mobilya.domain.cabinet import Cabinet
    parts = Cabinet.of(model["parameters"]).parts()
    return model, [(p.role, p.display_name or p.name, tr(p.display_name or p.name)) for p in parts]


@command("part_material", "Put a material on a part",
         "Puts a material on a part of a cabinet, or on the whole cabinet, by what is said: part \"sağ dikme\", "
         "\"right side\", \"2. raf\", \"raflar\" (every shelf), \"sol kapak\", \"kapaklar\" (every front), \"gövde\" "
         "(the carcass), \"arkalık\", \"tezgah\"; material \"meşe rengi suntalam\", \"Suntalam Meşe\" or only a colour "
         "(\"ceviz\": the part's own type in that colour). A single part keeps it as its own exception (part_change), "
         "a whole group goes into the cabinet's settings (cabinet_update). A colour the library does not have yet is "
         "added to it. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "part", "material"),
         properties=lambda: {"name": name_schema(),
                             "part": {"type": "string", "minLength": 1, "description": tr(
                                 "The part as it is said: sağ dikme, 2. raf, raflar, kapaklar, gövde…")},
                             "material": {"type": "string", "minLength": 1, "description": tr(
                                 "The material as it is said: meşe rengi suntalam, MDF Lam Antrasit, ceviz…")}},
         examples=({"name": "Cabinet", "part": "sağ dikme", "material": "meşe rengi suntalam"},))
def part_material(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    model, parts = _parts_of(session, args["name"])
    target = part_words.part_target(args["part"], parts)
    if target is None:
        raise ApiError(tr("Which part is \"{part}\"? The cabinet has: {parts}.", part=args["part"],
                          parts=", ".join(local for _, _, local in parts)), "refused")
    spec = model["parameters"]
    current = spec.get(target.field, "") if target.field else next(
        (p.get("material", "") for p in model.get("parts", []) if p.get("role") in target.roles), "")
    library = _library(session)
    name, known = part_words.material_name(args["material"], library, current or spec.get("material", ""))
    if not name:
        raise ApiError(tr("Which material is \"{material}\"? Say its type and colour, e.g. \"meşe rengi suntalam\" "
                          "({types}).", material=args["material"], types=", ".join(bm.types(library))), "refused")
    answer = {"name": args["name"], "material": name, "added_to_library": not known,
              **({"setting": target.field} if target.field else {"parts": list(target.roles)})}
    if not known and not dry_run:
        _keep(session, library + [part_words.new_material(name, library)])
    if target.field:
        result = session.execute("cabinet_update", {"name": args["name"], "spec": {target.field: name}}, dry_run)
    else:
        result = session.execute("part_change", {"name": args["name"], "changes": [
            {"role": role, "key": "material", "value": name} for role in target.roles]}, dry_run)
    answer["result"] = result
    return answer
