"""A cutter from a DXF drawing (November 2026): the Cutter Manager's "From DXF…".

The cutter is drawn from the side, as its maker's catalogue shows it: the whole silhouette (both halves) or one half
beside its axis, in millimetres (or inches when the file says so), with lines, arcs, circles' arcs and polylines
(bulges kept). What is read:

* the axis: the middle of a drawing that is the same on both sides, else the long vertical line at one side of a half
  drawing (the other side when ``flip_side``);
* the tip: the lowest point (``upside_down`` when the drawing stands on its shank);
* the edge: the drawing's width from the axis at every height, from the tip up (``edge``), simplified to within
  0.02 mm; the shank: the narrow straight part at the top, where the cutter's edge ends;
* the sizes: the cutting diameter, the cutting length, the shank and the tip (pilot) diameter;
* what it is: a flat end mill, a V cutter of an angle or a ball nose when the edge is one of them, else a profile
  cutter (``kind``).

Splines and texts are left out (named in ``warnings``). Pure Python.
"""
from dataclasses import dataclass, field
import math
from pathlib import Path

from mobilya.i18n import tr

SAMPLE = 0.1                        # mm between the heights the width is measured at
SIMPLIFY = 0.02                     # mm the simplified edge stays within
ARC_STEP = math.radians(3.0)


@dataclass
class CutterDrawing:
    edge: list                      # ((r, h), …) from the tip up to the end of the cutting part
    diameter: float                 # the widest cutting diameter
    length: float                   # cutting length
    shank: float                    # shank diameter (0: none found)
    tip: float                      # the diameter at the tip (a pilot, a bearing, a flat)
    overall: float                  # the whole drawing's height
    kind: str = "profile"           # endmill | vbit | ballnose | profile (what the edge is)
    angle: float = 0.0              # a V cutter's included angle
    warnings: list = field(default_factory=list)


class CutterDxfError(ValueError):
    pass


