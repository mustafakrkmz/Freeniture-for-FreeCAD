"""The workshop's own templates (stage BP5) and boxes of faces.

``own_template_save`` keeps a design of the project (a cabinet with its bound parts, bound parts in a box of faces, or
the whole project) as a template of the workshop, after checking that it rebuilds identically; faces outside are
refused with the reason or, with ``outside: "box"``, turned into the faces of a box of faces. ``own_template_create``
makes a template again with other sizes and values in one Undo step (the bound parts follow by their faces; a cabinet
template goes against a wall of the room like a cabinet). ``own_template_list`` / ``_describe`` read the library;
``_rename`` / ``_duplicate`` / ``_delete`` / ``_import`` / ``_export`` manage it (a local file in the user data
folder; nothing replaced without ``replace``). ``face_box_create`` / ``_update`` / ``_delete`` change a box of faces
(one Undo step; the bound parts in it follow).
"""
from typing import Any

from mobilya.domain.bound import templates as model
from mobilya.domain.bound.templates import CATEGORIES, SIZE_KEYS
from mobilya.domain.production import BOUND_UNIT, production_id
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import own_templates as service
from .. import preview
from ..files import plan, resolve, write
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import describe, label_schema, overwrite_schema, path_schema, placement_schema
from .common import check_label, check_placement, next_label


# ---------------------------------------------------------------------------------------------- schemas
def _key_schema() -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "description": tr("Key of the own template (see own_template_list).")}


def _values_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": {"type": "number"}, "description": tr(
        "Values of the template's parameters by key: width, height, depth (mm) and its named ones (e.g. p2_count); "
        "a value not given takes the template's default.")}


def _size_schema() -> dict[str, Any]:
    number = {"type": "number", "minimum": model.BOX_RANGE[0], "maximum": model.BOX_RANGE[1], "x-unit": "mm"}
    return {"type": "object", "additionalProperties": False, "required": list(SIZE_KEYS),
            "description": tr("Width (x), height (z) and depth (y) of the box of faces, mm."),
            "properties": {"width": {**number, "description": describe("Width", "mm")},
                           "height": {**number, "description": describe("Height", "mm")},
                           "depth": {**number, "description": describe("Depth", "mm")}}}


def _parameter_schema() -> dict[str, Any]:
    return {"type": "array", "description": tr(
        "The parameters to offer: width, height and depth always (their ranges may be given here), and the named "
        "ones chosen from the candidates of a dry run (copies, steps, gaps of the bound parts)."),
        "items": {"type": "object", "additionalProperties": False, "required": ["key"],
                  "properties": {"key": {"type": "string"}, "label": {"type": "string"},
                                 "min": {"type": "number"}, "max": {"type": "number"}}}}


def _box_name_schema() -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "description": tr("Internal name of the box of faces, e.g. FaceBox.")}


# ---------------------------------------------------------------------------------------------- helpers
def data_dir(session: Any):
    return session.settings.data_dir


def library(session: Any) -> list[model.OwnTemplate]:
    try:
        return service.own(data_dir(session))
    except FurnitureError as exc:
        raise ApiError(str(exc), "failed") from exc


def template(session: Any, key: str) -> model.OwnTemplate:
    found = model.find(library(session), key)
    if found is None:
        raise ApiError(tr("Own template not found: {key}", key=key), "not_found")
    return found


def _next_bound(session: Any) -> int:
    project = session.project() or {}
    following = (project.get("next_numbers") or {}).get(BOUND_UNIT)
    if following:
        return int(following)
    return max([int(m.get("number") or 0) for m in project.get("bound", []) or []], default=0) + 1


def placement_of(session: Any, found: model.OwnTemplate, values: dict[str, Any], args: dict[str, Any]
                 ) -> dict[str, float]:
    """Where the main cabinet (or the box of faces) goes: the place given, or the panel's rules — the next free place
    of its run, or against a wall of the room."""
    if args.get("placement") is not None:
        given = dict(args["placement"])
        if found.host == "cabinet":
            given.setdefault("z", float(args.get("elevation", found.cabinets[0].placement.get("z", 0.0))))
        return {k: float(given.get(k, 0.0)) for k in ("x", "y", "z", "rotation")}
    if found.host == "box":
        return service.default_box_placement(session.project())
    instance = model.instantiate(found, values)
    spec = instance.cabinets[0][2]
    elevation = float(args.get("elevation", found.cabinets[0].placement.get("z", 0.0)))
    return preview.auto_placement(session, spec, elevation, args.get("wall", "auto"), args.get("offset"),
                                  bool(args.get("other_wall")))


