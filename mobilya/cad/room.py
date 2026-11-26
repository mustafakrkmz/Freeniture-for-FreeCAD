"""The kitchen room in the FreeCAD model: walls as native solids with real openings.

A room is an ``App::Part`` (``FurnitureKind="room"``) with a native parameter object outside its
group (``App::FeaturePython`` without a Python proxy, like the cabinets) that keeps the room as
JSON (``RoomSpec``). Every wall is a ``Part::Feature`` whose shape is the wall prism with its
windows, doors and niches cut out; columns and box-outs are solids of their own and service
markers (socket, water, waste, gas) small squares on the wall face. Every object keeps its stable
role (``wall_<n>``, ``opening_<id>``) across changes; only its shape is replaced. The walls are
light grey and see-through, so the cabinets stay visible. Nothing depends on Freeniture or on the
BIM/Arch workbench: the file opens anywhere as plain solids. A signature of the room reveals
shapes made stale by editing ``RoomSpec`` in FreeCAD.

Stage BP4: a sloped ceiling (an attic) cuts every wall above its plane, and is shown as a thin
see-through plate (role ``slope_<wall>``, group "ceiling") from the knee wall up to the flat ceiling.
"""
import hashlib
import json
import logging
from typing import Any

from mobilya.domain.room import CUT_KINDS, MARKER_DEPTH, MARKER_KINDS, SOLID_KINDS, Opening, Room
from mobilya.i18n import tr
from .document_ops import document, transaction
from .document_ops import is_valid

LOG = logging.getLogger("mobilya")
KIND = "room"
PARAMETER_KIND = "room_parameters"
SIGNATURE = "RoomSignature"
SPEC = "RoomSpec"
VERSION = 1
TRANSACTIONS = ("Create room", "Change room", "Delete room")
WALL_COLOR = (0.86, 0.86, 0.85)
WALL_TRANSPARENCY = 60
SOLID_COLOR = (0.74, 0.74, 0.73)
MARKER_COLORS = {"socket": (0.95, 0.80, 0.10), "water": (0.15, 0.45, 0.85), "waste": (0.45, 0.30, 0.15),
                 "gas": (0.95, 0.45, 0.10)}
OVERCUT = 1.0                  # cut boxes reach past the wall faces: no coplanar boolean faces
VOLUME_TOLERANCE = 0.002
SLOPE_PLATE = 20.0             # BP4: the sloped ceiling's plate (see-through), above its plane
SLOPE_COLOR = (0.80, 0.84, 0.90)
FAR = 100000.0                 # BP4: the half-space above a slope as a box this large


def container(doc: Any) -> Any | None:
    return next((obj for obj in doc.Objects if obj.isDerivedFrom("App::Part")
                 and getattr(obj, "FurnitureKind", "") == KIND), None)


def objects(root: Any) -> dict[str, Any]:
    return {child.FurnitureRole: child for child in root.Group
            if getattr(child, "FurnitureOwner", "") == root.Name and getattr(child, "FurnitureRole", "")}


def read(root: Any) -> Room:
    return Room.from_json(json.loads(root.Parameters.RoomSpec or "{}"))


