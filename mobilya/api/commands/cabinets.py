"""Cabinets: create from a template or a specification, change, move, duplicate, delete; several at once.

Each change is one call of the CAD layer the panel uses (``LocalCad.create_cabinet``, ``resize_cabinet``,
``delete_cabinet``, ``change_units``), so it is one FreeCAD transaction and one Undo step.
"""
from dataclasses import asdict
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.i18n import tr
from .. import preview
from ..registry import MODEL, ApiError, command
from ..schemas import cabinet_spec_schema, label_schema, name_schema, placement_schema
from .common import (
    build_cabinet, cabinet_base, check_label, check_length, check_placement, full_spec, merged_placement, next_label,
)

RUN_TITLES = ("Resize cabinet", "Move cabinet", "Fit run to wall", "Change kitchen units",
              "Change hardware",      # stage F: supplier systems for every cabinet of the project
              "Drawer in a gap",      # a drawer put into (or taken out of) a gap found by a click
              "Put into a space",     # November 2026: the bound part page's card for a space of a cabinet
              "Apply production rules",   # a production rule set applied
              "Change materials",
              "Apply defaults",           # November 2026: the settings centre's defaults on chosen cabinets
              "Align the handles",
              "Bend an edge",             # November 2026: a vertical edge bent round by kerfs in the side
              "Change the drawer heights",    # November 2026: a drawer's front height on "This part"
              "Apply hole template",      # a hole template given to one or every cabinet
              "Use own connector",        # the workshop's connector made the connector of one or every cabinet
                "Split the back",           # November 2026: a back split as the packing suggests
                "Drill the holes", "Remove the holes from the 3D model")      # every cabinet's 3D holes       # every handle of a cabinet at the top, in the centre, at the bottom         # the material management: materials and thicknesses of every cabinet


def _preset_key() -> dict[str, Any]:
    from mobilya.domain.presets import PRESETS
    return {"type": "string", "enum": [p.key for p in PRESETS],
            "description": tr("Template to start from (see templates_list); spec overrides its values.")}


def _create_properties() -> dict[str, Any]:
    return {
        "preset": _preset_key(),
        "spec": cabinet_spec_schema(),
        "label": label_schema(),
        "placement": placement_schema("Exact position; without it the cabinet goes to the next free place of its "
                                      "run (or of its wall in a room)."),
        "elevation": {"type": "number", "x-unit": "mm", "description": tr(
            "Height of the cabinet's underside above the floor for the automatic position (mm); default: the "
            "template's (wall cabinets hang)." )},
        "wall": {"type": ["string", "integer"], "description": tr(
            "In a room: the wall number (1–4), 'auto' for the next free wall or 'free' for no wall.")},
        "offset": {"type": "number", "minimum": 0, "x-unit": "mm", "description": tr(
            "In a room: distance from the start of the wall (mm); default: the next free place.")},
        "other_wall": {"type": "boolean", "default": False, "description": tr(
            "After a corner unit with its corner on the left: continue along the other wall of the corner.")},
    }


def _new_cabinet(session: Any, args: dict[str, Any]) -> tuple[Cabinet, Any]:
    base, preset = cabinet_base(args)
    return build_cabinet(base, args.get("spec")), preset


def check_handles(spec: Cabinet, before: Cabinet | None = None) -> None:
    """November 2026: a bar handle longer than a door or a drawer front allows was applied and the handle left out
    without a word: refused with the reason, unless the cabinet had that problem already (an older project)."""
    from mobilya.domain.drilling import handle_choice_misfits
    new = handle_choice_misfits(spec, before)      # only what the handle choice made (not a door made narrower)
    if new:
        raise ValueError(new[0] + " " + tr("Nothing was changed; choose a shorter hole spacing."))


def _check_create(session: Any, args: dict[str, Any]) -> None:
    check_handles(_new_cabinet(session, args)[0])
    check_label(args.get("label"))
    check_placement(args.get("placement"))
    check_length(args.get("elevation"), tr("Height above the floor") + " (elevation)")
    check_length(args.get("offset"), tr("Distance from the start of the wall") + " (offset)")
    wall = args.get("wall", "auto")
    if wall not in ("auto", "free") and not (isinstance(wall, int) and not isinstance(wall, bool) and 1 <= wall <= 4):
        raise ValueError(tr("In a room: the wall number (1–4), 'auto' for the next free wall or 'free' for no wall."))


