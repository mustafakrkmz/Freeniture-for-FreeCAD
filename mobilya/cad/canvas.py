"""The furniture canvas in the FreeCAD model (Freeniture Tuvali, phase 1).

A canvas is an ``App::Part`` (``FurnitureKind="canvas"``) with a proxy-less parameter object: its size (``Width``,
``Height``, ``Depth``), a length per divider that stands at a distance (``D1`` …) and the design itself as text
(``CanvasDesign``, see ``domain.canvas.design``). Its spaces are drawn as see-through boxes (``FurnitureKind=
"canvas_space"``, never cut, listed or exported) whose sizes and places are expressions over those properties. The
boards are bound parts (``cad.bound``) bound to the canvas's semantic faces, marked ``CanvasOwner``/``CanvasKey``: a
divider typed in the property editor takes its panel and the shelves beside it along in FreeCAD's own recompute.

Every change through Freeniture is one transaction ("Create canvas", "Change canvas", "Delete canvas"): the design is
checked first (``services.canvas.check``), then the properties, the space boxes and the canvas's own bound parts are
written; the bound parts are solved and built by the transaction's ``bound.sync``. Undo takes the whole change back.
The file opens without Freeniture (no proxy).
"""
import json
import logging
from typing import Any

from mobilya.domain.bound.geometry import Lin
from mobilya.domain.bound.spec import BoundPart
from mobilya.domain.canvas.design import Design, layout, native_values
from mobilya.i18n import tr
from mobilya.services import canvas as service
from .document_ops import document, transaction

LOG = logging.getLogger("mobilya")
KIND = "canvas"
PARAMETER_KIND = "canvas_parameters"
SPACE_KIND = "canvas_space"
TRANSACTIONS = ("Create canvas", "Change canvas", "Delete canvas")
COLOR = (0.30, 0.65, 0.45)
TRANSPARENCY = 85
GROUP = "Canvas"
DIVIDERS = "Canvas dividers"


def roots(doc: Any) -> list[Any]:
    return [obj for obj in doc.Objects if obj.isDerivedFrom("App::Part") and getattr(obj, "FurnitureKind", "") == KIND]


def _root(doc: Any, name: str) -> Any:
    obj = doc.getObject(name or "")
    if obj is None or getattr(obj, "FurnitureKind", "") != KIND:
        raise RuntimeError(tr("Canvas not found: {name}", name=name))
    return obj


def _placement(obj: Any, placement: dict[str, Any] | None) -> None:
    import FreeCAD
    if placement is None:
        return
    obj.Placement = FreeCAD.Placement(FreeCAD.Vector(float(placement.get("x", 0)), float(placement.get("y", 0)),
                                                     float(placement.get("z", 0))),
                                      FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), float(placement.get("rotation", 0))))


def _placement_of(obj: Any) -> dict[str, float]:
    import math
    base, rotation = obj.Placement.Base, obj.Placement.Rotation
    angle = math.degrees(rotation.Angle) * (-1.0 if rotation.Axis.z < 0 else 1.0)
    return {"x": base.x, "y": base.y, "z": base.z, "rotation": round(angle % 360, 9)}


def _tag(obj: Any, kind: str, owner: str = "") -> None:
    obj.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
    obj.FurnitureKind = kind
    if owner:
        obj.addProperty("App::PropertyString", "FurnitureOwner", "Furniture")
        obj.FurnitureOwner = owner


# ---------------------------------------------------------------------------------------------- the properties
def _write_parameters(params: Any, design: Design) -> None:
    """Size, one length per distance divider (those of merged dividers taken away) and the design text."""
    values = native_values(design)
    for prop, value in values.items():
        if prop not in params.PropertiesList:
            group, doc = (GROUP, tr("Freeniture: the canvas's size")) if prop in ("Width", "Height", "Depth") else \
                (DIVIDERS, tr("Freeniture: the divider's distance from the left/bottom (or right/top) of its space"))
            params.addProperty("App::PropertyLength", prop, group, doc)
        if abs(getattr(params, prop).Value - value) > 1e-9:
            setattr(params, prop, value)
    for prop in list(params.PropertiesList):
        if params.getGroupOfProperty(prop) == DIVIDERS and prop not in values:
            params.removeProperty(prop)
    if "CanvasDesign" not in params.PropertiesList:
        params.addProperty("App::PropertyString", "CanvasDesign", GROUP, tr("Freeniture: the canvas's spaces, dividers "
                                                                              "and functions (do not edit)"))
        params.setEditorMode("CanvasDesign", 1)
    params.CanvasDesign = design.text()


