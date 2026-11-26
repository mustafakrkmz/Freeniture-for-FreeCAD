"""The kitchen room, appliances, whole kitchens from a template and fitting runs to their walls.

Each change is one call of the CAD layer the panel uses (``create_room``, ``update_room`` with the units
standing against the walls, ``create_kitchen``, ``change_units``): one FreeCAD transaction, one Undo step.
"""
from dataclasses import asdict
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import OPENING_KINDS, SHAPES, Room, new_opening, opening_name, preset
from mobilya.i18n import tr
from .. import preview
from ..registry import MODEL, ApiError, command
from ..schemas import cabinet_spec_schema, describe, label_schema, name_schema, placement_schema, room_schema, \
    slopes_schema
from .common import build_cabinet, check_label, check_length, check_placement


def _new_openings_schema() -> dict[str, Any]:
    item = {"type": "object", "required": ["kind"], "additionalProperties": False, "properties": {
        "kind": {"type": "string", "enum": list(OPENING_KINDS), "description": describe("Opening type")},
        "wall": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1, "description": describe("Wall")},
        "position": {"type": "number", "minimum": 0, "x-unit": "mm",
                     "description": describe("From the start of the wall", "mm", "Default: centred on the wall.")},
        "width": {"type": "number", "minimum": 0, "x-unit": "mm", "description": describe("Width", "mm")},
        "height": {"type": "number", "minimum": 0, "x-unit": "mm", "description": describe("Height", "mm")},
        "elevation": {"type": "number", "minimum": 0, "x-unit": "mm",
                      "description": describe("Height above the floor", "mm")},
        "depth": {"type": "number", "minimum": 0, "x-unit": "mm", "description": describe("Depth", "mm")},
        "hinge": {"type": "string", "enum": ["left", "right"], "description": describe("Hinge side")},
        "swing": {"type": "string", "enum": ["in", "out"], "description": describe("Opens")}}}
    return {"type": "array", "items": item, "description": tr(
        "Windows, doors, columns, niches, box-outs and service points to add; sizes not given take the usual ones.")}


def _room_properties(update: bool = False) -> dict[str, Any]:
    properties = {
        "shape": {"type": "string", "enum": list(SHAPES), "description": tr(
            "Room shape: single (one wall), l, u, galley or closed; the walls get the usual lengths.")},
        "wall_lengths": {"type": "array", "items": {"type": "number"}, "x-unit": "mm",
                         "description": describe("Wall lengths in order", "mm")},
        "wall_thickness": {"type": "number", "x-unit": "mm", "description": describe("Wall thickness", "mm")},
        "wall_height": {"type": "number", "x-unit": "mm", "description": describe("Wall height", "mm")},
        "galley_width": {"type": "number", "x-unit": "mm", "description": describe("Galley width", "mm")},
        "room": room_schema(),
        "add_openings": _new_openings_schema(),
        "slopes": slopes_schema(),
    }
    if update:
        properties["remove_openings"] = {"type": "array", "items": {"type": "integer"},
                                         "description": tr("Numbers of the openings to remove.")}
        properties["move_units"] = {"type": "boolean", "default": True, "description": tr(
            "Move the cabinets standing against the walls with them (as the panel does).")}
        properties["moves"] = {"type": "array", "description": tr(
            "Exactly which cabinets to move where (instead of move_units)."),
            "items": {"type": "object", "required": ["name", "placement"], "additionalProperties": False,
                      "properties": {"name": name_schema(), "spec": {"type": ["object", "null"]},
                                     "placement": placement_schema()}}}
    else:
        properties["label"] = label_schema()
    return properties


