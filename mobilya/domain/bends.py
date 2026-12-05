"""Kerf-bent edges (November 2026): a board bent round one of the twelve edges of a cabinet by grooves in its inner face.

A cabinet edge is named by the two faces it joins: the four vertical ones (``front_left``, ``front_right``,
``back_left``, ``back_right``) and the eight horizontal ones (``top_left`` … ``bottom_back``). At a vertical edge the
side bends round towards the front (or the back); at the top or bottom edges of the sides either the side bends into
the top (bottom) or the top (bottom) bends down (up) into the side (``board``); at the front and back edges of the top
and bottom the top (bottom) bends down (up). The bent board goes on round a quarter circle of ``radius`` (outside) and
then ``extend`` mm along the other face, or as far as the board it replaces reached (``extend="far"``). Where its run
meets another board edge to edge the two are doweled (``join="dowel"``) or only glued (``"glue"``).

The board is one flat blank: its inner face gets grooves across its whole width (kerfs), ``kerf_width`` wide (the
cutter's diameter or the saw blade), ``kerf_pitch`` apart (centre to centre), as deep as the board less ``kerf_skin``
(the skin left on the outer face). The kerfs close as the board is bent; the fewest close a radius of
``kerf_pitch × depth ÷ kerf_width`` (``min_radius``), a tighter bend would crack the skin. Inside the arc a bend can
take ``support`` formers (quarter discs glued under the arc: "support arcs") and a lining of flexible board ``cover``
mm thick that hides the kerfs.

Everything else follows the bend (``Cabinet._bend_parts``): the bent board's straight part (its box) starts where the
arc ends; a board lying across the arc's plane (a shelf at a vertical edge, the back at a top edge) loses the corner
the arc takes (its outline, ``board_shape``); a board along the run gets shorter; the doors start beside, below or
above the bend. The cut list takes the flat blank (``developed``), the router programs its kerfs, the 3D model, the
sections and the drawings the arc with its kerfs as the bent board has them (``kerf_outlines``, December 2026: the
teeth between the kerfs turn but keep their parallel walls). Pure Python: no FreeCAD, no Qt.

Geometry of one bend (``PartBend``): ``t`` is the bent board's thickness axis, ``a`` the axis its straight part runs
along to the bend, ``h`` the third one (the kerfs run along it). ``s1`` is +1 when the cabinet's inside lies towards +t
from the board's outer face, ``s2`` +1 when the bend is at the board's low end along ``a``. In the bend's own frame
(``corner_path``) the cabinet's corner is (0, 0), the inside towards +x (along t) and +y (along a), the arc's centre
at (radius, radius); the straight part lies at x in [0, T], y >= radius, the run at y in [0, T], x in [radius,
radius + extend].
"""
from dataclasses import dataclass
import math

from mobilya.i18n import tr

VERTICAL = ("front_left", "front_right", "back_left", "back_right")
HORIZONTAL = ("top_left", "top_right", "top_front", "top_back", "bottom_left", "bottom_right", "bottom_front",
              "bottom_back")
EDGES = VERTICAL + HORIZONTAL
JOINS = ("dowel", "glue")
KERF_WIDTH = 6.0                # mm: the cutter's diameter (the width of a kerf)
KERF_PITCH = 10.0               # mm: centre to centre
KERF_SKIN = 2.0                 # mm: what is left of the board on the outer face
MIN_STRAIGHT = 50.0             # mm: a bent board keeps at least this much straight between two bends
MIN_GAP = 0.5                   # mm: a kerf drawn this wide at least where it has closed (3D, drawings)
MAX_SUPPORTS = 9
COVER_RANGE = (2.0, 10.0)       # mm: a lining of flexible board inside the arc
EPS = 1e-6
AXES = "XYZ"


def edge_name(edge: str) -> str:
    return {"front_left": tr("Front left edge"), "front_right": tr("Front right edge"),
            "back_left": tr("Back left edge"), "back_right": tr("Back right edge"),
            "top_left": tr("Top left edge"), "top_right": tr("Top right edge"),
            "top_front": tr("Top front edge"), "top_back": tr("Top back edge"),
            "bottom_left": tr("Bottom left edge"), "bottom_right": tr("Bottom right edge"),
            "bottom_front": tr("Bottom front edge"), "bottom_back": tr("Bottom back edge")}.get(edge, edge)