def signature(room: Room) -> str:
    text = json.dumps(room.to_json(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


# --- shapes -------------------------------------------------------------------------------
def _vector(x: float, y: float, z: float = 0.0) -> Any:
    import FreeCAD
    return FreeCAD.Vector(x, y, z)


def _prism(points: list[tuple[float, float]], low: float, high: float) -> Any:
    import Part
    wire = Part.makePolygon([_vector(x, y, low) for x, y in points] + [_vector(*points[0], low)])
    return Part.Face(wire).extrude(_vector(0.0, 0.0, high - low))


def _wall_box(room: Room, opening: Opening, near: float, far: float, low: float, high: float) -> Any:
    """A box in the wall's frame: along the opening, from `near` to `far` across the wall (out > 0 = into it)."""
    import FreeCAD
    import Part
    frame = room.frame(opening.wall)
    start, end = opening.span()
    box = Part.makeBox(end - start, far - near, high - low)
    x, y = frame.point(start, near)
    box.Placement = FreeCAD.Placement(_vector(x, y, low), FreeCAD.Rotation(_vector(0, 0, 1), frame.angle))
    return box


def _slope_placement(room: Room, slope: Any, x: float, y: float, z: float) -> Any:
    """A placement in the slope's frame (x along its wall, y down the slope, z out of the room) at (x, y, z)."""
    import FreeCAD
    from mobilya.domain.bound.scene import slope_frame
    frame = slope_frame(room, slope)
    rotation = FreeCAD.Rotation(_vector(0, 0, 1), frame.angle).multiply(FreeCAD.Rotation(_vector(1, 0, 0),
                                                                                        frame.tilt))
    return FreeCAD.Placement(_vector(*frame.world((x, y, z))), rotation)


def above_slope(room: Room, slope: Any) -> Any:
    """BP4: everything above a sloped ceiling's plane (what it cuts off the walls)."""
    import Part
    box = Part.makeBox(2 * FAR, 2 * FAR, FAR)
    box.Placement = _slope_placement(room, slope, -FAR, -FAR, 0.0)
    return box


def slope_shape(room: Room, slope: Any) -> Any:
    """BP4: the see-through plate of a sloped ceiling, over the room from the knee wall up to the flat ceiling."""
    import Part
    from mobilya.domain.bound.scene import slope_boxes
    box = next(b for b in slope_boxes(room) if b.role == slope.role)
    low, high = [v.value for v in box.low], [v.value for v in box.high]
    plate = Part.makeBox(high[0] - low[0], high[1] - low[1], SLOPE_PLATE)
    plate.Placement = _slope_placement(room, slope, low[0], low[1], 0.0)
    return plate


def wall_shape(room: Room, number: int) -> Any:
    frame = room.frame(number)
    shape = _prism(room.outline(number), 0.0, frame.height)
    for slope in room.slopes:            # BP4: an attic's slopes cut the walls
        shape = shape.cut(above_slope(room, slope))
    cuts = []
    for opening in room.on_wall(number, CUT_KINDS):
        low, high = opening.z_range(frame.height)
        # An opening on the floor or up to the ceiling is cut a little past the wall's faces.
        low = low - OVERCUT if low <= 1e-6 else low
        high = high + OVERCUT if high >= frame.height - 1e-6 else high
        far = opening.depth if opening.kind == "niche" else frame.thickness + OVERCUT
        cuts.append(_wall_box(room, opening, -OVERCUT, far, low, high))
    if cuts:
        shape = shape.cut(cuts[0].multiFuse(cuts[1:]) if len(cuts) > 1 else cuts[0])
    return shape.removeSplitter() if cuts else shape


def opening_shape(room: Room, opening: Opening) -> Any:
    """The solid of a column or box-out, or the marker square of a service point."""
    frame = room.frame(opening.wall)
    low, high = opening.z_range(frame.height)
    if opening.kind in MARKER_KINDS:
        return _wall_box(room, opening, -MARKER_DEPTH, 0.0, low, high)
    shape = _wall_box(room, opening, -opening.depth, 0.0, low, high)
    for slope in room.slopes:            # BP4: a column up to a sloped ceiling stops under it
        shape = shape.cut(above_slope(room, slope))
    return shape


def prism_volume(room: Room, number: int) -> float:
    points = room.outline(number)
    area = abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))) / 2
    if room.slopes:                      # BP4: the wall under its slopes
        return sloped_volume(room, number)
    return area * room.frame(number).height


def sloped_volume(room: Room, number: int) -> float:
    """BP4: the wall's prism under every sloped ceiling (a convex solid: the domain's own half-spaces)."""
    from mobilya.domain.bound.geometry import Lin
    from mobilya.domain.bound.outline import EmptyBoard, Half, build, square
    points = room.outline(number)
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))
    if area < 0:
        points = points[::-1]
    halves = [square(2, 1, Lin.constant(0.0), "floor"), square(2, -1, Lin.constant(room.frame(number).height), "top")]
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        normal = (-(y1 - y0), x1 - x0, 0.0)            # inwards of an anticlockwise outline
        length = (normal[0] ** 2 + normal[1] ** 2) ** 0.5
        normal = (normal[0] / length, normal[1] / length, 0.0)
        halves.append(Half(normal, Lin.constant(normal[0] * x0 + normal[1] * y0), "side"))
    for slope in room.slopes:
        normal, offset = room.slope_plane(slope)
        halves.append(Half(tuple(-v for v in normal), Lin.constant(-offset), slope.role))
    try:
        return build(halves).volume
    except (EmptyBoard, ValueError):
        return 0.0


