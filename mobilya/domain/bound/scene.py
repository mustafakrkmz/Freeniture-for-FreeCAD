"""The faces a bound part can be bound to (stage BP1): every part Freeniture knows, as boxes in their frames.

``scene_of(project)`` builds the scene from a project as the panel and the commands read it (``inspect_project``
with ``solids``, ``room`` and ``bound``): cabinet parts by their stable roles (exceptions of O1 already applied: a
shelf left out is not there), the room's walls, floor, ceiling and openings (stage K), the parts of the solid-wood
pieces (stage D, by their bounding boxes) and the copies of other bound parts. The CAD layer builds the same dict
from the FreeCAD objects, so the native expressions name the real objects (``Left001.Placement.Base.x``).

Faces get readable names in the interface language: "Dolap 1 ▸ Sol yan ▸ iç yüz", "Oda ▸ Duvar 2 ▸ iç yüz",
"Oda ▸ Tavan". Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass, field, replace
import math
from typing import Any, Iterable

from mobilya.i18n import tr
from .geometry import AXES, SIDES, SIZE_PROPERTIES, Box, Frame, Lin, side_axis, side_sign
from .spec import FaceRef

PLANE_REACH = 1e6       # mm: a free plane's extent
FLOOR_DEPTH = 100.0     # the floor and ceiling boxes are slabs of this thickness

# Readable sides (English source strings; translated when shown).
EDGE_WORDS = {"+x": "right edge", "-x": "left edge", "+y": "back edge", "-y": "front edge", "+z": "top edge",
              "-z": "bottom edge"}
FACE_WORDS = {"+x": "right face", "-x": "left face", "+y": "back face", "-y": "front face", "+z": "top face",
              "-z": "bottom face"}
CAVITY_WORDS = {"+x": "right side", "-x": "left side", "+y": "back", "-y": "front", "+z": "top", "-z": "bottom"}
WALL_WORDS = {"-y": "inner face", "+y": "outer face", "-x": "left end", "+x": "right end", "+z": "top"}
INNER, OUTER = "inner face", "outer face"


@dataclass(frozen=True)
class Owner:
    """An object whose parts can be referenced: a cabinet, the room, a solid-wood piece or a bound part."""
    name: str
    kind: str                      # "cabinet" | "room" | "solid" | "bound" | "box" | "canvas"
    label: str
    frame: Frame
    origin: tuple[Lin, Lin, Lin]   # the frame's origin in the world, with its native expressions
    placement: str | None = None   # the whole Placement a container standing in this frame binds to
    unit: str = ""                 # the production unit (D3, S1, B2)
    left_out: frozenset = frozenset()   # roles left out by a part exception (the reason of an orphan)


@dataclass(frozen=True)
class Resolved:
    box: Box
    side: str
    ref: FaceRef


@dataclass
class Scene:
    owners: dict[str, Owner] = field(default_factory=dict)
    boxes: dict[tuple[str, str], Box] = field(default_factory=dict)
    _extents: dict = field(default_factory=dict, repr=False)

    # ------------------------------------------------------------------ building
    def add(self, owner: Owner, boxes: Iterable[Box]) -> None:
        """Add an object with its parts (an object of that name is replaced)."""
        self.remove(owner.name)
        self._extents.clear()
        self.owners[owner.name] = owner
        for box in boxes:
            self.boxes[(owner.name, box.role)] = box

    def remove(self, name: str) -> None:
        self._extents.clear()
        self.owners.pop(name, None)
        for key in [key for key in self.boxes if key[0] == name]:
            del self.boxes[key]

    def copy(self) -> "Scene":
        return Scene(dict(self.owners), dict(self.boxes))

    # ------------------------------------------------------------------ reading
    def owner(self, name: str) -> Owner | None:
        return self.owners.get(name)

    def parts(self, name: str) -> list[Box]:
        return [box for (owner, _), box in self.boxes.items() if owner == name]

    def faces(self, owners: Iterable[str] | None = None) -> list[tuple[Box, str]]:
        wanted = set(owners) if owners is not None else None
        return [(box, side) for (owner, _), box in self.boxes.items() if wanted is None or owner in wanted
                for side in SIDES if side in box.sides]

    def resolve(self, ref: FaceRef) -> Resolved | str:
        """The face, or the reason it is not there (an orphan)."""
        if ref.is_plane:
            box, side = plane_box(ref)
            return Resolved(box, side, ref)
        if ref.turn is not None:            # November 2026: a face turned about one of its edges
            found = self.resolve(ref.base)
            if isinstance(found, str):
                return found
            box, side = turned_box(self, found.box, found.side, *ref.turn)
            return Resolved(box, side, ref)
        owner = self.owners.get(ref.object)
        if owner is None:
            return tr("{object} is no longer in the project.", object=ref.object)
        box = self.boxes.get((ref.object, ref.role))
        if box is None:
            if ref.role in owner.left_out:
                return tr("{part} of {object} is left out by a part exception.", part=ref.role, object=owner.label)
            return tr("{part} is no longer in {object}.", part=ref.role, object=owner.label)
        if ref.side not in box.sides:
            return tr("This side of {part} cannot be referenced.", part=box.label)
        return Resolved(box, ref.side, ref)

    def extent(self, name: str, axis: int) -> tuple[float, float] | None:
        """How far an object's parts reach along an axis of its frame (inner and outer faces of its boards)."""
        key = (name, axis)
        if key not in self._extents:
            parts = self.parts(name)
            self._extents[key] = (min(b.low[axis].value for b in parts), max(b.high[axis].value for b in parts))                 if parts else None
        return self._extents[key]

    def label(self, ref: FaceRef) -> str:
        found = self.resolve(ref)
        if isinstance(found, Resolved):
            return face_label(self, found.box, found.side)
        return ref.text()