def boards_of(edge: str) -> tuple[str, ...]:
    """The boards that can bend round an edge, the usual one first: a side at a vertical edge, the side or the top
    (bottom) at the top (bottom) edges of the sides, the top (bottom) at its front and back edges."""
    first, second = edge.split("_")
    if edge in VERTICAL:
        return (second,)
    if second in ("left", "right"):
        return second, first
    return (first,)


def vertices(edge: str) -> set[tuple[str, str, str]]:
    """The two corners of the cabinet an edge joins, as (left|right, front|back, top|bottom)."""
    words = edge.split("_")
    xs = [w for w in words if w in ("left", "right")] or ["left", "right"]
    ys = [w for w in words if w in ("front", "back")] or ["front", "back"]
    zs = [w for w in words if w in ("top", "bottom")] or ["top", "bottom"]
    return {(x, y, z) for x in xs for y in ys for z in zs}


@dataclass(frozen=True)
class Bend:
    edge: str                   # one of EDGES
    radius: float               # mm, outside
    extend: float | str = 0.0   # mm the bent board runs on past the arc, or "far": as far as the board it replaces
    board: str = ""             # the board that bends ("" = the usual one, ``boards_of``)
    join: str = "dowel"         # where the run meets another board edge to edge: dowels, or glue only
    support: int = 0            # formers under the arc
    cover: float = 0.0          # mm: a lining of flexible board inside the arc (0 = none)

    @property
    def bent(self) -> str:
        """The role of the board that bends."""
        return self.board or boards_of(self.edge)[0]

    @property
    def side(self) -> str:
        """Kept for the vertical edges: the side that bends."""
        return self.edge.split("_")[1]

    @property
    def end(self) -> str:
        """Kept for the vertical edges: front or back."""
        return self.edge.split("_")[0]

    @property
    def far(self) -> bool:
        return self.extend == "far"

    @property
    def run(self) -> float:
        """The run past the arc in mm, 0 for "far" (resolved when the parts are made)."""
        return 0.0 if self.far else float(self.extend)

    def text(self) -> str:
        words = f"{self.edge} radius={self.radius:g}"
        if self.far:
            words += " extend=far"
        elif self.extend:
            words += f" extend={float(self.extend):g}"
        if self.board and self.board != boards_of(self.edge)[0]:
            words += f" board={self.board}"
        if self.join != "dowel":
            words += f" join={self.join}"
        if self.support:
            words += f" support={self.support}"
        if self.cover:
            words += f" cover={self.cover:g}"
        return words


def _bad(text: str) -> ValueError:
    return ValueError(tr("A bent edge is written as front_left radius=150 extend=0: {bend}", bend=str(text)[:60]))


def _number(text: str, value: str) -> float:
    try:
        number = float(value.replace(",", "."))
    except ValueError:
        raise _bad(text) from None
    if not math.isfinite(number) or number < 0:
        raise _bad(text)
    return round(number, 1)


def parse_one(text: str) -> Bend:
    words = str(text).split()
    if not words or words[0] not in EDGES:
        raise _bad(text)
    edge = words[0]
    values: dict[str, object] = {}
    for word in words[1:]:
        name, separator, value = word.partition("=")
        if not separator or name not in ("radius", "extend", "board", "join", "support", "cover") or name in values:
            raise _bad(text)
        if name == "board":
            if value not in boards_of(edge):
                raise _bad(text)
            values[name] = value
        elif name == "join":
            if value not in JOINS:
                raise _bad(text)
            values[name] = value
        elif name == "extend" and value == "far":
            values[name] = "far"
        elif name == "support":
            if not value.isdigit() or int(value) > MAX_SUPPORTS:
                raise _bad(text)
            values[name] = int(value)
        else:
            values[name] = _number(text, value)
    if "radius" not in values:
        raise _bad(text)
    cover = float(values.get("cover", 0.0))
    if cover and not COVER_RANGE[0] <= cover <= COVER_RANGE[1]:
        raise ValueError(tr("The lining inside the arc is {low}–{high} mm thick.", low=f"{COVER_RANGE[0]:g}",
                            high=f"{COVER_RANGE[1]:g}"))
    board = str(values.get("board", ""))
    if values.get("extend") == "far" and (edge in VERTICAL or edge.split("_")[1] in ("front", "back")):
        raise ValueError(tr("{edge}: only a bend at a top or bottom edge of the sides runs on to the far side.",
                            edge=edge_name(edge)))
    return Bend(edge, float(values["radius"]), values.get("extend", 0.0),
                "" if board == boards_of(edge)[0] else board, str(values.get("join", "dowel")),
                int(values.get("support", 0)), cover)


