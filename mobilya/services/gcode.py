"""RS-274 G-code for small 3-axis routers (stage E3), one program per large panel face.

What is written:
- a header comment with the part, the machine profile, the tools and a prominent dry-run warning;
- drilling with a drill of the hole's size (canned cycle G81, or G83 with pecks for holes deeper
  than three diameters); holes without a matching drill are milled with an endmill (circles);
  counterbores are milled; pocket screws are left for the jig;
- grooves, worktop cut-outs and bolt pockets milled with the tool radius taken into account (the
  tool centre stays inside the shape; where a groove runs out at a panel edge the path reaches
  the edge), in passes no deeper than the tool's step-down;
- optionally the outline cut through at the saw size (edge band thickness subtracted), the tool
  outside the panel, with holding tabs on the last passes.

Dialects: "grbl" (GRBL 1.1: canned cycles written out as G0/G1 moves, tool changes as M0 pauses),
"linuxcnc" (LinuxCNC / Mach3-style: G81/G83 with G98, ``T M6`` + ``G43 H``) and, E++, "fanuc"
(ISO 6983 as FANUC-style controls read it: the program between ``%`` lines with an ``O`` number,
every number with a decimal point, ``T M06`` then ``G0 G43 Z… H…``, dwell ``G4 P`` in
milliseconds, G81/G83 with G98; see ``FANUC_SOURCES``). Every rapid move over the panel happens at
or above the safe height; Z0 is the panel top (or the table).

``simulate`` parses a program back into straight and arc moves (canned cycles expanded as
LinuxCNC runs them) and ``validate`` checks it against the face: no move outside the panel except
the outline cut and, November 2026, a milled hole that opens into the panel's end on purpose (a Lamello
Cabineo pocket) inside its own circle, no depth beyond the thickness except through holes and cut-outs, no rapid move
below the safe height except straight back into a hole already drilled. Pure Python.
"""
from dataclasses import dataclass, field, replace
import math
import re

from mobilya.i18n import tr
from mobilya.services.machining import CANNED_CYCLES, Area, Bore, FaceJob, MachineProfile, Placement, Tool

LINE_LIMIT = 70                 # GRBL reads at most 80 characters per line
PECK_RATIO = 3.0                # holes deeper than 3 × the diameter are pecked
STEPOVER = 0.45                 # of the endmill diameter between milling passes
DRILL_TOLERANCE = 0.05
# E++ "fanuc" dialect: what it follows (the generic ISO / FANUC word format; no vendor macro, no cycle but G81/G83).
FANUC_SOURCES = (
    "ISO 6983-1:2009, Numerical control of machines - Program format and definitions of address words",
    "FANUC Series 0i-MODEL F Operator's Manual (B-64604EN): G81/G83, G98, G04 P (ms), G43 H, decimal point input",
    "P. Smid, CNC Programming Handbook, 3rd ed., Industrial Press 2008: program structure, % and O numbers",
)
FANUC_PROGRAM = "O0001"          # the program number; export_cnc numbers the programs of a folder O1001, O1002…
_ASCII = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ—–×Ø·", "cgiosuaiuCGIOSUAIU--xD.")


def ascii_comment(text: str) -> str:
    text = text.translate(_ASCII)
    return re.sub(r"[^ -~]", "?", text).replace("(", "[").replace(")", "]")


class GcodeError(ValueError):
    """The face cannot be machined with this profile (e.g. no tool fits)."""


@dataclass
class Program:
    text: str
    warnings: list[str] = field(default_factory=list)
    tools: list[int] = field(default_factory=list)
    loads: int = 0                   # E+: tool loads in the program (the first one included)
    naive_loads: int = 0             # ... had every operation been done in the order of the drawing


