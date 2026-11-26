"""The bound part specification ("bağlı parça", stage BP1). Pure Python: no FreeCAD, no Qt.

A bound part is a rectangular board whose size and place come from the faces around it. Its three directions:

- the **thickness direction** (``Layout``): a placing face (``start``) with a gap, the thickness and the alignment
  to the placing plane (``above``: the board lies on the side the face looks to, ``centre``, ``below``), or
  copies of the board: spread evenly between a start and an end face, repeated by a step from a face, by a step
  centred between two faces, or at fixed distances from a face;
- the **two other directions** (``Span`` ``a`` and ``b``): a first face with a gap, then a second face with a gap
  (the size follows the faces) or a fixed size measured from the first face, ``out`` of it (the side it looks to)
  or ``in`` (the other way).

A face is ``FaceRef(object, role, side)``: the FreeCAD name of a cabinet, the room, a solid-wood piece or another
bound part, the stable role of one of its parts (``left``, ``wall_2``, ``floor``, ``shelf_b1_02``,
``bound_3_01``) and a side ``+x -x +y -y +z -z`` in that object's own frame; or a free plane (a point and a normal
in the world). The role keeps the reference through every rebuild; a face whose part disappears is an *orphan*
(kept with its last place, see ``solver``).

The six faces of the board itself have names (``BOARD_FACES``): ``a1``/``a2`` at the first/second face of
direction a, ``b1``/``b2`` likewise, ``t1`` towards the placing face and ``t2`` away from it. Edge bands are per
edge face; stage BP3 adds a joint rule per face under the same names (``joints``: a copy of a rule set, a rule for
all faces, per-face exceptions; see ``rules``). A bound part keeps a copy of its panel model.
"""
from dataclasses import dataclass, replace
import json
import math
import re
from typing import Any

from mobilya.i18n import tr
from .geometry import SIDES
from .panel_models import DEFAULT_MODEL, THICKNESS, PanelModel
from .rules import Joints

ROLE = re.compile(r"bound_([1-9]\d{0,5})")
COPY_ROLE = re.compile(r"(bound_[1-9]\d{0,5})_(\d{2,3})")
OBJECT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
PART_ROLE = re.compile(r"[a-z][a-z0-9_]{0,63}")
MODES = ("face", "spread", "step", "step_centred", "distances")
ALIGNS = ("above", "centre", "below")
SENSES = ("out", "in", "point")         # BP4: "point" runs up to where the other direction's faces meet
CORNERS = ("cut", "square", "bisector")  # BP4: how an end against a face at an angle is cut
CORNER_SLOTS = ("a1", "a2", "b1", "b2")
BOARD_FACES = ("a1", "a2", "b1", "b2", "t1", "t2")
EDGE_FACES = ("a1", "a2", "b1", "b2")
GRAIN_AXES = ("a", "b", "none")
REFERENCE_FACES = ("t1", "t2")
SLOTS = ("start", "end", "a1", "a2", "b1", "b2")      # where a face is used, in the order the host is chosen
MAX_GAP = 5000.0
MAX_SIZE = 10000.0
MAX_COUNT = 50
MAX_STEP = 5000.0
MAX_LABEL = 80
MAX_TURN = 89.0          # degrees: a face turned about one of its edges (November 2026)
PLANE = "plane"


def _number(value: float) -> str:
    """A number in the native text: short ("300") when that reads back exactly, else every digit it needs."""
    short = f"{value:g}"
    return short if float(short) == value else repr(float(value))


