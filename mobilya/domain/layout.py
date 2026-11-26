"""Floor plan of a project: where placed cabinets stand, how a run turns a corner, and its worktops.

Pure Python, shared with FreeCAD 3.11. A model is what ``inspect_cabinet`` reports (or a test
builds): ``parameters`` (the Cabinet fields), ``placement`` (x, y, z in mm, rotation in degrees
about Z) and ``name``/``label``. Cabinets are placed at right angles (0/90/180/270°); other
rotations are left out of the run logic. In cabinet coordinates the back is towards +Y, so a
run along the back wall has rotation 0 and its fronts face −Y; a run along the right-hand wall
has rotation 270 and its fronts face −X.

Stage K+: cabinets at any other angle (a wall that is not at a right angle) still get worktops. Such a
board has its own frame (``WorktopPiece.angle``, ``origin``, ``board``): a rectangle along the run with
(0, 0) at its front left corner, X along the run and Y towards the back, rotated by ``angle``. Where two
runs that are not both at right angles meet at a corner, both boards are mitred: cut along the line from
the inner wall corner (where their backs meet) to where their front edges meet, and lengthened up to that
line (``outline`` keeps the cut shape in the board's frame, the cut list the rectangle it is cut from).
Right-angled kitchens keep their butt-jointed boards exactly as before.
"""
from dataclasses import dataclass, field
import math
from typing import Any, Iterable

from mobilya.i18n import tr
from .cabinet import Cabinet, cutout_name

TOLERANCE = 0.5          # mm; touching edges within this are one run
CORNER_GAP = 200.0       # a worktop piece ends at most this far in front of the perpendicular one: close it


def spec_of(model: dict[str, Any]) -> Cabinet:
    return Cabinet.of(model["parameters"])


def right_angle(model: dict[str, Any]) -> int | None:
    """The rotation as 0/90/180/270, or None for any other angle."""
    rotation = float(model.get("placement", {}).get("rotation", 0.0)) % 360
    nearest = round(rotation / 90) * 90 % 360
    return int(nearest) if abs(rotation - nearest) < 1e-6 or abs(rotation - nearest - 360) < 1e-6 else None


def to_plan(rect: tuple[float, float, float, float], placement: dict[str, float],
            rotation: int) -> tuple[float, float, float, float]:
    """A cabinet-local (x0, x1, y0, y1) rectangle in project coordinates."""
    x0, x1, y0, y1 = rect
    px, py = placement.get("x", 0.0), placement.get("y", 0.0)
    cos, sin = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[rotation]
    xs, ys = [], []
    for x, y in ((x0, y0), (x1, y1)):
        xs.append(px + x * cos - y * sin)
        ys.append(py + x * sin + y * cos)
    return min(xs), max(xs), min(ys), max(ys)


def plan_rectangles(model: dict[str, Any]) -> list[tuple[float, float, float, float]]:
    """Where the cabinet stands on the floor (carcass, fronts, fillers), in project coordinates."""
    rotation = right_angle(model)
    if rotation is None:
        return []
    placement = model.get("placement", {})
    return [to_plan(rect, placement, rotation) for rect in spec_of(model).plan_outline()]


def in_band(model: dict[str, Any], low: float, high: float) -> bool:
    """Whether the cabinet's height range overlaps [low, high) (base and wall runs are separate bands)."""
    z = model.get("placement", {}).get("z", 0.0)
    return z < high and low < z + spec_of(model).height


def run_turn(model: dict[str, Any], spec: Cabinet, side: str = "right") -> dict[str, float] | None:
    """Where the run along the other wall of a corner unit begins, for a corner on `side`.

    Corner on the right: the run continues after the corner, rotated 90° clockwise, from the end of
    the L's second arm (or in front of a blind corner's filler). Corner on the left: the corner is
    the start of the run, and the other wall's run grows from the corner towards the room, rotated
    90° counter-clockwise. "x"/"y" is the anchor on the other wall where that run touches the corner;
    "direction" is +1 when new cabinets start at the anchor, −1 when they end at it.
    """
    corner = spec_of(model)
    rotation = right_angle(model)
    if not corner.is_corner or corner.corner_side != side or rotation is None:
        return None
    wall_x = corner.width if side == "right" else 0.0
    if corner.corner_type == "l_shape":
        end = corner.depth - corner.corner_width
    else:
        front = corner.front_thickness if corner.has_fronts and not corner.inset else 0.0
        end = -front - corner.corner_filler
    x0, _, y0, _ = to_plan((wall_x, wall_x, end, end), model.get("placement", {}), rotation)
    turned = (rotation - 90) % 360 if side == "right" else (rotation + 90) % 360
    return {"x": x0, "y": y0, "z": float(model.get("placement", {}).get("z", 0.0)), "rotation": float(turned),
            "direction": 1.0 if side == "right" else -1.0}


def _vector(rotation: int, x: float, y: float) -> tuple[float, float]:
    cos, sin = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[rotation]
    return x * cos - y * sin, x * sin + y * cos


def _local_point(model: dict[str, Any], rotation: int, x: float, y: float) -> tuple[float, float]:
    placement = model.get("placement", {})
    dx, dy = _vector(rotation, x, y)
    return placement.get("x", 0.0) + dx, placement.get("y", 0.0) + dy


def continue_run(models: Iterable[dict[str, Any]], spec: Cabinet, elevation: float = 0.0,
                 side: str = "right") -> dict[str, float] | None:
    """Placement of a new cabinet on the other wall of a corner unit in its height band; None without one.

    `side="right"`: after a corner on the right (the run turns there; a U turns again at the next
    corner). `side="left"`: on the other wall of a corner on the left, where the run starts.
    Cabinets already standing along that wall (same rotation, back on the same wall line) are
    followed to the end of that run, so cabinets keep being added one after the other.
    """
    band = [m for m in models if in_band(m, elevation, elevation + spec.height)]
    corners = [m for m in band if run_turn(m, spec, side) is not None]
    for corner in corners:
        placement, chain = _follow(band, corner, spec, elevation, side)
        # A U-shaped run turns again at a corner further along: continue after the last corner.
        if not any(other in chain for other in corners if other is not corner):
            return placement
    return None


def left_corner_in_band(models: Iterable[dict[str, Any]], spec: Cabinet, elevation: float = 0.0) -> bool:
    """Whether a corner unit with its corner on the left stands in this height band (a run can start there)."""
    return continue_run(models, spec, elevation, "left") is not None


def _dot(point: tuple[float, float], vector: tuple[float, float]) -> float:
    return point[0] * vector[0] + point[1] * vector[1]