class _Writer:
    def __init__(self, job: FaceJob, profile: MachineProfile):
        self.job, self.profile = job, profile
        self.place = Placement.of(job, profile)
        self.inch = profile.units == "inch"
        self.lines: list[str] = []
        self.tool: Tool | None = None
        self.at_safe = True
        self.surface = job.thickness if profile.z_zero == "table" else 0.0
        self.factor = profile.feed_factor(job.material)
        self.xy = (0.0, 0.0)             # E+: where the tool is (for the shortest next hole)
        self.loads = 0
        self.fanuc = profile.dialect == "fanuc"

    # -------------------------------------------------------------- formatting
    def n(self, value: float) -> str:
        value = value / 25.4 if self.inch else value
        text = f"{value:.4f}" if self.inch else f"{value:.3f}"
        text = text.rstrip("0").rstrip(".")
        text = "0" if text in ("-0", "") else text
        # FANUC-style controls read "X100" as 100 least increments (0.1 mm): always a decimal point there.
        return text + "." if self.fanuc and "." not in text else text

    def plain(self, value: float) -> str:
        """A number for a comment: as ``n`` but without the FANUC decimal point."""
        text = self.n(value)
        return text[:-1] if text.endswith(".") else text

    def feed(self, value: float) -> str:
        value = value * self.factor
        return self.n(value) if not self.inch else f"{value / 25.4:.1f}"

    def emit(self, text: str) -> None:
        self.lines.append(text)

    def comment(self, text: str) -> None:
        words = ascii_comment(text).split()
        line = ""
        for word in words:
            if len(line) + len(word) + 3 > LINE_LIMIT:
                self.emit(f"({line})")
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            self.emit(f"({line})")

    def z(self, depth: float) -> float:
        """Machine Z of a depth below the panel top (positive down)."""
        return self.surface - depth

    @property
    def safe(self) -> float:
        return self.surface + self.profile.safe_z

    # -------------------------------------------------------------- moves (machine mm)
    def rapid_xy(self, x: float, y: float) -> None:
        if not self.at_safe:
            self.emit(f"G0 Z{self.n(self.safe)}")
            self.at_safe = True
        self.emit(f"G0 X{self.n(x)} Y{self.n(y)}")
        self.xy = (x, y)

    def retract(self) -> None:
        self.emit(f"G0 Z{self.n(self.safe)}")
        self.at_safe = True

    def plunge(self, z: float) -> None:
        self.emit(f"G1 Z{self.n(z)} F{self.feed(self.tool.plunge)}")
        self.at_safe = False

    def cut(self, x: float, y: float) -> None:
        self.emit(f"G1 X{self.n(x)} Y{self.n(y)} F{self.feed(self.tool.feed)}")
        self.xy = (x, y)

    def to(self, x: float, y: float, z: float | None = None) -> None:
        """A straight cutting move, with Z when it changes (a V cutter lifted out of a corner)."""
        lift = f" Z{self.n(z)}" if z is not None else ""
        self.emit(f"G1 X{self.n(x)} Y{self.n(y)}{lift} F{self.feed(self.tool.feed)}")
        self.xy = (x, y)

    def arc(self, x: float, y: float, cx: float, cy: float, anticlockwise: bool) -> None:
        """An arc in the XY plane to (x, y) about the centre (cx, cy)."""
        self.emit(f"{'G3' if anticlockwise else 'G2'} X{self.n(x)} Y{self.n(y)} I{self.n(cx - self.xy[0])} "
                  f"J{self.n(cy - self.xy[1])} F{self.feed(self.tool.feed)}")
        self.xy = (x, y)

    def circle(self, cx: float, cy: float, radius: float) -> None:
        """Full counter-clockwise circle starting and ending at (cx + r, cy)."""
        self.emit(f"G3 X{self.n(cx + radius)} Y{self.n(cy)} I{self.n(-radius)} J{self.n(0)} F{self.feed(self.tool.feed)}")

    # -------------------------------------------------------------- program frame
    def start(self) -> None:
        """FANUC: the tape start and the program number come before everything else."""
        if self.fanuc:
            self.emit("%")
            self.emit(FANUC_PROGRAM)

    def begin(self) -> None:
        """Units, absolute coordinates, feed per minute, XY plane, then up to the safe height."""
        self.emit("G21" if not self.inch else "G20")
        self.emit("G90 G94 G17")
        if self.fanuc:
            self.emit("G40 G49 G80")             # a FANUC safe start: no cutter or length offset, no cycle
        self.emit(f"G0 Z{self.n(self.safe)}")

    def finish(self) -> None:
        self.retract()
        self.emit("M5")
        self.emit("M30")
        if self.fanuc:
            self.emit("%")

    def warn(self, warnings: list[str]) -> None:
        """The warnings into the header, after its first lines."""
        at = 7 if self.fanuc else 5
        for warning in warnings:
            self.lines.insert(at, f"({ascii_comment('WARNING: ' + warning)[:LINE_LIMIT]})")

    # -------------------------------------------------------------- tools
    def use(self, tool: Tool) -> None:
        if self.tool == tool:
            return
        if self.tool is not None:
            self.retract()
            self.emit("M5")
        self.comment(f"TOOL {tool.label}")
        if self.profile.dialect == "linuxcnc":
            self.emit(f"T{tool.number} M6")
            self.emit(f"G43 H{tool.number}")
        elif self.fanuc:
            self.emit(f"T{tool.number} M06")
            self.emit(f"G0 G43 Z{self.n(self.safe)} H{tool.number}")     # FANUC applies G43 with a Z move
        else:
            self.comment(f"Change to {tool.label}, set Z0 again if the tools are not length-matched, then resume")
            self.emit("M0")
        self.emit(f"M3 S{tool.rpm}")
        # LinuxCNC and GRBL: G4 P in seconds; FANUC: P in milliseconds, without a decimal point.
        self.emit(f"G4 P{round(self.profile.dwell * 1000)}" if self.fanuc else f"G4 P{self.profile.dwell:g}")
        self.tool = tool
        self.loads += 1
        self.retract()


def _depth_steps(total: float, step: float) -> list[float]:
    count = max(1, math.ceil(total / step - 1e-9))
    return [round(total * (i + 1) / count, 4) for i in range(count)]


def _drill_for(profile: MachineProfile, diameter: float) -> Tool | None:
    for tool in profile.tools:
        if tool.kind == "drill" and abs(tool.diameter - diameter) <= DRILL_TOLERANCE:
            return tool
    return None


def _endmill_for(profile: MachineProfile, width: float) -> Tool | None:
    """The largest endmill not wider than ``width``."""
    fitting = [t for t in profile.tools if t.kind == "endmill" and t.diameter <= width + 1e-9]
    return max(fitting, key=lambda t: t.diameter) if fitting else None


def _snake(points: list) -> list:
    """Rows of holes in a snake order (the order before E+)."""
    rows: dict[float, list] = {}
    for item in points:
        rows.setdefault(round(item[1], 0), []).append(item)
    ordered = []
    for index, key in enumerate(sorted(rows)):
        ordered += sorted(rows[key], key=lambda p: p[0], reverse=bool(index % 2))
    return ordered


def travel(points: list, start: tuple[float, float] = (0.0, 0.0)) -> float:
    """Length of the rapid moves from ``start`` through the points in this order (mm)."""
    total, here = 0.0, start
    for item in points:
        total += math.dist(here, item[:2])
        here = item[:2]
    return total


TWO_OPT_LIMIT = 400              # holes per tool above which only the nearest-neighbour order is used


def short_path(points: list, start: tuple[float, float] = (0.0, 0.0)) -> list:
    """E+: a short visiting order: nearest neighbour from ``start``, improved by 2-opt.

    Deterministic; the snake order is kept when it is not longer (rows of holes stay rows).
    """
    snake = _snake(points)
    if len(points) < 3:
        return snake
    left = list(points)
    order, here = [], start
    while left:
        index = min(range(len(left)), key=lambda i: (math.dist(here, left[i][:2]), left[i][1], left[i][0]))
        here = left[index][:2]
        order.append(left.pop(index))
    if len(order) <= TWO_OPT_LIMIT:
        improved = True
        while improved:
            improved = False
            for i in range(len(order) - 1):
                a = order[i - 1][:2] if i else start
                b = order[i][:2]
                for j in range(i + 1, len(order)):
                    c = order[j][:2]
                    d = order[j + 1][:2] if j + 1 < len(order) else None
                    before = math.dist(a, b) + (math.dist(c, d) if d else 0.0)
                    after = math.dist(a, c) + (math.dist(b, d) if d else 0.0)
                    if after < before - 1e-6:
                        order[i:j + 1] = reversed(order[i:j + 1])
                        b = order[i][:2]
                        improved = True
    return snake if travel(snake, start) <= travel(order, start) + 1e-6 else order


