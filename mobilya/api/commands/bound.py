"""Bound parts (stage BP1): boards whose size and place come from the faces around them.

``bound_create`` / ``bound_update`` / ``bound_delete`` / ``bound_rebuild`` change the model (one Undo step each; a
dry run solves the part against the project as it is and returns its board, copies, IDs and warnings without
touching anything), ``bound_describe`` reads the bound parts with their state (bound, orphan with the reason, cannot
be built), ``bound_faces`` lists every face a bound part can use (object ▸ part ▸ side) and ``bound_nearest`` the
nearest face around a point in each direction; ``bound_space`` (stage BP2) is the panel's click: the face under a
point, what closes the space in front of it and a bound part for it, ready for ``bound_create``. ``panel_model_*`` manage the panel models (the catalogue's boards and
the workshop's own, kept in the user data folder; nothing is replaced silently).
"""
from typing import Any

from mobilya.domain.bound import panel_models, pick
from mobilya.domain.bound.geometry import SIDES, Frame
from mobilya.domain.bound.panel_models import PanelModel
from mobilya.domain.bound.scene import candidate_faces, scene_of
from mobilya.domain.bound.solver import Memory, cycle_message, nearest_faces, solve, would_cycle
from mobilya.domain.bound.spec import ALIGNS, EDGE_FACES, GRAIN_AXES, MAX_COUNT, MODES, REFERENCE_FACES, SENSES, \
    CORNER_SLOTS, CORNERS, BoundPart
from mobilya.domain.production import BOUND_UNIT, production_id
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import bound as service
from ..files import plan, resolve, write
from ..registry import EXPORT, MODEL, READ, ApiError, command
from ..schemas import describe, label_schema, overwrite_schema, path_schema
from .common import check_label

DEFAULT_MODEL_PREFERENCE = "bound_panel_model"


# ---------------------------------------------------------------------------------------------- schemas
def _number(description: str, **extra: Any) -> dict[str, Any]:
    return {"type": "number", "description": description, "x-unit": "mm", **extra}


def face_schema(nullable: bool = False) -> dict[str, Any]:
    point = {"type": "array", "items": {"type": "number"}, "minItems": 3}
    return {"type": ["object", "null"] if nullable else "object", "additionalProperties": False, "description": tr(
        "A face: the object's internal name, the role of its part and a side +x, -x, +y, -y, +z, -z in the object's "
        "own frame (see bound_faces); or a free plane: a point and a normal in mm."),
        "properties": {"object": {"type": "string", "description": tr("Internal name of the object.")},
                       "role": {"type": "string", "description": tr("Stable role of the part.")},
                       "side": {"type": "string", "enum": list(SIDES)}, "point": point, "normal": point,
                       "turn": {"type": "object", "additionalProperties": False, "required": ["edge", "angle"],
                                "description": tr("November 2026: the face turned about one of its edges (the side "
                                                  "of its part the edge lies on) by an angle in degrees, the far "
                                                  "edge rising out of the face (e.g. edge -y, angle 15: a shelf "
                                                  "sloping up to the back)."),
                                "properties": {"edge": {"type": "string", "enum": list(SIDES)},
                                               "angle": {"type": "number", "minimum": -89, "maximum": 89,
                                                         "x-unit": "°"}}}}}


def anchor_schema(nullable: bool = False) -> dict[str, Any]:
    return {"type": ["object", "null"] if nullable else "object", "additionalProperties": False,
            "required": ["face"],
            "properties": {"face": face_schema(), "gap": _number(describe(
                "Gap from the face", "mm", "negative reaches into the part"), default=0)}}


def span_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["first"], "description": tr(
        "A direction across the board: from the first face to a second face (the size follows the faces), or a fixed "
        "size from the first face, out of it or into it."),
        "properties": {"first": anchor_schema(), "second": anchor_schema(True),
                       "size": _number(describe("Fixed size", "mm", "used when there is no second face"),
                                       minimum=0),
                       "sense": {"type": "string", "enum": list(SENSES), "default": "out", "description": tr(
                           "out: the size runs to the side the first face looks to; in: the other way; point: up to "
                           "where the other direction's two faces meet (a triangle).")}}}