def _follow(band: list[dict[str, Any]], corner: dict[str, Any], spec: Cabinet, elevation: float,
            side: str = "right") -> tuple[dict[str, float], list[dict[str, Any]]]:
    """(placement after the cabinets standing in a row on the corner's other wall, those cabinets)."""
    turn = run_turn(corner, spec, side)
    rotation = int(turn["rotation"])
    forward = turn["direction"] > 0
    along = _vector(rotation, 1.0, 0.0)          # run direction (local X of the cabinets on that wall)
    normal = _vector(rotation, 0.0, 1.0)         # towards the wall
    anchor = (turn["x"], turn["y"])
    wall = _dot(anchor, normal)
    position = _dot(anchor, along)               # next free start (forward) or end (backward)
    chain: list[dict[str, Any]] = []
    moved = True
    while moved:
        moved = False
        for model in band:
            if model is corner or model in chain or right_angle(model) != rotation:
                continue
            other = spec_of(model)
            if abs(_dot(_local_point(model, rotation, 0.0, other.outer_back), normal) - wall) > TOLERANCE:
                continue
            start = _dot(_local_point(model, rotation, -other.outer_left, 0.0), along)
            end = _dot(_local_point(model, rotation, other.width + other.outer_right, 0.0), along)
            if abs((start if forward else end) - position) <= TOLERANCE:
                position = end if forward else start
                chain.append(model)
                moved = True
    step = position + spec.outer_left if forward else position - spec.width - spec.outer_right
    across = wall - spec.outer_back
    x = step * along[0] + across * normal[0]
    y = step * along[1] + across * normal[1]
    return {"x": round(x, 6) + 0.0, "y": round(y, 6) + 0.0, "z": float(elevation), "rotation": float(rotation)}, chain


# --- worktops ----------------------------------------------------------------------------------
MAX_WORKTOP_LENGTH = 4080.0  # a 4100 mm worktop slab less 10 mm trim at each end
MIN_CUTOUT_JOINT = 100.0     # a sink/hob cut-out keeps this far from a joint or the end of the worktop
MIN_WORKTOP_PIECE = 300.0    # no sliver of worktop when a long run is split
LONG_JOINT = 500.0           # joints this long (a full worktop depth) take three bolts, shorter ones two
MITRE_REACH = 1500.0         # K+: a board is lengthened at most this far to meet a mitred corner
FREE_SPAN = 300.0            # K+: a board reaching further than this past its cabinets needs a support batten
MITRE_GAP = 1000.0           # K+: two runs whose worktops are further apart than this never meet in a mitre


@dataclass(frozen=True)
class Cutout:
    """A sink or hob cut-out in project coordinates."""
    kind: str                 # "sink" | "hob"
    x0: float
    x1: float
    y0: float
    y1: float
    cabinet: str = ""
    local: tuple = ()         # K+: (x0, x1, y0, y1) on a board with its own frame (x0..y1 are then its plan box)
    shape: str = "rect"       # November 2026: "round" / "ellipse": the ellipse inscribed in its box (``local`` if set)

    @property
    def curved(self) -> bool:
        return self.shape != "rect"

    @property
    def size(self) -> tuple[float, float]:
        if self.local:
            return round(self.local[1] - self.local[0], 3), round(self.local[3] - self.local[2], 3)
        return round(self.x1 - self.x0, 3), round(self.y1 - self.y0, 3)


@dataclass(frozen=True)
class WorktopPiece:
    """One worktop board in project coordinates (an axis-aligned slab)."""
    role: str
    x0: float
    x1: float
    y0: float
    y1: float
    z: float                  # underside
    thickness: float
    material: str
    axis: str                 # "X" or "Y": the run direction, along the board's length
    cabinets: tuple[str, ...] = ()
    cutouts: tuple[Cutout, ...] = ()
    loose_joints: tuple[float, ...] = ()   # joints of a split that could not sit over a cabinet side
    units: tuple[str, ...] = ()            # the FreeCAD names of the cabinets under it (keys of the numbering)
    # K+: a board with its own frame (a run at another angle, or a mitred corner). x0..y1 are then its plan box;
    # positions along it (``along``, loose joints, ``Cutout.local``) are in its frame.
    angle: float | None = None             # degrees from +X of the board's X axis (along the run)
    origin: tuple = ()                     # plan (x, y) of the board's front left corner
    board: tuple = ()                      # (length, width) of the rectangle it is cut from
    outline: tuple = ()                    # ((x, y), …) in the board's frame when it is not that rectangle
    free_ends: tuple = ()                  # (start, end): how far it reaches past its cabinets into a mitred corner

    @property
    def number(self) -> int:
        return int(self.role.rsplit("_", 1)[1])

    @property
    def label(self) -> str:
        return tr("Worktop {number}", number=self.number)

    @property
    def framed(self) -> bool:
        return self.angle is not None

    @property
    def length(self) -> float:
        if self.framed:
            return round(self.board[0], 3)
        return round(self.x1 - self.x0 if self.axis == "X" else self.y1 - self.y0, 3)

    @property
    def width(self) -> float:
        if self.framed:
            return round(self.board[1], 3)
        return round(self.y1 - self.y0 if self.axis == "X" else self.x1 - self.x0, 3)

    @property
    def size(self) -> tuple[float, float, float]:
        if self.framed:
            return round(self.board[0], 3), round(self.board[1], 3), float(self.thickness)
        return round(self.x1 - self.x0, 3), round(self.y1 - self.y0, 3), float(self.thickness)

    @property
    def position(self) -> tuple[float, float, float]:
        if self.framed:
            return round(self.origin[0], 3), round(self.origin[1], 3), round(self.z, 3)
        return round(self.x0, 3), round(self.y0, 3), round(self.z, 3)

    def along(self) -> tuple[float, float]:
        """(start, end) of the piece along its run."""
        if self.framed:
            return 0.0, self.length
        return (self.x0, self.x1) if self.axis == "X" else (self.y0, self.y1)

    def to_plan(self, x: float, y: float) -> tuple[float, float]:
        """A point of a framed board (its own x along, y towards the back) in project coordinates."""
        a = math.radians(self.angle or 0.0)
        return (round(self.origin[0] + x * math.cos(a) - y * math.sin(a), 6) + 0.0,
                round(self.origin[1] + x * math.sin(a) + y * math.cos(a), 6) + 0.0)

    def to_board(self, x: float, y: float) -> tuple[float, float]:
        a = math.radians(self.angle or 0.0)
        dx, dy = x - self.origin[0], y - self.origin[1]
        return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)

    def shape(self) -> tuple[tuple[float, float], ...]:
        """The board's outline in its own frame (framed boards): the cut shape, or the whole rectangle."""
        length, width = self.board
        return self.outline or ((0.0, 0.0), (length, 0.0), (length, width), (0.0, width))

    def polygon(self) -> list[tuple[float, float]]:
        """The board's outline in project coordinates, anticlockwise."""
        if self.framed:
            return [self.to_plan(x, y) for x, y in self.shape()]
        return [(self.x0, self.y0), (self.x1, self.y0), (self.x1, self.y1), (self.x0, self.y1)]

    def waste(self, margin: float = 10.0) -> list[list[tuple[float, float]]]:
        """Framed boards: what a mitre cuts off, in the board's frame, as polygons reaching ``margin`` past the
        rectangle (no face of the cut lies on a face of the board)."""
        if not self.framed or not self.outline:
            return []
        length, width = self.board
        big = [(-margin, -margin), (length + margin, -margin), (length + margin, width + margin), (-margin, width + margin)]
        result = []
        points = list(self.outline)
        for index, p in enumerate(points):
            q = points[(index + 1) % len(points)]
            on_edge = (abs(p[0] - q[0]) < 0.01 and min(abs(p[0]), abs(p[0] - length)) < 0.01) or                 (abs(p[1] - q[1]) < 0.01 and min(abs(p[1]), abs(p[1] - width)) < 0.01)
            if on_edge:
                continue
            m = (-(q[1] - p[1]), q[0] - p[0])
            result.append(_clip(big, (m[0], m[1], m[0] * p[0] + m[1] * p[1])))
        return result

    def cutout_along(self, cutout: Cutout) -> tuple[float, float]:
        """(start, end) of a cut-out along the board, in the same terms as ``along``."""
        if self.framed:
            return cutout.local[0], cutout.local[1]
        return _along(cutout, self.axis)