def expected_volume(room: Room, number: int) -> float:
    """The wall's volume from the domain: plan area × height less its openings (an opening close to an inside
    corner, where the wall is thinner, takes out a little less)."""
    frame = room.frame(number)
    volume = prism_volume(room, number)
    for opening in room.on_wall(number, CUT_KINDS):
        low, high = opening.z_range(frame.height)
        depth = opening.depth if opening.kind == "niche" else frame.thickness
        volume -= opening.width * depth * (high - low)
    return volume


# --- model --------------------------------------------------------------------------------
def _new_child(doc: Any, root: Any, role: str, group: str, label: str) -> Any:
    obj = doc.addObject("Part::Feature", "Wall" if group == "wall" else "RoomPart")
    for prop in ("FurnitureRole", "FurnitureOwner", "FurnitureGroup"):
        obj.addProperty("App::PropertyString", prop, "Furniture")
    obj.FurnitureRole, obj.FurnitureOwner, obj.FurnitureGroup = role, root.Name, group
    obj.Label = label
    root.addObject(obj)
    return obj


def _wanted(room: Room) -> dict[str, tuple[str, str, Any]]:
    """role -> (group, label, shape builder) of every object the room needs."""
    wanted = {}
    for number in range(1, len(room.walls) + 1):
        wanted[f"wall_{number}"] = ("wall", tr("Wall {number}", number=number), lambda n=number: wall_shape(room, n))
    for opening in room.openings:
        if opening.kind in SOLID_KINDS or opening.kind in MARKER_KINDS:
            group = "marker" if opening.kind in MARKER_KINDS else "obstacle"
            wanted[opening.role] = (group, opening.name, lambda o=opening: opening_shape(room, o))
    for slope in room.slopes:            # BP4: the sloped ceilings
        wanted[slope.role] = ("ceiling", slope.name, lambda s=slope: slope_shape(room, s))
    return wanted


def _paint(obj: Any, group: str, opening: Opening | None) -> None:
    view = getattr(obj, "ViewObject", None)
    if view is None:
        return
    if group == "wall":
        view.ShapeColor, view.Transparency = WALL_COLOR, WALL_TRANSPARENCY
    elif group == "ceiling":
        view.ShapeColor, view.Transparency = SLOPE_COLOR, 75
    elif group == "marker" and opening is not None:
        view.ShapeColor, view.Transparency = MARKER_COLORS[opening.kind], 0
    else:
        view.ShapeColor, view.Transparency = SOLID_COLOR, 30


def _synchronize(doc: Any, root: Any, room: Room) -> None:
    for child in root.Group:
        if getattr(child, "FurnitureOwner", "") != root.Name:
            raise RuntimeError(tr("The room group contains a part that does not belong to the application; "
                                  "stopped."))
    existing = objects(root)
    wanted = _wanted(room)
    for role, child in existing.items():
        if role not in wanted:
            doc.removeObject(child.Name)
    openings = {o.role: o for o in room.openings}
    for role, (group, label, build) in wanted.items():
        child = existing.get(role)
        if child is None or getattr(child, "FurnitureGroup", "") != group:
            if child is not None:
                doc.removeObject(child.Name)
            child = _new_child(doc, root, role, group, label)
        child.Label = label
        child.Shape = build()
        _paint(child, group, openings.get(role))
    root.Parameters.RoomSpec = json.dumps(room.to_json(), ensure_ascii=False, sort_keys=True)
    root.Parameters.RoomVersion = VERSION
    setattr(root, SIGNATURE, signature(room))
    doc.recompute()


def _verify(root: Any, room: Room) -> None:
    found = objects(root)
    if set(found) != set(_wanted(room)):
        raise RuntimeError(tr("The room does not match its parameters; change it from the Freeniture panel."))
    for number in range(1, len(room.walls) + 1):
        wall = found[f"wall_{number}"]
        shape = wall.Shape
        expected = expected_volume(room, number)
        largest = prism_volume(room, number)
        if shape.isNull() or not is_valid(shape) or not shape.Solids or \
                not expected * (1 - VOLUME_TOLERANCE) <= shape.Volume <= largest * (1 + VOLUME_TOLERANCE):
            LOG.error("Wall %s: volume %s expected %s", number, 0 if shape.isNull() else shape.Volume, expected)
            raise RuntimeError(tr("The wall geometry could not be created: {part}", part=wall.Label))
    for role, obj in found.items():
        if not role.startswith("wall_") and (obj.Shape.isNull() or not is_valid(obj.Shape)):
            raise RuntimeError(tr("The wall geometry could not be created: {part}", part=obj.Label))