def _order(points: list, start: tuple[float, float] = (0.0, 0.0)) -> list:
    return short_path(points, start)


def tool_sequence(numbers, tools: dict, last: int | None = None) -> list[int]:
    """E+: each tool once: drills first (by number), then the endmills, ``last`` (the outline tool) at the end,
    so the outline needs no further tool change."""
    return sorted(set(numbers), key=lambda n: (tools[n].kind != "drill", n == last, n))


def naive_loads(sequence: list[int]) -> int:
    """Tool loads when the operations are done in the given order (a load whenever the tool differs)."""
    return sum(1 for i, number in enumerate(sequence) if i == 0 or number != sequence[i - 1])


def machine_time(moves: list, profile: MachineProfile, loads: int) -> float:
    """E+: an estimate in seconds: feed moves at their feed, rapid moves at the profile's rapid rate, a
    dwell per spindle start and the profile's time per tool change."""
    seconds = 0.0
    for move in moves:
        length = 0.0
        points = move.points()
        for a, b in zip(points, points[1:]):
            length += math.dist(a, b)
        rate = profile.rapid_feed if move.kind == "rapid" or move.feed <= 0 else move.feed
        seconds += length / rate * 60
    return seconds + loads * (profile.tool_change_time + profile.dwell)


# ------------------------------------------------------------------------------------------ operations
def _drill(w: _Writer, tool: Tool, holes: list[tuple[float, float, float, bool]]) -> None:
    """holes: (x, y, depth, through) in machine coordinates."""
    peck = tool.stepdown or 0.0
    deep = [h for h in holes if h[2] > PECK_RATIO * tool.diameter and peck > 0]
    w.comment(f"MOBILYA OP DRILL D{tool.diameter:g} {len(holes)} holes" +
              (" THROUGH" if any(h[3] for h in holes) else ""))
    if w.profile.dialect in CANNED_CYCLES:
        w.emit("G98")
        for x, y, depth, _ in _order(holes, w.xy):
            if (x, y, depth, _) in deep:
                w.emit(f"G83 X{w.n(x)} Y{w.n(y)} Z{w.n(w.z(depth))} R{w.n(w.safe)} Q{w.n(peck)} "
                       f"F{w.feed(tool.plunge)}")
            else:
                w.emit(f"G81 X{w.n(x)} Y{w.n(y)} Z{w.n(w.z(depth))} R{w.n(w.safe)} F{w.feed(tool.plunge)}")
            w.xy = (x, y)
        w.emit("G80")
        w.at_safe = True
        return
    for x, y, depth, through in _order(holes, w.xy):    # GRBL has no canned cycles: G81/G83 written out
        w.rapid_xy(x, y)
        if (x, y, depth, through) in deep:
            reached = 0.0
            while reached < depth - 1e-9:
                target = min(depth, reached + peck)
                if reached:
                    w.emit(f"G0 Z{w.n(w.z(reached))}")
                w.plunge(w.z(target))
                w.retract()
                reached = target
        else:
            w.plunge(w.z(depth))
            w.retract()


def _bore(w: _Writer, tool: Tool, holes: list[tuple[float, float, float, float, bool, str]]) -> None:
    """Round holes and pockets milled with an endmill: (x, y, diameter, depth, through, name)."""
    for x, y, diameter, depth, through, name in _order(holes, w.xy):
        w.comment(f"MOBILYA OP BORE D{diameter:g} {name}" + (" THROUGH" if through else ""))
        reach = diameter / 2 - tool.diameter / 2
        rings = [] if reach < 0.01 else [min(reach, k * tool.diameter * STEPOVER)
                                         for k in range(1, math.ceil(reach / (tool.diameter * STEPOVER)) + 1)]
        w.rapid_xy(x, y)
        for layer in _depth_steps(depth, tool.stepdown):
            w.plunge(w.z(layer))
            for radius in rings:
                w.cut(x + radius, y)
                w.circle(x, y, radius)
            if rings:
                w.cut(x, y)
        w.retract()


def _area_path(w: _Writer, area: tuple[float, float, float, float], tool: Tool,
               edges: tuple[bool, bool, bool, bool]) -> list[list[tuple[float, float]]]:
    """Zig-zag passes clearing a rectangle (machine coordinates), the tool radius inside its outline.

    ``edges`` (left, bottom, right, top) mark sides on the panel edge, where the path reaches the edge.
    """
    x0, y0, x1, y1 = area
    r = tool.diameter / 2
    left = x0 if edges[0] else x0 + r
    right = x1 if edges[2] else x1 - r
    bottom = y0 if edges[1] else y0 + r
    top = y1 if edges[3] else y1 - r
    if right < left - 1e-6 or top < bottom - 1e-6:
        raise GcodeError("narrow")
    along_x = (x1 - x0) >= (y1 - y0)
    step = tool.diameter * STEPOVER
    low, high = (bottom, top) if along_x else (left, right)
    count = max(1, math.ceil((high - low) / step - 1e-9)) if high - low > 1e-6 else 0
    offsets = [low + (high - low) * i / count for i in range(count + 1)] if count else [low]
    passes = []
    for index, offset in enumerate(offsets):
        if along_x:
            a, b = (left, offset), (right, offset)
        else:
            a, b = (offset, bottom), (offset, top)
        passes.append([a, b] if index % 2 == 0 else [b, a])
    # The first and last pass lie on the boundary and the steps between passes run along the other two
    # sides, so the zig-zag alone clears the whole rectangle.
    return passes


