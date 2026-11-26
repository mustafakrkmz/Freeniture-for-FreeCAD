"""Flat-pack packing: the boards of the cabinets into as few, as small packages as possible (November 2026).
Pure Python.

The boards lie flat, their thickness up, in **layers**; a layer is filled like a sheet in the saw plan (MaxRects,
the best short side fit). The pieces go largest face first (LAFF), the fragile ones (fronts, glass) last, and each
takes the place that adds the least to the outer volume of all the packages:

* a) a free place in a layer of an open package: nothing added, always first (the first package, the lowest layer);
* b) a new layer on top of an open package: its thickness (a little more when the package's footprint grows);
* c) a new package of its own, with the padding round it.

A place over a size, girth or weight limit is never taken. A fragile piece only goes into a layer of fragile pieces
and nothing that is not fragile is laid over one, so the fronts always end on top. A piece no package can hold is
reported with its reason. The same pieces and options always give the same plan::

    plan = pack(pieces_from_cabinet(cabinet, "Base 1") + pieces_from_cabinet(other, "Base 2"), PackingOptions())
    for package in plan.packages: package.outer, package.weight, package.placed   (x, y, z of each, turned or not)
    plan.unpacked                                                                 (piece, reason)
"""
from dataclasses import dataclass, field, replace
import math
import re
from typing import Any

from mobilya.i18n import tr

EPS = 1e-6
# kg/m³ by a word of the material's name (its first match, in this order); anything else DEFAULT_DENSITY.
DENSITIES = (("glass", 2500.0), ("cam", 2500.0), ("hdf", 850.0), ("mdf", 750.0), ("sunta", 650.0),
             ("chipboard", 650.0), ("yonga", 650.0), ("osb", 620.0), ("kontrplak", 600.0), ("plywood", 600.0))
DEFAULT_DENSITY = 700.0
GLASS = ("glass", "cam")
FRAGILE_GROUPS = ("front",)


@dataclass(frozen=True)
class Piece:
    """One flat board to pack; sizes in mm, ``length`` along its grain (or its longer side), the weight in kg."""
    id: str
    label: str
    length: float
    width: float
    thickness: float
    material: str = ""
    cabinet: str = ""
    weight: float = 0.0
    fragile: bool = False           # a front or glass: on top, under nothing that is not fragile

    @property
    def volume(self) -> float:
        """mm³."""
        return self.length * self.width * self.thickness


@dataclass(frozen=True)
class PackingOptions:
    """The limits of one package (its outer size, the padding counted) and how the pieces may be grouped."""
    max_length: float = 2500.0      # mm; the three sizes are a box the package may be turned in any way to fit
    max_width: float = 1250.0
    max_height: float = 300.0
    max_weight: float = 30.0        # kg: a courier parcel, one person carries 25
    padding: float = 10.0           # mm round each package: cardboard, corner protectors
    keep_cabinets_apart: bool = True    # every cabinet in packages of its own
    fronts_apart: bool = False      # the fragile pieces in packages of their own
    allow_turning: bool = True      # a board may be turned 90° in its plane (length across the package)
    max_girth: float = 0.0          # mm: length + 2 × (width + height) of the outer size (courier); 0 = no limit
    single_box: bool = False        # the lowest volume: every piece in one box, no limit but the padding
    box_count: int = 0              # every piece in so many boxes, the least volume in all (0: not used)
    box_weight: float = 0.0         # kg (November 2026): as few boxes as this weight allows, each within it, the
    #                                 least volume in all; no size limit but the padding (0: not used)
    together: tuple[tuple[str, ...], ...] = ()      # pieces (their ids) packed together, in a box of their own


@dataclass(frozen=True)
class Placed:
    """A piece in its package: the corner nearest the package's inner origin (the padding not counted)."""
    piece: Piece
    x: float
    y: float
    z: float
    turned: bool = False            # its length lies along the package's Y

    @property
    def size(self) -> tuple[float, float, float]:
        """Its extent along the package's X, Y, Z."""
        p = self.piece
        return (p.width, p.length, p.thickness) if self.turned else (p.length, p.width, p.thickness)