def _values(params: Any) -> dict[str, float]:
    """The native values (what the property editor holds)."""
    found = {}
    for prop in params.PropertiesList:
        if prop in ("Width", "Height", "Depth") or params.getGroupOfProperty(prop) == DIVIDERS:
            found[prop] = float(getattr(params, prop).Value)
    return found


def design_of(root: Any) -> Design:
    """The design with the native values (a size or a distance typed in the property editor)."""
    params = root.Parameters
    design = Design.from_json(params.CanvasDesign)
    values = _values(params)
    from dataclasses import replace
    dividers = tuple(replace(d, value=values.get(d.property, d.value)) if d.property else d for d in design.dividers)
    return replace(design, width=values.get("Width", design.width), height=values.get("Height", design.height),
                   depth=values.get("Depth", design.depth), dividers=dividers)


# ---------------------------------------------------------------------------------------------- the space boxes
def _bind(obj: Any, prop: str, value: Lin) -> None:
    expression = value.expression()
    obj.setExpression(prop, expression)
    if expression is None:
        if prop.startswith("Placement"):
            import FreeCAD
            base = obj.Placement.Base
            axis = prop.rsplit(".", 1)[-1]
            setattr(base, axis, value.value)
            obj.Placement = FreeCAD.Placement(base, obj.Placement.Rotation)
        else:
            setattr(obj, prop, value.value)


def _paint(obj: Any) -> None:
    view = getattr(obj, "ViewObject", None)
    if view is None:
        return
    try:
        view.DisplayMode = "Flat Lines"
        view.ShapeColor = COLOR
        view.Transparency = TRANSPARENCY
        view.LineColor = COLOR
        view.DrawStyle = "Dashed"
    except (AttributeError, ValueError):
        pass


def _spaces(doc: Any, root: Any, design: Design) -> None:
    """One see-through box per space that is not split, its corners bound to the canvas's properties."""
    for child in [c for c in root.Group if getattr(c, "FurnitureKind", "") == SPACE_KIND]:
        root.removeObject(child)
        doc.removeObject(child.Name)
    solved = layout(design, root.Parameters.Name, native_values(design))
    for space in design.occupied():             # the empty places of the bounding box get no box
        region = solved.regions[space.id]
        box = doc.addObject("Part::Box", "CanvasSpace")
        _tag(box, SPACE_KIND, root.Name)
        box.addProperty("App::PropertyString", "CanvasSpace", "Furniture")
        box.CanvasSpace = space.id
        box.Label = tr("{canvas} · space {space}", canvas=root.Label, space=space.id)
        root.addObject(box)
        for axis, (low, high), size in zip("xyz", region.clear, ("Length", "Width", "Height")):
            _bind(box, f"Placement.Base.{axis}", low)
            _bind(box, size, high - low)
        _paint(box)


# ---------------------------------------------------------------------------------------------- the parts
def _own(doc: Any, root: Any) -> dict[str, Any]:
    from . import bound
    return {getattr(r, "CanvasKey", ""): r for r in bound.roots(doc) if getattr(r, "CanvasOwner", "") == root.Name}


