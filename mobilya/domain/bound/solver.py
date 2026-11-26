"""Solving bound parts (stage BP1): from their faces to boards, in dependency order. Pure Python.

``solve(scene, spec)`` finds the host frame (the frame of the object of the first face, ``start``), turns every
referenced face into a plane of that frame (``Plane``: an axis, the side it looks to and its coordinate as a
``Lin``), checks the three directions are across each other and every face is parallel to the host's axes (faces at
an angle make a board with a true outline: stage BP4, ``angled``), and computes each copy's box. A face whose part is
gone is an **orphan**: its last plane (``Memory``) is used, so the board keeps its size and place, and the reason is
reported; it reattaches as soon as the part is back. ``solve_all`` solves several bound parts in dependency order
(a bound part on a bound part), the parts bound to each other in a circle are refused. ``nearest_faces`` finds the
nearest face around a point in each of the six directions (the click of BP2 builds on it).
"""
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from mobilya.i18n import tr
from .geometry import AXES, PARALLEL, SIDES, SIZE_PROPERTIES, TOLERANCE, Box, Frame, Lin, Plane, Slant, dot, side_axis, \
    side_of
from .board import Board, against_faces, good_face
from .scene import TURNED, Resolved, Scene, bound_owner, face_label
from .spec import MAX_SIZE, BoundPart, FaceRef, copy_role

OK, ORPHAN, ERROR = "ok", "orphan", "error"
STATES = (OK, ORPHAN, ERROR)
OVERLAP = 0.5            # mm: a copy reaching this far into another part in every direction is reported
MIN_SAW = 10.0           # mm: the narrowest board a panel saw cuts, finished and without its edge bands
ALIGN_OFFSET = {"above": 0.0, "centre": -0.5, "below": -1.0}


class NotParallel(ValueError):
    pass


@dataclass(frozen=True)
class Host:
    """The frame a bound part stands in: the frame of the object of its first face."""
    owner: str
    label: str
    frame: Frame
    origin: tuple[Lin, Lin, Lin]
    placement: str | None = None       # the container binds its whole Placement to this (None: constant)


@dataclass(frozen=True)
class Memory:
    """Where the faces were last time (host frame coordinates), so an orphan keeps its place."""
    frame: Frame | None = None
    host: str = ""
    planes: dict = field(default_factory=dict, hash=False)    # face text -> {axis, sign, coord, label}

    def to_json(self) -> dict[str, Any]:
        return {"frame": self.frame.to_json() if self.frame is not None else None, "host": self.host,
                "planes": {key: dict(value) for key, value in sorted(self.planes.items())}}

    @classmethod
    def from_json(cls, data: Any) -> "Memory":
        if not isinstance(data, dict):
            return cls()
        planes = {}
        for key, value in (data.get("planes") or {}).items():
            try:
                planes[str(key)] = {"axis": int(value["axis"]), "sign": int(value["sign"]),
                                    "coord": float(value["coord"]), "label": str(value.get("label", ""))}
                if value.get("normal") is not None:         # stage BP4: a face at an angle
                    planes[str(key)]["normal"] = [float(v) for v in value["normal"]]
            except (KeyError, TypeError, ValueError):
                continue
        frame = Frame.from_json(data["frame"]) if data.get("frame") else None
        return cls(frame, str(data.get("host", "")), planes)


@dataclass(frozen=True)
class Copy:
    role: str
    index: int
    low: tuple[Lin, Lin, Lin]
    high: tuple[Lin, Lin, Lin]
    outline: Any = field(default=None, compare=False)     # stage BP4: the board's solid when it is not a box

    @property
    def shaped(self) -> bool:
        return self.outline is not None

    @property
    def size(self) -> tuple[float, float, float]:
        return tuple(hi.value - lo.value for lo, hi in zip(self.low, self.high))

    @property
    def position(self) -> tuple[float, float, float]:
        return tuple(lo.value for lo in self.low)


