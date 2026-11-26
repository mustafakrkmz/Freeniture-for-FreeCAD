"""The Formniture door designs in the machine programs (November 2026): tool paths from a face's ``DesignCut``s.

A design asks for its cutters by their shape (``formniture.domain.tools``: E12 end mill, B12 ball nose, V90 V cutter);
the machine profile's tool table says which of the workshop's tools has that shape (``machining.Tool.kind`` "endmill",
"ballnose", "vbit" with its angle) and gives its number, speeds and step-down. The rules:

- a **line** or a **groove** needs its own cutter: an end mill or a ball nose of the design's diameter, a V cutter of
  its angle long enough for the depth (any diameter: the cut's width is the angle's at that depth). A V line with
  square corners gets the classic corner lift: on the last pass the tip leaves every corner along the bisector, rising
  to the surface where the two sides of the cut meet;
- the tool round a **pocket** or an **opening** may be a smaller end mill than the design's: it runs the design's
  wall (the design tool's centre line moved out by the difference, round corners), so the pocket comes out the same;
- a pocket's **floor** is cleared in rings from the inside out (offsets of what the design tool's centre covers) with
  the pocket's end mill, or, behind a V or ball nose wall, with the largest end mill that fits; the last ring runs
  along the middle so nothing stays standing;
- an **opening** goes through (the profile's overcut deeper), the piece inside falls free: hold it;
- a groove running out over the front's edges leaves the board exactly by its own half width.

A cut whose cutter the table lacks is left out with a warning naming the cutter (never a guessed tool). Every stroke is
in face coordinates (seen from outside, mm) with the depth of its tip; the writers place them (``Placement``).
Pure Python.
"""
from dataclasses import dataclass
import math

from mobilya.i18n import tr

STEPOVER = 0.6                 # the floor's rings: this share of the end mill's diameter apart
CORNER_MIN = math.radians(5.0)  # a V line's corners sharper than this turn get the corner lift
CORNER_MAX = math.radians(170.0)


@dataclass(frozen=True)
class Stroke:
    points: tuple              # ((u, v, depth, bulge), …): the bulge of the move to the next point (a planar arc)
    op: str = "DESIGN"         # the MOBILYA OP of the programs; DESIGN_EDGE leaves the board over an edge
    through: bool = False


@dataclass(frozen=True)
class EdgeCut:
    """An edge profile milled by its edge cutter (chamfer, roundover, cove) along one edge of the face."""
    kind: str = "edge"
    tool: str = ""
    through: bool = False
    sharp: bool = False


@dataclass(frozen=True)
class DesignJob:
    tool: object               # the machine profile's ``Tool``
    cut: object                # the ``DesignCut``
    strokes: tuple
    name: str


def _shape(code: str):
    from formniture.domain.tools import parse
    return parse(code)


def cutter(profile, code: str, depth: float = 0.0, smaller: bool = False):
    """The machine tool of a design cutter (None when the table has none): the same shape and size; a V cutter of the
    same angle whose cutting edge reaches ``depth`` (the design's own diameter first); with ``smaller`` an end mill
    may be narrower (the largest one not wider)."""
    shape = _shape(code)
    tools = list(profile.tools)
    if shape.kind == "E":
        same = [t for t in tools if t.kind == "endmill" and abs(t.diameter - shape.diameter) < 0.05]
        if same or not smaller:
            return same[0] if same else None
        narrower = [t for t in tools if t.kind == "endmill" and t.diameter < shape.diameter]
        return max(narrower, key=lambda t: t.diameter, default=None)
    if shape.kind == "B":
        return next((t for t in tools if t.kind == "ballnose" and abs(t.diameter - shape.diameter) < 0.05), None)
    if shape.kind == "P":                   # a profile cutter of the library: by its name
        return next((t for t in tools if t.kind == "profile" and t.name.strip().casefold() == shape.name.casefold()),
                    None)
    half = math.tan(math.radians(shape.angle) / 2)
    fitting = [t for t in tools if t.kind == "vbit" and abs(t.angle - shape.angle) < 0.5
               and t.diameter / 2 >= depth * half - 1e-6]
    return min(fitting, key=lambda t: (abs(t.diameter - shape.diameter) > 0.05, t.diameter), default=None)


def needed(cuts) -> list[tuple[str, float]]:
    """(cutter code, deepest cut) of every cutter a design's cuts need, in order of first use."""
    found: dict[str, float] = {}
    for cut in cuts:
        if cut.kind == "floor":
            continue
        found[cut.tool] = max(found.get(cut.tool, 0.0), cut.depth if not cut.through else 0.0)
    return list(found.items())