def layout_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["mode", "start"], "description": tr(
        "The thickness direction: on a face (one board), spread evenly between a start and an end face, repeated by a "
        "step from a face, by a step centred between two faces, or at fixed distances from a face."),
        "properties": {"mode": {"type": "string", "enum": list(MODES)}, "start": anchor_schema(),
                       "end": anchor_schema(True),
                       "align": {"type": "string", "enum": list(ALIGNS), "default": "above", "description": tr(
                           "Where the board lies on the placing plane: above (on the side the placing face looks "
                           "to), centred, or below.")},
                       "count": {"type": "integer", "minimum": 1, "maximum": MAX_COUNT, "default": 1,
                                 "description": tr("Number of copies.")},
                       "step": _number(describe("Step between copies", "mm"), minimum=0),
                       "distances": {"type": "array", "items": {"type": "number"}, "description": tr(
                           "Distances of the copies from the placing plane (mode distances), mm.")}}}


def spec_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "description": tr(
        "The bound part: its placing (layout), its two directions (a, b), thickness and panel model."),
        "properties": {"layout": layout_schema(), "a": span_schema(), "b": span_schema(),
                       "label": {"type": "string", "description": tr("The name shown in the lists and on the "
                                                                     "drawings.")},
                       "thickness": _number(describe("Board thickness", "mm"), minimum=panel_models.THICKNESS[0],
                                            maximum=panel_models.THICKNESS[1]),
                       "panel": {"type": ["string", "object"], "description": tr(
                           "The panel model: a key from panel_model_list, or the model itself; the part keeps a "
                           "copy. Default: the workshop's default model.")},
                       "bands": {"type": ["array", "null"], "items": {"type": "string", "enum": list(EDGE_FACES)},
                                 "description": tr("Banded edges a1, a2, b1, b2; null: the panel model's edges.")},
                       "grain": {"type": "string", "enum": ["", *GRAIN_AXES], "description": tr(
                           "Grain along direction a, b or none; empty: the panel model's.")},
                       "reference": {"type": "string", "enum": ["", *REFERENCE_FACES], "description": tr(
                           "The good face: t2 (away from the placing face) or t1; empty: the panel model's.")},
                       "joints": _joints_schema(),
                       "corners": {"type": "object", "additionalProperties": False, "description": tr(
                           "Stage BP4: how an end against a face at an angle is cut: cut (along the face, the "
                           "default), square (square at the nearest point of the face) or bisector (both boards cut "
                           "to the bisecting plane, a mitre; the other board must be a bound part)."),
                           "properties": {slot: {"type": "string", "enum": list(CORNERS)} for slot in CORNER_SLOTS}},
                       "role": {"type": "string", "description": tr("Given by Freeniture (bound_<number>).")}}}


def _joints_schema() -> dict[str, Any]:
    from .bound_joints import joints_schema     # stage BP3
    return joints_schema()


def _name_schema() -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "description": tr(
        "Internal name of the bound part (from bound_describe), e.g. BoundPart001.")}


# ---------------------------------------------------------------------------------------------- helpers
def library(session: Any) -> list[PanelModel]:
    return service.library(session.catalog, session.settings.data_dir)


def default_model(session: Any, models: list[PanelModel] | None = None) -> PanelModel:
    models = models if models is not None else library(session)
    key = session.prefs.get(DEFAULT_MODEL_PREFERENCE, "")
    return (panel_models.find(models, key) or panel_models.find(models, panel_models.DEFAULT_MODEL.key)
            or (models[0] if models else panel_models.DEFAULT_MODEL))


