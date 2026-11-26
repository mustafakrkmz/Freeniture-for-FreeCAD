"""A box of faces in the FreeCAD model (stage BP5).

A box of faces is the space a free design stands in when it has no cabinet: six planes looking into a box (width
along its x, depth along its y, height along its z; the front is its −y face). Bound parts are bound to its faces like
to a cabinet's boards, natively too: the box is a ``Part::Box`` (``FurnitureKind="face_box"``, shown as a thin
wireframe, never cut, listed or exported), so its ``Length``/``Width``/``Height`` and ``Placement`` drive the bound
parts' expressions — the box made larger in the property editor takes its boards along at the recompute. Every change
through Freeniture is one transaction ("Create box of faces", "Change box of faces", "Delete box of faces"), and the
bound parts follow in the same step (``document_ops.transaction``). The file opens without Freeniture (no proxy).

Reference volume (dummy block): a box of faces is the reference volume a design is derived from. Its ``BoxMode`` says
how the boards stand to it: ``outer`` (the volume the furniture fills: its faces look into it, boards stand inside;
every box of an older file) or ``inner`` (a space to keep free: its faces look out, boards stand round it). It is shown
see-through in its own colour; hidden, it stays a reference (and is chosen in the tree).
"""
from typing import Any

from mobilya.domain.bound.templates import BOX_RANGE
from mobilya.i18n import tr
from .document_ops import document, transaction

KIND = "face_box"
TRANSACTIONS = ("Create box of faces", "Change box of faces", "Delete box of faces", "Use as reference volume")
COLOR = (0.35, 0.55, 0.85)
NUMBER = "BoxNumber"
MODE = "BoxMode"
MODES = ("outer", "inner")
TRANSPARENCY = 80               # % : the faces see-through, the boards in it seen through them


def roots(doc: Any) -> list[Any]:
    return [obj for obj in doc.Objects if obj.isDerivedFrom("Part::Box") and getattr(obj, "FurnitureKind", "") == KIND]


def _root(doc: Any, name: str) -> Any:
    obj = doc.getObject(name or "")
    if obj is None or getattr(obj, "FurnitureKind", "") != KIND:
        raise RuntimeError(tr("Box of faces not found: {name}", name=name))
    return obj


def check_size(size: Any) -> tuple[float, float, float]:
    """(width, height, depth) within the range of a box of faces."""
    import math
    try:
        values = tuple(float(v) for v in size)
    except (TypeError, ValueError) as exc:
        raise ValueError(tr("A box of faces is {low}–{high} mm in each direction.", low=f"{BOX_RANGE[0]:g}",
                            high=f"{BOX_RANGE[1]:g}")) from exc
    if len(values) != 3 or any(not math.isfinite(v) or not BOX_RANGE[0] <= v <= BOX_RANGE[1] for v in values):
        raise ValueError(tr("A box of faces is {low}–{high} mm in each direction.", low=f"{BOX_RANGE[0]:g}",
                            high=f"{BOX_RANGE[1]:g}"))
    return values


def _placement(obj: Any, placement: dict[str, Any] | None) -> None:
    import FreeCAD
    if placement is None:
        return
    current = _placement_of(obj)
    values = {key: float(placement.get(key, current[key])) for key in ("x", "y", "z", "rotation")}
    obj.Placement = FreeCAD.Placement(FreeCAD.Vector(values["x"], values["y"], values["z"]),
                                      FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), values["rotation"]))


def tilted(obj: Any) -> bool:
    """Turned about another axis than the vertical: the bound parts' frames turn about Z only (not supported yet)."""
    rotation = obj.Placement.Rotation
    return abs(rotation.Angle) > 1e-9 and abs(abs(rotation.Axis.z) - 1.0) > 1e-6


