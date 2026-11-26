"""Joints per face of the bound parts (stage BP3): from the rules to holes in both boards. Pure Python.

``plan_joints(scene, solutions, cabinets)`` goes through the bound parts in dependency order, every copy and every face
of its board (``a1 a2 b1 b2 t1 t2``). A face is jointed to the part **it is bound to** when it meets that part's face
(the referenced face, in the host frame: the same plane, looking at each other, within the play the joint allows; or
reaching into the part, for a groove). The face's rule comes from the part's ``Joints`` (a per-face exception, else the
rule for all faces, else the rule set by what the board is: a lying board, a partition, a back; a face against a wall
takes the set's wall rule).

Every joint is made the way the cabinets make theirs (``domain.drilling``):

- **cam lock**: a Ø15 housing in the board's hidden face 34 mm from the edge, a Ø8 channel in its edge, a Ø5 bolt in the
  other board, and a dowel 32 mm beside every cam when the joint is long enough; positions 50 mm from the ends of the
  joint, at most 600 mm apart (the rule may change both);
- **dowels**: Ø8×30, the face hole as deep as the board allows (MIN_WALL left), at most 150 mm apart; two edges in one
  plane take dowels half in each edge;
- the part's connector sizes (``Joints.dowel_size``, ``Joints.minifix_size``: the cabinets' ``DOWEL_SIZES`` and
  ``MINIFIX_SIZES``) change the numbers above as they do in a cabinet: a Minifix 15 with the 24 mm bolt has its housing
  24 mm from the edge, a Minifix 12 a Ø12 housing 24 mm from it (boards from 12 mm); a dowel its diameter, its length
  and its face hole (an edge-to-edge dowel half its length in each edge); the hardware lines name the size;
- **confirmat**: the Ø7 clearance hole through the other board with its head countersink, the Ø5 pilot in the edge, at
  most 250 mm apart; refused where the screw heads would be under another part (a cabinet side against a wall or
  another cabinet, a partition with boards on its other face);
- **shelf pins**: a lying board rests on four pins in the other board's 32 mm rows (37 mm in from its front and back;
  a cabinet side's rows are the cabinet's own), the hole centre 4 mm under the board, two adjustment holes above and
  below that stay clear of the boards around it;
- **groove**: the board reaches into the other board (a negative gap); the groove is the board's thickness plus 0.5 mm
  wide and 1 mm deeper than the board reaches, leaving at least 6 mm of the other board;
- **cross-halving slots** (CNC): an edge with this rule is where the board is slotted for every board that crosses it
  at a right angle (both through each other's thickness, e.g. a shelf "between two faces" across an upright): each
  board gets a slot through it, the other board's thickness plus the play wide, from its own edge to the middle of
  where they cross (this board from the edge, the other from the opposite one), with a dog-bone hole the size of the
  cutter at both inner corners. Made once per pair; two boards whose rules slot them from the same edge are refused;
- **tabs through slots** (CNC): the board reaches through the other board (a gap of minus its thickness); tabs (60 mm,
  at the connectors' places: 50 mm from the ends of the joint, at most 300 mm apart) are left on the edge, the edge
  between them is cut back to the other board's face (notches), and the other board gets a through slot per tab, the
  play larger; every inner corner gets a dog-bone;
- **glue**: nothing to drill; **wall cleat** / **angle brackets**: walls, the floor and the ceiling get no holes, the
  fixing is a hardware line (wall plugs 50 mm from the ends, at most 400 mm apart).

Nothing is drilled that meets another hole: every joint is checked with the holes already in both boards by the
cabinets' own rules (``drilling.drilling_plan`` with the extras, ``drilling.checked_plan`` for bound boards) and by
a check that no two holes from different faces meet inside a board. A connector joint that meets one moves along the
joint — half a pitch (16 mm) first, like the rails on the right-hand face of a partition, then a pitch, then 24 and 8 mm,
each way —; a joint that still meets one is not made (``refused``, with the reason). A rule that does not fit a face (too thin, a wall, a door, a face
it does not touch) is ``unused`` with the reason. The command layer and the CAD layer refuse a new or changed bound part
whose own faces are refused or whose explicit per-face rules do not fit; a change elsewhere never fails because of a
joint (the joint is left out and reported).

Stage BP4, boards cut to a shape: a square edge joins along its true length (a trapezoid's short side, not its box);
an edge at an angle takes glue, a wall cleat or angle brackets along its true length, and a drilled joint or shelf
pins there are not used, with the reason (the angle); an end that runs out in a point has no edge to join. No hole
may come out of a shaped board's angled edge, in the board itself or in a shaped board it is joined to.
"""
from collections import Counter
from dataclasses import dataclass, field, replace
import hashlib
import json
import math
from typing import Any, Iterable

from mobilya.i18n import tr
from mobilya.domain.cabinet import BACK_GROOVE_PLAY, DOWEL_SIZES, MINIFIX_SIZES, Cabinet, CabinetPart
from mobilya.domain.drilling import (
    AXIS_INDEX, BLOCKING, CONFIRMAT_HEAD, CONFIRMAT_LENGTH, CONFIRMAT_PILOT, CONFIRMAT_THROUGH, MIN_WALL, MINIFIX_BOLT,
    MINIFIX_EDGE_HOLE, MINIFIX_HOUSING, SHELF_PIN, SHELF_PIN_DEPTH, SHELF_PIN_DROP, SYSTEM_PITCH, DrillingPlan, Groove,
    Hole, checked_plan, drilling_plan, groove_data, hole_data, joint_positions,
)
from .geometry import PARALLEL, Box, side_of
from .rules import DOWEL_SIZE, FACES, KIND_NAMES, MINIFIX_SIZE, JointRule
from .scene import EDGE_WORDS, FACE_WORDS, Resolved, Scene
from .solver import Copy, Solution, box_in_host

AXIS = "XYZ"
CONTACT = 0.5          # mm: an edge this close to a face touches it (cam locks, dowels, confirmat, glue)
PIN_PLAY = 2.0         # mm: a shelf on pins may stand this far off the face it rests against
WALL_GAP = 10.0        # mm: a cleat or a bracket bridges this much between a board and an uneven wall
WALL_CLEAT = 20.0      # mm: how far a wall cleat (batten) stands off the wall: where two cleats meet in a corner, the
#                        shorter one stops this much short of the other
REACH = 80.0           # mm: how far into a part a board may reach and still count as bound to it (a groove)
MIN_REACH = 3.0        # mm: a groove needs the board this deep in the other part
GROOVE_WALL = 6.0      # mm of the other board left beside a groove (as a cabinet's back groove)
PIN_INSIDE = 10.0      # mm: a pin's centre at least this far under the board from its edge
PIN_ZONE = 10.0        # mm: adjustment pin positions keep the board this far from the boards above and below
# A connector joint that meets a hole moves along the joint: half a pitch first (like a partition's right-hand
# rails), then a pitch, then the quarter steps between; each connector towards the middle (a negative shift: towards
# its end of the joint).
SHIFTS = (0.0, 16.0, -16.0, 32.0, -32.0, 24.0, -24.0, 8.0, -8.0)
EDGE_MARGIN = MINIFIX_HOUSING / 2 + 15.0   # a moved connector stays this far from the ends of the joint (15 mm of board
#                                             beside a cam housing)
CROSS_MARGIN = 1.0     # mm: holes from different faces keep this much wood between them inside a board
CONFIRMAT_GRIP = 25.0                                      # mm of the 7×50 screw that must hold in the edge
CONFIRMAT_MAX = CONFIRMAT_LENGTH - CONFIRMAT_GRIP           # thickest board a 7×50 screw goes through (25 mm)
BACK_ZONE = 50.0       # mm: a board standing across a cabinet's depth this close to its rear is a back
CONFIRMAT_OTHER = 12.0                                     # thinnest board the countersunk head is driven into
DOWEL_MIN_FACE = 6.0   # mm: a shallower dowel face hole does not hold
SLOT_WALL = GROOVE_WALL  # mm of a board left beside a through slot (between the slot and the board's end)
END_WORDS = {"+x": "right end", "-x": "left end", "+y": "back end", "-y": "front end", "+z": "top end",
             "-z": "bottom end"}
STATES = ("none", "free", "made", "unused", "refused")
STATE_NAMES = {"none": "no joint", "free": "touches nothing", "made": "made", "unused": "not used",
               "refused": "refused"}


class _Unfit(Exception):
    """The rule does not fit this face (the reason is the message)."""


def kind_name(kind: str) -> str:
    return tr(KIND_NAMES.get(kind, kind))


def closes_carcass(solution: Solution, scene: Scene | None) -> bool:
    """November 2026: a lying board that closes a carcass — its bottom or its top: a part one of its ends is bound to
    does not reach past it both above and below (the sides stand on the bottom and under the top; a shelf has them
    above and below it)."""
    if scene is None or not solution.copies or solution.host is None:
        return False
    low = min(copy.low[2].value for copy in solution.copies)
    high = max(copy.high[2].value for copy in solution.copies)
    spec = solution.spec
    for span in (spec.a, spec.b):
        for anchor in (span.first, span.second):
            if anchor is None or anchor.face.is_plane:
                continue
            found = scene.resolve(anchor.face)
            if isinstance(found, str):
                continue
            extent = box_in_host(solution.host, found.box)
            if extent is None:
                continue
            if extent[0][2] >= low - CONTACT or extent[1][2] <= high + CONTACT:
                return True
    return False


def placing_of(solution: Solution, scene: Scene | None = None) -> str:
    """What the board is: "shelf" (lying), "carcass" (lying, the bottom or the top of a carcass: jointed like a
    partition, never on shelf pins), "back" (standing across the depth of a cabinet at its rear, or reaching into
    the faces round it: a panel in grooves) or "partition" (any other standing board: across the width, a divider
    across the depth inside a cabinet, a board standing in a room). Without the scene a board across the host's depth
    counts as a back (the rule of stage BP3)."""
    t = solution.axes.get("t", 2)
    if t == 2:
        return "carcass" if closes_carcass(solution, scene) else "shelf"
    if t != 1:
        return "partition"
    spec = solution.spec
    gaps = [anchor.gap for span in (spec.a, spec.b) for anchor in (span.first, span.second) if anchor is not None]
    if scene is None or any(gap < -CONTACT for gap in gaps):
        return "back"
    host = solution.host
    owner = scene.owners.get(host.owner) if host is not None else None
    if owner is None or owner.kind != "cabinet" or not solution.copies:
        return "partition"
    extent = scene.extent(owner.name, 1)
    if extent is None:
        return "partition"
    rear = max(copy.high[1].value for copy in solution.copies)
    return "back" if rear >= extent[1] - BACK_ZONE - 1e-9 else "partition"