@dataclass(frozen=True)
class Package:
    number: int                     # from 1 across the plan
    inner: tuple[float, float, float]   # mm: the pieces' room (X, Y the footprint, Z the stack)
    padding: float
    placed: tuple[Placed, ...]      # bottom to top

    @property
    def outer(self) -> tuple[float, float, float]:
        """mm, the padding on every side."""
        return tuple(size + 2 * self.padding for size in self.inner)

    @property
    def volume(self) -> float:
        """m³ of the outer size."""
        return math.prod(self.outer) / 1e9

    @property
    def weight(self) -> float:
        """kg of the pieces (the cardboard not counted)."""
        return sum(placed.piece.weight for placed in self.placed)

    @property
    def fill(self) -> float:
        """How full the inner room is, 0 … 1."""
        room = math.prod(self.inner)
        return sum(placed.piece.volume for placed in self.placed) / room if room > 0 else 0.0

    @property
    def cabinets(self) -> tuple[str, ...]:
        """The cabinets of its pieces, in the order they come."""
        return tuple(dict.fromkeys(placed.piece.cabinet for placed in self.placed))


@dataclass(frozen=True)
class Unpacked:
    piece: Piece
    reason: str                     # translated


@dataclass(frozen=True)
class PackingPlan:
    packages: tuple[Package, ...]
    unpacked: tuple[Unpacked, ...] = ()
    options: PackingOptions = field(default_factory=PackingOptions)
    notes: tuple[str, ...] = ()     # translated: what the plan could not do as asked

    @property
    def volume(self) -> float:
        """m³, all the packages."""
        return sum(package.volume for package in self.packages)

    @property
    def weight(self) -> float:
        """kg, all the packed pieces."""
        return sum(package.weight for package in self.packages)

    def summary(self) -> list[str]:
        """One line for the plan, one for each package, one for each piece not packed (in the active language)."""
        lines = [tr("{count} packages, {volume} m³, {weight} kg", count=len(self.packages),
                    volume=f"{self.volume:.3f}", weight=f"{self.weight:.1f}")]
        for package in self.packages:
            length, width, height = (round(size) for size in package.outer)
            lines.append(tr("Package {number}: {length} × {width} × {height} mm, {weight} kg, {count} pieces, "
                            "{fill} % full", number=package.number, length=length, width=width, height=height,
                            weight=f"{package.weight:.1f}", count=len(package.placed), fill=round(package.fill * 100)))
        lines += [tr("Not packed: {label}: {reason}", label=item.piece.label, reason=item.reason)
                  for item in self.unpacked]
        return lines + list(self.notes)


def density(material: str) -> float:
    """kg/m³ of a board material by its name ("Suntalam Meşe" 650, "MDF Lam" 750); DEFAULT_DENSITY if unknown."""
    words = re.findall(r"\w+", material.lower())
    for key, value in DENSITIES:
        if any(word.startswith(key) for word in words):
            return value
    return DEFAULT_DENSITY


def board_weight(length: float, width: float, thickness: float, material: str = "") -> float:
    """kg of a board (sizes in mm)."""
    return length * width * thickness / 1e9 * density(material)


def pieces_from_cabinet(cabinet: Any, name: str = "", key: str = "") -> list[Piece]:
    """The boards of a ``Cabinet`` as pieces (bought parts left out); the fronts and glass are fragile.

    ``name`` is the cabinet's name in the plan; the pieces' ids are ``key:role`` (``key`` the model's own name when two
    cabinets may share a name; ``name`` without it; just the role without either)."""
    key = key or name
    pieces = []
    for part in cabinet.parts():
        if part.bought:
            continue
        size = tuple(float(value) for value in part.size)
        axis = "XYZ".index(part.thickness_axis) if part.thickness_axis in ("X", "Y", "Z") else \
            min(range(3), key=lambda i: size[i])
        plane = [i for i in range(3) if i != axis]
        if part.grain_axis in ("X", "Y", "Z") and "XYZ".index(part.grain_axis) in plane:
            along = "XYZ".index(part.grain_axis)
            length, width = size[along], size[plane[0] if plane[1] == along else plane[1]]
        else:
            length, width = max(size[i] for i in plane), min(size[i] for i in plane)
        thickness = size[axis]
        if min(length, width, thickness) <= 0:
            continue
        material = part.material or ""
        words = re.findall(r"\w+", material.lower())
        glass = any(word.startswith(key) for word in words for key in GLASS)
        pieces.append(Piece(f"{key}:{part.role}" if key else part.role, part.display_name or part.role,
                            length, width, thickness, material, name,
                            board_weight(length, width, thickness, material),
                            part.group in FRAGILE_GROUPS or glass))
    return pieces


