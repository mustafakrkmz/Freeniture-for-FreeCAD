"""Solid-wood pieces in the FreeCAD document, one transaction per change.

A piece is an ``App::Part`` (``FurnitureKind="solid_furniture"``) with a native parameter object
outside its group (``App::FeaturePython`` without a Python proxy, like the cabinets) and one
``Part::Feature`` per part. Each part keeps its object for its role across changes: only its
shape is replaced, and roles that no longer exist are deleted. The shapes are the finished parts
(turned, tapered, mortised, tenoned) built from the domain, so the file opens without Freeniture.
A signature of the specification reveals parts made stale by editing the parameters in FreeCAD.
"""
from dataclasses import asdict
import hashlib
import json
import logging
import math
from typing import Any

from mobilya.domain.solid.model import PARAMETERS, SolidFurniture, from_native, plain_parameters
from mobilya.domain.solid.species import species_color
from mobilya.i18n import tr
from mobilya.cad import numbering
from mobilya.cad.document_ops import document, transaction
from .shapes import part_shape
from ..document_ops import is_valid

LOG = logging.getLogger("mobilya")
KIND = "solid_furniture"
PARAMETER_KIND = "solid_parameters"
TRANSACTIONS = ("Create solid-wood piece", "Change solid-wood piece", "Delete solid-wood piece",
                "Update solid-wood piece")
PROPERTY_TYPES = {"length": "App::PropertyLength", "int": "App::PropertyInteger", "str": "App::PropertyString",
                  "angle": "App::PropertyAngle", "overrides": "App::PropertyStringList"}
GROUP_SHADES = {"leg": 0.88, "apron": 0.94, "stretcher": 0.94, "rail": 0.94, "back": 0.94}
MAX_LABEL = 80
VOLUME_TOLERANCE = 0.005   # the solid may differ this much from the domain's volume


def signature(spec: SolidFurniture) -> str:
    # D+ fields at their defaults are left out, so older pieces keep their signature.
    text = json.dumps(plain_parameters(asdict(spec)), sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def roots(doc: Any) -> list[Any]:
    return [obj for obj in doc.Objects if obj.isDerivedFrom("App::Part") and getattr(obj, "FurnitureKind", "") == KIND]


def _root(doc: Any, name: str) -> Any:
    root = doc.getObject(name)
    if root is None or not root.isDerivedFrom("App::Part") or getattr(root, "FurnitureKind", "") != KIND:
        raise RuntimeError(tr("Solid-wood piece not found; the document may have been closed."))
    return root


def parts_of(root: Any) -> dict[str, Any]:
    return {child.FurnitureRole: child for child in root.Group if getattr(child, "FurnitureOwner", "") == root.Name}


def export_objects(doc: Any) -> list[Any]:
    """Every part of every piece (STEP export)."""
    return [obj for root in roots(doc) for obj in parts_of(root).values()]


def _native(params: Any) -> dict[str, Any]:
    values = {}
    for prop, kind in PARAMETERS.values():
        if prop in params.PropertiesList:
            value = getattr(params, prop)
            values[prop] = value.Value if kind in ("length", "angle") else list(value) if kind == "overrides" \
                else value
    return values


def spec_of(root: Any) -> SolidFurniture:
    return from_native(_native(root.Parameters))


def _ensure_properties(params: Any) -> None:
    for prop, kind in PARAMETERS.values():
        if prop not in params.PropertiesList:
            if kind == "overrides":
                params.addProperty(PROPERTY_TYPES[kind], prop, "Solid wood", tr(
                    "Part exceptions: one line per setting, role/key=value (made through Freeniture)."))
            else:
                params.addProperty(PROPERTY_TYPES[kind], prop, "Solid wood")


def _set_parameters(params: Any, spec: SolidFurniture) -> None:
    for prop, value in spec.native_values().items():
        setattr(params, prop, value)


def _apply_placement(root: Any, placement: dict[str, Any] | None) -> None:
    if placement is None:
        return
    import FreeCAD
    values = [placement.get(key, 0) for key in ("x", "y", "z", "rotation")]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
        raise ValueError(tr("The position must be finite mm/degree values."))
    if any(abs(v) > 100000 for v in values[:3]):
        raise ValueError(tr("The position must be within ±100 m."))
    x, y, z, rotation = values
    root.Placement = FreeCAD.Placement(FreeCAD.Vector(x, y, z), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), rotation))