def face_word(solution: Solution, face: str) -> str:
    """A face of the board in words, as the workshop says it: "left end", "back edge", "bottom face"."""
    if face not in solution.faces:
        return face
    axis, sign = solution.faces[face]
    side = side_of(axis, sign)
    if face in ("t1", "t2"):
        return tr(FACE_WORDS[side])
    length = solution.board().length_direction if solution.copies else "a"
    return tr(END_WORDS[side] if face[0] == length else EDGE_WORDS[side])


def face_words(solution: Solution) -> dict[str, str]:
    return {face: face_word(solution, face) for face in FACES}


class Boards:
    """Bound boards as the drilling model reads a cabinet's (``parts()``): the copies with their roles and sizes."""

    connector = "dowel"

    def __init__(self, parts: Iterable[CabinetPart]) -> None:
        self._parts = tuple(parts)

    def parts(self) -> list[CabinetPart]:
        return list(self._parts)


def board_part(role: str, label: str, low: Iterable[float], size: Iterable[float], thickness_axis: int,
               material: str = "", band: float = 0.0, banded: tuple = (), shape: Any = None,
               band_tags: tuple = ()) -> CabinetPart:
    """A bound board as a ``CabinetPart`` (group "bound") in its host frame (stage BP4: ``shape``, the solid of a
    shaped board relative to its box's corner, and its banded faces)."""
    return _BoundPart(role, role, tuple(float(v) for v in size), tuple(float(v) for v in low), ("", "", ""),
                      ("", "", ""), AXIS[thickness_axis], material, label, "bound", (), band, "", -1, "min",
                      banded=tuple(banded), shape_json=json.dumps(shape, sort_keys=True) if shape else "",
                      band_tags=tuple(band_tags))     # by name: CabinetPart may grow fields of its own


@dataclass(frozen=True)
class _BoundPart(CabinetPart):
    """A copy of a bound part: its banded sides are known face by face (``banded``: ``"X-"``… of the host axes)."""
    banded: tuple = ()
    shape_json: str = ""            # stage BP4: a shaped board's solid (``outline.Shape`` as JSON)
    band_tags: tuple = ()           # stage BP4: its banded faces (a1 … b2)

    def face_outline(self, view: Any) -> tuple:
        """Stage BP4: the outline of a face of a shaped board in the view's (u, v), the banded edges' band taken off a
        large face (the saw size); () for a rectangle (``machining.view_job``)."""
        from .outline import Shape
        from .shaped import inset
        if not self.shape_json:
            return ()
        shape = Shape.from_json(json.loads(self.shape_json))
        if shape is None:
            return ()
        u, v = AXIS_INDEX[view.u_axis], AXIS_INDEX[view.v_axis]
        flip = self.size[u] if view.flip_u else None
        if view.face[0] != self.thickness_axis:
            axis, sign = AXIS_INDEX[view.face[0]], (1.0 if view.face[1] == "+" else -1.0)
            tag = next((t for t in shape.tags() if abs(shape.normal(t)[axis] - sign) < 1e-6), None)
            return tuple(shape.face_outline(tag, u, v, flip)) if tag else ()
        points = shape.projected(u, v, flip)
        distances = []
        for index, a in enumerate(points):
            b = points[(index + 1) % len(points)]
            tag = shape.tag_under(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), u, v, flip)
            distances.append(self.band_thickness if tag in self.band_tags else 0.0)
        return tuple((round(x, 3) + 0.0, round(y, 3) + 0.0) for x, y in inset(points, distances))

    def banded_sides(self, view: Any) -> tuple[float, float, float, float]:
        """(left, bottom, right, top) band thickness of a large face seen from outside (``machining.banded_sides``)."""
        if not self.band_thickness or view.face[0] != self.thickness_axis:
            return (0.0, 0.0, 0.0, 0.0)
        u, v = view.u_axis, view.v_axis
        low_u, high_u = (f"{u}+", f"{u}-") if view.flip_u else (f"{u}-", f"{u}+")
        band = self.band_thickness
        return tuple(band if side in self.banded else 0.0 for side in (low_u, f"{v}-", high_u, f"{v}+"))


@dataclass(frozen=True)
class FaceJoint:
    """What one face of one copy got: the rule, where it came from, the part it meets and the outcome."""
    part: str               # the bound part (FreeCAD name)
    copy: str               # the copy's role
    face: str               # a1 … t2
    word: str               # the face in words ("left end")
    kind: str = ""          # the rule's kind ("" no rule)
    source: str = ""        # "face" | "all" | "set" | ""
    other: str = ""         # the part it meets ("Dolap 1 ▸ Sol yan")
    state: str = "none"     # STATES
    reason: str = ""
    holes: int = 0
    slot: str = ""          # the slot of the face it is bound to (a1 … start, end)
    shift: float = 0.0      # how far the connectors moved to stay clear of other holes

    @property
    def problem(self) -> bool:
        """A face the part cannot be made with (refused, or an explicit rule that does not fit)."""
        return self.state == "refused" or (self.source == "face" and self.state in ("unused", "free"))

    def to_json(self) -> dict[str, Any]:
        data = {"copy": self.copy, "face": self.face, "name": self.word, "rule": self.kind or "none",
                "source": self.source, "other": self.other, "state": self.state, "holes": self.holes}
        if self.reason:
            data["reason"] = self.reason
        if self.shift:
            data["shift"] = self.shift
        return data


@dataclass
class JointPlan:
    """Every joint of the bound parts of a project: the holes and grooves per board, what each face got, hardware."""
    items_of: dict = field(default_factory=dict)     # (owner, role) -> [Hole | Groove], in the order made
    faces: dict = field(default_factory=dict)        # bound part -> [FaceJoint]
    counts: dict = field(default_factory=dict)       # bound part -> Counter of connectors and fixings
    cleats: dict = field(default_factory=dict)       # bound part -> [cleat length]
    made: dict = field(default_factory=dict)         # bound part -> [(owner, role, Hole | Groove)]
    labels: dict = field(default_factory=dict)       # bound part -> its name for messages
    copies: dict = field(default_factory=dict)       # bound part -> number of copies
    parts: list = field(default_factory=list)        # bound parts with joints, in the order planned
    sizes: dict = field(default_factory=dict)        # bound part -> (dowel size, minifix size) of its connectors

    # ------------------------------------------------------------------ what a board gets
    def extra(self, owner: str) -> tuple:
        """Every hole and groove the joints make in the boards of one object (a cabinet's extras)."""
        return tuple(item for (name, _), items in self.items_of.items() if name == owner for item in items)

    def holes(self, owner: str, role: str) -> list[Hole]:
        return [item for item in self.items_of.get((owner, role), ()) if isinstance(item, Hole)]

    def grooves(self, owner: str, role: str) -> list[Groove]:
        return [item for item in self.items_of.get((owner, role), ()) if isinstance(item, Groove)]

    def owners(self) -> list[str]:
        return list(dict.fromkeys(name for name, _ in self.items_of))

    # ------------------------------------------------------------------ what a bound part got
    def face_list(self, part: str) -> list[FaceJoint]:
        return list(self.faces.get(part, ()))

    def problems(self, part: str) -> list[FaceJoint]:
        return [face for face in self.faces.get(part, ()) if face.problem]

    def messages(self, part: str, only_problems: bool = True) -> list[str]:
        """"Raf ▸ left end: …" for the faces not made (problems only, or every unused one)."""
        label = self.labels.get(part, part)
        found = []
        for face in self.faces.get(part, ()):
            if (face.problem if only_problems else face.state in ("unused", "refused") or face.problem
                    or (face.state == "made" and face.reason)):
                found.append(tr("{part} ▸ {face}: {reason}", part=_copy_text(label, face.copy,
                                                                             self.copies.get(part, 1)),
                                face=face.word, reason=face.reason or tr(STATE_NAMES[face.state])))
        return list(dict.fromkeys(found))

    def items(self, part: str) -> list:
        """The hardware of a bound part's joints (the cabinets' keys, so their prices apply)."""
        from mobilya.domain.hardware import HardwareItem, dowel_line, minifix_line
        counts = self.counts.get(part, Counter())
        dowel_size, minifix_size = self.sizes.get(part, (DOWEL_SIZE, MINIFIX_SIZE))
        pieces = tr("pcs")
        result = []

        def add(key: str, name: str, quantity: int, note: str = "") -> None:
            if quantity:
                result.append(HardwareItem(key, name, int(quantity), pieces, note))
        key, name, note = minifix_line(minifix_size)
        add(key, name, counts["minifix"], note=note)
        add("minifix_cap", tr("Minifix cover cap"), counts["minifix"])
        add(*dowel_line(dowel_size), counts["dowel"])
        add(f"confirmat_7x{CONFIRMAT_LENGTH:g}", tr("Confirmat screw 7×{length}", length=f"{CONFIRMAT_LENGTH:g}"),
            counts["confirmat"])
        add("confirmat_cap", tr("Confirmat cover cap"), counts["confirmat"])
        add(f"shelf_pin_{SHELF_PIN:g}", tr("Shelf pin Ø{diameter}", diameter=f"{SHELF_PIN:g}"), counts["shelf_pin"])
        for length, quantity in sorted(Counter(self.cleats.get(part, ())).items(), reverse=True):
            add(f"wall_cleat_{length:g}", tr("Wall cleat (batten) {length} mm", length=f"{length:g}"), quantity,
                note=tr("screwed to the wall under the board"))
        add("wall_plug_8_screw_5x60", tr("Wall plug Ø8 with screw 5×60"), counts["wall_plug"])
        add("wall_cleat_screw_4x30", tr("Screw 4×30, cleat into the board"), counts["cleat_screw"])
        add("wall_bracket", tr("Angle bracket with wall plug and screws"), counts["bracket"],
            note=tr("1 wall plug Ø8 with screw 5×50 and 2 screws 4×16 each"))
        return result

    def signature(self, part: str) -> str:
        """What the joints of one bound part put into the boards (stale 3D holes after an edit in FreeCAD)."""
        rows = []
        for owner, role, item in self.made.get(part, ()):
            rows.append([owner, role, hole_data(item) if isinstance(item, Hole) else groove_data(item)])
        for (owner, role), items in self.items_of.items():
            if owner == part:
                rows.append([owner, role, [hole_data(i) if isinstance(i, Hole) else groove_data(i) for i in items]])
        text = json.dumps(rows, sort_keys=True, default=str)
        return hashlib.sha256(text.encode()).hexdigest()[:16] if rows else ""


