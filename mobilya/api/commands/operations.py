"""A board's own machining (October 2026): grooves, rabbets and holes on single parts, and the workshop's templates.

The operations of a part are its ``ops`` exception (``mobilya.domain.operations``), so ``part_change`` sets them as
well; ``part_operations`` adds a template (or operations) to several parts at once, keeping what they have. A template
is kept in the user data folder (``services.operation_templates``) and fits every board: it is written with faces A/B
and edges L1/L2/S1/S2.
"""
from typing import Any

from mobilya.domain.operations import describe as describe_operation, parse_operations
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import operation_templates as store
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import name_schema
from .parts import _change, _planned, _role_schema, _Target

OPERATIONS_TEXT = ("Operations, one per ';': groove face=A edge=L1 at=10 width=15 depth=10; rabbet face=B edge=S2 "
                   "width=10 depth=9; hole face=A edge=L1 at=37 start=50 diameter=5 depth=12 count=5 pitch=32. Faces "
                   "A/B are the two large faces, edges L1/L2 the long ones and S1/S2 the short ones; start/length run "
                   "along the edge (length 0 = to the end). Edge profiles run along a whole edge: chamfer face=A edge=L1 "
                   "width=3 (45°), roundover face=B edge=L1 width=6 (a radius), cove face=A edge=S2 width=8 (a hollow); "
                   "a profiled edge is not edge banded.")


def _operations_schema() -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "maxLength": 2000, "description": tr(OPERATIONS_TEXT)}


def _items(text: str) -> list[dict[str, Any]]:
    return [{"text": op.text(), "description": describe_operation(op)} for op in parse_operations(text)]


def _own(session: Any) -> dict[str, str]:
    try:
        return store.templates(session.settings.data_dir)
    except FurnitureError as exc:
        raise ApiError(str(exc), "invalid_arguments") from exc


@command("operation_template_list", "List the machining templates",
         "The workshop's own templates of grooves, rabbets and holes (kept in the user data folder), each with its "
         "operations in words.", access=READ, examples=({},))
def operation_template_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return {"templates": [{"name": name, "operations": text, "items": _items(text)}
                          for name, text in _own(session).items()]}


def _check_save(session: Any, args: dict[str, Any]) -> None:
    store.check_name(args["template"])
    parse_operations(args["operations"])


@command("operation_template_save", "Save a machining template",
         "Keeps a set of grooves, rabbets and holes under a name, to put on any board later. A template with the same "
         "name and other operations is replaced only with replace.",
         access=EXPORT, required=("template", "operations"), check=_check_save,
         properties=lambda: {"template": {"type": "string", "minLength": 1, "maxLength": store.MAX_NAME,
                                          "description": tr("Name of the template.")},
                             "operations": _operations_schema(),
                             "replace": {"type": "boolean", "default": False,
                                         "description": tr("Replace a template with the same name.")}},
         examples=({"template": "Arka kanal 8", "operations": "groove face=B edge=L2 at=16 width=8 depth=10"},))
def operation_template_save(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    name = store.check_name(args["template"])
    if dry_run:
        current = _own(session).get(name)
        text = "; ".join(op.text() for op in parse_operations(args["operations"]))
        if current is not None and current != text and not args.get("replace"):
            raise ApiError(tr("A machining template '{name}' already exists with other operations; nothing was "
                              "replaced.", name=name), "exists")
        return {"template": name, "result": "unchanged" if current == text else "replaced" if current else "added"}
    try:
        result = store.save(session.settings.data_dir, name, args["operations"], bool(args.get("replace")))
    except FurnitureError as exc:
        raise ApiError(str(exc), "exists") from exc
    return {"template": name, "result": result}


@command("operation_template_delete", "Remove a machining template",
         "Removes one of the workshop's machining templates; the parts that took it keep their operations.",
         access=EXPORT, required=("template",),
         properties=lambda: {"template": {"type": "string", "description": tr("Name of the template.")}},
         examples=({"template": "Arka kanal 8"},))
def operation_template_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if args["template"] not in _own(session):
        raise ApiError(tr("There is no machining template '{name}'.", name=args["template"]), "not_found")
    if not dry_run:
        store.delete(session.settings.data_dir, args["template"])
    return {"template": args["template"], "removed": not dry_run}


def _changes(session: Any, args: dict[str, Any]) -> list[dict[str, Any]]:
    if bool(args.get("template")) == bool(args.get("operations")):
        raise ValueError(tr("Give a template or operations (one of them)."))
    text = args.get("operations")
    if args.get("template"):
        text = _own(session).get(args["template"])
        if text is None:
            raise ValueError(tr("There is no machining template '{name}'.", name=args["template"]))
    target = _Target(session, args["name"])
    if target.solid:
        raise ValueError(tr("{part} follows the rules only; it has no part settings.", part=args["name"]))
    table = target.spec.overrides_by_role()
    changes = []
    for role in args["roles"]:
        current = "" if args.get("replace") else table.get(role, {}).get("ops", "")
        changes.append({"role": role, "key": "ops", "value": store.combined(current, text)})
    return changes


def _check_apply(session: Any, args: dict[str, Any]) -> None:
    changes = _changes(session, args)
    if not session.light:            # the same check as part_change: off the board, a connector hole met
        _planned(session, {"name": args["name"], "changes": changes})


@command("part_operations", "Put grooves, rabbets or holes on parts",
         "Adds a machining template (or operations) to one or more parts of a cabinet, after the operations they "
         "have (replace: instead of them). Checked like every part exception: an operation off the board, or one that "
         "meets a connector hole (Minifix, dowel, hinge plate, shelf pin), is refused with the reason. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name", "roles"), check=_check_apply,
         properties=lambda: {"name": name_schema(),
                             "roles": {"type": "array", "minItems": 1, "items": _role_schema(),
                                       "description": tr("The parts (roles, from part_adjustable).")},
                             "template": {"type": "string", "description": tr("A saved machining template.")},
                             "operations": _operations_schema(),
                             "replace": {"type": "boolean", "default": False,
                                         "description": tr("Replace the parts' operations instead of adding.")}},
         examples=({"name": "Cabinet", "roles": ["left", "right"],
                    "operations": "groove face=B edge=L2 at=16 width=8 depth=10"},))
def part_operations(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return _change(session, {"name": args["name"], "changes": _changes(session, args)}, dry_run, "Change part")