def plane_box(ref: FaceRef) -> tuple[Box, str]:
    """A free plane as the face of a thin box: its frame's x axis is the normal when the plane stands upright."""
    nx, ny, nz = ref.normal
    px, py, pz = ref.point
    horizontal = math.hypot(nx, ny)
    if horizontal > 1e-9 and abs(nz) >= 1e-9:
        # Stage BP4: a sloped plane is the top face of a box in a tilted frame (its z axis is the normal).
        frame = Frame(px, py, pz, math.degrees(math.atan2(nx, -ny)), math.degrees(math.atan2(horizontal, nz)))
        constant = tuple(Lin.constant(v) for v in frame.origin)
        box = Box("", "plane", tr("Free plane"), frame, constant,
                  tuple(Lin.constant(v) for v in (-PLANE_REACH, -PLANE_REACH, -1.0)),
                  tuple(Lin.constant(v) for v in (PLANE_REACH, PLANE_REACH, 0.0)), "solid", ("+z",), "sloped")
        return box, "+z"
    if horizontal > 1e-9 and abs(nz) < 1e-9:
        frame = Frame(px, py, pz, math.degrees(math.atan2(ny, nx)))
        low = (-1.0, -PLANE_REACH, -PLANE_REACH)
        high = (0.0, PLANE_REACH, PLANE_REACH)
        side = "+x"
    else:
        # Lying.
        angle = math.degrees(math.atan2(ny, nx)) if horizontal > 1e-9 else 0.0
        frame = Frame(px, py, pz, angle)
        up = nz >= 0
        low = (-PLANE_REACH, -PLANE_REACH, -1.0 if up else 0.0)
        high = (PLANE_REACH, PLANE_REACH, 0.0 if up else 1.0)
        side = "+z" if up else "-z"
    constant = tuple(Lin.constant(v) for v in frame.origin)
    box = Box("", "plane", tr("Free plane"), frame, constant, tuple(Lin.constant(v) for v in low),
              tuple(Lin.constant(v) for v in high), "solid", (side,), "plane")
    return box, side


TURNED = "turned"       # the group of a turned face's plane box


