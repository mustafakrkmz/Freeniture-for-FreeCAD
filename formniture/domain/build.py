"""A design on one door: its lines, the tools' passes along them and what they remove, checked against the door.

``build(design, width, height, thickness)`` gives a ``Machining``: the design line, every pass's line, the sweeps
(a tool moving along a path at one depth; the 3D model, the drawings and the machine programs all come from them) and
the floors (the inside of a pocket or a cut-out, lowered to its depth or cut through). A design that does not fit the
door is refused with a translated reason naming the pass. ``depth_at`` tells how deep the cuts reach under a point:
Freeniture checks hinge cups and handle holes on the back against it.

November 2026: a repeated line gives a sweep for every copy that fits the door (``notes`` says how many were left
out); a motif pass gives a sweep along every line of the workshop's drawing placed inside its line (``motifs``).
Pure Python.
"""
from dataclasses import dataclass, replace
import math

from mobilya.i18n import tr
from . import paths as P
from .design import Design, Pass
from .tools import Tool, parse as tool_of

MIN_WALL = 3.0                  # material a cut leaves under it (Freeniture's operations keep the same)
MIN_PANEL = 20.0                # the inside of the design line is at least this wide and high
THROUGH = 1.0                   # a cut-out reaches this far past the back
EDGE_LEFT = 1.0                 # an edge profile leaves this much of the edge straight


@dataclass(frozen=True)
class Sweep:
    face: str                   # A (front) | B (back)
    path: P.Path                # the tool's centre (closed or open)
    tool: Tool
    depth: float                # the tip's depth below the face
    sharp: bool = False         # square corners (a V cutter lifted out of them)
    kind: str = "line"          # line | pocket | groove | cutout
    index: int = 0              # the pass it belongs to


@dataclass(frozen=True)
class Floor:
    face: str
    region: P.Path              # what the tool's centre covers inside a pocket or cut-out
    depth: float
    index: int = 0


@dataclass(frozen=True)
class Machining:
    width: float
    height: float
    thickness: float
    design: Design
    line: P.Path                # the design line
    lines: tuple                # the line of every pass (None for none)
    sweeps: tuple
    floors: tuple
    edge: tuple | None          # (kind, size) on the front's four edges
    notes: tuple = ()           # November 2026: what was left out (copies of a repeated line that do not fit)

    def depth_at(self, face: str, x: float, y: float) -> float:
        """How deep the cuts on ``face`` reach under the point (0: untouched)."""
        deepest = 0.0
        for floor in self.floors:
            if floor.face == face and floor.depth > deepest and P.contains(floor.region, (x, y)):
                deepest = floor.depth
        for sweep in self.sweeps:
            if sweep.face != face or sweep.depth <= deepest:
                continue
            reach = P.distance(sweep.path, (x, y))
            if reach <= sweep.tool.radius:
                deepest = max(deepest, sweep.depth - sweep.tool.height_at(reach))
        return min(deepest, self.thickness)

    def deepest(self, face: str) -> float:
        found = [s.depth for s in self.sweeps if s.face == face] + [f.depth for f in self.floors if f.face == face]
        return min(max(found, default=0.0), self.thickness)

    def cut_through(self) -> bool:
        return any(s.kind == "cutout" for s in self.sweeps)


def _n(value: float) -> str:
    value = round(float(value), 1)
    return str(int(value)) if value.is_integer() else f"{value:g}"


# ------------------------------------------------------------------------------------------------ the design line
def fitted_shape(design: Design, width: float) -> tuple[Design, list[str]]:
    """November 2026: an arch (or a cathedral) higher than half its panel is lowered to a half circle on a narrow
    door, a cathedral's shoulders with it in proportion, instead of refusing the door: a 600 mm cabinet's 297 mm doors
    take the Arched design too. A design that fits keeps its values; ``notes`` says what was lowered."""
    span = width - 2 * design.frame
    if span <= 0:
        return design, []
    changes, notes = {}, []
    half = math.floor(span / 2 * 100) / 100
    for prefix, shape, rise, shoulder in (("", design.top, design.rise, design.shoulder),
                                          ("bottom_", design.bottom, design.bottom_rise, design.bottom_shoulder)):
        if shape == "flat" or rise <= span / 2 + 1e-9:
            continue
        changes[prefix + "rise"] = half
        if shape == "cathedral":
            changes[prefix + "shoulder"] = round(shoulder * half / rise, 2)
        values = {"rise": _n(rise), "low": _n(half), "span": _n(span)}
        notes.append(tr("The arch at the top is lowered from {rise} to {low} mm: half the {span} mm wide panel.",
                        **values) if not prefix else
                     tr("The arch at the bottom is lowered from {rise} to {low} mm: half the {span} mm wide panel.",
                        **values))
    return (replace(design, **changes), notes) if changes else (design, [])