# --- the packing ---------------------------------------------------------------------------------------------------

def _limits(options: PackingOptions) -> list[float]:
    return sorted((options.max_length, options.max_width, options.max_height), reverse=True)


def _fits(inner: tuple[float, float, float], weight: float, options: PackingOptions) -> bool:
    """A package of this inner size and weight within the limits (turned any way)."""
    outer = sorted((size + 2 * options.padding for size in inner), reverse=True)
    if any(size > limit + EPS for size, limit in zip(outer, _limits(options))):
        return False
    if options.max_girth > 0 and outer[0] + 2 * (outer[1] + outer[2]) > options.max_girth + EPS:
        return False
    return weight <= options.max_weight + EPS


def _reason(piece: Piece, options: PackingOptions) -> str:
    """Why a piece fits no package; "" when one of its own would hold it."""
    if piece.weight > options.max_weight + EPS:
        return tr("Heavier than a package may be ({weight} kg).", weight=f"{options.max_weight:g}")
    inner = (piece.length, piece.width, piece.thickness)
    if not _fits(inner, 0.0, options):
        outer = sorted((size + 2 * options.padding for size in inner), reverse=True)
        if any(size > limit + EPS for size, limit in zip(outer, _limits(options))):
            length, width, height = (f"{limit:g}" for limit in _limits(options))
            return tr("Larger than the largest package ({length} × {width} × {height} mm with the padding).",
                      length=length, width=width, height=height)
        return tr("Over the length and girth limit ({girth} mm).", girth=f"{options.max_girth:g}")
    return ""


def _volume(inner: tuple[float, float, float], padding: float) -> float:
    return math.prod(size + 2 * padding for size in inner)


class _Layer:
    """One layer of a package: a MaxRects sheet of the package's footprint, as thick as its first piece."""

    def __init__(self, z: float, height: float, length: float, width: float, fragile: bool):
        self.z, self.height, self.fragile = z, height, fragile
        self.rects: list[tuple[float, float, float, float]] = []     # x, y, dx, dy of what lies in it
        self.free: list[tuple[float, float, float, float]] = [(0.0, 0.0, length, width)]

    def find(self, dx: float, dy: float) -> tuple[tuple[float, float, float, float], float, float] | None:
        """(score, x, y) of the best free place for dx × dy (the best short side fit), None if none."""
        best = None
        for fx, fy, fw, fh in self.free:
            if dx <= fw + EPS and dy <= fh + EPS:
                short, long = sorted((fw - dx, fh - dy))
                candidate = ((round(short, 6), round(long, 6), fy, fx), fx, fy)
                if best is None or candidate[0] < best[0]:
                    best = candidate
        return best

    def place(self, x: float, y: float, dx: float, dy: float) -> None:
        self.rects.append((x, y, dx, dy))
        self._cut(x, y, dx, dy)

    def resize(self, length: float, width: float) -> None:
        """The footprint grew: the free places worked out again round what lies in the layer."""
        self.free = [(0.0, 0.0, length, width)]
        for rect in self.rects:
            self._cut(*rect)

    def _cut(self, x: float, y: float, dx: float, dy: float) -> None:
        pieces = []
        for fx, fy, fw, fh in self.free:
            if x >= fx + fw - EPS or x + dx <= fx + EPS or y >= fy + fh - EPS or y + dy <= fy + EPS:
                pieces.append((fx, fy, fw, fh))
                continue
            if x > fx + EPS:
                pieces.append((fx, fy, x - fx, fh))
            if x + dx < fx + fw - EPS:
                pieces.append((x + dx, fy, fx + fw - x - dx, fh))
            if y > fy + EPS:
                pieces.append((fx, fy, fw, y - fy))
            if y + dy < fy + fh - EPS:
                pieces.append((fx, y + dy, fw, fy + fh - y - dy))
        self.free = [rect for i, rect in enumerate(pieces) if not any(
            j != i and _inside(rect, other) and (j < i or not _inside(other, rect)) for j, other in enumerate(pieces))]


