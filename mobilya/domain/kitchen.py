"""Kitchen planning on the room's walls: where units stand, filling a wall, and the kitchen checks.

Pure Python, shared with FreeCAD 3.11. A unit (cabinet, appliance cabinet or appliance slot) is a
model as ``inspect_cabinet`` reports it: ``parameters``, ``placement`` (x, y, z, rotation about Z in
degrees), ``name``/``label``. Nothing about a wall is stored on a unit: a unit stands against a wall
when its rotation is the wall's and its back lies on the wall's inner face, so moving a unit in
FreeCAD can never leave a stale link. Units at any rotation are handled (plan polygons are rotated
exactly); worktops and corner turns still need right angles (see ``layout``).

Every finding says what is wrong and what to do, in one or two short sentences.

Stage K+: runs that stand free in the room are islands, or peninsulas when one end joins a run on a wall
(``free_runs``); ``island_placements`` and ``peninsula_placements`` place them, the aisle checks keep the
walkways open. With service points marked in the room, every appliance is checked against the water, waste,
gas and power points it needs; hoods follow their datasheet (height above the hob, chimney cover).
"""
from dataclasses import dataclass, field
import math
from typing import Any, Iterable

from mobilya.i18n import tr
from .appliances import (
    DEFAULT_APPLIANCES, HOOD_ABOVE_HOB, ApplianceType, PlacedAppliance, find_type, kind_name, unit_appliances,
)
from .cabinet import FILLER_RANGE, Cabinet
from .room import MARKER_KINDS, Opening, Room, WallFrame, opening_name

TOLERANCE = 1.0            # mm: a back this close to a wall stands against it
FLOOR_ROW_LIMIT = 300.0    # units starting below this stand on the floor (base and tall), the others hang
TALL_HEIGHT = 1400.0       # a floor unit higher than this is a tall unit
HOB_SIDE_CLEARANCE = 300.0     # hob edge to a tall unit, a wall or the fridge
SINK_DISHWASHER = 600.0        # the dishwasher at most this far from the sink
FRIDGE_HINGE_CLEARANCE = 50.0  # free space on the hinge side of a fridge door
CORNER_DOOR_CLEARANCE = 50.0   # a drop-down door to the fronts of the run on the other wall
WINDOW_SILL_CLEARANCE = 20.0   # the window sill at least this far above the worktop
SMALL_GAP = 1.0                # gaps smaller than this are not mentioned
MAX_WIDENED = 1200.0           # a suggested wider cabinet stays at or below this
MIN_CABINET_WIDTH = 150.0      # quality round (U4): the narrowest cabinet ever suggested for a gap (a bottle rack)
# Stage K+: walkways round islands and peninsulas (clear width between worktop edges, fronts and walls).
WORK_AISLE = 1000.0            # in front of an island or peninsula: one person cooking (1200 for two)
WALKWAY = 900.0                # past its ends and behind it: walking past
SEATING_SPACE = 800.0          # behind a seating overhang: room for the chairs (1100 to walk behind them)
SEATING_OVERHANG = 200.0       # a worktop reaching this far beyond the back is a seating side
JOIN = 2.0                     # a free run this close to a run on a wall is joined to it (a peninsula)
# Stage K+: how far an appliance's hoses and cables reach to the service points marked on the walls.
SINK_REACH = 600.0             # water and waste under the sink (from the sink cabinet)
HOSE_REACH = 1200.0            # dishwasher, washing machine: their 1.5 m hoses, with room to route them
CABLE_REACH = 1000.0           # the power point of an appliance (oven, hob, fridge, hood, microwave…)
GAS_REACH = 1000.0             # a gas hob or cooker: its flexible gas hose (at most 1.5 m, shorter is better)
SOCKET_WET = 300.0             # a socket at least this far beside the sink or the hob (water, heat)
SERVICE_NEEDS = {"sink": ("water", "waste"), "dishwasher": ("water", "waste", "socket"),
                 "washer": ("water", "waste", "socket"), "oven": ("socket",), "microwave": ("socket",),
                 "fridge": ("socket",), "hood": ("socket",), "hob": ("socket",), "cooker": ("socket",)}


Point = tuple[float, float]
Polygon = list[Point]


# --- geometry -------------------------------------------------------------------------
def spec_of(model: dict[str, Any]) -> Cabinet:
    return Cabinet.of(model["parameters"])


def _placement(model: dict[str, Any]) -> tuple[float, float, float, float]:
    p = model.get("placement", {})
    return float(p.get("x", 0.0)), float(p.get("y", 0.0)), float(p.get("z", 0.0)), float(p.get("rotation", 0.0))


def to_plan(model: dict[str, Any], x: float, y: float) -> Point:
    """A unit-local plan point in project coordinates (any rotation)."""
    px, py, _, rotation = _placement(model)
    angle = math.radians(rotation)
    cos, sin = math.cos(angle), math.sin(angle)
    return px + x * cos - y * sin, py + x * sin + y * cos