@dataclass
class Solution:
    name: str
    spec: BoundPart
    state: str = OK
    host: Host | None = None
    axes: dict[str, int] = field(default_factory=dict)              # "t", "a", "b" -> axis of the host frame
    faces: dict[str, tuple[int, int]] = field(default_factory=dict)  # board face -> (axis, outward sign)
    copies: list[Copy] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    orphans: list[tuple[str, str]] = field(default_factory=list)     # (slot, reason)
    warnings: list[str] = field(default_factory=list)
    memory: Memory = field(default_factory=Memory)
    labels: dict[str, str] = field(default_factory=dict)             # slot -> readable face
    cuts: list = field(default_factory=list)       # stage BP4: (owner, role, normal, point, tag) a bisector asks for
    overlaps: list = field(default_factory=list)   # November 2026: (owner, role) of the parts a copy stands inside

    @property
    def ok(self) -> bool:
        return self.state != ERROR

    def size(self, direction: str) -> float:
        """The board's size along "a", "b" or "t" (the first copy)."""
        if not self.copies or direction not in self.axes:
            return 0.0
        return self.copies[0].size[self.axes[direction]]

    def board(self, copy: Copy | None = None) -> Board:
        """The board of a copy (default the first) as the cut list reads it."""
        copy = copy or (self.copies[0] if self.copies else None)
        if copy is None or not self.faces:
            return Board(self.spec, dict(self.axes), dict(self.faces), copy.size if copy else (0.0, 0.0, 0.0))
        return Board(self.spec, dict(self.axes), dict(self.faces), copy.size, self.against(copy),
                     self.good_face(copy))

    def against(self, copy: Copy) -> frozenset:
        """The faces of a copy lying against a face the part is bound to (``board.against_faces``)."""
        return against_faces(self.spec, self.faces, self.memory.planes, copy.position,
                             tuple(hi.value for hi in copy.high))

    def good_face(self, copy: Copy | None = None) -> str:
        """The good face of a copy (default the first): ``board.good_face``."""
        copy = copy or (self.copies[0] if self.copies else None)
        if copy is None or not self.faces:
            return self.spec.reference_face
        return good_face(self.spec, self.faces, self.against(copy), self.host.frame if self.host else None,
                         copy.position, tuple(hi.value for hi in copy.high))


def _param(params: str, prop: str, value: float) -> Lin:
    return Lin.native(f"{params}.{prop}", value) if params else Lin.constant(value)


def _sign(value: float) -> int:
    return 1 if value > 0 else -1


def plane_in(host: Host, box: Box, side: str) -> Plane | Slant:
    """A face of ``box`` as a plane of the host frame; a face not square to the host's axes is a ``Slant`` (BP4)."""
    axis = side_axis(side)
    box_axis = box.frame.axis(axis)
    sign = box.normal_sign(side)
    local = host.frame.local_direction(tuple(sign * v for v in box_axis))
    k = max(range(3), key=lambda i: abs(local[i]))
    if 1.0 - abs(local[k]) > PARALLEL:
        normal = tuple(sign * v for v in box_axis)              # the world direction the face looks to
        offset = box.coordinate(side).scale(float(sign))
        for i in range(3):
            if abs(normal[i]) > 1e-15:
                offset = offset + (box.origin[i] - host.origin[i]).scale(normal[i])
        length = sum(v * v for v in local) ** 0.5
        return Slant(tuple(v / length for v in local), offset)
    sigma = 1.0 if dot(host.frame.axis(k), box_axis) > 0 else -1.0
    w = host.frame.axis(k)
    coordinate = box.coordinate(side).scale(sigma)
    for i in range(3):
        if abs(w[i]) > 1e-15:
            coordinate = coordinate + (box.origin[i] - host.origin[i]).scale(w[i])
    return Plane(k, _sign(local[k]), coordinate)