def _finite(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low - 1e-9 <= value <= high + 1e-9:
        raise ValueError(tr("{name} must be {low}–{high} mm.", name=name, low=f"{low:g}", high=f"{high:g}"))
    return float(value)


def _corners(value: Any) -> tuple[tuple[str, str], ...]:
    """Stage BP4: the corner choices as sorted (face, kind) pairs; "cut" (the default) is left out."""
    if value is None:
        return ()
    message = tr("A corner is a face (a1, a2, b1, b2) and how its end is cut (cut, square, bisector).")
    items = value.items() if isinstance(value, dict) else value
    try:
        pairs = {str(slot): str(kind) for slot, kind in items}
    except (TypeError, ValueError) as exc:
        raise ValueError(message) from exc
    if any(slot not in CORNER_SLOTS or kind not in CORNERS for slot, kind in pairs.items()):
        raise ValueError(message)
    return tuple(sorted((slot, kind) for slot, kind in pairs.items() if kind != "cut"))


def copy_role(role: str, index: int) -> str:
    """``bound_3`` copy 2 → ``bound_3_02``."""
    return f"{role}_{index:02d}"


def _turn(value: Any, side: str) -> tuple[str, float] | None:
    """November 2026: a face turned about one of its edges, ``(edge, angle)``; None when there is no turn."""
    if value is None:
        return None
    message = tr("A turned face is turned about one of its edges (a side across the face: +x, -x, +y, -y, +z, -z) "
                 "by an angle of −89…89°.")
    if isinstance(value, dict):
        if set(value) - {"edge", "angle"}:
            raise ValueError(message)
        value = (value.get("edge"), value.get("angle"))
    try:
        edge, angle = value
    except (TypeError, ValueError) as exc:
        raise ValueError(message) from exc
    if edge not in SIDES or side not in SIDES or edge[1] == side[1] or isinstance(angle, bool) \
            or not isinstance(angle, (int, float)) or not math.isfinite(angle) or abs(angle) > MAX_TURN + 1e-9:
        raise ValueError(message)
    angle = round(float(angle), 6) + 0.0
    return None if abs(angle) < 1e-9 else (edge, angle)


@dataclass(frozen=True)
class FaceRef:
    """A face of a part of an object, or a free plane (``point`` + ``normal`` in the world).

    November 2026: ``turn`` = ``(edge, angle)`` turns the face about one of its edges (``edge``: the side of the part
    the edge lies on, across the face) by ``angle`` degrees, the far edge rising out of the face: a shoe shelf on the
    bottom turned 15° about its front edge, a partition turned about the back edge of a side. The turned plane follows
    the part like the face itself."""
    object: str = ""
    role: str = ""
    side: str = ""
    point: tuple[float, float, float] | None = None
    normal: tuple[float, float, float] | None = None
    turn: tuple[str, float] | None = None

    def __post_init__(self) -> None:
        if self.point is not None or self.normal is not None:
            point = tuple(self.point or ())
            normal = tuple(self.normal or ())
            if len(point) != 3 or len(normal) != 3 or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    for v in point + normal) or any(abs(v) > 100000 for v in point):
                raise ValueError(tr("A free plane needs a point (within ±100 m) and a direction."))
            length = math.sqrt(sum(v * v for v in normal))
            if length < 1e-9:
                raise ValueError(tr("A free plane needs a point (within ±100 m) and a direction."))
            object.__setattr__(self, "point", tuple(float(v) for v in point))
            object.__setattr__(self, "normal", tuple(round(v / length, 12) + 0.0 for v in normal))
            object.__setattr__(self, "object", "")
            object.__setattr__(self, "role", PLANE)
            object.__setattr__(self, "side", "")
            object.__setattr__(self, "turn", None)
            return
        if not isinstance(self.object, str) or not OBJECT.fullmatch(self.object) \
                or not isinstance(self.role, str) or not PART_ROLE.fullmatch(self.role) or self.side not in SIDES:
            raise ValueError(tr("A face is an object, one of its parts and a side (+x, -x, +y, -y, +z, -z)."))
        object.__setattr__(self, "turn", _turn(self.turn, self.side))

    @property
    def is_plane(self) -> bool:
        return self.point is not None

    @property
    def base(self) -> "FaceRef":
        """The face itself, without its turn."""
        return replace(self, turn=None) if self.turn is not None else self

    def turned(self, edge: str, angle: float) -> "FaceRef":
        """The same face turned about ``edge`` by ``angle`` degrees (0: not turned)."""
        return replace(self, turn=(edge, angle) if abs(angle) > 1e-9 else None)

    def text(self) -> str:
        """The native form: ``Cabinet001/left/+x``, ``Cabinet001/bottom/+z/-y@15`` (turned 15° about its front edge)
        or ``plane/0,0,300/0,0,1``."""
        if self.is_plane:
            return "/".join((PLANE, ",".join(_number(v) for v in self.point), ",".join(_number(v) for v in self.normal)))
        text = f"{self.object}/{self.role}/{self.side}"
        return f"{text}/{self.turn[0]}@{_number(self.turn[1])}" if self.turn is not None else text

    @classmethod
    def parse(cls, text: str) -> "FaceRef":
        bits = str(text).strip().split("/")
        if len(bits) not in (3, 4) or (len(bits) == 4 and bits[0] == PLANE):
            raise ValueError(tr("A face is an object, one of its parts and a side (+x, -x, +y, -y, +z, -z)."))
        if bits[0] == PLANE:
            try:
                return cls(point=tuple(float(v) for v in bits[1].split(",")),
                           normal=tuple(float(v) for v in bits[2].split(",")))
            except ValueError as exc:
                raise ValueError(tr("A free plane needs a point (within ±100 m) and a direction.")) from exc
        turn = None
        if len(bits) == 4:
            edge, _, angle = bits[3].partition("@")
            try:
                turn = (edge.strip(), float(angle))
            except ValueError:
                turn = ("", 0.0)            # refused by the check with the reason
            if not angle.strip():
                turn = ("", 0.0)
        return cls(*bits[:3], turn=turn)

    def to_json(self) -> dict[str, Any]:
        if self.is_plane:
            return {"point": list(self.point), "normal": list(self.normal)}
        data: dict[str, Any] = {"object": self.object, "role": self.role, "side": self.side}
        if self.turn is not None:
            data["turn"] = {"edge": self.turn[0], "angle": self.turn[1]}
        return data

    @classmethod
    def from_json(cls, data: Any) -> "FaceRef":
        if isinstance(data, FaceRef):
            return data
        if isinstance(data, str):
            return cls.parse(data)
        if not isinstance(data, dict) or set(data) - {"object", "role", "side", "point", "normal", "turn"}:
            raise ValueError(tr("A face is an object, one of its parts and a side (+x, -x, +y, -y, +z, -z)."))
        if "point" in data or "normal" in data:
            return cls(point=tuple(data.get("point") or ()), normal=tuple(data.get("normal") or ()))
        return cls(data.get("object", ""), data.get("role", ""), data.get("side", ""), turn=data.get("turn"))


