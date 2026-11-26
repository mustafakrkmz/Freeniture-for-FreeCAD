"""The workshop's own patterns (November 2026): a drawing a tool follows on a door, placed by parameters.

A ``Motif`` is a drawing's lines (chains of straight pieces and arcs, ``paths.Path``), moved so its lower-left corner
is (0, 0), with its own width and height: drawn in any CAD program and read from a DXF (``services.motif_dxf``), or
drawn in FreeCAD's Sketcher and taken from the sketch (``cad.motif_sketch``). A design names it in a ``motif`` pass;
``place`` puts it inside the pass's line by parameters, so one drawing fits every door:

* ``fit``: ``contain`` (scaled the same both ways to fill the panel less the ``margin``, centred), ``stretch``
  (scaled each way to fill it) or ``fixed`` (its own size, centred);
* ``copies`` of it ``gap`` apart, stacked vertically (``dir=v``) or across (``dir=h``), the stack centred.

The motifs are known by name: the workshop's library (``register``; loaded once from the data folder when a design
names one first) and the ones stored with a FreeCAD document (``add_loader``: a document carries the motifs of its
designs, so it opens on another computer). Pure Python.
"""
from dataclasses import dataclass
import json
import math

from mobilya.i18n import tr
from . import paths as P

FITS = ("contain", "stretch", "fixed")
MAX_NAME = 60
MAX_PATHS = 200
MAX_POINTS = 20000
CLOSE = 0.05                        # mm: a chain whose ends are this close is closed
SIMPLIFY = 0.05                     # mm: points of a chain this close to the straight line between are dropped


@dataclass(frozen=True)
class Motif:
    name: str
    paths: tuple                    # (paths.Path, …), lower-left corner at (0, 0)
    width: float
    height: float

    def data(self) -> dict:
        return {"paths": [{"closed": p.closed, "points": [[round(x, 3), round(y, 3), round(b, 6)]
                                                         for x, y, b in p.vertices]} for p in self.paths]}


def _n(value: float) -> str:
    value = round(float(value), 1)
    return str(int(value)) if value.is_integer() else f"{value:g}"


def check_name(name: str) -> str:
    name = str(name or "").strip()
    if not name or len(name) > MAX_NAME or '"' in name or ";" in name:
        raise ValueError(tr("A pattern's name has 1–{count} characters, without quotes or ';'.", count=MAX_NAME))
    return name


def normalised(name: str, paths: list) -> Motif:
    """A motif from its lines in any place: moved to (0, 0); a translated ValueError when there is nothing to draw."""
    paths = [p for p in paths if len(p.vertices) >= 2]
    if not paths:
        raise ValueError(tr("The drawing has no lines to make a pattern of."))
    if len(paths) > MAX_PATHS or sum(len(p.vertices) for p in paths) > MAX_POINTS:
        raise ValueError(tr("The drawing is too detailed for a pattern (at most {paths} lines, {points} points).",
                            paths=MAX_PATHS, points=MAX_POINTS))
    boxes = [P.bounds(p) for p in paths]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    if x1 - x0 < 1.0 or y1 - y0 < 1.0:
        raise ValueError(tr("The drawing is smaller than 1 mm; draw the pattern in millimetres."))
    moved = tuple(p.translated(-x0, -y0) for p in paths)
    return Motif(check_name(name), moved, round(x1 - x0, 3), round(y1 - y0, 3))


