"""Bound parts in the FreeCAD model (stage BP1).

A bound part is an ``App::Part`` (``FurnitureKind="bound_part"``, a ``ProductionNumber`` from the document's
counter, never given again) with a native parameter object outside its group (``App::FeaturePython`` without a
Python proxy, like the cabinets: the file opens without Freeniture) and one ``Part::Box`` per copy
(``FurnitureRole`` ``bound_<n>_<k>``, ``FurnitureGroup`` "bound", ``PanelMaterial``, ``ThicknessAxis``).

**Driven by FreeCAD expressions.** The container's ``Placement`` is bound to the host's (``Cabinet001.Placement``)
when the host is an object with a native placement, so the boards stand in the host's frame; each board's
``Placement.Base`` and ``Length``/``Width``/``Height`` are linear expressions of the referenced boards
(``Left001.Placement.Base.x + Left001.Length``), the other objects' placements and the parameter object's
``Thickness``, gaps, sizes and step. A native edit of the cabinet's ``Width`` moves its right side and the bound
part follows at the next recompute. Faces FreeCAD cannot follow natively (walls from the room's JSON, an orphan's
last place) are constants that Freeniture renews.

**Stage BP4: faces at an angle.** The box is the rectangle the board is cut from (its expressions follow the faces,
the angles as constant coefficients); a trapezoid, a triangle or a bevelled or mitred end is the box minus its offcuts
(``bound_joints``: a static tool bound to the box's corner, the solid kept as ``BoardShape``). An edit in FreeCAD
itself that changes the shape (not only the place) is followed at the next Freeniture change (``stale`` meanwhile).

**One transaction per change.** ``document_ops.transaction`` calls ``release`` when a Freeniture change starts (every
bound expression is replaced by its value, so a cabinet may delete or rename the boards it references without
leaving broken expressions) and ``sync`` before it is committed: every bound part is solved again from the model as
it is now (in dependency order, orphans kept, cycles reported), its boards are rebuilt and the expressions bound
again, and every board is checked against the solution. So a cabinet change, a room change or a change of another
bound part carries its bound parts along in the same Undo step.
"""
from dataclasses import replace
import json
import logging
import math
from typing import Any

from mobilya.domain.bound.geometry import AXES, SIZE_PROPERTIES, Frame, Lin
from mobilya.domain.bound.scene import scene_of
from mobilya.domain.bound.solver import (
    ERROR, OK, ORPHAN, Input, Memory, Solution, cycle_message, solution_boxes, solve, solve_all, would_cycle,
)
from mobilya.domain.bound.spec import NATIVE, NATIVE_DOCS, BoundPart, from_native, native_values
from mobilya.i18n import tr
from .document_ops import document, is_valid, transaction, validate_shape
from . import numbering

LOG = logging.getLogger("mobilya")
KIND = "bound_part"
PARAMETER_KIND = "bound_part_parameters"
TRANSACTIONS = ("Create bound part", "Change bound part", "Delete bound part", "Update bound parts")
PROPERTY_TYPES = {"list": "App::PropertyStringList", "str": "App::PropertyString", "int": "App::PropertyInteger",
                  "length": "App::PropertyLength", "distance": "App::PropertyDistance"}
# What Freeniture writes after solving (read-only in the property editor).
STATE = {"BoundState": "App::PropertyString", "BoundProblems": "App::PropertyStringList",
         "BoundOrphans": "App::PropertyStringList", "LastPlanes": "App::PropertyString",
         "BoardFaces": "App::PropertyString"}
COLOR = (0.84, 0.72, 0.53)
ORPHAN_COLOR = (0.93, 0.62, 0.38)
MAX_LABEL = 80
CHECK = 1e-6


# ---------------------------------------------------------------------------------------------- reading
def roots(doc: Any) -> list[Any]:
    return [obj for obj in doc.Objects if obj.isDerivedFrom("App::Part") and getattr(obj, "FurnitureKind", "") == KIND]


def _root(doc: Any, name: str) -> Any:
    root = doc.getObject(name or "")
    if root is None or not root.isDerivedFrom("App::Part") or getattr(root, "FurnitureKind", "") != KIND:
        raise RuntimeError(tr("Bound part not found; the document may have been closed."))
    return root


