"""What can be made: the templates (cabinets, solid-wood pieces, kitchens, room shapes) and the commands."""
from dataclasses import asdict
from typing import Any

from mobilya.i18n import tr
from ..registry import READ, REGISTRY, command

KINDS = ("cabinet", "solid", "kitchen", "room", "appliance")


def _properties() -> dict[str, Any]:
    return {"kind": {"type": "string", "enum": ["all", *KINDS], "default": "all", "description": tr(
        "Which templates: cabinet, solid (solid-wood pieces), kitchen, room (shapes), appliance (the catalogue) "
        "or all.")},
        "details": {"type": "boolean", "default": True, "description": tr(
            "Every value of every template; false: only the key, name and a few words.")}}


BRIEF = ("key", "name", "description", "kind", "kind_name", "elevation", "size", "variants", "walls", "units")


def _cabinets() -> list[dict[str, Any]]:
    from mobilya.domain.presets import PRESETS
    return [{"key": p.key, "name": p.title, "description": p.summary, "elevation": p.elevation,
             "values": dict(p.spec), "parameters": asdict(p.cabinet())} for p in PRESETS]


def _solids() -> list[dict[str, Any]]:
    from mobilya.domain.solid.model import kind_name
    from mobilya.domain.solid.presets import SOLID_PRESETS
    return [{"key": p.key, "kind": p.kind, "kind_name": kind_name(p.kind), "name": p.title,
             "description": p.summary, "values": dict(p.spec), "parameters": asdict(p.furniture())}
            for p in SOLID_PRESETS]


def _kitchens(session: Any) -> list[dict[str, Any]]:
    from mobilya.services.kitchen import TEMPLATES, kitchen_template, template_description, template_name
    result = []
    for key in TEMPLATES:
        room, units = kitchen_template(key, session.catalog.appliances)
        result.append({"key": key, "name": template_name(key), "description": template_description(key),
                       "walls": [w.length for w in room.walls], "units": len(units)})
    return result


def _rooms() -> list[dict[str, Any]]:
    from mobilya.domain.room import SHAPE_WALLS, SHAPES, shape_name
    return [{"key": key, "name": shape_name(key), "walls": list(SHAPE_WALLS[key])} for key in SHAPES]


def _appliances(session: Any) -> list[dict[str, Any]]:
    from mobilya.domain.appliances import kind_name, mount_name
    from mobilya.services.kitchen import variants
    return [{"key": a.key, "name": a.title, "kind": a.kind, "kind_name": kind_name(a.kind), "mount": a.mount,
             "mount_name": mount_name(a.mount), "size": [a.width, a.height, a.depth], "variants": list(variants(a))}
            for a in session.catalog.appliances]


@command("templates_list", "List the templates",
         "The ready-made starting points with all their values: cabinet templates, solid-wood pieces, kitchens, room "
         "shapes and the appliance catalogue.", access=READ, properties=_properties,
         examples=({"kind": "cabinet"},))
def templates_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    kind = args.get("kind", "all")
    builders = {"cabinet": _cabinets, "solid": _solids, "kitchen": lambda: _kitchens(session), "room": _rooms,
                "appliance": lambda: _appliances(session)}
    found = {key: builders[key]() for key in KINDS if kind in ("all", key)}
    if not args.get("details", True):
        found = {key: [{k: v for k, v in entry.items() if k in BRIEF} for entry in entries]
                 for key, entries in found.items()}
    return found


@command("commands_list", "List the commands",
         "Every command with its access level (read, model change or export) and whether it can be previewed.",
         access=READ)
def commands_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return {"commands": [{"name": c.name, "summary": tr(c.summary), "access": c.access, "undo_steps": c.undo_steps,
                          "needs_document": c.needs_document, "dry_run": c.dry_run or c.access == READ}
                         for c in sorted(REGISTRY.values(), key=lambda c: c.name)]}
