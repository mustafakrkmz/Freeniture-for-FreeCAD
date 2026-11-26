"""A board's own machining (October 2026): grooves, rabbets and holes the user puts on any part.

The operations of a part are one part exception, ``<role>/ops=<text>``: they are stored, shown, marked and taken back
like every other exception (``domain.overrides``), and the drilling plan machines them with the cabinet's own holes,
so a groove that would meet a connector hole (a Minifix, a dowel, a hinge plate, a shelf pin) or a hole on top of
another is refused with the drilling plan's reason (``services.overrides.change``).

Operations are written in the board's own terms, so a set of them can be kept as a template and put on any board:

* faces ``A`` and ``B``: the two large faces, at the low and the high end of the board's thickness axis;
* edges ``L1``/``L2``: the long edges (at the low and high end of the width), ``S1``/``S2``: the short edges (at the low
  and high end of the length); the panel names them in the cabinet's words ("front edge", "inner face");
* ``at``: from the reference edge to the near side of a groove (to the centre of a hole), ``start``/``length``: along
  that edge from its start (0 = the whole length), ``count``/``pitch``: a row of holes along the edge.

Text form, one operation per ``;``: ``groove face=A edge=L1 at=10 width=15 depth=10; rabbet face=B edge=S2 width=10
depth=9; hole face=A edge=L1 at=37 start=50 diameter=5 depth=12 count=5 pitch=32``. A hole with an edge as its face
goes into that edge (at mid-thickness, or ``at`` from face A).

November 2026: edge profiles, the corner where a large face meets an edge cut away along the whole edge by a profile
cutter: ``chamfer face=A edge=L1 width=3`` (pah, 45°), ``roundover face=A edge=L1 width=6`` (radius: the corner
rounded with this radius), ``cove face=B edge=S2 width=8`` (oluk: a hollow quarter circle). ``width`` is the size (the
chamfer's leg, the radius). ``profile_section`` is the removed cross-section, shared by the 3D model, the preview and
the settings picture. A profiled edge is not edge banded (``Cabinet.parts``). Pure Python.
"""
from dataclasses import dataclass, fields, replace
import math

from mobilya.i18n import tr

PROFILE_KINDS = ("chamfer", "roundover", "cove")
KINDS = ("groove", "rabbet", "hole") + PROFILE_KINDS
EDGE_LEFT = 1.0                 # a profile leaves this much of the edge straight (thickness)
FACES = ("A", "B")
EDGES = ("L1", "L2", "S1", "S2")
MAX_OPERATIONS = 24
MAX_TEXT = 2000
MIN_WALL = 3.0                  # material a groove or a blind hole leaves under it
AXES = "XYZ"
NUMBERS = ("at", "width", "depth", "start", "length", "diameter", "pitch")


@dataclass(frozen=True)
class Operation:
    kind: str                   # groove | rabbet | hole
    face: str = "A"             # A | B; a hole into an edge: L1 | L2 | S1 | S2
    edge: str = "L1"            # the edge it is measured from (and a groove or rabbet runs along)
    at: float = 0.0
    width: float = 0.0
    depth: float = 0.0
    start: float = 0.0
    length: float = 0.0         # 0: through to the other end
    diameter: float = 0.0
    count: int = 1
    pitch: float = 32.0

    def text(self) -> str:
        """The canonical form: the kind, then every value that is not its default."""
        words = [self.kind, f"face={self.face}"]
        if not (self.kind == "hole" and self.face in EDGES):
            words.append(f"edge={self.edge}")
        for name in ("at", "width", "depth", "start", "length", "diameter"):
            value = getattr(self, name)
            if value or name in _required(self.kind):
                words.append(f"{name}={_number(value)}")
        if self.kind == "hole" and self.count != 1:
            words += [f"count={self.count}", f"pitch={_number(self.pitch)}"]
        return " ".join(words)


def _required(kind: str) -> tuple[str, ...]:
    return {"groove": ("at", "width", "depth"), "rabbet": ("width", "depth"),
            "hole": ("at", "diameter", "depth"), "chamfer": ("width",), "roundover": ("width",),
            "cove": ("width",)}[kind]


