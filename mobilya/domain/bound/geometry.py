"""Frames, faces and linear expressions of the bound parts (stage BP1). Pure Python: no FreeCAD, no Qt.

Every object Freeniture builds stands in a *frame*: a cabinet in its own (its ``Placement``: an origin and a turn about
the vertical axis), a wall in the wall's frame (X along the wall from its start, Y into the wall, Z up), a bound part
in the frame of the first object it is bound to (its *host*). A part of such an object is an axis-parallel box in that
frame, so each of its six faces is a plane ``axis = coordinate`` of the frame with a normal along ±axis. Seen from
another frame (a host turned to it) such a face may stand at an angle: stage BP4's ``Slant``.

A bound part's sizes and position are *linear* in the coordinates of the faces it is bound to (and its gaps,
thickness, step): ``Lin`` carries such a value together with the FreeCAD expression that computes it, so the same
solution drives the native model (``Placement.Base.x`` = ``Left.Placement.Base.x + Left.Length + Gap``) and the
numbers the lists and checks use. A term is a native property path (``Cabinet001.Placement.Base.x``); a value that
cannot be followed natively (a wall from the room's JSON, a face whose part is gone) is a constant.
"""
from dataclasses import dataclass, field
import math
from typing import Iterable

AXES = ("x", "y", "z")
SIDES = ("+x", "-x", "+y", "-y", "+z", "-z")
SIZE_PROPERTIES = ("Length", "Width", "Height")      # Part::Box sizes along the frame's x, y, z
TOLERANCE = 1e-6                                     # mm: two planes closer than this are the same plane
PARALLEL = 1e-6                                      # |sin| of the angle under which two directions are parallel
DIGITS = 12                                          # decimals written into an expression


def side_axis(side: str) -> int:
    return AXES.index(side[1])


def side_sign(side: str) -> int:
    return 1 if side[0] == "+" else -1


def side_of(axis: int, sign: int) -> str:
    return ("+" if sign > 0 else "-") + AXES[axis]


def _clean(value: float, digits: int = DIGITS) -> float:
    rounded = round(value, digits)
    return 0.0 if rounded == 0 else rounded


def _number(value: float) -> str:
    """A number as FreeCAD's expression parser reads it (no exponent, no trailing zeros)."""
    text = f"{_clean(value):.{DIGITS}f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


