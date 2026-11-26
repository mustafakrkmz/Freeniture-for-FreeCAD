"""The joints of bound parts in the FreeCAD model (stage BP3): holes in both boards, in the same Undo step.

``bound.sync`` (inside every Freeniture transaction of a document with bound parts) solves the bound parts, then calls
``apply``: the joints are planned (``domain.bound.joints``) and

- every cabinet keeps what the joints make in its boards as ``JointHoles`` on its ``App::Part`` (JSON, read-only); its
  drilled cuts are rebuilt only when that changes (``holes.apply_holes`` reads it, like the cabinet's own holes);
- every copy of a bound part with holes or grooves gets a drilled ``Part::Cut`` of its box, like a cabinet panel. The
  holes of each joint are one static tool (``Part::Feature``) whose ``Placement`` is bound by expression to the corner
  of the box at that face (``BoundBoard.Placement.Base.x + BoundBoard.Length`` for the right-hand end), so a board made
  longer in FreeCAD itself (a wider cabinet) takes its end holes along; several tools are fused (``Part::MultiFuse``).
  The box keeps its identity and expressions (cut list, BP1); the cut is shown and exported. A copy's holes are rebuilt
  only when they change (``HoleSignature`` on the cut);
- the bound part's parameter object keeps ``JointSignature``: a fresh plan that differs (an edit in FreeCAD itself the
  holes did not follow) makes the part ``stale`` (↻ Update).

Stage BP4: a board between faces at an angle (a trapezoid under a sloped ceiling, a triangle, a bevelled or mitred end)
is its box minus the **offcuts** the saw takes off (``outline.offcuts``: one convex piece per face that cuts the box),
as one more static tool of the same cut (``bound_1_01::shape``, its ``Placement`` bound to the box's corner); the box
keeps its expressions (the rectangle of the cut list). The board's solid is kept on the box as ``BoardShape`` (JSON:
corners and faces relative to the box's corner) for the outputs; the cut is checked against its volume.

Documents without bound-part joints or shaped boards get no new property and no new object.
"""
import hashlib
import json
import logging
from typing import Any

from mobilya.domain.bound.geometry import SIZE_PROPERTIES
from mobilya.domain.bound.joints import JointPlan, plan_joints
from mobilya.domain.bound.rules import FACES
from mobilya.domain.bound.solver import Solution
from mobilya.domain.drilling import Groove, Hole, groove_data, hole_data
from mobilya.i18n import tr
from .document_ops import is_valid

LOG = logging.getLogger("mobilya")
SIGNATURE = "JointSignature"
TOOLS = "::holes"
FUSE = "::tools"
DRILLED = "::drilled"
SHAPE = "::shape"                # BP4: the offcuts of a shaped board
SHAPE_PROPERTY = "BoardShape"
GROUP = "Bound part (hesaplanan)"


def is_hole_object(obj: Any) -> bool:
    return "::" in getattr(obj, "FurnitureRole", "")


def _objects(root: Any) -> dict[str, list[Any]]:
    """The hole objects of a bound part's copies: copy role -> [tools…, fuse, cut]."""
    found: dict[str, list[Any]] = {}
    for child in root.Group:
        role = getattr(child, "FurnitureRole", "")
        if "::" in role and getattr(child, "FurnitureOwner", "") == root.Name:
            found.setdefault(role.split("::")[0], []).append(child)
    return found


def drilled(root: Any) -> dict[str, Any]:
    """Copy role -> its drilled cut."""
    return {child.FurnitureRole[:-len(DRILLED)]: child for child in root.Group
            if getattr(child, "FurnitureRole", "").endswith(DRILLED)
            and getattr(child, "FurnitureOwner", "") == root.Name}


def remove_copy(doc: Any, root: Any, role: str, boxes: dict | None = None) -> None:
    """Take away the holes of one copy (the box is shown again as it was shown drilled)."""
    objects = _objects(root).get(role, [])
    if not objects:
        return
    box = (boxes or {}).get(role)
    order = sorted(objects, key=lambda obj: (0 if obj.FurnitureRole.endswith(DRILLED) else
                                             1 if obj.FurnitureRole.endswith(FUSE) else 2))
    visible = True
    for obj in order:
        if obj.FurnitureRole.endswith(DRILLED) and obj.ViewObject is not None:
            visible = obj.ViewObject.Visibility
        doc.removeObject(obj.Name)
    if box is not None and box.ViewObject is not None:
        box.ViewObject.Visibility = visible


def remove_all(doc: Any, root: Any) -> None:
    from .bound import boards
    found = boards(root)
    for role in list(_objects(root)):
        remove_copy(doc, root, role, found)