@dataclass(frozen=True)
class WorktopJoint:
    """Two worktop boards meeting edge to edge (a split of a long run or a corner)."""
    first: str
    second: str
    length: float
    x: float                  # middle of the joint line
    y: float
    angle: float | None = None    # K+: direction of a joint line that is not along X or Y (degrees), e.g. a mitre

    @property
    def bolts(self) -> int:
        return 3 if self.length >= LONG_JOINT else 2


def worktop_outline(spec: Cabinet) -> list[tuple[float, float, float, float, str]]:
    """Cabinet-local (x0, x1, y0, y1, run axis) of the worktop over this cabinet; [] without a worktop.

    The worktop reaches the back (the wall) and stands `worktop_overhang` in front of the door
    plane, measured from the front thickness even on open cabinets so a run keeps one depth.
    """
    if not spec.worktop_thickness:
        return []
    front = -(spec.front_thickness + spec.worktop_overhang)
    if spec.corner_type == "l_shape":
        w, d, wb = spec.width, spec.depth, spec.corner_width
        rects = [(0.0, w, front, d, "X"), (w - d + front, w, d - wb, front, "Y")]
        if spec.corner_side == "left":
            rects = [(w - x1, w - x0, y0, y1, axis) for x0, x1, y0, y1, axis in rects]
        return rects
    left = spec.outer_left + (spec.worktop_end_overhang if spec.end_panel_left else 0.0)
    right = spec.outer_right + (spec.worktop_end_overhang if spec.end_panel_right else 0.0)
    return [(-left, spec.width + right, front, spec.outer_back + spec.worktop_back_overhang, "X")]


def _seams(spec: Cabinet) -> list[tuple[float, float, str]]:
    """Cabinet-local points on the lines a worktop joint may sit over (sides, partitions, an L's arm end),
    with the local run axis of the worktop they belong to."""
    points = [(0.0, 0.0, "X"), (float(spec.width), 0.0, "X")]
    if spec.corner_type == "l_shape":
        points.append((0.0, spec.depth - spec.corner_width, "Y"))
    t = spec.panel_thickness
    points += [(p.position[0] + t / 2, 0.0, "X") for p in spec.parts() if p.role.startswith("partition_")]
    return points


@dataclass
class _Piece:
    x0: float
    x1: float
    y0: float
    y1: float
    axis: str
    cabinets: list
    seams: list = field(default_factory=list)       # positions along the run a joint may sit over
    cutouts: list = field(default_factory=list)
    spans: list = field(default_factory=list)       # (cabinet, start, end, cabinet key) along the run
    loose: list = field(default_factory=list)
    angle: float | None = None                      # K+: the run's direction, the back on its left (degrees)
    free: bool = False                              # K+: an island's or a peninsula's (its back shows)

    def along(self) -> tuple[float, float]:
        return (self.x0, self.x1) if self.axis == "X" else (self.y0, self.y1)

    def cut(self, low: float, high: float) -> "_Piece":
        """The part of this piece between two positions along the run."""
        x0, x1, y0, y1 = (low, high, self.y0, self.y1) if self.axis == "X" else (self.x0, self.x1, low, high)
        spans = [s for s in self.spans if s[1] < high - TOLERANCE and s[2] > low + TOLERANCE]
        cutouts = [c for c in self.cutouts if low - TOLERANCE <= _along(c, self.axis)[0]
                   and _along(c, self.axis)[1] <= high + TOLERANCE]
        return _Piece(x0, x1, y0, y1, self.axis, list(dict.fromkeys(s[0] for s in spans)), self.seams, cutouts,
                      spans, angle=self.angle, free=self.free)


def _along(cutout: Cutout, axis: str) -> tuple[float, float]:
    return (cutout.x0, cutout.x1) if axis == "X" else (cutout.y0, cutout.y1)


def worktop_pieces(models: Iterable[dict[str, Any]], max_length: float = MAX_WORKTOP_LENGTH,
                   next_number: int | None = None) -> list[WorktopPiece]:
    """The worktop boards of the project.

    One piece per straight run of touching cabinets with the same worktop (height, thickness,
    material and depth); corners are butt-jointed. A run longer than a slab is split over a cabinet
    side or partition, never closer than MIN_CUTOUT_JOINT to a sink or hob cut-out.
    """
    models = list(models)
    groups: dict[tuple, list[_Piece]] = {}
    strips: dict[tuple, list[_Strip]] = {}
    for model in models:
        spec = spec_of(model)
        rotation = right_angle(model)
        if not spec.worktop_thickness:
            continue
        placement = model.get("placement", {})
        z = round(float(placement.get("z", 0.0)) + spec.height, 3)
        key = (z, float(spec.worktop_thickness), spec.worktop_material.strip())
        name = model.get("label") or model.get("name", "")
        unit = model.get("name") or name
        if rotation is None:            # K+: a run at another angle
            strips.setdefault(key, []).extend(_cabinet_strips(model, spec, name, unit))
            groups.setdefault(key, [])
            continue
        local_cut = spec.cutout_outline()
        cutouts = []
        if local_cut is not None:
            cx0, cx1, cy0, cy1 = to_plan(local_cut, placement, rotation)
            cutouts.append(Cutout(spec.cutout, cx0, cx1, cy0, cy1, name, shape=spec.cutout_shape))
        seams = [(to_plan((x, x, y, y), placement, rotation), axis) for x, y, axis in _seams(spec)]
        for x0, x1, y0, y1, axis in worktop_outline(spec):
            arm = axis
            own = [s for s, seam_axis in seams if seam_axis == axis]
            gx0, gx1, gy0, gy1 = to_plan((x0, x1, y0, y1), placement, rotation)
            if rotation in (90, 270):
                axis = "Y" if axis == "X" else "X"
            along = (gx0, gx1) if axis == "X" else (gy0, gy1)
            piece = _Piece(gx0, gx1, gy0, gy1, axis, [name],
                           [s[0] if axis == "X" else s[2] for s in own],
                           [c for c in cutouts if gx0 - TOLERANCE <= c.x0 and c.x1 <= gx1 + TOLERANCE
                            and gy0 - TOLERANCE <= c.y0 and c.y1 <= gy1 + TOLERANCE],
                           [(name, *along, unit)], angle=_arm_angle(spec, rotation, arm), free=_free(spec))
            groups.setdefault(key, []).append(piece)
    pieces: list[WorktopPiece] = []
    for (z, thickness, material), items in groups.items():
        items = _merge(items)
        _butt_corners(items)
        framed = _mitre(items, _merge_strips(strips.get((z, thickness, material), [])))
        for item in [part for piece in items for part in _split(piece, max_length)]:
            pieces.append(WorktopPiece("", item.x0, item.x1, item.y0, item.y1, z, thickness, material, item.axis,
                                       tuple(dict.fromkeys(item.cabinets)), tuple(item.cutouts),
                                       tuple(item.loose), tuple(dict.fromkeys(s[3] for s in item.spans))))
        for strip in framed:
            pieces.extend(_strip_pieces(strip, z, thickness, material, max_length))
    pieces.sort(key=lambda p: (p.z, p.x0, -p.y1))
    numbers = worktop_numbers(pieces, models, next_number)
    return [WorktopPiece(f"worktop_{n}", p.x0, p.x1, p.y0, p.y1, p.z, p.thickness, p.material, p.axis, p.cabinets,
                         p.cutouts, p.loose_joints, p.units, p.angle, p.origin, p.board, p.outline, p.free_ends)
            for n, p in zip(numbers, pieces)]