def _number(value: float) -> str:
    value = round(float(value), 2)
    return str(int(value)) if value.is_integer() else f"{value:g}"


def _bad(text: str) -> ValueError:
    return ValueError(tr("An operation cannot be read: {text}", text=text[:80]))


def parse_one(text: str) -> Operation:
    words = text.split()
    if not words or words[0] not in KINDS:
        raise ValueError(tr("An operation starts with groove, rabbet, hole, chamfer, roundover or cove: {text}",
                            text=text[:80]))
    values: dict = {"kind": words[0]}
    names = {f.name for f in fields(Operation)} - {"kind"}
    for word in words[1:]:
        name, separator, value = word.partition("=")
        if not separator or name not in names or name in values:
            raise _bad(text)
        if name in ("face", "edge"):
            values[name] = value.upper()
            continue
        try:
            number = float(value.replace(",", "."))
        except ValueError:
            raise _bad(text) from None
        if not math.isfinite(number):
            raise _bad(text)
        if name == "count":
            if not number.is_integer():
                raise _bad(text)
            values[name] = int(number)
        else:
            values[name] = round(number, 2)
    operation = Operation(**values)
    _check(operation)
    return operation


def _check(op: Operation) -> None:
    """The values on their own (whether they fit a board is ``geometry``'s question)."""
    if op.face not in FACES and not (op.kind == "hole" and op.face in EDGES):
        raise ValueError(tr("A groove or a rabbet is on face A or B; a hole on face A or B or in an edge."))
    if op.edge not in EDGES:
        raise ValueError(tr("The reference edge is L1, L2 (the long edges), S1 or S2 (the short edges)."))
    if any(getattr(op, name) < 0 for name in NUMBERS):
        raise ValueError(tr("The sizes of an operation cannot be negative."))
    if op.kind in ("groove", "rabbet") and (op.width <= 0 or op.depth <= 0):
        raise ValueError(tr("A groove or a rabbet needs a width and a depth."))
    if op.kind in PROFILE_KINDS:
        if op.width <= 0:
            raise ValueError(tr("A chamfer, roundover or cove needs its size."))
        if op.at or op.depth or op.start or op.length or op.diameter or op.count != 1:
            raise ValueError(tr("A chamfer, roundover or cove runs along the whole edge: it takes only its face, its "
                                "edge and its size."))
    if op.kind == "hole":
        if not 0 < op.diameter <= 60 or op.depth <= 0:
            raise ValueError(tr("A hole needs a diameter (up to 60 mm) and a depth."))
        if not 1 <= op.count <= 100 or (op.count > 1 and op.pitch <= 0):
            raise ValueError(tr("A row of holes has 1–100 holes and a pitch."))


def parse_operations(text: str) -> tuple[Operation, ...]:
    if not isinstance(text, str):
        raise ValueError(tr("The operations of a part are text."))
    if len(text) > MAX_TEXT:
        raise ValueError(tr("Too many operations on one part."))
    items = tuple(parse_one(item.strip()) for item in text.split(";") if item.strip())
    if not items:
        raise ValueError(tr("There is no operation in the text."))
    if len(items) > MAX_OPERATIONS:
        raise ValueError(tr("At most {count} operations on one part.", count=MAX_OPERATIONS))
    corners: dict[tuple[str, str], str] = {}
    for op in items:                    # one profile (or rabbet) on one corner of the board
        if op.kind in PROFILE_KINDS or op.kind == "rabbet":
            other = corners.get((op.face, op.edge))
            if other is not None and (op.kind in PROFILE_KINDS or other in PROFILE_KINDS):
                raise ValueError(tr("The {edge} edge of face {face} already has a {operation}.", edge=op.edge,
                                    face=op.face, operation=kind_name(other)))
            corners[(op.face, op.edge)] = op.kind
    return items


def operations_text(operations) -> str:
    return "; ".join(op.text() for op in operations)


def normalise_text(value) -> str:
    """The exception key's parser: the canonical text (the same operations always read the same)."""
    return operations_text(parse_operations(value))