# ---------------------------------------------------------------------------------------------- planning
def cabinets_of(doc: Any) -> dict[str, tuple]:
    from .cabinets import _spec, cabinet_roots
    found = {}
    for root in cabinet_roots(doc):
        try:
            found[root.Name] = (_spec(root), float(root.Placement.Base.z))
        except ValueError:
            continue
    return found


def plan(doc: Any, scene: Any, solutions: list[Solution]) -> JointPlan:
    return plan_joints(scene, solutions, cabinets_of(doc))


def _extra_text(extra: tuple) -> str:
    holes = [hole_data(item) for item in extra if isinstance(item, Hole)]
    grooves = [groove_data(item) for item in extra if isinstance(item, Groove)]
    if not holes and not grooves:
        return ""
    return json.dumps({"holes": holes, "grooves": grooves}, sort_keys=True)


def apply_cabinets(doc: Any, joint_plan: JointPlan | None) -> list[str]:
    """Every cabinet's ``JointHoles`` set from the plan (``None``: no joints left); the drilled cuts of the cabinets
    whose joint holes changed are rebuilt. Returns their names."""
    from . import holes
    from .cabinets import _spec, cabinet_roots
    changed = []
    for root in cabinet_roots(doc):
        text = _extra_text(joint_plan.extra(root.Name)) if joint_plan is not None else ""
        old = getattr(root, holes.JOINT_HOLES, "") if holes.JOINT_HOLES in root.PropertiesList else ""
        if text == old:
            continue
        if holes.JOINT_HOLES not in root.PropertiesList:
            root.addProperty("App::PropertyString", holes.JOINT_HOLES, "Cabinet (hesaplanan)",
                             "Freeniture: the holes and grooves the joints of bound parts make in this cabinet (JSON)")
            root.setEditorMode(holes.JOINT_HOLES, 1)
        root.JointHoles = text
        try:
            spec = _spec(root)
        except ValueError:
            continue
        holes.apply_holes(doc, root, spec)
        changed.append(root.Name)
    if changed:
        doc.recompute()
        for name in changed:
            holes.verify_holes(doc, doc.getObject(name))
    return changed


# ---------------------------------------------------------------------------------------------- bound boards
def _groups(solution: Solution, copy: Any, items: list) -> list[tuple[str, list[float], list]]:
    """(the face the holes are anchored to — "" for the box's low corner —, the anchor offset in the board, the holes
    and grooves) of one copy: one group per joint of the board itself, one for what other parts made in it."""
    groups: dict[str, list] = {}
    prefix = f"{copy.role}-"
    for item in items:
        face = ""
        joint = getattr(item, "joint", "")
        if joint.startswith(prefix):
            token = joint[len(prefix):].split("-")[0]
            face = token if token in FACES and token in solution.faces else ""
        groups.setdefault(face, []).append(item)
    result = []
    for face in sorted(groups):
        offset = [0.0, 0.0, 0.0]
        if face:
            axis, sign = solution.faces[face]
            if sign > 0:
                offset[axis] = copy.size[axis]
        result.append((face, offset, groups[face]))
    return result


def _local(item: Any, offset: list[float]) -> Any:
    from dataclasses import replace
    if isinstance(item, Hole):
        return replace(item, origin=tuple(round(item.origin[i] - offset[i], 6) for i in range(3)))
    return replace(item, low=tuple(round(item.low[i] - offset[i], 6) for i in range(3)),
                   high=tuple(round(item.high[i] - offset[i], 6) for i in range(3)))


def _signature(groups: list) -> str:
    rows = []
    for face, offset, items in groups:
        local = [_local(item, offset) for item in items]
        rows.append([face, offset, [hole_data(i) if isinstance(i, Hole) else groove_data(i) for i in local]])
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:16]


def _tag(obj: Any, root: Any, role: str, group: str) -> None:
    for prop in ("FurnitureOwner", "FurnitureRole", "FurnitureGroup"):
        if prop not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", prop, "Furniture")
    obj.FurnitureOwner, obj.FurnitureRole, obj.FurnitureGroup = root.Name, role, group


def _tool_shape(items: list) -> Any:
    from . import holes
    holes_only = [item for item in items if isinstance(item, Hole)]
    grooves = [item for item in items if isinstance(item, Groove)]
    shapes = holes._cylinders((0.0, 0.0, 0.0), holes_only) + holes._grooves((0.0, 0.0, 0.0), grooves)
    return shapes[0].multiFuse(shapes[1:]) if len(shapes) > 1 else shapes[0]