def _copy_text(label: str, role: str, copies: int) -> str:
    """A copy's name in messages: the bound part's, numbered when it has several copies."""
    if copies <= 1:
        return label
    try:
        return f"{label} ({int(role.rsplit('_', 1)[1])})"
    except ValueError:
        return label


# ---------------------------------------------------------------------------------------------- geometry
def _host_axis(solution: Solution, box: Box, axis: int) -> int | None:
    """An axis of a box's own frame as an axis of the host frame (None: not parallel, or no axis)."""
    if axis is None or axis < 0:
        return None
    vector = solution.host.frame.local_direction(box.frame.axis(axis))
    k = max(range(3), key=lambda i: abs(vector[i]))
    return k if 1.0 - abs(vector[k]) <= PARALLEL else None


def _round_mm(value: float) -> float:
    return round(value, 3) + 0.0


def _hole(role: str, low: list[float], size: list[float], face: str, point: list[float], purpose: str,
          diameter: float, depth: float, joint: str, through: bool = False, counter: tuple = (0.0, 0.0)) -> Hole:
    """A hole entering ``face`` of the box (``low``, ``size``) at ``point`` (box frame), part-local like the drilling
    model's ``face_hole``."""
    local = [point[i] - low[i] for i in range(3)]
    axis = AXIS_INDEX[face[0]]
    local[axis] = 0.0 if face[1] == "-" else size[axis]
    direction = [0.0, 0.0, 0.0]
    direction[axis] = 1.0 if face[1] == "-" else -1.0
    if through:
        depth = size[axis]
    return Hole(role, purpose, face, tuple(_round_mm(v) for v in local), tuple(direction), diameter, round(depth, 2),
                through, counter[0], counter[1], joint)


def _segment_distance(p1, q1, p2, q2) -> float:
    """The shortest distance between two segments (3D)."""
    d1 = [q1[i] - p1[i] for i in range(3)]
    d2 = [q2[i] - p2[i] for i in range(3)]
    r = [p1[i] - p2[i] for i in range(3)]
    a = sum(v * v for v in d1)
    e = sum(v * v for v in d2)
    f = sum(d2[i] * r[i] for i in range(3))
    if a <= 1e-12 and e <= 1e-12:
        return math.dist(p1, p2)
    if a <= 1e-12:
        s, t = 0.0, min(max(f / e, 0.0), 1.0)
    else:
        c = sum(d1[i] * r[i] for i in range(3))
        if e <= 1e-12:
            t, s = 0.0, min(max(-c / a, 0.0), 1.0)
        else:
            b = sum(d1[i] * d2[i] for i in range(3))
            denominator = a * e - b * b
            s = min(max((b * f - c * e) / denominator, 0.0), 1.0) if denominator > 1e-12 else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t, s = 0.0, min(max(-c / a, 0.0), 1.0)
            elif t > 1.0:
                t, s = 1.0, min(max((b - c) / a, 0.0), 1.0)
    c1 = [p1[i] + d1[i] * s for i in range(3)]
    c2 = [p2[i] + d2[i] * t for i in range(3)]
    return math.dist(c1, c2)


def _crosses(a: Hole, b: Hole, thickness_axis: str) -> bool:
    """Two holes from different faces of one board meeting inside it (holes on one face and through the thickness
    are the drilling model's own checks)."""
    if a.face == b.face or (a.joint and a.joint == b.joint):
        return False
    if a.face[0] == b.face[0] == thickness_axis:
        return False
    ends = []
    for hole in (a, b):
        ends.append((hole.origin, tuple(hole.origin[i] + hole.direction[i] * hole.depth for i in range(3))))
    radius = (max(a.diameter, a.counter_diameter) + max(b.diameter, b.counter_diameter)) / 2
    return _segment_distance(ends[0][0], ends[0][1], ends[1][0], ends[1][1]) < radius + CROSS_MARGIN - 1e-9


def _moved(position: float, shift: float, length: float) -> float:
    """A connector moved by ``shift`` towards the middle of the joint (a negative shift: towards its end), never
    closer than EDGE_MARGIN to the end: the end connectors move inwards first, so the pattern stays symmetric."""
    if not shift:
        return position
    margin = min(EDGE_MARGIN, length / 2)
    towards = 1.0 if position <= length / 2 + 1e-9 else -1.0
    return round(min(max(position + towards * shift, margin), length - margin), 1)


def _cam_dowels(cams: list[float], length: float) -> list[tuple[int, float]]:
    """(cam number, position) of the dowels beside the cams: SYSTEM_PITCH from each cam towards the middle of the
    joint. Two cams closer than three pitches (a short joint) share one dowel in the middle between them: their own
    dowels would meet the other cam or each other, and the pattern stays symmetric."""
    if len(cams) == 2 and cams[1] - cams[0] < 3 * SYSTEM_PITCH - 1e-9:
        return [(1, round((cams[0] + cams[1]) / 2, 1))]
    result = []
    for number, cam in enumerate(cams, 1):
        position = cam + (SYSTEM_PITCH if cam < length / 2 else -SYSTEM_PITCH)
        if all(abs(position - other) >= SYSTEM_PITCH - 1e-9 for other in cams):
            result.append((number, position))
    return result


def _spread_count(length: float, end: float, spacing: float) -> int:
    """How many wall plugs (brackets) along a fixing: 50 mm from the ends, at most ``spacing`` apart."""
    if length < 2 * end + SYSTEM_PITCH:
        return 1
    return max(2, math.ceil((length - 2 * end) / spacing) + 1)


# ---------------------------------------------------------------------------------------------- the planner
@dataclass
class _Proposal:
    board: list = field(default_factory=list)       # holes in the bound board (its part-local, host axes)
    other: list = field(default_factory=list)       # holes and grooves in the other board (its own part-local)
    counts: Counter = field(default_factory=Counter)
    cleats: list = field(default_factory=list)       # (face, length, rule) of a wall cleat


@dataclass
class _Face:
    solution: Solution
    copy: Copy
    face: str
    axis: int
    sign: int
    coord: float
    low: list
    high: list
    rule: JointRule
    source: str
    gap: float = 0.0
    nb: Box | None = None
    side: str = ""
    owner_kind: str = ""
    other: str = ""
    ext: tuple | None = None
    slot: str = ""
    bounds: tuple | None = None      # stage BP4: the true extent of a shaped board's face (low, high), host frame

    @property
    def size(self) -> list[float]:
        return [self.high[i] - self.low[i] for i in range(3)]

    @property
    def dowels(self) -> tuple[float, float, float]:
        """The part's dowels: (Ø, length, depth in the face of the other board)."""
        return DOWEL_SIZES[self.solution.spec.joints.dowel_size]

    @property
    def cam(self) -> tuple[float, float, float]:
        """The part's cam lock: (housing Ø, housing centre from the edge, the thinnest board it takes)."""
        return MINIFIX_SIZES[self.solution.spec.joints.minifix_size]

    @property
    def t(self) -> int:
        return self.solution.axes["t"]

    @property
    def edge(self) -> bool:
        return self.face not in ("t1", "t2")

    @property
    def j(self) -> int:
        return 3 - self.axis - self.t

    @property
    def board_face(self) -> str:
        return f"{AXIS[self.axis]}{'+' if self.sign > 0 else '-'}"

    @property
    def other_face(self) -> str:
        """The other board's face at this one (looking back at it), in host axes."""
        return f"{AXIS[self.axis]}{'-' if self.sign > 0 else '+'}"