def _host(scene: Scene, found: Resolved | str, memory: Memory, start: FaceRef | None = None) -> Host | None:
    if isinstance(found, Resolved):
        box = found.box
        if box.owner == "":
            return Host("", tr("Free plane"), box.frame, box.origin, None)
        if box.group == TURNED:
            # November 2026: a board on a turned face stands in the turned plane's own frame, placed in no object (its
            # container stands still; the board's expressions follow the part the face belongs to).
            return Host("", face_label(scene, box, found.side), box.frame, tuple(o.frozen() for o in box.origin),
                        None)
        owner = scene.owners.get(box.owner)
        label = owner.label if owner else box.owner
        own_frame = owner is not None and box.frame == owner.frame
        return Host(box.owner, label, box.frame, box.origin, owner.placement if own_frame else None)
    if memory.frame is not None:
        # The placing face is gone but its object is still there (a cabinet's shelf left out, a bound part's copy):
        # the board stays in that object's frame and moves with it (its last planes are kept in host coordinates).
        # The room's parts each have their own frame: there the last frame stays.
        owner = scene.owners.get(start.object) if start is not None and not start.is_plane else None
        if owner is not None and owner.kind != "room" and owner.name == memory.host:
            return Host(owner.name, owner.label, owner.frame, owner.origin, owner.placement)
        return Host(memory.host, memory.host, memory.frame, tuple(Lin.constant(v) for v in memory.frame.origin), None)
    return None


def _copy_label(spec: BoundPart, index: int) -> str:
    label = spec.label or tr("Bound part")
    return label if spec.count == 1 else f"{label} ({index})"


def solve(scene: Scene, spec: BoundPart, name: str = "", memory: Memory | None = None, params: str = "",
          new: bool | set = False) -> Solution:
    """One bound part. ``params``: the FreeCAD name of its parameter object (gaps, thickness and step become
    native terms); ``new``: a specification being created (True: every face must be there, no orphans) or the
    faces (their texts) a change adds, which must be there."""
    memory = memory or Memory()
    result = Solution(name, spec)
    refs = spec.references()
    found = {slot: scene.resolve(face) for slot, face in refs}
    host = _host(scene, found["start"], memory, spec.layout.start.face)
    if host is None:
        reason = found["start"] if isinstance(found["start"], str) else ""
        result.state = ERROR
        result.problems.append(tr("The placing face is not there: {reason}", reason=reason))
        return result
    result.host = host                  # BP6: a sloped placing face tilts the board's frame (a board along a slope)
    usable = memory.frame is not None and memory.host == host.owner
    planes: dict[str, Plane] = {}
    new_planes = dict(memory.planes) if usable else {}
    for slot, face in refs:
        item = found[slot]
        key = face.text()
        if isinstance(item, Resolved):
            label = face_label(scene, item.box, item.side)
            result.labels[slot] = label
            plane = plane_in(host, item.box, item.side)
            planes[slot] = plane
            if isinstance(plane, Slant):        # stage BP4: a face at an angle
                new_planes[key] = {"axis": -1, "sign": 0, "coord": plane.offset.value,
                                   "normal": [round(v, 12) + 0.0 for v in plane.normal], "label": label}
            else:
                new_planes[key] = {"axis": plane.axis, "sign": plane.sign, "coord": plane.coordinate.value,
                                   "label": label}
            continue
        last = memory.planes.get(key) if usable else None
        result.labels[slot] = last["label"] if last and last.get("label") else key
        if last is None or new is True or (isinstance(new, set) and key in new):
            result.problems.append(tr("{face}: {reason}", face=result.labels[slot], reason=item))
            continue
        if last.get("normal") is not None and last["axis"] < 0:
            planes[slot] = Slant(tuple(last["normal"]), Lin.constant(last["coord"]))
        else:
            planes[slot] = Plane(last["axis"], last["sign"], Lin.constant(last["coord"]))
        result.orphans.append((slot, item))
    result.memory = Memory(host.frame, host.owner, new_planes)
    if result.problems:
        result.state = ERROR
        return result
    _build(result, spec, planes, params, found, scene)
    if not result.problems:
        result.problems.extend(_too_small(result))
    if result.problems:
        result.state = ERROR
        result.copies = []
        return result
    result.state = ORPHAN if result.orphans else OK
    result.warnings.extend(_facing(result, spec, planes))
    result.warnings.extend(_overlaps(scene, result))
    if abs(spec.thickness - spec.panel.thickness) > 1e-6:
        result.warnings.append(tr("The board is {thickness} mm thick but its panel model {model} is {panel} mm: the cut "
                                  "list, the sheets and the cost take a {thickness} mm board of {material}. Choose a "
                                  "panel model of {thickness} mm.", thickness=f"{spec.thickness:g}",
                                  model=spec.panel.name, panel=f"{spec.panel.thickness:g}",
                                  material=spec.panel.material))
    return result


