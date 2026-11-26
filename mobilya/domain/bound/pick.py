"""Bound parts by clicking (stage BP2): from a point clicked in 3D to the space around it and a board for it.

A click in FreeCAD's 3D view lands on a face of some part (the back of an open cabinet, the inner face of a side, the
back of a wall niche) and gives the point. ``face_at`` finds that face among the faces of the scene (``Hit``).
``space_at`` steps 1 mm off the face into the room in front of it — or, for a door or drawer front, through it into
the cabinet behind — and finds what closes that space in each of the six directions of the clicked object's frame
(``Space``): the nearest face looking into the space (``how="face"``: the inner face of a side, the underside of a
shelf), or, where nothing looks into it, the plane of the nearest edge of the parts around it (``how="edge"``: the
front edges of the sides of an open cabinet, the inner face of the wall a niche is cut into). Fronts never close a
space (a shelf stops at the front edges of the sides, not at the back of a door).

``propose`` turns a space into a bound part: a **shelf** (a lying board), a **partition** (standing across the
front) or a **divider** (standing along the front, e.g. a second back), spread evenly in the space (``count``
copies with equal gaps) or on the clicked face (``align``, ``gap``) when the clicked face is parallel to the board.
The two other directions run between the space's faces; a direction open on one side gets a fixed size.

``marks`` describes what the 3D view shows while choosing and editing: the faces a bound part is bound to (as
rectangles with readable names and distances) and its boards (see-through boxes for a board not yet made, outlines
for a part being edited), all in world coordinates. Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass, field, replace
from typing import Any

from mobilya.i18n import tr
from mobilya import units
from .geometry import AXES, PARALLEL, SIDES, TOLERANCE, Box, Frame, Plane, dot, side_axis, side_of, side_sign
from .panel_models import DEFAULT_MODEL, PanelModel
from .scene import Scene, face_label
from .solver import NotParallel, Solution, box_in_host, nearest_faces, plane_in
from .spec import ALIGNS, MAX_COUNT, Anchor, BoundPart, FaceRef, Layout, Span

NUDGE = 1.0              # mm: the space starts this far in front of the clicked face
ON_FACE = 1.0            # mm: a point this close to a face's plane (and over it) is on that face
TIE = 0.5                # mm: bounds closer together than this are equally near (a face looking in wins)
OPEN_SIZE = 300.0        # mm: a direction closed on one side only gets this fixed size (changed in the form)
MARGIN = 60.0            # mm: a highlighted face reaches this far beyond the board
LIFT = 0.8               # mm: a highlighted face is drawn this far in front of the real one
HOVER_REACH = 700.0      # mm: a face under the mouse is drawn this far round the mouse (a wall, the floor)
SEE_THROUGH = ("front",)                 # part groups a click looks through: doors and drawer fronts
KINDS = ("shelf", "partition", "divider")
THICKNESS_AXIS = {"shelf": 2, "partition": 0, "divider": 1}     # the board's thickness along this axis of the frame
ACROSS = {2: (0, 1), 0: (2, 1), 1: (0, 2)}                        # thickness axis -> axes of directions a and b
PLACINGS = ("auto", "spread", "face")
# English source strings (translated when shown).
KIND_NAMES = {"shelf": "Shelf", "partition": "Partition", "divider": "Divider"}
DIRECTION_WORDS = {"-z": "Below", "+z": "Above", "-x": "Left", "+x": "Right", "-y": "In front", "+y": "Behind"}
DIRECTION_ORDER = ("-z", "+z", "-x", "+x", "-y", "+y")
SLOT_WORDS = {"start": "Placing face", "end": "End face", "a1": "Direction a", "a2": "Direction a",
              "b1": "Direction b", "b2": "Direction b"}
TONES = {"start": "place", "end": "place", "a1": "a", "a2": "a", "b1": "b", "b2": "b"}


def length(value_mm: float) -> str:
    """A distance as people read it: "382 mm" or "15 1/16″"."""
    return f"{units.size(round(value_mm, 1))}{units.mm_suffix()}"


# ---------------------------------------------------------------------------------------------- the clicked face
@dataclass(frozen=True)
class Hit:
    """The face a click landed on and the clicked point (world, mm)."""
    box: Box
    side: str
    point: tuple[float, float, float]

    @property
    def ref(self) -> FaceRef:
        return FaceRef(self.box.owner, self.box.role, self.side)

    @property
    def see_through(self) -> bool:
        """A door or drawer front: the click means the space behind it."""
        return self.box.kind == "solid" and self.box.group in SEE_THROUGH


def _off(box: Box, side: str, point: tuple[float, float, float]) -> tuple[float, tuple[float, float, float]]:
    local = box.frame.local(point)
    return abs(local[side_axis(side)] - box.coordinate(side).value), local


def face_at(scene: Scene, point: tuple[float, float, float], owner: str = "", role: str = "") -> Hit | None:
    """The face under a clicked point; ``owner``/``role`` (the clicked object) win when faces of several parts meet
    there. A point inside the clicked part (in a hole) takes its nearest face."""
    point = tuple(float(v) for v in point[:3])
    best: tuple | None = None
    for box, side in scene.faces():
        if box.owner == "":
            continue
        off, local = _off(box, side, point)
        if off > ON_FACE or not box.contains_projection(side, local, ON_FACE):
            continue
        rank = (0 if (box.owner, box.role) == (owner, role) else 1 if box.owner == owner else 2, off)
        if best is None or rank < best[0]:
            best = (rank, box, side)
    if best is None and owner and role and (owner, role) in scene.boxes:
        box = scene.boxes[(owner, role)]
        local = box.frame.local(point)
        inside = all(box.low[i].value - ON_FACE <= local[i] <= box.high[i].value + ON_FACE for i in range(3))
        if inside and box.sides:
            side = min(box.sides, key=lambda s: _off(box, s, point)[0])
            best = ((3, 0.0), box, side)
    return Hit(best[1], best[2], point) if best is not None else None


# ---------------------------------------------------------------------------------------------- the space
@dataclass(frozen=True)
class Bound:
    """What closes a space in one direction (``how`` "face", "edge" or "open")."""
    direction: str
    ref: FaceRef | None = None
    label: str = ""
    distance: float = 0.0
    how: str = "open"

    @property
    def found(self) -> bool:
        return self.ref is not None


@dataclass(frozen=True)
class Space:
    """The space in front of a clicked face: a point inside it and its bounds in the six directions of ``frame``."""
    frame: Frame
    host: str                                  # the object whose frame it is (the clicked object)
    host_label: str
    point: tuple[float, float, float]
    bounds: dict = field(default_factory=dict, hash=False)     # direction -> Bound
    hit: Hit | None = None

    def bound(self, axis: int, sign: int) -> Bound:
        return self.bounds.get(side_of(axis, sign)) or Bound(side_of(axis, sign))

    def size(self, axis: int) -> float | None:
        """The free size along an axis (None when it is open on a side)."""
        low, high = self.bound(axis, -1), self.bound(axis, 1)
        return round(low.distance + high.distance, 6) if low.found and high.found else None

    def lines(self) -> list[str]:
        """"Below: Dolap 1 ▸ Alt ▸ üst yüz · 300 mm" for every direction (the panel's list)."""
        found = []
        for direction in DIRECTION_ORDER:
            bound = self.bounds.get(direction)
            word = tr(DIRECTION_WORDS[direction])
            if bound is None or not bound.found:
                found.append(tr("{direction}: open", direction=word))
            elif self.hit is not None and bound.ref == self.hit.ref:
                found.append(f"{word}: {bound.label} · {tr('clicked')}")
            else:
                found.append(f"{word}: {bound.label} · {length(bound.distance)}")
        return found

    def to_json(self) -> dict[str, Any]:
        return {"frame": self.frame.to_json(), "host": self.host, "point": [round(v, 6) for v in self.point],
                "face": None if self.hit is None else {"ref": self.hit.ref.to_json(), "point": list(self.hit.point)},
                "bounds": {d: {"ref": b.ref.to_json() if b.ref else None, "label": b.label,
                               "distance": round(b.distance, 6), "how": b.how}
                           for d, b in self.bounds.items()}}


def _inner(scene: Scene) -> Scene:
    """The scene without the parts a click looks through: fronts in front of the carcass never close a space (a shelf
    stops at the front edges of the sides, not at the back of an overlay door). A front inside the carcass (an inset
    door, the front of a drawer between the shelves) does: a board stops behind it instead of running into it."""
    return Scene(dict(scene.owners), {key: box for key, box in scene.boxes.items()
                                      if box.group not in SEE_THROUGH or box.low[1].value >= -TOLERANCE})


def _unit(frame: Frame, direction: str) -> tuple[float, float, float]:
    vector = [0.0, 0.0, 0.0]
    vector[side_axis(direction)] = float(side_sign(direction))
    return frame.direction(vector)


def space_around(scene: Scene, point: tuple[float, float, float], frame: Frame, host: str = "",
                 extra: tuple[tuple[str, str], ...] = (), hit: Hit | None = None,
                 origin: tuple[float, float, float] | None = None) -> Space:
    """The bounds of the space around ``point`` in the six directions of ``frame`` (``extra``: parts whose edges
    may close it besides the parts found around it, e.g. the clicked part); distances are measured from ``origin``
    (default the point; the clicked point for a click)."""
    origin = tuple(origin) if origin is not None else tuple(point)
    shift = [p - o for p, o in zip(point, origin)]
    inner = _inner(scene)
    looking = nearest_faces(inner, point, frame)
    around = {(n.ref.object, n.ref.role) for n in looking.values()} | set(extra)
    bounds: dict[str, Bound] = {}
    for direction in SIDES:
        world = _unit(frame, direction)
        candidates: list[tuple[float, int, FaceRef, str, str]] = []
        if direction in looking:
            near = looking[direction]
            candidates.append((near.distance, 0, near.ref, near.label, "face"))
        edges: list[tuple[float, int, FaceRef, str, str]] = []
        for (owner, role), box in inner.boxes.items():
            if owner == "":
                continue
            own = (owner, role) in around
            for side in box.sides:
                if dot(box.normal(side), world) < 1.0 - PARALLEL:
                    continue               # only faces looking along the direction (away from the point)
                distance = dot([f - p for f, p in zip(box.face_point(side), point)], world)
                if distance < -TOLERANCE:
                    continue
                item = (distance, 1 if own else 2, FaceRef(owner, role, side), face_label(scene, box, side), "edge")
                if own:
                    edges.append(item)
                elif box.contains_projection(side, box.frame.local(point)):
                    candidates.append(item)    # a far part's edge counts only when the point lies over it
        if edges:
            # The parts around the space end where the outermost of them ends: the sides' front edges, not a shelf
            # set back 5 mm from them (or 1 mm short of a side).
            farthest = max(e[0] for e in edges)
            candidates.append(next(e for e in edges if e[0] >= farthest - TIE))
        if not candidates:
            bounds[direction] = Bound(direction)
            continue
        nearest = min(c[0] for c in candidates)
        distance, _, ref, label, how = min((c for c in candidates if c[0] <= nearest + TIE), key=lambda c: (c[1], c[0]))
        reported = distance + dot(shift, world)
        bounds[direction] = Bound(direction, ref, label, round(max(reported, 0.0), 6), how)
    owner = scene.owners.get(host)
    return Space(frame, host, owner.label if owner else host, tuple(point), bounds, hit)


def space_at(scene: Scene, hit: Hit) -> Space:
    """The space in front of the clicked face (behind it for a door or a drawer front), in the clicked object's
    frame (a cabinet's, a wall's, a bound part's host's)."""
    normal = hit.box.normal(hit.side)
    away = -1.0 if hit.see_through else 1.0          # into the space: in front of the face, or behind the door
    if hit.see_through:
        depth = hit.box.size(side_axis(hit.side)) + NUDGE
        point = tuple(p - n * depth for p, n in zip(hit.point, normal))
        extra: tuple = ()
    else:
        point = tuple(p + n * NUDGE for p, n in zip(hit.point, normal))
        extra = ((hit.box.owner, hit.box.role),)
    frame, origin = hit.box.frame, None if hit.see_through else hit.point
    first = space_around(scene, point, frame, hit.box.owner, extra, hit)
    # Look from the middle of the space's depth: a shelf set back from the back (or from a door) still closes it.
    deep = first.bounds.get(side_of(side_axis(hit.side), int(away * hit.box.normal_sign(hit.side))))
    if deep is not None and deep.found and deep.distance > 2 * NUDGE:
        middle = tuple(p + away * n * deep.distance / 2 for p, n in zip(point, normal))
        return space_around(scene, middle, frame, hit.box.owner, extra, hit, origin or point)
    return space_around(scene, point, frame, hit.box.owner, extra, hit, origin)


def space_between(scene: Scene, first: Hit, second: Hit) -> Space:
    """The space in front of ``first`` closed by ``second`` on the far side (October 2026, "Between two faces"): the
    board runs from one to the other however many parts stand between them; its other directions are the faces round
    the first click. The two faces must look at each other (ValueError with the reason)."""
    if first.see_through or second.see_through:
        raise ValueError(tr("A door or a drawer front carries no board: pick faces inside the cabinet."))
    if first.ref == second.ref:
        raise ValueError(tr("Pick two different faces: the board runs from the first to the second."))
    normal = first.box.normal(first.side)
    across = dot([b - a for a, b in zip(first.point, second.box.face_point(second.side))], normal)
    if dot(normal, second.box.normal(second.side)) > -1.0 + PARALLEL or across <= TOLERANCE:
        raise ValueError(tr("The two faces must look at each other across a space: pick a face, then the face "
                            "opposite it."))
    space = space_at(scene, first)
    direction = side_of(side_axis(first.side), first.box.normal_sign(first.side))
    bounds = dict(space.bounds)
    bounds[direction] = Bound(direction, second.ref, face_label(scene, second.box, second.side), round(across, 6),
                              "face")
    return replace(space, bounds=bounds)


def kind_between(space: Space) -> str:
    """The board between two faces: lying between two side faces (a shelf), standing between a bottom and a top."""
    hit = space.hit
    return "partition" if hit is not None and side_axis(hit.side) == 2 else "shelf"


# ---------------------------------------------------------------------------------------------- a board for it
def kind_of_axis(axis: int) -> str:
    return next(kind for kind, value in THICKNESS_AXIS.items() if value == axis)


def kind_name(kind: str) -> str:
    return tr(KIND_NAMES[kind])


def default_placing(space: Space, kind: str) -> str:
    """On the clicked face when it is parallel to the board and is no board itself (a wall, the floor, a reference
    volume: the board lies against it), else spread in the space when both sides are closed, else on the face that is
    there. November 2026: a click on a board's own face (the bottom's top, a side's inner face) never lays a second
    board right on it: the new one goes into the space."""
    t = THICKNESS_AXIS[kind]
    hit = space.hit
    if hit is not None and not hit.see_through and side_axis(hit.side) == t and hit.box.thickness_axis < 0:
        return "face"
    return "spread" if space.bound(t, -1).found and space.bound(t, 1).found else "face"


def _open_message(space: Space, axis: int) -> str:
    words = " / ".join(tr(DIRECTION_WORDS[side_of(axis, sign)]) for sign in (-1, 1))
    return tr("Nothing closes the space {sides}: click into a space between parts.", sides=words.lower())


def propose(space: Space, kind: str = "shelf", placing: str = "auto", count: int = 1, align: str = "",
            gap: float = 0.0, thickness: float | None = None, panel: PanelModel | None = None, label: str | None = None,
            on: FaceRef | None = None, role: str = "bound_1") -> BoundPart:
    """A bound part filling the space: ``kind`` shelf / partition / divider; ``placing`` spread (``count`` copies
    with equal gaps), face (on ``on``, the clicked face or the face there is; ``align`` and ``gap``) or auto (see
    ``default_placing``). Raises ValueError with the reason when the space cannot hold it."""
    if kind not in KINDS:
        raise ValueError(tr("A board here is a shelf, a partition or a divider."))
    if placing not in PLACINGS:
        raise ValueError(tr("Unknown way of placing the bound part."))
    panel = panel or DEFAULT_MODEL
    t = THICKNESS_AXIS[kind]
    spans = []
    for axis in ACROSS[t]:
        low, high = space.bound(axis, -1), space.bound(axis, 1)
        if low.found and high.found:
            spans.append(Span(Anchor(low.ref), Anchor(high.ref)))
        elif low.found or high.found:
            one = low if low.found else high
            spans.append(Span(Anchor(one.ref), None, OPEN_SIZE, "out" if one.how == "face" else "in"))
        else:
            raise ValueError(_open_message(space, axis))
    low, high = space.bound(t, -1), space.bound(t, 1)
    mode = default_placing(space, kind) if placing == "auto" else placing
    if mode == "spread":
        if not (low.found and high.found):
            raise ValueError(tr("Spreading needs a face on both sides of the space; place the board on a face "
                                "instead."))
        count = max(1, min(int(count), MAX_COUNT))
        layout = Layout("spread", Anchor(low.ref), Anchor(high.ref), "above", count)
    else:
        face, looks_in = None, True
        hit = space.hit
        clicked = hit.ref if hit is not None and not hit.see_through and side_axis(hit.side) == t else None
        if on is not None and on in (low.ref, high.ref, clicked):    # a face across the board is not used
            face = on
            looks_in = not any(b.ref == on and b.how == "edge" for b in space.bounds.values())
        elif clicked is not None:
            face = clicked
        else:
            chosen = low if low.found and low.how == "face" else high if high.found and high.how == "face" else \
                low if low.found else high
            if not chosen.found:
                raise ValueError(_open_message(space, t))
            face, looks_in = chosen.ref, chosen.how == "face"
        if align not in ALIGNS:
            align = "above" if looks_in else "below"
        layout = Layout("face", Anchor(face, gap), None, align)
    return BoundPart(layout, spans[0], spans[1], role, kind_name(kind) if label is None else label,
                     thickness if thickness is not None else panel.thickness, panel)


def placing_of(spec: BoundPart) -> str:
    return "spread" if spec.layout.mode == "spread" else "face"


# ---------------------------------------------------------------------------------------------- what 3D shows
@dataclass(frozen=True)
class FaceMark:
    slot: str                                  # start, end, a1, a2, b1, b2
    tone: str                                  # place, a, b
    corners: tuple                             # 4 world points
    label: str


@dataclass(frozen=True)
class BoardMark:
    corners: tuple                             # 8 world points: low/high of x, y, z (x fastest)


@dataclass(frozen=True)
class Marks:
    faces: tuple = ()
    boards: tuple = ()
    proposal: bool = True                      # see-through boards to be made; False: the outline of a part
    point: tuple | None = None                 # the clicked point

    @property
    def empty(self) -> bool:
        return not self.faces and not self.boards

    def refs(self) -> dict[str, str]:
        return {mark.slot: mark.label for mark in self.faces}


def _gap(coordinate: float, low: float, high: float) -> float:
    """How far a face's plane is from the boards (0 when it touches them or lies between them)."""
    if coordinate <= low:
        return low - coordinate
    if coordinate >= high:
        return coordinate - high
    return 0.0


def face_rect(box: Box, side: str, near: tuple | None = None, reach: float = HOVER_REACH) -> tuple:
    """November 2026: the rectangle of a face of a part (4 world corners, LIFT mm in front of it); a large face (a wall,
    the floor, a turned plane) only within ``reach`` mm of ``near`` (a world point)."""
    axis = side_axis(side)
    local_near = box.frame.local(near) if near is not None else None
    coordinate = box.coordinate(side).value + LIFT * box.normal_sign(side)
    ranges = {}
    for other in range(3):
        if other == axis:
            continue
        low, high = box.low[other].value, box.high[other].value
        if local_near is not None:
            low, high = max(low, local_near[other] - reach), min(high, local_near[other] + reach)
            if high - low < 1.0:
                low, high = local_near[other] - reach / 4, local_near[other] + reach / 4
        ranges[other] = (low, high)
    u, v = sorted(ranges)
    corners = []
    for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
        local = [0.0, 0.0, 0.0]
        local[axis] = coordinate
        local[u] = ranges[u][a]
        local[v] = ranges[v][b]
        corners.append(box.frame.world(local))
    return tuple(corners)


def board_face_rect(solution: Solution, face: str) -> tuple | None:
    """The rectangle of a face (``a1`` … ``t2``) of a solved board's first copy (world corners, lifted off it)."""
    if solution is None or solution.host is None or not solution.copies or face not in solution.faces:
        return None
    axis, sign = solution.faces[face]
    copy = solution.copies[0]
    low = [lo.value for lo in copy.low]
    high = [hi.value for hi in copy.high]
    others = [i for i in range(3) if i != axis]
    corners = []
    for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
        local = [0.0, 0.0, 0.0]
        local[axis] = (high if sign > 0 else low)[axis] + LIFT * sign
        local[others[0]] = (low, high)[a][others[0]]
        local[others[1]] = (low, high)[b][others[1]]
        corners.append(solution.host.frame.world(local))
    return tuple(corners)


def _boards(solution: Solution | None) -> tuple:
    if solution is None or solution.host is None or not solution.ok:
        return ()
    boards = []
    for copy in solution.copies:
        corners = []
        for z in (copy.low[2].value, copy.high[2].value):
            for y in (copy.low[1].value, copy.high[1].value):
                for x in (copy.low[0].value, copy.high[0].value):
                    corners.append(solution.host.frame.world((x, y, z)))
        boards.append(BoardMark(tuple(corners)))
    return tuple(boards)


def hover_marks(hit: Hit | None, label: str, tone: str = "hover", solution: Solution | None = None,
                board_face: tuple[Solution, str] | None = None) -> Marks:
    """November 2026: what the 3D view shows under the mouse — the face there (``tone`` "hover", "refused" or
    "active") with what a click on it would do, the boards a click would make or change (see-through), and a face of
    the board being edited (``board_face``: its solution and the face, e.g. the face about to be bound)."""
    faces = []
    if hit is not None:
        faces.append(FaceMark("hover", tone, face_rect(hit.box, hit.side, hit.point), label))
    if board_face is not None:
        corners = board_face_rect(*board_face)
        if corners is not None:
            faces.append(FaceMark("board", "active", corners, "" if hit is not None else label))
    return Marks(tuple(faces), _boards(solution), True, None)


def marks(scene: Scene, solution: Solution | None, space: Space | None = None, proposal: bool = True) -> Marks:
    """The faces of a solved bound part as rectangles around its boards, and the boards themselves."""
    point = space.hit.point if space is not None and space.hit is not None else None
    if solution is None or solution.host is None or not solution.ok or not solution.copies:
        return Marks(point=point, proposal=proposal)
    host = solution.host
    lows = [min(c.low[i].value for c in solution.copies) for i in range(3)]
    highs = [max(c.high[i].value for c in solution.copies) for i in range(3)]
    centre = host.frame.world(tuple((lo + hi) / 2 for lo, hi in zip(lows, highs)))
    reach = max(hi - lo for lo, hi in zip(lows, highs)) / 2 + MARGIN
    faces = []
    for slot, ref in solution.spec.references():
        found = scene.resolve(ref)
        if isinstance(found, str):
            continue
        try:
            plane = plane_in(host, found.box, found.side)
        except NotParallel:
            continue
        extent = box_in_host(host, found.box) if isinstance(plane, Plane) else None
        if extent is None:
            # November 2026: a face at an angle to the board's frame (a turned face, a slope): its own rectangle.
            faces.append(FaceMark(slot, TONES[slot], face_rect(found.box, found.side, centre, reach),
                                  solution.labels.get(slot) or scene.label(ref)))
            continue
        ranges = {}
        for axis in range(3):
            if axis == plane.axis:
                continue
            low = max(extent[0][axis], lows[axis] - MARGIN)
            high = min(extent[1][axis], highs[axis] + MARGIN)
            if high - low < 1.0:
                low, high = lows[axis] - MARGIN / 2, highs[axis] + MARGIN / 2
            ranges[axis] = (low, high)
        u, v = sorted(ranges)
        coordinate = plane.coordinate.value + LIFT * plane.sign
        corners = []
        for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
            local = [0.0, 0.0, 0.0]
            local[plane.axis] = coordinate
            local[u] = ranges[u][a]
            local[v] = ranges[v][b]
            corners.append(host.frame.world(local))
        text = solution.labels.get(slot) or scene.label(ref)
        gap = _gap(plane.coordinate.value, lows[plane.axis], highs[plane.axis])
        if gap > 0.05:
            text = f"{text} · {length(gap)}"
        faces.append(FaceMark(slot, TONES[slot], tuple(corners), text))
    return Marks(tuple(faces), _boards(solution), proposal, point)


def centre_of(solution: Solution) -> tuple[float, float, float] | None:
    """The world centre of a solved part's first copy (a point inside the space it fills)."""
    if solution is None or solution.host is None or not solution.copies:
        return None
    copy = solution.copies[0]
    return solution.host.frame.world(tuple((lo.value + hi.value) / 2 for lo, hi in zip(copy.low, copy.high)))


def kind_of(solution: Solution) -> str:
    return kind_of_axis(solution.axes.get("t", 2)) if solution is not None and solution.axes else "shelf"


__all__ = ["ACROSS", "Bound", "BoardMark", "DIRECTION_WORDS", "FaceMark", "Hit", "KINDS", "KIND_NAMES", "Marks",
           "PLACINGS", "SEE_THROUGH", "Space", "THICKNESS_AXIS", "board_face_rect", "centre_of", "default_placing",
           "face_at", "face_rect", "hover_marks", "kind_name", "kind_of", "kind_of_axis", "marks", "placing_of",
           "propose", "space_around", "space_at"]