def _parts(doc: Any, root: Any, design: Design, like: dict[str, Any] | None = None) -> None:
    """Exactly one bound part per key the design asks for (``services.canvas.plan``); ``like``: the parts of the
    canvas this one copies, by key."""
    from . import bound
    own = _own(doc, root)
    for old, new in service.rekeyed(design, root.Name, root.Label, set(own)).items():     # a side now an upright
        own[old].CanvasKey = new
        own[new] = own.pop(old)
    existing = {key: bound.spec_of(r) for key, r in own.items()}
    for action, key, part in service.plan(design, root.Name, root.Label, existing, like):
        if action == "create":
            made, _ = bound.new_part(doc, part, part.label)
            for prop, value in (("CanvasOwner", root.Name), ("CanvasKey", key)):
                made.addProperty("App::PropertyString", prop, "Canvas")
                setattr(made, prop, value)
                made.setEditorMode(prop, 1)
        elif action == "change":
            bound.change_part(own[key], part)
        else:
            bound.remove_part(doc, own[key])


def _check(doc: Any, root: Any | None, design: Design, name: str, label: str, placement: dict[str, Any],
           parameters: str) -> None:
    from . import bound
    service.check(bound.project_of(doc), name, label, placement, parameters, design)


# ---------------------------------------------------------------------------------------------- commands
def _attach(doc: Any, root: Any, attach: dict[str, str], width: float) -> None:
    """Phase 4: the canvas placed at the right or left end of another, turned a quarter (an L); its placement is an
    expression of the host's placement and size (one way: typed in the property editor, the host's width moves it)."""
    import FreeCAD
    host = _root(doc, attach.get("to", ""))
    side = attach.get("side", "right")
    model = {"placement": _placement_of(host), "values": _values(host.Parameters)}
    terms = service.attached_terms(model, side)
    root.addProperty("App::PropertyString", "CanvasAttach", "Canvas",
                     tr("Freeniture: the canvas this one is attached to, and the end"))
    root.CanvasAttach = f"{host.Name}:{side}"
    root.setEditorMode("CanvasAttach", 1)
    place = service.attached_placement(model, side, width)
    root.Placement = FreeCAD.Placement(FreeCAD.Vector(place["x"], place["y"], place["z"]),
                                       FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), place["rotation"]))
    for axis in ("x", "y", "z"):
        w, d, own = terms[axis]
        bits = [f"{host.Name}.Placement.Base.{axis}"]
        for coefficient, path in ((w, f"{host.Parameters.Name}.Width"), (d, f"{host.Parameters.Name}.Depth"),
                                  (own, f"{root.Parameters.Name}.Width")):
            if abs(coefficient) > 1e-12:
                bits.append(f"{'-' if coefficient < 0 else '+'} {abs(coefficient):g} * {path}")
        root.setExpression(f"Placement.Base.{axis}", " ".join(bits))


def _detach(doc: Any, host: Any) -> None:
    """Canvases attached to a canvas that goes keep their last place (never bound to another one)."""
    for other in roots(doc):
        if getattr(other, "CanvasAttach", "").split(":")[0] == host.Name:
            for axis in ("x", "y", "z"):
                other.setExpression(f"Placement.Base.{axis}", None)
            other.CanvasAttach = ""


def create_canvas(document_name: str, design: Any, label: str | None = None,
                  placement: dict[str, Any] | None = None, attach: dict[str, str] | None = None,
                  like: str = "") -> dict[str, str]:
    """A new canvas (one step "Create canvas"): its parameter object, its space boxes and the parts it asks for;
    ``attach`` ({"to", "side"}): at the end of another canvas, turned a quarter (its placement follows that one);
    ``like``: a canvas it copies — its boards take that one's boards' settings (material, bands, joints)."""
    doc = document(document_name)
    from . import bound
    sources = {key: bound.spec_of(r) for key, r in _own(doc, _root(doc, like)).items()} if like else None
    design = design if isinstance(design, Design) else Design.from_json(design)
    if attach:
        host = _root(doc, attach.get("to", ""))
        placement = service.attached_placement({"placement": _placement_of(host), "values": _values(host.Parameters)},
                                               attach.get("side", "right"), design.width)
    placement = placement or {"x": 0, "y": 0, "z": 0, "rotation": 0}
    number = max([int(getattr(r, "CanvasNumber", 0) or 0) for r in roots(doc)], default=0) + 1
    label = (label or "").strip()[:80] or tr("Canvas {number}", number=number)
    _check(doc, None, design, "Canvas_new", label, placement, "CanvasParameters")
    with transaction(doc, "Create canvas"):
        root = doc.addObject("App::Part", "Canvas")
        _tag(root, KIND)
        root.addProperty("App::PropertyInteger", "CanvasNumber", "Furniture")
        root.CanvasNumber = number
        root.setEditorMode("CanvasNumber", 1)
        root.Label = label
        params = doc.addObject("App::FeaturePython", "CanvasParameters")
        _tag(params, PARAMETER_KIND, root.Name)
        params.Label = tr("{canvas} · Parameters", canvas=label)
        root.addProperty("App::PropertyLink", "Parameters", "Furniture")
        root.Parameters = params
        _placement(root, placement)
        _write_parameters(params, design)
        if attach:
            _attach(doc, root, attach, design.width)
            doc.recompute()
        _spaces(doc, root, design)
        _parts(doc, root, design, sources)
    return {"document": doc.Name, "name": root.Name}