def turn_normal(box: Box, side: str, edge: str, angle: float) -> tuple[float, float, float]:
    """The world direction a face looks to once turned ``angle`` degrees about its edge on ``edge`` (the far edge
    rising out of the face)."""
    normal = box.normal(side)
    hinge = tuple(side_sign(edge) * v for v in box.frame.axis(side_axis(edge)))
    radians = math.radians(angle)
    return tuple(math.cos(radians) * n + math.sin(radians) * h for n, h in zip(normal, hinge))


def turned_box(scene: "Scene | None", box: Box, side: str, edge: str, angle: float) -> tuple[Box, str]:
    """November 2026: a face of ``box`` turned about one of its edges as the face of a plane box (``plane_box``'s
    frames), its point on the edge with the part's native terms, so the plane follows the part. Its owner and role
    stay the part's (the dependency order, a board never bound to itself); its group is ``TURNED``."""
    k, j = side_axis(side), side_axis(edge)
    m = 3 - k - j
    local: list[Lin] = [Lin.constant(0.0)] * 3
    local[k], local[j], local[m] = box.coordinate(side), box.coordinate(edge), box.low[m]
    point: list[Lin] = []
    for i in range(3):
        value = box.origin[i]
        for axis in range(3):
            factor = box.frame.axis(axis)[i]
            if abs(factor) > 1e-15:
                value = value + local[axis].scale(factor)
        point.append(value)
    normal = turn_normal(box, side, edge, angle)
    plane, plane_side = plane_box(FaceRef(point=tuple(p.value for p in point), normal=normal))
    word = side_word(scene, box, side)
    label = tr("{face}, turned {angle}° about its {edge}", face=f"{box.label} ▸ {word}", angle=f"{angle:g}",
               edge=side_word(scene, box, edge))
    turned = Box(box.owner, box.role, label, plane.frame, tuple(point), plane.low, plane.high, "solid", (plane_side,),
                 TURNED)
    return turned, plane_side


# ---------------------------------------------------------------------------------------------- names
def side_word(scene: Scene | None, box: Box, side: str) -> str:
    """The readable name of a side of a part, in the interface language."""
    if side in box.words:
        return tr(box.words[side])
    if box.kind == "cavity":
        return tr(CAVITY_WORDS[side])
    axis = side_axis(side)
    if box.thickness_axis < 0:
        return tr(FACE_WORDS[side])
    if box.thickness_axis != axis:
        return tr(EDGE_WORDS[side])
    extent = scene.extent(box.owner, axis) if scene is not None and axis != 2 else None
    if extent is not None:
        low, high = extent
        middle, half = (low + high) / 2, (high - low) / 2
        centre = box.centre()[axis]
        if half > 1e-6 and abs(centre - middle) > 0.5 * half:
            return tr(INNER if side_sign(side) * (middle - centre) > 0 else OUTER)
    return tr(FACE_WORDS[side])


def face_label(scene: Scene, box: Box, side: str) -> str:
    owner = scene.owners.get(box.owner)
    word = side_word(scene, box, side)
    if box.owner == "":
        return f"{box.label} ({word})"
    if len(box.sides) == 1:
        return f"{owner.label if owner else box.owner} ▸ {box.label}"
    return f"{owner.label if owner else box.owner} ▸ {box.label} ▸ {word}"


# ---------------------------------------------------------------------------------------------- from a project
def _native(path: str, value: float) -> Lin:
    return Lin.native(path, value)


def _origin(name: str, frame: Frame, native: bool = True) -> tuple[Lin, Lin, Lin]:
    if not native or not name:
        return tuple(Lin.constant(v) for v in frame.origin)
    return tuple(_native(f"{name}.Placement.Base.{axis}", value) for axis, value in zip(AXES, frame.origin))