def _turned_paths(w: _Writer, area: Area, tool: Tool, edges: tuple[bool, bool, bool, bool]
                  ) -> list[list[tuple[float, float]]]:
    """K+: the zig-zag of a turned rectangle (a mitre's bolt channel), worked out in its own frame and turned
    onto the face, then into machine coordinates."""
    cx, cy = (area.x0 + area.x1) / 2, (area.y0 + area.y1) / 2
    a = math.radians(area.angle)
    local = _area_path(w, (area.x0, area.y0, area.x1, area.y1), tool, edges)

    def turn(point: tuple[float, float]) -> tuple[float, float]:
        dx, dy = point[0] - cx, point[1] - cy
        return w.place.point(cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a))
    return [[turn(p) for p in path] for path in local]


def turned_edges(job: FaceJob, area: Area) -> tuple[bool, bool, bool, bool]:
    """Which sides (left, bottom, right, top, in the area's own frame) of a turned area lie on the face's outline."""
    corners = area.corners()
    outline = list(job.outline) or [(0.0, 0.0), (job.width, 0.0), (job.width, job.height), (0.0, job.height)]
    sides = [(corners[3], corners[0]), (corners[0], corners[1]), (corners[1], corners[2]), (corners[2], corners[3])]

    def on_outline(point: tuple[float, float]) -> bool:
        for i, s in enumerate(outline):
            e = outline[(i + 1) % len(outline)]
            length = math.dist(s, e)
            if length < 1e-9:
                continue
            t = ((point[0] - s[0]) * (e[0] - s[0]) + (point[1] - s[1]) * (e[1] - s[1])) / length ** 2
            if -1e-6 <= t <= 1 + 1e-6 and abs((point[0] - s[0]) * (e[1] - s[1]) -
                                              (point[1] - s[1]) * (e[0] - s[0])) / length < 0.05:
                return True
        return False
    return tuple(on_outline(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)) for p, q in sides)


def _mill_area(w: _Writer, tool: Tool, area: Area, rect: tuple[float, float, float, float],
               edges: tuple[bool, bool, bool, bool], depth: float) -> None:
    w.comment(f"MOBILYA OP {area.kind.upper()} {area.name} W{area.width:g} Z{area.depth:g}" +
              (" THROUGH" if area.through else ""))
    paths = _turned_paths(w, area, tool, edges) if area.angle else _area_path(w, rect, tool, edges)
    for layer in _depth_steps(depth, tool.stepdown):
        start = paths[0][0]
        w.rapid_xy(*start)
        w.plunge(w.z(layer))
        for path in paths:
            w.cut(*path[0])
            for point in path[1:]:
                w.cut(*point)
        w.retract()


def _cutout(w: _Writer, tool: Tool, area: Area, rect: tuple[float, float, float, float], depth: float,
            part: str = "") -> None:
    """A through cut-out: the tool runs inside the outline (corners keep the tool radius). E++ ``part``: the board's
    ID when the cut-out comes late because parts lie in its drop (sheet programs)."""
    tag = f" PART {part}" if part else ""
    w.comment(f"MOBILYA OP CUTOUT{tag} {area.name} {rect[2] - rect[0]:g}x{rect[3] - rect[1]:g} THROUGH")
    w.comment("Corners keep the tool radius; the inner piece falls free on the last pass: hold it.")
    r = tool.diameter / 2
    x0, y0, x1, y1 = rect[0] + r, rect[1] + r, rect[2] - r, rect[3] - r
    loop = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]      # counter-clockwise inside a hole
    if area.curved:
        _oval_cutout(w, tool, area, rect, depth)
        return
    for layer in _depth_steps(depth, tool.stepdown):
        w.rapid_xy(x0, y0)
        w.plunge(w.z(layer))
        for point in loop[1:]:
            w.cut(*point)
        w.retract()


def _oval_cutout(w: _Writer, tool: Tool, area: Area, rect: tuple[float, float, float, float], depth: float) -> None:
    """November 2026: a round cut-out as full circles (G3) of its radius less the tool's; an elliptic one along the
    path the tool's centre takes inside the ellipse, in straight moves never more than 0.02 mm off it; both
    counter-clockwise (in machine coordinates, ``rect`` placed), the tool inside the hole."""
    from mobilya.domain.cabinet import ellipse_points
    r = tool.diameter / 2
    cx, cy, rx, ry = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2, (rect[2] - rect[0]) / 2, (rect[3] - rect[1]) / 2
    if min(rx, ry) <= r + 1e-6:
        raise GcodeError(tr("The tool is wider than the cut-out."))
    if area.shape == "round" or abs(rx - ry) < 1e-6:
        radius = (rx + ry) / 2 - r
        for layer in _depth_steps(depth, tool.stepdown):
            w.rapid_xy(cx + radius, cy)
            w.plunge(w.z(layer))
            w.circle(cx, cy, radius)
            w.retract()
        return
    loop = ellipse_points(cx, cy, rx, ry, r, 0.02)
    loop.append(loop[0])
    for layer in _depth_steps(depth, tool.stepdown):
        w.rapid_xy(*loop[0])
        w.plunge(w.z(layer))
        for point in loop[1:]:
            w.cut(*point)
        w.retract()


def _design(w: _Writer, design) -> None:
    """November 2026: one cut of a Formniture door design (``services.design_cnc``): every stroke at its depths,
    arcs as G2/G3 (their turn reversed when the profile mirrors the face)."""
    from formniture.domain.paths import arc_of
    for stroke in design.strokes:
        w.comment(f"MOBILYA OP {stroke.op}{' THROUGH' if stroke.through else ''} {design.name} "
                  f"Z{stroke.points[0][2]:g}")
        u, v, depth, _ = stroke.points[0]
        w.rapid_xy(*w.place.point(u, v))
        w.plunge(w.z(depth))
        for (u0, v0, d0, bulge), (u1, v1, d1, _) in zip(stroke.points, stroke.points[1:]):
            x, y = w.place.point(u1, v1)
            chord = math.dist((u0, v0), (u1, v1))
            if chord < 0.005 and abs(d1 - d0) < 1e-9:
                continue                        # nothing to move (a ring's vanishing piece)
            if abs(bulge) > 1e-9 and chord > 0.05:  # a shorter arc is written straight (its ends round together)
                centre = w.place.point(*arc_of((u0, v0), (u1, v1), bulge)[0])
                w.arc(x, y, centre[0], centre[1], (bulge > 0) != w.place.mirror)
            else:
                w.to(x, y, w.z(d1) if abs(d1 - d0) > 1e-9 else None)
        w.retract()