def worktop_numbers(pieces: list[WorktopPiece], models: Iterable[dict[str, Any]],
                    next_number: int | None = None) -> list[int]:
    """Persistent worktop numbers (the ``WT-<nn>`` of the production IDs), one per piece in plan order.

    Every cabinet under a worktop remembers its number per run direction (``worktop_numbers`` of the
    model, ``{"X": 2}``). A piece keeps the number most of its cabinets remember, so adding, moving or
    deleting a cabinet elsewhere never renumbers it; a piece no cabinet remembers (a new run, the second
    half of a split) takes the next number: ``next_number`` (the document's counter, which never goes
    down) or one past the highest number in use. Without remembered numbers and counter (an older file,
    a project outside FreeCAD) the pieces are numbered in plan order, as before.
    """
    remembered: dict[tuple[str, str], int] = {}
    for model in models:
        for axis, number in (model.get("worktop_numbers") or {}).items():
            remembered[(model.get("name", ""), axis)] = int(number)
    if not remembered and next_number is None:
        return list(range(1, len(pieces) + 1))
    votes = []
    for index, piece in enumerate(pieces):
        counted: dict[int, int] = {}
        for unit in piece.units:
            number = remembered.get((unit, piece.axis))
            if number:
                counted[number] = counted.get(number, 0) + 1
        votes += [(-count, index, number) for number, count in counted.items()]
    numbers: list[int | None] = [None] * len(pieces)
    for _, index, number in sorted(votes):
        if numbers[index] is None and number not in numbers:
            numbers[index] = number
    following = max([next_number or 1, *(n + 1 for n in remembered.values()), *(n + 1 for n in numbers if n)])
    for index, number in enumerate(numbers):
        if number is None:
            numbers[index] = following
            following += 1
    return numbers


def _merge(items: list[_Piece]) -> list[_Piece]:
    merged = True
    while merged:
        merged = False
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                if a.axis != b.axis:
                    continue
                if a.axis == "X":
                    same = abs(a.y0 - b.y0) <= TOLERANCE and abs(a.y1 - b.y1) <= TOLERANCE
                    touch = b.x0 <= a.x1 + TOLERANCE and a.x0 <= b.x1 + TOLERANCE
                else:
                    same = abs(a.x0 - b.x0) <= TOLERANCE and abs(a.x1 - b.x1) <= TOLERANCE
                    touch = b.y0 <= a.y1 + TOLERANCE and a.y0 <= b.y1 + TOLERANCE
                if same and touch:
                    a.x0, a.x1 = min(a.x0, b.x0), max(a.x1, b.x1)
                    a.y0, a.y1 = min(a.y0, b.y0), max(a.y1, b.y1)
                    a.cabinets += b.cabinets
                    a.seams += b.seams
                    a.cutouts += b.cutouts
                    a.spans += b.spans
                    a.free = a.free or b.free
                    items.remove(b)
                    merged = True
                    break
            if merged:
                break
    return items


def _butt_corners(items: list[_Piece]) -> None:
    """A run along the other wall stops at (or is extended to) the front edge of the corner's worktop."""
    for p in items:
        for q in items:
            if p is q or p.axis == q.axis:
                continue
            if p.axis == "Y" and q.axis == "X":
                inside = p.x0 >= q.x0 - TOLERANCE and p.x1 <= q.x1 + TOLERANCE
                # K+: a peninsula's worktop (seating overhang, decor back) reaches past the end of the run it
                # butts against: that run's board is lengthened to its outer edge, so the corner stays closed.
                beyond = p.x1 > q.x1 + TOLERANCE and q.x0 + TOLERANCE < p.x0 < q.x1 - TOLERANCE
                before = p.x0 < q.x0 - TOLERANCE and q.x0 + TOLERANCE < p.x1 < q.x1 - TOLERANCE
                if (beyond or before) and (-1e-6 < q.y0 - p.y1 <= CORNER_GAP or -1e-6 < p.y0 - q.y1 <= CORNER_GAP):
                    q.x0, q.x1 = min(q.x0, p.x0), max(q.x1, p.x1)
                    inside = True
                if inside and -1e-6 < q.y0 - p.y1 <= CORNER_GAP:
                    p.y1 = q.y0
                elif inside and -1e-6 < p.y0 - q.y1 <= CORNER_GAP:
                    p.y0 = q.y1
                elif inside and p.y0 < q.y0 < p.y1:
                    p.y1 = q.y0
                elif inside and p.y0 < q.y1 < p.y1:
                    p.y0 = q.y1
            elif p.axis == "X" and q.axis == "Y":
                inside = p.y0 >= q.y0 - TOLERANCE and p.y1 <= q.y1 + TOLERANCE
                beyond = p.y1 > q.y1 + TOLERANCE and q.y0 + TOLERANCE < p.y0 < q.y1 - TOLERANCE
                before = p.y0 < q.y0 - TOLERANCE and q.y0 + TOLERANCE < p.y1 < q.y1 - TOLERANCE
                if (beyond or before) and (-1e-6 < q.x0 - p.x1 <= CORNER_GAP or -1e-6 < p.x0 - q.x1 <= CORNER_GAP):
                    q.y0, q.y1 = min(q.y0, p.y0), max(q.y1, p.y1)
                    if -1e-6 < q.x0 - p.x1 <= CORNER_GAP:
                        p.x1 = q.x0
                    else:
                        p.x0 = q.x1
                    continue
                # Pieces along X keep the corner square unless they run into a Y piece end-on.
                if inside and p.x0 < q.x0 < p.x1 and q.x1 >= p.x1 - TOLERANCE:
                    p.x1 = q.x0
                elif inside and p.x0 < q.x1 < p.x1 and q.x0 <= p.x0 + TOLERANCE:
                    p.x0 = q.x1


