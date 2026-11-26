"""Exploded view (patlatılmış görünüm): where every part of a cabinet goes when the cabinet is pulled apart.

Pure Python. Nothing here changes a part: the exploded view is a picture of the cabinet (a live preview in the 3D view,
a PDF page per cabinet), drawn from the cabinet's own parts moved by an offset. The geometry, the joints and every
production output stay exactly as they are.

- **Automatic**: every part moves away from the centre of its own cabinet, ``factor`` times its distance from it
  (each cabinet from its own centre); the fronts come further forward and a drawer's box moves with its front.
- **Per part** (``PartMove``): ``xyz`` (an offset in mm along the cabinet's X, Y and Z) or ``polar`` (a distance
  in a direction: the angle in plan from the cabinet's X axis and the elevation above the horizontal).
- The offsets are in the cabinet's own axes; ``world_offset`` turns them by the cabinet's placement into the
  project's (global) axes, which is how the 3D view moves the parts of a cabinet standing at any angle.
- Every part has a number (1, 2, …) that follows its stable production ID (``M1-D3-07``): the numbers of a cabinet
  never change when another cabinet changes, and the same part keeps its number on every page and in 3D.

The settings live in the cabinet (``ExplodeSettings``, a JSON text) so they open again with the project.
"""
from dataclasses import dataclass, field
import json
import math
import re
from typing import Any, Iterable

from mobilya.domain.cabinet import Cabinet, CabinetPart
from mobilya.domain.production import part_code, production_id
from mobilya.i18n import tr

MODES = ("auto", "xyz", "polar")
DEFAULT_FACTOR = 0.6
FACTOR_RANGE = (0.0, 3.0)
MAX_MOVE = 10000.0              # mm: no part goes further than this
FRONT_PULL = 0.5                # the fronts come this share of the cabinet depth further forward (times the factor)
DRAWER_ROLE = re.compile(r"(drawer_(?:b\d+_)?\d+)_(?:face|side_l|side_r|front|back|bottom)")
# Assembly order: what is put together first (the parts' groups), with the words of each step.
STEPS = (("carcass", ("carcass", "plinth", "filler", "end_panel"), "Assemble the carcass: sides, bottom, top, "
          "partitions and rails"),
         ("back", ("back",), "Fix the back"),
         ("shelf", ("shelf",), "Put in the shelves"),
         ("drawer", ("drawer",), "Assemble the drawer boxes and slide them in"),
         ("front", ("front",), "Hang the doors and fix the drawer fronts"))


def _number(value: Any, name: str, low: float = -MAX_MOVE, high: float = MAX_MOVE) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or \
            not low <= value <= high:
        raise ValueError(tr("Exploded view: {name} must be a number from {low} to {high}.", name=name,
                            low=f"{low:g}", high=f"{high:g}"))
    return float(value)


@dataclass(frozen=True)
class PartMove:
    """How one part moves instead of the automatic rule."""
    mode: str = "auto"
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    angle: float = 0.0              # polar: degrees in plan from the cabinet's X axis, counter-clockwise
    elevation: float = 0.0          # polar: degrees above the horizontal
    distance: float = 0.0           # polar: mm

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(tr("Exploded view: a part moves automatically, by X/Y/Z or by an angle and a distance."))
        for name in ("x", "y", "z", "distance"):
            object.__setattr__(self, name, _number(getattr(self, name), name))
        object.__setattr__(self, "angle", _number(self.angle, "angle", -360.0, 360.0))
        object.__setattr__(self, "elevation", _number(self.elevation, "elevation", -90.0, 90.0))

    def offset(self) -> tuple[float, float, float]:
        if self.mode == "xyz":
            return self.x, self.y, self.z
        a, e = math.radians(self.angle), math.radians(self.elevation)
        return (self.distance * math.cos(e) * math.cos(a), self.distance * math.cos(e) * math.sin(a),
                self.distance * math.sin(e))

    def to_json(self) -> dict[str, Any]:
        if self.mode == "xyz":
            return {"mode": "xyz", "x": self.x, "y": self.y, "z": self.z}
        if self.mode == "polar":
            return {"mode": "polar", "angle": self.angle, "elevation": self.elevation, "distance": self.distance}
        return {"mode": "auto"}