def _contour(w: _Writer, tool: Tool) -> None:
    """The outline at the saw size (band thickness subtracted), cut through with holding tabs."""
    job, profile = w.job, w.profile
    left, bottom, right, top = w.place.sides(job.band)
    x0, y0, x1, y1 = w.place.panel
    x0, y0, x1, y1 = x0 + left, y0 + bottom, x1 - right, y1 - top
    r = tool.diameter / 2
    corners = [(x0 - r, y0 - r), (x0 - r, y1 + r), (x1 + r, y1 + r), (x1 + r, y0 - r), (x0 - r, y0 - r)]  # clockwise
    if job.outline:      # K+: a mitred worktop or a board's own shape: its outline, the tool outside it
        corners = _outside(list(w.place.point(u, v) for u, v in job.outline), r)
    depth = job.thickness + profile.overcut
    tab_top = job.thickness - profile.tab_height
    tab_length = profile.tab_width + tool.diameter
    w.comment(f"MOBILYA OP CONTOUR saw size {x1 - x0:g}x{y1 - y0:g} THROUGH, tabs {profile.tab_height:g} mm high")
    for layer in _depth_steps(depth, tool.stepdown):
        w.rapid_xy(*corners[0])
        w.plunge(w.z(layer))
        tabs = profile.tab_height > 0 and layer > tab_top + 1e-9
        for start, end in zip(corners, corners[1:]):
            if not tabs:
                w.cut(*end)
                continue
            length = math.dist(start, end)
            count = 1 if length < 500 else 2
            centres = [length * (i + 1) / (count + 1) for i in range(count)]
            if length < tab_length * 3:
                centres = []

            def at(distance: float) -> tuple[float, float]:
                t = distance / length
                return start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t
            for centre in centres:
                w.cut(*at(centre - tab_length / 2))
                w.emit(f"G1 Z{w.n(w.z(tab_top))} F{w.feed(tool.plunge)}")
                w.cut(*at(centre + tab_length / 2))
                w.emit(f"G1 Z{w.n(w.z(layer))} F{w.feed(tool.plunge)}")
            w.cut(*end)
        w.retract()


def _outside(points: list[tuple[float, float]], r: float) -> list[tuple[float, float]]:
    """K+: the tool path round an outline, the tool radius outside it: along every edge, round every outer corner
    on an arc (short straight steps) so the tool never cuts into the part or far past a sharp corner. November 2026:
    an inner corner (a notch, a hollow edge: a board's own shape) is met where the two edges' paths cross, and a
    corner or a hollow too tight for the tool is refused (``GcodeError``) instead of cut into. Clockwise and closed."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
    if area > 0:                       # anticlockwise: turn it round, the contour runs clockwise
        points = points[::-1]
    normals = []
    for i, start in enumerate(points):
        end = points[(i + 1) % len(points)]
        length = math.dist(start, end)
        normals.append((-(end[1] - start[1]) / length, (end[0] - start[0]) / length))   # outside a clockwise edge
    path = []
    for i, corner in enumerate(points):
        before, after = normals[i - 1], normals[i]
        a0, a1 = math.atan2(before[1], before[0]), math.atan2(after[1], after[0])
        sweep = (a0 - a1) % (2 * math.pi)          # clockwise round the corner
        if sweep > math.pi:
            sweep -= 2 * math.pi
        if sweep < -1e-9:                           # an inner corner: where the two edges' paths meet
            k = r / max(1e-9, 1 + before[0] * after[0] + before[1] * after[1])
            path.append((corner[0] + (before[0] + after[0]) * k, corner[1] + (before[1] + after[1]) * k))
            continue
        steps = max(1, math.ceil(abs(sweep) / math.radians(5)))
        for k in range(steps + 1):
            a = a0 - sweep * k / steps
            path.append((corner[0] + r * math.cos(a), corner[1] + r * math.sin(a)))
    if any(_gouges(points, path, r)):
        raise GcodeError(tr("The outline has an inner corner or a hollow tighter than the {diameter} mm endmill; "
                            "cut it with a smaller endmill or on the saw.", diameter=f"{2 * r:g}"))
    return path + path[:1]


def _gouges(points: list[tuple[float, float]], path: list[tuple[float, float]], r: float):
    """The tool positions (corners and middles of the path) nearer the outline than the tool's radius."""
    edges = [(points[i], points[(i + 1) % len(points)]) for i in range(len(points))]

    def near(p: tuple[float, float]) -> float:
        best = math.inf
        for a, b in edges:
            dx, dy = b[0] - a[0], b[1] - a[1]
            span = dx * dx + dy * dy
            t = 0.0 if span < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / span))
            best = min(best, math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t))
        return best
    for i, p in enumerate(path):
        q = path[(i + 1) % len(path)]
        for point in (p, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)):
            if near(point) < r - 0.01:
                yield point