def build_spec(session: Any, given: dict[str, Any], base: dict[str, Any] | None = None) -> BoundPart:
    """The specification from the arguments (over ``base``, the part as it is); a panel model key is resolved to a
    copy of the model, its thickness taken unless one is given."""
    values = dict(base or {})
    values.update(given or {})
    panel = (given or {}).get("panel", values.get("panel") if base is None else None)
    if base is None or "panel" in (given or {}):
        if isinstance(panel, str):
            model = panel_models.find(library(session), panel)
            if model is None:
                raise ApiError(tr("Unknown panel model: {key}", key=panel), "not_found")
        elif panel is None:
            model = default_model(session)
        else:
            model = PanelModel.from_json(panel)
        values["panel"] = model.to_json()
        if "thickness" not in (given or {}):
            values["thickness"] = model.thickness
    if "thickness" in (given or {}) and values.get("panel"):
        values["panel"] = _model_of_thickness(session, PanelModel.from_json(values["panel"]),
                                              given["thickness"]).to_json()
    values.setdefault("role", "bound_1")
    if "joints" in (given or {}):               # stage BP3: a rule set by its key becomes a copy of the set
        from .bound_joints import resolve_joints
        values["joints"] = resolve_joints(session, given["joints"])
    return BoundPart.from_json(values)


def _model_of_thickness(session: Any, model: PanelModel, thickness: Any) -> PanelModel:
    """A board thickness given with (or over) a panel model: the model when it is that thick, else the library's
    model of the same material in that thickness (the cut list, the sheets and the cost take the board as it is);
    refused when the material does not come in that thickness."""
    if isinstance(thickness, bool) or not isinstance(thickness, (int, float)) \
            or abs(float(thickness) - model.thickness) < 1e-6:
        return model                         # the specification refuses a value that is not a thickness
    models = [m for m in library(session) if m.material == model.material]
    found = [m for m in models if abs(m.thickness - float(thickness)) < 1e-6]
    if found:
        own = [m for m in found if m.key == panel_models.model_key(m.material, m.thickness)]
        return (own or found)[0]
    sizes = ", ".join(f"{t:g}" for t in sorted({m.thickness for m in models})) or "–"
    raise ApiError(tr("{material} does not come in {thickness} mm (the panel models have {sizes} mm): choose a panel "
                      "model of that thickness, or one of these thicknesses.", material=model.material,
                      thickness=f"{float(thickness):g}", sizes=sizes), "refused")


def _models(session: Any) -> list[dict[str, Any]]:
    return service.parts(session.project())


def _model(session: Any, name: str) -> dict[str, Any]:
    found = next((m for m in (session.project() or {}).get("bound", []) or [] if m.get("name") == name), None)
    if found is None:
        raise ApiError(tr("Bound part not found: {name}", name=name), "not_found")
    if "error" in found:
        raise ApiError(found["error"], "refused")
    return found


def _solve(session: Any, spec: BoundPart, name: str | None = None, previous: BoundPart | None = None,
           memory: Memory | None = None):
    """The part against the project as it is (refusals with the domain's reason); None without a project."""
    project = session.project()
    if project is None:
        return None
    specs = {m["name"]: service.spec_of(m) for m in _models(session) if m.get("name") != name}
    key = name or "__new__"
    specs[key] = spec
    cyclic = would_cycle(specs)
    if key in cyclic:
        labels = {m["name"]: m.get("label", m["name"]) for m in _models(session)}
        labels[key] = spec.label or tr("this bound part")
        raise ValueError(cycle_message(cyclic, labels))
    scene = scene_of(project, without=[name] if name else [])
    if previous is None:
        new: bool | set = True
    else:
        new = {face.text() for _, face in spec.references()} - {face.text() for _, face in previous.references()}
    solution = solve(scene, spec, name or "", memory or Memory(), "", new)
    if not solution.ok:
        raise ValueError(solution.problems[0])
    from mobilya.services.bound_joints import check_part
    check_part(project, spec, name)             # stage BP3: a joint that would meet another hole is refused
    return solution