@dataclass(frozen=True)
class ExplodeSettings:
    """The exploded view of one cabinet: how far it is pulled apart and the parts that move their own way."""
    factor: float = DEFAULT_FACTOR
    parts: dict = field(default_factory=dict, hash=False)       # role -> PartMove (only the parts not "auto")

    def __post_init__(self) -> None:
        object.__setattr__(self, "factor", _number(self.factor, "factor", *FACTOR_RANGE))
        moves = {}
        for role, move in dict(self.parts).items():
            if not isinstance(role, str) or not role:
                raise ValueError(tr("Exploded view: every part setting needs the part's role."))
            move = move if isinstance(move, PartMove) else PartMove(**dict(move))
            if move.mode != "auto":
                moves[role] = move
        object.__setattr__(self, "parts", moves)

    def with_part(self, role: str, move: PartMove | None) -> "ExplodeSettings":
        """The same settings with one part moved its own way (``None`` or ``auto``: back to the rule)."""
        parts = dict(self.parts)
        parts.pop(role, None)
        if move is not None and move.mode != "auto":
            parts[role] = move
        return ExplodeSettings(self.factor, parts)

    def to_json(self) -> dict[str, Any]:
        return {"factor": self.factor, "parts": {role: move.to_json() for role, move in sorted(self.parts.items())}}

    def text(self) -> str:
        """The native property's text ("" for the plain automatic view: nothing stored)."""
        if self.factor == DEFAULT_FACTOR and not self.parts:
            return ""
        return json.dumps(self.to_json(), sort_keys=True, ensure_ascii=False)

    @classmethod
    def from_json(cls, data: Any) -> "ExplodeSettings":
        if data in (None, "", {}):
            return cls()
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError as exc:
                raise ValueError(tr("Exploded view: the stored settings cannot be read.")) from exc
        if not isinstance(data, dict):
            raise ValueError(tr("Exploded view: the stored settings cannot be read."))
        return cls(data.get("factor", DEFAULT_FACTOR), data.get("parts") or {})

    @classmethod
    def read(cls, text: Any) -> "ExplodeSettings":
        """Stored settings, or the automatic view when they cannot be read (a file edited by hand)."""
        try:
            return cls.from_json(text)
        except (TypeError, ValueError):
            return cls()


@dataclass(frozen=True)
class ExplodedPart:
    number: int
    role: str
    name: str
    part_id: str
    group: str
    material: str
    size: tuple[float, float, float]                # cut length, width, thickness
    low: tuple[float, float, float]                 # the box where it is drawn (cabinet axes, moved)
    high: tuple[float, float, float]
    offset: tuple[float, float, float]              # cabinet axes
    custom: bool = False                            # moved its own way (not by the rule)

    @property
    def centre(self) -> tuple[float, float, float]:
        return tuple((a + b) / 2 for a, b in zip(self.low, self.high))


def _centre(low, high) -> tuple[float, float, float]:
    return tuple((a + b) / 2 for a, b in zip(low, high))


def _box(part: CabinetPart) -> tuple[tuple, tuple]:
    """Where a part is: its box, with a bent board's arcs and runs (November 2026)."""
    low, high = tuple(part.position), tuple(p + s for p, s in zip(part.position, part.size))
    if part.bends or part.arc is not None:
        from mobilya.services.pictorial import part_outline3
        outline, axis, start, end, _ = part_outline3(part)
        points = list(outline) + [low, high]
        low = tuple(min(p[i] for p in points) if i != axis else min(start, low[i]) for i in range(3))
        high = tuple(max(p[i] for p in points) if i != axis else max(end, high[i]) for i in range(3))
    return low, high