# ------------------------------------------------------------------------------------------------ on a board
def board_axes(size: tuple, thickness_axis: str) -> tuple[int, int, int]:
    """(thickness, length, width) axis indices of a board: the length is its longer in-plane side (ties: X, Y, Z)."""
    t = AXES.index(thickness_axis)
    plane = sorted((i for i in range(3) if i != t), key=lambda i: -size[i])
    return t, plane[0], plane[1]


def face_code(size: tuple, thickness_axis: str, name: str) -> str:
    """The cabinet face of a board's face or edge name: A → "X-" on a side, L1 → "Y-" (its front edge)."""
    t, length, width = board_axes(size, thickness_axis)
    if name in FACES:
        return AXES[t] + ("-" if name == "A" else "+")
    axis = width if name.startswith("L") else length
    return AXES[axis] + ("-" if name.endswith("1") else "+")


@dataclass(frozen=True)
class Cut:
    """What one operation removes, part-local: a box (``low``/``high``, entered from ``face``) or a hole."""
    face: str
    low: tuple = ()
    high: tuple = ()
    origin: tuple = ()
    direction: tuple = ()
    diameter: float = 0.0
    depth: float = 0.0
    through: bool = False
    kind: str = ""
    edge: str = ""              # an edge profile: the cabinet face of the edge it runs along ("Y-")
    size: float = 0.0           # … and its size (the chamfer's leg, the radius)


def geometry(op: Operation, size: tuple, thickness_axis: str) -> list[Cut]:
    """The cuts of an operation on a board of ``size`` (part-local mm); a translated ValueError when it does not fit."""
    t, length, width = board_axes(size, thickness_axis)
    thickness = size[t]
    off = ValueError(tr("The {operation} runs off the board.", operation=kind_name(op.kind)))
    run, cross = (length, width) if op.edge.startswith("L") else (width, length)
    high_end = op.edge.endswith("2")
    run_size, cross_size = size[run], size[cross]
    first = op.start
    last = run_size if not op.length else op.start + op.length
    if op.kind in PROFILE_KINDS:
        if op.width > thickness - EDGE_LEFT + 1e-9:
            raise ValueError(tr("The {operation} is larger than the board allows ({thickness} mm board).",
                                operation=kind_name(op.kind), thickness=f"{thickness:g}"))
        if op.width > cross_size / 2 + 1e-9:
            raise off
        low, high = [0.0, 0.0, 0.0], list(size)
        low[cross], high[cross] = (cross_size - op.width, cross_size) if high_end else (0.0, op.width)
        if op.face == "A":
            high[t] = op.width
        else:
            low[t] = thickness - op.width
        face = AXES[t] + ("-" if op.face == "A" else "+")
        edge = AXES[cross] + ("+" if high_end else "-")
        return [Cut(face, tuple(round(v, 3) for v in low), tuple(round(v, 3) for v in high), kind=op.kind,
                    edge=edge, size=op.width)]
    if op.kind in ("groove", "rabbet"):
        at = 0.0 if op.kind == "rabbet" else op.at
        if op.depth >= thickness - (0 if op.kind == "rabbet" else MIN_WALL) + 1e-9:
            raise ValueError(tr("The {operation} is deeper than the board allows ({thickness} mm board).",
                                operation=kind_name(op.kind), thickness=f"{thickness:g}"))
        if at + op.width > cross_size + 1e-9 or last > run_size + 1e-9 or first >= last:
            raise off
        low, high = [0.0, 0.0, 0.0], list(size)
        low[run], high[run] = first, last
        low[cross], high[cross] = (cross_size - at - op.width, cross_size - at) if high_end else (at, at + op.width)
        if op.face == "A":
            high[t] = op.depth
        else:
            low[t] = thickness - op.depth
        face = AXES[t] + ("-" if op.face == "A" else "+")
        return [Cut(face, tuple(round(v, 3) for v in low), tuple(round(v, 3) for v in high), kind=op.kind)]
    radius = op.diameter / 2
    if op.face in EDGES:                # into an edge: the row runs along that edge
        run = length if op.face.startswith("L") else width
        run_size = size[run]
    cuts = []
    for k in range(op.count):
        along = first + k * op.pitch
        if not radius - 1e-9 <= along <= run_size - radius + 1e-9:
            raise off
        origin = [0.0, 0.0, 0.0]
        direction = [0.0, 0.0, 0.0]
        origin[run] = along
        if op.face in FACES:
            if not radius - 1e-9 <= op.at <= cross_size - radius + 1e-9:
                raise off
            origin[cross] = cross_size - op.at if high_end else op.at
            origin[t] = 0.0 if op.face == "A" else thickness
            direction[t] = 1.0 if op.face == "A" else -1.0
            face = AXES[t] + ("-" if op.face == "A" else "+")
            through = op.depth >= thickness - 1e-9
            depth = thickness if through else op.depth
            if not through and depth > thickness - MIN_WALL + 1e-9:
                raise ValueError(tr("The hole is deeper than the board allows; make it a through hole ({thickness} "
                                    "mm) or shallower.", thickness=f"{thickness:g}"))
        else:                       # into an edge, along the board
            into = width if op.face.startswith("L") else length
            centre = op.at if op.at else thickness / 2
            if not radius - 1e-9 <= centre <= thickness - radius + 1e-9:
                raise off
            origin[t] = centre
            at_end = op.face.endswith("2")
            origin[into] = size[into] if at_end else 0.0
            direction[into] = -1.0 if at_end else 1.0
            face = AXES[into] + ("+" if at_end else "-")
            through = False
            depth = op.depth
            if depth > size[into] - MIN_WALL + 1e-9:
                raise off
        cuts.append(Cut(face, origin=tuple(round(v, 3) for v in origin), direction=tuple(direction),
                        diameter=op.diameter, depth=round(depth, 3), through=through, kind="hole"))
    return cuts


