"""Frame joints of solid-wood furniture: a rail end entering a host (leg, rail) face.

One description of a rail end gives every joint kind the same geometry rules:

- mortise and tenon: tenon about a third of the rail thickness (the nearest chisel size), centred
  on the rail, shoulders at the edges; a rail flush with the top of its host gets a haunch, so the
  mortise does not run out of the end grain and the top cannot twist the rail;
- dowels: holes in the rail end and in the host on the rail's centre line, 32 mm apart, never fewer than two (a
  smaller size where two of the rail's own size do not fit its height);
- bridle (open mortise): the tenon is the full rail height and the host is slotted from its top;
- stub tenon (slats): the slat's full thickness, short, with small side shoulders.

The mortise is ``MORTISE_EXTRA`` deeper than the tenon (room for glue). Lengths are chosen by the
model, which knows the other joints in the same host (see ``model.py``).

Stage D+ adds four styles of a mortise and tenon (``Joint.style``):

- mitred: where two tenons meet inside a leg (an apron at each side of the corner), both run across the other's
  mortise and their tips are mitred along the diagonal of the square where they cross, ``MITRE_GAP`` apart, so
  each is longer than a blind tenon stopped short of the other (the classic table-leg solution; the two mortises
  meet and become one cavity);
- through: the tenon runs through the leg and is planed flush with its outer face;
- wedged: a through tenon with two saw kerfs across its width, ``KERF_INSET`` in from its edges and ``KERF_SHARE`` of
  its length deep; two wedges driven into the kerfs spread the outer fingers into a mortise flared at the outer face
  at the wedge angle (``WEDGE_ANGLE``). The spread runs along the leg's grain (against the end grain of the mortise
  ends), never across it, so the leg cannot split. The model shows the joint driven home: the fingers spread, each
  wedge filling its opened kerf, trimmed flush;
- tusk (keyed through tenon, knock-down): a thicker through tenon (``TUSK_SHARE`` of the stretcher) stands out past
  the leg; a tapered key (``KEY_ANGLE``) driven down through a hole in it bears on the leg's outer face. The hole
  starts ``KEY_DRAW`` inside the face so the key draws the shoulders tight; ``TUSK_END`` of end grain stays beyond it.
  Not glued: the key comes out and the piece comes apart.

"""
from dataclasses import dataclass, field
import math

from mobilya.i18n import tr
from .geometry import OVERSHOOT, Box, Cylinder, _rotate

JOINT_KINDS = ("mortise_tenon", "dowel", "bridle")
JOINT_NAMES = {"mortise_tenon": "Mortise and tenon", "dowel": "Dowels", "bridle": "Bridle (open mortise)",
               "stub": "Stub tenon"}
CHISEL_SIZES = (4, 5, 6, 8, 10, 12, 14, 16, 19, 22, 25)
DOWEL_SIZES = (6, 8, 10, 12)
MORTISE_EXTRA = 2.0       # mortise deeper than the tenon: glue room, the shoulder closes
MIN_GAP = 2.0             # wood left between two mortises meeting inside a leg
MIN_WALL = 6.0            # thinnest wall of wood beside a mortise or dowel hole
MIN_TENON = 20.0          # shorter tenons hold poorly (warning)
MAX_TENON_WIDTH = 125.0   # a single tenon wider than this (about 5") shrinks off its glue line: twin tenons (warning)
TENON_SHARE = 0.6         # preferred tenon length as a share of the host depth
MAX_TENON = 40.0
MIN_SHOULDER = 6.0
HAUNCH_SHARE = 0.2        # haunch width as a share of the rail height
STUB_LENGTH = 10.0        # slat stub tenons
STUB_SHOULDER = 3.0
DOWEL_PITCH = 32.0
DOWEL_RAIL_DEPTH = 30.0
DOWEL_PLAY = 2.0          # a dowel is this much shorter than its two holes together
DOWEL_EDGE = 1.5          # a dowel's centre stays this many diameters in from the rail's edge (a Ø of wood outside)
DOWEL_MIN_EDGE = 12.0     # and at least this far where the rail is high enough
DOWEL_MIN_PITCH = 2.0     # two dowels' centres at least this many diameters apart (a Ø of wood between the holes)
# Stage D+ joint styles (see the module text).
TENON_STYLES = ("blind", "mitred")
THROUGH_STYLES = ("blind", "through", "wedged", "tusk")
TENON_STYLE_NAMES = {"blind": "Blind tenons, stopped short of each other", "mitred": "Mitred tenons meeting in the leg"}
THROUGH_STYLE_NAMES = {"blind": "Blind tenons", "through": "Through tenons", "wedged": "Wedged through tenons",
                       "tusk": "Keyed (tusk) tenons, knock-down"}