def missing(cuts, profile) -> list[str]:
    """The cutter codes of a design the machine profile's table lacks."""
    result = []
    for code, depth in needed(cuts):
        kinds = [c.kind for c in cuts if c.tool == code]
        smaller = all(kind in ("pocket", "cutout", "floor") for kind in kinds)
        if cutter(profile, code, depth, smaller) is None:
            result.append(code)
    return result


def _path(cut):
    from formniture.domain import paths as P
    return P.Path(tuple(cut.vertices), cut.closed)


def _points(path, depth: float) -> list[tuple[float, float, float, float]]:
    vertices = list(path.vertices)
    points = [(x, y, depth, b) for x, y, b in vertices]
    if path.closed:
        points.append((vertices[0][0], vertices[0][1], depth, 0.0))
    else:
        points[-1] = (*points[-1][:3], 0.0)
    return points


def _with_corners(path, depth: float, shape) -> list:
    """The points of a V line on its last pass with the corner lifts (see the module docstring)."""
    from formniture.domain import paths as P
    points = _points(path, depth)
    segments = path.segments()
    count = len(segments)
    surface = depth * math.tan(math.radians(shape.angle) / 2)   # half the cut's width at the surface
    result = [points[0]]
    for k in range(1, len(points)):
        here = points[k]
        inner = k < len(points) - 1 or path.closed
        incoming = segments[k - 1]
        outgoing = segments[k % count] if path.closed or k < count else None
        if inner and outgoing is not None:
            t_in = P.tangents(*incoming)[1]
            t_out = P.tangents(*outgoing)[0]
            turn = math.atan2(t_in[0] * t_out[1] - t_in[1] * t_out[0], t_in[0] * t_out[0] + t_in[1] * t_out[1])
            if CORNER_MIN <= abs(turn) <= CORNER_MAX:
                bx, by = t_in[0] - t_out[0], t_in[1] - t_out[1]
                length = math.hypot(bx, by)
                reach = surface / math.cos(turn / 2)
                lift = (here[0] + bx / length * reach, here[1] + by / length * reach, 0.0, 0.0)
                result += [(*here[:3], 0.0), lift, here]
                continue
        result.append(here)
    return result


def _clip_off_edge(points: list, cut, shape, width: float, height: float, tool) -> list:
    """A groove over the edges leaves the board by its own half width (its cut is clean, the tool stays near)."""
    reach = min(shape.half_width(cut.depth) + 0.5, tool.diameter / 2)
    return [(min(max(u, -reach), width + reach), min(max(v, -reach), height + reach), d, b) for u, v, d, b in points]


def _layers(depth: float, step: float) -> list[float]:
    count = max(1, math.ceil(depth / step - 1e-9)) if step > 0 else 1
    return [round(depth * (i + 1) / count, 4) for i in range(count)]


def _offset(path, distance: float):
    from formniture.domain import paths as P
    try:
        moved = P.offset(path, distance, sharp=distance >= 0)
    except P.OffsetError:
        return None
    return moved if P.area(moved) > 1e-3 else None


def floor_rings(region, start: float, radius: float) -> list:
    """The rings that clear a floor (``region`` what the design tool's centre covers) with an end mill of ``radius``:
    from ``start`` (the first ring's offset into the region) inwards, ``STEPOVER`` apart, and the last one along the
    middle; innermost first."""
    step = STEPOVER * 2 * radius
    rings, at = [], start
    last = None
    while True:
        ring = _offset(region, at)
        if ring is None:
            break
        rings.append(ring)
        last = at
        at += step
        if len(rings) > 2000:
            break
    low = last if last is not None else start - step
    high = at
    found = None
    for _ in range(14):                      # the deepest offset that still exists: the middle of the region
        middle = (low + high) / 2
        ring = _offset(region, middle)
        if ring is None:
            high = middle
        else:
            low, found = middle, ring
    if found is not None and (last is None or low - last > 0.2 * radius):
        rings.append(found)
    return rings[::-1]