def _label(session: Any, found: model.OwnTemplate, args: dict[str, Any]) -> str:
    if args.get("label"):
        return args["label"].strip()
    project = session.project() or {}
    labels = [c.get("label", "") for c in project.get("cabinets", [])] if found.host == "cabinet" else \
        [b.get("label", "") for b in project.get("face_boxes", []) or []]
    return next_label(found.name, labels)


def built(session: Any, found: model.OwnTemplate, args: dict[str, Any]) -> tuple[service.Built, dict[str, float]]:
    values = args.get("values") or {}
    try:
        place = placement_of(session, found, values, args)
        label = _label(session, found, args)
        labels = {"C1": label} if found.host == "cabinet" else {model.BOX: label}
        result = service.build(found, values, session.project(), place, None, _next_bound(session), labels)
    except ValueError as exc:
        raise ApiError(str(exc), "refused") from exc
    return result, place


# ---------------------------------------------------------------------------------------------- reading
@command("own_template_list", "List the own templates",
         "The workshop's own templates (saved from its designs, kept in the user data folder): name, category, "
         "description, whether it stands in a cabinet or in a box of faces, its size, bound parts, parameters with "
         "their ranges and a preview text.", access=READ, examples=({},))
def own_template_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    return {"templates": [service.template_row(t) for t in library(session)],
            "file": str(service.library_path(data_dir(session))),
            "categories": {key: tr(text) for key, text in CATEGORIES.items()}}


@command("own_template_describe", "Describe an own template",
         "One own template in full (its cabinets, box of faces, bound parts with their faces by slot, parameters, "
         "picture) and what it makes with the values given: the cabinets, every bound part's board and copies, the "
         "joints; refused with the reason when a value does not fit.",
         access=READ, required=("key",),
         properties=lambda: {"key": _key_schema(), "values": _values_schema()},
         examples=({"key": "rafli_dolap", "values": {"width": 1200}},))