def polyhedron(shape: Any) -> Any:
    """BP4: a convex solid from its corners and faces (``outline.Shape``)."""
    import FreeCAD
    import Part
    faces = []
    for tag, loop in shape.faces:
        points = [FreeCAD.Vector(*shape.vertices[i]) for i in loop]
        faces.append(Part.Face(Part.makePolygon(points + points[:1])))
    solid = Part.Solid(Part.Shell(faces))
    return solid if solid.Volume > 0 else solid.reversed()


def _offcut_shape(pieces: list) -> Any:
    solids = [polyhedron(piece) for piece in pieces]
    return solids[0].multiFuse(solids[1:]).removeSplitter() if len(solids) > 1 else solids[0]


def _build(doc: Any, root: Any, box: Any, role: str, groups: list, signature: str, offcuts: list | None = None
           ) -> None:
    tools = []
    name = box.Label[:-2] if box.Label.endswith(" ✎") else box.Label
    if offcuts:                          # BP4: what the saw takes off a shaped board
        tool = doc.addObject("Part::Feature", f"{box.Name}_Offcuts")
        tool.Shape = _offcut_shape(offcuts)
        tool.Label = tr("{part} offcuts", part=name)
        _tag(tool, root, f"{role}{SHAPE}", "holes")
        for axis in "xyz":
            tool.setExpression(f"Placement.Base.{axis}", f"{box.Name}.Placement.Base.{axis}")
        root.addObject(tool)
        tools.append(tool)
    for face, offset, items in groups:
        tool = doc.addObject("Part::Feature", f"{box.Name}_Holes")
        tool.Shape = _tool_shape([_local(item, offset) for item in items])
        tool.Label = tr("{part} holes", part=f"{name} {face}" if face else name)
        _tag(tool, root, f"{role}{TOOLS}_{face or 'in'}", "holes")
        for index, axis in enumerate("xyz"):
            text = f"{box.Name}.Placement.Base.{axis}"
            if offset[index]:
                text += f" + {box.Name}.{SIZE_PROPERTIES[index]}"
            tool.setExpression(f"Placement.Base.{axis}", text)
        root.addObject(tool)
        tools.append(tool)
    if len(tools) > 1:
        fuse = doc.addObject("Part::MultiFuse", f"{box.Name}_Tools")
        fuse.Shapes = tools
        fuse.Label = tr("{part} holes", part=name)
        _tag(fuse, root, f"{role}{FUSE}", "holes")
        root.addObject(fuse)
        cutter = fuse
    else:
        cutter = tools[0]
    visible = box.ViewObject.Visibility if box.ViewObject is not None else True
    cut = doc.addObject("Part::Cut", f"{box.Name}_Drilled")
    cut.Base, cut.Tool = box, cutter
    if offcuts and groups:
        cut.Label = tr("{part} (shaped, drilled)", part=name)
    elif offcuts:
        cut.Label = tr("{part} (shaped)", part=name)
    else:
        cut.Label = tr("{part} (drilled)", part=name)
    _tag(cut, root, f"{role}{DRILLED}", "bound")
    cut.addProperty("App::PropertyString", "HoleSignature", GROUP)
    cut.setEditorMode("HoleSignature", 1)
    cut.HoleSignature = signature
    root.addObject(cut)
    if box.ViewObject is not None:
        cut.ViewObject.ShapeColor = box.ViewObject.ShapeColor
        cut.ViewObject.Visibility = visible
        box.ViewObject.Visibility = False
        for obj in tools + ([cutter] if cutter not in tools else []):
            obj.ViewObject.Visibility = False


def apply_bound(doc: Any, root: Any, solution: Solution, joint_plan: JointPlan) -> list[str]:
    """The drilled cuts of one bound part's copies as the plan makes them; returns the copies (re)built."""
    from .bound import boards
    found = boards(root)
    built = []
    existing = drilled(root)
    for copy in solution.copies:
        box = found.get(copy.role)
        if box is None:
            continue
        items = joint_plan.holes(root.Name, copy.role) + joint_plan.grooves(root.Name, copy.role)
        groups = _groups(solution, copy, items)
        offcuts = _keep_shape(box, copy)                     # BP4: a shaped board
        signature = _signature(groups) if groups else ""
        if offcuts:
            text = json.dumps([piece.to_json() for piece in offcuts], sort_keys=True)
            signature = hashlib.sha256((signature + text).encode()).hexdigest()[:16]
        cut = existing.get(copy.role)
        if cut is not None and getattr(cut, "HoleSignature", "") == signature and signature:
            if cut.ViewObject is not None and box.ViewObject is not None:
                cut.ViewObject.ShapeColor = box.ViewObject.ShapeColor       # an orphan's colour follows
            continue
        remove_copy(doc, root, copy.role, found)
        if groups or offcuts:
            _build(doc, root, box, copy.role, groups, signature, offcuts)
            built.append(copy.role)
    for role in list(_objects(root)):
        if role not in {copy.role for copy in solution.copies}:
            remove_copy(doc, root, role, found)
    params = root.Parameters
    signature = joint_plan.signature(root.Name)
    if signature or SIGNATURE in params.PropertiesList:
        if SIGNATURE not in params.PropertiesList:
            params.addProperty("App::PropertyString", SIGNATURE, GROUP,
                               "Freeniture: what the joints put into the boards when they were last built")
            params.setEditorMode(SIGNATURE, 1)
        if params.JointSignature != signature:
            params.JointSignature = signature
    return built