MITRE_GAP = 1.0           # between two mitred tenon tips: the shoulders close, never the tips
DEEP_SHARE = 0.8          # a blind tenon deeper than this share of its leg weakens it (the check warns)
WEDGE_KERF = 2.0          # saw kerf for a wedge
WEDGE_ANGLE = 5.0         # degrees: wedge and flare (Ian Kirby: 5°; others 6–10°)
KERF_SHARE = 2 / 3        # kerf (and flare) depth as a share of the through tenon's length
KERF_INSET = 0.125        # kerf in from each edge of the tenon, share of its width (at least MIN_KERF_INSET)
MIN_KERF_INSET = 6.0
TUSK_SHARE = 0.5          # a keyed tenon is about half the stretcher thick: it must hold the key's hole
KEY_SHARE = 1 / 3         # key thickness as a share of the tenon thickness (a chisel size, at least 6 mm)
KEY_WIDTH_SHARE = 0.6     # key width (along the stretcher) at mid-height, share of the tenon height
KEY_ANGLE = 5.0           # degrees: the key's taper (the Swedish trestle table: 5°)
KEY_DRAW = 3.0            # the key's hole starts this far inside the leg face, so the key draws the joint tight
KEY_REVEAL = 25.0         # the key stands out this far above and below the tenon
TUSK_END = 30.0           # end grain left beyond the key's hole (it takes the key's push)


def joint_name(kind: str) -> str:
    return tr(JOINT_NAMES[kind])


def tenon_thickness(rail_thickness: float) -> float:
    """About a third of the stock, rounded to the nearest chisel (the larger one on a tie)."""
    third = rail_thickness / 3
    return min(CHISEL_SIZES, key=lambda size: (abs(size - third), -size))


def dowel_diameter(rail_thickness: float) -> float:
    """The largest standard dowel not thicker than half the rail."""
    fitting = [size for size in DOWEL_SIZES if size <= rail_thickness / 2]
    return fitting[-1] if fitting else DOWEL_SIZES[0]


def bottom_shoulder(height: float) -> float:
    return max(MIN_SHOULDER, round(0.1 * height))


def haunch_width(height: float) -> float:
    return max(10.0, round(HAUNCH_SHARE * height))