def fit(operations, size: tuple, thickness_axis: str) -> list[Cut]:
    """Every cut of a part's operations; a translated ValueError when one does not fit the board or two profiles of
    one edge (on faces A and B) leave less than EDGE_LEFT of it straight."""
    cuts = [cut for op in operations for cut in geometry(op, size, thickness_axis)]
    thickness = size[AXES.index(thickness_axis)]
    by_edge: dict[str, float] = {}
    for op in operations:
        if op.kind in PROFILE_KINDS:
            by_edge[op.edge] = by_edge.get(op.edge, 0.0) + op.width
    for edge, total in by_edge.items():
        if total > thickness - EDGE_LEFT + 1e-9:
            raise ValueError(tr("The profiles on both faces of the {edge} edge together are larger than the board "
                                "allows ({thickness} mm board).", edge=edge, thickness=f"{thickness:g}"))
    return cuts


def profile_section(kind: str, size: float, steps: int = 12) -> list[tuple[float, float]]:
    """The cross-section an edge profile removes, as a polygon (c, t): c into the board from its edge, t into it from
    its face, the corner at (0, 0). Arcs are ``steps`` straight pieces (the 3D model itself has true arcs)."""
    if kind == "chamfer":
        return [(0.0, 0.0), (size, 0.0), (0.0, size)]
    if kind == "roundover":         # the corner outside the quarter circle round (size, size)
        arc = [(size + size * math.cos(a), size + size * math.sin(a))
               for a in (math.radians(270 - 90 * k / steps) for k in range(steps + 1))]
    elif kind == "cove":            # the quarter circle round the corner itself
        arc = [(size * math.cos(a), size * math.sin(a)) for a in (math.radians(90 * k / steps)
                                                                  for k in range(steps + 1))]
    else:
        raise ValueError(kind)
    return [(0.0, 0.0)] + [(round(c, 4), round(t, 4)) for c, t in arc]


def profile_frame(cut: Cut) -> tuple[int, int, int, tuple, float, float, float]:
    """Where an edge profile's cut lies on its board: (thickness axis, cross axis, run axis, the corner (part-local),
    the sign into the board from the face, from the edge, and the run's length)."""
    t, cross = AXES.index(cut.face[0]), AXES.index(cut.edge[0])
    run = 3 - t - cross
    corner = [0.0, 0.0, 0.0]
    corner[t] = cut.low[t] if cut.face[1] == "-" else cut.high[t]
    corner[cross] = cut.low[cross] if cut.edge[1] == "-" else cut.high[cross]
    corner[run] = cut.low[run]
    return (t, cross, run, tuple(corner), 1.0 if cut.face[1] == "-" else -1.0, 1.0 if cut.edge[1] == "-" else -1.0,
            cut.high[run] - cut.low[run])