def _keep_shape(box: Any, copy: Any) -> list:
    """BP4: the board's solid kept on its box (``BoardShape``) and the offcuts its cut takes off (none for a box)."""
    from mobilya.domain.bound.outline import offcuts
    text = ""
    pieces: list = []
    if copy.shaped:
        text = json.dumps(copy.outline.shape(copy.position).to_json(), sort_keys=True)
        pieces = offcuts(copy.outline, copy.position, copy.size)
    if text or SHAPE_PROPERTY in box.PropertiesList:
        if SHAPE_PROPERTY not in box.PropertiesList:
            box.addProperty("App::PropertyString", SHAPE_PROPERTY, GROUP,
                            "Freeniture: the board's true solid (corners and faces from the box's corner), when it is "
                            "not the box")
            box.setEditorMode(SHAPE_PROPERTY, 1)
        if box.BoardShape != text:
            box.BoardShape = text
    return pieces


def board_shape(box: Any) -> dict | None:
    """BP4: the stored solid of a shaped board (None: a box)."""
    text = getattr(box, SHAPE_PROPERTY, "") if SHAPE_PROPERTY in box.PropertiesList else ""
    try:
        return json.loads(text) if text else None
    except json.JSONDecodeError:
        return None


def verify(doc: Any, root: Any, roles: list[str]) -> None:
    """The cuts just built: one valid solid each, with material taken away (a shaped board: its true volume, less
    its holes)."""
    from mobilya.domain.bound.outline import Shape
    from .bound import boards
    found = boards(root)
    cuts = drilled(root)
    for role in roles:
        cut, box = cuts.get(role), found.get(role)
        if cut is None or box is None:
            continue
        shape = cut.Shape
        stored = Shape.from_json(board_shape(box))
        if stored is not None and not shape.isNull():
            holes = any(o.FurnitureRole.startswith(f"{role}{TOOLS}") for o in root.Group
                        if getattr(o, "FurnitureOwner", "") == root.Name)
            expected = stored.volume
            if (abs(shape.Volume - expected) > max(1.0, expected * 1e-6) and not holes) or \
                    shape.Volume > expected + max(1.0, expected * 1e-6):
                LOG.error("Bound shaped cut %s: volume %s expected %s", role, shape.Volume, expected)
                raise RuntimeError(tr("The board's outline could not be cut: {part}", part=box.Label))
        if shape.isNull() or not is_valid(shape) or len(shape.Solids) != 1 or shape.Volume >= box.Shape.Volume - 1e-6:
            LOG.error("Bound drilled cut failed %s: null=%s solids=%s volume=%s box=%s", role, shape.isNull(),
                      len(shape.Solids) if not shape.isNull() else 0, None if shape.isNull() else shape.Volume,
                      box.Shape.Volume)
            raise RuntimeError(tr("The hole geometry could not be created: {part}", part=box.Label))


def shown(root: Any, role: str, box: Any) -> Any:
    """What is shown and exported for a copy: its drilled cut, else its box."""
    return drilled(root).get(role, box)


def apply(doc: Any, joint_plan: JointPlan, written: dict[str, Solution]) -> None:
    """Cabinets and bound boards as the plan makes them (inside the change's transaction)."""
    apply_cabinets(doc, joint_plan)
    rebuilt: dict[str, list[str]] = {}
    for name, solution in written.items():
        root = doc.getObject(name)
        if root is not None:
            rebuilt[name] = apply_bound(doc, root, solution, joint_plan)
    if any(rebuilt.values()):
        doc.recompute()
        for name, roles in rebuilt.items():
            verify(doc, doc.getObject(name), roles)


__all__ = ["apply", "apply_bound", "apply_cabinets", "cabinets_of", "drilled", "is_hole_object", "plan", "remove_all",
           "remove_copy", "shown"]