def _inside(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    """Free place ``a`` lies within ``b``."""
    return a[0] >= b[0] - EPS and a[1] >= b[1] - EPS and a[0] + a[2] <= b[0] + b[2] + EPS \
        and a[1] + a[3] <= b[1] + b[3] + EPS


class _Open:
    """A package being filled."""

    def __init__(self, length: float, width: float):
        self.length, self.width = length, width
        self.layers: list[_Layer] = []
        self.placed: list[Placed] = []
        self.weight = 0.0

    @property
    def height(self) -> float:
        return sum(layer.height for layer in self.layers)

    @property
    def inner(self) -> tuple[float, float, float]:
        return self.length, self.width, self.height

    def put(self, layer: _Layer, piece: Piece, x: float, y: float, turned: bool) -> None:
        dx, dy = (piece.width, piece.length) if turned else (piece.length, piece.width)
        layer.place(x, y, dx, dy)
        self.placed.append(Placed(piece, x, y, layer.z, turned))
        self.weight += piece.weight

    def add_layer(self, piece: Piece, turned: bool) -> None:
        dx, dy = (piece.width, piece.length) if turned else (piece.length, piece.width)
        length, width = max(self.length, dx), max(self.width, dy)
        if (length, width) != (self.length, self.width):
            self.length, self.width = length, width
            for layer in self.layers:
                layer.resize(length, width)
        layer = _Layer(self.height, piece.thickness, length, width, piece.fragile)
        self.layers.append(layer)
        self.put(layer, piece, 0.0, 0.0, turned)


def _turns(piece: Piece, options: PackingOptions) -> list[bool]:
    """The ways a piece may lie: as it is, turned; the longer side along X first."""
    if not options.allow_turning or abs(piece.length - piece.width) < EPS:
        return [False]
    return [False, True] if piece.length >= piece.width else [True, False]


def _pack_group(pieces: list[Piece], options: PackingOptions, fewest: bool,
                footprint: tuple[float, float] | None = None) -> list[_Open]:
    """One greedy run over the pieces in their order. ``fewest``: a new package only when no open one holds the
    piece; otherwise when it adds less volume than a layer on an open one. ``footprint``: the first package starts
    that large (pieces side by side and end to end in its layers)."""
    packages: list[_Open] = [_Open(*footprint)] if footprint else []
    for piece in pieces:
        turns = _turns(piece, options)
        if _into_a_layer(piece, turns, packages, options):
            continue
        best: tuple[float, int, int] | None = None       # (added volume, package, turn)
        for index, package in enumerate(packages):
            if not piece.fragile and any(layer.fragile for layer in package.layers):
                continue
            before = _volume(package.inner, options.padding)
            for k, turned in enumerate(turns):
                dx, dy = (piece.width, piece.length) if turned else (piece.length, piece.width)
                inner = (max(package.length, dx), max(package.width, dy), package.height + piece.thickness)
                if _fits(inner, package.weight + piece.weight, options):
                    candidate = (round(_volume(inner, options.padding) - before, 3), index, k)
                    best = candidate if best is None or candidate < best else best
        own = round(_volume((piece.length, piece.width, piece.thickness), options.padding), 3)
        if best is not None and (fewest or best[0] <= own):
            packages[best[1]].add_layer(piece, turns[best[2]])
        else:
            package = _Open(0.0, 0.0)
            package.add_layer(piece, turns[0])
            packages.append(package)
    return packages


def _into_a_layer(piece: Piece, turns: list[bool], packages: list[_Open], options: PackingOptions) -> bool:
    """Put a piece into the first free place of a layer that holds it (nothing added); False if there is none."""
    for package in packages:
        if package.weight + piece.weight > options.max_weight + EPS:
            continue
        for layer in package.layers:
            if layer.fragile != piece.fragile or piece.thickness > layer.height + EPS:
                continue
            best = None
            for turned in turns:
                dx, dy = (piece.width, piece.length) if turned else (piece.length, piece.width)
                found = layer.find(dx, dy)
                if found is not None and (best is None or found[0] < best[0][0]):
                    best = (found, turned)
            if best is not None:
                (_, x, y), turned = best
                package.put(layer, piece, x, y, turned)
                return True
    return False


# The orders a group is packed in, fragile pieces always last: the largest face first (LAFF), the longest first, the
# thickest first (layers of one thickness).
ORDERS = ((lambda p: (p.fragile, -p.length * p.width, -max(p.length, p.width), -p.thickness)),
          (lambda p: (p.fragile, -max(p.length, p.width), -p.length * p.width, -p.thickness)),
          (lambda p: (p.fragile, -p.thickness, -p.length * p.width, -max(p.length, p.width))))


def _groups(pieces: list[Piece], options: PackingOptions) -> list[list[Piece]]:
    """The pieces in the groups packed apart (by cabinet, fronts apart), in the order they come."""
    groups: dict[tuple[str, bool], list[Piece]] = {}
    for piece in pieces:
        key = (piece.cabinet if options.keep_cabinets_apart else "", piece.fragile and options.fronts_apart)
        groups.setdefault(key, []).append(piece)
    cabinets = list(dict.fromkeys(key[0] for key in groups))
    return [groups[key] for key in sorted(groups, key=lambda key: (cabinets.index(key[0]), key[1]))]


def _runs(pieces: list[Piece], options: PackingOptions) -> list[list[_Open]]:
    """The pieces packed in every order, both ways of opening packages."""
    return [_pack_group(sorted(pieces, key=order), options, fewest) for order in ORDERS for fewest in (False, True)]


def _score(packages: list[_Open], options: PackingOptions) -> tuple[int, float]:
    """The fewest packages, then the least outer volume."""
    return len(packages), round(sum(_volume(package.inner, options.padding) for package in packages))


def _best_packing(pieces: list[Piece], options: PackingOptions) -> list[_Open]:
    """The best run of a group (the first such on a tie); then every package packed again on its own, kept if one of
    the runs gives it a smaller box."""
    best = min(_runs(pieces, options), key=lambda run: _score(run, options))
    tight = []
    for package in best:
        alone = [run for run in _runs([placed.piece for placed in package.placed], options) if len(run) == 1]
        smaller = min(alone, key=lambda run: _score(run, options), default=[package])
        tight.append(smaller[0] if _score(smaller, options) < _score([package], options) else package)
    return tight


# --- the lowest volume: one box --------------------------------------------------------------------------------------

UNBOUNDED = dict(max_length=math.inf, max_width=math.inf, max_height=math.inf, max_weight=math.inf, max_girth=0.0,
                 keep_cabinets_apart=False, fronts_apart=False)
MAX_FOOTPRINTS = 16


def _footprints(pieces: list[Piece], options: PackingOptions) -> list[tuple[float, float]]:
    """The footprints a single box is tried with: the largest board's, and wider or longer ones that let two
    boards lie side by side or end to end (the smallest areas first, at most MAX_FOOTPRINTS)."""
    if options.allow_turning:
        along = [max(p.length, p.width) for p in pieces]
        across = [min(p.length, p.width) for p in pieces]
    else:
        along, across = [p.length for p in pieces], [p.width for p in pieces]
    x0, y0 = max(along), max(across)
    sizes = sorted({round(v, 1) for v in along + across}, reverse=True)[:6]
    xs = {x0} | {round(a + b, 1) for a in sizes for b in sizes if x0 < a + b <= 2 * x0}
    ys = {y0} | {round(a + b, 1) for a in sizes for b in sizes if y0 < a + b <= x0 + y0}
    ys |= {round(y0 + v, 1) for v in sizes if y0 + v <= x0 + y0}
    found = sorted({(x, y) for x in xs for y in ys if y <= x or not options.allow_turning},
                   key=lambda f: (f[0] * f[1], f))
    return found[:MAX_FOOTPRINTS]


def _single_box(pieces: list[Piece], options: PackingOptions) -> list[_Open]:
    """Every piece in one box of the least outer volume: each footprint, each order, the smallest box."""
    free = replace(options, **UNBOUNDED)
    best, volume = None, math.inf
    for footprint in _footprints(pieces, free):
        for order in ORDERS:
            run = _pack_group(sorted(pieces, key=order), free, True, footprint)
            size = sum(_volume(package.inner, options.padding) for package in run)
            if len(run) == 1 and size < volume - EPS:
                best, volume = run, size
    return best or _pack_group(sorted(pieces, key=ORDERS[0]), free, True)


def _partitions(pieces: list[Piece], count: int) -> list[list[list[Piece]]]:
    """Ways to share the pieces out to ``count`` boxes: boards of a like footprint together (the stacks as high or
    the volumes as large), and the largest first into the emptiest box (by volume, by weight)."""
    def chunks(order: list[Piece], measure) -> list[list[Piece]]:
        total = sum(measure(p) for p in order) or 1.0
        boxes, run = [[] for _ in range(count)], 0.0
        for index, piece in enumerate(order):
            left = len(order) - index                      # every box gets at least one piece
            box = min(int(run / total * count), count - 1)
            empty = sum(1 for b in boxes[box + 1:] if not b)
            if empty >= left and boxes[box]:
                box = next(i for i in range(box + 1, count) if not boxes[i])
            boxes[box].append(piece)
            run += measure(piece)
        return boxes

    def greedy(order: list[Piece], measure) -> list[list[Piece]]:
        boxes: list[list[Piece]] = [[] for _ in range(count)]
        loads = [0.0] * count
        for piece in order:
            box = min(range(count), key=lambda i: (len(boxes[i]) > 0, loads[i]))
            boxes[box].append(piece)
            loads[box] += measure(piece)
        return boxes

    footprint = sorted(pieces, key=lambda p: (-max(p.length, p.width), -min(p.length, p.width), p.id))
    area = sorted(pieces, key=lambda p: (-p.length * p.width, p.id))
    found = [chunks(footprint, lambda p: p.thickness), chunks(footprint, lambda p: p.volume),
             greedy(area, lambda p: p.volume), greedy(area, lambda p: p.weight)]
    return [[box for box in boxes if box] for boxes in found]


def _into_boxes(pieces: list[Piece], count: int, options: PackingOptions) -> list[_Open]:
    """Every piece in ``count`` boxes (fewer when there are fewer pieces), the least outer volume of all of them."""
    count = max(1, min(count, len(pieces)))
    if count == 1:
        return _single_box(pieces, options)
    best, volume = None, math.inf
    for boxes in _partitions(pieces, count):
        packed = [_single_box(box, options)[0] for box in boxes]
        size = sum(_volume(package.inner, options.padding) for package in packed)
        if size < volume - EPS:
            best, volume = packed, size
    return best


def _together(pieces: list[Piece], options: PackingOptions) -> tuple[list[list[Piece]], list[Piece]]:
    """The groups packed together (each piece in the first group naming it; empty groups left out) and the rest."""
    taken: dict[str, int] = {}
    for index, ids in enumerate(options.together):
        for piece_id in ids:
            taken.setdefault(piece_id, index)
    groups: list[list[Piece]] = [[] for _ in options.together]
    rest = []
    for piece in pieces:
        if piece.id in taken:
            groups[taken[piece.id]].append(piece)
        else:
            rest.append(piece)
    return [group for group in groups if group], rest


# --- by weight: as few boxes as a weight allows (November 2026) ------------------------------------------------------

def _fill(order: list[Piece], limit: float, lightest: bool, start: int = 0) -> list[list[Piece]]:
    """The pieces in their order into boxes of at most ``limit`` kg: each into the first box it still fits (boards of a
    like size together), or with ``lightest`` into the lightest of ``start`` boxes (the weight shared out evenly); a new
    box when none has room."""
    boxes: list[list[Piece]] = [[] for _ in range(start)]
    loads = [0.0] * start
    for piece in order:
        room = [i for i in range(len(boxes)) if loads[i] + piece.weight <= limit + EPS]
        if not room:
            boxes.append([piece])
            loads.append(piece.weight)
            continue
        box = min(room, key=lambda i: (loads[i], i)) if lightest else room[0]
        boxes[box].append(piece)
        loads[box] += piece.weight
    return [box for box in boxes if box]


def _weight_shares(pieces: list[Piece], limit: float) -> list[list[list[Piece]]]:
    """Ways to share the pieces out to boxes of at most ``limit`` kg each (every piece within it): by footprint, by
    area and by weight, the first box with room or the lightest of the fewest the weight allows."""
    least = max(1, math.ceil(sum(p.weight for p in pieces) / limit - EPS))
    orders = (sorted(pieces, key=lambda p: (-max(p.length, p.width), -min(p.length, p.width), p.id)),
              sorted(pieces, key=lambda p: (-p.length * p.width, p.id)),
              sorted(pieces, key=lambda p: (-p.weight, p.id)))
    return [_fill(order, limit, lightest, least if lightest else 0) for order in orders for lightest in (False, True)]


def _by_weight(pieces: list[Piece], options: PackingOptions) -> list[_Open]:
    """Every piece in boxes of at most ``box_weight`` kg: the fewest boxes, then the least outer volume. Tried: the
    packing within the weight alone (sizes free), and each share of ``_weight_shares`` packed box by box as one box
    of the least volume."""
    if not pieces:
        return []
    limit = options.box_weight
    runs = [_best_packing(pieces, replace(options, **{**UNBOUNDED, "max_weight": limit}))]
    for boxes in _weight_shares(pieces, limit):
        runs.append([package for box in boxes for package in _single_box(box, options)])
    return min(runs, key=lambda run: _score(run, options))


def _plan(packed: list[_Open], options: PackingOptions, unpacked: list[Unpacked] = (),
          notes: tuple[str, ...] = ()) -> PackingPlan:
    packages = []
    for package in packed:
        placed = tuple(sorted(package.placed, key=lambda p: (p.z, p.y, p.x)))
        packages.append(Package(len(packages) + 1, package.inner, options.padding, placed))
    return PackingPlan(tuple(packages), tuple(unpacked), options, notes)


_PLANS: dict = {}          # November 2026: (pieces, options, language) -> plan, the last few (``pack``)


def pack(pieces: list[Piece], options: PackingOptions | None = None) -> PackingPlan:
    """The packing plan of the pieces: every piece in a package or in ``unpacked`` with its reason; with
    ``single_box`` all of them in one box of the least volume, with ``box_count`` in so many boxes, with
    ``box_weight`` in as few boxes as that weight allows. The groups of ``together`` go into boxes of their own (one
    box each, without limits; packages within the limits otherwise).

    November 2026: the same pieces with the same options give the same plan (every piece and plan is frozen), so the
    last few are kept: the cost is packed again after every change of the model, most of which move no board."""
    options = options or PackingOptions()
    key = (tuple(pieces), options, i18n_language())
    found = _PLANS.get(key)
    if found is None:
        found = _pack(list(pieces), options)
        if len(_PLANS) >= 16:
            del _PLANS[next(iter(_PLANS))]
        _PLANS[key] = found
    return found


def i18n_language() -> str:
    from mobilya.i18n import language
    return language()


def _pack(pieces: list[Piece], options: PackingOptions) -> PackingPlan:
    groups, rest = _together(list(pieces), options)
    if options.box_weight > 0 and not options.single_box and options.box_count <= 0:
        packed = [_single_box(group, options)[0] for group in groups]
        unpacked, fitting = [], []
        for piece in rest:
            if piece.weight > options.box_weight + EPS:
                unpacked.append(Unpacked(piece, tr("Heavier than a package may be ({weight} kg).",
                                                   weight=f"{options.box_weight:g}")))
            else:
                fitting.append(piece)
        return _plan(packed + _by_weight(fitting, options), options, unpacked)
    if options.single_box or options.box_count > 0:
        packed = [_single_box(group, options)[0] for group in groups]
        notes = ()
        if rest:
            wanted = max(options.box_count, 1) if options.box_count > 0 else 1
            left = max(wanted - len(groups), 1)
            if options.box_count > 0 and wanted < len(groups) + 1:
                notes = (tr("{count} boxes at least: one for each group packed together and one for the rest.",
                            count=len(groups) + 1),)
            elif options.box_count > len(groups) + len(rest):
                notes = (tr("Only {count} boxes: there are no more boards to share out.",
                            count=len(groups) + len(rest)),)
            packed += _into_boxes(rest, left, options)
        return _plan(packed, options, (), notes)
    unpacked, fitting = [], []
    for piece in pieces:
        reason = _reason(piece, options)
        if reason:
            unpacked.append(Unpacked(piece, reason))
        else:
            fitting.append(piece)
    together, rest = _together(fitting, options)
    packed = [package for group in _groups(rest, options) + together for package in _best_packing(group, options)]
    return _plan(packed, options, unpacked)


# --- a back that makes the package larger: split it -----------------------------------------------------------------

SAVING = 0.03       # a split is suggested when the packages get this much smaller (or fewer)
NEAR = 0.03         # splits within this share of the smallest volume count as as good: the fewest profiles win


@dataclass(frozen=True)
class BackSplitSuggestion:
    """How to split one cabinet's back so that its packages get smaller (``suggest_back_splits``)."""
    key: str                        # the cabinet's key as given (its model name)
    cabinet: str                    # its name in the plan
    values: tuple[tuple[str, Any], ...]     # the cabinet fields to set
    pieces: int                     # the back's pieces
    profiles: int                   # back joining profiles (cuts with no partition behind them)
    volume_before: float            # m³
    volume_after: float
    packages_before: int
    packages_after: int

    @property
    def saving(self) -> float:
        """0 … 1: how much smaller."""
        return 1 - self.volume_after / self.volume_before if self.volume_before > 0 else 0.0

    def how(self) -> str:
        values = dict(self.values)
        if values["back_split"] == "bays":
            return tr("at the partitions ({count} pieces)", count=self.pieces)
        if values.get("back_split_axis") == "height":
            return tr("into {count} equal pieces, one above the other", count=self.pieces)
        return tr("into {count} equal pieces, side by side", count=self.pieces)

    def text(self) -> str:
        line = tr("{cabinet}: the back sets the package size. Split it {how}: {before} m³ → {after} m³ ({saving} % "
                  "smaller)", cabinet=self.cabinet, how=self.how(), before=f"{self.volume_before:.3f}",
                  after=f"{self.volume_after:.3f}", saving=round(self.saving * 100))
        if self.packages_after != self.packages_before:
            line += ", " + tr("{before} → {after} packages", before=self.packages_before, after=self.packages_after)
        line += "; " + (tr("back joining profiles: {count}.", count=self.profiles) if self.profiles else
                        tr("no joining profile."))
        return line


def _split_choices(cabinet: Any) -> list[dict[str, Any]]:
    """The splits tried for a back: at the partitions, 2 to 4 equal pieces side by side, 2 or 3 one above the other."""
    choices = [{"back_split": "bays", "back_split_axis": "width"}] if getattr(cabinet, "partition_count", 0) else []
    choices += [{"back_split": "count", "back_split_count": n, "back_split_axis": "width"} for n in (2, 3, 4)]
    choices += [{"back_split": "count", "back_split_count": n, "back_split_axis": "height"} for n in (2, 3)]
    return choices


def _sets_the_size(back: Piece, others: list[Piece], options: PackingOptions) -> bool:
    """The back is larger than every other board in its package group along one side (so the box is as well)."""
    if not others:
        return False
    if options.allow_turning:
        long_, short = max(back.length, back.width), min(back.length, back.width)
        return long_ > max(max(p.length, p.width) for p in others) + EPS or             short > max(min(p.length, p.width) for p in others) + EPS
    return back.length > max(p.length for p in others) + EPS or back.width > max(p.width for p in others) + EPS


def suggest_back_splits(entries: list[tuple[str, Any, str]], options: PackingOptions | None = None,
                        ) -> list[BackSplitSuggestion]:
    """For every cabinet (``(key, cabinet, name)``) whose back is one piece and larger than its other boards: the
    split of the back that makes the packages smallest. Of the splits nearly as good (NEAR) the one with the fewest
    joining profiles, then the fewest pieces; none unless it saves SAVING of the volume or a package."""
    options = options or PackingOptions()
    pieces = {key: pieces_from_cabinet(cabinet, name, key) for key, cabinet, name in entries}
    together = options.single_box or options.box_weight > 0 or not options.keep_cabinets_apart
    found = []
    for key, cabinet, name in entries:
        if getattr(cabinet, "back_split", "none") != "none":
            continue
        own = pieces[key]
        back = next((p for p in own if p.id == (f"{key or name}:back" if key or name else "back")), None)
        if back is None:
            continue
        group = [p for k, ps in pieces.items() for p in ps if together or k == key]
        if not _sets_the_size(back, [p for p in group if p is not back], options):
            continue
        rest = [p for k, ps in pieces.items() for p in ps if together and k != key]
        before = pack(group, options)
        tried = []
        for values in _split_choices(cabinet):
            try:
                split = replace(cabinet, **values)
                rows = list(split.parts())
            except (TypeError, ValueError):
                continue
            cuts = split.back_cuts(rows)
            if not cuts:
                continue
            plan = pack(rest + pieces_from_cabinet(split, name, key), options)
            if plan.unpacked and not before.unpacked:
                continue
            tried.append((plan, values, len(cuts) + 1, sum(1 for _, _, seated in cuts if not seated)))
        if not tried:
            continue
        fewest = min(len(plan.packages) for plan, *_ in tried)
        tried = [t for t in tried if len(t[0].packages) == fewest]
        least = min(plan.volume for plan, *_ in tried)
        plan, values, count, profiles = min((t for t in tried if t[0].volume <= least * (1 + NEAR) + 1e-12),
                                            key=lambda t: (t[3], t[2], t[0].volume))
        if len(plan.packages) < len(before.packages) or plan.volume <= before.volume * (1 - SAVING):
            found.append(BackSplitSuggestion(key, name, tuple(values.items()), count, profiles, before.volume,
                                             plan.volume, len(before.packages), len(plan.packages)))
    return found