def _too_small(result: Solution) -> list[str]:
    """A board narrower than MIN_SAW in direction a or b, finished or to saw (its edge bands taken off), cannot be
    cut: refused (a sliver left by the faces, a mistyped size)."""
    problems: list[str] = []
    for copy in result.copies[:1]:
        board = result.board(copy)
        bands = set(board.bands())
        for name in ("a", "b"):
            size = board.along(name)
            saw = size - board.spec.panel.band * sum(1 for face in (f"{name}1", f"{name}2") if face in bands)
            if size < MIN_SAW - 1e-9 or saw < MIN_SAW - 1e-9:
                problems.append(tr("Direction {name} would be {size} mm ({saw} mm to saw without its edge bands): a "
                                   "board is at least {minimum} mm.", name=name, size=f"{round(size, 2):g}",
                                   saw=f"{round(saw, 2):g}", minimum=f"{MIN_SAW:g}"))
    return problems


def _facing(result: Solution, spec: BoundPart, planes: dict) -> list[str]:
    """Copies spread or stepped between a start and an end face fill the space between the two planes: a face that
    looks away from the other one (the underside of a bottom, the top face of a top) puts the copies through the part.
    Reported, not refused (the faces were chosen)."""
    start, end = planes.get("start"), planes.get("end")
    if spec.layout.end is None or not isinstance(start, Plane) or not isinstance(end, Plane) \
            or start.axis != end.axis:
        return []
    diff = end.coordinate.value - start.coordinate.value
    if abs(diff) < TOLERANCE:
        return []
    e = _sign(diff)
    warnings = []
    for slot, plane, wanted in (("start", start, e), ("end", end, -e)):
        if plane.sign != wanted:
            warnings.append(tr("{face} looks away from the space between the start and the end face: the copies fill "
                               "the space between the two planes, through the part. Choose the face that looks into "
                               "the space.", face=result.labels.get(slot, slot)))
    return warnings