def _natural(text: str) -> list:
    return [int(bit) if bit.isdigit() else bit for bit in re.split(r"(\d+)", text)]


def cabinet_centre(cabinet: Cabinet) -> tuple[float, float, float]:
    low, high = cabinet.extent()
    return _centre(low, high)


def auto_offsets(cabinet: Cabinet, factor: float) -> dict[str, tuple[float, float, float]]:
    """role -> offset by the rule: away from the cabinet's centre, a drawer as one with its front, fronts forward."""
    parts = cabinet.parts()
    centre = cabinet_centre(cabinet)
    pull = factor * FRONT_PULL * float(cabinet.depth)
    drawers: dict[str, list[CabinetPart]] = {}
    for part in parts:
        match = DRAWER_ROLE.fullmatch(part.role)
        if match:
            drawers.setdefault(match.group(1), []).append(part)
    result = {}
    for part in parts:
        match = DRAWER_ROLE.fullmatch(part.role)
        members = drawers.get(match.group(1), [part]) if match else [part]
        low = tuple(min(p.position[i] for p in members) for i in range(3))
        high = tuple(max(p.position[i] + p.size[i] for p in members) for i in range(3))
        middle = _centre(low, high)
        offset = [factor * (middle[i] - centre[i]) for i in range(3)]
        if part.group == "shelf":
            offset[1] -= pull * 0.6      # the shelves slide out of the carcass front
        if part.group == "front" or match:
            offset[1] -= pull            # the fronts (and a drawer with its box) come out towards the viewer
        if match and part.group == "front":
            offset[1] -= pull / 2        # the drawer front a little further than its box
        result[part.role] = tuple(round(v, 3) + 0.0 for v in offset)
    return result


def explode(cabinet: Cabinet, settings: ExplodeSettings | None = None, code: str = "") -> list[ExplodedPart]:
    """Every part of the cabinet where the exploded view draws it, numbered by its production ID."""
    settings = settings or ExplodeSettings()
    automatic = auto_offsets(cabinet, settings.factor)
    parts = sorted(cabinet.parts(), key=lambda p: _natural(part_code(p.role)))
    result = []
    for number, part in enumerate(parts, 1):
        move = settings.parts.get(part.role)
        offset = move.offset() if move is not None else automatic[part.role]
        low, high = _box(part)
        result.append(ExplodedPart(number, part.role, part.display_name,
                                   production_id("", code, part_code(part.role)), part.group, part.material,
                                   part.cut_dimensions, tuple(a + d for a, d in zip(low, offset)),
                                   tuple(a + d for a, d in zip(high, offset)), offset, move is not None))
    return result


# --- October 2026: drawers as one on the cabinet's page, each kind of drawer pulled apart on a page of its own ---------
DRAWER_FACTOR = 0.9             # how far a drawer's own parts move apart on its page (times their distance)


@dataclass(frozen=True)
class Drawer:
    """One drawer of a cabinet: its role prefix (``drawer_2``), its mark on the cabinet's page (``D2``), its name and
    its parts' roles (the front and the box)."""
    key: str
    mark: str
    name: str
    roles: tuple[str, ...]


def drawers(cabinet: Cabinet) -> list[Drawer]:
    """The drawers of the cabinet in the panel's order (bay by bay, each from the bottom), marked D1, D2, …"""
    built = {}
    for part in cabinet.parts():
        match = DRAWER_ROLE.fullmatch(part.role)
        if match:
            built.setdefault(match.group(1), []).append(part.role)
    result = []
    for bay, key in cabinet.drawer_boxes():
        if key not in built:
            continue
        number = int(key.rsplit("_", 1)[1])
        name = cabinet._in_bay(tr("Drawer {number}", number=number), bay)
        result.append(Drawer(key, tr("D{number}", number=len(result) + 1), name, tuple(sorted(built[key]))))
    return result