@dataclass(frozen=True)
class Anchor:
    """A face and the gap from it (mm; negative reaches into the part, e.g. a back in a groove)."""
    face: FaceRef
    gap: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "face", FaceRef.from_json(self.face))
        object.__setattr__(self, "gap", _finite(self.gap, tr("A gap"), -MAX_GAP, MAX_GAP))

    def to_json(self) -> dict[str, Any]:
        return {"face": self.face.to_json(), "gap": self.gap}

    @classmethod
    def from_json(cls, data: Any) -> "Anchor":
        if isinstance(data, Anchor):
            return data
        if not isinstance(data, dict) or "face" not in data or set(data) - {"face", "gap"}:
            raise ValueError(tr("A face reference needs a face and may have a gap."))
        return cls(FaceRef.from_json(data["face"]), data.get("gap", 0.0))


@dataclass(frozen=True)
class Span:
    """One of the two directions across the board: from ``first`` to ``second`` (the size follows the faces) or
    ``size`` mm from ``first``, ``out`` of it (the side the face looks to) or ``in``."""
    first: Anchor
    second: Anchor | None = None
    size: float = 0.0
    sense: str = "out"

    def __post_init__(self) -> None:
        object.__setattr__(self, "first", Anchor.from_json(self.first))
        if self.second is not None:
            object.__setattr__(self, "second", Anchor.from_json(self.second))
            if self.second.face == self.first.face:
                raise ValueError(tr("The two faces of a direction must be different faces."))
            object.__setattr__(self, "size", 0.0)
        elif self.sense == "point":            # stage BP4: up to the point where the other direction's faces meet
            object.__setattr__(self, "size", 0.0)
        else:
            object.__setattr__(self, "size", _finite(self.size, tr("A size"), 0.0, MAX_SIZE))
            if self.size <= 0:
                raise ValueError(tr("A fixed size must be more than 0 mm."))
        if self.sense not in SENSES:
            raise ValueError(tr("A fixed size runs out of the face or into it."))

    @property
    def fixed(self) -> bool:
        return self.second is None

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"first": self.first.to_json()}
        if self.second is not None:
            data["second"] = self.second.to_json()
        else:
            data["size"] = self.size
            data["sense"] = self.sense
        return data

    @classmethod
    def from_json(cls, data: Any) -> "Span":
        if isinstance(data, Span):
            return data
        if not isinstance(data, dict) or "first" not in data or set(data) - {"first", "second", "size", "sense"}:
            raise ValueError(tr("A direction needs a first face, then a second face or a size."))
        return cls(Anchor.from_json(data["first"]),
                   Anchor.from_json(data["second"]) if data.get("second") is not None else None,
                   data.get("size", 0.0), data.get("sense", "out"))