def parse(value: object) -> tuple[str, ...]:
    """``"front_left radius=150;top_right radius=80"``, a list of such texts or ``()`` → the canonical texts, one per
    edge, in the order of ``EDGES``. Two bent edges meeting at a corner of the cabinet are refused."""
    if value is None or value == "":
        return ()
    if isinstance(value, str):
        items = [item for item in value.split(";") if item.strip()]
    elif isinstance(value, (list, tuple)):
        items = [item.text() if isinstance(item, Bend) else str(item) for item in value if str(item).strip()]
    else:
        raise _bad(value)
    bends: dict[str, Bend] = {}
    for item in items:
        bend = parse_one(item)
        if bend.edge in bends:
            raise ValueError(tr("{edge} is bent twice.", edge=edge_name(bend.edge)))
        for other in bends:
            if vertices(other) & vertices(bend.edge):
                raise ValueError(tr("{first} and {second} meet at a corner of the cabinet: only one of them can be "
                                    "bent.", first=edge_name(other), second=edge_name(bend.edge)))
        bends[bend.edge] = bend
    return tuple(bends[edge].text() for edge in EDGES if edge in bends)


def bends_of(texts: tuple) -> tuple[Bend, ...]:
    return tuple(parse_one(text) for text in texts)


def min_radius(thickness: float, width: float, pitch: float, skin: float) -> float:
    """The tightest outer radius the kerfs close: their total width takes up the inner face's shortening."""
    return pitch * (thickness - skin) / width + skin / 2


@dataclass(frozen=True)
class Kerfs:
    count: int
    pitch: float                # as cut, centre to centre (the arc shared out evenly)
    width: float
    depth: float
    arc: float                  # mm of the flat board the arc takes (measured in its skin)
    radius: float               # outside

    def centres(self) -> list[float]:
        """Where the kerfs are, from where the arc starts at the straight part, along the flat board."""
        return [(k + 0.5) * self.pitch for k in range(self.count)]

    def gap(self) -> float:
        """About how wide a kerf stays open at the inner face once the board is bent (``kerf_outlines`` draws it)."""
        return max(MIN_GAP, self.width - self.depth * (math.pi / 2) / self.count)

    def text(self) -> str:
        return tr("{count} kerfs {width} mm wide, {pitch} mm apart, {depth} mm deep", count=self.count,
                  width=f"{self.width:g}", pitch=f"{self.pitch:.1f}", depth=f"{self.depth:g}")


def kerfs(radius: float, thickness: float, width: float, pitch: float, skin: float) -> Kerfs:
    arc = math.pi / 2 * (radius - skin / 2)
    count = max(1, round(arc / pitch))
    return Kerfs(count, arc / count, width, thickness - skin, arc, radius)


# ------------------------------------------------------------------------------------------------ the bent board
def geometry(edge: str, board: str) -> tuple[int, int, int, int]:
    """(t, a, s1, s2) of a board bending round an edge (see the module's words)."""
    first, second = edge.split("_")
    if board in ("left", "right"):
        s1 = 1 if board == "left" else -1
        if edge in VERTICAL:
            return 0, 1, s1, 1 if first == "front" else -1
        return 0, 2, s1, -1 if first == "top" else 1
    s1 = -1 if board == "top" else 1
    if second in ("left", "right"):
        return 2, 0, s1, 1 if second == "left" else -1
    return 2, 1, s1, 1 if second == "front" else -1


