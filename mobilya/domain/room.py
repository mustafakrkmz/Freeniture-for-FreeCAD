"""The room of a kitchen: walls, openings (windows, doors, columns, niches, box-outs) and service markers.

Pure Python, shared with FreeCAD 3.11. Plan coordinates are the project's (mm, Z up).

The walls form a chain walked clockwise seen from above: wall 1 starts at the room origin and runs
along +X, every next wall starts where the previous one ends, turned by its corner angle (90° by
default). The room lies on the right of each wall's direction of travel (for wall 1 towards −Y), the
wall's thickness on the left. Standing in the room and facing a wall, the wall's start is on your
left: openings and cabinets are measured from there. A cabinet standing against a wall has the
wall's direction as its rotation (its back, local +Y, towards the wall), so wall 1 matches the
cabinets' usual rotation 0 and a run turning at a corner on the right continues on wall 2.

A galley (two walls facing each other) is the second layout: wall 2 runs back along −X at the
galley's clear width in front of wall 1, both starting at the same end of the room.

Stage BP4: a room may have **sloped ceilings** (an attic, "çatı katı"): a slope starts on a wall's inner
face at the knee-wall height and rises into the room at its angle (or from two heights: the knee wall
and the height reached at a distance from it) until it meets the flat ceiling (the highest wall). The
walls are cut by it; nothing on a wall may reach above it.
"""
from dataclasses import asdict, dataclass, replace
import math
from typing import Any, Iterable

from mobilya.i18n import tr

LAYOUTS = ("chain", "galley")
SHAPES = ("single", "l", "u", "galley", "closed")
SHAPE_NAMES = {"single": "One wall", "l": "L-shaped", "u": "U-shaped", "galley": "Galley",
               "closed": "Four walls"}
SHAPE_HINTS = {"single": "One wall", "l": "L-shaped: two walls meeting in a corner",
               "u": "U-shaped: three walls", "galley": "Galley (two facing walls)",
               "closed": "Four walls: a closed room"}
SHAPE_WALLS = {"single": (3600.0,), "l": (3600.0, 2400.0), "u": (2400.0, 3600.0, 2400.0),
               "galley": (3600.0, 3600.0), "closed": (3600.0, 2400.0, 3600.0, 2400.0)}
MAX_WALLS = 4
WALL_LENGTH = (300.0, 20000.0)
WALL_THICKNESS = (50.0, 1000.0)
WALL_HEIGHT = (1500.0, 6000.0)
CORNER_ANGLE = (30.0, 330.0)
GALLEY_WIDTH = (600.0, 10000.0)
DEFAULT_WALL = dict(length=3600.0, thickness=200.0, height=2600.0, angle=90.0)
SLOPE_ANGLE = (5.0, 80.0)                     # degrees a sloped ceiling rises (stage BP4)
KNEE_HEIGHT = (0.0, 6000.0)                   # the knee wall under a slope

OPENING_KINDS = ("window", "door", "column", "niche", "boxout", "socket", "water", "waste", "gas")
OPENING_NAMES = {"window": "Window", "door": "Door", "column": "Column", "niche": "Wall niche",
                 "boxout": "Box-out", "socket": "Socket", "water": "Water", "waste": "Waste pipe",
                 "gas": "Gas"}
CUT_KINDS = ("window", "door", "niche")       # cut into the wall
SOLID_KINDS = ("column", "boxout")            # stand in front of the wall, into the room
MARKER_KINDS = ("socket", "water", "waste", "gas")
MARKER_SIZE = 80.0                            # a marker is drawn as a square of this size round its point
MARKER_DEPTH = 10.0
HINGE_SIDES = ("left", "right")
SWINGS = ("in", "out")
# What a new opening starts with (width, height, elevation, depth); the user changes only what differs.
OPENING_DEFAULTS = {
    "window": (1200.0, 1200.0, 1000.0, 0.0), "door": (900.0, 2100.0, 0.0, 0.0),
    "column": (400.0, 0.0, 0.0, 300.0), "niche": (600.0, 400.0, 1200.0, 100.0),
    "boxout": (300.0, 0.0, 0.0, 200.0), "socket": (MARKER_SIZE, MARKER_SIZE, 1100.0, 0.0),
    "water": (MARKER_SIZE, MARKER_SIZE, 500.0, 0.0), "waste": (MARKER_SIZE, MARKER_SIZE, 400.0, 0.0),
    "gas": (MARKER_SIZE, MARKER_SIZE, 600.0, 0.0),
}
TOLERANCE = 0.5