# ------------------------------------------------------------------------------------------------ reading
def _pairs(text: str) -> list[tuple[int, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    pairs = []
    for i in range(0, len(lines) - 1, 2):
        try:
            pairs.append((int(lines[i].strip()), lines[i + 1].strip()))
        except ValueError:
            raise CutterDxfError(tr("This is not a DXF file in text form (line {line}).", line=i + 1)) from None
    return pairs


def _arc_points(cx, cy, radius, start, end) -> list[tuple[float, float]]:
    """Anticlockwise from start to end (degrees), as DXF arcs run."""
    a0, a1 = math.radians(start), math.radians(end)
    while a1 <= a0:
        a1 += 2 * math.pi
    steps = max(2, math.ceil((a1 - a0) / ARC_STEP))
    return [(cx + radius * math.cos(a0 + (a1 - a0) * k / steps), cy + radius * math.sin(a0 + (a1 - a0) * k / steps))
            for k in range(steps + 1)]


def _bulge_points(p0, p1, bulge) -> list[tuple[float, float]]:
    if abs(bulge) < 1e-9:
        return [p0, p1]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    chord = math.hypot(dx, dy)
    if chord < 1e-12:
        return [p0, p1]
    sweep = 4 * math.atan(bulge)
    radius = chord / (2 * math.sin(abs(sweep) / 2))
    nx, ny = -dy / chord, dx / chord
    along = chord / 2 * (1 - bulge * bulge) / (2 * bulge)
    cx, cy = (p0[0] + p1[0]) / 2 + nx * along, (p0[1] + p1[1]) / 2 + ny * along
    a0 = math.atan2(p0[1] - cy, p0[0] - cx)
    steps = max(2, math.ceil(abs(sweep) / ARC_STEP))
    return [(cx + radius * math.cos(a0 + sweep * k / steps), cy + radius * math.sin(a0 + sweep * k / steps))
            for k in range(steps + 1)]


def read_segments(text: str) -> tuple[list[tuple[tuple, tuple]], list[str]]:
    """The drawing's straight pieces ((x0, y0), (x1, y1)) in mm (arcs and bulges cut into short pieces), and the
    warnings of what was left out."""
    pairs = _pairs(text)
    scale = 1.0
    for i, (code, value) in enumerate(pairs):
        if code == 9 and value == "$INSUNITS" and i + 1 < len(pairs):
            scale = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}.get(int(float(pairs[i + 1][1])), 1.0)
    try:
        start = next(i for i, (c, v) in enumerate(pairs) if c == 2 and v == "ENTITIES")
    except StopIteration:
        raise CutterDxfError(tr("The DXF file has no drawing (no ENTITIES section).")) from None
    entities: list[tuple[str, list]] = []
    for code, value in pairs[start + 1:]:
        if code == 0:
            if value in ("ENDSEC", "EOF"):
                break
            entities.append((value, []))
        elif entities:
            entities[-1][1].append((code, value))
    lines: list[list[tuple[float, float]]] = []
    skipped: dict[str, int] = {}
    polyline: list | None = None
    closed = False
    for kind, data in entities:
        values: dict[int, list[float]] = {}
        for code, value in data:
            try:
                values.setdefault(code, []).append(float(value))
            except ValueError:
                pass

        def first(code: int, default: float = 0.0) -> float:
            return values.get(code, [default])[0]
        if kind == "LINE":
            lines.append([(first(10), first(20)), (first(11), first(21))])
        elif kind == "ARC":
            lines.append(_arc_points(first(10), first(20), first(40), first(50), first(51)))
        elif kind == "CIRCLE":
            lines.append(_arc_points(first(10), first(20), first(40), 0.0, 360.0))
        elif kind == "LWPOLYLINE":
            xs, ys = values.get(10, []), values.get(20, [])
            bulges = [0.0] * len(xs)
            index = -1
            for code, value in data:          # a bulge (42) belongs to the vertex before it
                if code == 10:
                    index += 1
                elif code == 42 and 0 <= index < len(bulges):
                    bulges[index] = float(value)
            points = list(zip(xs, ys))
            is_closed = int(first(70)) & 1
            run = []
            ends = points + ([points[0]] if is_closed and points else [])
            for k in range(len(ends) - 1):
                piece = _bulge_points(ends[k], ends[k + 1], bulges[k] if k < len(bulges) else 0.0)
                run += piece if not run else piece[1:]
            if run:
                lines.append(run)
        elif kind == "POLYLINE":
            polyline, closed = [], bool(int(first(70)) & 1)
        elif kind == "VERTEX" and polyline is not None:
            polyline.append(((first(10), first(20)), first(42)))
        elif kind == "SEQEND" and polyline is not None:
            ends = polyline + ([polyline[0]] if closed and polyline else [])
            run = []
            for (p0, bulge), (p1, _) in zip(ends, ends[1:]):
                piece = _bulge_points(p0, p1, bulge)
                run += piece if not run else piece[1:]
            if run:
                lines.append(run)
            polyline = None
        elif kind not in ("POINT",):
            skipped[kind] = skipped.get(kind, 0) + 1
    segments = []
    for run in lines:
        for a, b in zip(run, run[1:]):
            if math.dist(a, b) > 1e-9:
                segments.append(((a[0] * scale, a[1] * scale), (b[0] * scale, b[1] * scale)))
    warnings = [tr("{count} × {kind} left out (only lines, arcs, circles and polylines are read).", count=count,
                   kind=kind) for kind, count in sorted(skipped.items())]
    if not segments:
        raise CutterDxfError(tr("The DXF file has no lines, arcs or polylines to read a cutter from."))
    return segments, warnings


# ------------------------------------------------------------------------------------------------ the cutter
def _widths(segments, y: float) -> list[float]:
    """The x of every crossing of the horizontal line y (vertical pieces at that height count with both ends)."""
    found = []
    for (x0, y0), (x1, y1) in segments:
        low, high = min(y0, y1), max(y0, y1)
        if high - low < 1e-12:
            if abs(y - y0) < 1e-9:
                found += [x0, x1]
            continue
        if low - 1e-9 <= y <= high + 1e-9:
            found.append(x0 + (x1 - x0) * (y - y0) / (y1 - y0))
    return found


def _simplify(points: list, tolerance: float) -> list:
    """Douglas–Peucker."""
    if len(points) < 3:
        return points
    (ax, ay), (bx, by) = points[0], points[-1]
    length = math.hypot(bx - ax, by - ay) or 1e-12
    worst, index = 0.0, 0
    for i, (px, py) in enumerate(points[1:-1], 1):
        distance = abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / length
        if distance > worst:
            worst, index = distance, i
    if worst <= tolerance:
        return [points[0], points[-1]]
    return _simplify(points[:index + 1], tolerance)[:-1] + _simplify(points[index:], tolerance)


def cutter_from_segments(segments, upside_down: bool = False, flip_side: bool = False) -> CutterDrawing:
    xs = [p[0] for s in segments for p in s]
    ys = [p[1] for s in segments for p in s]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    height = y1 - y0
    if height < 0.5 or x1 - x0 < 0.1:
        raise CutterDxfError(tr("The drawing is too small to be a cutter (it must be drawn in mm, from the side)."))
    if upside_down:
        segments = [((a[0], y0 + y1 - a[1]), (b[0], y0 + y1 - b[1])) for a, b in segments]
    count = max(20, min(4000, int(height / SAMPLE)))
    heights = [y0 + height * k / count for k in range(count + 1)]
    spans = []
    for y in heights:
        crossing = _widths(segments, y)
        spans.append((min(crossing), max(crossing)) if crossing else None)
    middle = (x0 + x1) / 2
    symmetric = all(span is None or abs((span[0] + span[1]) / 2 - middle) < max(0.05, 0.01 * (x1 - x0))
                    for span in spans)
    warnings = []
    if symmetric:
        axis, sign = middle, 1.0
    else:
        def along(x: float) -> float:          # how much of the height a vertical line at x covers
            return sum(abs(b[1] - a[1]) for a, b in segments if abs(a[0] - x) < 1e-3 and abs(b[0] - x) < 1e-3)
        left_axis = along(x0) >= along(x1)
        if flip_side:
            left_axis = not left_axis
        axis, sign = (x0, 1.0) if left_axis else (x1, -1.0)
        warnings.append(tr("Half a cutter: its axis is the line at its {side}.",
                           side=tr("left") if left_axis else tr("right")))
    radii = []
    for y, span in zip(heights, spans):
        if span is None:
            radii.append(None)
            continue
        reach = (span[1] - axis) if sign > 0 else (axis - span[0])
        radii.append(max(0.0, reach))
    known = [r for r in radii if r is not None]
    if not known:
        raise CutterDxfError(tr("No outline of a cutter was found in the drawing."))
    radii = [r if r is not None else 0.0 for r in radii]
    hs = [y - y0 for y in heights]
    # the shank: a straight part at the top, at least 3 mm long, above a part of another width (the cutter)
    top = radii[-1]
    end = len(radii) - 1
    while end > 0 and abs(radii[end - 1] - top) < 0.05:
        end -= 1
    shank, cut_end = 0.0, len(radii) - 1
    widest = max(radii[:end], default=top)
    if end > 0 and hs[-1] - hs[end] > 3.0 and abs(widest - top) > 0.3:
        shank, cut_end = 2 * top, end - 1
    points = [(round(radii[k], 4), round(hs[k], 4)) for k in range(cut_end + 1)]
    edge = _simplify(points, SIMPLIFY)
    diameter = 2 * max(r for r, _ in edge)
    drawing = CutterDrawing(edge, round(diameter, 3), round(edge[-1][1], 3), round(shank, 3),
                            round(2 * edge[0][0], 3), round(height, 3), warnings=warnings)
    _classify(drawing)
    return drawing


def _classify(drawing: CutterDrawing) -> None:
    """A flat end mill, a V cutter or a ball nose when the edge is one; else a profile cutter."""
    edge = drawing.edge
    radius = drawing.diameter / 2
    first = [p for p in edge if p[1] <= 0.02]
    if first and max(r for r, _ in first) >= 0.9 * radius and all(abs(r - radius) < 0.05 for r, h in edge if h > 0.02):
        drawing.kind = "endmill"
        return
    if edge[0][0] < 0.1:
        rising = [p for p in edge if p[0] < radius - 0.05] + [next(p for p in edge if p[0] >= radius - 0.05)]
        r_end, h_end = rising[-1]
        if h_end > 0.1 and all(abs(r - r_end * h / h_end) < 0.05 for r, h in rising):
            drawing.kind, drawing.angle = "vbit", round(4 * math.degrees(math.atan(r_end / h_end))) / 2
            return
        if all(abs(math.hypot(r, radius - h) - radius) < 0.05 for r, h in edge if h <= radius + 1e-6) and \
                edge[-1][1] >= radius - 0.05:
            drawing.kind = "ballnose"


def read_cutter(path: Path, upside_down: bool = False, flip_side: bool = False) -> CutterDrawing:
    """The cutter drawn in a DXF file (``CutterDxfError`` with the reason when it cannot be read)."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise CutterDxfError(tr("The DXF file cannot be read: {error}", error=str(exc))) from None
    segments, warnings = read_segments(text)
    drawing = cutter_from_segments(segments, upside_down, flip_side)
    drawing.warnings = warnings + drawing.warnings
    return drawing


def as_tool(drawing: CutterDrawing, number: int, name: str):
    """The drawing as a tool of the machine profile (starting speeds and feeds: check them)."""
    from mobilya.services.machining import Tool
    step = round(min(6.0, max(1.0, drawing.length / 2)), 1)
    if drawing.kind == "endmill":
        return Tool(number, "endmill", drawing.diameter, 18000, 4000.0, 800.0, step, name=name,
                    length=drawing.length, shank=drawing.shank)
    if drawing.kind == "vbit":
        return Tool(number, "vbit", drawing.diameter, 18000, 4000.0, 1000.0, step, drawing.angle, name=name,
                    length=drawing.length, shank=drawing.shank)
    if drawing.kind == "ballnose":
        return Tool(number, "ballnose", drawing.diameter, 18000, 3000.0, 800.0, step, name=name,
                    length=drawing.length, shank=drawing.shank)
    return Tool(number, "profile", drawing.diameter, 16000, 3000.0, 800.0, step, name=name, tip=drawing.tip,
                length=drawing.length, shank=drawing.shank, profile=tuple(tuple(p) for p in drawing.edge))


def cutter_dxf(tool) -> str:
    """A tool's side view as a DXF (R12, mm): the whole silhouette, its axis on x = 0, the tip at y = 0; reads back
    as the same cutter (to share a profile cutter, or to draw one from a usual one)."""
    from mobilya.services.cutters import silhouette
    right = silhouette(tool)
    outline = [(-r, h) for r, h in reversed(right)] + [(r, h) for r, h in right]
    entities = []
    for (ax, ay), (bx, by) in zip(outline, outline[1:] + outline[:1]):
        if math.dist((ax, ay), (bx, by)) < 1e-9:
            continue
        entities += ["0", "LINE", "8", "CUTTER", "10", f"{ax:.4f}", "20", f"{ay:.4f}", "30", "0",
                     "11", f"{bx:.4f}", "21", f"{by:.4f}", "31", "0"]
    head = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4", "0", "ENDSEC"]
    return "\n".join(head + ["0", "SECTION", "2", "ENTITIES"] + entities + ["0", "ENDSEC", "0", "EOF"]) + "\n"


__all__ = ["CutterDrawing", "CutterDxfError", "as_tool", "cutter_dxf", "cutter_from_segments", "read_cutter",
           "read_segments"]