def _placement_for(session: Any, spec: Cabinet, args: dict[str, Any], preset: Any, skip: str | None = None
                   ) -> dict[str, float]:
    elevation = float(args.get("elevation", preset.elevation if preset is not None else 0.0))
    if args.get("placement") is not None:
        given = dict(args["placement"])
        given.setdefault("z", elevation)
        return {k: float(given.get(k, 0.0)) for k in ("x", "y", "z", "rotation")}
    return preview.auto_placement(session, spec, elevation, args.get("wall", "auto"), args.get("offset"),
                                  bool(args.get("other_wall")), skip)


def _label_for(session: Any, args: dict[str, Any], preset: Any) -> str:
    if args.get("label"):
        return args["label"].strip()
    labels = [c.get("label", "") for c in session.cabinets()]
    if preset is not None:
        return next_label(preset.title, labels)
    return tr("Cabinet {number}", number=len(labels) + 1)


def _with_new(session: Any, name: str, label: str, spec: Cabinet, placement: dict[str, float],
              replace: str | None = None) -> list[dict[str, Any]]:
    models = [c for c in session.cabinets() if c.get("name") != replace]
    return models + [preview.model_of(name, label, spec, placement)]


@command("cabinet_create", "Create a cabinet",
         "Adds a cabinet from a template and/or parameters. Without a position it goes next to the cabinets of its "
         "run, like the panel's automatic position. One Undo step.",
         access=MODEL, undo_steps=1, properties=_create_properties, check=_check_create,
         examples=({"preset": "kitchen_base", "spec": {"width": 450}},
                   {"spec": {"width": 800, "height": 2000, "depth": 400, "shelf_count": 4}, "label": "Bookcase"}))
def cabinet_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    spec, preset = _new_cabinet(session, args)
    if session.light and not dry_run:       # the panel's own call: everything is decided already
        document = session.document or session.require_cad().new_project()
        name = session.cad.create_cabinet(document, spec, args.get("label"), args.get("placement"))["name"]
        session.document = document
        return {"document": document, "name": name}
    label = _label_for(session, args, preset)
    placement = _placement_for(session, spec, args, preset)
    if dry_run:
        result = preview.cabinet_preview(spec, label, preview.next_unit_id(session), placement["z"])
        result["placement"] = placement
        result["checks"] = preview.kitchen_findings(session, _with_new(session, "(new)", label, spec, placement))
        return result
    cad = session.require_cad()
    document = session.document or cad.new_project()
    name = cad.create_cabinet(document, spec, label, placement)["name"]
    session.document = document
    session.changed()
    return {"document": document, "name": name, "label": label, "placement": placement,
            "unit_id": preview.project_units(session).get(name, ""), "part_count": len(spec.parts()),
            "warnings": preview.warnings(spec)}


# ---------------------------------------------------------------------------------------------- change
def _update_properties() -> dict[str, Any]:
    return {"name": name_schema(), "spec": cabinet_spec_schema(), "label": label_schema(),
            "placement": placement_schema("New position; the values not given stay as they are."),
            "keep_run": {"type": "boolean", "default": True, "description": tr(
                "When the cabinet gets wider or narrower, move the cabinets standing against it on the right so the "
                "run stays closed (as the panel does).")}}


def _changed(session: Any, args: dict[str, Any]) -> tuple[Cabinet, dict[str, Any] | None]:
    """(new spec, current model or None when the call gives everything, as the panel does)."""
    spec = args.get("spec") or {}
    # The panel's own call: a whole specification, label and position as given (missing = unchanged).
    if session.light and full_spec(spec) and not args.get("keep_run", True):
        return build_cabinet({}, spec), None
    model = session.cabinet(args["name"])
    return build_cabinet(model["parameters"], spec), model


def _check_update(session: Any, args: dict[str, Any]) -> None:
    spec, model = _changed(session, args)
    if model is None:                               # the panel's whole specification: the cabinet as it is now
        model = next((m for m in session.cabinets() if m["name"] == args["name"]), None)
    check_handles(spec, Cabinet.of(model["parameters"]) if model is not None else None)
    check_label(args.get("label"))
    check_placement(args.get("placement"))