def _split(piece: _Piece, max_length: float) -> list[_Piece]:
    """Cut a run longer than a slab, joints over cabinet sides or partitions and away from cut-outs."""
    if not (math.isfinite(max_length) and max_length > 0):
        raise ValueError(tr("The worktop slab length must be a positive number of millimetres."))
    start, end = piece.along()
    if end - start <= max_length + TOLERANCE:
        return [piece]
    keep_clear = [(low - MIN_CUTOUT_JOINT, high + MIN_CUTOUT_JOINT)
                  for low, high in (_along(c, piece.axis) for c in piece.cutouts)]

    def free(position: float) -> bool:
        return not any(low < position < high for low, high in keep_clear)

    seams = sorted({round(s, 3) for s in piece.seams if start + TOLERANCE < s < end - TOLERANCE and free(s)})
    result, low, loose = [], start, []
    while end - low > max_length + TOLERANCE:
        reach = low + max_length
        options = [s for s in seams if low + MIN_WORKTOP_PIECE <= s <= reach and end - s >= MIN_WORKTOP_PIECE
                   and _carried(piece, s, end)]
        if options:
            joint = max(options)
        else:
            # No side within reach: cut as long as the slab allows, before a cut-out if one is in the way.
            joint = reach
            for low_clear, high_clear in sorted(keep_clear):
                if low_clear < joint < high_clear:
                    joint = low_clear
            if joint <= low + TOLERANCE:   # a cut-out longer than a slab: no joint can move on
                raise ValueError(tr("The worktop over {cabinets} cannot be cut from {length} mm slabs with every joint "
                                    "at least {distance} mm from a cut-out; make the cut-out smaller.",
                                    cabinets=", ".join(map(str, piece.cabinets)), length=f"{max_length:g}",
                                    distance=f"{MIN_CUTOUT_JOINT:g}"))
            loose.append(round(joint, 3))
        result.append(piece.cut(low, joint))
        low = joint
    result.append(piece.cut(low, end))
    for part in result:
        part.loose = [j for j in loose if abs(j - part.along()[1]) <= TOLERANCE]   # reported once, by the first board
    return result


def _carried(piece: _Piece, low: float, high: float) -> bool:
    """K+: some cabinet stands under the stretch low–high of the piece (always so for a run of cabinets; not for
    the end of a board lengthened into a mitred corner)."""
    return not piece.spans or any(s[1] < high - TOLERANCE and s[2] > low + TOLERANCE for s in piece.spans)


def worktop_joints(pieces: Iterable[WorktopPiece]) -> list[WorktopJoint]:
    """Every place two worktop boards meet: splits of long runs and corners."""
    pieces = list(pieces)
    joints = []
    for i, a in enumerate(pieces):
        for b in pieces[i + 1:]:
            if abs(a.z - b.z) > TOLERANCE:
                continue
            if a.framed or b.framed:     # K+: boards at another angle or mitred: shared edges of their outlines
                joints.extend(_edge_joints(a, b))
                continue
            for touch_x in (abs(a.x1 - b.x0) <= TOLERANCE, abs(b.x1 - a.x0) <= TOLERANCE):
                low, high = max(a.y0, b.y0), min(a.y1, b.y1)
                if touch_x and high - low > TOLERANCE:
                    x = a.x1 if abs(a.x1 - b.x0) <= TOLERANCE else a.x0
                    joints.append(WorktopJoint(a.role, b.role, round(high - low, 3), round(x, 3),
                                               round((low + high) / 2, 3)))
            for touch_y in (abs(a.y1 - b.y0) <= TOLERANCE, abs(b.y1 - a.y0) <= TOLERANCE):
                low, high = max(a.x0, b.x0), min(a.x1, b.x1)
                if touch_y and high - low > TOLERANCE:
                    y = a.y1 if abs(a.y1 - b.y0) <= TOLERANCE else a.y0
                    joints.append(WorktopJoint(a.role, b.role, round(high - low, 3), round((low + high) / 2, 3),
                                               round(y, 3)))
    return joints


def worktop_issues(pieces: Iterable[WorktopPiece]) -> list[tuple[str, str, str]]:
    """(piece label, code, message) for what the workshop must look at."""
    issues = []
    for piece in pieces:
        start, end = piece.along()
        for cutout in piece.cutouts:
            low, high = piece.cutout_along(cutout)
            if low - start < MIN_CUTOUT_JOINT - TOLERANCE or end - high < MIN_CUTOUT_JOINT - TOLERANCE:
                issues.append((piece.label, "cutout_end", tr(
                    "{piece}: the {kind} cut-out is less than {distance} mm from the end of the worktop or a joint.",
                    piece=piece.label, kind=cutout_name(cutout.kind).lower(), distance=f"{MIN_CUTOUT_JOINT:g}")))
        for free in piece.free_ends:
            if free > FREE_SPAN:
                issues.append((piece.label, "corner_support", tr(
                    "{piece}: the worktop reaches {length} mm past its last cabinet into the corner: screw a support "
                    "batten to the wall under it (or put a cabinet there).", piece=piece.label,
                    length=f"{round(free):g}")))
        for position in piece.loose_joints:
            issues.append((piece.label, "loose_joint", tr(
                "{piece}: the joint at {position} mm is not over a cabinet side; add a support batten under it.",
                piece=piece.label, position=f"{position:g}")))
    return issues


# --- K+: the ends of a worktop: at a tall unit, over a decor end panel ------------------------------
TALL_ABOVE = 1400.0          # a floor unit higher than this stands beside the worktop (a tall unit)


@dataclass(frozen=True)
class WorktopEnd:
    """What one end of a worktop board meets: "tall" (a tall unit's side), "panel" (a visible end over a decor
    end panel) or "free" (it reaches past the cabinets, e.g. a seating overhang); ends at a wall, at a joint or
    with nothing the program knows of are left out."""
    end: str                  # "start" | "end" (along the board)
    kind: str
    unit: str = ""            # the tall unit's or the end cabinet's name (label)