def _room_from(args: dict[str, Any], current: Room | None) -> Room:
    """The room the arguments describe: a whole room, a shape preset, or changes to the current room."""
    if args.get("room") is not None:
        room = Room.from_json(args["room"])
    elif args.get("shape") is not None or current is None:
        shape = args.get("shape") or (current.shape if current is not None else "single")
        values = {}
        for key, name in (("wall_thickness", "thickness"), ("wall_height", "height"), ("galley_width", "galley_width")):
            if key in args:
                values[name] = args[key]
        room = preset(shape, args.get("wall_lengths"), **values)
        if current is not None:
            room = Room(room.walls, room.layout, room.galley_width, current.origin, current.openings, room.shape,
                        current.slopes)
    else:
        room = current
        if any(key in args for key in ("wall_lengths", "wall_thickness", "wall_height", "galley_width")):
            data = room.to_json()
            for index, wall in enumerate(data["walls"]):
                if index < len(args.get("wall_lengths") or ()):
                    wall["length"] = args["wall_lengths"][index]
                if "wall_thickness" in args:
                    wall["thickness"] = args["wall_thickness"]
                if "wall_height" in args:
                    wall["height"] = args["wall_height"]
            if "galley_width" in args:
                data["galley_width"] = args["galley_width"]
            room = Room.from_json(data)
    if args.get("slopes") is not None:          # stage BP4: the sloped ceilings, all of them
        from dataclasses import replace
        from mobilya.domain.room import Slope
        room = replace(room, slopes=tuple(Slope(**{k: v for k, v in item.items() if k in Slope.__dataclass_fields__})
                                          for item in args["slopes"]))
    for number in args.get("remove_openings") or ():
        room = room.without_opening(int(number))
    for item in args.get("add_openings") or ():
        values = {k: v for k, v in item.items() if k not in ("kind", "wall")}
        wall = int(item.get("wall", 1))
        if wall > len(room.walls):
            raise ValueError(tr("{name}: wall {wall} does not exist.", name=opening_name(item["kind"]), wall=wall))
        room = room.with_opening(new_opening(room, item["kind"], wall, **values))
    return room


def _current_room(session: Any) -> Room | None:
    return session.room() if session.document and session.cad is not None else None


@command("room_create", "Create the kitchen room",
         "Adds the room: 1–4 walls from a shape (or a whole room) and its windows, doors and other openings, as "
         "see-through solids. One Undo step.",
         access=MODEL, undo_steps=1, properties=_room_properties,
         check=lambda session, args: (check_label(args.get("label")), _room_from(args, None)),
         examples=({"shape": "l", "wall_lengths": [3000, 2300],
                    "add_openings": [{"kind": "window", "wall": 2, "width": 800, "height": 1100, "elevation": 1100}]},))
def room_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    room = _room_from(args, None)
    if dry_run:
        return {"room": room.to_json(), "checks": preview.kitchen_findings(session, session.cabinets(), room)}
    cad = session.require_cad()
    document = session.document or cad.new_project(args.get("label") or tr("Kitchen"))
    result = cad.create_room(document, room.to_json())
    session.document = document
    return {"document": document, "name": result.get("name", ""), "room": room.to_json()}


def _check_room_update(session: Any, args: dict[str, Any]) -> None:
    current = None if session.light and args.get("room") is not None else session.room()
    if current is None and args.get("room") is None:
        raise ApiError(tr("The project has no room yet; create one first."), "not_found")
    _room_from(args, current)


@command("room_update", "Change the kitchen room",
         "Changes walls or openings; the cabinets standing against the walls move with them. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=lambda: _room_properties(True),
         check=_check_room_update, examples=({"wall_lengths": [3400]}, {"add_openings": [{"kind": "socket"}]},
                   {"slopes": [{"wall": 1, "knee": 1000, "angle": 45}]}))