@command("cabinet_update", "Change a cabinet",
         "Changes parameters, name or position of a cabinet; only the values given change. Every part keeps its "
         "identity. One Undo step (with the neighbours it moves).",
         access=MODEL, undo_steps=1, needs_document=True, properties=_update_properties, required=("name",),
         check=_check_update, examples=({"name": "Cabinet001", "spec": {"width": 900, "door_count": 2}},))
def cabinet_update(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.project import room_in_run
    spec, model = _changed(session, args)
    name = args["name"]
    document = session.document
    if model is None:
        session.cad.resize_cabinet(document, name, spec, args.get("label"), args.get("placement"))
        return {"document": document, "name": name, "moved": []}
    label = args["label"].strip() if args.get("label") else model.get("label")
    placement = merged_placement(model.get("placement", {}), args.get("placement"))
    followers = []
    delta = 0.0
    if args.get("keep_run", True):
        placement, delta, followers = room_in_run(session.cabinets(), model, spec, placement)
    if dry_run:
        result = preview.cabinet_preview(spec, label, preview.project_units(session).get(name, ""), placement["z"],
                                         None)
        models = _with_new(session, name, label, spec, placement, replace=name)
        moved = {other["name"]: target for other, target in followers}
        models = [{**m, "placement": moved.get(m["name"], m.get("placement"))} for m in models]
        result.update(placement=placement, moves=[{"name": n, "placement": p} for n, p in moved.items()],
                      checks=preview.kitchen_findings(session, models))
        return result
    if followers:
        units = [{"name": name, "spec": asdict(spec), "label": label, "placement": placement}]
        units += [{"name": other["name"], "placement": target} for other, target in followers]
        session.cad.change_units(document, units, "Resize cabinet")
    else:
        session.cad.resize_cabinet(document, name, spec, label, placement)
    return {"document": document, "name": name, "label": label, "placement": placement,
            "moved": [other["name"] for other, _ in followers], "distance": round(delta, 3),
            "warnings": preview.warnings(spec)}


def _move_properties() -> dict[str, Any]:
    return {"name": name_schema(), "placement": placement_schema("New position; the values not given stay as "
                                                                 "they are.")}


def _check_move(session: Any, args: dict[str, Any]) -> None:
    session.cabinet(args["name"])
    check_placement(args["placement"])


@command("cabinet_move", "Move a cabinet",
         "Moves or turns a cabinet without changing it (the worktops follow). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=_move_properties, required=("name", "placement"),
         check=_check_move, examples=({"name": "Cabinet001", "placement": {"x": 1200}},))
def cabinet_move(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    model = session.cabinet(args["name"])
    placement = merged_placement(model.get("placement", {}), args["placement"])
    if dry_run:
        spec = Cabinet.of(model["parameters"])
        models = _with_new(session, model["name"], model.get("label", ""), spec, placement, replace=model["name"])
        return {"name": model["name"], "placement": placement, "checks": preview.kitchen_findings(session, models)}
    session.cad.change_units(session.document, [{"name": model["name"], "placement": placement}], "Move cabinet")
    return {"document": session.document, "name": model["name"], "placement": placement}


def _check_name(session: Any, args: dict[str, Any]) -> None:
    if not session.light:
        session.cabinet(args["name"])


@command("cabinet_delete", "Delete a cabinet",
         "Deletes a cabinet and its parts; FreeCAD's Undo brings it back. Its production number is never given "
         "again. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=lambda: {"name": name_schema()},
         required=("name",), check=_check_name)
def cabinet_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    name = args["name"]
    if dry_run:
        model = session.cabinet(name)
        return {"name": name, "label": model.get("label", ""), "part_count": model.get("part_count", 0),
                "checks": preview.kitchen_findings(session, [c for c in session.cabinets() if c["name"] != name])}
    session.cad.delete_cabinet(session.document, name)
    return {"document": session.document, "name": name}


@command("cabinet_duplicate", "Duplicate a cabinet",
         "Adds a copy of a cabinet at the next free place of its run (or its wall). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True,
         properties=lambda: {"name": name_schema(), "label": label_schema()}, required=("name",),
         check=lambda session, args: (session.cabinet(args["name"]), check_label(args.get("label"))))
def cabinet_duplicate(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services.project import next_position
    model = session.cabinet(args["name"])
    spec = Cabinet.of(model["parameters"])
    z = model.get("placement", {}).get("z", 0.0)
    room = session.room()
    target = None
    if room is not None:
        target = preview.auto_placement(session, spec, z, "auto", None)
    target = target or next_position(session.cabinets(), spec, z)
    label = args.get("label") or tr("{name} copy", name=model.get("label", tr("Cabinet")))
    if dry_run:
        result = preview.cabinet_preview(spec, label, preview.next_unit_id(session), z)
        result["placement"] = target
        return result
    name = session.cad.create_cabinet(session.document, spec, label, target)["name"]
    return {"document": session.document, "name": name, "label": label, "placement": target}


# ---------------------------------------------------------------------------------------------- several
def _units_properties() -> dict[str, Any]:
    unit = {"type": "object", "additionalProperties": False, "required": ["name"],
            "properties": {"name": name_schema(), "spec": cabinet_spec_schema(), "label": label_schema(),
                           "placement": placement_schema("New position; the values not given stay as they are.")}}
    return {"units": {"type": "array", "minItems": 1, "items": unit, "description": tr(
                "The cabinets to change; each one only with the values given.")},
            "title": {"type": "string", "enum": list(RUN_TITLES), "default": "Change kitchen units",
                      "description": tr("Name of the step in FreeCAD's Undo list.")}}


def _units(session: Any, args: dict[str, Any]) -> list[dict[str, Any]]:
    """Each unit as the CAD layer takes it: a full specification (or None: unchanged) and a full position."""
    result = []
    for unit in args["units"]:
        spec = unit.get("spec")
        placement = unit.get("placement")
        label = unit.get("label")
        check_label(label)
        check_placement(placement)
        if (spec is None or full_spec(spec)) and (placement is None or {"x", "y", "z", "rotation"} <= set(placement)):
            # Nothing to read from the model: unchanged values stay as they are (None).
            result.append({"name": unit["name"], "spec": asdict(build_cabinet({}, spec)) if spec is not None else None,
                           "label": label, "placement": placement})
            continue
        model = session.cabinet(unit["name"])
        full = asdict(build_cabinet(model["parameters"], spec)) if spec is not None else None
        result.append({"name": unit["name"], "spec": full, "label": label,
                       "placement": merged_placement(model.get("placement", {}), placement) if placement else None})
    return result


def _check_units(session: Any, args: dict[str, Any]) -> None:
    models = {m["name"]: m for m in session.cabinets()}
    for unit in _units(session, args):
        if unit["spec"] is not None:
            model = models.get(unit["name"])
            check_handles(Cabinet(**unit["spec"]), Cabinet.of(model["parameters"]) if model is not None else None)


@command("units_change", "Change several cabinets at once",
         "Changes or moves several cabinets in one step (fit a run to its wall, close a run). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, properties=_units_properties, required=("units",),
         check=lambda session, args: _check_units(session, args))
def units_change(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    units = _units(session, args)
    if dry_run:
        changed = {u["name"]: u for u in units}
        models = []
        for model in session.cabinets():
            unit = changed.get(model["name"])
            if unit is None:
                models.append(model)
                continue
            spec = Cabinet(**(unit["spec"] or model["parameters"]))
            models.append(preview.model_of(model["name"], unit["label"] or model.get("label", ""), spec,
                                           unit["placement"] or model.get("placement", {})))
        return {"units": units, "checks": preview.kitchen_findings(session, models),
                "warnings": {u["name"]: preview.warnings(Cabinet(**u["spec"])) for u in units if u["spec"]}}
    title = args.get("title", "Change kitchen units")
    if title not in RUN_TITLES:
        raise ApiError(tr("Unknown panel operation."), "invalid_arguments")
    names = session.cad.change_units(session.document, [{k: v for k, v in u.items() if k != "label" or v is not None}
                                                        for u in units], title)
    return {"document": session.document, "names": list(names)}