def own_template_describe(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found = template(session, args["key"])
    place = {"x": 0.0, "y": 0.0, "z": found.cabinets[0].placement.get("z", 0.0) if found.cabinets else 0.0,
             "rotation": 0.0}
    try:
        result = service.build(found, args.get("values") or {}, {}, place)
    except ValueError as exc:
        raise ApiError(str(exc), "refused") from exc
    return {**service.template_row(found), "template": found.to_json(), "made": service.describe(result)}


# ---------------------------------------------------------------------------------------------- saving
def _capture(session: Any, args: dict[str, Any]) -> service.Capture:
    objects = args.get("objects")
    return service.capture(session.project() or {}, objects if objects else None, args["name"].strip(),
                           args.get("key", "") or "", args.get("category", "other") or "other",
                           args.get("description", "") or "", args.get("outside", "refuse"),
                           args.get("parameters") or (), [t.key for t in library(session)])


def _check_save(session: Any, args: dict[str, Any]) -> None:
    name = args.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > model.MAX_NAME:
        raise ValueError(tr("Own template: {field} must be a text of {low}–{maximum} characters.", field=tr("the name"),
                            low=1, maximum=model.MAX_NAME))
    if args.get("key") is not None and not model.KEY.fullmatch(str(args["key"])):
        raise ValueError(tr("Own template: the key must be lower-case letters, digits and _ (at most 48)."))
    if args.get("outside", "refuse") not in ("refuse", "box"):
        raise ValueError(tr("Faces outside the template are refused (refuse) or turned into a box of faces (box)."))


@command("own_template_save", "Save as own template",
         "Keeps a design of the project as the workshop's own template: the cabinets and bound parts named in objects "
         "(a cabinet brings every bound part standing in it; a bound part every part it stands on), or the whole "
         "project. Before saving, the template is made again at its own sizes and every board and joint compared with "
         "the original: only a template that rebuilds identically is saved. A face outside (a wall, the floor, another "
         "cabinet) is refused with the reason, or turned into a face of a box of faces with outside: box. The dry run "
         "returns the template, the named parameters that can be offered and the notes. A template with the same name "
         "or key is replaced only with replace.",
         access=EXPORT, needs_document=True, required=("name",), check=_check_save,
         properties=lambda: {
             "name": {"type": "string", "minLength": 1, "description": tr("The template's name in the lists.")},
             "key": {"type": "string", "description": tr("Short key: lower-case letters, digits, _ (default: from "
                                                         "the name).")},
             "category": {"type": "string", "description": tr(
                 "cabinet, wardrobe, bookcase, kitchen, niche, other, or a word of your own.")},
             "description": {"type": "string", "description": tr("A sentence or two for the list.")},
             "objects": {"type": "array", "items": {"type": "string"}, "description": tr(
                 "Internal names of the cabinets, bound parts or box of faces to keep; default: the whole project.")},
             "outside": {"type": "string", "enum": ["refuse", "box"], "default": "refuse", "description": tr(
                 "Faces of anything outside the template: refuse, or box (turn them into a box of faces).")},
             "parameters": _parameter_schema(),
             "replace": {"type": "boolean", "default": False, "description": tr(
                 "Replace an own template with the same name or key.")}},
         examples=({"name": "Raflı dolap", "objects": ["Cabinet"], "parameters": [{"key": "p2_count"}]},))
def own_template_save(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    captured = _capture(session, args)
    if not captured.ok:
        raise ApiError(captured.problems[0], "refused")
    found = captured.template
    existing = model.find(library(session), found.key) or next(
        (t for t in library(session) if t.name.casefold() == found.name.casefold()), None)
    data = {"key": found.key, "name": found.name, "template": found.to_json(), "preview": found.preview,
            "candidates": [{"key": c.key, "label": c.title(found.part_labels()), "kind": c.kind, "default": c.default,
                            "min": c.low, "max": c.high} for c in captured.candidates],
            "notes": list(captured.notes), "objects": dict(captured.objects)}
    if dry_run:
        if existing is not None and not args.get("replace"):
            raise ApiError(tr("An own template '{name}' already exists; nothing was replaced.", name=existing.name),
                           "exists")
        return {**data, "result": "replaced" if existing is not None else "added"}
    if existing is not None and existing.key != found.key and args.get("replace"):
        from dataclasses import replace as changed
        found = changed(found, key=existing.key)
        data["key"] = found.key
    try:
        result = service.save(data_dir(session), found, bool(args.get("replace")))
    except FurnitureError as exc:
        raise ApiError(str(exc), "exists") from exc
    return {**data, "result": result}


# ---------------------------------------------------------------------------------------------- making it again
def _check_create(session: Any, args: dict[str, Any]) -> None:
    check_label(args.get("label"))
    check_placement(args.get("placement"))
    wall = args.get("wall", "auto")
    if wall not in ("auto", "free") and not (isinstance(wall, int) and not isinstance(wall, bool) and 1 <= wall <= 4):
        raise ValueError(tr("In a room: the wall number (1–4), 'auto' for the next free wall or 'free' for no wall."))
    model.instantiate(given_template(session, args), args.get("values") or {})


def given_template(session: Any, args: dict[str, Any]) -> model.OwnTemplate:
    """The template named by ``key`` in the library, or given whole as ``template`` (a file of another workshop, the
    panel's own copy)."""
    if args.get("template") is not None:
        found = model.OwnTemplate.from_json(args["template"])
        service.check_template(found)
        return found
    if not args.get("key"):
        raise ApiError(tr("Give the key of an own template (or the template itself)."), "invalid_arguments")
    found = model.find(service.own(data_dir(session)), args["key"])
    if found is None:
        raise ApiError(tr("Own template not found: {key}", key=args["key"]), "not_found")
    return found


@command("own_template_create", "Make an own template",
         "Makes an own template again with the values given (width, height, depth and its named parameters): its "
         "cabinets, box of faces and bound parts, the bound parts solved by their faces and jointed, in one Undo step. "
         "A cabinet template goes where a cabinet would (the next free place of its run, or against a wall of the "
         "room), unless a position is given. Refused with the reason, before anything is built, when a value does not "
         "fit or a bound part cannot be made.",
         access=MODEL, undo_steps=1, check=_check_create,
         properties=lambda: {"key": _key_schema(), "values": _values_schema(), "label": label_schema(),
                             "template": {"type": "object", "description": tr(
                                 "The template itself (as own_template_describe gives it) instead of a key.")},
                             "placement": placement_schema("Exact position of the main cabinet (or of the box of "
                                                           "faces); without it the panel's rules place it."),
                             "elevation": {"type": "number", "x-unit": "mm", "description": tr(
                                 "Height of the main cabinet's underside above the floor (mm); default: the "
                                 "template's.")},
                             "wall": {"type": ["string", "integer"], "description": tr(
                                 "In a room: the wall number (1–4), 'auto' for the next free wall or 'free' for no "
                                 "wall.")},
                             "offset": {"type": "number", "minimum": 0, "x-unit": "mm", "description": tr(
                                 "In a room: distance from the start of the wall (mm); default: the next free "
                                 "place.")},
                             "other_wall": {"type": "boolean", "default": False, "description": tr(
                                 "After a corner unit with its corner on the left: continue along the other wall of "
                                 "the corner.")}},
         examples=({"key": "rafli_dolap", "values": {"width": 1200, "height": 2200}},))
def own_template_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found = given_template(session, args)
    result, place = built(session, found, args)
    if dry_run:
        code = session.code()
        data = service.describe(result, code)
        data["placement"] = place
        data["unit_ids"] = {slot: production_id(code, f"{BOUND_UNIT}{number}", "")
                            for slot, number in result.numbers.items()}
        if found.host == "cabinet":
            data["first_cabinet_id"] = preview.next_unit_id(session)
        return data
    cad = session.require_cad()
    document = session.document or cad.new_project()
    session.document = document
    label = (result.cabinets[0]["label"] if result.cabinets else (result.box or {}).get("label")) or None
    made = cad.create_from_template(document, service.creation(result), label)
    session.changed()
    return {"document": document, "names": made.get("names", {}), "cabinets": made.get("cabinets", []),
            "bound": made.get("bound", []), "box": made.get("box"), "name": (made.get("cabinets") or
                                                                             [made.get("box")])[0],
            "placement": place, "text": service.summary(result)}


# ---------------------------------------------------------------------------------------------- managing
@command("own_template_rename", "Rename an own template",
         "Gives an own template another name, category or description (what is not given stays).",
         access=EXPORT, required=("key",),
         properties=lambda: {"key": _key_schema(), "name": {"type": "string", "minLength": 1},
                             "category": {"type": "string"}, "description": {"type": "string"}},
         examples=({"key": "rafli_dolap", "name": "Raflı dolap (bölmeli)"},))
def own_template_rename(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found = template(session, args["key"])
    try:
        if dry_run:
            from dataclasses import replace as changed
            result = changed(found, name=args.get("name", found.name), category=args.get("category", found.category),
                             description=args.get("description", found.description))
            others = [t for t in library(session) if t.key != found.key]
            if any(t.name.casefold() == result.name.casefold() for t in others):
                raise FurnitureError(tr("An own template '{name}' already exists; nothing was replaced.",
                                        name=result.name))
        else:
            result = service.rename(data_dir(session), found.key, args.get("name"), args.get("category"),
                                    args.get("description"))
    except ValueError as exc:
        raise ApiError(str(exc), "refused") from exc
    except FurnitureError as exc:
        raise ApiError(str(exc), "exists") from exc
    return {"key": result.key, "name": result.name, "category": result.category, "description": result.description}


@command("own_template_duplicate", "Duplicate an own template",
         "Keeps a copy of an own template under a new key and name (to change it without losing the first).",
         access=EXPORT, required=("key",),
         properties=lambda: {"key": _key_schema(), "name": {"type": "string", "description": tr(
             "The copy's name; default: the name with (copy).")}},
         examples=({"key": "rafli_dolap"},))
def own_template_duplicate(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found = template(session, args["key"])
    if dry_run:
        names = [t.name for t in library(session)]
        name = (args.get("name") or "").strip() or model.unique_name(tr("{name} (copy)", name=found.name), names)
        return {"key": model.unique_key(found.key, [t.key for t in library(session)]), "name": name}
    try:
        copy = service.duplicate(data_dir(session), found.key, args.get("name"))
    except FurnitureError as exc:
        raise ApiError(str(exc), "exists") from exc
    return {"key": copy.key, "name": copy.name}


@command("own_template_delete", "Delete an own template",
         "Removes an own template from the workshop's library (the previous library file is kept as .bak). What was "
         "made from it stays in its projects.", access=EXPORT, required=("key",),
         properties=lambda: {"key": _key_schema()}, examples=({"key": "rafli_dolap"},))
def own_template_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    found = template(session, args["key"])
    if dry_run:
        return {"key": found.key, "name": found.name}
    service.delete(data_dir(session), found.key)
    return {"key": found.key, "name": found.name, "removed": True}


@command("own_template_import", "Import own templates",
         "Adds the templates of a file (from another workshop) to the workshop's own; each is checked to build. A "
         "template with a known key and other content is left as it is, unless replace (or copies: kept beside it "
         "with a new key and name). The dry run only reports.", access=EXPORT, required=("path",),
         properties=lambda: {"path": {"type": "string", "minLength": 1, "description": tr("The own template file "
                                                                                           "(.json).")},
                             "replace": {"type": "boolean", "default": False, "description": tr(
                                 "Replace own templates with the same key.")},
                             "copies": {"type": "boolean", "default": False, "description": tr(
                                 "Keep a template that differs from one of yours beside it, as a copy.")}},
         examples=({"path": "own_templates.json"},))
def own_template_import(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    source = resolve(session, args["path"], (".json",))
    try:
        result = service.import_file(data_dir(session), source, bool(args.get("replace")), bool(args.get("copies")),
                                     dry_run)
    except FurnitureError as exc:
        raise ApiError(str(exc), "refused") from exc
    return {"added": list(result.added), "replaced": list(result.replaced), "conflicts": list(result.conflicts),
            "unchanged": list(result.unchanged), "copied": [{"from": a, "key": b} for a, b in result.copied]}


@command("own_template_export", "Export own templates",
         "Writes the workshop's own templates (or the keys given) to a file to share with another workshop.",
         access=EXPORT, required=("path",),
         properties=lambda: {"path": path_schema(".json"), "overwrite": overwrite_schema(),
                             "keys": {"type": "array", "items": {"type": "string"},
                                      "description": tr("Only these templates; default: all of them.")}},
         examples=({"path": "own_templates.json"},))
def own_template_export(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    target = resolve(session, args["path"], (".json",))
    templates = library(session)
    if args.get("keys"):
        chosen = [model.find(templates, key) for key in args["keys"]]
        missing = [key for key, item in zip(args["keys"], chosen) if item is None]
        if missing:
            raise ApiError(tr("Own template not found: {key}", key=", ".join(missing)), "not_found")
    else:
        chosen = templates
    if not chosen:
        raise ApiError(tr("There are no own templates to export."), "empty")
    if dry_run:
        return {**plan(target, bool(args.get("overwrite"))), "templates": len(chosen)}
    target.parent.mkdir(parents=True, exist_ok=True)
    path, backup = write(target, bool(args.get("overwrite")), lambda p: service.write_file(p, chosen))
    return {"path": path, "backup": backup, "templates": len(chosen)}


# ---------------------------------------------------------------------------------------------- boxes of faces
def _box(session: Any, name: str) -> dict[str, Any]:
    found = next((b for b in (session.project() or {}).get("face_boxes", []) or [] if b.get("name") == name), None)
    if found is None:
        raise ApiError(tr("Box of faces not found: {name}", name=name), "not_found")
    return found


def _size(args: dict[str, Any]) -> list[float] | None:
    size = args.get("size")
    if size is None:
        return None
    return [float(size[key]) for key in SIZE_KEYS]


MODE_TEXT = ("outer: the volume the furniture fills (its boards stand inside; the default); inner: a space kept free "
             "(its boards stand round it).")


def _mode_schema() -> dict[str, Any]:
    return {"type": "string", "enum": ["outer", "inner"], "description": tr(MODE_TEXT)}


def _check_box(session: Any, args: dict[str, Any]) -> None:
    check_label(args.get("label"), "piece")
    check_placement(args.get("placement"), "piece")
    if args.get("mode") is not None and args["mode"] not in ("outer", "inner"):
        raise ValueError(tr("A reference volume is the outer boundary of the furniture or an inner space kept free."))
    size = args.get("size")
    if size is not None:
        values = [size.get(key) for key in SIZE_KEYS]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not model.BOX_RANGE[0] <= v
               <= model.BOX_RANGE[1] for v in values):
            raise ValueError(tr("A box of faces is {low}–{high} mm in each direction.", low=f"{model.BOX_RANGE[0]:g}",
                                high=f"{model.BOX_RANGE[1]:g}"))


@command("face_box_create", "Create a box of faces",
         "A box of faces: the space a design without a cabinet stands in — six planes looking into a box of the size "
         "given (its front is the −y face). Bound parts are bound to its faces like to a cabinet's boards; it is no "
         "board (nothing is cut, listed or drilled). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("size",), check=_check_box,
         properties=lambda: {"size": _size_schema(), "placement": placement_schema(), "label": label_schema(),
                             "mode": _mode_schema()},
         examples=({"size": {"width": 1200, "height": 2400, "depth": 600}},))
def face_box_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    place = dict(args.get("placement") or service.default_box_placement(session.project()))
    if dry_run:
        return {"size": _size(args), "placement": place, "faces": 6, "mode": args.get("mode", "outer")}
    result = session.require_cad().create_face_box(session.document, _size(args), place, args.get("label"),
                                                   args.get("mode", "outer"))
    return {"document": session.document, "name": result["name"], "placement": place}


@command("face_box_update", "Change a box of faces",
         "A new size, position, name or mode for a box of faces (only what is given changes); the bound parts in it "
         "follow in the same Undo step. No step when nothing changes; showing or hiding it is a view setting only.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",), check=_check_box,
         properties=lambda: {"name": _box_name_schema(), "size": _size_schema(), "placement": placement_schema(),
                             "label": label_schema(), "mode": _mode_schema(),
                             "visible": {"type": "boolean", "description": tr(
                                 "Show or hide it in the 3D view (it stays a reference and is chosen in the tree).")}},
         examples=({"name": "FaceBox", "size": {"width": 1400, "height": 2400, "depth": 600}},))
def face_box_update(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    box = _box(session, args["name"])
    if dry_run:
        return {"name": box["name"], "size": _size(args) or box["size"],
                "placement": {**box["placement"], **(args.get("placement") or {})}}
    result = session.require_cad().update_face_box(session.document, args["name"], _size(args),
                                                   args.get("placement"), args.get("label"), args.get("mode"),
                                                   args.get("visible"))
    return {"document": session.document, "name": args["name"], "changed": result.get("changed", True)}


@command("face_box_adopt", "Use an object as a reference volume",
         "Makes a parametric box of the document (Part ▸ Cube) a reference volume: bound parts are bound to its faces "
         "and follow its size and place. Other shapes are refused with the reason (this version takes boxes). One "
         "Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("object",), check=_check_box,
         properties=lambda: {"object": {"type": "string", "minLength": 1, "description": tr(
             "The FreeCAD name of the box, e.g. Box.")}, "mode": _mode_schema(), "label": label_schema()},
         examples=({"object": "Box", "mode": "outer"},))
def face_box_adopt(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return {"object": args["object"], "mode": args.get("mode", "outer")}
    result = session.require_cad().adopt_face_box(session.document, args["object"], args.get("mode", "outer"),
                                                  args.get("label"))
    return {"document": session.document, "name": result["name"]}


@command("face_box_parts", "The bound parts of a reference volume",
         "Every bound part that follows a box of faces (bound to its faces, or to a part that is), in dependency order, "
         "with every face each one is bound to and whether it is found now.",
         access=READ, needs_document=True, required=("name",),
         properties=lambda: {"name": _box_name_schema()}, examples=({"name": "FaceBox"},))
def face_box_parts(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    from mobilya.services import bound as bound_service
    box = _box(session, args["name"])
    project = session.project()
    parts = [{"name": m["name"], "label": m.get("label", ""), "state": m.get("state", "ok")}
             for m in bound_service.dependents(project, box["name"])]
    return {"name": box["name"], "label": box.get("label", ""), "mode": box.get("mode", "outer"), "parts": parts,
            "relations": bound_service.relations(project, box["name"])}


@command("face_box_delete", "Delete a box of faces",
         "Deletes a box of faces; the bound parts standing in it keep their size as orphans. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",),
         properties=lambda: {"name": _box_name_schema()}, examples=({"name": "FaceBox"},))
def face_box_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    box = _box(session, args["name"])
    from mobilya.domain.bound.spec import BoundPart
    orphaned = [m["name"] for m in (session.project() or {}).get("bound", []) or []
                if "error" not in m and box["name"] in BoundPart.from_json(m["spec"]).objects()]
    if dry_run:
        return {"name": box["name"], "label": box.get("label", ""), "orphaned": orphaned}
    session.require_cad().delete_face_box(session.document, args["name"])
    return {"document": session.document, "name": args["name"], "orphaned": orphaned}


__all__ = ["built", "library", "placement_of", "template"]