def _placement_of(obj: Any) -> dict[str, float]:
    import math
    base = obj.Placement.Base
    rotation = obj.Placement.Rotation
    angle = math.degrees(rotation.Angle) * (-1.0 if rotation.Axis.z < 0 else 1.0)
    return {"x": base.x, "y": base.y, "z": base.z, "rotation": round(angle % 360, 9)}


def _size(obj: Any, size: tuple[float, float, float]) -> None:
    width, height, depth = size
    obj.Length, obj.Width, obj.Height = width, depth, height


def check_mode(mode: Any) -> str:
    if mode not in MODES:
        raise ValueError(tr("A reference volume is the outer boundary of the furniture or an inner space kept free."))
    return mode


def mode_of(obj: Any) -> str:
    """``outer`` for a box without the property (every box of an older file looks into itself)."""
    mode = getattr(obj, MODE, "") or "outer"
    return mode if mode in MODES else "outer"


def _set_mode(obj: Any, mode: str) -> None:
    if MODE not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", MODE, "Furniture", "Freeniture: outer (the furniture fills it, its boards "
                                                                  "stand inside) or inner (a space kept free, the boards "
                                                                  "stand round it)")
    setattr(obj, MODE, mode)


def _paint(obj: Any) -> None:
    """See-through faces with dashed edges in the reference colour (never mistaken for a board)."""
    view = getattr(obj, "ViewObject", None)
    if view is None:
        return
    try:
        view.DisplayMode = "Flat Lines"
        view.ShapeColor = COLOR
        view.Transparency = TRANSPARENCY
        view.LineColor = COLOR
        view.LineWidth = 1.5
        view.DrawStyle = "Dashed"
    except (AttributeError, ValueError):       # an older or headless view provider: the defaults do
        pass


def next_number(doc: Any) -> int:
    return max([int(getattr(obj, NUMBER, 0) or 0) for obj in roots(doc)], default=0) + 1


def _create(doc: Any, size: tuple[float, float, float], placement: dict[str, Any] | None, label: str | None,
            mode: str = "outer") -> Any:
    """A new box of faces inside the caller's transaction."""
    obj = doc.addObject("Part::Box", "FaceBox")
    obj.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
    obj.FurnitureKind = KIND
    obj.addProperty("App::PropertyInteger", NUMBER, "Furniture", "Freeniture: the box's number (box<n> in the project "
                                                                "data)")
    number = next_number(doc)
    setattr(obj, NUMBER, number)
    obj.setEditorMode(NUMBER, 1)
    _size(obj, check_size(size))
    _placement(obj, placement or {"x": 0, "y": 0, "z": 0, "rotation": 0})
    obj.Label = (label or "").strip()[:80] or tr("Box of faces {number}", number=number)
    _set_mode(obj, check_mode(mode))
    _paint(obj)
    return obj


def create_face_box(document_name: str, size: Any, placement: dict[str, Any] | None = None,
                    label: str | None = None, mode: str = "outer") -> dict[str, str]:
    doc = document(document_name)
    size = check_size(size)
    check_mode(mode)
    with transaction(doc, "Create box of faces"):
        obj = _create(doc, size, placement, label, mode)
    return {"document": doc.Name, "name": obj.Name}


def update_face_box(document_name: str, name: str, size: Any = None, placement: dict[str, Any] | None = None,
                    label: str | None = None, mode: str | None = None, visible: bool | None = None) -> dict[str, Any]:
    """A new size, place, name or mode (only what is given); the bound parts in it follow in the same step. Showing or
    hiding it is a view setting (no Undo step, the model stays the same)."""
    doc = document(document_name)
    obj = _root(doc, name)
    size = check_size(size) if size is not None else None
    mode = check_mode(mode) if mode is not None else None
    if visible is not None and obj.ViewObject is not None:
        obj.ViewObject.Visibility = bool(visible)
    current = inspect_one(obj)
    if (size is None or list(size) == current["size"]) and (label is None or label.strip() == obj.Label) and (
            mode is None or mode == current["mode"]) and (
            placement is None or all(abs(float(placement.get(k, current["placement"][k])) - current["placement"][k])
                                     < 1e-9 for k in ("x", "y", "z", "rotation"))):
        return {"document": doc.Name, "name": name, "changed": False}
    with transaction(doc, "Change box of faces"):
        if size is not None:
            _size(obj, size)
        _placement(obj, placement)
        if label is not None and label.strip():
            obj.Label = label.strip()[:80]
        if mode is not None:
            _set_mode(obj, mode)
    return {"document": doc.Name, "name": name, "changed": True}