def _end_edges(piece: WorktopPiece) -> list[tuple[str, tuple[float, float], tuple[float, float]]]:
    """("start"/"end", the two corners of that end) in project coordinates."""
    if piece.framed:
        length, width = piece.board
        return [("start", piece.to_plan(0.0, 0.0), piece.to_plan(0.0, width)),
                ("end", piece.to_plan(length, 0.0), piece.to_plan(length, width))]
    if piece.axis == "X":
        return [("start", (piece.x0, piece.y0), (piece.x0, piece.y1)), ("end", (piece.x1, piece.y0), (piece.x1, piece.y1))]
    return [("start", (piece.x0, piece.y0), (piece.x1, piece.y0)), ("end", (piece.x0, piece.y1), (piece.x1, piece.y1))]


def worktop_ends(piece: WorktopPiece, models: Iterable[dict[str, Any]],
                 pieces: Iterable[WorktopPiece] = ()) -> list[WorktopEnd]:
    """The ends of a board that stop at a tall unit, show over a decor end panel or reach past the cabinets
    (others are left out). ``pieces``: the other boards (an end meeting one is a joint, not an end)."""
    from .kitchen import footprint, rect_polygon, _plan_distance
    models = list(models)
    others = [p for p in pieces if p.role != piece.role]
    outline = piece.polygon()
    result = []
    for end, a, b in _end_edges(piece):
        length = math.dist(a, b)
        strip = [a, b, (b[0] + 1e-3, b[1] + 1e-3), (a[0] + 1e-3, a[1] + 1e-3)]
        if not _on_outline(outline, a, b) or any(_plan_distance(p.polygon(), strip) <= 0.5 and
                                                 _shared(p.polygon(), a, b) > 50.0 for p in others):
            continue                      # a mitred end or a joint with another board
        found = None
        for model in models:
            if (model.get("name") or "") in piece.units:
                continue
            spec = spec_of(model)
            z = float(model.get("placement", {}).get("z", 0.0))
            if z > TOLERANCE or z + spec.height < TALL_ABOVE or z + spec.height <= piece.z + piece.thickness:
                continue
            for polygon in footprint(model, spec):
                if _plan_distance(polygon, strip) <= 2.0 and _shared(polygon, a, b) > min(50.0, length / 2):
                    found = WorktopEnd(end, "tall", model.get("label") or model.get("name", ""))
                    break
            if found:
                break
        if found is None:
            for model in models:
                if (model.get("name") or "") not in piece.units:
                    continue
                spec = spec_of(model)
                for part in spec.parts():
                    if part.role not in ("end_panel_left", "end_panel_right"):
                        continue
                    x0, y0 = part.position[0], part.position[1]
                    polygon = rect_polygon(model, (x0, x0 + part.size[0], y0, y0 + part.size[1]))
                    if _plan_distance(polygon, strip) <= spec.worktop_end_overhang + 2.0:
                        found = WorktopEnd(end, "panel", model.get("label") or model.get("name", ""))
                        break
                if found:
                    break
        if found is None:
            under = [polygon for model in models if (model.get("name") or "") in piece.units
                     for polygon in footprint(model, spec_of(model))]
            if under and all(_plan_distance(polygon, strip) > 2.0 for polygon in under):
                found = WorktopEnd(end, "free")
        if found:
            result.append(found)
    return result


def _on_outline(outline: list[tuple[float, float]], a: tuple[float, float], b: tuple[float, float]) -> bool:
    """The segment a–b is an edge of the board's outline (not the rectangle's end where a mitre cut it)."""
    for index, p in enumerate(outline):
        q = outline[(index + 1) % len(outline)]
        if (math.dist(p, a) < 0.5 and math.dist(q, b) < 0.5) or (math.dist(p, b) < 0.5 and math.dist(q, a) < 0.5):
            return True
    return False


def _shared(polygon: list[tuple[float, float]], a: tuple[float, float], b: tuple[float, float]) -> float:
    """How long the stretch of the segment a–b is that the polygon covers, seen across the segment."""
    length = math.dist(a, b)
    if length < 1e-9:
        return 0.0
    d = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    values = [(p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1] for p in polygon]
    return max(0.0, min(length, max(values)) - max(0.0, min(values)))


# --- K+: worktops at any angle, mitred corners --------------------------------------------------
@dataclass
class _Strip:
    """A straight worktop run in its own frame: u along the run (``dot(p, d)``), v towards the back
    (``dot(p, n)``), with the half-planes that mitre its ends (plan ``(mx, my, c)``: keep ``mx·x + my·y <= c``)."""
    angle: float
    a0: float
    a1: float
    front: float
    back: float
    axis: str
    cabinets: list
    seams: list = field(default_factory=list)
    cutouts: list = field(default_factory=list)      # (kind, u0, u1, v0, v1, cabinet, shape)
    spans: list = field(default_factory=list)        # (cabinet, u0, u1, cabinet key)
    clips: list = field(default_factory=list)
    free: bool = False         # an island's or a peninsula's: it meets another run only where it touches it

    @property
    def d(self) -> tuple[float, float]:
        a = math.radians(self.angle)
        return math.cos(a), math.sin(a)

    @property
    def n(self) -> tuple[float, float]:
        a = math.radians(self.angle)
        return -math.sin(a), math.cos(a)

    def uv(self, x: float, y: float) -> tuple[float, float]:
        (dx, dy), (nx, ny) = self.d, self.n
        return x * dx + y * dy, x * nx + y * ny

    def xy(self, u: float, v: float) -> tuple[float, float]:
        (dx, dy), (nx, ny) = self.d, self.n
        return u * dx + v * nx, u * dy + v * ny