def _create(doc: Any, room: Room) -> Any:
    """The room inside the caller's transaction."""
    if container(doc) is not None:
        raise RuntimeError(tr("This project already has a room; change it instead."))
    root = doc.addObject("App::Part", "Room")
    root.Label = tr("Room")
    params = doc.addObject("App::FeaturePython", "RoomParameters")
    params.addProperty("App::PropertyString", "FurnitureKind", "Furniture")
    params.FurnitureKind = PARAMETER_KIND
    params.addProperty("App::PropertyString", SPEC, "Room", "The room as JSON: walls, layout, openings")
    params.addProperty("App::PropertyInteger", "RoomVersion", "Room")
    params.Label = tr("{room} · Parameters", room=root.Label)
    root.addProperty("App::PropertyLink", "Parameters", "Room")
    root.Parameters = params
    root.addProperty("App::PropertyString", "FurnitureKind", "Room")
    root.FurnitureKind = KIND
    root.addProperty("App::PropertyString", SIGNATURE, "Room (hesaplanan)")
    root.setEditorMode(SIGNATURE, 1)
    _synchronize(doc, root, room)
    _verify(root, room)
    return root


def _update(doc: Any, room: Room) -> Any:
    root = container(doc)
    if root is None:
        raise RuntimeError(tr("This project has no room yet."))
    _synchronize(doc, root, room)
    _verify(root, room)
    return root


def _delete(doc: Any) -> None:
    root = container(doc)
    if root is None:
        raise RuntimeError(tr("This project has no room yet."))
    for child in list(root.Group):
        if getattr(child, "FurnitureOwner", "") != root.Name:
            raise RuntimeError(tr("The room group contains a part that does not belong to the application; nothing "
                                  "was deleted."))
    params = root.Parameters
    children = [child.Name for child in root.Group]
    origin = root.Origin.Name if getattr(root, "Origin", None) else None
    root.Group = []
    for name in children:
        doc.removeObject(name)
    doc.removeObject(root.Name)
    if origin and doc.getObject(origin):
        doc.removeObject(origin)
    if params is not None and doc.getObject(params.Name):
        doc.removeObject(params.Name)


def create_room(document_name: str, spec: dict[str, Any]) -> dict[str, str]:
    room = Room.from_json(spec)
    doc = document(document_name)
    with transaction(doc, "Create room"):
        root = _create(doc, room)
    return {"document": doc.Name, "name": root.Name}


def update_room(document_name: str, spec: dict[str, Any]) -> dict[str, str]:
    room = Room.from_json(spec)
    doc = document(document_name)
    with transaction(doc, "Change room"):
        root = _update(doc, room)
    return {"document": doc.Name, "name": root.Name}


def delete_room(document_name: str) -> str:
    doc = document(document_name)
    with transaction(doc, "Delete room"):
        _delete(doc)
    return doc.Name


def inspect_room(document_name: str) -> dict[str, Any] | None:
    """The room as stored, whether its shapes still match it, and what the walls are in the model."""
    doc = document(document_name)
    root = container(doc)
    if root is None:
        return None
    try:
        room = read(root)
    except (ValueError, json.JSONDecodeError) as exc:
        LOG.exception("The room could not be read")
        return {"name": root.Name, "label": root.Label, "spec": None, "stale": True, "error": str(exc), "parts": []}
    parts = []
    for role, obj in sorted(objects(root).items()):
        shape = obj.Shape
        parts.append({"role": role, "name": obj.Name, "label": obj.Label, "group": obj.FurnitureGroup,
                      "valid": bool(not shape.isNull() and is_valid(shape)),
                      "volume": 0.0 if shape.isNull() else round(shape.Volume, 3)})
    stale = getattr(root, SIGNATURE, "") != signature(room) or set(objects(root)) != set(_wanted(room))
    return {"name": root.Name, "label": root.Label, "spec": room.to_json(), "stale": stale, "parts": parts}


def wall_objects(doc: Any) -> list[Any]:
    root = container(doc)
    return [] if root is None else list(objects(root).values())


def volume_of(room: Room) -> float:
    return sum(expected_volume(room, n) for n in range(1, len(room.walls) + 1))


__all__ = ["create_room", "update_room", "delete_room", "inspect_room", "container", "read", "signature",
           "wall_shape", "expected_volume"]