def drawer_kinds(cabinet: Cabinet) -> list[list[Drawer]]:
    """The drawers in groups of the same box (the same parts at the same cut sizes and materials): one page each."""
    by_role = {p.role: p for p in cabinet.parts()}
    groups: dict[tuple, list[Drawer]] = {}
    for drawer in drawers(cabinet):
        shape = tuple(sorted((role[len(drawer.key):], tuple(round(v, 1) for v in by_role[role].cut_dimensions),
                              by_role[role].material)
                             for role in drawer.roles))
        groups.setdefault(shape, []).append(drawer)
    return list(groups.values())


def drawer_of(role: str) -> str:
    match = DRAWER_ROLE.fullmatch(role)
    return match.group(1) if match else ""


def explode_drawer(cabinet: Cabinet, drawer: Drawer, numbers: dict[str, int] | None = None,
                   code: str = "", factor: float = DRAWER_FACTOR) -> list[ExplodedPart]:
    """The parts of one drawer pulled apart round the drawer's own centre (the front further forward), numbered as
    on the cabinet's page."""
    by_role = {p.role: p for p in cabinet.parts()}
    members = [by_role[role] for role in drawer.roles]
    low = tuple(min(p.position[i] for p in members) for i in range(3))
    high = tuple(max(p.position[i] + p.size[i] for p in members) for i in range(3))
    middle = _centre(low, high)
    pull = factor * FRONT_PULL * (high[1] - low[1])
    result = []
    for part in sorted(members, key=lambda p: _natural(part_code(p.role))):
        box_low, box_high = _box(part)
        offset = [factor * (_centre(box_low, box_high)[i] - middle[i]) for i in range(3)]
        if part.group == "front":
            offset[1] -= pull
        offset = tuple(round(v, 3) + 0.0 for v in offset)
        number = (numbers or {}).get(part.role, 0)
        result.append(ExplodedPart(number, part.role, part.display_name,
                                   production_id("", code, part_code(part.role)), part.group, part.material,
                                   part.cut_dimensions, tuple(a + d for a, d in zip(box_low, offset)),
                                   tuple(a + d for a, d in zip(box_high, offset)), offset))
    return result


def drawer_steps(cabinet: Cabinet, parts: Iterable[ExplodedPart], count: int = 1,
                 elevation: float = 0.0) -> list[tuple[str, str]]:
    """The assembly of one drawer (``count`` alike): the box, then its front, with the screws of one drawer."""
    from mobilya.domain.drilling import drilling_plan
    parts = list(parts)
    roles = {p.role for p in parts}
    holes = [h for h in drilling_plan(cabinet, elevation).holes if h.role in roles and not h.optional]
    box = [p.number for p in parts if p.group != "front"]
    front = [p.number for p in parts if p.group == "front"]
    screws = len({h.joint for h in holes if h.purpose == "box_screw"})
    face = len({h.joint for h in holes if h.purpose == "face_screw"})
    steps = []
    if box:
        steps.append((tr("Assemble the drawer box: sides, front, back and bottom"),
                      tr("Parts {numbers}", numbers=_ranges(box)) + (f" · {screws} {tr('box screws')}" if screws
                                                                     else "")))
        steps.append((tr("Fix the slides to the box and to the carcass and slide it in"), ""))
    if front:
        steps.append((tr("Fix the drawer front"), tr("Parts {numbers}", numbers=_ranges(front)) +
                      (f" · {face} {tr('front screws')}" if face else "")))
    if count > 1:
        steps.append((tr("The same for every drawer of this page"), tr("{count} drawers", count=count)))
    return steps


def fitting_offsets(cabinet: Cabinet, exploded: Iterable[ExplodedPart], elevation: float = 0.0) -> dict[str, tuple]:
    """fitting key -> offset: a handle, a latch or a leg moves with the part it is fixed to."""
    from mobilya.domain.fittings import fittings
    by_role = {p.role: p.offset for p in exploded}
    return {f.key: by_role.get(f.host, (0.0, 0.0, 0.0)) for f in fittings(cabinet, elevation)}