def _placement(root: Any) -> dict[str, float]:
    base = root.Placement.Base
    axis, angle = root.Placement.Rotation.Axis, math.degrees(root.Placement.Rotation.Angle)
    if axis.z < 0:
        angle = -angle
    return {"x": base.x, "y": base.y, "z": base.z, "rotation": round(angle % 360, 9)}


def _apply_label(root: Any, label: str | None) -> None:
    if label is None:
        return
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > MAX_LABEL:
        raise ValueError(tr("A name must have 1–{maximum} characters.", maximum=MAX_LABEL))
    root.Label = label.strip()


def _tag(obj: Any, root: Any, part: Any, species: str) -> None:
    for prop in ("FurnitureRole", "FurnitureOwner", "FurnitureGroup", "WoodSpecies", "BlankSize"):
        if prop not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", prop, "Furniture")
    obj.FurnitureRole, obj.FurnitureOwner, obj.FurnitureGroup = part.role, root.Name, part.group
    obj.WoodSpecies = species
    obj.BlankSize = " × ".join(f"{v:g}" for v in part.blank)
    obj.Label = part.name


def _synchronize(doc: Any, root: Any, spec: SolidFurniture) -> None:
    for child in root.Group:
        if getattr(child, "FurnitureOwner", "") != root.Name:
            raise RuntimeError(tr("The piece contains an object that does not belong to the application; stopped."))
    existing = parts_of(root)
    parts = spec.parts()
    wanted = {part.role for part in parts}
    for role, child in existing.items():
        if role not in wanted:
            doc.removeObject(child.Name)
    for part in parts:
        child = existing.get(part.role)
        if child is None:
            child = doc.addObject("Part::Feature", part.role)
            root.addObject(child)
        child.Shape = part_shape(part)
        species = part.species or spec.species          # D+: a part may have a species of its own
        _tag(child, root, part, species)
        if child.ViewObject is not None:
            shade = GROUP_SHADES.get(part.group, 1.0)
            child.ViewObject.ShapeColor = tuple(c * shade for c in species_color(species))
    root.SolidSignature = signature(spec)


def _verify(root: Any, spec: SolidFurniture, fresh: bool = True) -> None:
    children = parts_of(root)
    parts = spec.parts()
    if fresh and set(children) != {part.role for part in parts}:
        raise RuntimeError(tr("The parts of the piece do not match its parameters."))
    for part in parts if fresh else []:
        shape = children[part.role].Shape
        expected = part.volume()
        if shape.isNull() or not is_valid(shape) or len(shape.Solids) != 1 \
                or abs(shape.Volume - expected) > VOLUME_TOLERANCE * expected:
            LOG.error("Solid part %s: null=%s valid=%s solids=%s volume=%s expected=%s", part.role, shape.isNull(),
                      not shape.isNull() and is_valid(shape), len(shape.Solids),
                      None if shape.isNull() else shape.Volume, expected)
            raise RuntimeError(tr("Geometry error: {part}", part=part.name))


def create_piece(document_name: str, spec: dict[str, Any], label: str | None = None,
                 placement: dict[str, Any] | None = None) -> dict[str, str]:
    furniture = SolidFurniture(**spec)
    doc = document(document_name)
    numbering.freeze(doc)   # E+: older files keep their numbers before a new one is given
    with transaction(doc, "Create solid-wood piece"):
        root = doc.addObject("App::Part", "SolidPiece")
        root.Label = tr("Solid-wood piece")
        params = doc.addObject("App::FeaturePython", "SolidParameters")
        params.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
        params.FurnitureKind = PARAMETER_KIND
        root.addProperty("App::PropertyLink", "Parameters", "Solid wood")
        root.Parameters = params
        root.addProperty("App::PropertyString", "FurnitureKind", "Solid wood")
        root.FurnitureKind = KIND
        numbering.give(doc, root)
        root.addProperty("App::PropertyString", "SolidSignature", "Solid wood (computed)")
        root.setEditorMode("SolidSignature", 1)
        _ensure_properties(params)
        _apply_label(root, label)
        params.Label = tr("{piece} · Parameters", piece=root.Label)
        _apply_placement(root, placement)
        _set_parameters(params, furniture)
        _synchronize(doc, root, furniture)
        _verify(root, furniture)
    _fit(doc)
    return {"document": doc.Name, "name": root.Name}


