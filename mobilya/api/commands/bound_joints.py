"""Joints of the bound parts (stage BP3): a rule per face, from the workshop's rule sets.

``bound_joints_set`` gives a bound part a rule set, a rule for all its faces, rules for single faces and the sizes of
its dowels and cam locks (the cabinets' sizes; one Undo step;
the dry run plans the joints against the project and returns what every face would get), ``bound_joints_reset`` takes
the exceptions away (back to the rule set, to the workshop's default set, or no joints), ``bound_joints`` reads what
every face of every copy got. ``joint_set_*`` manage the rule sets (the ones that ship with Freeniture and the workshop's
own, kept in the user data folder; nothing replaced silently). The joints of a bound part are also part of its
specification (``joints`` in ``bound_create`` / ``bound_update``).
"""
from dataclasses import replace
from typing import Any

from mobilya.domain.bound import rules as joint_rules
from mobilya.domain.bound.rules import FACES, KINDS, JointRule, Joints, JointSet
from mobilya.domain.cabinet import DOWEL_SIZES, MINIFIX_SIZES
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import bound as service
from mobilya.services import bound_joints as joints_service
from ..files import plan, resolve, write
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import overwrite_schema, path_schema
from .bound import _model, _name_schema


# ---------------------------------------------------------------------------------------------- schemas
def rule_schema(nullable: bool = False) -> dict[str, Any]:
    return {"type": ["string", "object", "null"] if nullable else ["string", "object"], "description": tr(
        "A joint rule: one of {kinds}, alone or as an object with kind and its settings: end (first and last "
        "connector from the ends of the joint), spacing (the largest spacing), line (shelf pin rows from the front and "
        "back), steps (adjustment holes above and below), play (groove width over the board); mm.",
        kinds=", ".join(KINDS))}


def set_schema(nullable: bool = False) -> dict[str, Any]:
    return {"type": ["string", "object", "null"] if nullable else ["string", "object"], "description": tr(
        "A joint rule set: a key from joint_set_list, or the set itself (key, name and the rules shelf, partition, "
        "back, shelf_wall, wall); the bound part keeps a copy.")}


def size_schemas() -> dict[str, Any]:
    """The sizes of the dowels and the cam locks (the cabinets' ``dowel_size`` and ``minifix_size``)."""
    return {"dowel_size": {"type": "string", "enum": list(DOWEL_SIZES), "description": tr(
                "Ø × length of the dowels: 8x30, 8x35, 8x40, 10x35 or 10x40.")},
            "minifix_size": {"type": "string", "enum": list(MINIFIX_SIZES), "description": tr(
                "15: Minifix 15 with the 34 mm bolt; 15_24: with the 24 mm bolt; 12: Minifix 12.")}}


def joints_schema() -> dict[str, Any]:
    return {"type": ["object", "null"], "additionalProperties": False, "description": tr(
        "The joints of the faces: a rule set (by what the board is: a shelf, a partition, a back; and what a face "
        "against a wall takes), a rule for all faces and rules for single faces a1 a2 b1 b2 t1 t2; null: no joints."),
        "properties": {"set": set_schema(True), "all": rule_schema(True),
                       "faces": {"type": "object", "additionalProperties": False,
                                 "properties": {face: rule_schema(True) for face in FACES}},
                       **size_schemas()}}


# ---------------------------------------------------------------------------------------------- helpers
def library(session: Any) -> list[JointSet]:
    return joints_service.library(session.settings.data_dir)


def resolve_set(session: Any, value: Any) -> JointSet | None:
    if value is None:
        return None
    if isinstance(value, str):
        found = joint_rules.find(library(session), value)
        if found is None:
            raise ApiError(tr("Unknown joint rule set: {key}", key=value), "not_found")
        return found
    return JointSet.from_json(value)


def resolve_joints(session: Any, value: Any) -> dict[str, Any] | None:
    """The ``joints`` of a specification with a rule set key replaced by a copy of the set."""
    if not isinstance(value, dict):
        return value
    data = dict(value)
    if isinstance(data.get("set"), str):
        data["set"] = resolve_set(session, data["set"]).to_json()
    return data