def next_unit(session: Any) -> str:
    following = (session.project() or {}).get("next_numbers", {}).get(BOUND_UNIT)
    if not following:
        numbers = [int(m.get("number") or 0) for m in _models(session)]
        following = max(numbers, default=0) + 1
    return production_id(session.code(), f"{BOUND_UNIT}{following}", "")


def entry(session: Any, model: dict[str, Any], units: dict[str, str]) -> dict[str, Any]:
    """A bound part as bound_describe returns it."""
    unit = units.get(model["name"], "")
    if "error" in model:
        return {"name": model["name"], "label": model.get("label", ""), "state": "error", "error": model["error"]}
    try:
        rows = {row.role: row for row in service.rows([model], session.code())}
    except FurnitureError:
        rows = {}
    return {"name": model["name"], "label": model.get("label", ""), "role": model.get("role", ""), "unit_id": unit,
            "state": model.get("state", "ok"), "state_text": service.state_text(model),
            "summary": service.model_summary(model), "problems": model.get("problems", []),
            "orphans": model.get("orphans", []), "warnings": model.get("warnings", []),
            "faces": model.get("labels", {}), "stale": bool(model.get("stale")), "spec": model.get("spec", {}),
            "joints": _joint_summary(model),
            "copies": [{"role": c["role"], "id": rows[c["role"]].part_id if c["role"] in rows else "",
                        "name": c.get("label", ""), "size": c["size_mm"], "position": c["position_mm"],
                        "material": c.get("material", "")} for c in model.get("copies", ())]}


def _joint_summary(model: dict[str, Any]) -> dict[str, Any]:
    """Stage BP3: what the faces of the first copy got, the holes and the joints not made."""
    from mobilya.services import bound_joints
    data = bound_joints.joints_of(model)
    if not data:
        return {}
    return {"text": bound_joints.joints_text(model), "faces": bound_joints.face_rows(model),
            "holes": sum(len(v) for v in data.get("holes", {}).values()), "problems": list(data.get("problems", ()))}


# ---------------------------------------------------------------------------------------------- model changes
def _check_create(session: Any, args: dict[str, Any]) -> None:
    check_label(args.get("label"), "piece")
    spec = build_spec(session, args.get("spec") or {})
    if not session.light:
        _solve(session, spec)


@command("bound_create", "Create a bound part",
         "A board sized and placed by the faces around it: a placing face (or a start and an end face for copies), "
         "then two directions each from a first face to a second face or a fixed size; gaps, thickness and the panel "
         "model. It follows the faces when they move. Refused with the reason when the faces do not make a board "
         "(not parallel, no room, copies overlapping, a circle of bound parts). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("spec",),
         properties=lambda: {"spec": spec_schema(), "label": label_schema()}, check=_check_create,
         examples=({"spec": {"layout": {"mode": "face", "start": {"face": {"object": "Cabinet", "role": "bottom",
                                                                         "side": "+z"}, "gap": 300}},
                             "a": {"first": {"face": {"object": "Cabinet", "role": "left", "side": "+x"}},
                                   "second": {"face": {"object": "Cabinet", "role": "right", "side": "-x"}}},
                             "b": {"first": {"face": {"object": "Cabinet", "role": "left", "side": "-y"}, "gap": 20},
                                   "second": {"face": {"object": "Cabinet", "role": "back", "side": "-y"}}}},
                    "label": "Raf"},))