def design_line(design: Design, width: float, height: float) -> P.Path:
    """The inner edge of the frame, counter-clockwise; a translated ValueError when the frame leaves no panel."""
    x0, x1 = design.frame, width - design.frame
    y0, y1 = design.bottom_frame, height - design.top_frame
    span = x1 - x0
    rise, bottom_rise = (design.rise if design.top != "flat" else 0.0,
                         design.bottom_rise if design.bottom != "flat" else 0.0)
    if span < MIN_PANEL or y1 - y0 - rise - bottom_rise < MIN_PANEL:
        raise ValueError(tr("The frame leaves no panel on a {width} × {height} mm door: make the frame narrower.",
                            width=_n(width), height=_n(height)))
    for shape, h, s in ((design.top, design.rise, design.shoulder),
                        (design.bottom, design.bottom_rise, design.bottom_shoulder)):
        if shape in ("arch", "inverse") and h > span / 2 + 1e-9:
            raise ValueError(tr("An arch rises at most half the width of the panel ({size} mm here).",
                                size=_n(span / 2)))
        if shape == "cathedral" and (h - s > (span - 2 * s) / 2 + 1e-9 or 2 * s >= span - MIN_PANEL):
            raise ValueError(tr("The cathedral's arch and shoulders do not fit the {size} mm wide panel.",
                                size=_n(span)))
    t = math.tan(math.pi / 8)
    v: list = []
    if design.bottom == "flat":
        v += [(x0, y0, 0.0), (x1, y0, 0.0)]
    elif design.bottom == "arch":
        h = design.bottom_rise
        v += [(x0, y0 + h, 2 * h / span), (x1, y0 + h, 0.0)]
    elif design.bottom == "inverse":          # December 2026: from the corners up into the panel
        v += [(x0, y0, -2 * design.bottom_rise / span), (x1, y0, 0.0)]
    else:
        h, s = design.bottom_rise, design.bottom_shoulder
        v += [(x0, y0 + h, -t), (x0 + s, y0 + h - s, 2 * (h - s) / (span - 2 * s)), (x1 - s, y0 + h - s, -t),
              (x1, y0 + h, 0.0)]
    if design.top == "flat":
        v += [(x1, y1, 0.0), (x0, y1, 0.0)]
    elif design.top == "arch":
        h = design.rise
        v += [(x1, y1 - h, 2 * h / span), (x0, y1 - h, 0.0)]
    elif design.top == "inverse":
        v += [(x1, y1, -2 * design.rise / span), (x0, y1, 0.0)]
    else:
        h, s = design.rise, design.shoulder
        v += [(x1, y1 - h, -t), (x1 - s, y1 - h + s, 2 * (h - s) / (span - 2 * s)), (x0 + s, y1 - h + s, -t),
              (x0, y1 - h, 0.0)]
    path = P.Path(tuple(P.cleaned(v)))
    if design.corner > 0:
        path = _round_corners(path, design.corner, design.corner_style)
    return path


def _round_corners(path: P.Path, radius: float, style: str = "round") -> P.Path:
    """Every corner between two straight pieces rounded with ``radius``; December 2026: or, by ``style``, coved (a
    quarter circle about the corner, into the panel), chamfered or stepped (a square notch) ``radius`` in along each
    side."""
    v = list(path.vertices)
    n = len(v)
    out = []
    for i in range(n):
        before, here, after = v[i - 1], v[i], v[(i + 1) % n]
        if abs(before[2]) > P.EPS or abs(here[2]) > P.EPS:
            out.append(here)
            continue
        incoming = (here[0] - before[0], here[1] - before[1])
        outgoing = (after[0] - here[0], after[1] - here[1])
        a, b = math.hypot(*incoming), math.hypot(*outgoing)
        turn = math.atan2(incoming[0] * outgoing[1] - incoming[1] * outgoing[0],
                          incoming[0] * outgoing[0] + incoming[1] * outgoing[1])
        if abs(turn) < 1e-6:
            out.append(here)
            continue
        cut = radius * math.tan(abs(turn) / 2) if style == "round" else radius
        if cut > min(a, b) / 2 + 1e-9:
            raise ValueError(tr("The corner radius ({radius} mm) is too large for the panel.", radius=_n(radius)))
        before_cut = (here[0] - incoming[0] / a * cut, here[1] - incoming[1] / a * cut)
        after_cut = (here[0] + outgoing[0] / b * cut, here[1] + outgoing[1] / b * cut)
        if style == "round":
            out.append((*before_cut, math.tan(turn / 4)))
        elif style == "cove":                   # about the corner, turning the other way
            out.append((*before_cut, -math.copysign(math.tan((math.pi - abs(turn)) / 4), turn)))
        elif style == "step":
            out.append((*before_cut, 0.0))
            out.append((before_cut[0] + outgoing[0] / b * cut, before_cut[1] + outgoing[1] / b * cut, 0.0))
        else:
            out.append((*before_cut, 0.0))
        out.append((*after_cut, 0.0))
    return P.Path(tuple(P.cleaned(out)))