def boards(root: Any) -> dict[str, Any]:
    """Copy role -> its ``Part::Box`` (the drilled cuts and their tools of stage BP3 are left out)."""
    return {child.FurnitureRole: child for child in root.Group
            if getattr(child, "FurnitureOwner", "") == root.Name and getattr(child, "FurnitureRole", "")
            and "::" not in child.FurnitureRole}


def _native(params: Any) -> dict[str, Any]:
    values = {}
    for prop, kind in NATIVE.items():
        if prop in params.PropertiesList:
            value = getattr(params, prop)
            values[prop] = value.Value if kind in ("length", "distance") else value
    return values


def spec_of(root: Any) -> BoundPart:
    return from_native(_native(root.Parameters), root.Label)


def memory_of(root: Any) -> Memory:
    try:
        return Memory.from_json(json.loads(getattr(root.Parameters, "LastPlanes", "") or "{}"))
    except (ValueError, json.JSONDecodeError):
        return Memory()


def frame_of(obj: Any) -> Frame:
    """The frame of a placement: its turn about the vertical and (BP6, a board along a slope) its tilt."""
    import FreeCAD
    base = obj.Placement.Base
    rotation = obj.Placement.Rotation
    x_axis = rotation.multVec(FreeCAD.Vector(1, 0, 0))
    z_axis = rotation.multVec(FreeCAD.Vector(0, 0, 1))
    angle = math.atan2(x_axis.y, x_axis.x)
    tilt = math.degrees(math.atan2(math.sin(angle) * z_axis.x - math.cos(angle) * z_axis.y, z_axis.z))
    return Frame(base.x, base.y, base.z, round(math.degrees(angle) % 360, 9),
                 round(tilt, 9) if abs(tilt) > 1e-9 else 0.0)


def placement_of(frame: Frame) -> Any:
    """A FreeCAD placement of a frame: turned about the vertical, then tilted about its own x (as the room's sloped
    ceilings)."""
    import FreeCAD
    rotation = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), frame.angle)
    if frame.tilted:
        rotation = rotation.multiply(FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), frame.tilt))
    return FreeCAD.Placement(FreeCAD.Vector(*frame.origin), rotation)


def _part_dict(obj: Any, role: str) -> dict[str, Any]:
    return {"name": obj.Name, "label": obj.Label, "role": role,
            "size_mm": [obj.Length.Value, obj.Width.Value, obj.Height.Value],
            "position_mm": [obj.Placement.Base.x, obj.Placement.Base.y, obj.Placement.Base.z],
            "thickness_axis": getattr(obj, "ThicknessAxis", ""), "group": getattr(obj, "FurnitureGroup", "")}


def project_of(doc: Any) -> dict[str, Any]:
    """The project as the scene needs it, read straight from the FreeCAD objects (no inspection, no checks)."""
    from dataclasses import asdict
    from . import holes, room as room_model
    from .cabinets import _placement, cabinet_roots
    from .solid import pieces
    cabinets = []
    for root in cabinet_roots(doc):
        params = getattr(root, "Parameters", None)
        lines = list(getattr(params, "Overrides", []) or []) if params is not None else []
        left_out = [line.split("/")[0] for line in lines if line.replace(" ", "").endswith("/deleted=true")]
        model = {"name": root.Name, "label": root.Label, "placement": _placement(root),
                 "number": numbering.stored(root), "left_out": left_out,
                 "parts": [_part_dict(obj, role) for role, obj in holes.panels(root).items()]}
        try:                                    # stage BP3: the joints are checked against the cabinet's own holes
            from .cabinets import _spec
            model["parameters"] = asdict(_spec(root))
        except ValueError:
            pass
        cabinets.append(model)
    project: dict[str, Any] = {"cabinets": cabinets, "solids": [], "bound": []}
    room_root = room_model.container(doc)
    if room_root is not None:
        try:
            project["room"] = {"name": room_root.Name, "label": room_root.Label,
                               "spec": room_model.read(room_root).to_json()}
        except (ValueError, json.JSONDecodeError):
            LOG.exception("The room could not be read for the bound parts")
    from . import canvas, face_box
    boxes = face_box.inspect(doc)               # stage BP5: boxes of faces
    if boxes:
        project["face_boxes"] = boxes
    canvases = canvas.inspect(doc)              # the furniture canvas: its semantic faces
    if canvases:
        project["canvases"] = canvases
    for root in pieces.roots(doc):
        try:
            project["solids"].append({"name": root.Name, "label": root.Label, "placement": pieces._placement(root),
                                      "number": numbering.stored(root),
                                      "parameters": asdict(pieces.spec_of(root))})
        except (ValueError, TypeError):
            LOG.exception("Solid-wood piece %s could not be read for the bound parts", root.Name)
    for root in roots(doc):
        model = {"name": root.Name, "label": root.Label, "frame": frame_of(root).to_json(),
                 "copies": [_bound_dict(obj, role) for role, obj in sorted(boards(root).items())]}
        try:                                    # stage BP3: the joint planning solves the parts again
            model["spec"] = spec_of(root).to_json()
            model["memory"] = memory_of(root).to_json()
        except ValueError:
            model["error"] = "spec"
        project["bound"].append(model)
    return project