class _Planner:
    def __init__(self, scene: Scene, cabinets: dict[str, tuple[Cabinet, float]]) -> None:
        self.scene = scene
        self.cabinets = cabinets
        self.plan = JointPlan()
        self._parts_cache: dict[str, dict[str, CabinetPart]] = {}
        self.solids: dict[tuple[str, str], Any] = {}      # stage BP4: (bound part, copy role) -> its shaped copy
        self._cleats: list[tuple[str, float, JointRule]] = []     # the wall cleats of the copy being planned
        self.placings: dict[str, str] = {}                # bound part -> what its board is (placing_of)
        self.solutions: dict[str, Solution] = {}          # bound part -> its solution (the other board's rules)
        self.crossed: set = set()                         # pairs of boards already cross-halved

    # ------------------------------------------------------------------ a bound part
    def part(self, solution: Solution) -> None:
        joints = solution.spec.joints
        if joints is None or not solution.ok or not solution.copies or solution.host is None:
            return
        name = solution.name
        self.plan.parts.append(name)
        self.plan.labels[name] = solution.spec.label or tr("Bound part")
        self.plan.copies[name] = len(solution.copies)
        self.plan.faces[name] = []
        self.plan.counts[name] = Counter()
        self.plan.cleats[name] = []
        self.plan.made[name] = []
        self.plan.sizes[name] = (joints.dowel_size, joints.minifix_size)
        placing = self.placings.get(name) or placing_of(solution, self.scene)
        words = face_words(solution)
        refs = dict(solution.spec.references())
        orphaned = {slot for slot, _ in solution.orphans}
        for copy in solution.copies:
            self._cleats = []
            for face in FACES:
                self.plan.faces[name].append(self._face(solution, copy, face, placing, words[face], refs, orphaned))
            self._finish_cleats(name)

    def _finish_cleats(self, name: str) -> None:
        """The wall cleats of one copy: two edges meeting in a corner both against walls get cleats that would overlap
        there, so the shorter one (else the later face) stops WALL_CLEAT short of the other one's cleat."""
        cleats = self._cleats
        ranked = sorted(range(len(cleats)), key=lambda i: (-cleats[i][1], FACES.index(cleats[i][0])))
        rank = {index: order for order, index in enumerate(ranked)}
        counts = self.plan.counts[name]
        for index, (face, length, rule) in enumerate(cleats):
            corners = sum(1 for other, (other_face, _, _) in enumerate(cleats)
                          if other_face[0] in "ab" and face[0] in "ab" and other_face[0] != face[0]
                          and rank[other] < rank[index])
            length = max(length - corners * WALL_CLEAT, 0.0)
            count = _spread_count(length, rule.end, rule.spacing_or_default())
            counts["wall_plug"] += max(count, 2)
            counts["cleat_screw"] += max(count, 2)
            self.plan.cleats[name].append(float(round(length)))
        self._cleats = []

    def _contact(self, solution: Solution, copy: Copy, face: str, refs: dict, orphaned: set):
        """(slot, face reference, gap) of the referenced face this face of the copy meets, or None."""
        axis, sign = solution.faces[face]
        coord = (copy.high if sign > 0 else copy.low)[axis].value
        found = None
        for slot, ref in refs.items():
            plane = solution.memory.planes.get(ref.text())
            if plane is None or plane["axis"] != axis or plane["sign"] != -sign:
                continue
            gap = (coord - plane["coord"]) * plane["sign"]
            if gap < -REACH - 1e-9:
                continue
            if found is None or abs(gap) < abs(found[2]) - 1e-9:
                found = (slot, ref, gap)
        return found, axis, sign, coord

    def _face(self, solution: Solution, copy: Copy, face: str, placing: str, word: str, refs: dict,
              orphaned: set) -> FaceJoint:
        name = solution.name
        joints = solution.spec.joints
        bounds = None
        if copy.shaped and face not in ("t1", "t2"):     # stage BP4: a board cut to a shape
            special = self._shaped_face(solution, copy, face, placing, word, refs, orphaned)
            if special is not None:
                return special
            points = copy.outline.polygon(face)
            bounds = ([min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)])
        found, axis, sign, coord = self._contact(solution, copy, face, refs, orphaned)
        base = FaceJoint(name, copy.role, face, word)
        resolved = None
        other = ""
        owner_kind = ""
        reason = ""
        if found is not None:
            slot, ref, gap = found
            base = replace(base, slot=slot)
            if ref.is_plane:
                reason = tr("a free plane: there is nothing to joint to.")
            elif slot in orphaned:
                reason = tr("the face it is bound to is gone.")
            else:
                item = self.scene.resolve(ref)
                if isinstance(item, Resolved):
                    resolved = item
                    owner = self.scene.owners.get(item.box.owner)
                    owner_kind = owner.kind if owner is not None else ""
                    other = f"{owner.label if owner else item.box.owner} ▸ {item.box.label}"
                    if owner_kind == "box":         # stage BP5: a box of faces is no board
                        resolved, reason = None, tr("a box of faces: there is nothing to joint to.")
                else:
                    reason = str(item)
        room = owner_kind == "room"
        rule, source = joints.rule(face, placing, room)
        base = replace(base, kind=rule.kind if rule is not None else "", source=source, other=other)
        if rule is None or not rule.active:
            return replace(base, state="none")
        if rule.kind == "halving":                      # not with what it is bound to: with the boards it crosses
            return self._halving(solution, copy, face, rule, replace(base, other=""), bounds)
        if source == "set" and resolved is not None and self._is_back(solution, resolved.box):
            return replace(base, state="none", reason=tr("a back panel: the rule set joins the board to the boards "
                                                         "around it, not to the back."))
        if found is None or resolved is None:
            return replace(base, state="free", reason=reason or tr("it touches no face it is bound to."))
        low = [v.value for v in copy.low]
        high = [v.value for v in copy.high]
        context = _Face(solution, copy, face, axis, sign, coord, low, high, rule, source, found[2], resolved.box,
                        resolved.side, owner_kind, other, box_in_host(solution.host, resolved.box), found[0], bounds)
        if found[2] > WALL_GAP + 1e-9:
            return replace(base, state="free", reason=tr("it is {gap} mm away from {other}.",
                                                         gap=f"{round(found[2], 1):g}", other=other))
        try:
            proposals = self._proposals(context)
        except _Unfit as unfit:
            return replace(base, state="unused", reason=str(unfit))
        first_reason = ""
        fallback = None
        for shift, proposal in proposals:
            problem, soft = self._check(context, proposal)
            if problem is None and soft is None:
                self._accept(context, proposal)
                count = len(proposal.board) + len(proposal.other)
                return replace(base, state="made", holes=count, shift=shift)
            if problem is None and fallback is None:
                fallback = (shift, proposal, soft)
            first_reason = first_reason or problem
        if fallback is not None:
            # Every position costs a board an optional hole (a runner pilot, a shelf pin moved a pitch): the first
            # such one is made and what it costs is said on the face.
            shift, proposal, soft = fallback
            self._accept(context, proposal)
            return replace(base, state="made", holes=len(proposal.board) + len(proposal.other), shift=shift,
                           reason=soft)
        return replace(base, state="refused", reason=first_reason)

    def _shaped_face(self, solution: Solution, copy: Copy, face: str, placing: str, word: str, refs: dict,
                     orphaned: set) -> FaceJoint | None:
        """Stage BP4: an edge of a shaped board that is not square to its box (at an angle, a mitre, or gone into a
        point); None for a square edge (jointed as usual, along its true length)."""
        axis, sign = solution.faces[face]
        made = copy.outline.face(face)
        if made is not None and abs(made.normal[axis] - sign) < 1e-6:
            return None
        name = solution.name
        joints = solution.spec.joints
        base = FaceJoint(name, copy.role, face, word, slot=face if face in refs else "")
        ref = refs.get(face)
        resolved, owner_kind, other, reason = None, "", "", ""
        if ref is None:
            reason = tr("it touches no face it is bound to.")
        elif ref.is_plane:
            reason = tr("a free plane: there is nothing to joint to.")
        elif face in orphaned:
            reason = tr("the face it is bound to is gone.")
        else:
            item = self.scene.resolve(ref)
            if isinstance(item, Resolved):
                resolved = item
                owner = self.scene.owners.get(item.box.owner)
                owner_kind = owner.kind if owner is not None else ""
                other = f"{owner.label if owner else item.box.owner} ▸ {item.box.label}"
            else:
                reason = str(item)
        rule, source = joints.rule(face, placing, owner_kind == "room")
        base = replace(base, kind=rule.kind if rule is not None else "", source=source, other=other)
        if rule is None or not rule.active:
            return replace(base, state="none")
        if made is None:
            return replace(base, state="free", reason=tr("the board ends in a point here: there is no edge to join."))
        if resolved is None:
            return replace(base, state="free", reason=reason)
        if solution.spec.corner(face) == "square":
            return replace(base, state="free", reason=tr("the end is cut square at the nearest point: it stands off "
                                                         "{other}.", other=other))
        angle = round(math.degrees(math.acos(min(1.0, abs(made.normal[axis])))), 1)     # off square
        kind = rule.kind
        if kind == "glue":
            return replace(base, state="made")
        if rule.wall:
            if owner_kind != "room":
                return replace(base, state="unused", reason=tr("a wall cleat or angle brackets are for the walls, the "
                                                               "floor and the ceiling."))
            shape = copy.outline.shape(copy.position)
            length = shape.edge_length(face, solution.axes["t"])
            count = _spread_count(length, rule.end, rule.spacing_or_default())
            counts = self.plan.counts[name]
            if kind == "wall_cleat":
                self._cleats.append((face, length, rule))          # counted with the copy's other cleats
            else:
                counts["bracket"] += count
            return replace(base, state="made")
        if kind == "shelf_pins":
            return replace(base, state="unused", reason=tr("shelf pins carry a board on an upright face; this edge "
                                                           "meets {other} at {angle}°.", other=other,
                                                           angle=f"{angle:g}"))
        if owner_kind == "room":
            return replace(base, state="unused", reason=tr("walls, the floor and the ceiling get no holes: choose a "
                                                           "wall cleat or angle brackets."))
        if solution.spec.corner(face) == "bisector":
            return replace(base, state="unused", reason=tr("{kind} needs a square joint; a mitre is glued (or joined "
                                                           "with biscuits by hand).", kind=kind_name(kind)))
        return replace(base, state="unused", reason=tr("{kind} needs a square joint: this edge meets {other} at "
                                                       "{angle}°; glue it.", kind=kind_name(kind), other=other,
                                                       angle=f"{angle:g}"))

    def _is_back(self, solution: Solution, box: Box) -> bool:
        """A cabinet's back panel, or a bound board standing as a back (facing the front of its host)."""
        if box.group == "back":
            return True
        owner = self.scene.owners.get(box.owner)
        if owner is None or owner.kind != "bound":
            return False
        if box.owner in self.placings:              # what that board is (a divider across the depth is no back)
            return self.placings[box.owner] == "back"
        return solution.axes.get("t") != 1 and _host_axis(solution, box, box.thickness_axis) == 1

    # ------------------------------------------------------------------ what a rule makes
    def _proposals(self, f: _Face) -> list[tuple[float, _Proposal]]:
        rule = f.rule
        kind = rule.kind
        if f.ext is None:
            raise _Unfit(tr("{other} is not square to the board.", other=f.other))
        if f.owner_kind == "room":
            if not rule.wall:
                raise _Unfit(tr("walls, the floor and the ceiling get no holes: choose a wall cleat or angle "
                                "brackets."))
            return [(0.0, self._wall(f))]
        if rule.wall:
            raise _Unfit(tr("a wall cleat or angle brackets are for the walls, the floor and the ceiling."))
        if f.owner_kind == "solid":
            if kind == "glue":
                return [(0.0, self._glue(f))]
            raise _Unfit(tr("Freeniture drills panels only: join a solid-wood part with glue (or drill the joint by "
                            "hand)."))
        if f.nb.group in ("front", "drawer"):
            raise _Unfit(tr("doors, drawers and drawer fronts move; a bound part is not jointed to them."))
        if kind == "glue":
            return [(0.0, self._glue(f))]
        if kind == "groove":
            return [(0.0, self._groove(f))]
        if kind == "tab":
            return [(shift, self._tab(f, shift)) for shift in SHIFTS]
        self._drilled_gap(f)
        if kind == "shelf_pins":
            return [(0.0, self._pins(f))]
        return [(shift, getattr(self, f"_{kind}")(f, shift)) for shift in SHIFTS]

    def _overlap(self, f: _Face, axis: int) -> tuple[float, float]:
        lo, hi = f.ext
        low, high = f.bounds if f.bounds is not None else (f.low, f.high)     # BP4: a shaped board's true face
        start, stop = max(low[axis], lo[axis]), min(high[axis], hi[axis])
        if stop - start < 1.0:
            raise _Unfit(tr("the board does not meet {other}.", other=f.other))
        return start, stop

    def _drilled_gap(self, f: _Face) -> None:
        allowed = PIN_PLAY if f.rule.kind == "shelf_pins" else CONTACT
        if f.gap < -CONTACT:
            raise _Unfit(tr("the board reaches {reach} mm into {other}: only a groove takes that.",
                            reach=f"{round(-f.gap, 1):g}", other=f.other))
        if f.gap > allowed + 1e-9:
            raise _Unfit(tr("it is {gap} mm away from {other}.", gap=f"{round(f.gap, 1):g}", other=f.other))

    def _t_joint(self, f: _Face) -> tuple[float, float, float, float]:
        """An edge against the other board's face: (start and end of the joint, the board's and the other board's
        thickness)."""
        kind = kind_name(f.rule.kind)
        if not f.edge:
            raise _Unfit(tr("{kind}: only the edge of the board against the face of another board.", kind=kind))
        lo, hi = f.ext
        other_axis = _host_axis(f.solution, f.nb, f.nb.thickness_axis)
        if other_axis != f.axis:
            raise _Unfit(tr("{kind}: only the edge of the board against the face of another board.", kind=kind))
        t = f.t
        if lo[t] > f.low[t] + CONTACT or hi[t] < f.high[t] - CONTACT:
            raise _Unfit(tr("the edge of the board is not fully on {other}.", other=f.other))
        j0, j1 = self._overlap(f, f.j)
        return j0, j1, f.high[t] - f.low[t], hi[f.axis] - lo[f.axis]

    def _thick(self, f: _Face, minimum: float, board: float, other: float | None = None,
               other_minimum: float | None = None) -> None:
        checks = [(self._label(f), board, minimum)]
        if other is not None:
            checks.append((f.other, other, minimum if other_minimum is None else other_minimum))
        for name, thickness, minimum in checks:
            if thickness < minimum - 1e-9:
                raise _Unfit(tr("{kind}: the boards must be at least {minimum} mm thick ({part} is {thickness} mm).",
                                kind=kind_name(f.rule.kind), minimum=f"{minimum:g}", part=name,
                                thickness=f"{round(thickness, 1):g}"))

    def _label(self, f: _Face) -> str:
        return self.plan.labels.get(f.solution.name, f.solution.name)

    def _point(self, f: _Face, along: float) -> list[float]:
        point = [0.0, 0.0, 0.0]
        point[f.axis] = f.coord
        point[f.j] = along
        point[f.t] = (f.low[f.t] + f.high[f.t]) / 2
        return point

    def _board_hole(self, f: _Face, face: str, point: list[float], purpose: str, diameter: float, depth: float,
                    joint: str, through: bool = False, counter: tuple = (0.0, 0.0)) -> Hole:
        return _hole(f.copy.role, f.low, f.size, face, point, purpose, diameter, depth, joint, through, counter)

    def _other_hole(self, f: _Face, face: str, point: list[float], purpose: str, diameter: float, depth: float,
                    joint: str, through: bool = False, counter: tuple = (0.0, 0.0)) -> Hole:
        lo, hi = f.ext
        size = [hi[i] - lo[i] for i in range(3)]
        hole = _hole(f.nb.role, list(lo), size, face, point, purpose, diameter, depth, joint, through, counter)
        return self._to_other(f, hole)

    def _to_other(self, f: _Face, hole: Hole) -> Hole:
        """A hole made in host axes (relative to the other board's host-aligned box) in that board's own frame."""
        lo, _ = f.ext
        host = f.solution.host.frame
        world = host.world([lo[i] + hole.origin[i] for i in range(3)])
        local = f.nb.frame.local(world)
        origin = [local[i] - f.nb.low[i].value for i in range(3)]
        vector = f.nb.frame.local_direction(host.direction(hole.direction))
        direction = [float(round(v)) if abs(v) > 0.5 else 0.0 for v in vector]
        axis = next(i for i in range(3) if direction[i])
        face = f"{AXIS[axis]}{'-' if direction[axis] > 0 else '+'}"
        origin[axis] = 0.0 if face[1] == "-" else f.nb.size(axis)
        return replace(hole, face=face, origin=tuple(_round_mm(v) for v in origin), direction=tuple(direction))

    def _hidden(self, f: _Face) -> tuple[str, float]:
        """The board's hidden large face (the one that is not its good face, which comes from where the board is unless
        the part chooses it) and its coordinate."""
        reference = f.solution.good_face(f.copy)
        hidden = "t1" if reference == "t2" else "t2"
        axis, sign = f.solution.faces[hidden]
        return f"{AXIS[axis]}{'+' if sign > 0 else '-'}", f.high[axis] if sign > 0 else f.low[axis]

    # ------------------------------------------------------------------ the kinds
    def _minifix(self, f: _Face, shift: float) -> _Proposal:
        j0, j1, board_t, other_t = self._t_joint(f)
        cam, cam_a, cam_least = f.cam
        self._thick(f, cam_least, board_t, other_t)
        if f.size[f.axis] < cam_a + cam / 2 + MIN_WALL - 1e-9:      # the board behind the edge holds the housing
            raise _Unfit(tr("the board is too narrow for the cam housing ({size} mm from the edge).",
                            size=f"{cam_a:g}"))
        rule, length = f.rule, j1 - j0
        proposal = _Proposal()
        hidden, hidden_at = self._hidden(f)
        inward = -f.sign
        face_depth = _blind(f.dowels[2], other_t)
        cams = [_moved(position, shift, length)
                for position in joint_positions("minifix", length, rule.end, rule.spacing)]
        for index, position in enumerate(cams, 1):
            joint = f"{f.copy.role}-{f.face}-{index}"
            point = self._point(f, j0 + position)
            housing = list(point)
            housing[f.axis] = f.coord + inward * cam_a
            housing[f.t] = hidden_at
            proposal.board.append(self._board_hole(f, hidden, housing, "cam_housing", cam,
                                                   _blind(board_t / 2 + 4.5, board_t), joint))
            proposal.board.append(self._board_hole(f, f.board_face, point, "cam_channel", MINIFIX_EDGE_HOLE,
                                                   cam_a, joint))
            proposal.other.append(self._other_hole(f, f.other_face, point, "cam_bolt", MINIFIX_BOLT[0],
                                                   _blind(MINIFIX_BOLT[1], other_t), joint))
            proposal.counts["minifix"] += 1
        if length >= 2 * rule.end + SYSTEM_PITCH:
            for index, position in _cam_dowels(cams, length):
                self._dowel_pair(f, proposal, self._point(f, j0 + position), f"{f.copy.role}-{f.face}-{index}d",
                                 face_depth)
        return proposal

    def _dowel_pair(self, f: _Face, proposal: _Proposal, point: list[float], joint: str, face_depth: float) -> None:
        diameter, length, _ = f.dowels
        proposal.board.append(self._board_hole(f, f.board_face, point, "dowel_edge", diameter,
                                               length - face_depth + 1, joint))
        proposal.other.append(self._other_hole(f, f.other_face, point, "dowel_face", diameter, face_depth, joint))
        proposal.counts["dowel"] += 1

    def _dowel(self, f: _Face, shift: float) -> _Proposal:
        if f.edge and _host_axis(f.solution, f.nb, f.nb.thickness_axis) == f.t:
            return self._edge_dowels(f, shift)
        j0, j1, board_t, other_t = self._t_joint(f)
        diameter, dowel_length, face = f.dowels
        self._thick(f, diameter + 6, board_t)
        face_depth = _blind(face, other_t)
        if face_depth < DOWEL_MIN_FACE - 1e-9:
            raise _Unfit(tr("{other} is {thickness} mm: the dowel hole could only be {depth} mm deep.",
                            other=f.other, thickness=f"{round(other_t, 1):g}", depth=f"{face_depth:g}"))
        if f.size[f.axis] < dowel_length - face_depth + 1 + MIN_WALL - 1e-9:
            raise _Unfit(tr("the board is too narrow for the dowels."))
        rule, length = f.rule, j1 - j0
        proposal = _Proposal()
        for index, position in enumerate(joint_positions("dowel", length, rule.end, rule.spacing), 1):
            point = self._point(f, j0 + _moved(position, shift, length))
            self._dowel_pair(f, proposal, point, f"{f.copy.role}-{f.face}-{index}", face_depth)
        return proposal

    def _edge_dowels(self, f: _Face, shift: float) -> _Proposal:
        """Two edges in one plane: half a dowel in each (like the two boards of an L corner)."""
        lo, hi = f.ext
        t = f.t
        middle = (f.low[t] + f.high[t]) / 2
        diameter, dowel_length, _ = f.dowels
        depth = dowel_length / 2                    # half the dowel in each edge (8×30: 15 mm, the cabinets' L corner)
        if not lo[t] + diameter / 2 + 3 <= middle <= hi[t] - diameter / 2 - 3:
            raise _Unfit(tr("the edges of the two boards do not line up."))
        board_t = f.high[t] - f.low[t]
        self._thick(f, diameter + 6, board_t, hi[t] - lo[t])
        if min(f.size[f.axis], hi[f.axis] - lo[f.axis]) < depth + MIN_WALL - 1e-9:
            raise _Unfit(tr("the board is too narrow for the dowels."))
        j0, j1 = self._overlap(f, f.j)
        rule, length = f.rule, j1 - j0
        proposal = _Proposal()
        for index, position in enumerate(joint_positions("dowel", length, rule.end, rule.spacing), 1):
            point = self._point(f, j0 + _moved(position, shift, length))
            joint = f"{f.copy.role}-{f.face}-{index}"
            proposal.board.append(self._board_hole(f, f.board_face, point, "dowel_edge", diameter, depth, joint))
            proposal.other.append(self._other_hole(f, f.other_face, point, "dowel_edge", diameter, depth, joint))
            proposal.counts["dowel"] += 1
        return proposal

    def _confirmat(self, f: _Face, shift: float) -> _Proposal:
        j0, j1, board_t, other_t = self._t_joint(f)
        self._thick(f, CONFIRMAT_PILOT + 6, board_t, other_t, CONFIRMAT_OTHER)
        if other_t > CONFIRMAT_MAX + 1e-9:
            raise _Unfit(tr("{other} is {thickness} mm: a 7×{length} confirmat screw holds boards up to {maximum} mm.",
                            other=f.other, thickness=f"{round(other_t, 1):g}", length=f"{CONFIRMAT_LENGTH:g}",
                            maximum=f"{CONFIRMAT_MAX:g}"))
        pilot = CONFIRMAT_LENGTH - other_t + 2
        if f.size[f.axis] < pilot + MIN_WALL - 1e-9:
            raise _Unfit(tr("the board is too narrow for the confirmat screws."))
        rule, length = f.rule, j1 - j0
        proposal = _Proposal()
        outer = f.board_face            # the other board's far face looks the same way as this edge
        for index, position in enumerate(joint_positions("confirmat", length, rule.end, rule.spacing), 1):
            point = self._point(f, j0 + _moved(position, shift, length))
            self._screw_head_free(f, point)
            joint = f"{f.copy.role}-{f.face}-{index}"
            proposal.other.append(self._other_hole(f, outer, point, "confirmat_through", CONFIRMAT_THROUGH, other_t,
                                                   joint, through=True, counter=CONFIRMAT_HEAD))
            proposal.board.append(self._board_hole(f, f.board_face, point, "confirmat_pilot", CONFIRMAT_PILOT, pilot,
                                                   joint))
            proposal.counts["confirmat"] += 1
        return proposal

    def _screw_head_free(self, f: _Face, point: list[float]) -> None:
        """The far face of the other board must be free where a screw head goes in."""
        lo, hi = f.ext
        probe = list(point)
        probe[f.axis] = (hi if f.sign > 0 else lo)[f.axis] + f.sign * 0.5
        world = f.solution.host.frame.world(probe)
        for (owner, role), box in self.scene.boxes.items():
            if box is f.nb or box.kind != "solid" or box.owner == "":
                continue
            local = box.frame.local(world)
            if all(box.low[i].value + 1e-6 < local[i] < box.high[i].value - 1e-6 for i in range(3)):
                found = self.scene.owners.get(owner)
                raise _Unfit(tr("the screw heads would be under {part}: they cannot be driven in.",
                                part=f"{found.label if found else owner} ▸ {box.label}"))

    def _pins(self, f: _Face) -> _Proposal:
        if not f.edge or f.t != 2 or f.axis == 2:
            raise _Unfit(tr("shelf pins carry a lying board against an upright face."))
        j0, j1, board_t, other_t = self._t_joint(f)
        depth = _blind(SHELF_PIN_DEPTH, other_t)
        if depth < 8 - 1e-9:
            raise _Unfit(tr("{other} is {thickness} mm: the shelf pin hole could only be {depth} mm deep.",
                            other=f.other, thickness=f"{round(other_t, 1):g}", depth=f"{depth:g}"))
        rule = f.rule
        rows = [row for row in self._pin_rows(f, rule.line) if j0 + PIN_INSIDE - 1e-9 <= row <= j1 - PIN_INSIDE + 1e-9]
        if len(rows) < 2:
            if (j1 - j0) - 2 * rule.line >= SYSTEM_PITCH:
                rows = [j0 + rule.line, j1 - rule.line]
            else:
                rows = [(j0 + j1) / 2]
        base = f.low[2] - SHELF_PIN_DROP
        heights = [(base, "shelf_pin")]
        zone_low, zone_high = self._zone(f)
        if base - SHELF_PIN / 2 < zone_low - 1e-9:
            # The pin holes would be behind the end of the board below (or run off the other board's end).
            raise _Unfit(tr("there is no room for shelf pins under the board: what is below it is only {gap} mm lower "
                            "(shelf pins need {minimum} mm); raise the board or let it rest there.",
                            gap=f"{round(max(f.low[2] - zone_low, 0.0), 1):g}",
                            minimum=f"{SHELF_PIN_DROP + SHELF_PIN / 2:g}"))
        for k in range(1, rule.steps + 1):
            for z in (base - k * SYSTEM_PITCH, base + k * SYSTEM_PITCH):
                if z - SHELF_PIN / 2 >= zone_low + PIN_ZONE and z + SHELF_PIN_DROP + board_t <= zone_high - PIN_ZONE:
                    heights.append((z, "shelf_pin_adjust"))
        proposal = _Proposal()
        joint = f"{f.copy.role}-{f.face}-pins"
        for z, purpose in sorted(heights):
            for row in rows:
                point = [0.0, 0.0, z]
                point[f.axis] = f.coord
                point[f.j] = round(row, 3)
                proposal.other.append(self._other_hole(f, f.other_face, point, purpose, SHELF_PIN, depth, joint))
        proposal.counts["shelf_pin"] += len(rows)
        return proposal

    def _pin_rows(self, f: _Face, line: float) -> list[float]:
        """The other board's 32 mm rows along the joint: a cabinet's own (37 mm from its front, 37 mm in front of its
        back), else ``line`` in from the board's own front and back."""
        lo, hi = f.ext
        j = f.j
        owner = self.scene.owners.get(f.nb.owner)
        if owner is not None and owner.kind == "cabinet" and f.nb.owner in self.cabinets \
                and _host_axis(f.solution, f.nb, 1) == j:
            cabinet = self.cabinets[f.nb.owner][0]
            rows = []
            for y in (line, cabinet.interior_depth - line):
                local = list(f.nb.low[i].value for i in range(3))
                local[1] = y
                world = f.nb.frame.world(local)
                rows.append(f.solution.host.frame.local(world)[j])
            return sorted(rows)
        return [lo[j] + line, hi[j] - line]

    def _zone(self, f: _Face) -> tuple[float, float]:
        """How far adjustment pins may go: up to the boards above and below this one at the joint."""
        lo, hi = f.ext
        low, high = lo[2], hi[2]
        j0, j1 = max(f.low[f.j], lo[f.j]), min(f.high[f.j], hi[f.j])
        near = sorted((f.coord, f.coord - f.sign * 60.0))
        for (owner, role), box in self.scene.boxes.items():
            if box is f.nb or box.kind != "solid" or box.owner == "" or (owner == f.solution.name
                                                                       and role == f.copy.role):
                continue
            extent = box_in_host(f.solution.host, box)
            if extent is None:
                continue
            b_lo, b_hi = extent
            if b_hi[f.j] <= j0 + 1e-6 or b_lo[f.j] >= j1 - 1e-6:
                continue
            if b_hi[f.axis] <= near[0] + 1e-6 or b_lo[f.axis] >= near[1] - 1e-6:
                continue
            if b_hi[2] <= f.low[2] + 1e-6:
                low = max(low, b_hi[2])
            elif b_lo[2] >= f.high[2] - 1e-6:
                high = min(high, b_lo[2])
        return low, high

    def _groove(self, f: _Face) -> _Proposal:
        if not f.edge:
            raise _Unfit(tr("a groove takes the edge of the board."))
        reach = -f.gap
        if reach < MIN_REACH - 1e-9:
            raise _Unfit(tr("a groove needs the board to reach into {other}: give the gap a negative value (e.g. −7 "
                            "mm).", other=f.other))
        lo, hi = f.ext
        if _host_axis(f.solution, f.nb, f.nb.thickness_axis) != f.axis:
            raise _Unfit(tr("{kind}: only the edge of the board against the face of another board.",
                            kind=kind_name("groove")))
        other_t = hi[f.axis] - lo[f.axis]
        depth = reach + BACK_GROOVE_PLAY
        if other_t - depth < GROOVE_WALL - 1e-9:
            raise _Unfit(tr("the groove would leave less than {minimum} mm of {other}.", minimum=f"{GROOVE_WALL:g}",
                            other=f.other))
        t, j = f.t, f.j
        j0, j1 = self._overlap(f, j)
        surface = (lo if f.sign > 0 else hi)[f.axis]          # the other board's face at this edge
        low, high = [0.0] * 3, [0.0] * 3
        low[f.axis], high[f.axis] = sorted((surface, surface + f.sign * depth))
        low[t], high[t] = f.low[t] - f.rule.play / 2, f.high[t] + f.rule.play / 2
        low[j], high[j] = j0, j1
        kind = ""
        # November 2026: a back flush with the other board's rear edge runs out of it by its play at most: the groove
        # is open there, a rabbet (as a cabinet's back in a rabbet).
        out_low, out_high = lo[t] - low[t], high[t] - hi[t]
        if max(out_low, out_high) > 1e-6 and max(out_low, out_high) <= f.rule.play / 2 + 1e-6 \
                and high[t] - low[t] - max(out_low, 0.0) - max(out_high, 0.0) > 1e-6:
            low[t], high[t] = max(low[t], lo[t]), min(high[t], hi[t])
            kind = "back_rabbet"
        if low[t] < lo[t] - 1e-6 or high[t] > hi[t] + 1e-6:
            raise _Unfit(tr("the edge of the board is not fully on {other}.", other=f.other))
        proposal = _Proposal()
        proposal.other.append(self._groove_in_other(f, low, high, kind=kind))
        return proposal

    def _groove_in_other(self, f: _Face, low: list[float], high: list[float], axis: int | None = None, sign: int = 0,
                         kind: str = "", cutter: float = 0.0) -> Groove:
        """A groove (host axes) in the other board's own frame, entered going ``sign`` along ``axis`` (the face's)."""
        host = f.solution.host.frame
        corners = [f.nb.frame.local(host.world(point)) for point in (low, high)]
        local_low = [min(c[i] for c in corners) - f.nb.low[i].value for i in range(3)]
        local_high = [max(c[i] for c in corners) - f.nb.low[i].value for i in range(3)]
        axis, sign = (f.axis, f.sign) if axis is None else (axis, sign)
        vector = f.nb.frame.local_direction(host.direction([float(sign) if i == axis else 0.0 for i in range(3)]))
        axis = max(range(3), key=lambda i: abs(vector[i]))
        face = f"{AXIS[axis]}{'-' if vector[axis] > 0 else '+'}"
        return Groove(f.nb.role, face, tuple(_round_mm(v) for v in local_low), tuple(_round_mm(v) for v in local_high),
                      kind, cutter)

    # ------------------------------------------------------------------ interlocking joints (CNC)
    def _board_groove(self, f: _Face, face: str, low: list[float], high: list[float], kind: str) -> Groove:
        return Groove(f.copy.role, face, tuple(_round_mm(low[i] - f.low[i]) for i in range(3)),
                      tuple(_round_mm(high[i] - f.low[i]) for i in range(3)), kind, f.rule.cutter)

    def _dog_bone(self, f: _Face, face: str, corner: list[float], inward: dict, joint: str, other: bool = False
                  ) -> Hole:
        """A through hole the size of the cutter at a slot's inner corner (``inward``: {axis: +-1} into the slot), its
        circle through the corner: the square edge of the other board seats right into it."""
        offset = f.rule.cutter / 2 / math.sqrt(2)
        point = list(corner)
        for axis, direction in inward.items():
            point[axis] += direction * offset
        if other:
            return self._other_hole(f, face, point, "dog_bone", f.rule.cutter, 0.0, joint, through=True)
        return self._board_hole(f, face, point, "dog_bone", f.rule.cutter, 0.0, joint, through=True)

    def _cutter_fits(self, f: _Face, width: float) -> None:
        if f.rule.cutter > width + 1e-9:
            raise _Unfit(tr("the Ø{cutter} mm cutter is wider than the {width} mm slot.", cutter=f"{f.rule.cutter:g}",
                            width=f"{round(width, 1):g}"))

    def _wall_beside(self, name: str, slot: tuple[float, float], board: tuple[float, float]) -> None:
        if slot[0] < board[0] + SLOT_WALL - 1e-9 or slot[1] > board[1] - SLOT_WALL + 1e-9:
            raise _Unfit(tr("{part}: less than {minimum} mm would be left beside the slot.", part=name,
                            minimum=f"{SLOT_WALL:g}"))

    def _halving(self, solution: Solution, copy: Copy, face: str, rule: JointRule, base: FaceJoint,
                 bounds: tuple | None) -> FaceJoint:
        """Cross-halving slots from this edge with every board that crosses the board here (made once per pair)."""
        if face in ("t1", "t2"):
            return replace(base, state="unused", reason=tr("cross-halving slots are cut from an edge of the board."))
        axis, sign = solution.faces[face]
        t = solution.axes["t"]
        j = 3 - axis - t
        low = [v.value for v in copy.low]
        high = [v.value for v in copy.high]
        crossings = self._crossings(solution, copy, axis, t, j, low, high)
        if not crossings:
            return replace(base, state="free", reason=tr("it crosses no board along this edge."))
        name = solution.name
        saved = ({key: len(items) for key, items in self.plan.items_of.items()}, len(self.plan.made[name]),
                 set(self.crossed))
        others, count = [], 0
        for number, (box, owner_kind, other, ext) in enumerate(crossings, 1):
            others.append(other)
            f = _Face(solution, copy, face, axis, sign, (high if sign > 0 else low)[axis], low, high, rule,
                      base.source, 0.0, box, "", owner_kind, other, ext, "", bounds)
            pair = frozenset(((name, copy.role), (box.owner, box.role)))
            try:
                self._halving_partner(f)
                if pair in self.crossed:            # made from the other board's rule (or this board's other edge)
                    continue
                proposal = self._halving_slots(f, number)
            except _Unfit as unfit:
                self._restore(name, saved)
                return replace(base, other=other, state="unused", reason=str(unfit))
            problem, _ = self._check(f, proposal)
            if problem:
                self._restore(name, saved)
                return replace(base, other=other, state="refused", reason=problem)
            self._accept(f, proposal)
            self.crossed.add(pair)
            count += len(proposal.board) + len(proposal.other)
        return replace(base, other=" · ".join(dict.fromkeys(others)), state="made", holes=count)

    def _restore(self, name: str, saved: tuple) -> None:
        """Every slot of a cross-halving edge, or none: what its earlier crossings made is taken back."""
        lengths, made, crossed = saved
        for key in list(self.plan.items_of):
            if key in lengths:
                del self.plan.items_of[key][lengths[key]:]
            else:
                del self.plan.items_of[key]
        del self.plan.made[name][made:]
        self.crossed = crossed

    def _crossings(self, solution: Solution, copy: Copy, axis: int, t: int, j: int, low: list[float],
                   high: list[float]) -> list[tuple]:
        """(box, owner kind, name, extent) of the panels that cross the copy at a right angle along ``axis``: through
        its thickness, the copy through theirs (cabinet boards and bound boards; not doors and drawers)."""
        found = []
        for (owner, role), box in self.scene.boxes.items():
            if box.kind != "solid" or box.owner == "" or (owner == solution.name and role == copy.role):
                continue
            item = self.scene.owners.get(owner)
            if item is None or item.kind not in ("bound", "cabinet") or box.group in ("front", "drawer"):
                continue
            if _host_axis(solution, box, box.thickness_axis) != j:
                continue
            extent = box_in_host(solution.host, box)
            if extent is None:
                continue
            lo, hi = extent
            if lo[t] > low[t] + CONTACT or hi[t] < high[t] - CONTACT:
                continue
            if lo[j] < low[j] - CONTACT or hi[j] > high[j] + CONTACT:
                continue
            if min(high[axis], hi[axis]) - max(low[axis], lo[axis]) <= CONTACT:
                continue
            found.append((box, item.kind, f"{item.label} ▸ {box.label}", extent))
        return sorted(found, key=lambda found_item: found_item[3][0][j])

    def _halving_partner(self, f: _Face) -> None:
        """A bound board that crosses this one with a cross-halving rule of its own must be slotted from the opposite
        edge (a rule on its edge facing the same way, and none on the opposite one, is refused)."""
        other = self.solutions.get(f.nb.owner) if f.owner_kind == "bound" else None
        if other is None or other.spec.joints is None or not other.copies:
            return
        placing = self.placings.get(other.name, "partition")
        mine = f.solution.host.frame.direction([float(f.sign) if i == f.axis else 0.0 for i in range(3)])
        ways = set()
        for face in FACES[:4]:
            rule, _ = other.spec.joints.rule(face, placing, False)
            if rule is None or rule.kind != "halving":
                continue
            axis, sign = other.faces[face]
            vector = other.host.frame.direction([float(sign) if i == axis else 0.0 for i in range(3)])
            dot = sum(mine[i] * vector[i] for i in range(3))
            if abs(dot) > 1 - PARALLEL:
                ways.add(1 if dot > 0 else -1)
        if ways == {1}:
            raise _Unfit(tr("{other} is slotted from the same edge: two boards that cross are slotted from opposite "
                            "edges.", other=f.other))

    def _halving_slots(self, f: _Face, number: int) -> _Proposal:
        rule, axis, sign, t, j = f.rule, f.axis, f.sign, f.t, f.j
        lo, hi = f.ext
        start, stop = max(f.low[axis], lo[axis]), min(f.high[axis], hi[axis])
        if (stop - start) / 2 < rule.cutter - 1e-9:
            raise _Unfit(tr("the boards cross over only {length} mm: too little for cross-halving slots.",
                            length=f"{round(stop - start, 1):g}"))
        middle = _round_mm((start + stop) / 2)
        play = rule.play / 2
        # This board: from its edge to the middle, the other board's thickness (and the play) wide, through it.
        mine_low, mine_high = list(f.low), list(f.high)
        if sign > 0:
            mine_low[axis] = middle
        else:
            mine_high[axis] = middle
        mine_low[j], mine_high[j] = lo[j] - play, hi[j] + play
        # The other board: from its opposite edge to the middle, this board's thickness wide.
        theirs_low, theirs_high = list(lo), list(hi)
        if sign > 0:
            theirs_high[axis] = middle
        else:
            theirs_low[axis] = middle
        theirs_low[t], theirs_high[t] = f.low[t] - play, f.high[t] + play
        span = f.bounds if f.bounds is not None else (f.low, f.high)
        self._wall_beside(self._label(f), (mine_low[j], mine_high[j]), (span[0][j], span[1][j]))
        self._wall_beside(f.other, (theirs_low[t], theirs_high[t]), (lo[t], hi[t]))
        self._cutter_fits(f, min(mine_high[j] - mine_low[j], theirs_high[t] - theirs_low[t]))
        hidden, _ = self._hidden(f)
        joint = f"{f.copy.role}-{f.face}-x{number}"
        proposal = _Proposal()
        proposal.board.append(self._board_groove(f, hidden, mine_low, mine_high, "halving"))
        corner = list(mine_low)
        corner[axis] = middle
        for at, inward in ((mine_low[j], 1), (mine_high[j], -1)):
            corner[j] = at
            proposal.board.append(self._dog_bone(f, hidden, corner, {axis: sign, j: inward}, joint))
        across = f"{AXIS[j]}-"
        proposal.other.append(self._groove_in_other(f, theirs_low, theirs_high, j, 1, "halving", rule.cutter))
        corner = list(theirs_low)
        corner[axis] = middle
        for at, inward in ((theirs_low[t], 1), (theirs_high[t], -1)):
            corner[t] = at
            proposal.other.append(self._dog_bone(f, across, corner, {axis: -sign, t: inward}, joint + "o", True))
        return proposal

    def _tab(self, f: _Face, shift: float) -> _Proposal:
        """Tabs left on the edge, reaching through the other board; through slots for them in it."""
        kind = kind_name("tab")
        if not f.edge or _host_axis(f.solution, f.nb, f.nb.thickness_axis) != f.axis:
            raise _Unfit(tr("{kind}: only the edge of the board against the face of another board.", kind=kind))
        rule, axis, sign, t, j = f.rule, f.axis, f.sign, f.t, f.j
        lo, hi = f.ext
        other_t = hi[axis] - lo[axis]
        reach = -f.gap
        if abs(reach - other_t) > CONTACT + 1e-9:
            raise _Unfit(tr("tabs go through {other}: let the board reach through it (a gap of −{thickness} mm).",
                            other=f.other, thickness=f"{round(other_t, 1):g}"))
        if lo[t] > f.low[t] + CONTACT or hi[t] < f.high[t] - CONTACT:
            raise _Unfit(tr("the edge of the board is not fully on {other}.", other=f.other))
        play = rule.play / 2
        slot_t = (f.low[t] - play, f.high[t] + play)
        self._wall_beside(f.other, slot_t, (lo[t], hi[t]))
        self._cutter_fits(f, slot_t[1] - slot_t[0])
        j0, j1 = self._overlap(f, j)
        j0, j1 = max(j0, lo[j] + SLOT_WALL + play), min(j1, hi[j] - SLOT_WALL - play)
        length = j1 - j0
        if length < rule.tab - 1e-9:
            raise _Unfit(tr("the joint is too short for a {tab} mm tab.", tab=f"{rule.tab:g}"))
        half = rule.tab / 2
        centres = [min(max(_moved(position, shift, length), half), length - half)
                   for position in joint_positions("tab", length, rule.end, rule.spacing_or_default())]
        tabs = [(_round_mm(j0 + c - half), _round_mm(j0 + c + half)) for c in centres]
        if any(b[0] - a[1] < rule.cutter + 1.0 - 1e-9 for a, b in zip(tabs, tabs[1:])):
            raise _Unfit(tr("the tabs are too close together: give them a larger spacing."))
        span = f.bounds if f.bounds is not None else (f.low, f.high)
        edge0, edge1 = span[0][j], span[1][j]
        bottom = f.coord - sign * reach                      # the other board's near face: the notches' bottom
        hidden, _ = self._hidden(f)
        proposal = _Proposal()
        cuts = [edge0] + [v for tab in tabs for v in tab] + [edge1]
        for begin, end in zip(cuts[::2], cuts[1::2]):        # the notches: the edge between (and beside) the tabs
            if end - begin < 1e-6:
                continue
            low, high = list(f.low), list(f.high)
            low[axis], high[axis] = sorted((bottom, f.coord))
            low[j], high[j] = begin, end
            proposal.board.append(self._board_groove(f, hidden, low, high, "notch"))
        notch_joint = f"{f.copy.role}-{f.face}-tabs"
        corner = list(f.low)
        corner[axis] = bottom
        for begin, end in tabs:
            for at, inward, open_side in ((begin, -1, begin <= edge0 + 1e-6), (end, 1, end >= edge1 - 1e-6)):
                if not open_side:
                    corner[j] = at
                    proposal.board.append(self._dog_bone(f, hidden, corner, {axis: sign, j: inward}, notch_joint))
        for index, (begin, end) in enumerate(tabs, 1):
            joint = f"{f.copy.role}-{f.face}-{index}"
            low, high = list(lo), list(hi)
            low[j], high[j] = begin - play, end + play
            low[t], high[t] = slot_t
            proposal.other.append(self._groove_in_other(f, low, high, kind="mortise", cutter=rule.cutter))
            for corner_j, inward_j in ((low[j], 1), (high[j], -1)):
                for corner_t, inward_t in ((low[t], 1), (high[t], -1)):
                    corner = list(low)
                    corner[j], corner[t] = corner_j, corner_t
                    proposal.other.append(self._dog_bone(f, f.other_face, corner, {j: inward_j, t: inward_t}, joint,
                                                         True))
        return proposal

    def _glue(self, f: _Face) -> _Proposal:
        if abs(f.gap) > CONTACT + 1e-9:
            if f.gap < 0:
                raise _Unfit(tr("the board reaches {reach} mm into {other}: only a groove takes that.",
                                reach=f"{round(-f.gap, 1):g}", other=f.other))
            raise _Unfit(tr("it is {gap} mm away from {other}.", gap=f"{round(f.gap, 1):g}", other=f.other))
        self._overlap(f, next(i for i in range(3) if i != f.axis))
        return _Proposal()

    def _wall(self, f: _Face) -> _Proposal:
        if f.gap < -CONTACT or f.gap > WALL_GAP + 1e-9:
            raise _Unfit(tr("it is {gap} mm away from {other}.", gap=f"{round(f.gap, 1):g}", other=f.other))
        axes = [i for i in range(3) if i != f.axis]
        spans = [self._overlap(f, i) for i in axes]
        if f.edge:
            j0, j1 = spans[axes.index(f.j)]
            length = j1 - j0
        else:
            length = max(stop - start for start, stop in spans)
        rule = f.rule
        count = _spread_count(length, rule.end, rule.spacing_or_default())
        proposal = _Proposal()
        if rule.kind == "wall_cleat":
            proposal.cleats.append((f.face, length, rule))        # counted with the copy's other cleats
        else:
            proposal.counts["bracket"] += count
        return proposal

    # ------------------------------------------------------------------ checks
    def _check(self, f: _Face, proposal: _Proposal) -> tuple[str | None, str | None]:
        """(why the proposal cannot be drilled, what optional hole of a board it costs); (None, None): it fits."""
        name = f.solution.name
        problem = self._outside(f, proposal)           # stage BP4: shaped boards
        if problem:
            return problem, None
        soft = None
        if proposal.board:
            part = self._copy_part(f.solution, f.copy)
            problem, soft = self._check_boards(Boards([part]), part, self.plan.items_of.get((name, f.copy.role), []),
                                               proposal.board)
            if problem:
                return problem, None
        if not proposal.other:
            return None, soft
        owner = f.nb.owner
        if f.owner_kind == "cabinet":
            if owner not in self.cabinets:
                return tr("{other} could not be read.", other=f.other), None
            spec, elevation = self.cabinets[owner]
            before = self.plan.extra(owner)
            base = drilling_plan(spec, elevation, before)
            new = drilling_plan(spec, elevation, before + tuple(proposal.other))
            part = self._cabinet_parts(owner, spec).get(f.nb.role)
            if part is None:
                return tr("{other} could not be read.", other=f.other), None
            return (_new_blocking(base, new) or self._crossing(proposal.other, new, part),
                    soft or _new_soft(base, new))
        if f.owner_kind == "bound":
            part = board_part(f.nb.role, f.nb.label, [v.value for v in f.nb.low],
                              [f.nb.size(i) for i in range(3)], f.nb.thickness_axis if f.nb.thickness_axis >= 0 else 2)
            problem, other_soft = self._check_boards(Boards([part]), part,
                                                     self.plan.items_of.get((owner, f.nb.role), []), proposal.other)
            return problem, soft or other_soft
        return None, soft

    def _outside(self, f: _Face, proposal: _Proposal) -> str | None:
        """Stage BP4: a hole that would come out of a shaped board's angled edge (this board, or a shaped bound board
        it is joined to)."""
        checks = []
        if f.copy.shaped:
            checks.append((f.copy.outline, [v.value for v in f.copy.low], proposal.board,
                           self.plan.labels.get(f.solution.name, f.solution.name)))
        other = self.solids.get((f.nb.owner, f.nb.role)) if f.owner_kind == "bound" else None
        if other is not None:
            checks.append((other.outline, [v.value for v in other.low], proposal.other, f.other))
        for solid, low, holes, label in checks:
            for hole in list(holes):
                if isinstance(hole, Hole) and _comes_out(solid, low, hole):
                    if hole.optional:           # an adjustment pin hole yields: it is left out
                        holes.remove(hole)
                        continue
                    return tr("{part}: the {hole} hole would come out of the board's angled edge.", part=label,
                              hole=hole.name)
        return None

    def _cabinet_parts(self, owner: str, spec: Cabinet) -> dict[str, CabinetPart]:
        if owner not in self._parts_cache:
            self._parts_cache[owner] = {p.role: p for p in spec.parts()}
        return self._parts_cache[owner]

    def _check_boards(self, owner: Boards, part: CabinetPart, before: list, new: list
                      ) -> tuple[str | None, str | None]:
        holes = [item for item in before if isinstance(item, Hole)]
        grooves = [item for item in before if isinstance(item, Groove)]
        base = checked_plan(owner, holes, grooves)
        after = checked_plan(owner, holes + [i for i in new if isinstance(i, Hole)],
                             grooves + [i for i in new if isinstance(i, Groove)])
        return _new_blocking(base, after) or self._crossing(new, after, part), _new_soft(base, after)

    def _crossing(self, new: list, plan: DrillingPlan, part: CabinetPart) -> str | None:
        existing = plan.for_role(part.role)
        for hole in new:
            if not isinstance(hole, Hole):
                continue
            for other in existing:
                if other == hole:
                    continue
                if _crosses(hole, other, part.thickness_axis):
                    return tr("{part}: the {hole} hole would meet the {other} hole inside the board.",
                              part=part.display_name, hole=hole.name, other=other.name)
        return None

    def _copy_part(self, solution: Solution, copy: Copy) -> CabinetPart:
        return board_part(copy.role, _copy_text(self.plan.labels.get(solution.name, ""), copy.role,
                                                 len(solution.copies)) or copy.role,
                          [v.value for v in copy.low], copy.size, solution.axes["t"])

    def _accept(self, f: _Face, proposal: _Proposal) -> None:
        name = f.solution.name
        if proposal.board:
            self.plan.items_of.setdefault((name, f.copy.role), []).extend(proposal.board)
            self.plan.made[name].extend((name, f.copy.role, hole) for hole in proposal.board)
        if proposal.other:
            self.plan.items_of.setdefault((f.nb.owner, f.nb.role), []).extend(proposal.other)
            self.plan.made[name].extend((f.nb.owner, f.nb.role, item) for item in proposal.other)
        self.plan.counts[name].update(proposal.counts)
        self._cleats.extend(proposal.cleats)