def dowel_positions(low: float, high: float, diameter: float) -> list[float] | None:
    """Dowel centres along the rail height: ends kept 1.5 Ø in (at least 12 mm where the rail is high enough), about
    32 mm apart, always at least two at least ``DOWEL_MIN_PITCH`` Ø apart (one dowel alone is a pivot: the joint
    would turn on it). None when two dowels of this size do not fit."""
    for edge in dict.fromkeys((max(DOWEL_EDGE * diameter, DOWEL_MIN_EDGE), DOWEL_EDGE * diameter)):
        span = high - low - 2 * edge
        if span < DOWEL_MIN_PITCH * diameter - 1e-9:
            continue
        count = max(2, int(span // DOWEL_PITCH) + 1)
        return [low + edge + span * i / (count - 1) for i in range(count)]
    return None


def min_dowel_rail() -> float:
    """The lowest rail that takes two of the smallest dowels."""
    smallest = DOWEL_SIZES[0]
    return 2 * DOWEL_EDGE * smallest + DOWEL_MIN_PITCH * smallest


def dowel_row(low: float, high: float, thickness: float) -> tuple[float, list[float]]:
    """(diameter, centres) of the dowels of a rail end: the size for the rail's thickness, or the next smaller one
    whose pair fits the rail's height. A rail too low even for two of the smallest dowels is refused."""
    largest = dowel_diameter(thickness)
    for diameter in sorted((size for size in DOWEL_SIZES if size <= largest), reverse=True):
        positions = dowel_positions(low, high, diameter)
        if positions:
            return diameter, positions
    raise ValueError(tr("A dowelled rail must be at least {height} mm high for two dowels (one alone lets the joint "
                        "turn); use mortise and tenon or a higher rail.", height=f"{min_dowel_rail():g}"))


@dataclass(frozen=True)
class RailEnd:
    """Where a rail end meets its host, in the rail's frame (``tilt`` about X for chair backs)."""
    rail: str
    host: str
    axis: int                       # the rail runs along this axis
    sign: int                       # +1: the tenon points to +axis
    shoulder: float                 # host face (shoulder plane) along ``axis``
    across: int                     # thickness direction of the rail
    across_range: tuple[float, float]
    height: int                     # third axis: the rail's height (a slat's width)
    height_range: tuple[float, float]
    flush_top: bool = False         # rail top flush with the host's top end: haunch / bridle possible
    tilt: float = 0.0
    pivot: tuple[float, float] = (0.0, 0.0)
    kind: str = "mortise_tenon"     # or "dowel", "bridle", "stub"


@dataclass(frozen=True)
class Joint:
    kind: str
    rail: str
    host: str
    thickness: float                # tenon thickness or dowel diameter
    width: float                    # tenon width (main part), 0 for dowels
    length: float                   # tenon length or dowel hole depth in the host
    shoulders: tuple[float, float, float] = (0.0, 0.0, 0.0)   # cheek, bottom, top
    haunch: tuple[float, float] = (0.0, 0.0)                    # width, length
    count: int = 1
    rail_depth: float = 0.0
    across: tuple[float, float] = (0.0, 0.0)    # tenon / dowel row across the host, in the rail frame
    span: tuple[float, float] = (0.0, 0.0)      # occupied height range (haunch or slot included)
    mortise: Box | None = None
    tenons: tuple[Box, ...] = ()               # the part of each tenon inside the host
    walls: tuple[float, float] = (math.inf, math.inf)
    end: RailEnd | None = field(default=None, compare=False)
    style: str = ""                             # D+: "mitred", "through", "wedged", "tusk"; "" = blind
    extras: tuple = ()                          # D+: wedges or a key (JointExtra) made with the joint
    details: tuple = ()                         # D+: (name, value) for the drawings: kerf depth, flare, key …
    mitre_with: str = ""                        # D+: the rail whose tenon this one meets at a mitre
    visible: tuple = ()                         # D+: added to the rail and seen (a keyed tenon past the leg)

    @property
    def dowel_length(self) -> float:
        return self.rail_depth + self.length - DOWEL_PLAY

    def detail(self, name: str, default=0.0):
        return dict(self.details).get(name, default)

    def describe(self) -> str:
        if self.kind == "dowel":
            return tr("{count} dowels Ø{diameter} × {length} mm", count=self.count, diameter=f"{self.thickness:g}",
                      length=f"{self.dowel_length:g}")
        size = dict(thickness=f"{self.thickness:g}", width=f"{self.width:g}", length=f"{self.length:g}")
        if self.style == "mitred":
            text = tr("mitred tenon {thickness} × {width} × {length} mm", **size)
        elif self.style == "through":
            text = tr("through tenon {thickness} × {width} × {length} mm", **size)
        elif self.style == "wedged":
            text = tr("wedged through tenon {thickness} × {width} × {length} mm, 2 wedges, flare {flare} mm",
                      flare=f"{self.detail('flare'):g}", **size)
        elif self.style == "tusk":
            text = tr("keyed through tenon {thickness} × {width} mm, {out} mm past the leg, key {key}",
                      thickness=size["thickness"], width=size["width"], out=f"{self.detail('projection'):g}",
                      key=f"{self.detail('key_thickness'):g} × {self.detail('key_width'):g} × "
                          f"{self.detail('key_length'):g} mm")
        else:
            text = tr("tenon {thickness} × {width} × {length} mm", **size)
        if self.haunch[0]:
            text += ", " + tr("haunch {width} × {length} mm", width=f"{self.haunch[0]:g}",
                              length=f"{self.haunch[1]:g}")
        return text


@dataclass(frozen=True)
class JointExtra:
    """A part made with a joint (D+): a wedge of a wedged tenon or the key of a tusk tenon."""
    kind: str                       # "wedge" | "key"
    index: int
    body: object                    # a Poly
    blank: tuple[float, float, float]   # net length (along the grain) × width × thickness


def _box(ranges: dict[int, tuple[float, float]], tilt: float, pivot: tuple[float, float]) -> Box:
    low = tuple(min(ranges[i]) for i in range(3))
    size = tuple(abs(ranges[i][1] - ranges[i][0]) for i in range(3))
    return Box(low, size, tilt, pivot)


def _along(end: RailEnd, start: float, length: float) -> tuple[float, float]:
    """Interval from ``start`` running ``length`` into the host."""
    return (start, start + end.sign * length) if end.sign > 0 else (start + end.sign * length, start)


def tenon_section(end: RailEnd, thickness: float) -> tuple[tuple[float, float], list[tuple[float, float]]]:
    """Across range and the height ranges (main, haunch) of a tenon of this kind."""
    a0, a1 = end.across_range
    h0, h1 = end.height_range
    height = h1 - h0
    if end.kind == "stub":
        return (a0, a1), [(h0 + STUB_SHOULDER, h1 - STUB_SHOULDER)]
    centre = (a0 + a1) / 2
    across = (centre - thickness / 2, centre + thickness / 2)
    if end.kind == "bridle":
        return across, [(h0, h1)]
    shoulder = bottom_shoulder(height)
    if end.flush_top:
        return across, [(h0 + shoulder, h1 - haunch_width(height)), (h1 - haunch_width(height), h1)]
    return across, [(h0 + shoulder, h1 - shoulder)]


def make_joint(end: RailEnd, length: float, style: str = "", far: float | None = None,
               mitre: "RailEnd | None" = None) -> tuple[Joint, list, list, list]:
    """(joint, tenons added to the rail body, cuts in the rail, cuts in the host).

    The added tenons reach 1 mm back into the rail so the fused body is one solid; ``Joint.tenons``
    holds only the part inside the host. D+: ``style`` through/wedged/tusk (``far`` = the host's far face) or a
    blind tenon mitred against the tenon of ``mitre`` (``length`` is then the mitred tenon's long side)."""
    tilt, pivot = end.tilt, end.pivot
    if end.kind == "dowel":
        return _dowel_joint(end, length)
    if style in ("through", "wedged", "tusk"):
        return _through_joint(end, far, style)
    thickness = (end.across_range[1] - end.across_range[0]) if end.kind == "stub" \
        else tenon_thickness(end.across_range[1] - end.across_range[0])
    across, heights = tenon_section(end, thickness)
    haunch = (0.0, 0.0)
    tenons, inserted, cuts = [], [], []
    for index, (low, high) in enumerate(heights):
        is_haunch = index == 1
        piece = max(6.0, round(length / 3)) if is_haunch else length
        ranges = {end.axis: _along(end, end.shoulder - end.sign * 1.0, piece + 1.0), end.across: across,
                  end.height: (low, high)}
        tenons.append(_box(ranges, tilt, pivot))
        ranges[end.axis] = _along(end, end.shoulder, piece)
        inserted.append(_box(ranges, tilt, pivot))
        top = high + OVERSHOOT if (is_haunch or end.kind == "bridle") else high
        ranges = {end.axis: _along(end, end.shoulder - end.sign * OVERSHOOT, piece + MORTISE_EXTRA + OVERSHOOT),
                  end.across: across, end.height: (low, top)}
        cuts.append(_box(ranges, tilt, pivot))
        if is_haunch:
            haunch = (high - low, piece)
    main_low, main_high = heights[0]
    span = (heights[0][0], heights[-1][1])
    a0, a1 = end.across_range
    h0, h1 = end.height_range
    cheek = (a1 - a0 - thickness) / 2
    shoulders = (cheek, main_low - h0, 0.0 if (end.flush_top or end.kind == "bridle") else h1 - main_high)
    if end.kind == "stub":
        shoulders = (0.0, STUB_SHOULDER, STUB_SHOULDER)
    joint = Joint(end.kind, end.rail, end.host, thickness, main_high - main_low, length, shoulders, haunch,
                  across=across, span=span, mortise=cuts[0], tenons=tuple(inserted), end=end)
    if mitre is not None:
        return _mitred(joint, tenons, cuts, mitre)
    return joint, tenons, [], cuts


def _dowel_joint(end: RailEnd, length: float) -> tuple[Joint, list, list, list]:
    a0, a1 = end.across_range
    centre = (a0 + a1) / 2
    h0, h1 = end.height_range
    diameter, positions = dowel_row(h0, h1, a1 - a0)
    direction = [0.0, 0.0, 0.0]
    direction[end.axis] = float(end.sign)
    rail_depth = DOWEL_RAIL_DEPTH
    host_cuts, rail_cuts = [], []
    for position in positions:
        point = [0.0, 0.0, 0.0]
        point[end.across], point[end.height] = centre, position
        host_base, rail_base = list(point), list(point)
        host_base[end.axis] = end.shoulder - end.sign * OVERSHOOT
        rail_base[end.axis] = end.shoulder + end.sign * OVERSHOOT
        for base, sign, depth, target in ((host_base, 1, length, host_cuts), (rail_base, -1, rail_depth, rail_cuts)):
            vector = [d * sign for d in direction]
            if end.tilt:
                base[1], base[2] = _rotate(base[1], base[2], end.tilt, end.pivot)
                tip = _rotate(vector[1], vector[2], end.tilt, (0.0, 0.0))
                vector[1], vector[2] = tip
            target.append(Cylinder(tuple(base), tuple(vector), diameter / 2, depth + OVERSHOOT))
    across = (centre - diameter / 2, centre + diameter / 2)
    span = (positions[0] - diameter / 2, positions[-1] + diameter / 2)
    ranges = {end.axis: _along(end, end.shoulder, length), end.across: across, end.height: span}
    joint = Joint("dowel", end.rail, end.host, diameter, 0.0, length, count=len(positions), rail_depth=rail_depth,
                  across=across, span=span, mortise=_box(ranges, end.tilt, end.pivot), end=end)
    return joint, [], rail_cuts, host_cuts


# ---------------------------------------------------------------------------------------------- D+ styles
def _plane_point(end: RailEnd, along: float, height: float, across: float) -> tuple[float, float, float]:
    point = [0.0, 0.0, 0.0]
    point[end.axis], point[end.height], point[end.across] = along, height, across
    return tuple(point)


def _side_prism(end: RailEnd, outline, across: tuple[float, float]):
    """A convex outline in (distance into the host from the shoulder, height) extruded across the rail."""
    from .hull import prism
    axes = sorted((end.axis, end.height))
    points = []
    for s, h in outline:
        value = {end.axis: end.shoulder + end.sign * s, end.height: h}
        points.append((value[axes[0]], value[axes[1]]))
    return prism(points, end.across, across[0], across[1])


def _plan_prism(end: RailEnd, outline, heights: tuple[float, float]):
    """A convex outline in (along the rail, across the rail) extruded over a height range."""
    from .hull import prism
    axes = sorted((end.axis, end.across))
    points = []
    for a, c in outline:
        value = {end.axis: a, end.across: c}
        points.append((value[axes[0]], value[axes[1]]))
    return prism(points, end.height, heights[0], heights[1])


def mitre_partners(ends: list[RailEnd]) -> dict[int, int]:
    """Index → index of the tenons that meet inside a leg at a corner (blind, square to the leg, heights
    overlapping, each in the other's path): the pairs a mitre makes longer."""
    partners: dict[int, int] = {}
    for i, end in enumerate(ends):
        if end.kind != "mortise_tenon" or end.tilt or end.height != 2 or not end.host.startswith(("leg", "back_leg")):
            continue
        for j, other in enumerate(ends):
            if j <= i or other.host != end.host or other.kind != "mortise_tenon" or other.tilt or other.height != 2:
                continue
            if other.axis != end.across or other.across != end.axis:
                continue
            low, high = _occupied_height(end)
            o_low, o_high = _occupied_height(other)
            if min(high, o_high) - max(low, o_low) <= 0:
                continue
            partners[i], partners[j] = j, i
    return partners


def mitre_line(end: RailEnd, other: RailEnd) -> tuple[tuple[float, float], tuple[float, float]]:
    """(long point, short point) of this tenon's mitred tip, as (along the rail, across the rail) coordinates.

    The two tenons cross in a rectangle; the mitre runs along its diagonal from the corner nearest the leg's
    outer faces, each tip held back ``MITRE_GAP / 2`` along its own rail."""
    own, _ = tenon_section(end, tenon_thickness(end.across_range[1] - end.across_range[0]))
    theirs, _ = tenon_section(other, tenon_thickness(other.across_range[1] - other.across_range[0]))
    x_far, x_near = (theirs[0], theirs[1]) if end.sign < 0 else (theirs[1], theirs[0])
    y_long, y_short = (own[0], own[1]) if other.sign < 0 else (own[1], own[0])
    shift = -end.sign * MITRE_GAP / 2
    return (x_far + shift, y_long), (x_near + shift, y_short)


def mitre_length(end: RailEnd, other: RailEnd, far: float) -> float | None:
    """The long side of the mitred tenon, or None when the mitre would leave less than MIN_WALL at the leg's
    outer face (the tenons then stay blind)."""
    (long_point, _) = mitre_line(end, other)
    length = abs(long_point[0] - end.shoulder)
    depth = abs(far - end.shoulder)
    if length + MORTISE_EXTRA + MIN_WALL > depth + 1e-9 or length > DEEP_SHARE * depth + 1e-9:
        return None
    return length


def _mitred(joint: Joint, tenons: list, cuts: list, other: RailEnd) -> tuple[Joint, list, list, list]:
    end = joint.end
    long_point, short_point = mitre_line(end, other)
    main = joint.tenons[0]
    heights = (main.low[end.height], main.high[end.height])
    # The tenon inside the leg as it is cut: the square tip trimmed along the mitre (a trapezoid in plan).
    trimmed = _plan_prism(end, [(end.shoulder, long_point[1]), long_point, short_point,
                                (end.shoulder, short_point[1])], heights)
    # The cut that makes the mitre on the rail: the corner beyond the line, generously extended (the exact volume
    # is taken from what it removes).
    du, dc = short_point[0] - long_point[0], short_point[1] - long_point[1]
    norm = math.hypot(du, dc)
    du, dc = du / norm, dc / norm
    corner = (long_point[0] + end.sign * 2.0, short_point[1] + math.copysign(2.0, short_point[1] - long_point[1]))
    tip = _plan_prism(end, [(long_point[0] - 2 * du, long_point[1] - 2 * dc),
                            (short_point[0] + 2 * du, short_point[1] + 2 * dc), corner],
                      (heights[0] - 1.0, heights[1] + 1.0))
    from dataclasses import replace
    joint = replace(joint, style="mitred", tenons=(trimmed,) + joint.tenons[1:], mitre_with=other.rail,
                    details=(("mitre_gap", MITRE_GAP),))
    return joint, tenons, [tip], cuts


def _through_joint(end: RailEnd, far: float, style: str) -> tuple[Joint, list, list, list]:
    """Through, wedged or keyed tenon; ``far`` is the host's outer face."""
    a0, a1 = end.across_range
    h0, h1 = end.height_range
    stock = a1 - a0
    thickness = tenon_thickness(stock) if style != "tusk" else \
        min(CHISEL_SIZES, key=lambda size: (abs(size - TUSK_SHARE * stock), -size))
    centre = (a0 + a1) / 2
    across = (centre - thickness / 2, centre + thickness / 2)
    shoulder = bottom_shoulder(h1 - h0)
    m0, m1 = h0 + shoulder, h1 - shoulder
    depth = abs(far - end.shoulder)
    width = m1 - m0
    over = OVERSHOOT
    tenons, rail_cuts, host_cuts, extras, details = [], [], [], [], []
    visible: tuple = ()
    inner = _along(end, end.shoulder, depth)
    if style == "wedged":
        kerf_depth = float(round(KERF_SHARE * depth))
        start = depth - kerf_depth
        flare = max(1.0, round(2 * kerf_depth * math.tan(math.radians(WEDGE_ANGLE))) / 2)
        inset = max(MIN_KERF_INSET, float(round(KERF_INSET * width)))
        slope = flare / kerf_depth

        def spread(s: float) -> float:
            return max(0.0, s - start) * slope
        # The spread tenon and its flared mortise are not convex: a straight part and a flared part each.
        tenons.append(_side_prism(end, [(-1.0, m0), (start, m0), (start, m1), (-1.0, m1)], across))
        tenons.append(_side_prism(end, [(start, m0), (depth, m0 - flare), (depth, m1 + flare), (start, m1)], across))
        inserted = (_side_prism(end, [(0.0, m0), (start, m0), (start, m1), (0.0, m1)], across), tenons[-1])
        out = depth + over
        mortise = _side_prism(end, [(-over, m0), (start, m0), (start, m1), (-over, m1)], across)
        host_cuts += [mortise, _side_prism(end, [(start, m0), (out, m0 - spread(out)), (out, m1 + spread(out)),
                                                 (start, m1)], across)]
        wide = (across[0] - over, across[1] + over)
        for index, (base, sign) in enumerate(((m0 + inset, -1), (m1 - inset, 1)), 1):
            # The kerf opened by its wedge: the finger side moves out with the spread, the middle stays.
            if sign < 0:
                kerf = [(start, base), (start, base + WEDGE_KERF), (out, base + WEDGE_KERF), (out, base - spread(out))]
                wedge = [(start, base), (start, base + WEDGE_KERF), (depth, base + WEDGE_KERF),
                         (depth, base - flare)]
            else:
                kerf = [(start, base - WEDGE_KERF), (start, base), (out, base + spread(out)), (out, base - WEDGE_KERF)]
                wedge = [(start, base - WEDGE_KERF), (start, base), (depth, base + flare), (depth, base - WEDGE_KERF)]
            rail_cuts.append(_side_prism(end, kerf, wide))
            extras.append(JointExtra("wedge", index, _side_prism(end, wedge, across),
                                     (kerf_depth, thickness, WEDGE_KERF + flare)))
        details = [("kerf_depth", kerf_depth), ("flare", flare), ("kerf_inset", inset), ("kerf", WEDGE_KERF),
                   ("wedge_angle", WEDGE_ANGLE)]
        mortise_main = mortise
    else:
        ranges = {end.axis: _along(end, end.shoulder - end.sign * 1.0, depth + 1.0), end.across: across,
                  end.height: (m0, m1)}
        tenons.append(_box(ranges, 0.0, (0.0, 0.0)))
        ranges[end.axis] = inner
        inserted = (_box(ranges, 0.0, (0.0, 0.0)),)
        ranges[end.axis] = _along(end, end.shoulder - end.sign * over, depth + 2 * over)
        mortise_main = _box(ranges, 0.0, (0.0, 0.0))
        host_cuts.append(mortise_main)
    if style == "tusk":
        key_thickness = float(max(6, min(CHISEL_SIZES, key=lambda size: (abs(size - KEY_SHARE * thickness), -size))))
        taper = math.tan(math.radians(KEY_ANGLE))
        middle = (m0 + m1) / 2
        low, high = m0 - KEY_REVEAL, m1 + KEY_REVEAL
        # The key's width at mid-height, chosen so its top end is a whole millimetre.
        key_width = math.ceil(KEY_WIDTH_SHARE * width + (high - middle) * taper) - (high - middle) * taper

        def edge(h: float) -> float:
            """The key's slanted edge (it widens upwards), as distance from the shoulder."""
            return depth + key_width + (h - middle) * taper
        tip = math.ceil(edge(m1) + TUSK_END)
        projection = tip - depth
        ranges = {end.axis: _along(end, end.shoulder + end.sign * depth, projection), end.across: across,
                  end.height: (m0, m1)}
        visible = (_box(ranges, 0.0, (0.0, 0.0)),)          # the part standing out past the leg
        key_across = (centre - key_thickness / 2, centre + key_thickness / 2)
        rail_cuts.append(_side_prism(end, [(depth - KEY_DRAW, m0 - over), (edge(m0 - over), m0 - over),
                                           (edge(m1 + over), m1 + over), (depth - KEY_DRAW, m1 + over)], key_across))
        key = _side_prism(end, [(depth, low), (edge(low), low), (edge(high), high), (depth, high)], key_across)
        extras.append(JointExtra("key", 1, key, (high - low, round(edge(high) - depth, 1), key_thickness)))
        details = [("projection", round(projection, 1)), ("key_thickness", key_thickness),
                   ("key_width", round(edge(high) - depth, 1)), ("key_length", high - low), ("key_angle", KEY_ANGLE),
                   ("draw", KEY_DRAW), ("end", TUSK_END)]
    cheek = (stock - thickness) / 2
    joint = Joint(end.kind, end.rail, end.host, thickness, width, depth, (cheek, shoulder, shoulder),
                  across=across, span=(m0, m1), mortise=mortise_main, tenons=tuple(inserted), end=end, style=style,
                  extras=tuple(extras), details=tuple(details), visible=visible)
    return joint, tenons, rail_cuts, host_cuts


def wedged_height(height: float) -> bool:
    """Whether a rail this high takes a wedged tenon: two fingers and a middle at least MIN_KERF_INSET thick."""
    width = height - 2 * bottom_shoulder(height)
    inset = max(MIN_KERF_INSET, float(round(KERF_INSET * width)))
    return width - 2 * inset - 2 * WEDGE_KERF >= MIN_KERF_INSET - 1e-9


def preferred_length(host_depth: float) -> float:
    return float(min(MAX_TENON, max(MIN_TENON, round(TENON_SHARE * host_depth))))


def reach_limit(end: RailEnd, host_far: float, others: list[RailEnd]) -> float:
    """Longest tenon/dowel hole that keeps ``MIN_WALL`` before the host's far face and ``MIN_GAP``
    from every perpendicular joint in the same host whose height range overlaps."""
    limit = abs(host_far - end.shoulder) - MORTISE_EXTRA - MIN_WALL
    if end.kind == "dowel":
        limit += MORTISE_EXTRA   # dowel holes have no extra depth
    own = _occupied_height(end)
    for other in others:
        if other is end or other.host != end.host or other.axis != end.across or other.across != end.axis \
                or other.tilt != end.tilt:
            continue
        low, high = _occupied_height(other)
        if min(own[1], high) - max(own[0], low) <= 0:
            continue
        p0, p1 = _occupied_across(other)
        room = (end.shoulder - p1) if end.sign < 0 else (p0 - end.shoulder)
        extra = 0.0 if end.kind == "dowel" else MORTISE_EXTRA
        limit = min(limit, room - extra - MIN_GAP)
    return limit


def _occupied_height(end: RailEnd) -> tuple[float, float]:
    if end.kind == "dowel":
        h0, h1 = end.height_range
        a0, a1 = end.across_range
        diameter, positions = dowel_row(h0, h1, a1 - a0)
        return positions[0] - diameter / 2, positions[-1] + diameter / 2
    _, heights = tenon_section(end, tenon_thickness(end.across_range[1] - end.across_range[0]))
    return heights[0][0], heights[-1][1]


def _occupied_across(end: RailEnd) -> tuple[float, float]:
    a0, a1 = end.across_range
    centre = (a0 + a1) / 2
    if end.kind == "dowel":
        half = dowel_row(*end.height_range, a1 - a0)[0] / 2
    elif end.kind == "stub":
        half = (a1 - a0) / 2
    else:
        half = tenon_thickness(a1 - a0) / 2
    return centre - half, centre + half