@dataclass(frozen=True)
class PartBend:
    """A bend on a board (``CabinetPart.bends``): the board's box is its straight part, the arc and the run past it
    stand at its low (``s2`` = +1) or high end along axis ``a``."""
    edge: str
    t: int
    a: int
    s1: int
    s2: int
    radius: float
    extend: float               # resolved (a "far" run as long as the board it replaces)
    thickness: float
    kerfs: Kerfs
    join: str = "dowel"
    meets: str = ""             # the board the run's end meets ("" = none); ``far``: the board beyond the one replaced
    far: bool = False
    cover: float = 0.0

    @property
    def h(self) -> int:
        return 3 - self.t - self.a

    # the vertical edges' words (stage 1)
    @property
    def sx(self) -> int:
        return self.s1

    @property
    def sy(self) -> int:
        return self.s2

    @property
    def end(self) -> str:
        """The board end the bend stands at: front/back, left/right or bottom/top."""
        return (("left", "right"), ("front", "back"), ("bottom", "top"))[self.a][0 if self.s2 > 0 else 1]

    @property
    def inner_face(self) -> str:
        return AXES[self.t] + ("+" if self.s1 > 0 else "-")

    @property
    def end_face(self) -> str:
        """The face of the box at the bend (in the flat blank: the run's end)."""
        return AXES[self.a] + ("-" if self.s2 > 0 else "+")

    def corner(self, part) -> tuple[float, float]:
        """The cabinet's corner the bend rounds, as (t, a) coordinates."""
        t = part.position[self.t] if self.s1 > 0 else part.position[self.t] + part.size[self.t]
        a = part.position[self.a] - self.radius if self.s2 > 0 else \
            part.position[self.a] + part.size[self.a] + self.radius
        return t, a

    def centre(self, part) -> tuple[float, float]:
        t, a = self.corner(part)
        return t + self.s1 * self.radius, a + self.s2 * self.radius

    @property
    def developed(self) -> float:
        """mm of the flat board past the straight part: the arc and the run after it."""
        return self.kerfs.arc + self.extend

    def span(self, part) -> tuple[float, float]:
        """The board's extent along h (the kerfs' length)."""
        return part.position[self.h], part.position[self.h] + part.size[self.h]

    def at(self, part, along: float, depth: float) -> tuple[tuple[float, float], tuple[float, float]]:
        """The point ``along`` mm of the flat blank past the straight part's end and ``depth`` mm in from the outer
        face, as (t, a), with the direction along the board there (away from the straight part)."""
        ct, ca = self.centre(part)
        middle = self.radius - self.thickness / 2 if self.kerfs.arc <= 0 else self.kerfs.arc / (math.pi / 2)
        if along <= self.kerfs.arc + EPS:
            angle = min(math.pi / 2, max(0.0, along / middle))
            # from the straight part (towards -s1 along t from the centre) round to the run (towards -s2 along a)
            u, v = -math.cos(angle), -math.sin(angle)           # in the bend's frame, from the centre
            r = self.radius - depth
            point = (ct + self.s1 * r * u, ca + self.s2 * r * v)
            tangent = (self.s1 * math.sin(angle), -self.s2 * math.cos(angle))
            return point, tangent
        run = along - self.kerfs.arc
        corner_a = ca - self.s2 * self.radius
        return (ct + self.s1 * run, corner_a + self.s2 * depth), (float(self.s1), 0.0)


def _sweep(bend) -> tuple[float, int]:
    """(the angle towards the straight part, +1/-1 the way round to the run) of a bend, round its centre in (t, a)."""
    start = math.atan2(0, -bend.s1)
    finish = math.atan2(-bend.s2, 0)
    return start, 1 if ((finish - start + math.pi) % (2 * math.pi) - math.pi) > 0 else -1