# ------------------------------------------------------------------------------------------ program
def generate(job: FaceJob, profile: MachineProfile) -> Program:
    """The G-code of one large face. Raises GcodeError for an edge face (needs a horizontal drill)."""
    if not job.main:
        raise GcodeError(tr("Edge holes need a horizontal drilling unit or a vertical fixture; no G-code for "
                            "{face}.", face=job.title))
    for tool in profile.tools:          # F07: a profile built in code skips its check; never write "Fnan"
        if not all(math.isfinite(v) for v in (tool.diameter, tool.rpm, tool.feed, tool.plunge, tool.stepdown)):
            raise GcodeError(tr("Machine profile: tool T{number} needs a diameter, speed and feeds.",
                                number=tool.number))
    w = _Writer(job, profile)
    warnings: list[str] = []
    drills: dict[int, list] = {}
    bores: dict[int, list] = {}
    tools: dict[int, Tool] = {t.number: t for t in profile.tools}
    natural: list[int] = []                               # E+: the tool of every operation in drawing order
    for bore in job.bores:
        if bore.angled is not None:
            continue                                      # pocket screws: drilled with a jig
        x, y = w.place.point(bore.x, bore.y)
        depth = job.thickness + profile.overcut if bore.through else bore.depth
        drill = _drill_for(profile, bore.diameter) if bore.kind == "drill" else None
        if drill is not None:
            drills.setdefault(drill.number, []).append((x, y, depth, bore.through))
            natural.append(drill.number)
        else:
            mill = _endmill_for(profile, bore.diameter)
            if mill is None:
                warnings.append(tr("No drill or endmill for Ø{diameter} mm: {count} hole(s) left out.",
                                   diameter=f"{bore.diameter:g}", count=1))
            else:
                bores.setdefault(mill.number, []).append((x, y, bore.diameter, depth, bore.through, bore.name))
                natural.append(mill.number)
        if bore.counter_diameter and bore.counter_depth:
            mill = _endmill_for(profile, bore.counter_diameter)
            if mill is None:
                warnings.append(tr("No endmill for the Ø{diameter} mm countersink; countersink by hand.",
                                   diameter=f"{bore.counter_diameter:g}"))
            else:
                bores.setdefault(mill.number, []).append((x, y, bore.counter_diameter, bore.counter_depth, False,
                                                          tr("countersink")))
                natural.append(mill.number)
    angled = sum(1 for b in job.bores if b.angled is not None)
    panel = w.place.panel
    areas = []
    for area in job.areas:
        rect = w.place.rect(area.x0, area.y0, area.x1, area.y1)
        edges = turned_edges(job, area) if area.angle else tuple(abs(a - b) < 1e-6 for a, b in zip(rect, panel))
        tool = _endmill_for(profile, area.mill_width)
        if tool is None:
            warnings.append(tr("No endmill fits the {width} mm {name}; it was left out.", width=f"{area.width:g}",
                               name=area.name))
            continue
        areas.append((tool, area, rect, edges))
        natural.append(tool.number)
    from mobilya.services.design_cnc import design_jobs, edge_jobs
    designs, design_warnings = design_jobs(job, profile)        # November 2026: Formniture door designs
    edges, unmilled = edge_jobs(job, profile)                   # ... and edge profiles with the library's cutters
    designs = [d for d in designs + edges if d.strokes]
    warnings += design_warnings
    natural += [d.tool.number for d in designs]
    contour = None
    if profile.contour:
        contour = max((t for t in profile.tools if t.kind == "endmill"), key=lambda t: t.diameter, default=None)
        if contour is None:
            warnings.append(tr("The outline needs an endmill in the tool table."))
        else:
            natural.append(contour.number)

    width, height = panel[2] - panel[0], panel[3] - panel[1]
    w.start()
    w.comment(f"Freeniture G-code: {job.part_id} {job.title}".strip())
    w.comment(f"Panel {job.width:g} x {job.height:g} x {job.thickness:g} mm {job.material}")
    w.comment(f"Profile {profile.name}, {profile.dialect}, units {profile.units}, origin {profile.origin}"
              + (", mirrored" if profile.mirror else "") + (", turned" if w.place.rotate else ""))
    w.comment(f"Machine area X {w.plain(panel[0])}..{w.plain(panel[0] + width)} "
              f"Y {w.plain(panel[1])}..{w.plain(panel[1] + height)}, "
              f"Z0 = {'table' if profile.z_zero == 'table' else 'panel top'}, safe Z {w.plain(w.safe)}")
    w.comment("!!! DRY-RUN THIS PROGRAM ON YOUR MACHINE FIRST: in the air or with Z raised. "
              "Check tools, offsets, clamps and the origin before cutting. !!!")
    used = tool_sequence(set(drills) | set(bores) | {t.number for t, *_ in areas} | {d.tool.number for d in designs}
                         | ({contour.number} if contour else set()), tools, contour.number if contour else None)
    for number in sorted(used):
        tool = tools[number]
        w.comment(f"{tool.label}: S{tool.rpm} plunge {tool.plunge:g}" +
                  (f" feed {tool.feed:g} step {tool.stepdown:g}" if tool.kind != "drill" else "") + " mm/min")
    if any(d.cut.kind != "edge" for d in designs):
        w.comment("Formniture door design: the cut-out falls free on its last pass; hold the inner piece."
                  if any(d.cut.through for d in designs) else "Formniture door design.")
    if any(d.cut.kind == "edge" for d in designs):
        w.comment("Edge profiles: the edge cutter runs along the edge, its axis outside the board.")
    if angled:
        w.comment(f"{angled} pocket screw holes are drilled with a jig, not here.")
    w.begin()
    for number in used:
        tool = tools[number]
        if number in drills:
            w.use(tool)
            _drill(w, tool, drills[number])
        if number in bores:
            w.use(tool)
            _bore(w, tool, bores[number])
        for area_tool, area, rect, edges in areas:
            if area_tool.number != number:
                continue
            w.use(tool)
            depth = job.thickness + profile.overcut if area.through else area.depth
            try:
                if area.kind == "cutout":
                    _cutout(w, tool, area, rect, depth)
                else:
                    _mill_area(w, tool, area, rect, edges, depth)
            except GcodeError:
                warnings.append(tr("No endmill fits the {width} mm {name}; it was left out.", width=f"{area.width:g}",
                                   name=area.name))
        for design in designs:                  # pockets' floors first, then their walls, the openings last
            if design.tool.number == number and design.cut.kind == "floor":
                w.use(tool)
                _design(w, design)
        for design in sorted((d for d in designs if d.tool.number == number and d.cut.kind != "floor"),
                             key=lambda d: d.cut.through):
            w.use(tool)
            _design(w, design)
    if contour is not None:                 # last: the part comes free only after everything else
        w.use(contour)
        _contour(w, contour)
    w.finish()
    from mobilya.services.machining import profile_warnings
    warnings += profile_warnings(replace(job, profiles=tuple(unmilled)))   # chamfers, roundovers, coves left out
    w.warn(warnings)
    return Program("\n".join(w.lines) + "\n", warnings, sorted(used), w.loads, naive_loads(natural))