# Holes: drawn on the parts they are drilled into, in the colour of their family (the holes that meet in a joint,
# a dowel in both boards or a minifix bolt and its housing, share a colour).
HOLE_FAMILIES = {"cam_housing": "minifix", "cam_channel": "minifix", "cam_bolt": "minifix",
                 "dowel_edge": "dowel", "dowel_face": "dowel", "confirmat_through": "confirmat",
                 "confirmat_pilot": "confirmat", "own_connector": "minifix", "pocket": "screw", "angle_pilot": "screw", "hinge_cup": "hinge", "hinge_plate": "hinge",
                 "hinge_fixing": "hinge", "bifold_cup": "hinge", "bifold_plate": "hinge", "shelf_pin": "shelf_pin",
                 "shelf_pin_adjust": "shelf_pin", "slide_carcass": "slide", "slide_drawer": "slide",
                 "slide_rear": "slide", "rafix_bolt": "shelf_pin", "rafix_bolt_adjust": "shelf_pin",
                 "rafix_housing": "shelf_pin", "hidden_support": "shelf_pin", "hidden_support_adjust": "shelf_pin",
                 "hidden_support_shelf": "shelf_pin", "box_front": "slide", "box_back": "screw",
                 "box_gallery": "slide", "cabineo_pocket": "minifix", "cabineo_screw": "minifix"}
HOLE_COLORS = {"minifix": "#e07b1a", "dowel": "#2f6fb5", "confirmat": "#7b4fb0", "screw": "#5d6670",
               "hinge": "#c0392b", "shelf_pin": "#2e9b57", "slide": "#18908f", "other": "#3a3f46"}


@dataclass(frozen=True)
class ExplodedHole:
    role: str                                       # the part it is drilled into
    purpose: str
    family: str
    centre: tuple[float, float, float]              # entry point where the exploded view draws it (cabinet axes)
    direction: tuple[float, float, float]           # into the material
    diameter: float
    joint: str = ""


def exploded_holes(cabinet: Cabinet, exploded: Iterable[ExplodedPart], elevation: float = 0.0,
                   optional: bool = False) -> list[ExplodedHole]:
    """Every hole of the drilling plan on its part where the exploded view draws the part (the plan itself is only
    read). ``optional``: also the holes drilled only on request (pilots, extra shelf pin rows)."""
    from mobilya.domain.drilling import drilling_plan
    offsets = {p.role: p.offset for p in exploded}
    parts = {p.role: p for p in cabinet.parts()}
    result = []
    for hole in drilling_plan(cabinet, elevation).holes:
        part = parts.get(hole.role)
        if part is None or hole.role not in offsets or (hole.optional and not optional):
            continue
        offset = offsets[hole.role]
        centre = tuple(round(part.position[i] + hole.origin[i] + offset[i], 3) for i in range(3))
        family = HOLE_FAMILIES.get(hole.purpose, "other")
        result.append(ExplodedHole(hole.role, hole.purpose, family, centre, tuple(hole.direction),
                                   float(hole.diameter), hole.joint))
    return result


def circle(centre: tuple, direction: tuple, diameter: float, count: int = 12) -> list[tuple[float, float, float]]:
    """Points round a hole's mouth (a circle across its direction), for the pictures and the 3D view."""
    d = direction
    helper = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = (d[1] * helper[2] - d[2] * helper[1], d[2] * helper[0] - d[0] * helper[2], d[0] * helper[1] - d[1] * helper[0])
    length = math.sqrt(sum(c * c for c in u)) or 1.0
    u = tuple(c / length for c in u)
    v = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
    r = diameter / 2
    points = []
    for k in range(count):
        a = 2 * math.pi * k / count
        points.append(tuple(centre[i] + r * (math.cos(a) * u[i] + math.sin(a) * v[i]) for i in range(3)))
    return points