def adopt(document_name: str, name: str, mode: str = "outer", label: str | None = None) -> dict[str, str]:
    """An object of the document made a reference volume (one step): a parametric box (``Part::Box``) standing upright.
    Any other shape is refused with the reason (this version derives the faces of a box only); the object keeps its
    size, place and name."""
    doc = document(document_name)
    obj = doc.getObject(name or "")
    if obj is None:
        raise ValueError(tr("Object not found: {name}", name=name))
    if getattr(obj, "FurnitureKind", "") == KIND:
        raise ValueError(tr("{object} is a reference volume already.", object=obj.Label))
    if getattr(obj, "FurnitureKind", "") or getattr(obj, "FurnitureOwner", ""):
        raise ValueError(tr("{object} is a part of Freeniture; choose a box of your own.", object=obj.Label))
    if not obj.isDerivedFrom("Part::Box"):
        raise ValueError(tr("{object} ({type}) cannot be a reference volume yet: this version takes a parametric box "
                            "(Part ▸ Cube). Other shapes (wedge, slope, drawn solids) are planned.", object=obj.Label,
                            type=obj.TypeId))
    if tilted(obj):
        raise ValueError(tr("{object} is turned about a tilted axis; a reference volume turns about the vertical only.",
                            object=obj.Label))
    check_size((obj.Length.Value, obj.Height.Value, obj.Width.Value))
    check_mode(mode)
    with transaction(doc, "Use as reference volume"):
        obj.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
        obj.FurnitureKind = KIND
        if NUMBER not in obj.PropertiesList:
            obj.addProperty("App::PropertyInteger", NUMBER, "Furniture", "Freeniture: the box's number (box<n> in the "
                                                                        "project data)")
        setattr(obj, NUMBER, next_number(doc))
        obj.setEditorMode(NUMBER, 1)
        _set_mode(obj, mode)
        if label is not None and label.strip():
            obj.Label = label.strip()[:80]
        _paint(obj)
    return {"document": doc.Name, "name": obj.Name}


def delete_face_box(document_name: str, name: str) -> str:
    """Delete a box of faces (one step); the bound parts in it keep their size as orphans."""
    doc = document(document_name)
    obj = _root(doc, name)
    with transaction(doc, "Delete box of faces"):
        doc.removeObject(obj.Name)
    return name


def inspect_one(obj: Any) -> dict[str, Any]:
    view = getattr(obj, "ViewObject", None)
    result = {"name": obj.Name, "label": obj.Label, "number": int(getattr(obj, NUMBER, 0) or 0),
              "size": [obj.Length.Value, obj.Height.Value, obj.Width.Value], "placement": _placement_of(obj),
              "mode": mode_of(obj), "visible": bool(view.Visibility) if view is not None else True}
    if tilted(obj):         # turned in FreeCAD about a tilted axis: its faces are not used (never a wrong face)
        result["problem"] = tr("{object} is turned about a tilted axis; a reference volume turns about the vertical "
                               "only.", object=obj.Label)
    return result


def inspect(doc: Any) -> list[dict[str, Any]]:
    """Every box of faces as the scene, the panel and the commands read it."""
    return [inspect_one(obj) for obj in roots(doc)]


__all__ = ["KIND", "MODES", "TRANSACTIONS", "adopt", "check_mode", "mode_of", "tilted", "create_face_box", "delete_face_box", "inspect", "roots", "update_face_box"]