def update_piece(document_name: str, name: str, spec: dict[str, Any], label: str | None = None,
                 placement: dict[str, Any] | None = None) -> dict[str, str]:
    furniture = SolidFurniture(**spec)
    doc = document(document_name)
    root = _root(doc, name)
    numbering.freeze(doc)
    with transaction(doc, "Change solid-wood piece"):
        _ensure_properties(root.Parameters)
        if "SolidSignature" not in root.PropertiesList:
            root.addProperty("App::PropertyString", "SolidSignature", "Solid wood (computed)")
        _apply_label(root, label)
        if label is not None:
            root.Parameters.Label = tr("{piece} · Parameters", piece=root.Label)
        _apply_placement(root, placement)
        _set_parameters(root.Parameters, furniture)
        _synchronize(doc, root, furniture)
        _verify(root, furniture)
    return {"document": doc.Name, "name": root.Name}


def change_parts(document_name: str, name: str, changes: list, title: str = "Change part") -> dict[str, Any]:
    """Stage D+: set or reset exceptions of one piece's parts — ``[(role, key, value), ...]``, value None = back to
    the rule — checked together by ``services.solid_overrides.change`` and built as one transaction (one Undo step).
    A refused change raises ValueError with the reason and leaves no Undo step."""
    from mobilya.services.overrides import PART_TRANSACTIONS
    from mobilya.services.solid_overrides import change
    if title not in PART_TRANSACTIONS:
        raise ValueError(tr("Unknown panel operation."))
    doc = document(document_name)
    root = _root(doc, name)
    spec = spec_of(root)
    wanted = change(spec, [tuple(item) for item in changes])
    if wanted == spec:
        return {"document": doc.Name, "name": root.Name, "changed": False}
    numbering.freeze(doc)
    with transaction(doc, title):
        _ensure_properties(root.Parameters)
        _set_parameters(root.Parameters, wanted)
        _synchronize(doc, root, wanted)
        _verify(root, wanted)
    return {"document": doc.Name, "name": root.Name, "changed": True}


def _renamed(root: Any, spec: SolidFurniture) -> dict[str, str]:
    """Old role → new role of the parts of an older file (D+: the lowest of several chair back rails)."""
    children = parts_of(root)
    wanted = {p.role for p in spec.parts()}
    if set(children) == wanted or not spec.is_chair or spec.back_style != "rails" or spec.back_count < 2:
        return {}
    old = f"back_rail_{spec.back_count}"
    if old in children and "back_rail_bottom" in wanted and "back_rail_bottom" not in children:
        return {old: "back_rail_bottom"}
    return {}


def _outdated(root: Any, spec: SolidFurniture, renamed: dict[str, str]) -> bool:
    """Whether a piece whose parameters are its own (not edited natively) was built by an earlier version of the
    rules: a part the rules now make another shape (quality round: a chair seat round the back legs) or no longer
    make, or one they add."""
    if getattr(root, "SolidSignature", "") != signature(spec):
        return False
    children = {renamed.get(role, role): child for role, child in parts_of(root).items()}
    parts = spec.parts()
    if set(children) != {part.role for part in parts}:
        return True
    for part in parts:
        shape = children[part.role].Shape
        expected = part.volume()
        if shape.isNull() or abs(shape.Volume - expected) > VOLUME_TOLERANCE * expected:
            return True
    return False