def bound_create(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    spec = build_spec(session, args.get("spec") or {})
    label = args["label"].strip() if args.get("label") else (spec.label or None)
    if dry_run:
        solution = _solve(session, spec)
        unit = next_unit(session)
        result = service.describe_solution(solution, unit) if solution is not None else {}
        if spec.joints is not None:             # stage BP3: what every face would get
            from .bound_joints import planned
            result["joints"] = planned(session, spec, None)
        return {**result, "unit_id": unit, "label": label or tr("Bound part"), "spec": spec.to_json()}
    result = session.require_cad().create_bound(session.document, spec.to_json(), label)
    session.changed()
    units = service.unit_ids(_models(session), session.code()) if not session.light else {}
    return {"document": session.document, "name": result["name"], "role": result.get("role", ""),
            "unit_id": units.get(result["name"], "")}


def _check_update(session: Any, args: dict[str, Any]) -> None:
    check_label(args.get("label"), "piece")
    if session.light:
        BoundPart.from_json(args.get("spec") or {})
        return
    model = _model(session, args["name"])
    previous = service.spec_of(model)
    spec = build_spec(session, args.get("spec") or {}, previous.to_json())
    _solve(session, spec, model["name"], previous, Memory.from_json(model.get("memory")))


@command("bound_update", "Change a bound part",
         "Changes the faces, gaps, thickness, placing, copies or panel model of a bound part; only the values given "
         "change (layout, a and b are replaced as a whole when given). Its role and IDs stay. One Undo step; no step "
         "when nothing changes.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",),
         properties=lambda: {"name": _name_schema(), "spec": spec_schema(), "label": label_schema()},
         check=_check_update, examples=({"name": "BoundPart", "spec": {"thickness": 16}},))
