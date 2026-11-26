"""The scene of a render, read from the document: every part that is shown, as a mesh where it stands in the room,
with its kind, its material and its own axes, and the 3D view's camera (``mobilya.domain.render`` and
``services.render`` make the picture of them). Nothing in the document changes."""
import re
from typing import Any

from .cabinets import FRONT_GROUPS, cabinet_roots
from .document_ops import document
from . import bound, fittings, holes, room, worktops

FITTING_KINDS = {"bar": "handle", "knob": "handle", "profile": "handle", "latch": "latch", "leg": "leg",
                 "leveller": "leg", "glass": "glass", "appliance": "appliance"}
FRONT_KEY = re.compile(r":(door|drawer)\d+$")      # a canvas front (not a drawer box's board)
TOLERANCE = 0.2                                    # mm: how closely a curved surface is cut into triangles


def _shown(obj: Any) -> bool:
    """Shown in the 3D view (what the user sees is what is rendered): the object and every container round it."""
    current = obj
    while current is not None:
        view = getattr(current, "ViewObject", None)
        if view is not None and not view.Visibility:
            return False
        if view is None and hasattr(current, "Visibility") and not current.Visibility:
            return False
        parents = [p for p in getattr(current, "InList", []) if p.isDerivedFrom("App::Part")]
        current = parents[0] if parents else None
    return True


def _part(obj: Any, kind: str, material: str, owner: str = "", key: str = "") -> dict[str, Any] | None:
    """A part as a mesh in the room's axes (mm), with its own axes and sizes (a board's thickness, length, width)."""
    import FreeCAD
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull() or not shape.Solids:
        return None
    placement = obj.getGlobalPlacement()
    world = shape.copy()
    world.Placement = placement
    points, facets = world.tessellate(TOLERANCE)
    if not facets:
        return None
    local = shape.copy()
    local.Placement = FreeCAD.Placement()
    box = local.BoundBox
    rotation = placement.Rotation
    axes = [rotation.multVec(FreeCAD.Vector(*unit)) for unit in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    return {"name": obj.Name, "label": obj.Label, "kind": kind, "material": material, "owner": owner, "key": key,
            "thickness_axis": getattr(obj, "ThicknessAxis", ""),
            "size": [box.XLength, box.YLength, box.ZLength],
            "axes": [[round(v.x, 6), round(v.y, 6), round(v.z, 6)] for v in axes],
            "vertices": [round(c, 3) for p in points for c in (p.x, p.y, p.z)],
            "triangles": [i for facet in facets for i in facet]}


def _finish(obj: Any) -> str:
    """A leg's colour as the render's look (November 2026), else nothing (the kind's look)."""
    from mobilya.domain.legs import FINISHES
    finish = FINISHES.get(getattr(obj, "FittingFinish", ""))
    return finish.look if finish else ""


def render_parts(document_name: str) -> dict[str, Any]:
    """{"parts": every shown part (cabinets with their handles, legs, glass and appliances; worktops; bound parts and
    canvas boards; solid-wood pieces; the room's walls), "view": the 3D view's camera or None}."""
    from .solid import pieces
    doc = document(document_name)
    found: list[dict[str, Any] | None] = []
    for root in cabinet_roots(doc):
        cuts = holes.drilled(root)
        for role, panel in holes.panels(root).items():
            obj = cuts.get(role, panel)         # what is shown: the drilled cut where there is one
            if _shown(obj):
                # The board's own material and group: a drilled cut (holes in the 3D model) carries neither, and
                # was rendered in the plain white look (November 2026).
                kind = "front" if getattr(panel, "FurnitureGroup", "") in FRONT_GROUPS else "board"
                item = _part(obj, kind, getattr(panel, "PanelMaterial", "") or getattr(obj, "PanelMaterial", ""),
                             root.Name, role.split("::")[0])
                if item is not None:            # the board's name and axis: its grain and bands are kept by them
                    item["panel"] = panel.Name
                    item["thickness_axis"] = item["thickness_axis"] or getattr(panel, "ThicknessAxis", "")
                found.append(item)
        for key, obj in fittings.objects(root).items():
            if _shown(obj):
                found.append(_part(obj, FITTING_KINDS.get(getattr(obj, "FittingKind", ""), "handle"),
                                   _finish(obj), root.Name, key))
    for obj in worktops.shown(doc):
        if _shown(obj):
            found.append(_part(obj, "worktop", getattr(obj, "PanelMaterial", ""), "worktops",
                               getattr(obj, "FurnitureRole", "")))
    for obj in bound.export_objects(doc):
        if _shown(obj):
            owner = next((p for p in obj.InList if getattr(p, "FurnitureKind", "") == bound.KIND), None)
            key = getattr(owner, "CanvasKey", "") if owner is not None else ""
            found.append(_part(obj, "front" if FRONT_KEY.search(key) else "board", getattr(obj, "PanelMaterial", ""),
                               owner.Name if owner is not None else "", key))
    for obj in pieces.export_objects(doc):
        if _shown(obj):
            found.append(_part(obj, "solid", getattr(obj, "WoodSpecies", ""), "solid",
                               getattr(obj, "FurnitureRole", "")))
    walls = room.container(doc)
    if walls is not None:
        for obj in room.objects(walls).values():
            if getattr(obj, "FurnitureGroup", "") in ("wall", "obstacle") and _shown(obj):
                found.append(_part(obj, "wall", "", walls.Name, getattr(obj, "FurnitureRole", "")))
    return {"parts": [p for p in found if p is not None], "view": view_camera(doc)}


def view_camera(doc: Any) -> dict[str, Any] | None:
    """The 3D view's camera: where it stands, where it looks, which way is up, perspective or parallel (and the
    perspective's vertical angle, degrees). None without a 3D view."""
    import FreeCAD
    if not FreeCAD.GuiUp:
        return None
    try:
        import FreeCADGui
        gui = FreeCADGui.getDocument(doc.Name)
        views = gui.mdiViewsOfType("Gui::View3DInventor") if gui is not None else []
        view = views[0] if views else None
        if view is None:
            return None
        rotation = view.getCameraOrientation()
        direction = rotation.multVec(FreeCAD.Vector(0, 0, -1))
        up = rotation.multVec(FreeCAD.Vector(0, 1, 0))
        text = view.getCamera()                 # the camera as Inventor text (no pivy needed)
        number = r"([-+0-9.eE]+)"
        position = re.search(rf"position\s+{number}\s+{number}\s+{number}", text)
        perspective = view.getCameraType() == "Perspective"
        found = {"position": [float(v) for v in position.groups()] if position else [0.0, 0.0, 0.0],
                 "direction": [direction.x, direction.y, direction.z], "up": [up.x, up.y, up.z],
                 "perspective": perspective and position is not None}
        angle = re.search(rf"heightAngle\s+{number}", text)
        if found["perspective"] and angle:
            import math
            found["angle"] = math.degrees(float(angle.group(1)))
        return found
    except Exception:                           # a view without a camera node: the presets still work
        return None