@dataclass(frozen=True)
class Layout:
    """The thickness direction and the copies: see the module text."""
    mode: str
    start: Anchor
    end: Anchor | None = None
    align: str = "above"
    count: int = 1
    step: float = 0.0
    distances: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(tr("Unknown way of placing the bound part."))
        object.__setattr__(self, "start", Anchor.from_json(self.start))
        if self.end is not None:
            object.__setattr__(self, "end", Anchor.from_json(self.end))
            if self.end.face == self.start.face:
                raise ValueError(tr("The start and the end face must be different faces."))
        if self.align not in ALIGNS:
            raise ValueError(tr("The board lies above, centred on or below the placing plane."))
        if self.mode in ("spread", "step_centred") and self.end is None:
            raise ValueError(tr("Spreading and centring need a start and an end face."))
        if self.mode in ("face", "distances") and self.end is not None:
            object.__setattr__(self, "end", None)
        if self.mode == "distances":
            values = tuple(self.distances) if isinstance(self.distances, (list, tuple)) else ()
            if not values or len(values) > MAX_COUNT:
                raise ValueError(tr("Give 1–{maximum} distances from the placing face.", maximum=MAX_COUNT))
            values = tuple(_finite(v, tr("A distance"), -MAX_STEP, MAX_STEP) for v in values)
            object.__setattr__(self, "distances", values)
            object.__setattr__(self, "count", len(values))
        else:
            object.__setattr__(self, "distances", ())
        if self.mode == "face":
            object.__setattr__(self, "count", 1)
        count = self.count
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= MAX_COUNT:
            raise ValueError(tr("The number of copies must be 1–{maximum}.", maximum=MAX_COUNT))
        if self.mode in ("step", "step_centred"):
            step = _finite(self.step, tr("The step"), 0.0, MAX_STEP)
            if step <= 0:
                raise ValueError(tr("The step must be more than 0 mm."))
            object.__setattr__(self, "step", step)
        else:
            object.__setattr__(self, "step", 0.0)

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"mode": self.mode, "start": self.start.to_json()}
        if self.end is not None:
            data["end"] = self.end.to_json()
        if self.mode != "spread" and self.mode != "step_centred":
            data["align"] = self.align
        if self.mode in ("spread", "step", "step_centred"):
            data["count"] = self.count
        if self.mode in ("step", "step_centred"):
            data["step"] = self.step
        if self.mode == "distances":
            data["distances"] = list(self.distances)
        return data

    @classmethod
    def from_json(cls, data: Any) -> "Layout":
        if isinstance(data, Layout):
            return data
        known = {"mode", "start", "end", "align", "count", "step", "distances"}
        if not isinstance(data, dict) or "start" not in data or set(data) - known:
            raise ValueError(tr("The placing of a bound part needs a mode and a start face."))
        return cls(data.get("mode", "face"), Anchor.from_json(data["start"]),
                   Anchor.from_json(data["end"]) if data.get("end") is not None else None,
                   data.get("align", "above"), data.get("count", 1), data.get("step", 0.0),
                   tuple(data.get("distances", ())))