def kerf_outlines(bend, part, overshoot: float = 0.0, bottom_steps: int = 4) -> list[tuple[tuple[float, float], ...]]:
    """December 2026: the kerfs of a bend as the bent board has them, each as (t, a) points: its mouth on the arc's
    inner face, down one wall to the skin, along the bottom (an arc ``kerf_skin`` in from the outer face) and up the
    other wall to its other mouth corner.

    The kerfs are cut with parallel walls, ``width`` wide, ``pitch`` apart (the flat blank, the router's grooves);
    bending turns the pieces between them (the teeth) but does not bend them: each tooth keeps its parallel walls and
    its ``pitch − width`` from its tip to its root, the tooth at either end stays square to the straight part (the
    run). So every kerf is as wide as the cutter at its bottom and closes towards its mouth, the skin under every
    kerf is the same ``kerf_skin``. The teeth turn round the skin's middle (``Kerfs.arc`` is measured there).
    ``overshoot``: the mouth corners carried on that far along their walls out of the board (a cutting tool)."""
    kerfs = bend.kerfs
    if kerfs.count < 1 or kerfs.arc <= 0:
        return []
    ct, ca = bend.centre(part)
    r, th = bend.radius, bend.thickness
    skin = th - kerfs.depth
    middle = kerfs.arc / (math.pi / 2)
    start, turn = _sweep(bend)
    half = (kerfs.pitch - kerfs.width) / 2          # half a tooth
    inner, bottom = r - th, r - skin

    def point(angle: float, along: float, offset: float) -> tuple[float, float]:
        """``along`` the radius at ``angle`` and ``offset`` across it (towards the run)."""
        return (ct + along * math.cos(angle) - turn * offset * math.sin(angle),
                ca + along * math.sin(angle) + turn * offset * math.cos(angle))

    def on_wall(angle: float, offset: float, radius: float) -> float:
        return math.sqrt(max(0.0, radius * radius - offset * offset))

    found = []
    for k in range(kerfs.count):
        first = start + turn * k * kerfs.pitch / middle          # the tooth before the kerf (the straight part's end)
        second = start + turn * (k + 1) * kerfs.pitch / middle   # the tooth after it (the run's end)
        mouth_a = point(first, on_wall(first, half, inner) - overshoot, half)
        mouth_b = point(second, on_wall(second, half, inner) - overshoot, -half)
        across = math.hypot(mouth_b[0] - mouth_a[0], mouth_b[1] - mouth_a[1])
        ahead = ((mouth_b[0] - mouth_a[0]) * -math.sin((first + second) / 2) +
                 (mouth_b[1] - mouth_a[1]) * math.cos((first + second) / 2)) * turn
        if ahead < MIN_GAP or across < MIN_GAP:     # closed tighter than a radius allows: keep a sliver open
            between = (first + second) / 2
            mouth_a = point(between, inner - overshoot, -MIN_GAP / 2)
            mouth_b = point(between, inner - overshoot, MIN_GAP / 2)
        foot_a = point(first, on_wall(first, half, bottom), half)
        foot_b = point(second, on_wall(second, half, bottom), -half)
        angle_a = math.atan2(foot_a[1] - ca, foot_a[0] - ct)
        angle_b = math.atan2(foot_b[1] - ca, foot_b[0] - ct)
        sweep = (angle_b - angle_a + math.pi) % (2 * math.pi) - math.pi
        floor = [(ct + bottom * math.cos(angle_a + sweep * i / bottom_steps),
                  ca + bottom * math.sin(angle_a + sweep * i / bottom_steps)) for i in range(1, bottom_steps)]
        found.append((mouth_a, foot_a, *floor, foot_b, mouth_b))
    return found


def kerf_area(outline) -> float:
    """The area of a kerf's outline (``kerf_outlines``)."""
    points = list(outline)
    return abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(points, points[1:] + points[:1]))) / 2


def profile(part, step: float = math.radians(5), kerfs: bool = False) -> list[tuple[float, float]]:
    """The bent board's cross-section (its straight part, its arcs and their runs) as (t, a) points, anticlockwise in
    that plane; with ``kerfs`` its inner face goes in and out of every kerf (``kerf_outlines``)."""
    t, a = part.bends[0].t, part.bends[0].a
    t0, a0 = part.position[t], part.position[a]
    t1, a1 = t0 + part.size[t], a0 + part.size[a]
    low = next((b for b in part.bends if b.s2 > 0), None)
    high = next((b for b in part.bends if b.s2 < 0), None)
    s1 = part.bends[0].s1
    outer, inner = (t0, t1) if s1 > 0 else (t1, t0)

    def end_points(bend, at_a) -> list[tuple[float, float]]:
        """From the outer face round the arc, along the run and back along the inner face (or straight across)."""
        if bend is None:
            return [(outer, at_a), (inner, at_a)]
        ct, ca = bend.centre(part)
        r, th = bend.radius, bend.thickness
        b0 = math.atan2(0, -s1)                         # towards the straight part
        b1 = math.atan2(-bend.s2, 0)                    # towards the run
        sweep = (b1 - b0 + math.pi) % (2 * math.pi) - math.pi
        count = max(2, math.ceil(abs(sweep) / step))
        outer_arc = [(ct + r * math.cos(b0 + sweep * i / count), ca + r * math.sin(b0 + sweep * i / count))
                     for i in range(count + 1)]
        inner_arc = [(ct + (r - th) * math.cos(b0 + sweep * i / count),
                      ca + (r - th) * math.sin(b0 + sweep * i / count)) for i in range(count + 1)]
        if kerfs:
            inner_arc = _with_kerfs(inner_arc, kerf_outlines(bend, part), (ct, ca), b0, sweep)
        et = ct + s1 * bend.extend
        corner_a = ca - bend.s2 * r
        run = [(et, corner_a), (et, corner_a + bend.s2 * th)] if bend.extend > EPS else []
        return outer_arc + run + inner_arc[::-1]
    points = end_points(low, a0) + end_points(high, a1)[::-1]
    area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(points, points[1:] + points[:1]))
    return points if area > 0 else points[::-1]