def _build(result: Solution, spec: BoundPart, planes: dict[str, Plane], params: str, found: dict | None = None,
           scene: Scene | None = None) -> None:
    problems = result.problems
    if any(isinstance(plane, Slant) for plane in planes.values()) or any(
            kind == "bisector" for _, kind in spec.corners):
        from . import angled                    # stage BP4: a board between faces at an angle
        angled.build(result, spec, planes, params, found or {}, scene)
        return
    t = planes["start"].axis
    if "end" in planes and planes["end"].axis != t:
        problems.append(tr("The start and the end face must be parallel: the copies are spread between them."))
    a = planes["a1"].axis
    b = planes["b1"].axis
    for name, first, second in (("a", "a1", "a2"), ("b", "b1", "b2")):
        if second in planes and planes[second].axis != planes[first].axis:
            problems.append(tr("The two faces of direction {name} must be parallel.", name=name))
    if len({t, a, b}) != 3:
        problems.append(tr("The three directions of a bound part must be across each other: the placing face, "
                           "direction a and direction b need faces looking along three different axes."))
    if problems:
        return
    result.axes = {"t": t, "a": a, "b": b}
    thick = _param(params, "Thickness", spec.thickness)
    spans = {}
    for name, span in (("a", spec.a), ("b", spec.b)):
        upper = name.upper()
        first = planes[f"{name}1"]
        second = planes.get(f"{name}2")
        gap1 = _param(params, f"Gap{upper}1", span.first.gap)
        if second is not None:
            diff = second.coordinate.value - first.coordinate.value
            if abs(diff) < TOLERANCE:
                problems.append(tr("The two faces of direction {name} lie in one plane.", name=name))
                continue
            d = _sign(diff)
            gap2 = _param(params, f"Gap{upper}2", span.second.gap)
            low = first.coordinate + gap1.scale(d)
            high = second.coordinate - gap2.scale(d)
            length = (high - low).scale(d).value
            if length <= TOLERANCE:
                problems.append(tr("The faces of direction {name} leave no room: with the gaps the second face comes "
                                   "before the first ({size} mm).", name=name, size=f"{round(length, 1):g}"))
                continue
        else:
            d = first.sign if span.sense == "out" else -first.sign
            low = first.coordinate + gap1.scale(d)
            high = low + _param(params, f"Size{upper}", span.size).scale(d)
            length = span.size
        if length > MAX_SIZE + TOLERANCE:
            problems.append(tr("Direction {name} would be {size} mm long; a board is at most {maximum} mm.",
                               name=name, size=f"{round(length, 1):g}", maximum=f"{MAX_SIZE:g}"))
            continue
        spans[name] = (low, high, d)
    if problems:
        return
    bases, e = _bases(result, spec, planes, params, thick)
    if problems:
        return
    (a_low, a_high, da), (b_low, b_high, db) = spans["a"], spans["b"]
    for index, base in enumerate(bases, 1):
        lows: list[Lin] = [Lin.constant(0.0)] * 3
        highs: list[Lin] = [Lin.constant(0.0)] * 3
        far = base + thick.scale(e)
        lows[t], highs[t] = (base, far) if e > 0 else (far, base)
        lows[a], highs[a] = (a_low, a_high) if da > 0 else (a_high, a_low)
        lows[b], highs[b] = (b_low, b_high) if db > 0 else (b_high, b_low)
        result.copies.append(Copy(copy_role(spec.role, index), index, tuple(lows), tuple(highs)))
    result.faces = {"a1": (a, -da), "a2": (a, da), "b1": (b, -db), "b2": (b, db), "t1": (t, -e), "t2": (t, e)}


def _bases(result: Solution, spec: BoundPart, planes: dict[str, Plane], params: str, thick: Lin
           ) -> tuple[list[Lin], int]:
    """Where every copy begins along the thickness (the placing modes) and the side it lies to (``e``)."""
    problems = result.problems
    layout = spec.layout
    start = planes["start"]
    end = planes.get("end")
    n = start.sign
    count = layout.count
    start_gap = _param(params, "StartGap", layout.start.gap)
    end_gap = _param(params, "EndGap", layout.end.gap) if layout.end is not None else Lin.constant(0.0)
    step = _param(params, "Step", layout.step)
    bases: list[Lin] = []
    e = n
    if layout.mode in ("face", "distances"):
        plane = start.coordinate + start_gap.scale(n)
        base = plane + thick.scale(ALIGN_OFFSET[layout.align] * n)
        shifts = [0.0] if layout.mode == "face" else list(layout.distances)
        ordered = sorted(shifts)
        if any(later - earlier < spec.thickness - TOLERANCE for earlier, later in zip(ordered, ordered[1:])):
            problems.append(tr("The copies overlap: two distances are closer than the board thickness ({thickness} "
                               "mm).", thickness=f"{spec.thickness:g}"))
        bases = [base + Lin.constant(shift * n) for shift in shifts]
    else:
        if end is None:
            if layout.mode != "step":
                problems.append(tr("Spreading and centring need a start and an end face."))
                return [], e
        else:
            diff = end.coordinate.value - start.coordinate.value
            if abs(diff) < TOLERANCE:
                problems.append(tr("The start and the end face lie in one plane."))
                return [], e
            e = _sign(diff)
        if layout.mode == "step":
            plane = start.coordinate + start_gap.scale(e)
            base = plane + thick.scale(ALIGN_OFFSET[layout.align] * e)
            if layout.step < spec.thickness - TOLERANCE and count > 1:
                problems.append(tr("The copies overlap: the step ({step} mm) is less than the board thickness "
                                   "({thickness} mm).", step=f"{layout.step:g}", thickness=f"{spec.thickness:g}"))
            bases = [base + step.scale(k * e) for k in range(count)]
            if end is not None:
                limit = end.coordinate - end_gap.scale(e)
                over = ((bases[-1] + thick.scale(e)) - limit).scale(e).value
                if over > TOLERANCE:
                    problems.append(tr("The {count} copies do not fit before the end face: {over} mm too long.",
                                       count=count, over=f"{round(over, 1):g}"))
        else:
            low = start.coordinate + start_gap.scale(e)
            high = end.coordinate - end_gap.scale(e)
            space = (high - low).scale(e)
            if layout.mode == "spread":
                free = space - thick.scale(count)
                if free.value < -TOLERANCE:
                    problems.append(tr("{count} copies of {thickness} mm do not fit in the {space} mm between the "
                                       "faces.", count=count, thickness=f"{spec.thickness:g}",
                                       space=f"{round(space.value, 1):g}"))
                gap = free.scale(1.0 / (count + 1))
                bases = [low + (gap.scale(k + 1) + thick.scale(k)).scale(e) for k in range(count)]
            else:
                if layout.step < spec.thickness - TOLERANCE and count > 1:
                    problems.append(tr("The copies overlap: the step ({step} mm) is less than the board thickness "
                                       "({thickness} mm).", step=f"{layout.step:g}",
                                       thickness=f"{spec.thickness:g}"))
                total = step.scale(count - 1) + thick
                margin = (space - total).scale(0.5)
                if margin.value < -TOLERANCE:
                    problems.append(tr("The {count} copies do not fit between the faces: {over} mm too long.",
                                       count=count, over=f"{round(-2 * margin.value, 1):g}"))
                bases = [low + (margin + step.scale(k)).scale(e) for k in range(count)]
    return bases, e