@dataclass(frozen=True)
class BoundPart:
    layout: Layout
    a: Span
    b: Span
    role: str = "bound_1"
    label: str = ""
    thickness: float = 18.0
    panel: PanelModel = DEFAULT_MODEL
    bands: tuple[str, ...] | None = None    # banded edge faces (EDGE_FACES); None: the panel model's edges
    grain: str = ""                         # "a", "b" or "none"; "": the panel model's (along the length/width)
    reference: str = ""                     # "t1" or "t2"; "": the panel model's (far = t2)
    joints: Joints | None = None            # stage BP3: the joint rules of its faces (None: no joints)
    corners: tuple[tuple[str, str], ...] = ()   # stage BP4: (face, "square" | "bisector"); the others are cut

    def __post_init__(self) -> None:
        object.__setattr__(self, "layout", Layout.from_json(self.layout))
        object.__setattr__(self, "a", Span.from_json(self.a))
        object.__setattr__(self, "b", Span.from_json(self.b))
        object.__setattr__(self, "panel", PanelModel.from_json(self.panel))
        if not isinstance(self.role, str) or not ROLE.fullmatch(self.role):
            raise ValueError(tr("A bound part's role is bound_<number>."))
        label = self.label if isinstance(self.label, str) else ""
        if len(label.strip()) > MAX_LABEL:
            raise ValueError(tr("A name must have 1–{maximum} characters.", maximum=MAX_LABEL))
        object.__setattr__(self, "label", label.strip())
        thickness = self.thickness
        if isinstance(thickness, bool) or not isinstance(thickness, (int, float)) or not math.isfinite(thickness) \
                or not THICKNESS[0] <= thickness <= THICKNESS[1]:
            raise ValueError(tr("The board thickness must be {low}–{high} mm.", low=f"{THICKNESS[0]:g}",
                                high=f"{THICKNESS[1]:g}"))
        object.__setattr__(self, "thickness", float(thickness))
        if self.bands is not None:
            bands = tuple(self.bands) if isinstance(self.bands, (list, tuple)) else None
            if bands is None or any(edge not in EDGE_FACES for edge in bands) or len(set(bands)) != len(bands):
                raise ValueError(tr("Edge bands go on the edges a1, a2, b1 and b2."))
            object.__setattr__(self, "bands", tuple(edge for edge in EDGE_FACES if edge in bands))
        if self.grain not in ("", *GRAIN_AXES):
            raise ValueError(tr("The grain runs along direction a, along direction b or not at all."))
        if self.reference not in ("", *REFERENCE_FACES):
            raise ValueError(tr("The reference face is t1 (towards the placing face) or t2."))
        faces = [face for _, face in self.references()]
        if len(set(faces)) != len(faces):
            raise ValueError(tr("A face can be used only once by one bound part."))
        if self.joints is not None:
            joints = Joints.from_json(self.joints)
            object.__setattr__(self, "joints", None if joints.empty else joints)
        object.__setattr__(self, "corners", _corners(self.corners))

    # ------------------------------------------------------------------ what it is bound to
    def references(self) -> list[tuple[str, FaceRef]]:
        """(slot, face) of every face used, in the order of ``SLOTS`` (the first one names the host)."""
        found = [("start", self.layout.start.face)]
        if self.layout.end is not None:
            found.append(("end", self.layout.end.face))
        found.append(("a1", self.a.first.face))
        if self.a.second is not None:
            found.append(("a2", self.a.second.face))
        found.append(("b1", self.b.first.face))
        if self.b.second is not None:
            found.append(("b2", self.b.second.face))
        return found

    def objects(self) -> set[str]:
        """The objects this bound part depends on (free planes depend on nothing)."""
        return {face.object for _, face in self.references() if not face.is_plane}

    @property
    def number(self) -> int:
        return int(ROLE.fullmatch(self.role).group(1))

    @property
    def count(self) -> int:
        return self.layout.count

    def copy_roles(self) -> list[str]:
        return [copy_role(self.role, index) for index in range(1, self.count + 1)]

    # ------------------------------------------------------------------ the board
    @property
    def reference_face(self) -> str:
        return self.reference or ("t2" if self.panel.reference == "far" else "t1")

    def with_faces(self, mapping: dict[str, str]) -> "BoundPart":
        """The same part with its objects renamed (a project rebuilt in another document)."""
        def face(ref: FaceRef) -> FaceRef:
            return ref if ref.is_plane else replace(ref, object=mapping.get(ref.object, ref.object))

        def anchor(value: Anchor | None) -> Anchor | None:
            return None if value is None else replace(value, face=face(value.face))
        layout = replace(self.layout, start=anchor(self.layout.start), end=anchor(self.layout.end))
        return replace(self, layout=layout, a=replace(self.a, first=anchor(self.a.first), second=anchor(self.a.second)),
                       b=replace(self.b, first=anchor(self.b.first), second=anchor(self.b.second)))

    # ------------------------------------------------------------------ storage
    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"role": self.role, "label": self.label, "thickness": self.thickness,
                                "layout": self.layout.to_json(), "a": self.a.to_json(), "b": self.b.to_json(),
                                "panel": self.panel.to_json()}
        if self.bands is not None:
            data["bands"] = list(self.bands)
        if self.grain:
            data["grain"] = self.grain
        if self.reference:
            data["reference"] = self.reference
        if self.joints is not None:
            data["joints"] = self.joints.to_json()
        if self.corners:
            data["corners"] = dict(self.corners)
        return data

    def corner(self, slot: str) -> str:
        """How the end at a face is cut when the face stands at an angle (stage BP4): "cut", "square", "bisector"."""
        return dict(self.corners).get(slot, "cut")

    @classmethod
    def from_json(cls, data: Any) -> "BoundPart":
        if isinstance(data, BoundPart):
            return data
        known = set(cls.__dataclass_fields__)
        if not isinstance(data, dict) or not {"layout", "a", "b"} <= set(data):
            raise ValueError(tr("A bound part needs its placing (layout) and its two directions (a, b)."))
        unknown = set(data) - known
        if unknown:
            raise ValueError(tr("Bound part: unknown fields {names}.", names=", ".join(sorted(unknown))))
        values = dict(data)
        if isinstance(values.get("bands"), list):
            values["bands"] = tuple(values["bands"])
        try:
            return cls(**values)
        except TypeError as exc:
            raise ValueError(tr("The bound part could not be read.")) from exc