def change_canvas(document_name: str, name: str, design: Any, shift: float | None = None) -> dict[str, Any]:
    """The canvas with a new design (split, merged, a divider moved or made a panel, a function): one step "Change
    canvas"; refused with the reason, before any change, when a part cannot be made."""
    doc = document(document_name)
    root = _root(doc, name)
    design = design if isinstance(design, Design) else Design.from_json(design)
    old = design_of(root)
    if design == old:
        return {"document": doc.Name, "name": name, "changed": False}
    placement = service.placed(_placement_of(root), old, design, shift)     # the body keeps its place
    moved = placement != service.placed(_placement_of(root), old, old)
    if moved and getattr(root, "CanvasAttach", ""):
        raise ValueError(tr("An attached canvas keeps its place: grow it to the right or up."))
    _check(doc, root, design, root.Name, root.Label, placement, root.Parameters.Name)
    with transaction(doc, "Change canvas"):
        if moved:
            _placement(root, placement)
        _write_parameters(root.Parameters, design)
        _spaces(doc, root, design)
        _parts(doc, root, design)
    return {"document": doc.Name, "name": name, "changed": True}


def board_boxes(document_name: str, names: list[str]) -> list[dict[str, Any]]:
    """The solids of the named objects (a group or a part: of its members) as boards for "Edit in canvas": each solid's
    box in the document's axes, and whether it is a box (a shaped or turned solid is not a straight board)."""
    doc = document(document_name)
    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    def visit(obj: Any) -> None:
        if obj is None or obj.Name in seen:
            return
        seen.add(obj.Name)
        if obj.isDerivedFrom("App::Part") or obj.isDerivedFrom("App::DocumentObjectGroup"):
            for child in getattr(obj, "Group", []) or []:
                visit(child)
            return
        if getattr(obj, "FurnitureKind", "") in (SPACE_KIND, PARAMETER_KIND) + REFERENCE_KINDS \
                or "::" in getattr(obj, "FurnitureRole", "") or _in_room(doc, obj) or not hasattr(obj, "Shape"):
            return          # a reference (a box of faces, the room), a hole tool, a drilled copy: no board of its own
        try:
            shape = obj.Shape.copy()
            parent = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
            shape.Placement = parent.multiply(shape.Placement)      # in the document's axes, through its containers
        except Exception:  # noqa: BLE001 - an object without a usable shape is no board
            return
        solids = [] if shape.isNull() else shape.Solids
        shaped = _shaped(doc, obj)        # a bound board cut to a shape: its box is not the board
        for index, solid in enumerate(solids):
            box = solid.BoundBox
            volume = box.XLength * box.YLength * box.ZLength
            found.append({"name": obj.Label + (f" ({index + 1})" if len(solids) > 1 else ""),
                          "box": [box.XMin, box.XMax, box.YMin, box.YMax, box.ZMin, box.ZMax],
                          "exact": not shaped and volume > 0 and abs(solid.Volume - volume) <= 0.005 * volume,
                          "hint": ""})

    for name in names:
        visit(doc.getObject(name))
    return found