def _board_box(owner: Owner, part: dict[str, Any], label: str) -> Box | None:
    size = [float(v) for v in part.get("size_mm", ())]
    position = [float(v) for v in part.get("position_mm", ())]
    if len(size) != 3 or len(position) != 3 or min(size) <= 0:
        return None
    name = part.get("name", "")
    low = tuple(_native(f"{name}.Placement.Base.{axis}" if name else "", p) for axis, p in zip(AXES, position))
    high = tuple(lo + _native(f"{name}.{prop}" if name else "", s) for lo, prop, s in zip(low, SIZE_PROPERTIES, size))
    thickness = str(part.get("thickness_axis", "") or "").lower()
    axis = AXES.index(thickness) if thickness in AXES else min(range(3), key=lambda i: size[i])
    return Box(owner.name, part.get("role", ""), label, owner.frame, owner.origin, low, high, "solid", SIDES,
               part.get("group", ""), axis)


def _clean_label(text: str) -> str:
    return str(text or "").replace(" ✎", "").strip()


def _cabinet(scene: Scene, model: dict[str, Any], units: dict[str, str]) -> None:
    from mobilya.domain.cabinet import Cabinet
    name = model.get("name", "")
    frame = Frame.of_placement(model.get("placement"))
    left_out: set[str] = set(model.get("left_out", ()))
    if "left_out" not in model and model.get("parameters"):
        try:
            spec = Cabinet.of(model["parameters"])
            left_out = {o.role for o in spec.overrides if o.key == "deleted" and o.value is True}
        except (TypeError, ValueError):
            pass
    owner = Owner(name, "cabinet", _clean_label(model.get("label", name)), frame, _origin(name, frame),
                  f"{name}.Placement", units.get(name, ""), frozenset(left_out))
    boxes = []
    for part in model.get("parts", ()):
        box = _board_box(owner, part, _clean_label(part.get("label", part.get("role", ""))))
        if box is not None:
            boxes.append(box)
    scene.add(owner, boxes)


def _room(scene: Scene, data: dict[str, Any]) -> None:
    from mobilya.domain.room import CUT_KINDS, SOLID_KINDS, Room
    spec = data.get("spec")
    if not spec:
        return
    try:
        room = Room.from_json(spec)
    except ValueError:
        return
    name = data.get("name", "Room") or "Room"
    world = Frame()
    owner = Owner(name, "room", _clean_label(data.get("label", "")) or tr("Room"), world, _origin("", world))
    constant = lambda values: tuple(Lin.constant(v) for v in values)  # noqa: E731
    boxes = []
    for frame_data in room.frames():
        frame = Frame(frame_data.start[0], frame_data.start[1], 0.0, frame_data.angle)
        boxes.append(Box(name, f"wall_{frame_data.number}", tr("Wall {number}", number=frame_data.number), frame,
                         constant(frame.origin), constant((0.0, 0.0, 0.0)),
                         constant((frame_data.length, frame_data.thickness, frame_data.height)), "solid",
                         ("-y", "+y", "-x", "+x", "+z"), "wall", 1, dict(WALL_WORDS)))
        for opening in room.on_wall(frame_data.number, CUT_KINDS + SOLID_KINDS):
            start, end = opening.span()
            low_z, high_z = opening.z_range(frame_data.height)
            if opening.kind in SOLID_KINDS:
                sides = ("-x", "+x", "-y", "+z", "-z") if opening.kind == "boxout" else ("-x", "+x", "-y")
                low, high, kind = (start, -opening.depth, low_z), (end, 0.0, high_z), "solid"
            else:
                depth = opening.depth if opening.kind == "niche" else frame_data.thickness
                sides = ("-x", "+x", "-z", "+z") if opening.kind != "niche" else ("-x", "+x", "+y", "-z", "+z")
                if opening.kind == "door":
                    sides = ("-x", "+x", "+z")
                low, high, kind = (start, 0.0, low_z), (end, depth, high_z), "cavity"
            words = {"-y": "front face"} if kind == "solid" else {}
            boxes.append(Box(name, opening.role, opening.name, frame, constant(frame.origin), constant(low),
                             constant(high), kind, sides, opening.kind, -1, words))
    x0, x1, y0, y1 = room.extent()
    boxes.append(Box(name, "floor", tr("Floor"), world, constant(world.origin), constant((x0, y0, -FLOOR_DEPTH)),
                     constant((x1, y1, 0.0)), "solid", ("+z",), "floor", 2))
    height = room.height
    boxes.append(Box(name, "ceiling", tr("Ceiling"), world, constant(world.origin), constant((x0, y0, height)),
                     constant((x1, y1, height + FLOOR_DEPTH)), "solid", ("-z",), "ceiling", 2))
    boxes.extend(slope_boxes(room, name))
    scene.add(owner, boxes)