def _bound_dict(obj: Any, role: str) -> dict[str, Any]:
    """A bound board as the scene and the outputs read it (stage BP4: with its true solid when it is shaped)."""
    from .bound_joints import board_shape
    data = _part_dict(obj, role)
    shape = board_shape(obj)
    if shape is not None:
        data["outline"] = shape
    return data


# ---------------------------------------------------------------------------------------------- expressions
def _unbind(obj: Any) -> None:
    for path, _ in list(obj.ExpressionEngine or []):
        obj.setExpression(path.lstrip("."), None)


def release(doc: Any) -> None:
    """Every bound expression replaced by its value (start of a Freeniture change; ``sync`` binds them again)."""
    for root in roots(doc):
        _unbind(root)
        for obj in boards(root).values():
            _unbind(obj)


def _bind(obj: Any, path: str, value: Lin) -> None:
    text = value.expression()
    if text is not None:
        obj.setExpression(path, text)
        return
    obj.setExpression(path, None)
    if path.startswith("Placement.Base."):
        placement = obj.Placement
        setattr(placement.Base, path[-1], value.value)
        obj.Placement = placement
    else:
        setattr(obj, path, value.value)


def _ensure_properties(params: Any) -> None:
    for prop, kind in NATIVE.items():
        if prop not in params.PropertiesList:
            params.addProperty(PROPERTY_TYPES[kind], prop, "Bound part", NATIVE_DOCS.get(prop, ""))
    for prop, kind in STATE.items():
        if prop not in params.PropertiesList:
            params.addProperty(kind, prop, "Bound part (hesaplanan)")
            params.setEditorMode(prop, 1)


def _set(params: Any, spec: BoundPart) -> None:
    for prop, value in native_values(spec).items():
        if getattr(params, prop) != value:
            setattr(params, prop, value)


def _new_board(doc: Any, root: Any, role: str) -> Any:
    obj = doc.addObject("Part::Box", "BoundBoard")
    for prop in ("FurnitureRole", "FurnitureOwner", "FurnitureGroup", "PanelMaterial", "ThicknessAxis"):
        obj.addProperty("App::PropertyString", prop, "Furniture")
    obj.FurnitureRole, obj.FurnitureOwner, obj.FurnitureGroup = role, root.Name, "bound"
    root.addObject(obj)
    return obj


def _copy_label(spec: BoundPart, index: int) -> str:
    """A board's label in the tree: always numbered (FreeCAD keeps labels unique; the bound part has the name)."""
    return f"{spec.label or tr('Bound part')} ({index})"


def _state(root: Any, solution: Solution) -> None:
    params = root.Parameters
    _ensure_properties(params)
    params.BoundState = solution.state
    params.BoundProblems = list(solution.problems)
    params.BoundOrphans = [f"{slot}: {reason}" for slot, reason in solution.orphans]
    if solution.ok:
        params.LastPlanes = json.dumps(solution.memory.to_json(), ensure_ascii=False, sort_keys=True)
        params.BoardFaces = json.dumps({"axes": solution.axes, "faces": {k: list(v) for k, v in solution.faces.items()}},
                                       sort_keys=True)


def _paint(obj: Any, orphan: bool) -> None:
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        view.ShapeColor = ORPHAN_COLOR if orphan else COLOR