def box_in_host(host: Host, box: Box) -> tuple[tuple[float, ...], tuple[float, ...]] | None:
    """A box's extent in the host frame, when its axes are parallel to the host's (else None)."""
    for axis in range(3):
        local = host.frame.local_direction(box.frame.axis(axis))
        if 1.0 - max(abs(v) for v in local) > PARALLEL:
            return None
    corners = []
    for x in (box.low[0].value, box.high[0].value):
        for y in (box.low[1].value, box.high[1].value):
            for z in (box.low[2].value, box.high[2].value):
                corners.append(host.frame.local(box.frame.world((x, y, z))))
    return (tuple(min(c[i] for c in corners) for i in range(3)), tuple(max(c[i] for c in corners) for i in range(3)))


def _overlaps(scene: Scene, result: Solution) -> list[str]:
    """Copies reaching into another part (a warning: the faces were chosen, the workshop decides; the panel refuses
    them, ``Solution.overlaps``). Reaching on purpose is no overlap (November 2026): into a part the board is bound to
    with a negative gap (a back in a groove or a rabbet, a tab through a slot), or crossing boards by halving or tab
    rules."""
    warnings = []
    if result.host is None:
        return warnings
    mitred = {(cut[0], cut[1]) for cut in result.cuts}         # stage BP4: the other board of a bisector corner
    spec = result.spec
    reached = {(anchor.face.object, anchor.face.role) for _, anchor in _anchors(spec) if anchor.gap < -TOLERANCE}
    crossing = spec.joints is not None and bool(spec.joints.kinds() & {"halving", "tab"})
    for (owner, role), box in scene.boxes.items():
        if owner == result.name or owner == "" or box.kind != "solid" or box.group in ("floor", "ceiling"):
            continue
        if (owner, role) in mitred or (owner, role) in reached or (crossing and box.thickness_axis >= 0):
            continue
        extent = box_in_host(result.host, box)
        if extent is None:
            continue
        low, high = extent
        for copy in result.copies:
            if copy.shaped:                     # stage BP4: by the board's true solid
                from .angled import reaches
                if reaches(copy, low, high, OVERLAP):
                    found = scene.owners.get(owner)
                    warnings.append(tr("{part} reaches into {other}.", part=_copy_label(result.spec, copy.index),
                                       other=f"{found.label if found else owner} ▸ {box.label}"))
                    if _board(scene, owner, box):
                        result.overlaps.append((owner, role))
                    break
                continue
            if all(min(high[i], copy.high[i].value) - max(low[i], copy.low[i].value) > OVERLAP for i in range(3)):
                found = scene.owners.get(owner)
                warnings.append(tr("{part} reaches into {other}.", part=_copy_label(result.spec, copy.index),
                                   other=f"{found.label if found else owner} ▸ {box.label}"))
                if _board(scene, owner, box):    # a board (a wall's box holds its niches: a warning only)
                    result.overlaps.append((owner, role))
                break
    return warnings