def slope_frame(room: Any, slope: Any) -> Frame:
    """Stage BP4: the frame of a sloped ceiling: x along its wall from the wall's start, at the knee-wall height on
    the inner face; y down the slope (towards the wall), z up out of the room (its normal)."""
    wall = room.frame(slope.wall)
    return Frame(wall.start[0], wall.start[1], slope.knee, wall.angle, -slope.angle)


def slope_boxes(room: Any, name: str = "Room") -> list[Box]:
    """Stage BP4: every sloped ceiling as a slab on its plane; its underside (``-z``) looks into the room."""
    boxes = []
    constant = lambda values: tuple(Lin.constant(v) for v in values)  # noqa: E731
    corners = [p for number in range(1, len(room.walls) + 1) for p in room.outline(number)]
    for slope in room.slopes:
        frame = slope_frame(room, slope)
        wall = room.frame(slope.wall)
        along = [wall.local(x, y)[0] for x, y in corners]
        reach = room.slope_reach(slope) / math.cos(math.radians(slope.angle))      # along the slope
        boxes.append(Box(name, slope.role, slope.name, frame, constant(frame.origin),
                         constant((min(along), -reach, 0.0)), constant((max(along), 0.0, FLOOR_DEPTH)), "solid",
                         ("-z",), "ceiling", 2))
    return boxes


def _solid(scene: Scene, model: dict[str, Any], units: dict[str, str]) -> None:
    from mobilya.domain.solid.model import SolidFurniture
    if "error" in model or not model.get("parameters"):
        return
    try:
        spec = SolidFurniture(**model["parameters"])
        parts = spec.parts()
    except (TypeError, ValueError):
        return
    name = model.get("name", "")
    frame = Frame.of_placement(model.get("placement"))
    owner = Owner(name, "solid", _clean_label(model.get("label", name)), frame, _origin(name, frame),
                  f"{name}.Placement", units.get(name, ""))
    origin = owner.origin
    boxes = []
    for part in parts:
        low, high = part.bounds()
        if min(h - lo for lo, h in zip(low, high)) <= 0:
            continue
        boxes.append(Box(name, part.role, part.name, frame, origin, tuple(Lin.constant(v) for v in low),
                         tuple(Lin.constant(v) for v in high), "solid", SIDES, part.group, -1))
    scene.add(owner, boxes)


BOX_WORDS = {"-x": "left face", "+x": "right face", "-y": "front", "+y": "back", "-z": "bottom", "+z": "top"}


def face_box(scene: Scene, model: dict[str, Any]) -> None:
    """Stage BP5: a box of faces — six planes looking into a box (its width along x, depth along y, height along z
    of its frame), driven natively by the box's ``Length``/``Width``/``Height``. It is no board: nothing is cut,
    listed or drilled; bound parts stand in it. A reference volume kept free (``mode`` "inner") is a solid instead:
    its faces look out and the bound parts stand round it (and a board reaching into it is reported)."""
    name = model.get("name", "")
    size = [float(v) for v in model.get("size", ())]
    if not name or len(size) != 3 or min(size) <= 0 or model.get("problem"):
        return                  # a box that cannot be read safely has no faces: its bound parts are orphans (reported)
    frame = Frame.of_placement(model.get("placement"))
    owner = Owner(name, "box", _clean_label(model.get("label", "")) or tr("Box of faces"), frame, _origin(name, frame),
                  f"{name}.Placement", str(model.get("unit", "")))
    width, height, depth = size
    low = tuple(Lin.constant(0.0) for _ in range(3))
    high = (_native(f"{name}.Length", width), _native(f"{name}.Width", depth), _native(f"{name}.Height", height))
    kind = "solid" if model.get("mode") == "inner" else "cavity"
    label = tr("Kept free") if kind == "solid" else tr("Inside")      # the role stays "inside": references keep
    scene.add(owner, [Box(name, "inside", label, frame, owner.origin, low, high, kind, SIDES, "face_box",
                          -1, dict(BOX_WORDS))])