def _cabinet_strips(model: dict[str, Any], spec: Cabinet, name: str, unit: str) -> list[_Strip]:
    """The worktop of a cabinet standing at an angle that is not a right angle, as strips in its own frame."""
    placement = model.get("placement", {})
    rotation = float(placement.get("rotation", 0.0)) % 360
    px, py = float(placement.get("x", 0.0)), float(placement.get("y", 0.0))
    local_cut = spec.cutout_outline()
    strips = []
    for x0, x1, y0, y1, axis in worktop_outline(spec):
        strip = _Strip(round(_arm_angle(spec, rotation, axis), 9), 0.0, 0.0, 0.0, 0.0, axis, [name], free=_free(spec))
        corners = [_turn((x, y), rotation, (px, py)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        us, vs = zip(*(strip.uv(*c) for c in corners))
        strip.a0, strip.a1, strip.front, strip.back = min(us), max(us), min(vs), max(vs)
        seams = [(x, y) for x, y, seam_axis in _seams(spec) if seam_axis == axis]
        strip.seams = [strip.uv(*_turn(point, rotation, (px, py)))[0] for point in seams]
        strip.spans = [(name, strip.a0, strip.a1, unit)]
        if local_cut is not None and axis == "X":
            cx0, cx1, cy0, cy1 = local_cut
            points = [strip.uv(*_turn((x, y), rotation, (px, py))) for x, y in ((cx0, cy0), (cx1, cy1))]
            us, vs = zip(*points)
            strip.cutouts = [(spec.cutout, min(us), max(us), min(vs), max(vs), name, spec.cutout_shape)]
        strips.append(strip)
    return strips


def _arm_angle(spec: Cabinet, rotation: float, arm: str) -> float:
    """Direction of a worktop arm with the wall (its back) on the left: the cabinet's own X for a straight
    worktop, along the other wall for an L corner's second arm (towards the room)."""
    if arm == "X":
        return float(rotation) % 360
    return (float(rotation) + (-90.0 if spec.corner_side == "right" else 90.0)) % 360


def _turn(point: tuple[float, float], rotation: float, origin: tuple[float, float]) -> tuple[float, float]:
    a = math.radians(rotation)
    x, y = point
    return origin[0] + x * math.cos(a) - y * math.sin(a), origin[1] + x * math.sin(a) + y * math.cos(a)


def _same_angle(a: float, b: float) -> bool:
    return abs((a - b + 180) % 360 - 180) < 1e-6


def _merge_strips(strips: list[_Strip]) -> list[_Strip]:
    """Touching strips of one run (same direction, same back and front lines) become one."""
    merged = True
    while merged:
        merged = False
        for i, a in enumerate(strips):
            for b in strips[i + 1:]:
                if not _same_angle(a.angle, b.angle) or abs(a.front - b.front) > TOLERANCE or \
                        abs(a.back - b.back) > TOLERANCE:
                    continue
                if b.a0 <= a.a1 + TOLERANCE and a.a0 <= b.a1 + TOLERANCE:
                    a.a0, a.a1 = min(a.a0, b.a0), max(a.a1, b.a1)
                    a.cabinets += b.cabinets
                    a.seams += b.seams
                    a.cutouts += b.cutouts
                    a.spans += b.spans
                    a.free = a.free or b.free
                    strips.remove(b)
                    merged = True
                    break
            if merged:
                break
    return strips


def _piece_strip(piece: _Piece) -> _Strip:
    """A right-angled board as a strip in its run's frame (to be mitred against a board at another angle)."""
    strip = _Strip(float(piece.angle or 0.0), 0.0, 0.0, 0.0, 0.0, piece.axis, list(piece.cabinets),
                   free=piece.free)
    corners = [(piece.x0, piece.y0), (piece.x1, piece.y0), (piece.x1, piece.y1), (piece.x0, piece.y1)]
    us, vs = zip(*(strip.uv(*c) for c in corners))
    strip.a0, strip.a1, strip.front, strip.back = min(us), max(us), min(vs), max(vs)
    d = strip.d

    def along(value: float) -> float:     # a plan position along the piece's axis -> u
        return value * (d[0] if piece.axis == "X" else d[1])
    strip.seams = [along(s) for s in piece.seams]
    strip.spans = [(name, *sorted((along(low), along(high))), unit) for name, low, high, unit in piece.spans]
    for c in piece.cutouts:
        points = [strip.uv(c.x0, c.y0), strip.uv(c.x1, c.y1)]
        us, vs = zip(*points)
        strip.cutouts.append((c.kind, min(us), max(us), min(vs), max(vs), c.cabinet, c.shape))
    return strip


def _line_meet(p: tuple[float, float], d: tuple[float, float], q: tuple[float, float],
               e: tuple[float, float]) -> tuple[float, float] | None:
    cross = d[0] * e[1] - d[1] * e[0]
    if abs(cross) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / cross
    return p[0] + t * d[0], p[1] + t * d[1]


def _corner_end(strip: _Strip, w: tuple[float, float], f: tuple[float, float]) -> tuple[str, float] | None:
    """Which end of a strip a mitre line W–F cuts ("low"/"high") and how far the strip must reach to meet it."""
    uw, uf = strip.uv(*w)[0], strip.uv(*f)[0]
    low, high = min(uw, uf), max(uw, uf)
    middle = (strip.a0 + strip.a1) / 2
    if low >= middle - TOLERANCE and strip.a1 <= high + TOLERANCE:
        reach, kept = high - strip.a1, low - strip.a0
        end = "high"
    elif high <= middle + TOLERANCE and strip.a0 >= low - TOLERANCE:
        reach, kept = strip.a0 - low, strip.a1 - high
        end = "low"
    else:
        return None          # the mitre line crosses the strip (no corner at its end: an island, a T)
    if reach > MITRE_REACH or kept < MIN_WORKTOP_PIECE:
        return None
    return end, (high if end == "high" else low)


def _mitre(items: list[_Piece], angled: list[_Strip]) -> list[_Strip]:
    """Mitre the corners where boards that are not both at right angles meet; returns every framed strip.

    A right-angled board that meets a board at another angle is taken out of ``items`` and mitred too."""
    if not angled:
        return []
    candidates: list[tuple[_Strip, _Piece | None]] = [(s, None) for s in angled]
    candidates += [(_piece_strip(p), p) for p in items]
    used: set[int] = set()
    for i, (a, piece_a) in enumerate(candidates):
        for j, (b, piece_b) in enumerate(candidates):
            if j <= i or (piece_a is not None and piece_b is not None):
                continue
            if abs(math.sin(math.radians(a.angle - b.angle))) < 0.02:
                continue                       # parallel runs (a galley) never meet
            w = _line_meet(a.xy(0.0, a.back), a.d, b.xy(0.0, b.back), b.d)
            f = _line_meet(a.xy(0.0, a.front), a.d, b.xy(0.0, b.front), b.d)
            if w is None or f is None or math.dist(w, f) < 1.0:
                continue
            ends = _corner_end(a, w, f), _corner_end(b, w, f)
            gap = _strip_gap(a, b)
            if None in ends or gap > MITRE_GAP or ((a.free or b.free) and gap > CORNER_GAP):
                continue        # not a corner between them; an island or peninsula only where it joins a run
            middle_a = a.xy((a.a0 + a.a1) / 2, (a.front + a.back) / 2)
            middle_b = b.xy((b.a0 + b.a1) / 2, (b.front + b.back) / 2)
            m = (-(f[1] - w[1]), f[0] - w[0])
            c = m[0] * w[0] + m[1] * w[1]
            side_a = m[0] * middle_a[0] + m[1] * middle_a[1] - c
            side_b = m[0] * middle_b[0] + m[1] * middle_b[1] - c
            if side_a * side_b >= 0:
                continue                       # both on one side of the mitre: not a corner between them
            for strip, (end, reach), side in ((a, ends[0], side_a), (b, ends[1], side_b)):
                if end == "high":
                    strip.a1 = max(strip.a1, reach)
                else:
                    strip.a0 = min(strip.a0, reach)
                sign = 1.0 if side < 0 else -1.0
                strip.clips.append((sign * m[0], sign * m[1], sign * c))
            used.update((i, j))
    framed = [s for s, _ in candidates[:len(angled)]]
    for index in sorted(used):
        strip, piece = candidates[index]
        if piece is not None:
            items.remove(piece)
            framed.append(strip)
    return framed


def _free(spec: Cabinet) -> bool:
    """A cabinet of a free-standing run (an island or a peninsula): its back shows."""
    return bool(spec.end_panel_back or spec.worktop_back_overhang)


def _strip_gap(a: _Strip, b: _Strip) -> float:
    """Plan distance between two strips' rectangles (as they are before any mitre lengthens them)."""
    from .kitchen import _plan_distance
    return _plan_distance(_strip_rect(a), _strip_rect(b))


def _strip_rect(strip: _Strip) -> list[tuple[float, float]]:
    return [strip.xy(u, v) for u, v in ((strip.a0, strip.front), (strip.a1, strip.front), (strip.a1, strip.back),
                                        (strip.a0, strip.back))]


def _clip(polygon: list[tuple[float, float]], clip: tuple[float, float, float]) -> list[tuple[float, float]]:
    """Sutherland–Hodgman: the part of a convex polygon with mx·x + my·y <= c."""
    mx, my, c = clip
    result = []
    for index, current in enumerate(polygon):
        following = polygon[(index + 1) % len(polygon)]
        inside_c = mx * current[0] + my * current[1] <= c + 1e-9
        inside_f = mx * following[0] + my * following[1] <= c + 1e-9
        if inside_c:
            result.append(current)
        if inside_c != inside_f:
            dc = mx * current[0] + my * current[1] - c
            df = mx * following[0] + my * following[1] - c
            t = dc / (dc - df)
            result.append((current[0] + t * (following[0] - current[0]), current[1] + t * (following[1] - current[1])))
    return result


def _strip_pieces(strip: _Strip, z: float, thickness: float, material: str, max_length: float) -> list[WorktopPiece]:
    """The boards of a framed strip: split like a straight run, each a rectangle in the strip's frame, mitred."""
    temporary = _Piece(strip.a0, strip.a1, strip.front, strip.back, "X", list(strip.cabinets), list(strip.seams),
                       [Cutout(kind, u0, u1, v0, v1, cabinet, shape=shape)
                        for kind, u0, u1, v0, v1, cabinet, shape in strip.cutouts],
                       [(name, low, high, unit) for name, low, high, unit in strip.spans])
    pieces = []
    for part in _split(temporary, max_length):
        corners = [strip.xy(u, v) for u, v in ((part.x0, part.y0), (part.x1, part.y0), (part.x1, part.y1),
                                               (part.x0, part.y1))]
        polygon = corners
        for clip in strip.clips:
            polygon = _clip(polygon, clip)
        polygon = _tidy(polygon)
        origin = corners[0]
        length, width = round(part.x1 - part.x0, 3), round(part.y1 - part.y0, 3)

        def local(point: tuple[float, float]) -> tuple[float, float]:
            u, v = strip.uv(*point)
            return round(u - part.x0, 3) + 0.0, round(v - part.y0, 3) + 0.0
        shape = tuple(local(p) for p in polygon)
        full = ((0.0, 0.0), (length, 0.0), (length, width), (0.0, width))
        outline = () if len(shape) == 4 and all(math.dist(p, q) < 0.01 for p, q in zip(shape, full)) else shape
        cutouts = []
        for c in part.cutouts:
            plan = [strip.xy(u, v) for u, v in ((c.x0, c.y0), (c.x1, c.y0), (c.x1, c.y1), (c.x0, c.y1))]
            xs, ys = zip(*plan)
            cutouts.append(Cutout(c.kind, round(min(xs), 3), round(max(xs), 3), round(min(ys), 3), round(max(ys), 3),
                                  c.cabinet, (round(c.x0 - part.x0, 3), round(c.x1 - part.x0, 3),
                                              round(c.y0 - part.y0, 3), round(c.y1 - part.y0, 3)), shape=c.shape))
        xs, ys = zip(*polygon)
        loose = tuple(round(j - part.x0, 3) for j in part.loose)
        free = ()
        if strip.clips and part.spans:
            lead = min(s[1] for s in part.spans) - part.x0
            tail = part.x1 - max(s[2] for s in part.spans)
            free = (round(max(lead, 0.0), 1), round(max(tail, 0.0), 1)) if max(lead, tail) > 0.5 else ()
        pieces.append(WorktopPiece("", round(min(xs), 3), round(max(xs), 3), round(min(ys), 3), round(max(ys), 3), z,
                                   thickness, material, strip.axis, tuple(dict.fromkeys(part.cabinets)),
                                   tuple(cutouts), loose, tuple(dict.fromkeys(s[3] for s in part.spans)),
                                   round(strip.angle % 360, 9) + 0.0,
                                   (round(origin[0], 6) + 0.0, round(origin[1], 6) + 0.0), (length, width), outline,
                                   free))
    return pieces


def _tidy(polygon: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Drop repeated points and points on a straight edge."""
    points = []
    for point in polygon:
        if not points or math.dist(points[-1], point) > 0.01:
            points.append(point)
    if len(points) > 1 and math.dist(points[0], points[-1]) <= 0.01:
        points.pop()
    result = []
    for index, point in enumerate(points):
        before, after = points[index - 1], points[(index + 1) % len(points)]
        cross = (point[0] - before[0]) * (after[1] - point[1]) - (point[1] - before[1]) * (after[0] - point[0])
        if abs(cross) > 1e-3 * max(1.0, math.dist(before, point) * math.dist(point, after)) ** 0.5:
            result.append(point)
    return result


def _edge_joints(a: WorktopPiece, b: WorktopPiece) -> list[WorktopJoint]:
    """Joints between two boards (one at least framed): edges of their outlines on one line, overlapping."""
    joints = []
    pa, pb = a.polygon(), b.polygon()
    for i, s0 in enumerate(pa):
        s1 = pa[(i + 1) % len(pa)]
        length = math.dist(s0, s1)
        if length < 1.0:
            continue
        d = ((s1[0] - s0[0]) / length, (s1[1] - s0[1]) / length)
        for k, t0 in enumerate(pb):
            t1 = pb[(k + 1) % len(pb)]
            off = [abs((t[0] - s0[0]) * d[1] - (t[1] - s0[1]) * d[0]) for t in (t0, t1)]
            if max(off) > TOLERANCE:
                continue
            u = sorted((t[0] - s0[0]) * d[0] + (t[1] - s0[1]) * d[1] for t in (t0, t1))
            low, high = max(0.0, u[0]), min(length, u[1])
            if high - low <= TOLERANCE:
                continue
            middle = (s0[0] + d[0] * (low + high) / 2, s0[1] + d[1] * (low + high) / 2)
            angle = round(math.degrees(math.atan2(d[1], d[0])) % 180, 6) + 0.0
            joints.append(WorktopJoint(a.role, b.role, round(high - low, 3), round(middle[0], 3), round(middle[1], 3),
                                       angle))
    return joints