def _with_kerfs(arc: list, outlines: list, centre: tuple, start: float, sweep: float) -> list:
    """The inner face's arc (points from ``start`` round ``sweep``) going in and out of the kerfs on it."""
    def progress(p) -> float:
        turned = math.atan2(p[1] - centre[1], p[0] - centre[0]) - start
        return ((turned + math.pi) % (2 * math.pi) - math.pi) * (1 if sweep > 0 else -1)
    result = [arc[0]]
    rest = arc[1:]
    for outline in outlines:
        opens, shuts = progress(outline[0]), progress(outline[-1])
        while rest and progress(rest[0]) < opens - EPS:
            result.append(rest.pop(0))
        result += list(outline)
        while rest and progress(rest[0]) <= shuts + EPS:
            rest.pop(0)
    return result + rest


def plan_outline(part, step: float = math.radians(5)) -> list[tuple[float, float]]:
    """A side bent round a vertical edge seen from above: ``profile`` in (x, y)."""
    return profile(part, step)


def world(t: int, a: int, point: tuple[float, float], h_value: float) -> tuple[float, float, float]:
    xyz = [0.0, 0.0, 0.0]
    xyz[t], xyz[a], xyz[3 - t - a] = point[0], point[1], h_value
    return tuple(xyz)


# ------------------------------------------------------------------------------------------------ inside the arc
@dataclass(frozen=True)
class ArcPiece:
    """A lining of flexible board inside an arc (``CabinetPart.arc``): a quarter ring round ``centre`` (t, a) from
    ``inner`` to ``outer`` radius, towards -s1 along t and -s2 along a from the centre, along h over the part's box."""
    t: int
    a: int
    s1: int
    s2: int
    centre: tuple[float, float]
    inner: float
    outer: float

    @property
    def h(self) -> int:
        return 3 - self.t - self.a

    @property
    def thickness(self) -> float:
        return self.outer - self.inner

    @property
    def length(self) -> float:
        """The flat blank's length round the arc (measured at its middle)."""
        return math.pi / 2 * (self.inner + self.outer) / 2

    def profile(self, step: float = math.radians(5)) -> list[tuple[float, float]]:
        ct, ca = self.centre
        b0 = math.atan2(0, -self.s1)
        b1 = math.atan2(-self.s2, 0)
        sweep = (b1 - b0 + math.pi) % (2 * math.pi) - math.pi
        count = max(2, math.ceil(abs(sweep) / step))
        ring = [(ct + self.outer * math.cos(b0 + sweep * i / count), ca + self.outer * math.sin(b0 + sweep * i / count))
                for i in range(count + 1)]
        ring += [(ct + self.inner * math.cos(b0 + sweep * i / count), ca + self.inner * math.sin(b0 + sweep * i / count))
                 for i in range(count, -1, -1)]
        area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(ring, ring[1:] + ring[:1]))
        return ring if area > 0 else ring[::-1]


def section_outline(part, step: float = math.radians(5), kerfs: bool = False) -> list[tuple[float, float]]:
    """A bent board's or an arc lining's cross-section as (t, a) points; ``kerfs``: a bent board's with its kerfs."""
    arc = getattr(part, "arc", None)
    return arc.profile(step) if arc is not None else profile(part, step, kerfs)


def bend_axes(part) -> tuple[int, int]:
    """(t, a) of a bent board's or an arc lining's cross-section."""
    arc = getattr(part, "arc", None)
    if arc is not None:
        return arc.t, arc.a
    return part.bends[0].t, part.bends[0].a