def bound_owner(name: str, label: str, frame: Frame, unit: str = "", native: bool = True) -> Owner:
    return Owner(name, "bound", label, frame, _origin(name, frame, native), f"{name}.Placement" if native else None,
                 unit)


def _bound(scene: Scene, model: dict[str, Any], units: dict[str, str]) -> None:
    name = model.get("name", "")
    frame = Frame.from_json(model.get("frame"))
    owner = bound_owner(name, _clean_label(model.get("label", name)), frame, units.get(name, ""))
    boxes = []
    for part in model.get("copies", ()):
        box = _board_box(owner, part, _clean_label(part.get("label", part.get("role", ""))))
        if box is not None:
            if part.get("outline"):         # stage BP4: only the true faces of a shaped board
                from .outline import Shape, sides
                shape = Shape.from_json(part["outline"])
                if shape is not None:
                    box = replace(box, sides=sides(shape))
            boxes.append(box)
    scene.add(owner, boxes)


def scene_of(project: dict[str, Any] | None, without: Iterable[str] = ()) -> Scene:
    """Every referenceable part of a project (``without``: bound parts left out, e.g. the ones being solved)."""
    from mobilya.domain.production import cabinet_codes, fixed_numbers, piece_codes
    project = project or {}
    scene = Scene()
    skip = set(without)
    # A source a canvas copy replaced is out of the lists, not out of the room: faces bound to it still hold.
    hidden = [r["model"] for r in project.get("replaced", ()) or () if isinstance(r.get("model"), dict)]
    cabinets = [m for m in list(project.get("cabinets", ())) + [m for m in hidden if "parameters" in m]
                if m.get("name") not in skip]
    units = cabinet_codes([m.get("name", "") for m in cabinets], fixed_numbers(cabinets))
    for model in cabinets:
        _cabinet(scene, model, units)
    if project.get("room"):
        _room(scene, project["room"])
    solids = [m for m in project.get("solids", ()) if "error" not in m]
    units = piece_codes([m.get("name", "") for m in solids], fixed_numbers(solids))
    for model in solids:
        _solid(scene, model, units)
    for model in project.get("face_boxes", ()) or ():       # stage BP5: boxes of faces (own templates)
        if model.get("name") not in skip:
            face_box(scene, model)
    for model in project.get("canvases", ()) or ():          # the furniture canvas: its semantic faces
        if model.get("name") not in skip:
            from mobilya.domain.canvas.faces import boxes as canvas_boxes
            owner, found = canvas_boxes(model)
            if owner is not None:
                scene.add(owner, found)
    for model in list(project.get("bound", ()) or ()) + [m for m in hidden if "spec" in m]:
        if model.get("name") not in skip and "error" not in model:
            _bound(scene, model, {model.get("name", ""): model.get("unit", "")})
    return scene


def candidate_faces(scene: Scene, owners: Iterable[str] | None = None) -> list[dict[str, Any]]:
    """Every face as the panel and the commands list them: object ▸ part ▸ side, with the reference."""
    rows = []
    for box, side in scene.faces(owners):
        owner = scene.owners.get(box.owner)
        rows.append({"object": box.owner, "object_label": owner.label if owner else box.owner,
                     "kind": owner.kind if owner else "", "role": box.role, "part": box.label, "side": side,
                     "side_label": side_word(scene, box, side), "label": face_label(scene, box, side),
                     "ref": FaceRef(box.owner, box.role, side).to_json()})
    return rows


__all__ = ["Owner", "Resolved", "Scene", "bound_owner", "candidate_faces", "face_label", "plane_box", "scene_of",
           "side_word"]