def _changed(session: Any, old: Joints | None, args: dict[str, Any]) -> Joints | None:
    """The joints after ``bound_joints_set``: only what is given changes (``replace``: the face rules as given)."""
    current = old or Joints()
    rules = resolve_set(session, args["set"]) if "set" in args else current.rules
    everything = JointRule.from_json(args["all"]) if args.get("all") is not None else (
        None if "all" in args else current.all)
    faces = {} if args.get("replace") else dict(current.faces)
    for face, rule in (args.get("faces") or {}).items():
        if face not in FACES:
            raise ApiError(tr("A per-face joint rule names a face a1, a2, b1, b2, t1 or t2."), "invalid")
        if rule is None:
            faces.pop(face, None)
        else:
            faces[face] = JointRule.from_json(rule)
    joints = Joints(rules, everything, tuple(faces.items()), args.get("dowel_size") or current.dowel_size,
                    args.get("minifix_size") or current.minifix_size)
    return None if joints.empty else joints


def describe(session: Any, model: dict[str, Any]) -> dict[str, Any]:
    """What the faces of a bound part got (the first copy, and every copy's problems)."""
    data = joints_service.joints_of(model)
    spec = service.spec_of(model)
    return {"name": model["name"], "label": model.get("label", ""),
            "joints": spec.joints.to_json() if spec.joints is not None else None,
            "faces": joints_service.face_rows(model), "every_copy": list(data.get("faces", ())),
            "holes": sum(len(v) for v in data.get("holes", {}).values()),
            "grooves": sum(len(v) for v in data.get("grooves", {}).values()),
            "hardware": list(data.get("items", ())), "problems": list(data.get("problems", ())),
            "notes": list(data.get("notes", ())), "text": joints_service.joints_text(model)}


def planned(session: Any, spec: Any, name: str | None) -> dict[str, Any]:
    """The joints a specification would get in the project (a dry run): refused with the reason."""
    project = session.project()
    if project is None:
        return {}
    try:
        result = joints_service.check_part(project, spec, name)
    except ValueError as exc:
        raise ApiError(str(exc), "refused") from exc
    if result is None:
        return {"faces": []}
    key = name or "__new__"
    faces = [face.to_json() for face in result.face_list(key)]
    first = faces[0]["copy"] if faces else ""
    return {"faces": [face for face in faces if face["copy"] == first], "every_copy": faces,
            "hardware": [{"key": i.key, "name": i.name, "quantity": i.quantity} for i in result.items(key)],
            "notes": result.messages(key, False)}


# ---------------------------------------------------------------------------------------------- model changes
def _check_set(session: Any, args: dict[str, Any]) -> None:
    for face, rule in (args.get("faces") or {}).items():
        if face not in FACES:
            raise ValueError(tr("A per-face joint rule names a face a1, a2, b1, b2, t1 or t2."))
        if rule is not None:
            JointRule.from_json(rule)
    if args.get("all") is not None:
        JointRule.from_json(args["all"])
    if isinstance(args.get("set"), dict):
        JointSet.from_json(args["set"])
    Joints(dowel_size=args.get("dowel_size") or joint_rules.DOWEL_SIZE,
           minifix_size=args.get("minifix_size") or joint_rules.MINIFIX_SIZE)
    if not session.light and session.project() is not None:      # the joints planned against the project
        model = _model(session, args["name"])
        old = service.spec_of(model)
        joints_service.check_part(session.project(), replace(old, joints=_changed(session, old.joints, args)),
                                  model["name"])


@command("bound_joints_set", "Set the joints of a bound part",
         "Gives a bound part's faces their joints: a rule set (the rule by what the board is — a shelf, a partition, "
         "a back — and for faces against a wall), a rule for all faces, and rules for single faces (a1 a2 b1 b2 t1 t2; "
         "null takes a face's rule away), and the sizes of the dowels and cam locks (dowel_size, minifix_size, as a "
         "cabinet's). Only what is given changes. Holes go into both boards, by the cabinets' own "
         "rules; a joint that would meet another hole, or a rule given for a face that it does not fit, is refused "
         "with the reason. One Undo step; the dry run returns what every face would get.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",),
         properties=lambda: {"name": _name_schema(), "set": set_schema(True), "all": rule_schema(True),
                             "faces": {"type": "object", "additionalProperties": False,
                                       "properties": {face: rule_schema(True) for face in FACES}},
                             "replace": {"type": "boolean", "default": False, "description": tr(
                                 "Replace the rules of single faces by the ones given (default: change only those).")},
                             **size_schemas()},
         check=_check_set,
         examples=({"name": "BoundPart", "set": "standard", "faces": {"a2": "minifix", "b2": None}},
                   {"name": "BoundPart", "all": "dowel", "dowel_size": "8x35"}))