# ------------------------------------------------------------------------------------------------ the passes
def _pass_error(index: int, text: str) -> ValueError:
    return ValueError(tr("Pass {number}: {reason}", number=index + 1, reason=text))


def _moved(line: P.Path, distance: float, index: int) -> P.Path:
    try:
        return P.offset(line, distance)
    except P.OffsetError:
        raise _pass_error(index, tr("its line {offset} mm from the design line does not fit the door.",
                                    offset=_n(distance))) from None


def _groove_positions(low: float, high: float, p: Pass, margin: float) -> list[float]:
    span = high - low
    if p.count:
        return [low + span * k / (p.count + 1) for k in range(1, p.count + 1)]
    count = max(1, math.ceil(span / p.pitch - 1e-9) - 1)
    while count > 1 and (count - 1) * p.pitch > span - 2 * margin:
        count -= 1
    middle = (low + high) / 2
    return [middle + (k - (count - 1) / 2) * p.pitch for k in range(count)]


def _grooves(p: Pass, index: int, region: P.Path, tool: Tool, width: float, height: float) -> list[Sweep]:
    axis = 0 if p.dir == "v" else 1             # the axis the grooves stand on (x for vertical grooves)
    x0, y0, x1, y1 = P.bounds(region)
    low, high = (x0, x1) if axis == 0 else (y0, y1)
    margin = tool.half_width(p.depth)
    result = []
    for at in _groove_positions(low, high, p, margin):
        if p.through:
            far = (height if axis == 0 else width) + margin + 2.0
            spans = [(-margin - 2.0, far)]
        else:
            spans = [(a + margin, b - margin) for a, b in P.clip_line(region, axis, at) if b - a > 2 * margin + 0.5]
        for a, b in spans:
            ends = ((at, a, 0.0), (at, b, 0.0)) if axis == 0 else ((a, at, 0.0), (b, at, 0.0))
            result.append(Sweep(p.face, P.Path(ends, closed=False), tool, p.depth, kind="groove", index=index))
    if not result:
        raise _pass_error(index, tr("no groove fits inside its line."))
    return result


def _repeated(line: P.Path, p: Pass, tool: Tool, depth: float, width: float, height: float,
              index: int) -> tuple[list[P.Path], int]:
    """The copies of a repeated line (after the first one): ``step`` apart inwards (> 0) or outwards (< 0), on both
    sides with ``both``; a copy that vanishes inside or runs off the door is left out (and counted)."""
    groove = 2 * tool.half_width(depth)
    if abs(p.step) < groove - 1e-6:
        raise _pass_error(index, tr("its lines {step} mm apart run into each other: the groove is {width} mm wide.",
                                    step=_n(abs(p.step)), width=_n(groove)))
    offsets = [p.offset + k * p.step for k in range(1, p.repeat)]
    if p.both:
        offsets += [p.offset - k * p.step for k in range(1, p.repeat)]
    copies, left_out = [], 0
    for distance in offsets:
        try:
            path = P.offset(line, distance)
        except P.OffsetError:
            left_out += 1
            continue
        x0, y0, x1, y1 = P.bounds(path)
        reach = tool.half_width(depth)
        if x0 - reach < -1e-6 or y0 - reach < -1e-6 or x1 + reach > width + 1e-6 or y1 + reach > height + 1e-6 \
                or min(x1 - x0, y1 - y0) < groove:
            left_out += 1
            continue
        copies.append(path)
    return copies, left_out