# ---------------------------------------------------------------------- native properties
# The FreeCAD parameter object of a bound part: everything a carpenter may edit in the property editor is a
# native property (the gaps, the thickness and the sizes drive the board through expressions); the faces are
# readable lines ``slot=Object/role/side``.
NATIVE = {
    "References": "list", "Mode": "str", "Align": "str", "Count": "int", "Step": "length", "Distances": "str",
    "Thickness": "length", "StartGap": "distance", "EndGap": "distance", "GapA1": "distance", "GapA2": "distance",
    "GapB1": "distance", "GapB2": "distance", "SizeA": "length", "SizeB": "length", "SenseA": "str",
    "SenseB": "str", "PanelModel": "str", "Bands": "str", "Grain": "str", "Reference": "str", "BoundRole": "str",
    # Stage BP3: the joint rules (a copy of the rule set as JSON, lines all=… and a1=… for the faces).
    "JointSet": "str", "JointRules": "list",
    # Stage BP4: how the ends against faces at an angle are cut (lines a2=square, b1=bisector).
    "Corners": "list",
}
NATIVE_DOCS = {
    "References": "Freeniture bound part: the faces it is bound to, one line each, slot=Object/role/side "
                  "(slots start, end, a1, a2, b1, b2; sides +x -x +y -y +z -z in the object's own frame)",
    "Mode": "face, spread, step, step_centred or distances",
    "Align": "above (the board on the side the placing face looks to), centre or below",
    "Thickness": "Board thickness; the board follows it", "PanelModel": "A copy of the panel model (JSON)",
    "Bands": "Banded edges a1;a2;b1;b2, or 'rule' for the panel model's", "Distances": "mm from the placing face, ;",
    "JointSet": "Freeniture: a copy of the joint rule set (JSON); empty = no joints by the set",
    "Corners": "Freeniture: ends against faces at an angle, one line each: a1=square (square at the nearest point) or "
               "a2=bisector (both boards cut to the bisecting plane); a face not listed is cut along it",
    "JointRules": "Freeniture: joint rules, one line each: all=<rule> for every face, a1=<rule> … t2=<rule> for one face "
                  "(rules none, minifix, dowel, confirmat, shelf_pins, groove, glue, wall_cleat, wall_bracket; "
                  "settings e.g. dowel end=40 spacing=128); dowel=8x35 and minifix=15_24 the connector sizes",
}