REFERENCE_KINDS = ("face_box", "room", "room_parameters")
REPLACED = "MobilyaReplacedBy"


def _in_room(doc: Any, obj: Any) -> bool:
    owner = doc.getObject(getattr(obj, "FurnitureOwner", "") or "")
    return owner is not None and getattr(owner, "FurnitureKind", "") == "room"


def _shaped(doc: Any, obj: Any) -> bool:
    owner = doc.getObject(getattr(obj, "FurnitureOwner", "") or "")
    role = getattr(obj, "FurnitureRole", "")
    return owner is not None and bool(role) and any(
        getattr(child, "FurnitureRole", "") == f"{role}::shape" for child in getattr(owner, "Group", []) or [])


def set_visible(document_name: str, names: list[str], visible: bool, replaced_by: str = "") -> None:
    """Show or hide objects (the source of a canvas copy; a view setting, nothing of the model changes).
    ``replaced_by``: the canvas copy that takes the hidden source's place — while it stays hidden the source is left
    out of the lists and the outputs (``replaced``), so the same furniture is never made twice; shown again, it
    counts again."""
    doc = document(document_name)
    for name in names:
        obj = doc.getObject(name)
        if obj is None:
            continue
        obj.Visibility = bool(visible)
        if replaced_by and not visible:
            if REPLACED not in obj.PropertiesList:
                obj.addProperty("App::PropertyString", REPLACED, "Freeniture")
                obj.setEditorMode(REPLACED, 1)
            setattr(obj, REPLACED, replaced_by)
        elif visible and REPLACED in obj.PropertiesList:
            setattr(obj, REPLACED, "")


def replaced(doc: Any) -> dict[str, str]:
    """``{object name: canvas name}`` of the sources a canvas copy took the place of, while they stay hidden."""
    found = {}
    for obj in doc.Objects:
        by = getattr(obj, REPLACED, "") if REPLACED in obj.PropertiesList else ""
        if by and not obj.Visibility and doc.getObject(by) is not None:
            found[obj.Name] = by
    return found


def delete_canvas(document_name: str, name: str) -> str:
    """The canvas with its space boxes and its own bound parts (one step); bound parts of the user's on its faces keep
    their place as orphans (never bound to another face)."""
    from . import bound
    doc = document(document_name)
    root = _root(doc, name)
    with transaction(doc, "Delete canvas"):
        _detach(doc, root)
        for part in _own(doc, root).values():
            bound.remove_part(doc, part)
        params = root.Parameters
        children = [c.Name for c in root.Group]
        origin = root.Origin.Name if getattr(root, "Origin", None) else None
        root.Group = []
        for child in children:
            doc.removeObject(child)
        doc.removeObject(root.Name)
        for leftover in (origin, params.Name if params is not None else None):
            if leftover and doc.getObject(leftover):
                doc.removeObject(leftover)
    return name


def inspect(doc: Any) -> list[dict[str, Any]]:
    """Every canvas as the scene, the panel and the commands read it; one whose design cannot be read is reported with
    the reason (its faces are not used, its parts become orphans)."""
    result = []
    for root in roots(doc):
        params = getattr(root, "Parameters", None)
        try:
            design = design_of(root)
            item = service.model(root.Name, root.Label, _placement_of(root), params.Name, design, _values(params))
        except (AttributeError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            LOG.exception("The canvas %s could not be read", root.Name)
            item = {"name": root.Name, "label": root.Label, "placement": _placement_of(root),
                    "parameters": getattr(params, "Name", ""), "design": getattr(params, "CanvasDesign", ""),
                    "values": {}, "problem": str(exc)}
        item["number"] = int(getattr(root, "CanvasNumber", 0) or 0)
        if getattr(root, "CanvasAttach", ""):
            item["attached_to"] = root.CanvasAttach
        result.append(item)
    return result


__all__ = ["KIND", "TRANSACTIONS", "change_canvas", "create_canvas", "delete_canvas", "design_of", "inspect", "roots"]