def world_offset(offset: tuple[float, float, float], placement: dict[str, Any] | None) -> tuple[float, float, float]:
    """An offset in the cabinet's axes turned into the project's axes by the cabinet's rotation (about Z)."""
    angle = math.radians(float((placement or {}).get("rotation", 0.0)))
    x, y, z = offset
    return (round(x * math.cos(angle) - y * math.sin(angle), 6) + 0.0,
            round(x * math.sin(angle) + y * math.cos(angle), 6) + 0.0, z)


def world_point(point: tuple[float, float, float], placement: dict[str, Any] | None) -> tuple[float, float, float]:
    placement = placement or {}
    x, y, z = world_offset(point, placement)
    return (x + float(placement.get("x", 0.0)), y + float(placement.get("y", 0.0)), z + float(placement.get("z", 0.0)))


def assembly_steps(cabinet: Cabinet, exploded: Iterable[ExplodedPart], elevation: float = 0.0,
                   grouped: bool = False) -> list[tuple[str, str]]:
    """(step, what joins it) in the order the workshop puts the cabinet together; the part numbers in each step.
    ``grouped``: the drawers by their marks (D1, D2, …), their own parts and screws on their own pages."""
    from mobilya.domain.drilling import drilling_plan
    exploded = list(exploded)
    counts = drilling_plan(cabinet, elevation).counts
    joints = {
        "carcass": [(counts.get(key, 0), name) for key, name in (
            ("minifix", tr("minifix")), ("dowel", tr("dowels")), ("confirmat", tr("confirmat screws")),
            ("pocket", tr("pocket screws")), ("leg", tr("legs")))],
        "back": [(counts.get("back_panel_screw", 0), tr("back screws")), (counts.get("groove", 0), tr("grooves"))],
        "shelf": [(counts.get("shelf_pin", 0), tr("shelf pin holes"))],
        "drawer": [(counts.get("box_screw", 0), tr("box screws")), (counts.get("slide_screw", 0), tr("slide screws"))],
        "front": [(counts.get("hinge", 0) + counts.get("bifold_hinge", 0), tr("hinges")),
                  (0 if grouped else counts.get("face_screw", 0), tr("front screws"))],
    }
    found = drawers(cabinet) if grouped else []
    inside = {role for drawer in found for role in drawer.roles}
    steps = []
    for key, groups, text in STEPS:
        numbers = [p.number for p in exploded if p.group in groups and p.role not in inside]
        if key == "drawer" and found:
            steps.append((tr("Slide in the drawers"), tr("Drawers {marks} (each kind on a page of its own)",
                                                          marks=", ".join(d.mark for d in found))
                          + (f" · {counts['slide_screw']} {tr('slide screws')}" if counts.get("slide_screw") else "")))
            continue
        if not numbers:
            continue
        used = ", ".join(f"{count} {name}" for count, name in joints[key] if count)
        steps.append((tr(text), tr("Parts {numbers}", numbers=_ranges(numbers)) + (f" · {used}" if used else "")))
    return steps


def _ranges(numbers: list[int]) -> str:
    """[1, 2, 3, 5] -> "1–3, 5"."""
    numbers = sorted(set(numbers))
    bits, start = [], None
    for index, number in enumerate(numbers):
        if start is None:
            start = number
        if index + 1 == len(numbers) or numbers[index + 1] != number + 1:
            bits.append(f"{start}" if start == number else f"{start}–{number}")
            start = None
    return ", ".join(bits)


__all__ = ["DEFAULT_FACTOR", "ExplodeSettings", "ExplodedHole", "ExplodedPart", "HOLE_COLORS", "MODES", "PartMove",
           "assembly_steps", "circle", "exploded_holes", "Drawer", "drawers", "drawer_kinds", "drawer_of",
           "drawer_steps", "explode_drawer",
           "auto_offsets", "cabinet_centre", "explode", "fitting_offsets", "world_offset", "world_point"]