def _write(doc: Any, root: Any, solution: Solution) -> dict[str, str]:
    """The boards of a solved bound part, bound to what they follow; returns {copy role: object name}."""
    for child in root.Group:
        if getattr(child, "FurnitureOwner", "") != root.Name:
            raise RuntimeError(tr("The bound part's group contains an object that does not belong to it; stopped."))
    spec, host = solution.spec, solution.host
    if host.placement:
        root.setExpression("Placement", host.placement)
    else:
        root.setExpression("Placement", None)
        root.Placement = placement_of(host.frame)
    existing = boards(root)
    wanted = {copy.role for copy in solution.copies}
    from . import bound_joints
    for role, obj in existing.items():
        if role not in wanted:
            bound_joints.remove_copy(doc, root, role, existing)      # stage BP3: its holes go first
            doc.removeObject(obj.Name)
    names = {}
    axis = "XYZ"[solution.axes["t"]]
    for copy in solution.copies:
        obj = existing.get(copy.role) or _new_board(doc, root, copy.role)
        label = _copy_label(spec, copy.index)
        if obj.Label != label:
            obj.Label = label
        obj.PanelMaterial = spec.panel.material
        obj.ThicknessAxis = axis
        for index, name in enumerate(AXES):
            _bind(obj, f"Placement.Base.{name}", copy.low[index])
            _bind(obj, SIZE_PROPERTIES[index], copy.high[index] - copy.low[index])
        _paint(obj, bool(solution.orphans))
        names[copy.role] = obj.Name
    _state(root, solution)
    return names


def _verify(root: Any, solution: Solution) -> None:
    found = boards(root)
    if set(found) != {copy.role for copy in solution.copies}:
        raise RuntimeError(tr("The bound part's boards do not match its faces: {part}", part=root.Label))
    for copy in solution.copies:
        obj = found[copy.role]
        validate_shape(obj)
        actual = [obj.Length.Value, obj.Width.Value, obj.Height.Value,
                  obj.Placement.Base.x, obj.Placement.Base.y, obj.Placement.Base.z]
        expected = list(copy.size) + list(copy.position)
        if any(abs(a - b) > CHECK * max(1.0, abs(b) / 1000) for a, b in zip(actual, expected)):
            LOG.error("Bound board %s: actual %s expected %s expressions %s", obj.Name, actual, expected,
                      obj.ExpressionEngine)
            raise RuntimeError(tr("Bound part size/position error: {part}", part=obj.Label))


def sync(doc: Any) -> int:
    """Solve and rebuild every bound part of the document (inside the caller's transaction); returns how many."""
    from . import bound_joints
    found = roots(doc)
    if not found:
        bound_joints.apply_cabinets(doc, None)      # stage BP3: the last bound part took its joint holes with it
        return 0
    project = project_of(doc)
    scene = scene_of(project)
    inputs, broken = [], {}
    for root in found:
        try:
            spec = spec_of(root)
        except ValueError as exc:
            broken[root.Name] = str(exc)
            continue
        inputs.append(Input(root.Name, spec, memory_of(root), root.Parameters.Name))
    written: dict[str, Solution] = {}
    placed_boxes: dict[str, list] = {}

    def placed(solution: Solution):
        root = doc.getObject(solution.name)
        if not solution.ok:
            _state(root, solution)
            return None
        try:
            names = _write(doc, root, solution)
        except (RuntimeError, ValueError) as exc:
            # One bound part that cannot be written never blocks the change that is being made (a cabinet resize):
            # it is reported and keeps its boards.
            LOG.exception("Bound part %s could not be built", root.Name)
            solution.state, solution.copies = ERROR, []
            solution.problems.append(str(exc))
            _state(root, solution)
            return None
        written[solution.name] = solution
        placed_boxes[solution.name] = solution_boxes(solution, names)
        return placed_boxes[solution.name]
    solve_all(scene, inputs, placed)
    for name, reason in broken.items():
        root = doc.getObject(name)
        _ensure_properties(root.Parameters)
        root.Parameters.BoundState = ERROR
        root.Parameters.BoundProblems = [reason]
    doc.recompute()
    frozen = []
    for name, solution in written.items():
        try:
            _verify(doc.getObject(name), solution)
        except RuntimeError:
            frozen.append(name)
            _freeze(doc.getObject(name), solution)
    if frozen:
        doc.recompute()
        for name in frozen:
            _verify(doc.getObject(name), written[name])
    _joints(doc, project, scene, written, placed_boxes)
    return len(found)