def design_jobs(job, profile) -> tuple[list[DesignJob], list[str]]:
    """The tool paths of a face's design cuts (``FaceJob.designs``) and the warnings of what was left out."""
    jobs: list[DesignJob] = []
    warnings: list[str] = []
    for cut in getattr(job, "designs", ()):
        shape = _shape(cut.tool)
        name = _cut_name(cut)
        path = _path(cut)
        if cut.kind == "floor":
            made = _floor(cut, shape, path, profile, name)
            if made is None:
                warnings.append(tr("No end mill fits the floor of the Formniture {name}; it was left out.",
                                   name=name))
            else:
                jobs.append(made)
            continue
        smaller = cut.kind in ("pocket", "cutout")
        depth = job.thickness + profile.overcut if cut.through else cut.depth
        tool = cutter(profile, cut.tool, 0.0 if cut.through else depth, smaller)
        if tool is None:
            warnings.append(tr("The Formniture {name} needs a {cutter} the machine's tool table does not have; it "
                               "was left out. Add the cutter to the machine profile.", name=name,
                               cutter=_cutter_words(shape)))
            continue
        if shape.kind == "E" and tool.diameter < shape.diameter - 1e-6:
            path = _offset(path, -(shape.diameter - tool.diameter) / 2)
            if path is None:
                warnings.append(tr("The Formniture {name} cannot be run with {tool}; it was left out.", name=name,
                                   tool=tool.label))
                continue
        strokes = []
        layers = _layers(depth, tool.stepdown)
        for number, layer in enumerate(layers):
            last = number == len(layers) - 1
            if last and cut.sharp and shape.kind == "V" and tool.kind == "vbit":
                points = _with_corners(path, layer, shape)
            else:
                points = _points(path, layer)
            op = "DESIGN"
            if cut.off_edge:
                points = _clip_off_edge(points, cut, shape, job.width, job.height, tool)
                op = "DESIGN_EDGE"
            strokes.append(Stroke(tuple(points), op, cut.through))
        jobs.append(DesignJob(tool, cut, tuple(strokes), name))
    return jobs, warnings


def edge_jobs(job, profile) -> tuple[list[DesignJob], list]:
    """November 2026: the edge profiles of a face (``FaceJob.profiles``) the cutter library has an edge cutter for,
    as strokes along their edges (the axis outside the edge by the cutter's pilot radius, the tip as deep as the
    profile's size, running out past an end the profile reaches); and the profiles left to a profile cutter."""
    from mobilya.services.cutters import edge_cutter, edge_placement
    found, left = [], []
    width, height = job.width, job.height
    for item in getattr(job, "profiles", ()):
        tool = edge_cutter(profile, item.kind, item.size)
        if tool is None:
            left.append(item)
            continue
        outside, depth = edge_placement(tool, item.size)
        run = tool.diameter / 2
        if item.y1 - item.y0 >= item.x1 - item.x0:          # along a left or right edge
            at = -outside if item.x0 < width / 2 else width + outside
            low = item.y0 - run if item.y0 <= 1e-6 else item.y0
            high = item.y1 + run if item.y1 >= height - 1e-6 else item.y1
            ends = ((at, low), (at, high))
        else:                                               # along the bottom or the top
            at = -outside if item.y0 < height / 2 else height + outside
            low = item.x0 - run if item.x0 <= 1e-6 else item.x0
            high = item.x1 + run if item.x1 >= width - 1e-6 else item.x1
            ends = ((low, at), (high, at))
        strokes = tuple(Stroke(((*ends[0], layer, 0.0), (*ends[1], layer, 0.0)), "PROFILE_EDGE")
                        for layer in _layers(depth, tool.stepdown))
        found.append(DesignJob(tool, EdgeCut(tool=tool.label), strokes, f"{item.name} {item.size:g}"))
    return found, left


def _floor(cut, shape, region, profile, name: str):
    flat = shape.radius if shape.kind == "E" else 0.0
    if shape.kind == "E":
        tool = cutter(profile, cut.tool, smaller=True)
        candidates = [tool] if tool is not None else []
    else:
        candidates = sorted((t for t in profile.tools if t.kind == "endmill"), key=lambda t: -t.diameter)
    for tool in candidates:
        radius = tool.diameter / 2
        start = radius - flat
        if shape.kind == "E":                # the pocket's own pass runs the first ring
            start += STEPOVER * 2 * radius
        rings = floor_rings(region, start, radius)
        if not rings and shape.kind != "E":
            continue
        strokes = tuple(Stroke(tuple(_points(ring, layer)), "DESIGN")
                        for layer in _layers(cut.depth, tool.stepdown) for ring in rings)
        return DesignJob(tool, cut, strokes, name)
    return None


def _cutter_words(shape) -> str:
    if shape.kind == "P":
        return tr("profile cutter {name}", name=shape.name)
    if shape.kind == "V":
        return tr("V cutter {angle}°", angle=f"{shape.angle:g}")
    if shape.kind == "B":
        return tr("Ø{diameter} ball nose", diameter=f"{shape.diameter:g}")
    return tr("Ø{diameter} endmill", diameter=f"{shape.diameter:g}")


def cut_name(cut) -> str:
    """"design pass 2 (pocket, E12)" in the interface language (programs, tables)."""
    return _cut_name(cut)


def _cut_name(cut) -> str:
    kind = {"line": tr("line"), "groove": tr("groove"), "pocket": tr("pocket"), "cutout": tr("opening"),
            "floor": tr("pocket floor")}[cut.kind]
    return tr("design pass {number} ({kind}, {tool})", number=cut.index + 1, kind=kind, tool=cut.tool)


__all__ = ["DesignJob", "EdgeCut", "Stroke", "cut_name", "edge_jobs", "cutter", "design_jobs", "floor_rings", "missing", "needed"]