def rect_polygon(model: dict[str, Any], rect: tuple[float, float, float, float]) -> Polygon:
    x0, x1, y0, y1 = rect
    return [to_plan(model, x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def footprint(model: dict[str, Any], spec: Cabinet | None = None) -> list[Polygon]:
    """Plan polygons of a unit: carcass, fronts, fillers, an appliance standing out in front of its slot."""
    spec = spec or spec_of(model)
    return [rect_polygon(model, rect) for rect in spec.plan_outline()]


def z_range(model: dict[str, Any], spec: Cabinet | None = None) -> tuple[float, float]:
    spec = spec or spec_of(model)
    z = _placement(model)[2]
    top = z + spec.height
    if spec.is_gap and spec.appliance:
        top = max(top, z + spec.appliance_body()[1])
    return z, top


def row_of(model: dict[str, Any]) -> str:
    """"floor" (base and tall units) or "wall" (hanging units)."""
    return "floor" if _placement(model)[2] < FLOOR_ROW_LIMIT else "wall"


def is_tall(model: dict[str, Any], spec: Cabinet | None = None) -> bool:
    low, high = z_range(model, spec)
    return row_of(model) == "floor" and high - low > TALL_HEIGHT


def _axes(polygon: Polygon) -> list[Point]:
    result = []
    for i, (x0, y0) in enumerate(polygon):
        x1, y1 = polygon[(i + 1) % len(polygon)]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length > 1e-9:
            result.append((-dy / length, dx / length))
    return result


def overlap(a: Polygon, b: Polygon) -> float:
    """Least overlap depth of two convex polygons along their separating axes; <= 0 means apart or touching."""
    depth = math.inf
    for axis in _axes(a) + _axes(b):
        pa = [x * axis[0] + y * axis[1] for x, y in a]
        pb = [x * axis[0] + y * axis[1] for x, y in b]
        depth = min(depth, min(max(pa), max(pb)) - max(min(pa), min(pb)))
        if depth <= 0:
            return depth
    return depth


def _span(frame: WallFrame, polygon: Polygon) -> tuple[float, float, float, float]:
    """(along min, along max, out min, out max) of a polygon in a wall's frame."""
    points = [frame.local(x, y) for x, y in polygon]
    return (min(p[0] for p in points), max(p[0] for p in points),
            min(p[1] for p in points), max(p[1] for p in points))


def _z_overlap(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return min(a[1], b[1]) - max(a[0], b[0]) > TOLERANCE


def _name(model: dict[str, Any]) -> str:
    return model.get("label") or model.get("name", "")


@dataclass(frozen=True)
class Attachment:
    wall: int
    offset: float          # wall start to the unit's outer left edge (fillers included)
    end: float             # wall start to its outer right edge


def attachment(room: Room | None, model: dict[str, Any], spec: Cabinet | None = None) -> Attachment | None:
    """The wall a unit stands against, if any: its rotation is the wall's and its back is on the wall."""
    if room is None:
        return None
    spec = spec or spec_of(model)
    rotation = _placement(model)[3] % 360
    for frame in room.frames():
        difference = abs((rotation - frame.rotation + 180) % 360 - 180)
        if difference > 1e-6:
            continue
        along, out = frame.local(*to_plan(model, -spec.outer_left, spec.outer_back))
        end, _ = frame.local(*to_plan(model, spec.width + spec.outer_right, spec.outer_back))
        if abs(out) <= TOLERANCE and along < frame.length + TOLERANCE and end > -TOLERANCE:
            return Attachment(frame.number, round(along, 9) + 0.0, round(end, 9) + 0.0)
    return None


def place_on_wall(room: Room, spec: Cabinet, wall: int, offset: float, elevation: float) -> dict[str, float]:
    """The placement of a unit whose outer left edge stands `offset` from the start of `wall`."""
    frame = room.frame(wall)
    x, y = frame.point(offset + spec.outer_left, -spec.outer_back)
    return {"x": round(x, 6) + 0.0, "y": round(y, 6) + 0.0, "z": float(elevation), "rotation": frame.rotation}


@dataclass(frozen=True)
class Occupied:
    start: float
    end: float
    what: str              # "unit" | "obstacle" | "wall"
    name: str = ""


def occupied(room: Room, models: Iterable[dict[str, Any]], wall: int, z: tuple[float, float], depth: float,
             skip: str | None = None) -> list[Occupied]:
    """What takes up wall `wall` in the strip `depth` deep in front of it and in the height range `z`."""
    frame = room.frame(wall)
    result = []

    def add(polygon: Polygon, what: str, name: str) -> None:
        a0, a1, o0, o1 = _span(frame, polygon)
        if o1 > -depth + TOLERANCE and o0 < -TOLERANCE and a1 > TOLERANCE and a0 < frame.length - TOLERANCE:
            result.append(Occupied(round(a0, 3), round(a1, 3), what, name))

    for model in models:
        if skip is not None and model.get("name") == skip:
            continue
        spec = spec_of(model)
        if not _z_overlap(z_range(model, spec), z):
            continue
        for polygon in footprint(model, spec):
            add(polygon, "unit", model.get("name", ""))
    for opening in room.openings:
        other = room.frame(opening.wall)
        low, high = opening.z_range(other.height)
        if opening.kind in ("column", "boxout") and _z_overlap((low, high), z):
            add(room.opening_rect(opening), "obstacle", opening.name)
        elif opening.kind in ("door", "window") and opening.wall == wall and _z_overlap((low, high), z):
            start, end = opening.span()
            result.append(Occupied(start, end, "obstacle", opening.name))
    for number in range(1, len(room.walls) + 1):
        if number != wall:
            add(room.outline(number), "wall", "")
    return sorted(result, key=lambda o: (o.start, o.end))


def _first_fit(start: float, width: float, taken: list[Occupied]) -> float:
    position = start
    moved = True
    while moved:
        moved = False
        for item in taken:
            if item.start < position + width - TOLERANCE and item.end > position + TOLERANCE:
                position = item.end
                moved = True
    return position


def free_offset(room: Room, models: Iterable[dict[str, Any]], spec: Cabinet, elevation: float, wall: int,
                skip: str | None = None) -> float:
    """Where a new unit goes on a wall: after the run already there, else in the first gap it fits."""
    models = list(models)
    frame = room.frame(wall)
    width = spec.width + spec.outer_left + spec.outer_right
    front = spec.front_thickness if spec.has_fronts and not spec.inset else 0.0
    taken = occupied(room, models, wall, (elevation, elevation + spec.height), spec.depth + front, skip)
    joined = room.joined(wall)
    if spec.is_corner and joined[1 if spec.corner_side == "right" else 0]:
        # A corner unit goes into its corner: the end of the wall (corner on the right) or its start (on the left),
        # where another wall meets this one (K+: not at the free end of a wall).
        corner = frame.length - width if spec.corner_side == "right" else 0.0
        if corner >= -TOLERANCE and _first_fit(corner, width, taken) == corner:
            return round(corner, 3) + 0.0
    units = [o.end for o in taken if o.what == "unit"]
    after = _first_fit(max(units, default=0.0), width, taken)
    if after + width <= frame.length + TOLERANCE:
        return round(after, 3) + 0.0
    first = _first_fit(0.0, width, taken)
    if first + width <= frame.length + TOLERANCE:
        return round(first, 3) + 0.0
    return round(after, 3) + 0.0


def fits_on_wall(room: Room, models: Iterable[dict[str, Any]], spec: Cabinet, elevation: float, wall: int,
                 skip: str | None = None) -> bool:
    offset = free_offset(room, models, spec, elevation, wall, skip)
    return offset + spec.width + spec.outer_left + spec.outer_right <= room.frame(wall).length + TOLERANCE


def default_wall(room: Room, models: Iterable[dict[str, Any]], spec: Cabinet, elevation: float) -> int:
    """The wall a new unit goes on: where the last unit of its row stands, or the next wall once that one is full."""
    models = list(models)
    row = "floor" if elevation < FLOOR_ROW_LIMIT else "wall"
    walls = [a.wall for m in models if (a := attachment(room, m)) is not None and row_of(m) == row]
    if not walls:
        walls = [a.wall for m in models if (a := attachment(room, m)) is not None]
    wall = walls[-1] if walls else 1
    while wall < len(room.walls) and not fits_on_wall(room, models, spec, elevation, wall):
        wall += 1
    return wall


# --- findings -------------------------------------------------------------------------
@dataclass(frozen=True)
class Change:
    """One field of one unit to change (a fit-to-wall fix); `shift` moves it along its wall.

    K+: ``across`` moves it towards its back (negative: towards its front), ``rise`` up; an empty ``field``
    changes no field (a move only)."""
    unit: str
    field: str
    value: Any
    shift: float = 0.0
    across: float = 0.0
    rise: float = 0.0


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    subject: str = ""                     # the unit or opening it is about
    changes: tuple[Change, ...] = ()      # a fix the program can make in one step
    done: str = ""                        # what to say once the fix was made

    @property
    def fixable(self) -> bool:
        return bool(self.changes)


@dataclass
class _Unit:
    model: dict[str, Any]
    spec: Cabinet
    name: str
    label: str
    row: str
    z: tuple[float, float]
    polygons: list[Polygon]
    attached: Attachment | None
    appliances: list[PlacedAppliance] = field(default_factory=list)

    @property
    def tall(self) -> bool:
        return self.row == "floor" and self.z[1] - self.z[0] > TALL_HEIGHT


def _units(room: Room | None, models: Iterable[dict[str, Any]]) -> list[_Unit]:
    result = []
    for model in models:
        spec = spec_of(model)
        result.append(_Unit(model, spec, model.get("name", ""), _name(model), row_of(model), z_range(model, spec),
                            footprint(model, spec), attachment(room, model, spec),
                            unit_appliances(spec, model.get("name", ""), _name(model))))
    return result


def _can_take_filler(spec: Cabinet, side: str) -> bool:
    if spec.is_gap or spec.corner_type == "l_shape":
        return False
    if spec.corner_type == "blind" and spec.corner_side == side:
        return False
    return True


def _gap_text(gap: float) -> str:
    return f"{round(gap, 1):g}"


def fit_suggestions(room: Room | None, models: Iterable[dict[str, Any]]) -> list[Finding]:
    """Gaps left between the runs and the walls, corners and obstacles, with the filler or width that closes them."""
    if room is None:
        return []
    units = _units(room, models)
    findings: list[Finding] = []
    for frame in room.frames():
        for row in ("floor", "wall"):
            own = sorted((u for u in units if u.attached and u.attached.wall == frame.number and u.row == row),
                         key=lambda u: u.attached.offset)
            if not own:
                continue
            depth = max(u.spec.depth + (u.spec.front_thickness if u.spec.has_fronts else 0.0) for u in own)
            # The floor row is met by everything standing on the floor (units, columns, doors), not by the wall
            # units hanging above it; the wall row by everything at its height (tall units included).
            z = (0.0, FLOOR_ROW_LIMIT) if row == "floor" else (min(u.z[0] for u in own), max(u.z[1] for u in own))
            names = {u.name for u in own}
            others = [o for o in occupied(room, [u.model for u in units], frame.number, z, depth)
                      if o.name not in names]
            turning = {u.name for u in own if u.spec.is_corner and _joins_free(u, units)}
            findings.extend(_wall_gaps(frame, own, others, turning))
    return findings


def _joins_free(unit: _Unit, units: list[_Unit]) -> bool:
    """K+: a floor unit standing free in the room (a peninsula) touches this one."""
    return any(other.row == "floor" and other.attached is None and other is not unit and
               any(_plan_distance(p, q) <= JOIN for p in unit.polygons for q in other.polygons) for other in units)


def _wall_gaps(frame: WallFrame, own: list[_Unit], others: list[Occupied], turning: set = frozenset()
               ) -> list[Finding]:
    findings = []
    wall = frame.number
    for index, unit in enumerate(own):
        left_unit = own[index - 1] if index else None
        # Gap on the left of this unit: to the previous unit of the row, or to whatever stands there.
        left_bound = max([o.end for o in others if o.end <= unit.attached.offset + TOLERANCE] + [0.0])
        if left_unit is not None:
            left_bound = max(left_bound, left_unit.attached.end)
        gap = unit.attached.offset - left_bound
        # K+: a run turning at a corner unit that does not stand in a wall corner (a peninsula) leaves the rest
        # of the wall free on purpose: no gap is reported beyond the corner.
        turns_left = index == 0 and unit.name in turning and unit.spec.corner_side == "left"
        if gap >= SMALL_GAP and not turns_left:
            findings.append(_gap_finding(wall, gap, left_unit, unit))
        if index == len(own) - 1 and unit.name in turning and unit.spec.corner_side == "right":
            continue
        if index == len(own) - 1:
            right_bound = min([o.start for o in others if o.start >= unit.attached.end - TOLERANCE] + [frame.length])
            gap = right_bound - unit.attached.end
            if gap >= SMALL_GAP:
                findings.append(_gap_finding(wall, gap, unit, None))
    return findings


def _gap_finding(wall: int, gap: float, left: _Unit | None, right: _Unit | None) -> Finding:
    """A gap between `left` (or a wall/obstacle) and `right` (or a wall/obstacle) on a wall."""
    text = _gap_text(gap)
    if gap < FILLER_RANGE[0]:
        return Finding("fit_play", tr("Wall {wall}: {gap} mm left over; it is taken up when fitting, no filler is "
                                      "needed.", wall=wall, gap=text), (left or right).name)
    # The filler goes on the unit beside the gap that can carry one: the one on the left fills its right side.
    candidates = []
    if left is not None and _can_take_filler(left.spec, "right"):
        candidates.append((left, "right"))
    if right is not None and _can_take_filler(right.spec, "left"):
        candidates.append((right, "left"))
    for unit, side in candidates:
        current = getattr(unit.spec, f"filler_{side}")
        value = round(current + gap, 1)
        if FILLER_RANGE[0] <= value <= FILLER_RANGE[1]:
            if side == "right":
                message = tr("Wall {wall}: {gap} mm left free beside '{unit}': a {value} mm filler on its right "
                             "closes it.", wall=wall, gap=text, unit=unit.label, value=f"{value:g}")
                done = tr("{gap} mm left free on the wall: a {value} mm filler was added to the right of '{unit}'.",
                          gap=text, value=f"{value:g}", unit=unit.label)
            else:
                message = tr("Wall {wall}: {gap} mm left free beside '{unit}': a {value} mm filler on its left "
                             "closes it.", wall=wall, gap=text, unit=unit.label, value=f"{value:g}")
                done = tr("{gap} mm left free on the wall: a {value} mm filler was added to the left of '{unit}'.",
                          gap=text, value=f"{value:g}", unit=unit.label)
            return Finding("fit_filler", message, unit.name, (Change(unit.name, f"filler_{side}", value),), done)
    for unit, side in candidates:
        width = round(unit.spec.width + gap, 1)
        # An appliance cabinet keeps the width its niche needs.
        if width <= MAX_WIDENED and not unit.spec.is_corner and not unit.spec.has_niche:
            shift = -gap if side == "left" else 0.0
            message = tr("Wall {wall}: {gap} mm left free beside '{unit}': make it {width} mm wide, or add a {gap} mm "
                         "cabinet there.", wall=wall, gap=text, unit=unit.label, width=f"{width:g}")
            done = tr("{gap} mm left free on the wall: '{unit}' was made {width} mm wide.", gap=text, unit=unit.label,
                      width=f"{width:g}")
            return Finding("fit_widen", message, unit.name, (Change(unit.name, "width", width, shift),), done)
    subject = (left or right)
    if gap < MIN_CABINET_WIDTH:
        # Quality round (U4): nobody makes a 40 mm cabinet; the gap must reach a unit that can carry a filler.
        return Finding("fit_space", tr("Wall {wall}: {gap} mm left free beside '{unit}', and no unit beside the gap can "
                                       "carry a filler: slide the run so that the gap reaches a cabinet that can (or the "
                                       "end of the wall) and close it with a filler there.", wall=wall, gap=text,
                                       unit=subject.label), subject.name)
    return Finding("fit_space", tr("Wall {wall}: {gap} mm left free beside '{unit}': add a {gap} mm cabinet or an "
                                   "appliance there.", wall=wall, gap=text, unit=subject.label), subject.name)


def apply_changes(models: Iterable[dict[str, Any]], changes: Iterable[Change], room: Room | None = None
                  ) -> list[tuple[dict[str, Any], dict[str, Any], dict[str, float]]]:
    """(model, new parameters, new placement) of every unit a fix changes."""
    by_name = {m.get("name"): m for m in models}
    grouped: dict[str, list[Change]] = {}
    for change in changes:
        grouped.setdefault(change.unit, []).append(change)
    result = []
    for name, items in grouped.items():
        model = by_name[name]
        parameters = dict(model["parameters"])
        shift = across = rise = 0.0
        for change in items:
            if change.field and isinstance(change.value, tuple):
                parameters[change.field] = change.value
            elif change.field:
                parameters[change.field] = int(change.value) if float(change.value).is_integer() else change.value
            shift += change.shift
            across += change.across
            rise += change.rise
        Cabinet(**parameters)       # refuses what cannot be built
        placement = dict(model.get("placement", {}))
        if shift or across:
            angle = math.radians(float(placement.get("rotation", 0.0)))
            dx = shift * math.cos(angle) - across * math.sin(angle)
            dy = shift * math.sin(angle) + across * math.cos(angle)
            placement["x"] = round(placement.get("x", 0.0) + dx, 6) + 0.0
            placement["y"] = round(placement.get("y", 0.0) + dy, 6) + 0.0
        if rise:
            placement["z"] = round(placement.get("z", 0.0) + rise, 6) + 0.0
        result.append((model, parameters, placement))
    return result


# --- checks ---------------------------------------------------------------------------
def _unit_span(frame: WallFrame, unit: _Unit) -> tuple[float, float, float, float]:
    spans = [_span(frame, p) for p in unit.polygons]
    return (min(s[0] for s in spans), max(s[1] for s in spans), min(s[2] for s in spans), max(s[3] for s in spans))


def _near_wall(frame: WallFrame, unit: _Unit, depth: float = 1200.0) -> bool:
    _, _, o0, o1 = _unit_span(frame, unit)
    return o1 > -depth and o0 < TOLERANCE


def _appliance_plan(unit: _Unit, appliance: PlacedAppliance) -> Polygon:
    x0, x1, y0, y1, _, _ = appliance.local
    return rect_polygon(unit.model, (x0, x1, y0, y1))


def _appliance_z(unit: _Unit, appliance: PlacedAppliance) -> tuple[float, float]:
    z = _placement(unit.model)[2]
    return z + appliance.local[4], z + appliance.local[5]


def _hobs(units: list[_Unit]) -> list[tuple[_Unit, Polygon, tuple[float, float]]]:
    """Every hob: a hob cut-out (with or without its appliance) or a cooker."""
    result = []
    for unit in units:
        spec = unit.spec
        outline = spec.cutout_outline()
        if outline is not None and spec.cutout == "hob":
            top = _placement(unit.model)[2] + spec.height + spec.worktop_thickness
            result.append((unit, rect_polygon(unit.model, outline), (top - 50.0, top)))
        for appliance in unit.appliances:
            if appliance.kind == "cooker":
                low, high = _appliance_z(unit, appliance)
                result.append((unit, _appliance_plan(unit, appliance), (high - 50.0, high)))
    return result


def _kind_units(units: list[_Unit], kinds: Iterable[str]) -> list[tuple[_Unit, PlacedAppliance]]:
    kinds = set(kinds)
    return [(u, a) for u in units for a in u.appliances if a.kind in kinds]


def _gap_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Free distance between two intervals (negative = they overlap)."""
    return max(a[0], b[0]) - min(a[1], b[1])


def _plan_distance(a: Polygon, b: Polygon) -> float:
    """Distance between two convex polygons (0 when they touch or overlap), from their vertices and edges."""
    if overlap(a, b) > 0:
        return 0.0

    def point_segment(p: Point, s: Point, e: Point) -> float:
        dx, dy = e[0] - s[0], e[1] - s[1]
        length = dx * dx + dy * dy
        t = 0.0 if length < 1e-12 else max(0.0, min(1.0, ((p[0] - s[0]) * dx + (p[1] - s[1]) * dy) / length))
        return math.hypot(p[0] - s[0] - t * dx, p[1] - s[1] - t * dy)

    best = math.inf
    for first, second in ((a, b), (b, a)):
        for point in first:
            for i, start in enumerate(second):
                best = min(best, point_segment(point, start, second[(i + 1) % len(second)]))
    return best


def kitchen_checks(room: Room | None, models: Iterable[dict[str, Any]],
                   types: Iterable[ApplianceType] = DEFAULT_APPLIANCES) -> list[Finding]:
    """Room and kitchen rules as short warnings, each with what to do."""
    models = list(models)
    types = list(types)
    units = _units(room, models)
    findings: list[Finding] = []
    findings += _overlaps(units)
    if room is not None:
        findings += _room_checks(room, units)
        findings += _aisle_checks(room, units)
        findings += _service_checks(room, units, types)
        findings += _chimney_checks(room, units, types)
    findings += _appliance_checks(room, units, types)
    return findings


def _overlaps(units: list[_Unit]) -> list[Finding]:
    findings = []
    for i, a in enumerate(units):
        for b in units[i + 1:]:
            if not _z_overlap(a.z, b.z):
                continue
            depth = max((overlap(p, q) for p in a.polygons for q in b.polygons), default=0.0)
            if depth > TOLERANCE:
                findings.append(Finding("overlap", tr("'{first}' and '{second}' overlap by {depth} mm: move one of "
                                                      "them.", first=a.label, second=b.label,
                                                      depth=f"{round(depth):g}"), b.name))
    return findings


def _room_checks(room: Room, units: list[_Unit]) -> list[Finding]:
    findings = []
    frames = room.frames()
    for unit in units:
        if unit.attached is not None and unit.spec.corner_type == "l_shape":
            findings += _corner_angle(room, unit)
        if unit.attached is not None:
            frame = frames[unit.attached.wall - 1]
            over = max(unit.attached.end - frame.length, -unit.attached.offset)
            if over > TOLERANCE:
                findings.append(Finding("run_too_long", tr(
                    "'{unit}' runs {over} mm past the end of wall {wall}: make it {over} mm narrower or move it.",
                    unit=unit.label, over=f"{round(over):g}", wall=frame.number), unit.name))
        for opening in room.openings:
            findings += _opening_checks(room, opening, unit)
    findings += _window_hob_checks(room, units)
    return findings


def _corner_angle(room: Room, unit: _Unit) -> list[Finding]:
    """K+: an L-shaped corner unit needs walls meeting at a right angle at its corner."""
    wall = unit.attached.wall
    count = len(room.walls)
    if unit.spec.corner_side == "right":
        other = wall + 1 if wall < count else (1 if room.joined(wall)[1] else 0)
        angle = room.walls[other - 1].angle if other else 90.0
    else:
        angle = room.walls[wall - 1].angle if wall > 1 or room.joined(wall)[0] else 90.0
    if abs(angle - 90.0) <= 1.0 or room.layout == "galley":
        return []
    return [Finding("corner_angle", tr(
        "'{unit}' is an L-shaped corner cabinet, but the walls meet at {angle}° there: use straight cabinets (the "
        "worktops are mitred) or a blind corner.", unit=unit.label, angle=f"{angle:g}"), unit.name)]


def _opening_checks(room: Room, opening: Opening, unit: _Unit) -> list[Finding]:
    frame = room.frame(opening.wall)
    low, high = opening.z_range(frame.height)
    findings = []
    if opening.kind in ("column", "boxout"):
        polygon = room.opening_rect(opening)
        depth = max(overlap(p, polygon) for p in unit.polygons)
        if depth > TOLERANCE and _z_overlap(unit.z, (low, high)):
            a0, a1, _, _ = _unit_span(frame, unit)
            start, end = opening.span()
            narrower = max(0.0, min(a1, end) - max(a0, start))
            findings.append(Finding("column", tr(
                "'{unit}' hits {opening}: move it beside it, or make it {narrower} mm narrower.", unit=unit.label,
                opening=opening.name, narrower=f"{round(narrower):g}"), unit.name))
    elif opening.kind == "window" and _near_wall(frame, unit, 700.0):
        a0, a1, _, _ = _unit_span(frame, unit)
        start, end = opening.span()
        if min(a1, end) - max(a0, start) <= TOLERANCE:
            return findings
        if (unit.row == "wall" or unit.tall) and _z_overlap(unit.z, (low, high)):
            findings.append(Finding("window_cover", tr(
                "'{unit}' is in front of {opening}: move it beside the window or leave that place free.",
                unit=unit.label, opening=opening.name), unit.name))
        elif unit.row == "floor" and unit.spec.worktop_thickness:
            top = unit.z[0] + unit.spec.height + unit.spec.worktop_thickness
            if top + WINDOW_SILL_CLEARANCE > low:
                findings.append(Finding("window_sill", tr(
                    "The worktop on '{unit}' ({top} mm) is too close to the sill of {opening} ({sill} mm): the window "
                    "cannot open; keep the sill at least {clearance} mm above the worktop.", unit=unit.label,
                    top=f"{round(top):g}", opening=opening.name, sill=f"{low:g}",
                    clearance=f"{WINDOW_SILL_CLEARANCE:g}"), unit.name))
    elif opening.kind == "door":
        swing = room.door_swing(opening)
        if opening.swing == "in" and unit.z[0] < high:
            if max(overlap(p, swing) for p in unit.polygons) > TOLERANCE:
                findings.append(Finding("door_swing", tr(
                    "'{unit}' stands where {opening} opens: move it out of the door's way or let the door open "
                    "outwards.", unit=unit.label, opening=opening.name), unit.name))
            elif unit.spec.door_leaves() and unit.row == "floor":
                reach = max(leaf.size[0] for leaf in unit.spec.door_leaves())
                spec = unit.spec
                front = -(spec.front_thickness if spec.has_fronts else 0.0)
                zone = rect_polygon(unit.model, (-spec.outer_left, spec.width + spec.outer_right, front - reach,
                                                 front))
                if overlap(zone, swing) > TOLERANCE:
                    findings.append(Finding("door_front", tr(
                        "The doors of '{unit}' and {opening} hit each other when both are open: leave more room "
                        "between them or hinge the room door on its other side.", unit=unit.label,
                        opening=opening.name), unit.name))
        a0, a1, o0, _ = _unit_span(frame, unit)
        start, end = opening.span()
        if min(a1, end) - max(a0, start) > TOLERANCE and o0 > -900 and unit.z[0] < high and \
                unit.attached is not None and unit.attached.wall == opening.wall:
            findings.append(Finding("door_blocked", tr(
                "'{unit}' stands in front of {opening}: move it beside the door.", unit=unit.label,
                opening=opening.name), unit.name))
    return findings


def _window_hob_checks(room: Room, units: list[_Unit]) -> list[Finding]:
    findings = []
    for unit, polygon, (low, high) in _hobs(units):
        for opening in room.openings:
            if opening.kind != "window":
                continue
            frame = room.frame(opening.wall)
            a0, a1, o0, o1 = _span(frame, polygon)
            start, end = opening.span()
            if min(a1, end) - max(a0, start) > TOLERANCE and o0 > -900:
                findings.append(Finding("hob_window", tr(
                    "The hob on '{unit}' is under {opening}: a draught can blow out a gas flame and curtains can "
                    "catch fire; move the hob away from the window.", unit=unit.label, opening=opening.name),
                    unit.name))
    return findings


def _along_on(frame: WallFrame, polygon: Polygon) -> tuple[float, float]:
    a0, a1, _, _ = _span(frame, polygon)
    return a0, a1


def _appliance_checks(room: Room | None, units: list[_Unit], types: list[ApplianceType]) -> list[Finding]:
    findings = []
    hobs = _hobs(units)
    frames = room.frames() if room is not None else []
    for unit, polygon, (low, high) in hobs:
        frame = frames[unit.attached.wall - 1] if unit.attached is not None else None
        if frame is not None:
            findings += _hob_sides(frame, unit, polygon, units)
        findings += _hood_check(unit, polygon, high, units, types)
    findings += _sink_dishwasher(units)
    findings += _fridge_hinges(room, units, types)
    findings += _corner_doors(room, units)
    findings += _fit_checks(units, types)
    return findings


def _hob_sides(frame: WallFrame, hob_unit: _Unit, polygon: Polygon, units: list[_Unit]) -> list[Finding]:
    findings = []
    h0, h1 = _along_on(frame, polygon)
    for unit in units:
        if unit is hob_unit or not unit.tall or not _near_wall(frame, unit, 900.0):
            continue
        a0, a1, _, _ = _unit_span(frame, unit)
        gap = _gap_between((h0, h1), (a0, a1))
        if gap < HOB_SIDE_CLEARANCE - TOLERANCE:
            fridge = any(a.kind == "fridge" for a in unit.appliances)
            values = {"unit": unit.label, "gap": f"{max(0, round(gap)):g}", "clearance": f"{HOB_SIDE_CLEARANCE:g}"}
            if fridge:
                text = tr("The hob is right next to the fridge in '{unit}' ({gap} mm): keep at least {clearance} mm, "
                          "one cabinet, between them.", **values)
            else:
                text = tr("The hob is only {gap} mm from the tall '{unit}': keep at least {clearance} mm; move the hob "
                          "or the tall unit.", **values)
            findings.append(Finding("hob_fridge" if fridge else "hob_side", text, hob_unit.name))
    for end, gap in (("start", h0), ("end", frame.length - h1)):
        if 0 <= gap < HOB_SIDE_CLEARANCE - TOLERANCE:
            findings.append(Finding("hob_wall", tr(
                "The hob is only {gap} mm from the wall: keep at least {clearance} mm so pans and the wall stay safe.",
                gap=f"{round(gap):g}", clearance=f"{HOB_SIDE_CLEARANCE:g}"), hob_unit.name))
    return findings


def _gas_hob(unit: _Unit, types: list[ApplianceType]) -> bool:
    """K+: the hob (or cooker) of a unit burns gas, as its catalogue entry says."""
    keys = [unit.spec.cutout_appliance] if unit.spec.cutout == "hob" else []
    keys += [a.key for a in unit.appliances if a.kind == "cooker"]
    return any((found := _type(types, key)) is not None and found.gas for key in keys)


def _type(types: list[ApplianceType], key: str) -> ApplianceType | None:
    return find_type(types, key) or find_type(DEFAULT_APPLIANCES, key) if key else None


def _hood_check(hob_unit: _Unit, polygon: Polygon, top: float, units: list[_Unit],
                types: list[ApplianceType] = ()) -> list[Finding]:
    types = list(types)
    hoods = []
    for unit, appliance in _kind_units(units, ("hood",)):
        plan = _appliance_plan(unit, appliance)
        if overlap(plan, polygon) > TOLERANCE:
            hoods.append((unit, appliance, plan))
    if not hoods:
        return [Finding("hood_missing", tr("There is no cooker hood above the hob on '{unit}': put a 60 or 90 cm hood "
                                           "in the wall run above it.", unit=hob_unit.label), hob_unit.name)]
    findings = []
    gas = _gas_hob(hob_unit, types)
    for unit, appliance, plan in hoods:
        bottom = _appliance_z(unit, appliance)[0]
        found = _type(types, appliance.key)
        minimum = found.hood_height(gas) if found else (750.0 if gas else HOOD_ABOVE_HOB)
        if bottom - top < minimum - TOLERANCE:
            more = round(minimum - (bottom - top), 1)
            changes = _hood_changes(unit, more)
            if gas:
                message = tr("The hood is only {gap} mm above the gas hob: hang it at least {minimum} mm above, as its "
                             "datasheet asks.", gap=f"{round(bottom - top):g}", minimum=f"{minimum:g}")
            else:
                message = tr("The hood is only {gap} mm above the hob: hang it at least {minimum} mm above (750 mm "
                             "over gas).", gap=f"{round(bottom - top):g}", minimum=f"{minimum:g}")
            done = tr("The hood was hung {more} mm higher.", more=f"{more:g}")
            findings.append(Finding("hood_low", message, unit.name, changes, done if changes else ""))
        hob_width = max(_side_lengths(polygon))
        hood_width = max(_side_lengths(plan))
        if hood_width + TOLERANCE < hob_width:
            findings.append(Finding("hood_narrow", tr(
                "The hood ({hood} mm) is narrower than the hob ({hob} mm): choose a hood at least as wide.",
                hood=f"{round(hood_width):g}", hob=f"{round(hob_width):g}"), unit.name))
    return findings


def _hood_changes(unit: _Unit, more: float) -> tuple[Change, ...]:
    """A hood slot hung higher by `more`, its top (and the chimney's) where it was; () when it cannot."""
    spec = unit.spec
    if not spec.is_gap or spec.height - more < 120:
        return ()
    changes = [Change(unit.name, "height", round(spec.height - more, 1), rise=more)]
    if len(spec.appliance_size) == 3:
        width, height, depth = spec.appliance_size
        changes.append(Change(unit.name, "appliance_size", (width, round(max(height - more, 120.0), 1), depth)))
    return tuple(changes)


def _side_lengths(polygon: Polygon) -> list[float]:
    return [math.dist(polygon[i], polygon[(i + 1) % len(polygon)]) for i in range(len(polygon))]


def _sinks(units: list[_Unit]) -> list[tuple[_Unit, Polygon]]:
    result = []
    for unit in units:
        outline = unit.spec.cutout_outline()
        if outline is not None and unit.spec.cutout == "sink":
            result.append((unit, rect_polygon(unit.model, outline)))
    return result


def _sink_dishwasher(units: list[_Unit]) -> list[Finding]:
    sinks = _sinks(units)
    findings = []
    if not sinks:
        return findings
    for unit, appliance in _kind_units(units, ("dishwasher",)):
        plan = _appliance_plan(unit, appliance)
        distance = min(_plan_distance(plan, sink) for _, sink in sinks)
        if distance > SINK_DISHWASHER + TOLERANCE:
            findings.append(Finding("dishwasher_sink", tr(
                "The dishwasher in '{unit}' is {distance} mm from the sink: put it next to the sink, where its water "
                "and drain hoses reach.", unit=unit.label, distance=f"{round(distance):g}"), unit.name))
    return findings


def _fridge_hinges(room: Room | None, units: list[_Unit], types: list[ApplianceType]) -> list[Finding]:
    findings = []
    if room is None:
        return findings
    for unit, appliance in _kind_units(units, ("fridge",)):
        if unit.attached is None:
            continue
        spec = unit.spec
        hinge = spec.hinge_side if appliance.mount == "niche" else _gap_hinge(spec, types)
        if not hinge:
            continue
        frame = room.frame(unit.attached.wall)
        own = {unit.name}
        z = unit.z
        taken = [o for o in occupied(room, [u.model for u in units], frame.number, z, spec.depth + spec.front_thickness)
                 if o.name not in own]
        if hinge == "left":
            neighbour = max([o.end for o in taken if o.end <= unit.attached.offset + TOLERANCE] + [0.0])
            gap = unit.attached.offset - neighbour
        else:
            neighbour = min([o.start for o in taken if o.start >= unit.attached.end - TOLERANCE] + [frame.length])
            gap = neighbour - unit.attached.end
        blocked = [o for o in taken if o.what in ("wall", "obstacle") or _is_tall_name(units, o.name)]
        at_wall = (hinge == "left" and abs(neighbour) < TOLERANCE) or \
            (hinge == "right" and abs(neighbour - frame.length) < TOLERANCE) or \
            any(abs((o.end if hinge == "left" else o.start) - neighbour) < TOLERANCE for o in blocked)
        if at_wall and gap < FRIDGE_HINGE_CLEARANCE - TOLERANCE:
            findings.append(Finding("fridge_hinge", tr(
                "The fridge door of '{unit}' opens against the wall or a tall unit: leave at least {clearance} mm (a "
                "filler) on its hinge side, or hinge it on the other side.", unit=unit.label,
                clearance=f"{FRIDGE_HINGE_CLEARANCE:g}"), unit.name))
    return findings


def _gap_hinge(spec: Cabinet, types: list[ApplianceType]) -> str:
    found = find_type(types, spec.appliance) or find_type(DEFAULT_APPLIANCES, spec.appliance)
    return found.hinge if found else ""


def _is_tall_name(units: list[_Unit], name: str) -> bool:
    return any(u.name == name and u.tall for u in units)


def _corner_doors(room: Room | None, units: list[_Unit]) -> list[Finding]:
    """A drop-down door (dishwasher, oven, cooker) right in a corner hits the fronts of the other run."""
    findings = []
    if room is None:
        return findings
    for unit, appliance in _kind_units(units, ("dishwasher", "oven", "cooker")):
        if unit.attached is None or unit.row != "floor" or (appliance.kind == "oven" and unit.tall):
            continue
        frame = room.frame(unit.attached.wall)
        others = [u for u in units if u is not unit and u.row == "floor" and u.attached is not None
                  and u.attached.wall != unit.attached.wall]
        a0, a1, _, _ = _unit_span(frame, unit)
        for other in others:
            b0, b1, o0, o1 = _unit_span(frame, other)
            if o0 > -TOLERANCE or o1 < -(unit.spec.depth + 100):
                continue
            gap = _gap_between((a0, a1), (b0, b1))
            if -TOLERANCE < gap < CORNER_DOOR_CLEARANCE - TOLERANCE:
                findings.append(Finding("corner_door", tr(
                    "The {appliance} in '{unit}' is right in the corner: its door hits the fronts of '{other}' when it "
                    "opens; put a {clearance} mm filler or a cabinet between them.",
                    appliance=kind_name(appliance.kind).lower(), unit=unit.label, other=other.label,
                    clearance=f"{CORNER_DOOR_CLEARANCE:g}"), unit.name))
                break
    return findings


def _fit_checks(units: list[_Unit], types: list[ApplianceType]) -> list[Finding]:
    """The appliance against its niche or slot: sizes from the catalogue."""
    findings = []
    for unit in units:
        spec = unit.spec
        for appliance in unit.appliances:
            kind_text = kind_name(appliance.kind)
            found = find_type(types, appliance.key)
            if found is None:
                continue
            if appliance.mount == "niche":
                width = spec.width - 2 * spec.panel_thickness
                low, high = found.niche_width
                if not low - TOLERANCE <= width <= high + TOLERANCE:
                    target = round(low + 2 * spec.panel_thickness + (high - low) / 2)
                    findings.append(Finding("niche_width", tr(
                        "The {appliance} niche in '{unit}' is {width} mm wide; it needs {low}–{high} mm: make the "
                        "cabinet {target} mm wide.", appliance=kind_text.lower(), unit=unit.label,
                        width=f"{width:g}", low=f"{low:g}", high=f"{high:g}", target=f"{target:g}"), unit.name))
                level = appliance.local[5] - appliance.local[4]
                low, high = found.niche_height
                if not low - TOLERANCE <= level <= high + TOLERANCE:
                    findings.append(Finding("niche_height", tr(
                        "The {appliance} niche in '{unit}' is {height} mm high; it needs {low}–{high} mm.",
                        appliance=kind_text.lower(), unit=unit.label, height=f"{level:g}", low=f"{low:g}",
                        high=f"{high:g}"), unit.name))
                depth = spec.depth - (spec.back_thickness if spec.back_type == "surface" else 0.0)
                if depth + TOLERANCE < found.niche_depth:
                    findings.append(Finding("niche_depth", tr(
                        "The {appliance} needs a niche {need} mm deep with its air gap; '{unit}' gives {depth} mm: make "
                        "the cabinet deeper.", appliance=kind_text.lower(), need=f"{found.niche_depth:g}",
                        unit=unit.label, depth=f"{depth:g}"), unit.name))
            elif appliance.mount == "gap":
                if spec.width + TOLERANCE < found.slot_width:
                    findings.append(Finding("slot_width", tr(
                        "The {appliance} needs a {slot} mm wide slot; '{unit}' is {width} mm.",
                        appliance=kind_text.lower(), slot=f"{found.slot_width:g}", unit=unit.label,
                        width=f"{spec.width:g}"), unit.name))
                body = spec.appliance_body()[1]
                if found.under_counter and spec.worktop_thickness:
                    room_under = spec.height
                    if found.adjust and not found.adjust[0] - TOLERANCE <= room_under <= found.adjust[1] + TOLERANCE:
                        findings.append(Finding("slot_height", tr(
                            "The {appliance} fits under worktops {low}–{high} mm high; under '{unit}' there are "
                            "{height} mm: change the plinth or the cabinet height.", appliance=kind_text.lower(),
                            low=f"{found.adjust[0]:g}", high=f"{found.adjust[1]:g}", unit=unit.label,
                            height=f"{room_under:g}"), unit.name))
                    elif not found.adjust and body > room_under + TOLERANCE:
                        findings.append(Finding("slot_height", tr(
                            "The {appliance} is {body} mm high but there are only {height} mm under the worktop at "
                            "'{unit}': raise the cabinets by {more} mm, or use a model without its top lid.",
                            appliance=kind_text.lower(), body=f"{body:g}", height=f"{room_under:g}", unit=unit.label,
                            more=f"{round(body - room_under):g}"), unit.name))
    return findings


# --- K+: islands and peninsulas -----------------------------------------------------------------
@dataclass
class FreeRun:
    """Floor units standing side by side away from the walls: an island, or a peninsula joined to a run."""
    units: list
    rotation: float
    kind: str = "island"                  # "island" | "peninsula"
    joined: set = field(default_factory=set)       # names of the units of the run it is joined to
    wall: int = 0                         # the wall of that run

    @property
    def label(self) -> str:
        return self.units[0].label if len(self.units) == 1 else \
            tr("{first} … {last}", first=self.units[0].label, last=self.units[-1].label)

    @property
    def seating(self) -> bool:
        return any(u.spec.worktop_back_overhang >= SEATING_OVERHANG for u in self.units)


def _direction(rotation: float) -> tuple[Point, Point]:
    a = math.radians(rotation)
    return (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))


def _reach(unit: _Unit) -> list[Polygon]:
    """Where a unit takes room on the floor: its footprint and its worktop."""
    from .layout import worktop_outline
    polygons = list(unit.polygons)
    polygons += [rect_polygon(unit.model, (x0, x1, y0, y1)) for x0, x1, y0, y1, _ in worktop_outline(unit.spec)]
    return polygons


def free_runs(room: Room | None, models: Iterable[dict[str, Any]]) -> list[FreeRun]:
    """The islands and peninsulas: floor units not standing against a wall, in touching rows."""
    if room is None:
        return []
    units = _units(room, models)
    free = [u for u in units if u.row == "floor" and u.attached is None]
    runs: list[FreeRun] = []
    for unit in free:
        rotation = _placement(unit.model)[3] % 360
        d, n = _direction(rotation)
        start = to_plan(unit.model, -unit.spec.outer_left, 0.0)
        line = start[0] * n[0] + start[1] * n[1]
        placed = False
        for run in runs:
            other = run.units[0]
            if abs((run.rotation - rotation + 180) % 360 - 180) > 0.5:
                continue
            o_start = to_plan(other.model, -other.spec.outer_left, 0.0)
            if abs(o_start[0] * n[0] + o_start[1] * n[1] - line) > JOIN:
                continue
            if any(_plan_distance(p, q) <= JOIN for u in run.units for p in u.polygons for q in unit.polygons):
                run.units.append(unit)
                placed = True
                break
        if not placed:
            runs.append(FreeRun([unit], rotation))
    attached = [u for u in units if u.row == "floor" and u.attached is not None]
    for run in runs:
        d, _ = _direction(run.rotation)
        run.units.sort(key=lambda u: to_plan(u.model, 0.0, 0.0)[0] * d[0] + to_plan(u.model, 0.0, 0.0)[1] * d[1])
        for unit in attached:
            if any(_plan_distance(p, q) <= JOIN for u in run.units for p in u.polygons for q in unit.polygons):
                run.kind = "peninsula"
                run.wall = unit.attached.wall
        if run.kind == "peninsula":
            run.joined = {u.name for u in attached if u.attached.wall == run.wall}
    return runs


def run_end(room: Room, models: Iterable[dict[str, Any]], wall: int) -> tuple[_Unit | None, float]:
    """The last floor unit of the run on a wall (the one ending furthest along it) and where it ends."""
    units = [u for u in _units(room, models) if u.row == "floor" and u.attached and u.attached.wall == wall]
    if not units:
        return None, 0.0
    last = max(units, key=lambda u: u.attached.end)
    return last, last.attached.end


def run_front(room: Room, models: Iterable[dict[str, Any]], wall: int) -> float:
    """How far into the room the floor run on a wall reaches (its worktop's front edge), from the wall face."""
    frame = room.frame(wall)
    reach = 0.0
    for unit in _units(room, models):
        if unit.row != "floor" or unit.attached is None or unit.attached.wall != wall:
            continue
        for polygon in _reach(unit):
            _, _, o0, _ = _span(frame, polygon)
            reach = max(reach, -o0)
    return round(reach, 3)


def island_placements(room: Room, models: Iterable[dict[str, Any]], specs: list[Cabinet], wall: int = 1,
                      aisle: float = WORK_AISLE, start: float | None = None) -> list[dict[str, float]]:
    """Placements of an island facing the run on `wall`: its worktop's front edge `aisle` from the front of that
    run (or from the wall), centred on the run (or the wall) unless `start` gives the distance from the start
    of the wall to the island's end there. The units go from left to right as seen from the run."""
    models = list(models)
    frame = room.frame(wall)
    front = run_front(room, models, wall)
    length = sum(s.width + s.outer_left + s.outer_right for s in specs)
    if start is None:
        spans = [u.attached for u in _units(room, models) if u.row == "floor" and u.attached and
                 u.attached.wall == wall]
        low, high = (min(a.offset for a in spans), max(a.end for a in spans)) if spans else (0.0, frame.length)
        start = (low + high) / 2 - length / 2
        # Moved along the wall as far as needed to keep a walkway at the walls meeting this one.
        joined = room.joined(wall)
        first = WALKWAY + run_front(room, models, room.frames()[wall - 2].number) if joined[0] else 0.0
        last = frame.length - (WALKWAY + run_front(room, models, room.frames()[wall % len(room.walls)].number)
                               if joined[1] else 0.0)
        if last - first >= length:
            start = min(max(start, first), last - length)
    rotation = (frame.rotation + 180.0) % 360
    placements = []
    along = start + length                 # the island's own left end is at the far end along the wall
    for spec in specs:
        overhang = spec.front_thickness + spec.worktop_overhang if spec.worktop_thickness else \
            (spec.front_thickness if spec.has_fronts else 0.0)
        out = -(front + aisle + overhang)                     # the carcass front (local y = 0)
        x, y = frame.point(along - spec.outer_left, out)
        placements.append({"x": round(x, 6) + 0.0, "y": round(y, 6) + 0.0, "z": 0.0, "rotation": rotation})
        along -= spec.width + spec.outer_left + spec.outer_right
    return placements


def corner_anchor(model: dict[str, Any], spec: Cabinet) -> tuple[Point, float]:
    """Where a run turning at a corner unit with its corner on the right goes on (any angle): the point on the
    other run's back line and the other run's rotation (90° clockwise)."""
    rotation = _placement(model)[3]
    if spec.corner_type == "l_shape":
        end = spec.depth - spec.corner_width
    else:
        front = spec.front_thickness if spec.has_fronts and not spec.inset else 0.0
        end = -front - spec.corner_filler
    return to_plan(model, spec.width + spec.outer_right, end), (rotation - 90.0) % 360


def peninsula_placements(corner: dict[str, Any], specs: list[Cabinet]) -> list[dict[str, float]]:
    """Placements of the units of a peninsula after a corner unit (corner on the right) at the end of a run."""
    point, rotation = corner_anchor(corner, spec_of(corner))
    d, n = _direction(rotation)
    position = 0.0
    result = []
    for spec in specs:
        position += spec.outer_left
        x = point[0] + d[0] * position - n[0] * spec.outer_back
        y = point[1] + d[1] * position - n[1] * spec.outer_back
        result.append({"x": round(x, 6) + 0.0, "y": round(y, 6) + 0.0, "z": 0.0, "rotation": round(rotation, 9)})
        position += spec.width + spec.outer_right
    return result


def _nearest(a: list[Polygon], b: list[Polygon]) -> tuple[float, Point, Point]:
    """(distance, point on a, point on b) of two sets of convex polygons (0 when they touch or overlap)."""
    best = (math.inf, (0.0, 0.0), (0.0, 0.0))

    def closest(p: Point, s: Point, e: Point) -> Point:
        dx, dy = e[0] - s[0], e[1] - s[1]
        length = dx * dx + dy * dy
        t = 0.0 if length < 1e-12 else max(0.0, min(1.0, ((p[0] - s[0]) * dx + (p[1] - s[1]) * dy) / length))
        return s[0] + t * dx, s[1] + t * dy
    for p in a:
        for q in b:
            if overlap(p, q) > 0:
                return 0.0, p[0], q[0]
            for first, second, flip in ((p, q, False), (q, p, True)):
                for point in first:
                    for i, s in enumerate(second):
                        c = closest(point, s, second[(i + 1) % len(second)])
                        distance = math.dist(point, c)
                        if distance < best[0]:
                            best = (distance, c, point) if flip else (distance, point, c)
    return best


def _aisle_checks(room: Room, units: list[_Unit]) -> list[Finding]:
    """Walkways round islands and peninsulas: in front, past the ends, behind (and behind the seats)."""
    findings = []
    runs = free_runs(room, [u.model for u in units])
    for run in runs:
        own = {u.name for u in run.units}
        reach = [p for u in run.units for p in _reach(u)]
        d, n = _direction(run.rotation)
        spots = [x * d[0] + y * d[1] for polygon in reach for x, y in polygon]
        low, high = min(spots), max(spots)          # the run's own stretch: beyond it is past its ends
        others: list[tuple[str, list[Polygon], bool]] = []         # (name as said in a sentence, polygons, a wall)
        for unit in units:
            if unit.name in own or unit.name in run.joined or unit.row != "floor":
                continue
            others.append((f"'{unit.label}'", _reach(unit), False))
        for number in range(1, len(room.walls) + 1):
            if run.kind == "peninsula" and number == run.wall:
                continue
            others.append((tr("wall {number}", number=number), [room.outline(number)], True))
        for opening in room.openings:
            if opening.kind in ("column", "boxout"):
                others.append((opening.name, [room.opening_rect(opening)], False))
        nearest: dict[str, tuple[float, str]] = {}
        for name, polygons, wall in others:
            distance, p, q = _nearest(reach, polygons)
            if distance <= JOIN:
                if distance <= 0 and wall and any(overlap(a, b) > TOLERANCE for a in reach for b in polygons):
                    findings.append(Finding("island_wall", tr(
                        "'{unit}' stands in {wall}: move it into the room.", unit=run.label, wall=name),
                        run.units[0].name))
                continue
            v = (q[0] - p[0], q[1] - p[1])
            across = v[0] * n[0] + v[1] * n[1]
            spot = q[0] * d[0] + q[1] * d[1]
            side = ("back" if across > 0 else "front") if low - TOLERANCE <= spot <= high + TOLERANCE else "end"
            if side not in nearest or distance < nearest[side][0]:
                nearest[side] = (distance, name)
        for side, (distance, name) in sorted(nearest.items()):
            findings.extend(_aisle_finding(run, side, distance, name))
    return findings


def _aisle_finding(run: FreeRun, side: str, distance: float, other: str) -> list[Finding]:
    gap = f"{round(distance):g}"
    subject = run.units[0].name
    if side == "front":
        need = WORK_AISLE
        if distance >= need - TOLERANCE:
            return []
        more = round(need - distance, 1)
        changes = tuple(Change(u.name, "", 0.0, across=more) for u in run.units)
        if run.kind == "island":
            text = tr("Only {gap} mm between the island '{unit}' and {other}: a working aisle needs at least {need} mm "
                      "(1200 mm for two cooks); move the island {more} mm away.", gap=gap, unit=run.label,
                      other=other, need=f"{need:g}", more=f"{more:g}")
        else:
            text = tr("Only {gap} mm in front of the peninsula '{unit}' to {other}: a working aisle needs at least "
                      "{need} mm (1200 mm for two cooks); make the room wider there or the peninsula shorter.",
                      gap=gap, unit=run.label, other=other, need=f"{need:g}")
            changes = ()
        done = tr("The island was moved {more} mm away.", more=f"{more:g}") if changes else ""
        return [Finding("aisle_work", text, subject, changes, done)]
    if side == "back" and run.seating:
        need = SEATING_SPACE
        if distance >= need - TOLERANCE:
            return []
        return [Finding("aisle_seat", tr(
            "Behind the seats at '{unit}' there are only {gap} mm to {other}: leave at least {need} mm for the chairs "
            "(1100 mm to walk behind them).", unit=run.label, gap=gap, other=other, need=f"{need:g}"),
            subject)]
    need = WALKWAY
    if distance >= need - TOLERANCE:
        return []
    if side == "end":
        return [Finding("aisle_end", tr("Only {gap} mm to walk past the end of '{unit}' ({other}): leave at least "
                                        "{need} mm.", gap=gap, unit=run.label, other=other, need=f"{need:g}"),
                        subject)]
    return [Finding("aisle_walk", tr("Only {gap} mm behind '{unit}' to {other}: leave at least {need} mm to walk "
                                     "past.", gap=gap, unit=run.label, other=other, need=f"{need:g}"), subject)]


# --- K+: service points -----------------------------------------------------------------------------
def _marker_point(room: Room, opening: Opening) -> tuple[float, float, float]:
    frame = room.frame(opening.wall)
    x, y = frame.point(opening.position)
    return x, y, opening.elevation


def _box_distance(polygon: Polygon, z: tuple[float, float], point: tuple[float, float, float]) -> float:
    """Distance from a point to a convex prism (plan polygon, height range)."""
    plan = _point_distance(polygon, (point[0], point[1]))
    height = max(0.0, z[0] - point[2], point[2] - z[1])
    return math.hypot(plan, height)


def _point_distance(polygon: Polygon, point: Point) -> float:
    """Distance from a point to a convex polygon (0 inside)."""
    inside = True
    best = math.inf
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(polygon, polygon[1:] + polygon[:1]))
    for index, s in enumerate(polygon):
        e = polygon[(index + 1) % len(polygon)]
        dx, dy = e[0] - s[0], e[1] - s[1]
        cross = dx * (point[1] - s[1]) - dy * (point[0] - s[0])
        if (cross < 0) == (area > 0):
            inside = False
        length = dx * dx + dy * dy
        t = 0.0 if length < 1e-12 else max(0.0, min(1.0, ((point[0] - s[0]) * dx + (point[1] - s[1]) * dy) / length))
        best = min(best, math.hypot(point[0] - s[0] - t * dx, point[1] - s[1] - t * dy))
    return 0.0 if inside else best


def _service_users(units: list[_Unit], types: list[ApplianceType]) -> list[tuple[_Unit, str, Polygon, tuple, str]]:
    """(unit, kind, plan polygon, height range, label) of everything that needs a service point."""
    result = []
    for unit in units:
        z0 = _placement(unit.model)[2]
        spec = unit.spec
        outline = spec.cutout_outline()
        cutout_kinds = set()
        if outline is not None:
            kind = spec.cutout
            cutout_kinds.add(kind)
            footprint = unit.polygons[0]          # the cabinet under the sink: water and waste come out there
            label = kind_name(kind)
            if kind == "hob" and _gas_hob(unit, types):
                result.append((unit, "gas_hob", rect_polygon(unit.model, outline), (z0, z0 + spec.height), label))
            else:
                result.append((unit, kind, footprint if kind == "sink" else rect_polygon(unit.model, outline),
                               (z0, z0 + spec.height + spec.worktop_thickness), label))
        for appliance in unit.appliances:
            if appliance.mount == "cutout" and appliance.kind in cutout_kinds:
                continue
            kind = appliance.kind
            if kind == "cooker" and _gas_hob(unit, types):
                kind = "gas_cooker"
            result.append((unit, kind, _appliance_plan(unit, appliance), _appliance_z(unit, appliance),
                           kind_name(appliance.kind)))
    return result


def _service_checks(room: Room, units: list[_Unit], types: list[ApplianceType]) -> list[Finding]:
    """Appliances against the water, waste, gas and power points marked in the room (only once some are)."""
    markers = [o for o in room.openings if o.is_marker]
    if not markers:
        return []
    points = {kind: [(o, _marker_point(room, o)) for o in markers if o.kind == kind] for kind in MARKER_KINDS}
    findings = []
    for unit, kind, polygon, z, label in _service_users(units, types):
        needs = SERVICE_NEEDS.get(kind, ())
        if kind in ("gas_hob", "gas_cooker"):
            needs = ("gas", "socket") if kind == "gas_cooker" else ("gas",)
        for need in needs:
            reach = {"water": SINK_REACH if kind == "sink" else HOSE_REACH,
                     "waste": SINK_REACH if kind == "sink" else HOSE_REACH,
                     "gas": GAS_REACH}.get(need, CABLE_REACH)
            found = [(_box_distance(polygon, z, point), o) for o, point in points[need]]
            distance = min((d for d, _ in found), default=math.inf)
            if distance <= reach + TOLERANCE:
                continue
            values = dict(appliance=label.lower(), unit=unit.label, reach=f"{reach:g}", point=_service_name(need))
            if found:
                values["distance"] = f"{round(distance):g}"
                text = tr("The {appliance} in '{unit}' is {distance} mm from the nearest {point}; it needs one within "
                          "{reach} mm: move it closer, or have the {point} moved.", **values)
            else:
                text = tr("The {appliance} in '{unit}' needs a {point} within {reach} mm, but none is marked: mark where "
                          "it comes out of the wall (step 3), or plan one.", **values)
            findings.append(Finding(f"service_{need}", text, unit.name))
    for opening, point in points["socket"]:
        for unit, kind, polygon, z, label in _service_users(units, types):
            if kind not in ("sink", "hob", "gas_hob"):
                continue
            if kind == "sink":
                polygon = rect_polygon(unit.model, unit.spec.cutout_outline())
            plan = _point_distance(polygon, (point[0], point[1]))
            top = z[1] if kind != "gas_hob" else _placement(unit.model)[2] + unit.spec.height + \
                unit.spec.worktop_thickness
            if plan < SOCKET_WET - TOLERANCE and top - 50 <= point[2] <= top + 1200:
                findings.append(Finding("service_socket_wet", tr(
                    "{socket} is only {distance} mm beside the {appliance} in '{unit}': keep sockets at least {need} mm "
                    "away from water and heat.", socket=opening.name, distance=f"{round(plan):g}",
                    appliance=label.lower(), unit=unit.label, need=f"{SOCKET_WET:g}"), unit.name))
    return findings


def _service_name(kind: str) -> str:
    return {"water": tr("water point"), "waste": tr("waste pipe"), "gas": tr("gas point"),
            "socket": tr("socket")}[kind]


# --- K+: chimney hoods against the ceiling ------------------------------------------------------------
def _chimney_checks(room: Room, units: list[_Unit], types: list[ApplianceType]) -> list[Finding]:
    """A chimney hood reaches from its underside to the ceiling: within the heights its chimney cover allows."""
    findings = []
    for unit, appliance in _kind_units(units, ("hood",)):
        found = _type(types, appliance.key)
        if found is None or not found.chimney or appliance.mount != "gap":
            continue
        frame = room.frame(unit.attached.wall) if unit.attached else None
        ceiling = frame.height if frame else room.height
        bottom = _appliance_z(unit, appliance)[0]
        need = ceiling - bottom
        shortest, longest = found.chimney
        if need > longest + TOLERANCE:
            findings.append(Finding("hood_chimney_short", tr(
                "The hood in '{unit}' reaches {longest} mm high with its chimney, but up to the ceiling there are "
                "{need} mm: order the chimney extension, or end the chimney at a shelf.", unit=unit.label,
                longest=f"{longest:g}", need=f"{round(need):g}"), unit.name))
        elif need < shortest - TOLERANCE:
            findings.append(Finding("hood_chimney_long", tr(
                "The hood in '{unit}' is at least {shortest} mm high with its chimney, but under the ceiling there "
                "are only {need} mm: hang the hood lower (if the hob allows) or choose a hood for low ceilings.",
                unit=unit.label, shortest=f"{shortest:g}", need=f"{round(need):g}"), unit.name))
    return findings


# --- K+: room for an island or a peninsula (the panel's boxes stop at what fits) --------------------------
def room_depth(room: Room, wall: int, along: float) -> float:
    """Free distance from a point of a wall's inner face straight into the room to the next wall (inf: open)."""
    frame = room.frame(wall)
    start = frame.point(along)
    nx, ny = frame.outward
    d = (-nx, -ny)
    best = math.inf
    for other in room.frames():
        if other.number == wall:
            continue
        s, e = other.start, other.end
        ex, ey = e[0] - s[0], e[1] - s[1]
        cross = d[0] * ey - d[1] * ex
        if abs(cross) < 1e-9:
            continue
        t = ((s[0] - start[0]) * ey - (s[1] - start[1]) * ex) / cross
        u = ((s[0] - start[0]) * d[1] - (s[1] - start[1]) * d[0]) / cross
        if t > 1.0 and -1e-6 <= u <= 1 + 1e-6:
            best = min(best, t)
    return best


def island_room(room: Room, models: Iterable[dict[str, Any]], wall: int, depth: float, seating: bool
                ) -> tuple[float, float]:
    """(longest island, widest aisle) that leave the walkways open in front of a wall; (0, 0) when none fits.

    ``depth`` is the island's own depth (worktop front edge to its back edge)."""
    models = list(models)
    frame = room.frame(wall)
    joined = room.joined(wall)
    length = frame.length - WALKWAY * (int(joined[0]) + int(joined[1]))
    front = run_front(room, models, wall)
    free = room_depth(room, wall, frame.length / 2)
    if math.isinf(free):
        aisle = 3000.0
    else:
        aisle = free - front - depth - (SEATING_SPACE if seating else WALKWAY)
    if aisle < WALKWAY or length < 900:
        return 0.0, 0.0
    return round(length, 1), round(min(aisle, 3000.0), 1)


def peninsula_room(room: Room, models: Iterable[dict[str, Any]], wall: int, corner: float) -> float:
    """Longest peninsula off the end of the run on a wall (``corner``: the corner cabinet's width), keeping a
    walkway past its free end; 0 when none fits."""
    models = list(models)
    _, end = run_end(room, models, wall)
    frame = room.frame(wall)
    if end + corner > frame.length + TOLERANCE:
        return 0.0
    free = room_depth(room, wall, min(end + corner, frame.length - 1.0))
    if math.isinf(free):
        return 4800.0
    # The peninsula starts in front of the corner's filler and ends with a decor panel.
    length = free - run_front(room, models, wall) - WALKWAY - 50.0 - 18.0
    return round(length, 1) if length >= 900 else 0.0


def island_in_front(room: Room, models: Iterable[dict[str, Any]], wall: int) -> bool:
    """An island already stands in front of a wall (its fronts face that wall's run)."""
    frame = room.frame(wall)
    for run in free_runs(room, models):
        if run.kind != "island":
            continue
        _, n = _direction(run.rotation)
        if frame.outward[0] * n[0] + frame.outward[1] * n[1] < -0.99:
            return True
    return False