def _comes_out(solid: Any, low: list[float], hole: Hole) -> bool:
    """Whether a hole (part-local to the box at ``low``) leaves the solid through a face it does not enter by (with its
    radius as the wood it needs around it)."""
    start = [low[i] + hole.origin[i] for i in range(3)]
    end = [start[i] + hole.direction[i] * hole.depth for i in range(3)]
    radius = max(hole.diameter, hole.counter_diameter) / 2
    for half in solid.halves:
        along = sum(half.normal[i] * hole.direction[i] for i in range(3))
        if abs(along) > 1 - 1e-6:
            continue                    # the face it enters by, or the one opposite (depth is checked elsewhere)
        reach = radius * math.sqrt(max(0.0, 1 - along * along))
        if any(half.distance(point) < reach - 0.05 for point in (start, end)):
            return True
    return False


def _blind(depth: float, thickness: float) -> float:
    return max(0.0, min(depth, thickness - MIN_WALL))


def _new_blocking(base: DrillingPlan, new: DrillingPlan) -> str | None:
    """The first issue of ``new`` that leaves a hole that cannot be drilled and that ``base`` did not have."""
    old = {(issue.code, issue.message) for issue in base.issues if issue.code in BLOCKING}
    for issue in new.issues:
        if issue.code in BLOCKING and (issue.code, issue.message) not in old:
            return issue.message
    return None