@dataclass(frozen=True)
class Frame:
    """An origin (mm) and a turn ``angle`` (degrees, anticlockwise seen from above) about the vertical axis.

    Stage BP4: ``tilt`` (degrees) turns the frame further about its own x axis (the y axis towards +z for a
    positive tilt): the frame of a sloped ceiling. Every object Freeniture builds stands untilted (tilt 0), and then
    every computation is exactly the one of stage BP1."""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    angle: float = 0.0
    tilt: float = 0.0

    @property
    def origin(self) -> tuple[float, float, float]:
        return (self.x, self.y, self.z)

    @property
    def tilted(self) -> bool:
        return abs(self.tilt) > 1e-12

    def axis(self, index: int) -> tuple[float, float, float]:
        """The world direction of the frame's axis ``index`` (0 x, 1 y, 2 z)."""
        radians = math.radians(self.angle)
        c, s = _clean(math.cos(radians), 15), _clean(math.sin(radians), 15)
        if not self.tilted:
            return ((c, s, 0.0), (-s, c, 0.0), (0.0, 0.0, 1.0))[index]
        tilt = math.radians(self.tilt)
        ct, st = _clean(math.cos(tilt), 15), _clean(math.sin(tilt), 15)
        return ((c, s, 0.0), (-s * ct, c * ct, st), (s * st, -c * st, ct))[index]

    def world(self, point: Iterable[float]) -> tuple[float, float, float]:
        u, v, w = point
        ax, ay = self.axis(0), self.axis(1)
        if self.tilted:
            az = self.axis(2)
            return tuple(o + u * ax[i] + v * ay[i] + w * az[i] for i, o in enumerate(self.origin))
        return (self.x + u * ax[0] + v * ay[0], self.y + u * ax[1] + v * ay[1], self.z + w)

    def direction(self, vector: Iterable[float]) -> tuple[float, float, float]:
        """A direction given in the frame, in the world."""
        u, v, w = vector
        ax, ay = self.axis(0), self.axis(1)
        if self.tilted:
            az = self.axis(2)
            return tuple(u * ax[i] + v * ay[i] + w * az[i] for i in range(3))
        return (u * ax[0] + v * ay[0], u * ax[1] + v * ay[1], w)

    def local(self, point: Iterable[float]) -> tuple[float, float, float]:
        px, py, pz = point
        dx, dy = px - self.x, py - self.y
        ax, ay = self.axis(0), self.axis(1)
        if self.tilted:
            d = (dx, dy, pz - self.z)
            return tuple(dot(d, self.axis(i)) for i in range(3))
        return (dx * ax[0] + dy * ax[1], dx * ay[0] + dy * ay[1], pz - self.z)

    def local_direction(self, vector: Iterable[float]) -> tuple[float, float, float]:
        vx, vy, vz = vector
        ax, ay = self.axis(0), self.axis(1)
        if self.tilted:
            return tuple(dot((vx, vy, vz), self.axis(i)) for i in range(3))
        return (vx * ax[0] + vy * ax[1], vx * ay[0] + vy * ay[1], vz)

    def to_json(self) -> dict[str, float]:
        data = {"x": self.x, "y": self.y, "z": self.z, "angle": self.angle}
        if self.tilted:
            data["tilt"] = self.tilt
        return data

    @classmethod
    def from_json(cls, data: dict | None) -> "Frame":
        data = data or {}
        return cls(*(float(data.get(key, 0.0)) for key in ("x", "y", "z", "angle", "tilt")))

    @classmethod
    def of_placement(cls, placement: dict | None) -> "Frame":
        """The frame of an inspected object (``{"x", "y", "z", "rotation"}``)."""
        placement = placement or {}
        return cls(float(placement.get("x", 0.0)), float(placement.get("y", 0.0)), float(placement.get("z", 0.0)),
                   float(placement.get("rotation", placement.get("angle", 0.0))))


@dataclass(frozen=True)
class Lin:
    """A value and the linear FreeCAD expression that computes it: Σ coefficient × native term + constant (mm)."""
    value: float
    terms: tuple[tuple[str, float], ...] = ()
    const: float = 0.0

    @classmethod
    def constant(cls, value: float) -> "Lin":
        return cls(float(value), (), float(value))

    @classmethod
    def native(cls, path: str, value: float) -> "Lin":
        """A native property (``Left001.Length``) with its present value."""
        return cls(float(value), ((path, 1.0),), 0.0) if path else cls.constant(value)

    def __add__(self, other: "Lin | float") -> "Lin":
        if not isinstance(other, Lin):
            other = Lin.constant(other)
        merged: dict[str, float] = dict(self.terms)
        for path, coefficient in other.terms:
            merged[path] = merged.get(path, 0.0) + coefficient
        terms = tuple((path, c) for path, c in merged.items() if abs(c) > 1e-12)
        return Lin(self.value + other.value, terms, self.const + other.const)

    def __radd__(self, other: float) -> "Lin":
        return self + other

    def __neg__(self) -> "Lin":
        return self.scale(-1.0)

    def __sub__(self, other: "Lin | float") -> "Lin":
        if not isinstance(other, Lin):
            other = Lin.constant(other)
        return self + other.scale(-1.0)

    def scale(self, factor: float) -> "Lin":
        terms = tuple((path, c * factor) for path, c in self.terms if abs(c * factor) > 1e-12)
        return Lin(self.value * factor, terms, self.const * factor)

    def frozen(self) -> "Lin":
        """The same value as a constant (a face whose part is gone keeps its last place)."""
        return Lin.constant(self.value)

    @property
    def is_native(self) -> bool:
        return bool(self.terms)

    def paths(self) -> set[str]:
        return {path for path, _ in self.terms}

    def expression(self) -> str | None:
        """The FreeCAD expression (lengths in mm), or None for a plain constant."""
        if not self.terms:
            return None
        bits: list[str] = []
        for path, coefficient in self.terms:
            c = _clean(coefficient)
            if c == 0:
                continue
            sign = "-" if c < 0 else "+"
            magnitude = abs(c)
            text = path if magnitude == 1 else f"{_number(magnitude)} * {path}"
            bits.append(f"{sign} {text}")
        if not bits:
            return None
        if _clean(self.const) != 0:
            bits.append(f"{'-' if self.const < 0 else '+'} {_number(abs(self.const))} mm")
        text = " ".join(bits)
        return text[2:] if text.startswith("+ ") else "-" + text[2:]

    def evaluate(self, values: dict[str, float]) -> float:
        """The value for other term values (tests: what FreeCAD computes after a native edit)."""
        return sum(c * values[path] for path, c in self.terms) + self.const