def room_update(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.kitchen import room_moves
    if session.light and args.get("room") is not None and "moves" in args and not dry_run:
        session.cad.update_room(session.document, Room.from_json(args["room"]).to_json(), args["moves"])
        return {"document": session.document}
    current = session.room()
    room = _room_from(args, current)
    if "moves" in args:
        moves = list(args["moves"])
    elif args.get("move_units", True) and current is not None:
        moves = room_moves(current, room, session.cabinets())
    else:
        moves = []
    if dry_run:
        moved = {m["name"]: m["placement"] for m in moves}
        models = [{**m, "placement": moved.get(m["name"], m.get("placement"))} for m in session.cabinets()]
        return {"room": room.to_json(), "moves": moves, "checks": preview.kitchen_findings(session, models, room)}
    session.cad.update_room(session.document, room.to_json(), moves)
    return {"document": session.document, "room": room.to_json(), "moved": [m["name"] for m in moves]}


@command("room_delete", "Delete the kitchen room",
         "Deletes the walls and openings; the cabinets stay where they are. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True)
def room_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        current = session.room()
        if current is None:
            raise ApiError(tr("The project has no room yet; create one first."), "not_found")
        return {"room": current.to_json()}
    session.cad.delete_room(session.document)
    return {"document": session.document}


# ---------------------------------------------------------------------------------------------- kitchens
def _template_key() -> dict[str, Any]:
    from mobilya.services.kitchen import TEMPLATES
    return {"type": "string", "enum": list(TEMPLATES), "description": tr("Kitchen template (see templates_list).")}


# K+: an island or a peninsula added; November 2026: a wall filled by the planner, one module added.
KITCHEN_TITLES = ("Create kitchen", "Add island", "Add peninsula", "Fill a wall", "Add a kitchen module")


def _kitchen_properties() -> dict[str, Any]:
    unit = {"type": "object", "required": ["spec"], "additionalProperties": False,
            "properties": {"spec": cabinet_spec_schema(), "label": label_schema(), "placement": placement_schema()}}
    return {"template": _template_key(), "label": label_schema(),
            "new_project": {"type": "boolean", "default": True, "description": tr(
                "Build the kitchen in a new project (the open one is not changed).")},
            "room": room_schema(),
            "units": {"type": "array", "items": unit, "description": tr(
                "Instead of a template: the units to build, each with its parameters and position.")},
            "title": {"type": "string", "enum": list(KITCHEN_TITLES), "default": "Create kitchen",
                      "description": tr("Name of the step in FreeCAD's Undo list.")}}


def _kitchen_plan(session: Any, args: dict[str, Any]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """(room, units) of the kitchen: the template's (in the project's own sizes when it has cabinets) or given."""
    from mobilya.services.kitchen import RunStyle, kitchen_template
    if args.get("template") is not None:
        types = session.catalog.appliances
        models = [] if session.light else session.cabinets()
        try:
            room, units = kitchen_template(args["template"], types, RunStyle.from_models(models) if models else None)
        except ValueError:          # the project's own sizes do not suit the template: the usual sizes do
            room, units = kitchen_template(args["template"], types)
        return room.to_json(), units
    if not args.get("units"):
        raise ApiError(tr("Give a kitchen template or the units to build."), "invalid_arguments")
    room = Room.from_json(args["room"]).to_json() if args.get("room") is not None else None
    units = []
    for unit in args["units"]:
        check_label(unit.get("label"))
        check_placement(unit.get("placement"))
        units.append({"spec": asdict(build_cabinet({}, unit["spec"])), "label": unit.get("label"),
                      "placement": unit.get("placement")})
    return room, units


@command("kitchen_create", "Create a whole kitchen",
         "Builds the room and every cabinet and appliance unit of a kitchen template (or of the given units) in one "
         "Undo step, by default in a new project.",
         access=MODEL, undo_steps=1, properties=_kitchen_properties, check=lambda session, args: (
             check_label(args.get("label")), _kitchen_plan(session, args)),
         examples=({"template": "l_30_23"},))
def kitchen_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.kitchen import template_name
    room, units = _kitchen_plan(session, args)
    label = args.get("label") or (template_name(args["template"]) if args.get("template") else tr("Kitchen"))
    new = args.get("new_project", True)
    if dry_run:
        models = [preview.model_of(f"Unit{index}", u.get("label") or "", Cabinet(**u["spec"]), u.get("placement") or {})
                  for index, u in enumerate(units)]
        return {"room": room, "label": label,
                "units": [{"label": u.get("label"), "placement": u.get("placement"), "parameters": u["spec"],
                           "warnings": preview.warnings(Cabinet(**u["spec"]))} for u in units],
                "checks": preview.kitchen_findings(session, models, Room.from_json(room) if room else None)}
    cad = session.require_cad()
    # The panel decides itself (it asks first); otherwise a new project unless new_project is false.
    document = session.document if session.light or not new else None
    document = document or cad.new_project(label)
    title = args.get("title", "Create kitchen")
    if title != "Create kitchen":
        names = cad.create_kitchen(document, room, units, title)["names"]
    else:
        names = cad.create_kitchen(document, room, units)["names"]
    session.document = document
    return {"document": document, "names": list(names), "label": label}


def _fit_properties() -> dict[str, Any]:
    return {"codes": {"type": "array", "items": {"type": "string"}, "description": tr(
        "Only the suggestions with these codes (from checks_run); default: every fit-to-wall suggestion.")}}


def _fit_changes(session: Any, args: dict[str, Any]) -> tuple[list, list]:
    """(chosen findings, (model, parameters, placement) per unit): one fix per unit, as 'Fix all' does."""
    from mobilya.domain.kitchen import apply_changes
    from mobilya.services.kitchen import findings
    room = session.room()
    wanted = set(args.get("codes") or ())
    chosen, units = [], set()
    for finding in findings(room, session.cabinets(), session.catalog.appliances):
        if not finding.fixable or finding.subject in units:
            continue
        if (wanted and finding.code in wanted) or (not wanted and finding.code.startswith("fit_")):
            chosen.append(finding)
            units.add(finding.subject)
    changes = [change for finding in chosen for change in finding.changes]
    return chosen, apply_changes(session.cabinets(), changes, room) if changes else []


@command("kitchen_fit", "Fit the runs to their walls",
         "Closes the gaps at the walls with fillers or wider cabinets, as the Room tab's 'Fix all' does. One Undo "
         "step.", access=MODEL, undo_steps=1, needs_document=True, properties=_fit_properties)
def kitchen_fit(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    chosen, moved = _fit_changes(session, args)
    plan = [{"name": model["name"], "spec": parameters, "placement": placement} for model, parameters, placement in moved]
    fixes = [preview.finding_data(f) for f in chosen]
    if dry_run or not plan:
        return {"fixes": fixes, "units": plan}
    session.cad.change_units(session.document, plan, "Fit run to wall")
    return {"document": session.document, "fixes": fixes, "names": [u["name"] for u in plan],
            "done": [f.done for f in chosen if f.done]}


# ---------------------------------------------------------------------------------------------- the smart kitchen
def _wall_schema() -> dict[str, Any]:
    return {"type": "integer", "minimum": 1, "maximum": 4, "default": 1, "description": tr("The wall (1–4).")}


def _plan_properties() -> dict[str, Any]:
    from mobilya.services.kitchen_planner import WANTS
    return {"wall": _wall_schema(),
            "include": {"type": "array", "items": {"type": "string", "enum": list(WANTS)}, "default": list(WANTS),
                        "description": tr("What the wall gets: fridge (a tall unit at an end), cooking (oven, hob and "
                                          "hood), sink (sink and dishwasher), wall_units (wall cabinets).")},
            "seed": {"type": "integer", "minimum": 0, "default": 0, "description": tr(
                "0: the usual arrangement; another number: another sensible one (the fridge at the other end, the "
                "sink and the hob swapped, other widths).")}}


def _plan(session: Any, args: dict[str, Any]) -> tuple[Any, Any]:
    from mobilya.services.kitchen import RunStyle
    from mobilya.services.kitchen_planner import WANTS, plan_wall
    room = session.room()
    if room is None:
        raise ApiError(tr("The project has no room: create it first (room_create)."), "refused")
    models = session.cabinets()
    try:
        plan = plan_wall(room, models, int(args.get("wall", 1)), RunStyle.from_models(models),
                         session.catalog.appliances, args.get("include", WANTS), int(args.get("seed", 0)))
    except ValueError as exc:
        raise ApiError(str(exc), "refused") from exc
    return room, plan


@command("kitchen_plan", "Fill a kitchen wall smartly",
         "Fills the free part of a wall of the room as a kitchen is planned: the fridge (a tall unit) at an end, the "
         "sink under the window with the dishwasher beside it, worktop between the sink and the hob, the hob 300 mm or "
         "more from a wall or a tall unit with drawers beside it and a hood above, the rest in standard widths; wall "
         "cabinets where there is no window. What the kitchen already has is not added again. dry_run shows the plan "
         "and the work triangle; another seed gives another arrangement. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=_plan_properties,
         check=lambda session, args: _plan(session, args), examples=({"wall": 1}, {"wall": 2, "seed": 3}))
def kitchen_plan(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.kitchen_planner import planned_models, triangle
    room, plan = _plan(session, args)
    models = session.cabinets()
    units = plan.items(room, (m.get("label", "") for m in models))
    found = triangle(planned_models(room, plan, models))
    answer = {"wall": plan.wall, "modules": [{"module": p.module, "offset": p.offset, "width": p.width, "row": p.row}
                                              for p in plan.units],
              "summary": plan.summary(), "notes": plan.notes, "triangle": found.text() if found else None}
    if dry_run or not units:
        return answer
    names = session.cad.create_kitchen(session.document, None, units, "Fill a wall")["names"]
    return {**answer, "document": session.document, "names": list(names)}


def _module_properties() -> dict[str, Any]:
    from mobilya.services.kitchen_planner import MODULES
    return {"wall": _wall_schema(),
            "module": {"type": "string", "enum": list(MODULES), "description": tr(
                "drawers, doors (base cabinets), sink, dishwasher, cooking (oven and hob), fridge, pantry (tall), "
                "wall (a wall cabinet), hood.")},
            "width": {"type": "number", "minimum": 0, "x-unit": "mm", "default": 0, "description": tr(
                "0: the module's usual width.")},
            "wall_unit": {"type": "boolean", "default": False, "description": tr(
                "A wall cabinet of its width above it (a hood above the hob), where the wall is free.")}}


def _module(session: Any, args: dict[str, Any]) -> list[dict[str, Any]]:
    from mobilya.services.kitchen import RunStyle
    from mobilya.services.kitchen_planner import module_units
    room = session.room()
    if room is None:
        raise ApiError(tr("The project has no room: create it first (room_create)."), "refused")
    models = session.cabinets()
    try:
        return module_units(room, models, int(args.get("wall", 1)), args["module"], RunStyle.from_models(models),
                            session.catalog.appliances, float(args.get("width", 0) or 0), bool(args.get("wall_unit")))
    except ValueError as exc:
        raise ApiError(str(exc), "refused") from exc


@command("kitchen_module", "Add a kitchen module",
         "Adds one module at the next free place of a wall of the room, in the run's sizes and style: a drawer or door "
         "base cabinet, a sink cabinet, a dishwasher, oven and hob, a fridge or pantry tall unit, a wall cabinet or a "
         "hood; with wall_unit a wall cabinet (a hood) above it. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=_module_properties, required=("module",),
         check=lambda session, args: _module(session, args), examples=({"wall": 1, "module": "drawers"},))
def kitchen_module(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    units = _module(session, args)
    answer = {"units": [{"label": u["label"], "placement": u["placement"]} for u in units]}
    if dry_run:
        return answer
    names = session.cad.create_kitchen(session.document, None, units, "Add a kitchen module")["names"]
    return {**answer, "document": session.document, "names": list(names)}


def _appliance_properties() -> dict[str, Any]:
    return {"appliance": {"type": "string", "minLength": 1, "description": tr(
                "Catalogue key of the appliance, e.g. fridge_builtin_178, oven_60, dishwasher_60_integrated, hob_60.")},
            "variant": {"type": "string", "enum": ["base", "tall", "wall", "slot", "worktop"], "description": tr(
                "Where it goes: in a base, tall or wall cabinet, a slot of the run or the worktop.")},
            "host": {**name_schema(), "description": tr(
                "A cabinet of the project to put it into instead of a new unit: the worktop of a base cabinet for a "
                "hob or a sink, a tall or base cabinet for a built-in oven, microwave or fridge.")},
            "wall": {"type": ["string", "integer"], "description": tr(
                "In a room: the wall number (1–4), 'auto' for the next free wall or 'free' for no wall.")},
            "offset": {"type": "number", "minimum": 0, "x-unit": "mm", "description": tr(
                "In a room: distance from the start of the wall (mm); default: the next free place.")},
            "label": label_schema()}


def _appliance_unit(session: Any, args: dict[str, Any]) -> dict[str, Any]:
    """What adding the appliance changes: a host cabinet, or a new unit at the next free place (the panel's step
    works it out the same way, ``services.kitchen.plan_appliance``); a place where it does not go is refused with the
    reason and what to send instead."""
    from mobilya.domain.appliances import find_type
    from mobilya.services.kitchen import Refusal, plan_appliance
    appliance = find_type(session.catalog.appliances, args["appliance"])
    if appliance is None:
        raise ApiError(tr("Unknown appliance: {key}", key=args["appliance"]), "not_found")
    check_label(args.get("label"))
    check_length(args.get("offset"), tr("Distance from the start of the wall") + " (offset)")
    if args.get("host"):
        session.cabinet(args["host"])          # an unknown name is "not found", as everywhere
    try:
        plan = plan_appliance(session.room(), session.cabinets(), session.catalog.appliances, appliance,
                              args.get("variant"), args.get("wall", "auto"), args.get("offset"), args.get("host"),
                              label=args.get("label"))
    except Refusal as exc:
        tries = "; ".join(f"{fix.text} ({', '.join(f'{k}={v}' for k, v in fix.values)})" for fix in exc.fixes)
        raise ApiError(str(exc) + (" " + tr("Try: {fixes}.", fixes=tries) if tries else ""), "refused") from exc
    return {"host": plan.host, "spec": plan.spec, "label": plan.label, "placement": plan.placement}


@command("appliance_add", "Add an appliance",
         "Adds the slot or appliance cabinet an appliance needs at the next free place (a hood over the hob), or puts "
         "it into the cabinet given as host: a hob or sink into its worktop, a built-in oven, microwave or fridge "
         "into a tall or base cabinet. A full wall is refused with the walls or the narrower model that fit. One Undo "
         "step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=_appliance_properties, required=("appliance",),
         check=_appliance_unit, examples=({"appliance": "fridge_builtin_178"}, {"appliance": "hob_60",
                                                                                "host": "Cabinet002"}))
def appliance_add(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    plan = _appliance_unit(session, args)
    spec = plan["spec"]
    if plan["host"] is not None:
        model = plan["host"]
        if dry_run:
            return {"host": model["name"], "parameters": asdict(spec), "warnings": preview.warnings(spec)}
        session.cad.resize_cabinet(session.document, model["name"], spec, model.get("label"), model.get("placement"))
        return {"document": session.document, "name": model["name"], "host": True}
    if dry_run:
        result = preview.cabinet_preview(spec, plan["label"], preview.next_unit_id(session), plan["placement"]["z"])
        result["placement"] = plan["placement"]
        return result
    name = session.cad.create_cabinet(session.document, spec, plan["label"], plan["placement"])["name"]
    return {"document": session.document, "name": name, "label": plan["label"], "placement": plan["placement"]}