def shape_name(key: str) -> str:
    return tr(SHAPE_NAMES[key])


def opening_name(kind: str) -> str:
    return tr(OPENING_NAMES[kind])


def _number(name: str, value: object, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low - 1e-9 <= value <= high + 1e-9:
        raise ValueError(tr("{name} must be {low}–{high} mm.", name=name, low=f"{low:g}", high=f"{high:g}"))
    return float(value)


@dataclass(frozen=True)
class Wall:
    length: float = DEFAULT_WALL["length"]
    thickness: float = DEFAULT_WALL["thickness"]
    height: float = DEFAULT_WALL["height"]
    angle: float = DEFAULT_WALL["angle"]     # inside corner angle with the previous wall (ignored for wall 1)

    def __post_init__(self) -> None:
        object.__setattr__(self, "length", _number(tr("Wall length"), self.length, *WALL_LENGTH))
        object.__setattr__(self, "thickness", _number(tr("Wall thickness"), self.thickness, *WALL_THICKNESS))
        object.__setattr__(self, "height", _number(tr("Wall height"), self.height, *WALL_HEIGHT))
        if isinstance(self.angle, bool) or not isinstance(self.angle, (int, float)) or \
                not CORNER_ANGLE[0] <= self.angle <= CORNER_ANGLE[1] or abs(self.angle - 180) < 1:
            raise ValueError(tr("A corner angle must be {low}–{high}°, but not a straight 180°.",
                                low=f"{CORNER_ANGLE[0]:g}", high=f"{CORNER_ANGLE[1]:g}"))
        object.__setattr__(self, "angle", float(self.angle))


@dataclass(frozen=True)
class Slope:
    """Stage BP4: a sloped ceiling over wall ``wall``: it starts on the wall's inner face at ``knee`` mm and rises
    into the room at ``angle`` degrees until it meets the flat ceiling. Given by two heights instead, ``height`` is
    reached ``run`` mm from the wall (the angle follows)."""
    wall: int = 1
    knee: float = 1000.0
    angle: float = 45.0
    height: float = 0.0
    run: float = 0.0

    def __post_init__(self) -> None:
        if isinstance(self.wall, bool) or not isinstance(self.wall, int) or not 1 <= self.wall <= MAX_WALLS:
            raise ValueError(tr("A sloped ceiling stands on a wall: choose a wall."))
        object.__setattr__(self, "knee", _number(tr("Knee-wall height"), self.knee, *KNEE_HEIGHT))
        object.__setattr__(self, "run", _number(tr("Distance from the wall"), self.run, 0.0, 20000.0))
        object.__setattr__(self, "height", _number(tr("Height at that distance"), self.height, 0.0, 10000.0))
        if self.run > 0:
            if self.height <= self.knee:
                raise ValueError(tr("A sloped ceiling rises: the height at the distance must be more than the "
                                    "knee-wall height."))
            object.__setattr__(self, "angle", round(math.degrees(math.atan2(self.height - self.knee, self.run)), 9))
        else:
            object.__setattr__(self, "height", 0.0)
        if isinstance(self.angle, bool) or not isinstance(self.angle, (int, float)) or not math.isfinite(self.angle) \
                or not SLOPE_ANGLE[0] - 1e-9 <= self.angle <= SLOPE_ANGLE[1] + 1e-9:
            raise ValueError(tr("A sloped ceiling rises at {low}–{high}°.", low=f"{SLOPE_ANGLE[0]:g}",
                                high=f"{SLOPE_ANGLE[1]:g}"))
        object.__setattr__(self, "angle", float(self.angle))

    @property
    def role(self) -> str:
        return f"slope_{self.wall}"

    @property
    def name(self) -> str:
        return tr("Sloped ceiling {number}", number=self.wall)


@dataclass(frozen=True)
class Opening:
    """Something on a wall. `position` is measured from the wall's start (on your left, facing the wall).

    Windows, doors and niches are cut into the wall; columns and box-outs stand in front of it, `depth`
    into the room; markers (socket, water, waste, gas) are points: `position` and `elevation` are the
    marker's centre. `elevation` is the sill of a window and the bottom of a niche or a box-out.
    """
    id: int
    kind: str
    wall: int = 1
    position: float = 0.0
    width: float = 0.0
    height: float = 0.0          # 0 for a column = up to the ceiling
    elevation: float = 0.0
    depth: float = 0.0
    hinge: str = "left"          # door: the hinge side, seen from inside the room
    swing: str = "in"            # door: opens into the room or out of it

    def __post_init__(self) -> None:
        if self.kind not in OPENING_KINDS:
            raise ValueError(tr("Unknown opening type."))
        if isinstance(self.id, bool) or not isinstance(self.id, int) or self.id < 1:
            raise ValueError(tr("Unknown opening type."))
        if isinstance(self.wall, bool) or not isinstance(self.wall, int) or not 1 <= self.wall <= MAX_WALLS:
            raise ValueError(tr("{name}: choose a wall.", name=self.name))
        for attribute in ("position", "width", "height", "elevation", "depth"):
            value = getattr(self, attribute)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(tr("{name}: the sizes must be zero or positive millimetres.", name=self.name))
            object.__setattr__(self, attribute, float(value))
        if self.kind in MARKER_KINDS:
            object.__setattr__(self, "width", MARKER_SIZE)
            object.__setattr__(self, "height", MARKER_SIZE)
            object.__setattr__(self, "depth", 0.0)
        elif self.width < 50:
            raise ValueError(tr("{name}: the width must be at least 50 mm.", name=self.name))
        if self.kind in ("window", "door", "niche") and self.height < 50:
            raise ValueError(tr("{name}: the height must be at least 50 mm.", name=self.name))
        if self.kind in ("column", "boxout", "niche") and self.depth < 10:
            raise ValueError(tr("{name}: the depth must be at least 10 mm.", name=self.name))
        if self.kind == "door":
            object.__setattr__(self, "elevation", 0.0)
            if self.hinge not in HINGE_SIDES or self.swing not in SWINGS:
                raise ValueError(tr("{name}: choose the hinge side and the opening direction.", name=self.name))
        if self.kind == "column":
            object.__setattr__(self, "elevation", 0.0)

    @property
    def name(self) -> str:
        return tr("{kind} {number}", kind=opening_name(self.kind), number=self.id)

    @property
    def role(self) -> str:
        return f"opening_{self.id}"

    @property
    def is_marker(self) -> bool:
        return self.kind in MARKER_KINDS

    def span(self) -> tuple[float, float]:
        """(start, end) along the wall."""
        if self.is_marker:
            return self.position - MARKER_SIZE / 2, self.position + MARKER_SIZE / 2
        return self.position, self.position + self.width

    def z_range(self, wall_height: float) -> tuple[float, float]:
        if self.is_marker:
            return self.elevation - MARKER_SIZE / 2, self.elevation + MARKER_SIZE / 2
        if self.kind == "column" or (self.kind == "boxout" and not self.height):
            return self.elevation, wall_height
        return self.elevation, self.elevation + self.height


@dataclass(frozen=True)
class WallFrame:
    """Where a wall stands: its inner face from `start` along `angle` (degrees, anticlockwise from +X)."""
    number: int
    start: tuple[float, float]
    angle: float
    length: float
    thickness: float
    height: float

    @property
    def direction(self) -> tuple[float, float]:
        radians = math.radians(self.angle)
        return _clean(math.cos(radians)), _clean(math.sin(radians))

    @property
    def outward(self) -> tuple[float, float]:
        """Unit vector from the inner face into the wall (left of the direction of travel)."""
        dx, dy = self.direction
        return -dy + 0.0, dx

    @property
    def end(self) -> tuple[float, float]:
        return self.point(self.length)

    @property
    def rotation(self) -> float:
        """The rotation of a cabinet standing against this wall."""
        return round(self.angle % 360, 9) + 0.0

    def point(self, along: float, out: float = 0.0) -> tuple[float, float]:
        (dx, dy), (nx, ny) = self.direction, self.outward
        return (_clean(self.start[0] + along * dx + out * nx), _clean(self.start[1] + along * dy + out * ny))

    def local(self, x: float, y: float) -> tuple[float, float]:
        """(along, out) of a plan point: out < 0 is in the room."""
        (dx, dy), (nx, ny) = self.direction, self.outward
        rx, ry = x - self.start[0], y - self.start[1]
        return rx * dx + ry * dy, rx * nx + ry * ny


def _clean(value: float) -> float:
    rounded = round(value, 9)
    return 0.0 if rounded == 0 else rounded


def _intersection(p: tuple[float, float], d: tuple[float, float], q: tuple[float, float],
                  e: tuple[float, float]) -> tuple[float, float] | None:
    cross = d[0] * e[1] - d[1] * e[0]
    if abs(cross) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / cross
    return _clean(p[0] + t * d[0]), _clean(p[1] + t * d[1])


@dataclass(frozen=True)
class Room:
    walls: tuple[Wall, ...] = (Wall(),)
    layout: str = "chain"
    galley_width: float = 2400.0      # galley: clear width between the two walls
    origin: tuple[float, float] = (0.0, 0.0)
    openings: tuple[Opening, ...] = ()
    shape: str = "single"             # the preset the room was started from (shown to the user)
    slopes: tuple[Slope, ...] = ()    # stage BP4: sloped ceilings (an attic)

    def __post_init__(self) -> None:
        walls = tuple(w if isinstance(w, Wall) else Wall(**w) for w in self.walls)
        openings = tuple(o if isinstance(o, Opening) else Opening(**o) for o in self.openings)
        slopes = tuple(s if isinstance(s, Slope) else Slope(**s) for s in self.slopes)
        object.__setattr__(self, "walls", walls)
        object.__setattr__(self, "openings", openings)
        object.__setattr__(self, "slopes", tuple(sorted(slopes, key=lambda s: s.wall)))
        object.__setattr__(self, "origin", tuple(float(v) for v in self.origin))
        if self.layout not in LAYOUTS:
            raise ValueError(tr("The room layout must be a chain of walls or a galley."))
        if self.shape not in SHAPES:
            object.__setattr__(self, "shape", "single")
        if not 1 <= len(walls) <= MAX_WALLS:
            raise ValueError(tr("A room has 1–{maximum} walls.", maximum=MAX_WALLS))
        if self.layout == "galley":
            if len(walls) != 2:
                raise ValueError(tr("A galley kitchen has two walls facing each other."))
            object.__setattr__(self, "galley_width", _number(tr("Galley width"), self.galley_width, *GALLEY_WIDTH))
        if len(self.origin) != 2 or not all(math.isfinite(v) and abs(v) <= 100000 for v in self.origin):
            raise ValueError(tr("The room position must be within ±100 m."))
        ids = [o.id for o in openings]
        if len(set(ids)) != len(ids):
            raise ValueError(tr("Two openings have the same number."))
        for opening in openings:
            self._check_opening(opening)
        self._check_slopes()

    def _check_slopes(self) -> None:
        """Stage BP4: one slope per wall, starting under the flat ceiling; nothing on a wall above a slope."""
        if not self.slopes:
            return
        if len({s.wall for s in self.slopes}) != len(self.slopes):
            raise ValueError(tr("A wall has one sloped ceiling at most."))
        for slope in self.slopes:
            if slope.wall > len(self.walls):
                raise ValueError(tr("Sloped ceiling {number}: wall {number} does not exist.", number=slope.wall))
            if slope.knee >= self.height - 1e-6:
                raise ValueError(tr("Sloped ceiling {number}: the knee wall ({knee} mm) must be lower than the ceiling "
                                    "({height} mm).", number=slope.wall, knee=f"{slope.knee:g}",
                                    height=f"{self.height:g}"))
        for opening in self.openings:
            frame = self.frame(opening.wall)
            start, end = opening.span()
            top = opening.z_range(frame.height)[1]
            if opening.kind == "column" or (opening.kind == "boxout" and not opening.height):
                continue                  # up to the ceiling: cut by the slope with the wall
            for along in (start, end):
                x, y = frame.point(along)
                ceiling = self.ceiling_at(x, y)
                if top > ceiling + TOLERANCE:
                    raise ValueError(tr("{name} reaches above the sloped ceiling: the ceiling is {height} mm high "
                                        "there.", name=opening.name, height=f"{round(ceiling):g}"))

    def _check_opening(self, opening: Opening) -> None:
        if opening.wall > len(self.walls):
            raise ValueError(tr("{name}: wall {wall} does not exist.", name=opening.name, wall=opening.wall))
        wall = self.walls[opening.wall - 1]
        start, end = opening.span()
        if start < -1e-6 or end > wall.length + 1e-6:
            raise ValueError(tr("{name} does not fit on wall {wall}: it must stay within its {length} mm.",
                                name=opening.name, wall=opening.wall, length=f"{wall.length:g}"))
        low, high = opening.z_range(wall.height)
        if low < -1e-6 or high > wall.height + 1e-6:
            raise ValueError(tr("{name} is higher than the wall ({height} mm).", name=opening.name,
                                height=f"{wall.height:g}"))
        if opening.kind == "niche" and opening.depth >= wall.thickness:
            raise ValueError(tr("{name}: a niche must be shallower than the wall ({thickness} mm).",
                                name=opening.name, thickness=f"{wall.thickness:g}"))

    # --- geometry ------------------------------------------------------------------------
    def frames(self) -> list[WallFrame]:
        frames = []
        if self.layout == "galley":
            first, second = self.walls
            frames.append(WallFrame(1, self.origin, 0.0, first.length, first.thickness, first.height))
            start = (self.origin[0] + second.length, self.origin[1] - self.galley_width)
            frames.append(WallFrame(2, (_clean(start[0]), _clean(start[1])), 180.0, second.length,
                                    second.thickness, second.height))
            return frames
        point, angle = self.origin, 0.0
        for number, wall in enumerate(self.walls, 1):
            if number > 1:
                angle = (angle - (180.0 - wall.angle)) % 360
            frame = WallFrame(number, point, round(angle, 9), wall.length, wall.thickness, wall.height)
            frames.append(frame)
            point = frame.end
        return frames

    def frame(self, number: int) -> WallFrame:
        return self.frames()[number - 1]

    def joined(self, number: int) -> tuple[bool, bool]:
        """Whether wall `number` meets another wall at its start / its end."""
        if self.layout == "galley":
            return False, False
        count = len(self.walls)
        closed = count > 2 and self._closes()
        start = number > 1 or closed
        end = number < count or closed
        return start, end

    def _closes(self) -> bool:
        frames = self.frames()
        last, first = frames[-1].end, frames[0].start
        return math.dist(last, first) < 1.0

    def outline(self, number: int) -> list[tuple[float, float]]:
        """The wall's plan polygon (inner start, inner end, outer end, outer start), mitred at corners."""
        frames = self.frames()
        frame = frames[number - 1]
        join_start, join_end = self.joined(number)
        outer_start = frame.point(0.0, frame.thickness)
        outer_end = frame.point(frame.length, frame.thickness)
        if join_end:
            other = frames[number % len(frames)]
            meet = _intersection(outer_end, frame.direction, other.point(0.0, other.thickness), other.direction)
            outer_end = meet or outer_end
        if join_start:
            other = frames[number - 2]
            meet = _intersection(outer_start, frame.direction, other.point(other.length, other.thickness),
                                 other.direction)
            outer_start = meet or outer_start
        return [frame.start, frame.end, outer_end, outer_start]

    def opening(self, opening_id: int) -> Opening:
        return next(o for o in self.openings if o.id == opening_id)

    def on_wall(self, number: int, kinds: Iterable[str] = OPENING_KINDS) -> list[Opening]:
        kinds = set(kinds)
        return [o for o in self.openings if o.wall == number and o.kind in kinds]

    def next_opening_id(self) -> int:
        return max((o.id for o in self.openings), default=0) + 1

    def with_opening(self, opening: Opening) -> "Room":
        others = [o for o in self.openings if o.id != opening.id]
        return replace(self, openings=tuple(sorted([*others, opening], key=lambda o: o.id)))

    def without_opening(self, opening_id: int) -> "Room":
        return replace(self, openings=tuple(o for o in self.openings if o.id != opening_id))

    def opening_rect(self, opening: Opening) -> list[tuple[float, float]]:
        """Plan polygon of a column/box-out (into the room) or of a cut opening (through the wall)."""
        frame = self.frame(opening.wall)
        start, end = opening.span()
        if opening.kind in SOLID_KINDS:
            near, far = -opening.depth, 0.0
        elif opening.kind == "niche":
            near, far = 0.0, opening.depth
        elif opening.is_marker:
            near, far = -MARKER_DEPTH, 0.0
        else:
            near, far = 0.0, frame.thickness
        return [frame.point(start, near), frame.point(end, near), frame.point(end, far), frame.point(start, far)]

    def door_swing(self, opening: Opening, steps: int = 12) -> list[tuple[float, float]]:
        """Plan polygon of the area a door leaf sweeps (a quarter circle on the side it opens to)."""
        frame = self.frame(opening.wall)
        start, end = opening.span()
        hinge_along = start if opening.hinge == "left" else end
        free_along = end if opening.hinge == "left" else start
        side = -1.0 if opening.swing == "in" else 1.0     # into the room: out < 0
        face = 0.0 if opening.swing == "in" else frame.thickness
        radius = opening.width
        points = [frame.point(hinge_along, face)]
        for step in range(steps + 1):
            a = math.pi / 2 * step / steps
            along = hinge_along + (free_along - hinge_along) * math.cos(a)
            out = face + side * radius * math.sin(a)
            points.append(frame.point(along, out))
        return points

    def extent(self) -> tuple[float, float, float, float]:
        """(x_min, x_max, y_min, y_max) of every wall."""
        points = [p for n in range(1, len(self.walls) + 1) for p in self.outline(n)]
        return (min(p[0] for p in points), max(p[0] for p in points),
                min(p[1] for p in points), max(p[1] for p in points))

    @property
    def height(self) -> float:
        return max(w.height for w in self.walls)

    # --- sloped ceilings (stage BP4) -------------------------------------------------------
    def slope_plane(self, slope: Slope) -> tuple[tuple[float, float, float], float]:
        """(normal, offset) of a slope in the world: the points ``p`` with ``normal · p > offset`` lie above it (the
        normal points up and back over the wall it stands on)."""
        frame = self.frame(slope.wall)
        a = math.radians(slope.angle)
        ox, oy = frame.outward
        normal = (_clean(math.sin(a) * ox), _clean(math.sin(a) * oy), _clean(math.cos(a)))
        x, y = frame.start
        return normal, normal[0] * x + normal[1] * y + normal[2] * slope.knee

    def slope_at(self, slope: Slope, x: float, y: float) -> float:
        """The height of the slope's plane above a plan point."""
        normal, offset = self.slope_plane(slope)
        return (offset - normal[0] * x - normal[1] * y) / normal[2]

    def ceiling_at(self, x: float, y: float) -> float:
        """The ceiling over a plan point: the flat ceiling or a slope under it."""
        return min([self.height] + [self.slope_at(slope, x, y) for slope in self.slopes])

    def slope_reach(self, slope: Slope) -> float:
        """How far into the room the slope runs before it meets the flat ceiling (mm, in plan)."""
        return (self.height - slope.knee) / math.tan(math.radians(slope.angle))

    # --- storage -------------------------------------------------------------------------
    def to_json(self) -> dict[str, Any]:
        data = asdict(self)
        data["origin"] = list(self.origin)
        if not self.slopes:
            del data["slopes"]            # rooms without a slope keep the form they had before stage BP4
        return data

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Room":
        """A stored room; missing keys (an older or hand-written file) take the defaults."""
        try:
            walls = tuple(Wall(**{k: v for k, v in w.items() if k in Wall.__dataclass_fields__})
                          for w in data.get("walls", [{}]))
            openings = tuple(Opening(**{k: v for k, v in o.items() if k in Opening.__dataclass_fields__})
                             for o in data.get("openings", []))
            slopes = tuple(Slope(**{k: v for k, v in s.items() if k in Slope.__dataclass_fields__})
                           for s in data.get("slopes", []) or [])
            return cls(walls=walls, layout=str(data.get("layout", "chain")),
                       galley_width=float(data.get("galley_width", 2400.0)),
                       origin=tuple(data.get("origin", (0.0, 0.0))), openings=openings,
                       shape=str(data.get("shape", "single")), slopes=slopes)
        except (TypeError, AttributeError, KeyError) as exc:
            raise ValueError(tr("The room data could not be read.")) from exc


def preset(shape: str, lengths: Iterable[float] | None = None, thickness: float = DEFAULT_WALL["thickness"],
           height: float = DEFAULT_WALL["height"], galley_width: float = 2400.0,
           origin: tuple[float, float] = (0.0, 0.0)) -> Room:
    """A room from a shape preset; only the wall lengths are asked for."""
    if shape not in SHAPES:
        raise ValueError(tr("Unknown room shape."))
    defaults = SHAPE_WALLS[shape]
    lengths = list(lengths or defaults)[:len(defaults)]
    lengths += list(defaults[len(lengths):])
    walls = tuple(Wall(length, thickness, height) for length in lengths)
    return Room(walls, "galley" if shape == "galley" else "chain", galley_width, origin, (), shape)


def new_opening(room: Room, kind: str, wall: int = 1, **values: Any) -> Opening:
    """An opening with sensible defaults, centred on the wall unless a position is given."""
    width, height, elevation, depth = OPENING_DEFAULTS[kind]
    length = room.walls[wall - 1].length
    width = min(float(values.pop("width", width)), length)
    if kind in MARKER_KINDS:
        position = values.pop("position", length / 2)
    else:
        position = values.pop("position", max(0.0, (length - width) / 2))
    return Opening(room.next_opening_id(), kind, wall, float(position), width,
                   float(values.pop("height", height)), float(values.pop("elevation", elevation)),
                   float(values.pop("depth", depth)), **values)


def segment_overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    return min(a[1], b[1]) - max(a[0], b[0])


__all__ = ["CUT_KINDS", "HINGE_SIDES", "LAYOUTS", "MARKER_KINDS", "OPENING_KINDS", "Opening", "Room", "SHAPES",
           "SOLID_KINDS", "SWINGS", "Slope", "Wall", "WallFrame", "new_opening", "opening_name", "preset", "shape_name",
           "segment_overlap"]