def _joints(doc: Any, project: dict[str, Any], scene: Any, written: dict[str, Solution],
            placed_boxes: dict[str, list]) -> None:
    """Stage BP3: the joints of every bound part, holes in both boards, in the same step."""
    from mobilya.domain.bound.joints import plan_joints
    from mobilya.domain.bound.scene import bound_owner
    from mobilya.services.bound_joints import cabinets_of
    from . import bound_joints
    full = scene.copy()
    for name, solution in written.items():
        full.add(bound_owner(name, solution.spec.label or tr("Bound part"), solution.host.frame), placed_boxes[name])
    joint_plan = plan_joints(full, list(written.values()), cabinets_of(project))
    bound_joints.apply(doc, joint_plan, written)


def _freeze(root: Any, solution: Solution) -> None:
    """The boards at their solved sizes without expressions (FreeCAD computed something else from them): the model is
    right, it only does not follow native edits until the next change; the reason is kept with the part."""
    LOG.error("Bound part %s: the expressions gave other sizes; the boards are set to their solved values", root.Name)
    _unbind(root)
    root.Placement = placement_of(solution.host.frame)
    found = boards(root)
    for copy in solution.copies:
        obj = found[copy.role]
        _unbind(obj)
        for index, name in enumerate(AXES):
            _bind(obj, f"Placement.Base.{name}", Lin.constant(copy.low[index].value))
            _bind(obj, SIZE_PROPERTIES[index], Lin.constant(copy.size[index]))
    problems = list(root.Parameters.BoundProblems or [])
    problems.append(tr("The board does not follow its faces in FreeCAD itself until the next change (see the log)."))
    root.Parameters.BoundProblems = problems


# ---------------------------------------------------------------------------------------------- changes
def _check_label(label: Any) -> str | None:
    if label is None:
        return None
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > MAX_LABEL:
        raise ValueError(tr("A name must have 1–{maximum} characters.", maximum=MAX_LABEL))
    return label.strip()


def check(doc: Any, spec: BoundPart, name: str | None = None, previous: BoundPart | None = None) -> Solution:
    """Solve ``spec`` against the model as it is (no transaction): the refusals come before any change."""
    project = project_of(doc)
    scene = scene_of(project, without=[name] if name else [])
    specs = {}
    for root in roots(doc):
        if root.Name == name:
            continue
        try:
            specs[root.Name] = spec_of(root)
        except ValueError:
            continue
    key = name or "__new__"
    specs[key] = spec
    cyclic = would_cycle(specs)
    if key in cyclic:
        labels = {n: (s.label or n) for n, s in specs.items()}
        labels[key] = spec.label or tr("this bound part")
        raise ValueError(cycle_message(cyclic, labels))
    if previous is None:
        new: bool | set = True
    else:
        before = {face.text() for _, face in previous.references()}
        new = {face.text() for _, face in spec.references()} - before
    memory = memory_of(_root(doc, name)) if name else Memory()
    solution = solve(scene, spec, name or "", memory, "", new)
    if not solution.ok:
        raise ValueError(solution.problems[0])
    from mobilya.services.bound_joints import check_part
    check_part(project, spec, name)             # stage BP3: a joint that would meet a hole is refused
    return solution


def create_bound(document_name: str, spec: dict[str, Any], label: str | None = None, keep_role: bool = False
                 ) -> dict[str, Any]:
    """A new bound part, one Undo step "Create bound part"; refused (no step) when its faces do not make a board.
    ``keep_role``: the role of ``spec`` is kept (a project rebuilt from its JSON keeps its IDs)."""
    part = BoundPart.from_json(spec)
    label = _check_label(label)
    doc = document(document_name)
    check(doc, part)
    numbering.freeze(doc)
    with transaction(doc, "Create bound part"):
        root, part = new_part(doc, part, label, keep_role)
    return {"document": doc.Name, "name": root.Name, "role": part.role}