def _board(scene: Scene, owner: str, box: Box) -> bool:
    """A board of furniture (not a wall, the floor or the ceiling of the room)."""
    found = scene.owners.get(owner)
    return box.thickness_axis >= 0 and (found is None or found.kind != "room")


def _anchors(spec: BoundPart) -> list:
    layout = spec.layout
    found = [("start", layout.start)] + ([("end", layout.end)] if layout.end is not None else [])
    for name, span in (("a", spec.a), ("b", spec.b)):
        found.append((f"{name}1", span.first))
        if span.second is not None:
            found.append((f"{name}2", span.second))
    return found


# ---------------------------------------------------------------------------------------------- several
@dataclass(frozen=True)
class Input:
    name: str
    spec: BoundPart
    memory: Memory = field(default_factory=Memory)
    params: str = ""
    unit: str = ""


def order(specs: dict[str, BoundPart]) -> tuple[list[str], list[str]]:
    """(names in dependency order, names bound to each other in a circle)."""
    deps = {name: spec.objects() & set(specs) for name, spec in specs.items()}
    ordered: list[str] = []
    done: set[str] = set()
    progress = True
    while progress:
        progress = False
        for name in sorted(deps, key=_natural):
            if name not in done and deps[name] <= done and name not in deps[name]:
                ordered.append(name)
                done.add(name)
                progress = True
    return ordered, [name for name in sorted(deps, key=_natural) if name not in done]


def _natural(text: str) -> list:
    import re
    return [int(bit) if bit.isdigit() else bit for bit in re.split(r"(\d+)", text)]


def cycle_message(names: Iterable[str], labels: dict[str, str] | None = None) -> str:
    labels = labels or {}
    return tr("These bound parts would be bound to each other in a circle: {names}. A bound part cannot depend on "
              "itself.", names=", ".join(labels.get(n, n) for n in names))


def solution_boxes(solution: Solution, names: dict[str, str] | None = None) -> list[Box]:
    """The copies as boxes another bound part can be bound to (``names``: their FreeCAD objects, native terms)."""
    host = solution.host
    owner = bound_owner(solution.name, solution.spec.label or tr("Bound part"), host.frame, native=bool(names))
    boxes = []
    for copy in solution.copies:
        name = (names or {}).get(copy.role, "")
        if name:
            low = tuple(Lin.native(f"{name}.Placement.Base.{axis}", lo.value) for axis, lo in zip(AXES, copy.low))
            high = tuple(lo + Lin.native(f"{name}.{prop}", size) for lo, prop, size
                         in zip(low, SIZE_PROPERTIES, copy.size))
        else:
            low = tuple(Lin.constant(lo.value) for lo in copy.low)
            high = tuple(Lin.constant(hi.value) for hi in copy.high)
        sides = SIDES
        if copy.shaped:                         # stage BP4: a face at an angle is not a side of the box
            from .angled import true_sides
            sides = true_sides(copy)
        boxes.append(Box(solution.name, copy.role, _copy_label(solution.spec, copy.index), host.frame, owner.origin,
                         low, high, "solid", sides, "bound", solution.axes.get("t", -1)))
    return boxes