def close(a: float, b: float, tolerance: float = TOLERANCE) -> bool:
    return abs(a - b) <= tolerance


def dot(a: Iterable[float], b: Iterable[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


@dataclass(frozen=True)
class Box:
    """A part as an axis-parallel box in its frame, with the native expressions of its corners.

    ``kind`` "solid" (a board, a wall: faces look outwards) or "cavity" (a niche, a window reveal: faces look into
    the opening). ``sides`` are the faces that may be referenced (a wall's underside is the floor's business)."""
    owner: str
    role: str
    label: str
    frame: Frame
    origin: tuple[Lin, Lin, Lin]
    low: tuple[Lin, Lin, Lin]
    high: tuple[Lin, Lin, Lin]
    kind: str = "solid"
    sides: tuple[str, ...] = SIDES
    group: str = ""
    thickness_axis: int = -1           # a board's thickness direction in its frame (-1: not a board)
    words: dict = field(default_factory=dict, compare=False, hash=False)   # side -> readable name (overrides)

    def size(self, axis: int) -> float:
        return self.high[axis].value - self.low[axis].value

    def centre(self) -> tuple[float, float, float]:
        return tuple((lo.value + hi.value) / 2 for lo, hi in zip(self.low, self.high))

    def coordinate(self, side: str) -> Lin:
        axis = side_axis(side)
        return self.high[axis] if side_sign(side) > 0 else self.low[axis]

    def normal_sign(self, side: str) -> int:
        """The face's normal along its axis, in the box's frame (a cavity's faces look inwards)."""
        return side_sign(side) * (-1 if self.kind == "cavity" else 1)

    def normal(self, side: str) -> tuple[float, float, float]:
        axis = self.frame.axis(side_axis(side))
        sign = self.normal_sign(side)
        return tuple(sign * v for v in axis)

    def face_point(self, side: str) -> tuple[float, float, float]:
        """The centre of the face, in the world."""
        axis = side_axis(side)
        point = list(self.centre())
        point[axis] = self.coordinate(side).value
        return self.frame.world(point)

    def contains_projection(self, side: str, local_point: tuple[float, float, float], margin: float = 0.5) -> bool:
        """Whether a point (in the box's frame) lies over the face's rectangle (within ``margin`` mm)."""
        axis = side_axis(side)
        for other in range(3):
            if other == axis:
                continue
            if not self.low[other].value - margin <= local_point[other] <= self.high[other].value + margin:
                return False
        return True


@dataclass(frozen=True)
class Plane:
    """A referenced face seen in the host frame: ``axis`` = ``coordinate``, the face looking towards ``sign``."""
    axis: int
    sign: int
    coordinate: Lin


@dataclass(frozen=True)
class Slant:
    """Stage BP4: a referenced face at an angle to the host's axes (a sloped ceiling, an angled wall, a board standing
    at an angle): the points ``p`` of the host frame with ``normal · p = offset``, the face looking towards
    ``normal`` (a unit vector in the host frame). The offset is a ``Lin``: the face's native terms with the angle as
    constant coefficients."""
    normal: tuple[float, float, float]
    offset: Lin