def native_values(spec: BoundPart) -> dict[str, Any]:
    layout = spec.layout
    lines = [f"{slot}={face.text()}" for slot, face in spec.references()]
    return {
        "References": lines, "Mode": layout.mode, "Align": layout.align, "Count": layout.count,
        "Step": layout.step, "Distances": ";".join(_number(v) for v in layout.distances),
        "Thickness": spec.thickness, "StartGap": layout.start.gap,
        "EndGap": layout.end.gap if layout.end is not None else 0.0,
        "GapA1": spec.a.first.gap, "GapA2": spec.a.second.gap if spec.a.second is not None else 0.0,
        "GapB1": spec.b.first.gap, "GapB2": spec.b.second.gap if spec.b.second is not None else 0.0,
        "SizeA": spec.a.size, "SizeB": spec.b.size, "SenseA": spec.a.sense, "SenseB": spec.b.sense,
        "PanelModel": json.dumps(spec.panel.to_json(), ensure_ascii=False, sort_keys=True),
        "Bands": "rule" if spec.bands is None else ";".join(spec.bands), "Grain": spec.grain,
        "Reference": spec.reference, "BoundRole": spec.role,
        "JointSet": json.dumps(spec.joints.rules.to_json(), ensure_ascii=False, sort_keys=True)
        if spec.joints is not None and spec.joints.rules is not None else "",
        "JointRules": spec.joints.lines() if spec.joints is not None else [],
        "Corners": [f"{slot}={kind}" for slot, kind in spec.corners],
    }


def from_native(values: dict[str, Any], label: str = "") -> BoundPart:
    """The specification from the native properties (a hand-edited line is read like the panel's)."""
    try:
        faces: dict[str, FaceRef] = {}
        for line in values.get("References") or ():
            slot, _, text = str(line).partition("=")
            if slot.strip() not in SLOTS:
                raise ValueError(tr("A face line starts with start, end, a1, a2, b1 or b2."))
            faces[slot.strip()] = FaceRef.parse(text)
        mode = str(values.get("Mode", "face"))
        distances = tuple(float(v) for v in str(values.get("Distances", "") or "").split(";") if v.strip())
        end = Anchor(faces["end"], float(values.get("EndGap", 0.0))) if "end" in faces else None
        layout = Layout(mode, Anchor(faces["start"], float(values.get("StartGap", 0.0))), end,
                        str(values.get("Align", "above")), int(values.get("Count", 1)), float(values.get("Step", 0.0)),
                        distances)

        def span(name: str) -> Span:
            upper = name.upper()
            second = faces.get(f"{name}2")
            return Span(Anchor(faces[f"{name}1"], float(values.get(f"Gap{upper}1", 0.0))),
                        Anchor(second, float(values.get(f"Gap{upper}2", 0.0))) if second is not None else None,
                        float(values.get(f"Size{upper}", 0.0)), str(values.get(f"Sense{upper}", "out") or "out"))
        bands_text = str(values.get("Bands", "rule") or "rule")
        bands = None if bands_text == "rule" else tuple(b for b in bands_text.split(";") if b)
        panel = PanelModel.from_json(json.loads(values["PanelModel"])) if values.get("PanelModel") else DEFAULT_MODEL
        joints = Joints.from_native(str(values.get("JointSet", "") or ""), values.get("JointRules") or ())
        corners = [str(line).partition("=")[::2] for line in values.get("Corners") or () if str(line).strip()]
        return BoundPart(layout, span("a"), span("b"), str(values.get("BoundRole", "bound_1")), label,
                         float(values.get("Thickness", panel.thickness)), panel, bands,
                         str(values.get("Grain", "") or ""), str(values.get("Reference", "") or ""), joints,
                         tuple((slot.strip(), kind.strip()) for slot, kind in corners))
    except KeyError as exc:
        raise ValueError(tr("The bound part's faces are incomplete: {slot} is missing.", slot=str(exc).strip("'"))) \
            from exc
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError(tr("The bound part could not be read.")) from exc


def spec_values(data: Any) -> dict[str, Any]:
    """A specification as plain JSON (for the commands and the project file)."""
    return BoundPart.from_json(data).to_json()


__all__ = ["ALIGNS", "Anchor", "BOARD_FACES", "BoundPart", "CORNERS", "CORNER_SLOTS", "EDGE_FACES", "FaceRef", "Layout",
           "MODES", "SENSES",
           "SLOTS", "Span", "copy_role", "from_native", "native_values"]