def bound_joints_set(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    model = _model(session, args["name"])
    old = service.spec_of(model)
    spec = replace(old, joints=_changed(session, old.joints, args))
    if dry_run:
        return {"name": model["name"], "joints": spec.joints.to_json() if spec.joints else None,
                **planned(session, spec, model["name"])}
    result = session.require_cad().update_bound(session.document, model["name"], spec.to_json(), None)
    return {"document": session.document, "name": model["name"], "changed": result.get("changed", True),
            "joints": spec.joints.to_json() if spec.joints else None}


@command("bound_joints_reset", "Reset the joints of a bound part",
         "Takes a bound part's joint exceptions away: back to its rule set (to: set), to the workshop's default rule "
         "set (to: default), or no joints at all (to: none). One Undo step; no step when nothing changes.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",),
         properties=lambda: {"name": _name_schema(), "to": {"type": "string", "enum": ["set", "default", "none"],
                                                            "default": "set", "description": tr(
                                                                "set: the part's rule set only; default: the "
                                                                "workshop's default set; none: no joints.")}},
         examples=({"name": "BoundPart", "to": "set"},))
def bound_joints_reset(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    model = _model(session, args["name"])
    old = service.spec_of(model)
    to = args.get("to", "set")
    if to == "none":
        joints = None
    elif to == "default":
        joints = Joints(joints_service.default_set(session.prefs, library(session)))
    else:
        joints = Joints(old.joints.rules) if old.joints is not None and old.joints.rules is not None else None
    if joints is not None and old.joints is not None:          # the connector sizes are a setting, not an exception
        joints = replace(joints, dowel_size=old.joints.dowel_size, minifix_size=old.joints.minifix_size)
    spec = replace(old, joints=joints)
    if dry_run:
        return {"name": model["name"], "joints": joints.to_json() if joints else None,
                **planned(session, spec, model["name"])}
    if spec == old:
        return {"document": session.document, "name": model["name"], "changed": False}
    result = session.require_cad().update_bound(session.document, model["name"], spec.to_json(), None)
    return {"document": session.document, "name": model["name"], "changed": result.get("changed", True)}


@command("bound_joints", "Describe the joints of the bound parts",
         "For every bound part (or one): its rules, what every face of every copy got (the rule and where it comes "
         "from, the part it meets, made / not used / refused with the reason, the number of holes), the hardware and "
         "the joints that could not be made.",
         access=READ, needs_document=True, properties=lambda: {"name": {"type": "string", "description": tr(
             "Only this bound part (internal name).")}}, examples=({},))
def bound_joints(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if args.get("name"):
        return describe(session, _model(session, args["name"]))
    return {"bound_parts": [describe(session, m) for m in service.parts(session.project())]}


# ---------------------------------------------------------------------------------------------- rule sets
@command("joint_set_list", "List the joint rule sets",
         "The rule sets a bound part can take its joints from: the ones that ship with Freeniture and the workshop's own "
         "(the rule of a shelf, a partition, a back, and of faces against a wall); which one is the default.",
         access=READ, examples=({},))
def joint_set_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    sets = library(session)
    return {"sets": [joints_service.set_row(item) for item in sets],
            "default": joints_service.default_set(session.prefs, sets).key, "kinds": list(KINDS)}


def _set_object_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["key", "name"],
            "properties": {"key": {"type": "string", "description": tr("Short key: lower-case letters, digits, _.")},
                           "name": {"type": "string"}, "shelf": rule_schema(), "partition": rule_schema(),
                           "back": rule_schema(), "shelf_wall": rule_schema(), "wall": rule_schema(),
                           "source": {"type": "string"}}}


def _check_set_object(session: Any, args: dict[str, Any]) -> None:
    JointSet.from_json({k: v for k, v in args["set"].items() if k != "source"})


@command("joint_set_save", "Save a joint rule set",
         "Adds the workshop's own joint rule set (kept in the user data folder, next to the panel models). A set with "
         "the same key and other values is replaced only with replace.",
         access=EXPORT, required=("set",), check=_check_set_object,
         properties=lambda: {"set": _set_object_schema(), "replace": {"type": "boolean", "default": False,
                                                                     "description": tr("Replace an own set with the "
                                                                                       "same key.")},
                             "default": {"type": "boolean", "default": False,
                                         "description": tr("Make it the default for new bound parts.")}},
         examples=({"set": {"key": "atolye", "name": "Atölye kuralları", "shelf": "minifix",
                            "partition": {"kind": "dowel", "spacing": 128}, "back": "groove"}},))
def joint_set_save(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    item = JointSet.from_json({k: v for k, v in args["set"].items() if k != "source"})
    if dry_run:
        own = joints_service.own_sets(session.settings.data_dir)
        current = joint_rules.find(own, item.key)
        if current is not None and current != item and not args.get("replace"):
            raise ApiError(tr("A joint rule set '{key}' already exists with other values; nothing was replaced.",
                              key=item.key), "exists")
        return {"key": item.key, "result": "unchanged" if current == item else "replaced" if current else "added"}
    try:
        result = joints_service.save_set(session.settings.data_dir, item, bool(args.get("replace")))
    except FurnitureError as exc:
        raise ApiError(str(exc), "exists") from exc
    if args.get("default"):
        session.prefs.set(joints_service.PREFERENCE, item.key)
    return {"key": item.key, "result": result}


@command("joint_set_delete", "Remove a joint rule set",
         "Removes one of the workshop's own joint rule sets (the shipped ones cannot be removed). Bound parts keep their "
         "copy.", access=EXPORT, required=("key",),
         properties=lambda: {"key": {"type": "string", "description": tr("Key of the set.")}},
         examples=({"key": "atolye"},))
def joint_set_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    own = joints_service.own_sets(session.settings.data_dir)
    if joint_rules.find(own, args["key"]) is None:
        raise ApiError(tr("Only the workshop's own joint rule sets can be removed; '{key}' is not one.",
                          key=args["key"]), "not_found")
    if dry_run:
        return {"key": args["key"]}
    joints_service.delete_set(session.settings.data_dir, args["key"])
    return {"key": args["key"], "removed": True}


@command("joint_set_import", "Import joint rule sets",
         "Adds the joint rule sets of a file to the workshop's own; a set with a known key and other values is left as "
         "it is unless replace. The dry run only reports.", access=EXPORT, required=("path",),
         properties=lambda: {"path": {"type": "string", "minLength": 1, "description": tr("The joint rule file "
                                                                                           "(.json).")},
                             "replace": {"type": "boolean", "default": False,
                                         "description": tr("Replace own sets with the same key.")}},
         examples=({"path": "joint_sets.json"},))
def joint_set_import(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    source = resolve(session, args["path"], (".json",))
    try:
        result = joints_service.import_sets(session.settings.data_dir, source, bool(args.get("replace")), dry_run)
    except FurnitureError as exc:
        raise ApiError(str(exc), "refused") from exc
    return {"added": list(result.added), "replaced": list(result.replaced), "conflicts": list(result.conflicts),
            "unchanged": list(result.unchanged)}


@command("joint_set_export", "Export joint rule sets",
         "Writes the workshop's own joint rule sets (or the keys given, also shipped ones) to a file for another "
         "computer.", access=EXPORT, required=("path",),
         properties=lambda: {"path": path_schema(".json"), "overwrite": overwrite_schema(),
                             "keys": {"type": "array", "items": {"type": "string"},
                                      "description": tr("Only these sets; default: the workshop's own.")}},
         examples=({"path": "joint_sets.json"},))
def joint_set_export(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    target = resolve(session, args["path"], (".json",))
    if args.get("keys"):
        sets = library(session)
        chosen = [joint_rules.find(sets, key) for key in args["keys"]]
        missing = [key for key, item in zip(args["keys"], chosen) if item is None]
        if missing:
            raise ApiError(tr("Unknown joint rule set: {key}", key=", ".join(missing)), "not_found")
    else:
        chosen = joints_service.own_sets(session.settings.data_dir)
    if not chosen:
        raise ApiError(tr("There are no own joint rule sets to export."), "empty")
    if dry_run:
        return {**plan(target, bool(args.get("overwrite"))), "sets": len(chosen)}
    target.parent.mkdir(parents=True, exist_ok=True)
    path, backup = write(target, bool(args.get("overwrite")), lambda p: joints_service.write_sets(p, chosen))
    return {"path": path, "backup": backup, "sets": len(chosen)}


__all__ = ["joints_schema", "planned", "resolve_joints", "rule_schema"]