SOFT = ("skipped", "pin_moved")         # issues that cost a board an optional hole (or move a shelf pin a pitch)


def _new_soft(base: DrillingPlan, new: DrillingPlan) -> str | None:
    """The first issue of ``new`` that takes an optional hole of a board away (or moves a shelf pin) and that ``base``
    did not have: a joint position causing one is the last choice."""
    old = {(issue.code, issue.message) for issue in base.issues if issue.code in SOFT}
    for issue in new.issues:
        if issue.code in SOFT and (issue.code, issue.message) not in old:
            return issue.message
    return None


def plan_joints(scene: Scene, solutions: Iterable[Solution],
                cabinets: dict[str, tuple[Cabinet, float]] | None = None) -> JointPlan:
    """Every joint of the bound parts (``solutions`` in dependency order; ``scene`` with their boards in it;
    ``cabinets``: {FreeCAD name: (specification, elevation)} for the cabinets' own holes)."""
    planner = _Planner(scene, dict(cabinets or {}))
    solutions = list(solutions)
    for solution in solutions:                          # stage BP4: every shaped board, for the holes made in it
        for copy in solution.copies if solution.ok else ():
            if copy.shaped:
                planner.solids[(solution.name, copy.role)] = copy
        if solution.ok and solution.copies and solution.host is not None:
            planner.placings[solution.name] = placing_of(solution, scene)
            planner.solutions[solution.name] = solution
    for solution in solutions:
        planner.part(solution)
    return planner.plan


def refusal(before: JointPlan | None, after: JointPlan, key: str) -> str | None:
    """Why a new or changed bound part (``key`` in ``after``) cannot be made with its joints: a face of its own that is
    refused or whose explicit rule does not fit, or a joint of another bound part that it would take away."""
    problems = after.messages(key)
    if problems:
        return problems[0]
    if before is None:
        return None
    for part in before.parts:
        if part == key:
            continue
        now = {(face.copy, face.face): face for face in after.face_list(part)}
        for face in before.face_list(part):
            if face.state != "made":
                continue
            found = now.get((face.copy, face.face))
            if found is not None and found.state != "made":
                return tr("{part} ▸ {face} would lose its joint: {reason}",
                          part=_copy_text(before.labels.get(part, part), face.copy, before.copies.get(part, 1)),
                          face=found.word, reason=found.reason or tr(STATE_NAMES[found.state]))
    return None


def has_joints(specs: Iterable[Any]) -> bool:
    return any(getattr(spec, "joints", None) is not None for spec in specs)


__all__ = ["Boards", "FaceJoint", "JointPlan", "board_part", "face_word", "face_words", "has_joints", "kind_name",
           "closes_carcass", "placing_of", "plan_joints", "refusal"]