# ------------------------------------------------------------------------------------------------ other boards
def corner_path(a: float, b: float, radius: float, rho: float, extend: float = 0.0,
                run: float | None = None) -> tuple[list[tuple[float, float]], set[int]]:
    """What a board keeps at its corner beside a bend, in the bend's own frame: the cabinet's corner at (0, 0), its
    inside towards +x and +y, the arc's centre at (radius, radius). The board's corner is (a, b); ``rho`` the radius
    the board stops at (the arc's inner face, or its outer face for a top lying over the sides); ``run``: how far the
    run past the arc reaches in from the front (its thickness; None: the board is above or below it).

    Returns the corners from the board's edge x = a (going towards y = b) to its edge y = b, and the indices i of the
    edges (corner i to i + 1) that are arcs round (radius, radius)."""
    r = radius
    run_y = run if run is not None else None
    if a >= r - EPS:
        if run_y is not None and extend > EPS and a < r + extend - EPS and b < run_y - EPS:
            return [(a, run_y), (r + extend, run_y), (r + extend, b)], set()
        return [(a, b)], set()
    if b >= r - EPS:
        return [(a, b)], set()
    points: list[tuple[float, float]] = []
    arcs: set[int] = set()
    across = r - a
    if across <= rho + EPS:
        y_left = r - math.sqrt(max(0.0, rho * rho - across * across))
        if y_left <= b + EPS:                   # the corner is inside the arc: nothing taken
            return [(a, b)], set()
        points.append((a, y_left))
    else:                                       # the arc does not reach this edge: along y = radius to it
        points += [(a, r), (r - rho, r)]
    down = r - b
    arcs.add(len(points) - 1)
    if down <= rho + EPS:
        points.append((r - math.sqrt(max(0.0, rho * rho - down * down)), b))
    else:                                       # under the arc: its end, then the run past it or straight down
        points.append((r, r - rho))
        if run_y is not None and extend > EPS:
            points += [(r + extend, r - rho), (r + extend, b)]
        else:
            points.append((r, b))
    return points, arcs


def bulge(p: tuple, q: tuple, centre: tuple) -> float:
    """The bulge (``board_shape``) of the shorter arc round ``centre`` from p to q."""
    sweep = math.atan2(q[1] - centre[1], q[0] - centre[0]) - math.atan2(p[1] - centre[1], p[0] - centre[0])
    sweep = (sweep + math.pi) % (2 * math.pi) - math.pi
    return math.tan(sweep / 4)


def outline_words(part, vertices: list) -> str:
    """``board_shape`` outline words of a board: ``vertices`` are (x, y, z) points with the (x, y, z) centre of the arc
    from that vertex to the next (or None), anticlockwise or not; returned anticlockwise in the board's own (length,
    width) frame, with the bulges worked out there."""
    from .operations import board_axes
    _, length, width = board_axes(part.size, part.thickness_axis)

    def local(xyz):
        return xyz[length] - part.position[length], xyz[width] - part.position[width]
    points = [local(p) for p, _ in vertices]
    centres = [local(c) if c is not None else None for _, c in vertices]
    area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(points, points[1:] + points[:1]))
    if area < 0:
        n = len(points)
        points = points[::-1]
        centres = [centres[(n - 2 - j) % n] for j in range(n)]
    words = []
    for j, point in enumerate(points):
        centre = centres[j]
        curve = bulge(point, points[(j + 1) % len(points)], centre) if centre is not None else 0.0
        words.append(f"{point[0]:.3f},{point[1]:.3f}" + (f",{curve:.6f}" if abs(curve) > 1e-9 else ""))
    return "outline " + " ".join(words)


__all__ = ["AXES", "ArcPiece", "Bend", "COVER_RANGE", "EDGES", "HORIZONTAL", "JOINS", "KERF_PITCH", "KERF_SKIN",
           "KERF_WIDTH", "Kerfs", "MAX_SUPPORTS", "MIN_STRAIGHT", "PartBend", "VERTICAL", "boards_of", "bends_of",
           "bulge", "corner_path", "edge_name", "geometry", "kerf_area", "kerf_outlines", "kerfs", "min_radius",
           "outline_words", "parse", "parse_one", "plan_outline", "profile", "bend_axes", "section_outline", "vertices",
           "world"]