def new_part(doc: Any, part: BoundPart, label: str | None = None, keep_role: bool = False) -> tuple[Any, BoundPart]:
    """A new bound part's container and parameter object, inside the caller's transaction (the boards come with the
    transaction's ``sync``). Also what the furniture canvas makes its boards with."""
    root = doc.addObject("App::Part", "BoundPart")
    params = doc.addObject("App::FeaturePython", "BoundPartParameters")
    params.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
    params.FurnitureKind = PARAMETER_KIND
    root.addProperty("App::PropertyLink", "Parameters", "Bound part")
    root.Parameters = params
    root.addProperty("App::PropertyString", "FurnitureKind", "Bound part")
    root.FurnitureKind = KIND
    number = numbering.give(doc, root)
    if not keep_role:
        part = replace(part, role=f"bound_{number}")
    root.Label = label or part.label or tr("Bound part {number}", number=part.number)
    part = replace(part, label=root.Label)
    params.Label = tr("{part} · Parameters", part=root.Label)
    _ensure_properties(params)
    _set(params, part)
    return root, part


def change_part(root: Any, part: BoundPart) -> None:
    """A bound part's new specification, inside the caller's transaction."""
    root.Label = part.label or root.Label
    root.Parameters.Label = tr("{part} · Parameters", part=root.Label)
    _ensure_properties(root.Parameters)
    _set(root.Parameters, part)


def update_bound(document_name: str, name: str, spec: dict[str, Any], label: str | None = None) -> dict[str, Any]:
    """New faces, gaps, thickness, placing or panel model for a bound part (its role stays), one Undo step."""
    doc = document(document_name)
    root = _root(doc, name)
    old = spec_of(root)
    label = _check_label(label) or root.Label
    part = replace(BoundPart.from_json(spec), role=old.role, label=label)
    check(doc, part, name, old)
    if part == old and label == root.Label:
        return {"document": doc.Name, "name": name, "role": old.role, "changed": False}
    numbering.freeze(doc)
    with transaction(doc, "Change bound part"):
        root.Label = label
        root.Parameters.Label = tr("{part} · Parameters", part=label)
        _ensure_properties(root.Parameters)
        _set(root.Parameters, part)
    return {"document": doc.Name, "name": name, "role": old.role, "changed": True}


def delete_bound(document_name: str, name: str) -> str:
    """Delete a bound part (one Undo step); the bound parts on it keep their place as orphans."""
    doc = document(document_name)
    root = _root(doc, name)
    numbering.freeze(doc)
    with transaction(doc, "Delete bound part"):
        remove_part(doc, root)
    return name


def remove_part(doc: Any, root: Any) -> None:
    """A bound part with its boards and parameters, inside the caller's transaction (never an object of the user's)."""
    for child in list(root.Group):
        if getattr(child, "FurnitureOwner", "") != root.Name:
            raise RuntimeError(tr("The bound part's group contains an object that does not belong to it; nothing "
                                  "was deleted."))
    from . import bound_joints
    bound_joints.remove_all(doc, root)       # stage BP3: the drilled cuts before the boards they cut
    params = root.Parameters
    children = [child.Name for child in root.Group]
    origin = root.Origin.Name if getattr(root, "Origin", None) else None
    root.Group = []
    for child in children:
        doc.removeObject(child)
    doc.removeObject(root.Name)
    if origin and doc.getObject(origin):
        doc.removeObject(origin)
    if params is not None and doc.getObject(params.Name):
        doc.removeObject(params.Name)


def rebuild_bound(document_name: str) -> int:
    """Solve every bound part again from the model (after native edits FreeCAD could not follow), one step."""
    doc = document(document_name)
    if not roots(doc):
        return 0
    with transaction(doc, "Update bound parts"):
        pass                            # the transaction's own sync does the work
    return len(roots(doc))