def profile_points(cut: Cut, steps: int = 12) -> tuple[list[tuple], list[tuple]]:
    """The section of an edge profile's cut at both ends of its run, part-local 3D points (the preview's mesh)."""
    t, cross, run, corner, t_sign, c_sign, length = profile_frame(cut)
    ends = []
    for along in (0.0, length):
        points = []
        for c, depth in profile_section(cut.kind, cut.size, steps):
            point = list(corner)
            point[cross] += c * c_sign
            point[t] += depth * t_sign
            point[run] += along
            points.append(tuple(round(v, 4) for v in point))
        ends.append(points)
    return ends[0], ends[1]


def kind_name(kind: str) -> str:
    return {"groove": tr("groove"), "rabbet": tr("rabbet"), "hole": tr("hole"), "chamfer": tr("chamfer"),
            "roundover": tr("roundover"), "cove": tr("cove")}[kind]


def describe(op: Operation, names: dict[str, str] | None = None) -> str:
    """In words: "Groove on the inner face, 10 mm from the front edge, 15 × 10 mm"."""
    names = names or {}
    face, edge = names.get(op.face, op.face), names.get(op.edge, op.edge)
    span = "" if not (op.start or op.length) else " " + tr("from {start} mm, {length}", start=_number(op.start),
                                                            length=tr("to the end") if not op.length
                                                            else f"{_number(op.length)} mm")
    if op.kind == "groove":
        return tr("Groove on {face}, {at} mm from {edge}, {width} wide × {depth} mm deep", face=face, edge=edge,
                  at=_number(op.at), width=_number(op.width), depth=_number(op.depth)) + span
    if op.kind == "rabbet":
        return tr("Rabbet on {face} along {edge}, {width} wide × {depth} mm deep", face=face, edge=edge,
                  width=_number(op.width), depth=_number(op.depth)) + span
    if op.kind == "chamfer":
        return tr("Chamfer {size} mm on {face} along {edge}", size=_number(op.width), face=face, edge=edge)
    if op.kind == "roundover":
        return tr("Roundover R{size} on {face} along {edge}", size=_number(op.width), face=face, edge=edge)
    if op.kind == "cove":
        return tr("Cove R{size} on {face} along {edge}", size=_number(op.width), face=face, edge=edge)
    row = "" if op.count == 1 else " " + tr("({count} holes, {pitch} mm apart)", count=op.count,
                                          pitch=_number(op.pitch))
    if op.face in EDGES:
        return tr("Hole Ø{diameter} × {depth} mm into {face}, {start} mm along it", diameter=_number(op.diameter),
                  depth=_number(op.depth), face=face, start=_number(op.start)) + row
    return tr("Hole Ø{diameter} × {depth} mm on {face}, {at} mm from {edge}, {start} mm along it",
              diameter=_number(op.diameter), depth=_number(op.depth), face=face, at=_number(op.at), edge=edge,
              start=_number(op.start)) + row


def with_values(op: Operation, **values) -> Operation:
    """A changed copy, checked."""
    changed = replace(op, **values)
    _check(changed)
    return changed


def short_name(op: Operation) -> str:
    """A profile in a few words for a cut list or a label: "Pah 3", "R6", "Oluk R8"."""
    return {"chamfer": tr("Chamfer {size}", size=_number(op.width)),
            "roundover": tr("Radius R{size}", size=_number(op.width)),
            "cove": tr("Cove R{size}", size=_number(op.width))}.get(op.kind, kind_name(op.kind))


__all__ = ["Cut", "EDGES", "FACES", "KINDS", "Operation", "PROFILE_KINDS", "board_axes", "describe", "face_code",
           "fit", "geometry", "kind_name", "normalise_text", "operations_text", "parse_operations", "profile_frame",
           "profile_points", "profile_section", "short_name", "with_values"]