def bound_update(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if session.light:
        spec = BoundPart.from_json(args.get("spec") or {})
    else:
        model = _model(session, args["name"])
        spec = build_spec(session, args.get("spec") or {}, service.spec_of(model).to_json())
    label = args["label"].strip() if args.get("label") else None
    if dry_run:
        model = _model(session, args["name"])
        solution = _solve(session, spec, model["name"], service.spec_of(model), Memory.from_json(model.get("memory")))
        unit = service.unit_ids(_models(session), session.code()).get(model["name"], "")
        result = service.describe_solution(solution, unit)
        if spec.joints is not None:             # stage BP3
            from .bound_joints import planned
            result["joints"] = planned(session, spec, model["name"])
        return {**result, "unit_id": unit, "spec": spec.to_json()}
    result = session.require_cad().update_bound(session.document, args["name"], spec.to_json(), label)
    return {"document": session.document, "name": args["name"], "changed": result.get("changed", True)}


def _dependents(session: Any, name: str) -> list[str]:
    return [m["name"] for m in _models(session) if name in service.spec_of(m).objects()]


@command("bound_delete", "Delete a bound part",
         "Deletes a bound part and its boards; bound parts standing on it keep their size as orphans. One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, required=("name",),
         properties=lambda: {"name": _name_schema()},
         check=lambda session, args: None if session.light else _model(session, args["name"]),
         examples=({"name": "BoundPart"},))
def bound_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    if dry_run:
        model = _model(session, args["name"])
        return {"name": model["name"], "label": model.get("label", ""), "copies": len(model.get("copies", ())),
                "orphaned": _dependents(session, model["name"])}
    session.require_cad().delete_bound(session.document, args["name"])
    return {"document": session.document, "name": args["name"]}


@command("bound_rebuild", "Update the bound parts",
         "Solves every bound part again from the model as it is now (after edits in FreeCAD that its expressions could "
         "not follow, e.g. a cabinet turned or the room changed by hand). One Undo step.",
         access=MODEL, undo_steps=1, needs_document=True, examples=({},))
def bound_rebuild(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    models = _models(session)
    if dry_run:
        return {"bound_parts": len(models), "stale": [m["name"] for m in models if m.get("stale")]}
    if not models:
        raise ApiError(tr("The project has no bound parts."), "empty")
    count = session.require_cad().rebuild_bound(session.document)
    return {"document": session.document, "bound_parts": count}


# ---------------------------------------------------------------------------------------------- reading
@command("bound_describe", "Describe the bound parts",
         "Every bound part (or one) with its ID, state (bound; orphan: a face is gone, the last size is kept, with the "
         "reason; cannot be built), the faces it is bound to, its board and the copies with sizes and IDs.",
         access=READ, needs_document=True, properties=lambda: {"name": {"type": "string", "description": tr(
             "Only this bound part (internal name).")}}, examples=({},))
def bound_describe(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    models = [m for m in (session.project() or {}).get("bound", []) or []]
    units = service.unit_ids([m for m in models if "error" not in m], session.code())
    if args.get("name"):
        return entry(session, _model(session, args["name"]), units)
    return {"bound_parts": [entry(session, m, units) for m in models], "next_id": next_unit(session)}


@command("bound_faces", "List the faces for bound parts",
         "Every face a bound part can be bound to, as the panel lists it: object ▸ part ▸ side (cabinet boards by "
         "their stable roles, the room's walls, floor, ceiling and openings, solid-wood parts, other bound parts), "
         "each with the reference to use.",
         access=READ, needs_document=True, properties=lambda: {"object": {"type": "string", "description": tr(
             "Only the faces of this object (internal name).")}}, examples=({"object": "Cabinet"},))
def bound_faces(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    scene = scene_of(session.project())
    owners = [args["object"]] if args.get("object") else None
    if owners and args["object"] not in scene.owners:
        raise ApiError(tr("Object not found: {name}", name=args["object"]), "not_found")
    return {"objects": [{"name": o.name, "label": o.label, "kind": o.kind} for o in scene.owners.values()],
            "faces": candidate_faces(scene, owners)}


@command("bound_nearest", "Find the nearest faces around a point",
         "For a point in the room (mm): the nearest face in each of the six directions (+x, -x, +y, -y, +z, -z of the "
         "world or of an object's frame) that looks towards the point and lies around it, with its distance: the "
         "faces a bound part in that space would be bound to.",
         access=READ, needs_document=True, required=("point",),
         properties=lambda: {"point": {"type": "array", "items": {"type": "number"}, "minItems": 3,
                                       "description": tr("The point (x, y, z) in mm.")},
                             "frame": {"type": "string", "description": tr(
                                 "Directions of this object's frame (internal name); default: the world.")}},
         examples=({"point": [400, 300, 400], "frame": "Cabinet"},))
def bound_nearest(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    scene = scene_of(session.project())
    frame = Frame()
    if args.get("frame"):
        owner = scene.owners.get(args["frame"])
        if owner is None:
            raise ApiError(tr("Object not found: {name}", name=args["frame"]), "not_found")
        frame = owner.frame
    point = tuple(float(v) for v in args["point"][:3])
    found = nearest_faces(scene, point, frame)
    return {"frame": frame.to_json(), "faces": {key: {"ref": item.ref.to_json(), "label": item.label,
                                                      "distance": item.distance} for key, item in found.items()}}


@command("bound_space", "Find the space at a clicked point and a board for it",
         "What a click in the 3D view does on the bound part page: the face under a point (mm, world; the clicked "
         "object and part decide where faces meet), the space in front of it (behind a door or drawer front) with "
         "what closes it in each of the six directions of that object's frame, and a bound part for it ready for "
         "bound_create: a shelf (lying), a partition (standing across) or a divider (standing along), spread evenly "
         "in the space or on the clicked face. Nothing is made.",
         access=READ, needs_document=True, required=("point",),
         properties=lambda: {
             "point": {"type": "array", "items": {"type": "number"}, "minItems": 3,
                       "description": tr("The point (x, y, z) in mm.")},
             "object": {"type": "string", "description": tr("The clicked object (internal name).")},
             "role": {"type": "string", "description": tr("Its clicked part (stable role).")},
             "kind": {"type": "string", "enum": list(pick.KINDS), "description": tr(
                 "shelf: a lying board; partition: standing across the front; divider: standing along it.")},
             "placing": {"type": "string", "enum": list(pick.PLACINGS), "description": tr(
                 "spread: copies with equal gaps in the space; face: on the clicked face; auto: on the clicked face "
                 "when it is parallel to the board, else spread.")},
             "count": {"type": "integer", "minimum": 1, "maximum": MAX_COUNT},
             "align": {"type": "string", "enum": list(ALIGNS)},
             "gap": _number(tr("Gap from the face the board is placed on.")),
             "thickness": _number(tr("Board thickness; default: the panel model's.")),
             "panel": {"type": "string", "description": tr("A panel model key (panel_model_list).")}},
         examples=({"point": [400, 552, 600], "object": "Cabinet", "role": "back", "kind": "shelf"},))
def bound_space(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    scene = scene_of(session.project())
    point = tuple(float(v) for v in args["point"][:3])
    hit = pick.face_at(scene, point, args.get("object", ""), args.get("role", ""))
    if hit is None:
        raise ApiError(tr("No face of a Freeniture part there: click a face of a cabinet, a wall or a bound part."),
                       "not_found")
    space = pick.space_at(scene, hit)
    panel = None
    if args.get("panel"):
        panel = panel_models.find(library(session), args["panel"])
        if panel is None:
            raise ApiError(tr("Unknown panel model: {key}", key=args["panel"]), "not_found")
    panel = panel or default_model(session)
    kind = args.get("kind", "shelf")
    result = {**space.to_json(), "face_label": scene.label(hit.ref), "kind": kind,
              "lines": space.lines()}
    try:
        spec = pick.propose(space, kind, args.get("placing", "auto"), int(args.get("count", 1)), args.get("align", ""),
                            float(args.get("gap", 0.0)), args.get("thickness"), panel)
        solution = _solve(session, spec)
    except ValueError as exc:
        return {**result, "spec": None, "problem": str(exc)}
    described = service.describe_solution(solution, next_unit(session)) if solution is not None else {}
    return {**result, "spec": spec.to_json(), "board": described}


# ---------------------------------------------------------------------------------------------- panel models
@command("panel_model_list", "List the panel models",
         "The panel models a bound part can become: the boards of the material catalogue (and the chosen material "
         "libraries) and the workshop's own: material, thickness, banded edges L1 L2 W1 W2 and band thickness, grain, "
         "reference face; which one is the default.", access=READ, examples=({},))
def panel_model_list(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    models = library(session)
    return {"models": [service.model_row(m) for m in models], "default": default_model(session, models).key}


def _model_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["key", "name", "material", "thickness"],
            "properties": {"key": {"type": "string", "description": tr("Short key: lower-case letters, digits, _.")},
                           "name": {"type": "string"}, "material": {"type": "string"},
                           "thickness": _number(describe("Board thickness", "mm")),
                           "band": _number(describe("Edge band thickness", "mm")),
                           "edges": {"type": "array", "items": {"type": "boolean"}, "minItems": 4, "description": tr(
                               "Banded edges L1, L2 (along the length, L1 the visible one), W1, W2 (the ends).")},
                           "grain": {"type": "string", "enum": list(panel_models.GRAINS)},
                           "reference": {"type": "string", "enum": list(panel_models.REFERENCES)},
                           "source": {"type": "string"}}}


def _check_model(session: Any, args: dict[str, Any]) -> None:
    PanelModel.from_json({k: v for k, v in args["model"].items() if k != "source"})


@command("panel_model_save", "Save a panel model",
         "Adds the workshop's own panel model (kept in the user data folder, next to the prices). A model with the "
         "same key and other values is replaced only with replace.",
         access=EXPORT, required=("model",), check=_check_model,
         properties=lambda: {"model": _model_schema(), "replace": {"type": "boolean", "default": False,
                                                                   "description": tr("Replace an own model with the "
                                                                                     "same key.")},
                             "default": {"type": "boolean", "default": False,
                                         "description": tr("Make it the default for new bound parts.")}},
         examples=({"model": {"key": "mese_18", "name": "Meşe kaplama 18 mm", "material": "MDF Lam",
                              "thickness": 18, "band": 2, "edges": [True, True, False, False]}},))
def panel_model_save(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    model = PanelModel.from_json({k: v for k, v in args["model"].items() if k != "source"})
    if dry_run:
        own = service.own_models(session.settings.data_dir)
        current = panel_models.find(own, model.key)
        if current is not None and current != model and not args.get("replace"):
            raise ApiError(tr("A panel model '{key}' already exists with other values; nothing was replaced.",
                              key=model.key), "exists")
        return {"key": model.key, "result": "unchanged" if current == model else "replaced" if current else "added"}
    try:
        result = service.save_model(session.settings.data_dir, model, bool(args.get("replace")))
    except FurnitureError as exc:
        raise ApiError(str(exc), "exists") from exc
    if args.get("default"):
        session.prefs.set(DEFAULT_MODEL_PREFERENCE, model.key)
    return {"key": model.key, "result": result}


@command("panel_model_delete", "Remove a panel model",
         "Removes one of the workshop's own panel models (the catalogue's cannot be removed). Bound parts keep their "
         "copy.", access=EXPORT, required=("key",),
         properties=lambda: {"key": {"type": "string", "description": tr("Key of the model.")}},
         examples=({"key": "mese_18"},))
def panel_model_delete(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    own = service.own_models(session.settings.data_dir)
    if panel_models.find(own, args["key"]) is None:
        raise ApiError(tr("Only the workshop's own panel models can be removed; '{key}' is not one.", key=args["key"]),
                       "not_found")
    if dry_run:
        return {"key": args["key"]}
    service.delete_model(session.settings.data_dir, args["key"])
    return {"key": args["key"], "removed": True}


@command("panel_model_import", "Import panel models",
         "Adds the panel models of a file to the workshop's own; a model with a known key and other values is left as "
         "it is unless replace. The dry run only reports.", access=EXPORT, required=("path",),
         properties=lambda: {"path": {"type": "string", "minLength": 1, "description": tr("The panel model file "
                                                                                           "(.json).")},
                             "replace": {"type": "boolean", "default": False,
                                         "description": tr("Replace own models with the same key.")}},
         examples=({"path": "panel_models.json"},))
def panel_model_import(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    source = resolve(session, args["path"], (".json",))
    try:
        result = service.import_models(session.settings.data_dir, source, bool(args.get("replace")), dry_run)
    except FurnitureError as exc:
        raise ApiError(str(exc), "refused") from exc
    return {"added": list(result.added), "replaced": list(result.replaced), "conflicts": list(result.conflicts),
            "unchanged": list(result.unchanged)}


@command("panel_model_export", "Export panel models",
         "Writes the workshop's own panel models (or the keys given, also catalogue ones) to a file for another "
         "computer.", access=EXPORT, required=("path",),
         properties=lambda: {"path": path_schema(".json"), "overwrite": overwrite_schema(),
                             "keys": {"type": "array", "items": {"type": "string"},
                                      "description": tr("Only these models; default: the workshop's own.")}},
         examples=({"path": "panel_models.json"},))
def panel_model_export(session: Any, args: dict[str, Any], dry_run: bool) -> dict[str, Any]:
    target = resolve(session, args["path"], (".json",))
    if args.get("keys"):
        models = library(session)
        chosen = [panel_models.find(models, key) for key in args["keys"]]
        missing = [key for key, model in zip(args["keys"], chosen) if model is None]
        if missing:
            raise ApiError(tr("Unknown panel model: {key}", key=", ".join(missing)), "not_found")
    else:
        chosen = service.own_models(session.settings.data_dir)
    if not chosen:
        raise ApiError(tr("There are no own panel models to export."), "empty")
    if dry_run:
        return {**plan(target, bool(args.get("overwrite"))), "models": len(chosen)}
    target.parent.mkdir(parents=True, exist_ok=True)
    path, backup = write(target, bool(args.get("overwrite")), lambda p: service.write_models(p, chosen))
    return {"path": path, "backup": backup, "models": len(chosen)}


__all__ = ["build_spec", "default_model", "face_schema", "library", "spec_schema"]