def _simplified(points: list) -> list:
    if len(points) < 3:
        return points
    kept = [points[0]]
    for i in range(1, len(points) - 1):
        a, b, c = kept[-1], points[i], points[i + 1]
        ab = math.dist(a, c)
        if ab < 1e-9:
            continue
        off = abs((c[0] - a[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (c[1] - a[1])) / ab
        if off > SIMPLIFY:
            kept.append(b)
    kept.append(points[-1])
    return kept


def from_segments(name: str, segments: list) -> Motif:
    """A motif from straight pieces ((x0, y0), (x1, y1)) in any order: joined end to end into chains, a chain closed
    when its ends meet, nearly straight runs simplified."""
    left = [(tuple(a), tuple(b)) for a, b in segments if math.dist(a, b) > 1e-6]
    chains: list[list] = []
    while left:
        a, b = left.pop()
        chain = [a, b]
        grown = True
        while grown:
            grown = False
            for k, (p, q) in enumerate(left):
                if math.dist(chain[-1], p) < CLOSE:
                    chain.append(q)
                elif math.dist(chain[-1], q) < CLOSE:
                    chain.append(p)
                elif math.dist(chain[0], q) < CLOSE:
                    chain.insert(0, p)
                elif math.dist(chain[0], p) < CLOSE:
                    chain.insert(0, q)
                else:
                    continue
                del left[k]
                grown = True
                break
        chains.append(chain)
    paths = []
    for chain in chains:
        closed = len(chain) > 3 and math.dist(chain[0], chain[-1]) < CLOSE
        points = _simplified(chain[:-1] if closed else chain)
        path = P.Path(tuple((x, y, 0.0) for x, y in points), closed)
        paths.append(P.counter_clockwise(path) if closed and len(points) >= 3 else path)
    return normalised(name, paths)


def from_data(name: str, data: dict) -> Motif:
    try:
        paths = [P.Path(tuple((float(x), float(y), float(b)) for x, y, b in item["points"]), bool(item["closed"]))
                 for item in data["paths"]]
    except (KeyError, TypeError, ValueError):
        raise ValueError(tr("The pattern {name} cannot be read.", name=str(name)[:40])) from None
    return normalised(name, paths)


# ------------------------------------------------------------------------------------------------ known motifs
_KNOWN: dict = {}                   # casefolded name -> Motif (the library)
_LOADERS: list = []                 # (name) -> Motif | None: the ones stored with documents, the lazy library
_LOADED: list = []
CHANGED: list = []                  # called when the motifs change (caches of built machinings)


def register(motifs, notify: bool = True) -> None:
    """The workshop's library of motifs; the caches of built designs are cleared."""
    _KNOWN.clear()
    for motif in motifs:
        _KNOWN[motif.name.casefold()] = motif
    _LOADED[:] = [True]
    if notify:
        changed()


def changed() -> None:
    from .tools import CHANGED as tool_hooks
    for hook in list(CHANGED) + list(tool_hooks):
        hook()


def add_loader(loader) -> None:
    if loader not in _LOADERS:
        _LOADERS.append(loader)


def known() -> list[Motif]:
    return sorted(_KNOWN.values(), key=lambda m: m.name.casefold())


def get(name: str) -> Motif:
    """A motif by its name; a translated ValueError when no library or document has it."""
    key = str(name or "").strip().casefold()
    if key in _KNOWN:
        return _KNOWN[key]
    if not _LOADED:
        _load_library()
        if key in _KNOWN:
            return _KNOWN[key]
    for loader in list(_LOADERS):
        try:
            found = loader(name)
        except Exception:       # noqa: BLE001 - a loader that fails leaves the name unknown
            found = None
        if found is not None:
            return found
    raise ValueError(tr("There is no pattern called {name}: take it from a DXF or a sketch in Formniture "
                        "(Passes ▸ Own pattern).", name=str(name)[:40]))


def _load_library() -> None:
    _LOADED[:] = [True]
    try:
        from formniture.services.library import own_motifs
        from mobilya.settings import Settings
        for motif in own_motifs(Settings.default().data_dir).values():
            _KNOWN[motif.name.casefold()] = motif
    except Exception:           # noqa: BLE001 - no library: the name stays unknown
        pass


# ------------------------------------------------------------------------------------------------ placing
def _scaled(path: P.Path, sx: float, sy: float, dx: float, dy: float) -> P.Path:
    """A path scaled and moved; arcs stay arcs when it is scaled the same both ways, else they are cut into short
    straight pieces first."""
    if abs(sx - sy) < 1e-9:
        return P.Path(tuple((x * sx + dx, y * sy + dy, b) for x, y, b in path.vertices), path.closed)
    points = P.sample(path, 0.1)
    if path.closed and len(points) > 1 and math.dist(points[0], points[-1]) < 1e-9:
        points = points[:-1]
    return P.Path(tuple((x * sx + dx, y * sy + dy, 0.0) for x, y in points), path.closed)


def place(motif: Motif, region: P.Path, fit: str = "contain", margin: float = 0.0, copies: int = 1,
          gap: float = 0.0, direction: str = "v") -> list[P.Path]:
    """The motif's lines placed inside ``region`` (the pass's line) by the parameters; a translated ValueError when
    they do not fit inside it."""
    x0, y0, x1, y1 = P.bounds(region)
    x0, y0, x1, y1 = x0 + margin, y0 + margin, x1 - margin, y1 - margin
    room_w, room_h = x1 - x0, y1 - y0
    stack_w = room_w if direction == "v" else (room_w - gap * (copies - 1)) / copies
    stack_h = room_h if direction == "h" else (room_h - gap * (copies - 1)) / copies
    if stack_w <= 1 or stack_h <= 1:
        raise ValueError(tr("The pattern does not fit: the margin and the gaps leave no room."))
    if fit == "stretch":
        sx, sy = stack_w / motif.width, stack_h / motif.height
    elif fit == "fixed":
        sx = sy = 1.0
    else:
        sx = sy = min(stack_w / motif.width, stack_h / motif.height)
    w, h = motif.width * sx, motif.height * sy
    total_w = w if direction == "v" else w * copies + gap * (copies - 1)
    total_h = h if direction == "h" else h * copies + gap * (copies - 1)
    if total_w > room_w + 1e-6 or total_h > room_h + 1e-6:
        raise ValueError(tr("The pattern ({width} × {height} mm) is larger than the room inside its line "
                            "({room_w} × {room_h} mm).", width=_n(total_w), height=_n(total_h), room_w=_n(room_w),
                            room_h=_n(room_h)))
    left, bottom = x0 + (room_w - total_w) / 2, y0 + (room_h - total_h) / 2
    placed = []
    for k in range(copies):
        dx = left + (k * (w + gap) if direction == "h" else 0.0)
        dy = bottom + (k * (h + gap) if direction == "v" else 0.0)
        placed += [_scaled(p, sx, sy, dx, dy) for p in motif.paths]
    polygon = P.sample(region, 0.5)
    for path in placed:
        if not all(P.contains(region, point, polygon) for point in P.sample(path, 2.0)[::2]):
            raise ValueError(tr("The pattern reaches out of its line (the panel's shape): make the margin larger or "
                                "use fewer copies."))
    return placed


def dumps(motifs) -> str:
    return json.dumps({motif.name: motif.data() for motif in motifs}, ensure_ascii=False, separators=(",", ":"))


def loads(text: str) -> list[Motif]:
    try:
        data = json.loads(text or "{}")
    except ValueError:
        return []
    result = []
    for name, item in (data.items() if isinstance(data, dict) else ()):
        try:
            result.append(from_data(name, item))
        except ValueError:
            continue
    return result


__all__ = ["FITS", "Motif", "add_loader", "changed", "check_name", "dumps", "from_data", "from_segments", "get",
           "known", "loads", "normalised", "place", "register"]