# ---------------------------------------------------------------------------------------------- inspection
def inspect(doc: Any) -> list[dict[str, Any]]:
    """Every bound part as the panel, the outputs and the commands read it."""
    found = roots(doc)
    if not found:
        return []
    numbers = numbering.numbers(doc, "B")
    project = project_of(doc)
    scene = scene_of(project, without=[root.Name for root in found])
    inputs, specs = [], {}
    for root in found:
        try:
            specs[root.Name] = spec_of(root)
            inputs.append(Input(root.Name, specs[root.Name], memory_of(root)))
        except ValueError:
            continue
    solutions, _ = solve_all(scene, inputs)
    result = []
    for root in found:
        params = root.Parameters
        base = {"document": doc.Name, "name": root.Name, "label": root.Label, "number": numbers.get(root.Name, 0),
                "frame": frame_of(root).to_json()}
        if getattr(root, "CanvasOwner", ""):         # a board of a furniture canvas (cad.canvas)
            base.update(canvas=root.CanvasOwner, canvas_key=getattr(root, "CanvasKey", ""))
        spec = specs.get(root.Name)
        if spec is None:
            result.append({**base, "error": "; ".join(getattr(params, "BoundProblems", []) or [])
                           or tr("The bound part could not be read."), "copies": [], "state": ERROR})
            continue
        copies = []
        from . import bound_joints
        cuts = bound_joints.drilled(root)
        for role, obj in sorted(boards(root).items()):
            shape = cuts[role].Shape if role in cuts else obj.Shape        # stage BP3: the drilled board when drilled
            item = _bound_dict(obj, role)
            item.update({"valid": bool(not shape.isNull() and is_valid(shape)), "solid_count": len(shape.Solids),
                         "material": obj.PanelMaterial})
            copies.append(item)
        try:
            stored = json.loads(getattr(params, "BoardFaces", "") or "{}")
        except json.JSONDecodeError:
            stored = {}
        solution = solutions.get(root.Name)
        stale = False
        if solution is not None and solution.ok:
            model = {c["role"]: c for c in copies}
            stale = set(model) != {c.role for c in solution.copies} or any(
                abs(a - b) > 1e-6 for c in solution.copies
                for a, b in zip(list(c.size) + list(c.position),
                                model[c.role]["size_mm"] + model[c.role]["position_mm"]))
            stale = stale or any(_shape_differs(c, model.get(c.role, {}).get("outline")) for c in solution.copies)
        state, problems, orphans = health(params, solution)
        result.append({**base, "role": spec.role, "spec": spec.to_json(),
                       "state": state, "problems": problems, "orphans": orphans,
                       "stored_state": getattr(params, "BoundState", "") or OK,
                       "warnings": list(solution.warnings) if solution is not None else [],
                       "overlaps": [list(o) for o in solution.overlaps] if solution is not None else [],
                       "labels": dict(solution.labels) if solution is not None else {},
                       "host": memory_of(root).host, "memory": memory_of(root).to_json(), "axes": stored.get("axes", {}), "faces": stored.get("faces", {}),
                       "copies": copies, "copy_count": len(copies), "stale": bool(stale),
                       **({"joint_signature": params.JointSignature} if "JointSignature" in params.PropertiesList
                          else {})})
    return result


def health(params: Any, solution: Solution | None) -> tuple[str, list[str], list[str]]:
    """F04: (state, problems, orphans) of a bound part: the worse of what was last written to the model and what
    solving it now gives, so a native edit that breaks it is never hidden behind an older "ok"."""
    stored = getattr(params, "BoundState", "") or OK
    problems = list(getattr(params, "BoundProblems", []) or [])
    orphans = list(getattr(params, "BoundOrphans", []) or [])
    if solution is None:
        current, now, lost = ERROR, [tr("The bound part could not be solved.")], []
    else:
        current, now = solution.state, list(solution.problems)
        lost = [f"{slot}: {reason}" for slot, reason in solution.orphans]
    rank = {OK: 0, ORPHAN: 1, ERROR: 2}
    state = max((stored, current), key=lambda value: rank.get(value, 2))
    return state, list(dict.fromkeys(now + problems)), list(dict.fromkeys(lost + orphans))


def _shape_differs(copy: Any, stored: Any) -> bool:
    """BP4: the solid a fresh solve gives is not the one the board was cut to (an edit in FreeCAD itself)."""
    from mobilya.domain.bound.outline import Shape
    kept = Shape.from_json(stored)
    if not copy.shaped or kept is None:
        return copy.shaped != (kept is not None)
    fresh = copy.outline.shape(copy.position)
    if len(fresh.vertices) != len(kept.vertices):
        return True
    return any(min(max(abs(a - b) for a, b in zip(v, w)) for w in kept.vertices) > 1e-4 for v in fresh.vertices)


def inspect_bound(document_name: str) -> list[dict[str, Any]]:
    return inspect(document(document_name))


def export_objects(doc: Any) -> list[Any]:
    """The boards for STEP (every copy of every bound part; drilled where it has holes)."""
    from .bound_joints import shown
    return [shown(root, role, obj) for root in roots(doc) for role, obj in sorted(boards(root).items())]


__all__ = ["create_bound", "update_bound", "delete_bound", "rebuild_bound", "inspect", "inspect_bound", "release",
           "sync", "roots", "boards", "export_objects", "project_of", "check"]