# ------------------------------------------------------------------------------------------ simulation
@dataclass(frozen=True)
class Move:
    kind: str                         # "rapid" | "feed" | "arc"
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    op: str = ""                      # the MOBILYA OP comment in force ("DRILL", "CONTOUR"…)
    through: bool = False
    centre: tuple[float, float] | None = None
    clockwise: bool = False
    spindle: bool = False
    tool: int = 0
    part: str = ""                    # E+: the part ID after "PART" in the OP comment (sheet programs)
    feed: float = 0.0                 # mm/min in force (0 for rapid moves)
    head: str = ""                    # E++: where a horizontal drill points ("X+"…), from "(MOBILYA HEAD X+)"

    def points(self, step: float = 1.0) -> list[tuple[float, float, float]]:
        """Points along the move (arcs sampled) for checks."""
        if self.kind != "arc" or self.centre is None:
            return [self.start, self.end]
        cx, cy = self.centre
        radius = math.dist(self.start[:2], self.centre)
        a0 = math.atan2(self.start[1] - cy, self.start[0] - cx)
        a1 = math.atan2(self.end[1] - cy, self.end[0] - cx)
        sweep = (a0 - a1) if self.clockwise else (a1 - a0)
        sweep %= 2 * math.pi
        if sweep < 1e-9:
            sweep = 2 * math.pi
        count = max(8, math.ceil(sweep * radius / step))
        sign = -1 if self.clockwise else 1
        angles = [a0 + sign * sweep * i / count for i in range(count + 1)]
        return [(cx + radius * math.cos(a), cy + radius * math.sin(a),
                 self.start[2] + (self.end[2] - self.start[2]) * i / count) for i, a in enumerate(angles)]


_WORD = re.compile(r"([A-Z])\s*([-+]?\d*\.?\d+)")


def simulate(text: str) -> list[Move]:
    """Moves in millimetres, as a LinuxCNC-like controller would run the program."""
    position = [0.0, 0.0, 0.0]
    scale = 1.0
    motion = 0
    op, through, part = "", False, ""
    head = ""
    spindle = False
    tool = 0
    feed = 0.0
    retract_mode = 98
    cycle: dict[str, float] = {}       # modal R, Q and Z of a canned cycle
    moves: list[Move] = []

    def add(kind: str, end: list[float], **extra) -> None:
        nonlocal position
        moves.append(Move(kind, tuple(position), tuple(end), op, through, spindle=spindle, tool=tool, part=part,
                          feed=0.0 if kind == "rapid" else feed, head=head, **extra))
        position = list(end)

    for raw in text.splitlines():
        line = raw.strip().upper()
        tag = re.search(r"\(MOBILYA OP (\w+)([^)]*)\)", raw)
        if tag:
            op, through = tag.group(1).upper(), "THROUGH" in tag.group(2).upper()
            named = re.search(r"\bPART (\S+)", tag.group(2))
            part = named.group(1) if named else ""
        turned = re.search(r"\(MOBILYA HEAD ([XY][+-])\)", raw)
        if turned:
            head = turned.group(1)
        changed = re.match(r"\s*\(TOOL T(\d+)\b", raw)     # GRBL: the tool change is this comment and M0
        if changed:
            tool = int(changed.group(1))
            head = ""                          # E++: a new tool points where its own HEAD line says
        line = re.sub(r"\(.*?\)", "", line).split(";")[0]
        words = [(letter, float(value)) for letter, value in _WORD.findall(line)]
        if not words:
            continue
        codes = {letter: value for letter, value in words if letter not in "GM"}
        gs = [value for letter, value in words if letter == "G"]
        ms = [value for letter, value in words if letter == "M"]
        for g in gs:
            if g == 20:
                scale = 25.4
            elif g == 21:
                scale = 1.0
            elif g in (98, 99):
                retract_mode = int(g)
            elif g in (0, 1, 2, 3, 80, 81, 83):
                motion = int(g)
        for m in ms:
            if m in (3, 4):
                spindle = True
            elif m in (5, 2, 30):
                spindle = False
        if "T" in codes:
            tool = int(codes["T"])
        if "F" in codes:
            feed = codes["F"] * scale
        if 4 in gs:                     # a dwell (G4 P…, or G04 X… on FANUC-style controls) never moves
            continue
        if gs and any(g in (4, 43, 17, 90, 94, 21, 20, 98, 99, 80) for g in gs) and not any(k in codes for k in "XYZ"):
            continue
        target = position[:]
        for index, axis in enumerate("XYZ"):
            if axis in codes:
                target[index] = codes[axis] * scale
        for key in "RQ":
            if key in codes:
                cycle[key] = codes[key] * scale
        if motion in (81, 83) and "Z" in codes:
            cycle["Z"] = target[2]
        if motion in (81, 83) and any(k in codes for k in "XY"):
            initial = position[2]
            r_plane = cycle.get("R", initial)
            bottom = cycle.get("Z", target[2])
            target[2] = bottom
            clear = max(initial, r_plane) if retract_mode == 98 else r_plane
            add("rapid", [target[0], target[1], position[2]])
            add("rapid", [target[0], target[1], r_plane])
            if motion == 83 and "Q" in cycle:
                peck = cycle["Q"]
                depth = r_plane
                while depth > bottom + 1e-9:
                    new = max(bottom, depth - peck) if depth == r_plane else max(bottom, depth - peck)
                    if depth != r_plane:
                        add("rapid", [target[0], target[1], depth])
                    add("feed", [target[0], target[1], new])
                    add("rapid", [target[0], target[1], r_plane])
                    depth = new
            else:
                add("feed", [target[0], target[1], bottom])
            add("rapid", [target[0], target[1], clear])
            continue
        if not any(k in codes for k in "XYZ"):
            continue
        if motion == 0:
            add("rapid", target)
        elif motion == 1:
            add("feed", target)
        elif motion in (2, 3):
            centre = (position[0] + codes.get("I", 0.0) * scale, position[1] + codes.get("J", 0.0) * scale)
            add("arc", target, centre=centre, clockwise=motion == 2)
    return moves