def build(design: Design, width: float, height: float, thickness: float) -> Machining:
    """The machining of a design on a door of this size; a translated ValueError when it does not fit."""
    if not (width > 0 and height > 0 and thickness > 0):
        raise ValueError(tr("A door needs a width, a height and a thickness."))
    shaped, notes = fitted_shape(design, width)
    line = design_line(shaped, width, height)
    lines, sweeps, floors = [], [], []
    for index, p in enumerate(design.passes):
        tool = tool_of(p.tool)
        base = _moved(line, p.offset, index)
        x0, y0, x1, y1 = P.bounds(base)
        if x0 < -1e-6 or y0 < -1e-6 or x1 > width + 1e-6 or y1 > height + 1e-6:
            raise _pass_error(index, tr("its line runs off the door."))
        lines.append(base)
        depth = thickness + THROUGH if p.kind == "cutout" else p.depth
        if p.kind != "cutout" and depth > thickness - MIN_WALL + 1e-9:
            raise _pass_error(index, tr("{depth} mm is too deep for a {thickness} mm door (at least {wall} mm must "
                                        "stay).", depth=_n(depth), thickness=_n(thickness), wall=_n(MIN_WALL)))
        if tool.kind == "V" and depth > tool.cutting_height() + 1e-9:
            raise _pass_error(index, tr("the V cutter reaches only {depth} mm deep.",
                                        depth=_n(tool.cutting_height())))
        if tool.kind == "P" and depth > tool.cutting_height() + 1e-9:
            raise _pass_error(index, tr("the profile cutter {name} cuts only {depth} mm deep.", name=tool.name,
                                        depth=_n(tool.cutting_height())))
        if p.kind == "line":
            reach = tool.half_width(depth)
            if x0 - reach < -1e-6 or y0 - reach < -1e-6 or x1 + reach > width + 1e-6 or y1 + reach > height + 1e-6:
                # November 2026: said, not refused (a V line on the edge chamfers it on purpose)
                notes.append(tr("Pass {number}: its cut runs over the edge of the door.", number=index + 1))
            sweeps.append(Sweep(p.face, base, tool, depth, p.sharp, "line", index))
            if p.repeat > 1:
                copies, left_out = _repeated(line, p, tool, depth, width, height, index)
                sweeps += [Sweep(p.face, path, tool, depth, p.sharp, "line", index) for path in copies]
                if left_out:
                    notes.append(tr("Pass {number}: {count} of its repeated lines do not fit the door and are left "
                                    "out.", number=index + 1, count=left_out))
        elif p.kind == "motif":
            from . import motifs
            try:
                placed = motifs.place(motifs.get(p.pattern), base, p.fit, p.margin, p.copies, p.gap, p.dir)
            except ValueError as exc:
                raise _pass_error(index, str(exc)) from None
            sweeps += [Sweep(p.face, path, tool, depth, False, "line", index) for path in placed]
        elif p.kind in ("pocket", "cutout"):
            try:
                centre = P.offset(base, tool.half_width(min(depth, thickness)))
            except P.OffsetError:
                raise _pass_error(index, tr("the tool is too large for the inside of its line.")) from None
            floors.append(Floor(p.face, centre, depth, index))
            sweeps.append(Sweep(p.face, centre, tool, depth, False, p.kind, index))
        else:
            sweeps.extend(_grooves(p, index, base, tool, width, height))
    edge = design.edge_profile()
    if edge is not None and edge[1] > thickness - EDGE_LEFT + 1e-9:
        raise ValueError(tr("The edge profile ({size} mm) is larger than the door allows ({thickness} mm door).",
                            size=_n(edge[1]), thickness=_n(thickness)))
    machining = Machining(width, height, thickness, design, line, tuple(lines), tuple(sweeps), tuple(floors), edge,
                          tuple(notes))
    _check_faces(machining)
    return machining


def _check_faces(m: Machining) -> None:
    """Cuts on the front and the back must leave MIN_WALL between them (a cut-out goes through anyway)."""
    if not any(s.face == "B" for s in m.sweeps) or not any(s.face == "A" for s in m.sweeps):
        return
    if m.deepest("A") + m.deepest("B") <= m.thickness - MIN_WALL + 1e-9:
        return
    for sweep in m.sweeps:
        if sweep.face != "B" or sweep.kind == "cutout":
            continue
        for x, y in P.sample(sweep.path, 2.0)[::3]:
            front = m.depth_at("A", x, y)
            if front >= m.thickness:        # inside a cut-out: nothing left to meet
                continue
            if front + m.depth_at("B", x, y) > m.thickness - MIN_WALL + 1e-9:
                raise _pass_error(sweep.index, tr("it meets the cuts of the front: at least {wall} mm must stay "
                                                  "between them.", wall=_n(MIN_WALL)))


def fits(design: Design, width: float, height: float, thickness: float) -> str:
    """"" when the design fits the door, else the reason."""
    try:
        build(design, width, height, thickness)
    except ValueError as exc:
        return str(exc)
    return ""


__all__ = ["Floor", "MIN_PANEL", "MIN_WALL", "Machining", "Sweep", "build", "design_line", "fits", "fitted_shape"]