def upgrade_pieces(doc: Any) -> bool:
    """Brings the pieces of an older file up to date once, as one Undo step each: parts whose role a later version
    renamed keep their object (D+: the lowest of several chair back rails is ``back_rail_bottom``), and a piece the
    rules now build differently is rebuilt by them (quality round), its parts keeping their objects."""
    changed = False
    for root in roots(doc):
        try:
            spec = spec_of(root)
            renamed = _renamed(root, spec)
            outdated = _outdated(root, spec, renamed)
        except (RuntimeError, ValueError):
            continue
        if not renamed and not outdated:
            continue
        try:
            with transaction(doc, "Update solid-wood piece"):
                children = parts_of(root)
                for old, new in renamed.items():
                    children[old].FurnitureRole = new
                if getattr(root, "SolidSignature", "") == signature(spec):
                    _synchronize(doc, root, spec)
                    _verify(root, spec)
        except (RuntimeError, ValueError):
            LOG.exception("Solid-wood piece %s could not be brought up to date", root.Name)
            continue
        changed = True
    return changed


def delete_piece(document_name: str, name: str) -> str:
    doc = document(document_name)
    root = _root(doc, name)
    params = root.Parameters
    numbering.freeze(doc)   # E+: the deleted piece's number is never given again
    with transaction(doc, "Delete solid-wood piece"):
        for child in list(root.Group):
            if getattr(child, "FurnitureOwner", "") != root.Name:
                raise RuntimeError(tr("The piece contains an object that does not belong to the application; "
                                      "nothing was deleted."))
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
    return name


def _fit(doc: Any) -> None:
    import FreeCAD
    FreeCAD.setActiveDocument(doc.Name)
    if not FreeCAD.GuiUp:       # FreeCADCmd (batch jobs): there is no view to turn
        return
    import FreeCADGui
    gui_doc = FreeCADGui.getDocument(doc.Name)
    view = gui_doc.activeView() if gui_doc else None
    if view is not None and hasattr(view, "viewIsometric"):
        view.viewIsometric()
        view.fitAll()


def inspect_piece(document_name: str, name: str, number: int | None = None) -> dict[str, Any]:
    doc = document(document_name)
    root = _root(doc, name)
    spec = spec_of(root)
    children = parts_of(root)
    stale = getattr(root, "SolidSignature", "") != signature(spec) or set(children) != {p.role for p in spec.parts()}
    parts, boxes = [], []
    for role, child in children.items():
        shape = child.Shape
        box = shape.BoundBox
        parts.append({"name": child.Name, "label": child.Label, "role": role,
                      "group": getattr(child, "FurnitureGroup", ""), "species": getattr(child, "WoodSpecies", ""),
                      "valid": bool(not shape.isNull() and is_valid(shape)), "solid_count": len(shape.Solids),
                      "volume_mm3": shape.Volume if not shape.isNull() else 0.0,
                      "bounds_mm": [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]})
        if not shape.isNull():
            boxes.append(box)
    # The envelope of the parts in the piece's own frame (the shapes are not moved by the App::Part).
    bbox = [0.0, 0.0, 0.0]
    if boxes:
        low = [min(getattr(b, f"{axis}Min") for b in boxes) for axis in "XYZ"]
        high = [max(getattr(b, f"{axis}Max") for b in boxes) for axis in "XYZ"]
        bbox = [h - lo for lo, h in zip(low, high)]
    return {"document": doc.Name, "name": root.Name, "label": root.Label, "kind": KIND,
            "parameters": asdict(spec), "placement": _placement(root), "parts": parts, "part_count": len(parts),
            "bbox_mm": bbox, "stale": stale,
            # E+: the unit number of the IDs (ProductionNumber; an older file's until it is frozen)
            "number": number if number is not None else numbering.numbers(doc, "S").get(root.Name, 0)}


def inspect_pieces(document_name: str) -> list[dict[str, Any]]:
    """Every solid-wood piece; one that cannot be read is reported with its error."""
    doc = document(document_name)
    result = []
    numbers = numbering.numbers(doc, "S")
    for root in roots(doc):
        try:
            result.append(inspect_piece(doc.Name, root.Name, numbers.get(root.Name, 0)))
        except (RuntimeError, ValueError) as exc:
            LOG.exception("Solid-wood piece %s could not be inspected", root.Name)
            result.append({"document": doc.Name, "name": root.Name, "label": root.Label, "kind": KIND,
                           "error": str(exc), "parts": [], "part_count": 0, "stale": True})
    return result