@dataclass
class Check:
    problems: list[str] = field(default_factory=list)
    deepest: float = 0.0           # mm below the panel top
    moves: list[Move] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def validate(job: FaceJob, profile: MachineProfile, text: str) -> Check:
    """Check a program against its face (see the module docstring for the rules)."""
    moves = simulate(text)
    check = Check(moves=moves)
    place = Placement.of(job, profile)
    x0, y0, x1, y1 = place.panel
    surface = job.thickness if profile.z_zero == "table" else 0.0
    safe = surface + profile.safe_z
    tools = {t.number: t for t in profile.tools}
    margin = max((t.diameter for t in profile.tools), default=0.0) / 2 + 0.01
    eps = 0.002 if profile.units == "inch" else 0.001     # the program rounds to 0.0001 in / 0.001 mm
    drilled: dict[tuple[float, float], float] = {}
    # Holes whose circle runs past the panel's edge (opening into its end): their milling stays in that circle.
    open_bores = []
    for bore in job.bores:
        if bore.angled is None:
            (bx, by), r = place.point(bore.x, bore.y), bore.diameter / 2
            if not (x0 <= bx - r and bx + r <= x1 and y0 <= by - r and by + r <= y1):
                open_bores.append((bx, by, r))
    for move in moves:
        for x, y, z in move.points():
            depth = surface - z
            check.deepest = max(check.deepest, depth)
            if move.kind != "rapid" and depth > eps:
                if not move.spindle:
                    check.problems.append(tr("cutting without the spindle at X{x} Y{y}", x=f"{x:.2f}", y=f"{y:.2f}"))
                limit = job.thickness + (profile.overcut if move.through else 0.0)
                if depth > limit + eps:
                    check.problems.append(tr("too deep: {depth} mm at X{x} Y{y} ({op})", depth=f"{depth:.3f}",
                                             x=f"{x:.2f}", y=f"{y:.2f}", op=move.op))
                grow = margin if move.op in ("CONTOUR", "DESIGN_EDGE", "PROFILE_EDGE") else 0.0
                if not (x0 - grow - eps <= x <= x1 + grow + eps and y0 - grow - eps <= y <= y1 + grow + eps) \
                        and not (move.op == "BORE" and any(math.hypot(x - bx, y - by) <= r + eps
                                                           for bx, by, r in open_bores)):
                    check.problems.append(tr("outside the panel: X{x} Y{y} ({op})", x=f"{x:.2f}", y=f"{y:.2f}",
                                             op=move.op))
        if move.kind == "rapid":
            (sx, sy, sz), (ex, ey, ez) = move.start, move.end
            sideways = abs(sx - ex) > eps or abs(sy - ey) > eps
            if sideways and min(sz, ez) < safe - eps:
                check.problems.append(tr("rapid move below safe Z at X{x} Y{y} Z{z}", x=f"{ex:.2f}", y=f"{ey:.2f}",
                                         z=f"{min(sz, ez):.3f}"))
            elif ez < sz - eps and ez < safe - eps:
                bottom = drilled.get((round(ex, 3), round(ey, 3)))
                if bottom is None or ez < bottom - eps:
                    check.problems.append(tr("rapid plunge below safe Z at X{x} Y{y} Z{z}", x=f"{ex:.2f}",
                                             y=f"{ey:.2f}", z=f"{ez:.3f}"))
        else:
            key = (round(move.end[0], 3), round(move.end[1], 3))
            if move.start[:2] == move.end[:2]:
                drilled[key] = min(drilled.get(key, move.end[2]), move.end[2])
        if move.tool and move.tool not in tools:
            check.problems.append(tr("unknown tool T{tool}", tool=move.tool))
        if move.kind != "rapid" and not (math.isfinite(move.feed) and move.feed > 0):
            check.problems.append(tr("a cutting move without a valid feed at X{x} Y{y}", x=f"{move.end[0]:.2f}",
                                     y=f"{move.end[1]:.2f}"))
    check.problems += word_problems(text)
    if profile.dialect == "fanuc":
        check.problems += fanuc_problems(text)
    check.problems = list(dict.fromkeys(check.problems))
    return check


_VALID_WORD = re.compile(r"[A-Z]\s*[-+]?(?:\d+\.?\d*|\.\d+)(?![\d.])")   # FANUC writes "X10." too


def word_problems(text: str) -> list[str]:
    """F07: every word of the program is a letter and a number (``Fnan``, ``Xinf`` or ``X1e5`` are refused)."""
    problems = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"\(.*?\)", "", raw).split(";")[0].strip()
        if not line or line == "%" or re.fullmatch(r"O\d+", line):
            continue
        rest = _VALID_WORD.sub(" ", line).split()
        if rest:
            problems.append(tr("line {line}: unreadable word '{word}'", line=number, word=rest[0][:20]))
    return problems


_NUMBER_WORD = re.compile(r"([XYZIJRQF])(-?\d+(?:\.\d*)?)")


def fanuc_problems(text: str) -> list[str]:
    """E++: what a FANUC-style control would misread or refuse: the % lines, the O number, numbers without a
    decimal point (read as least increments) and G4 P with one (P is a whole number of milliseconds)."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    problems = []
    if not lines or lines[0] != "%" or lines[-1] != "%" or not re.fullmatch(r"O\d{4}", lines[1] if len(lines) > 1
                                                                              else ""):
        problems.append(tr("the program must start with % and an O number and end with %"))
    for line in lines:
        code = re.sub(r"\(.*?\)", "", line)
        for letter, number in _NUMBER_WORD.findall(code):
            if "." not in number:
                problems.append(tr("{word}: a number without a decimal point", word=letter + number))
        if re.search(r"\bG0?4\b", code) and re.search(r"P\d*\.", code):
            problems.append(tr("{line}: the dwell P needs whole milliseconds", line=code))
    return problems