def solve_all(scene: Scene, inputs: Iterable[Input],
              placed: Callable[[Solution], list[Box] | None] | None = None) -> tuple[dict[str, Solution], list[str]]:
    """Every bound part in dependency order; ``placed(solution)`` (the CAD layer: after building it) gives the boxes
    the following parts see. Returns the solutions and the order. A part that fails keeps what the scene has."""
    scene = scene.copy()
    items = {item.name: item for item in inputs}
    ordered, cyclic = order({name: item.spec for name, item in items.items()})
    labels = {name: item.spec.label or name for name, item in items.items()}
    results: dict[str, Solution] = {}
    failed: dict[str, str] = {}             # bound parts of this run that could not be built, with the first reason
    for name in ordered:
        item = items[name]
        solution = solve(scene, item.spec, name, item.memory, item.params)
        _failed_reasons(solution, failed, labels)
        results[name] = solution
        if not solution.ok and name not in scene.owners:
            failed[name] = solution.problems[0] if solution.problems else ""
        if solution.ok and solution.cuts:      # stage BP4: the other board of a bisector corner is cut too
            from .angled import apply_cuts
            apply_cuts(solution, results)
        if solution.ok:
            boxes = placed(solution) if placed is not None else solution_boxes(solution)
            if solution.ok and boxes is not None:       # a part that could not be built keeps what the scene has
                owner = bound_owner(name, item.spec.label or tr("Bound part"), solution.host.frame, item.unit)
                scene.add(owner, boxes)
        elif placed is not None:
            placed(solution)
    for name in cyclic:
        failed = Solution(name, items[name].spec, ERROR, memory=items[name].memory)
        failed.problems.append(cycle_message(cyclic, labels))
        results[name] = failed
        if placed is not None:
            placed(failed)
    return results, ordered


def _failed_reasons(solution: Solution, failed: dict[str, str], labels: dict[str, str]) -> None:
    """An orphan (or a problem) of a face on a bound part that could not be built says so, not that the part is gone."""
    if not failed:
        return
    refs = dict(solution.spec.references())

    def reason(slot: str, text: str) -> str:
        ref = refs.get(slot)
        if ref is None or ref.is_plane or ref.object not in failed:
            return text
        return tr("{part} cannot be built: {reason}", part=labels.get(ref.object, ref.object),
                  reason=failed[ref.object])
    solution.orphans = [(slot, reason(slot, text)) for slot, text in solution.orphans]


def would_cycle(specs: dict[str, BoundPart]) -> list[str]:
    return order(specs)[1]


# ---------------------------------------------------------------------------------------------- around a point
@dataclass(frozen=True)
class Nearest:
    direction: str            # "+x" … in the frame asked for: where the face is, seen from the point
    ref: FaceRef
    label: str
    distance: float


def nearest_faces(scene: Scene, point: tuple[float, float, float], frame: Frame | None = None,
                  owners: Iterable[str] | None = None) -> dict[str, Nearest]:
    """The nearest face in each of the six directions of ``frame`` (default: the world) around a world point: a
    face counts when it looks towards the point and the point lies over it."""
    frame = frame or Frame()
    found: dict[str, Nearest] = {}
    for box, side in scene.faces(owners):
        if box.owner == "":
            continue
        normal = box.normal(side)
        origin = box.face_point(side)
        distance = dot([p - o for p, o in zip(point, origin)], normal)
        if distance < -TOLERANCE:
            continue
        if not box.contains_projection(side, box.frame.local(point)):
            continue
        towards = frame.local_direction(tuple(-v for v in normal))
        k = max(range(3), key=lambda i: abs(towards[i]))
        if 1.0 - abs(towards[k]) > PARALLEL:
            continue
        key = side_of(k, _sign(towards[k]))
        if key not in found or distance < found[key].distance - TOLERANCE:
            found[key] = Nearest(key, FaceRef(box.owner, box.role, side), face_label(scene, box, side),
                                 round(max(distance, 0.0), 6))
    return dict(sorted(found.items(), key=lambda item: SIDES.index(item[0])))


__all__ = ["Copy", "ERROR", "Host", "Input", "Memory", "Nearest", "NotParallel", "OK", "ORPHAN", "Solution",
           "box_in_host", "cycle_message", "nearest_faces", "order", "plane_in", "solution_boxes", "solve",
           "solve_all", "would_cycle"]
