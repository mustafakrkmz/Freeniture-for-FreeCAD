"""What a CNC machine does on one face of a panel (stage E3), and the user's machine profile.

A ``FaceJob`` is the neutral description of one face: its size and thickness, drilled holes
(``Bore``) and milled rectangles (``Area``: back-panel grooves, worktop cut-outs and bolt pockets),
in face coordinates: seen from outside as in the drilling plan, (0,0) the lower-left corner, X to
the right, Y up, millimetres. The DXF, G-code and SVG writers all start from it, so they cannot
disagree. Worktop boards get two jobs: the top face (cut-outs, cut from the decor side) and the
bottom face (bolt pockets for the joints, routed from below).

A ``MachineProfile`` says how a machine wants those coordinates (origin corner, mirrored or not,
long side along X, units), its layer names and, for G-code, the dialect, tools, feeds and safety
heights. The default profile reproduces the DXF files of the earlier stages exactly.
E++ adds the horizontal drilling unit (``HorizontalDrill``: drills lying along machine X or Y that
drill the edges of a panel lying flat; see ``services/horizontal_cnc.py``), the axis the parts are
turned over about for their second side (``flip_axis``) and how the router sheets are nested
(``router_nesting``: in saw cuts like the sheet plan, or freely).
Stage M adds the router tool number that the EXPERIMENTAL woodWOP MPR files name (``mpr_tool``).
Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import asdict, dataclass, field, replace
import math
from typing import Any, Iterable

from mobilya.domain.drilling import AXIS_INDEX, FaceView
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

# Worktop joint bolts (connector bolts in routed pockets, from below). Check your bolt's data sheet.
BOLT_POCKET_DIAMETER = 35.0
BOLT_POCKET_DEPTH = 20.0         # never deeper than the worktop thickness less 10 mm
BOLT_POCKET_CENTRE = 65.0        # pocket centre from the joint edge
BOLT_SLOT_WIDTH = 12.0           # channel from the pocket to the joint edge, for the bolt
BOLT_INSET = 100.0               # first/last bolt from the ends of a joint (at most a quarter of it)
MIN_POCKET_FLOOR = 10.0


@dataclass(frozen=True)
class Bore:
    """A round hole on the face: drilled (or milled when no drill of its size exists)."""
    x: float
    y: float
    diameter: float
    depth: float
    through: bool = False
    counter_diameter: float = 0.0
    counter_depth: float = 0.0
    angled: tuple[float, float] | None = None   # pocket-hole direction on the face (drilled with a jig)
    name: str = ""
    kind: str = "drill"                         # "drill" | "pocket" (a round pocket, e.g. a worktop bolt)


@dataclass(frozen=True)
class Area:
    """A milled rectangle on the face."""
    kind: str                # "groove" | "cutout" (through) | "pocket"
    x0: float
    y0: float
    x1: float
    y1: float
    depth: float
    through: bool = False
    name: str = ""
    angle: float = 0.0       # K+: the rectangle turned by this many degrees about its centre (a mitre's bolt channel)
    tool: float = 0.0        # a slot of an interlocking joint: the largest cutter for it (its dog-bones' size); 0 any
    shape: str = "rect"      # November 2026: a cut-out "round" or "ellipse": the ellipse inscribed in the rectangle

    @property
    def curved(self) -> bool:
        return self.shape != "rect"

    def oval(self, inset: float = 0.0, tolerance: float = 0.05) -> list[tuple[float, float]]:
        """November 2026: a curved area's ellipse (or, ``inset`` > 0, a cutter's path inside it) as points on the
        face, anticlockwise, not closed (``cabinet.ellipse_points``)."""
        from mobilya.domain.cabinet import ellipse_points
        return ellipse_points((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2, (self.x1 - self.x0) / 2,
                              (self.y1 - self.y0) / 2, inset, tolerance)

    @property
    def mill_width(self) -> float:
        """The widest endmill that may cut it. November 2026: an ellipse's, no wider than its tightest curve (the radius
        b²/a at the ends of its long axis), so the cutter's path inside it stays a smooth curve."""
        width = self.width
        if self.curved:
            a, b = (self.x1 - self.x0) / 2, (self.y1 - self.y0) / 2
            width = min(width, round(2 * min(a, b) ** 2 / max(a, b, 1e-9), 3))
        return min(width, self.tool) if self.tool else width

    @property
    def width(self) -> float:
        return round(min(self.x1 - self.x0, self.y1 - self.y0), 3)

    def corners(self) -> list[tuple[float, float]]:
        """The four corners on the face (anticlockwise), turned by ``angle``."""
        cx, cy = (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2
        a = math.radians(self.angle)
        result = []
        for x, y in ((self.x0, self.y0), (self.x1, self.y0), (self.x1, self.y1), (self.x0, self.y1)):
            dx, dy = x - cx, y - cy
            result.append((cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)))
        return result

    @property
    def length(self) -> float:
        return round(max(self.x1 - self.x0, self.y1 - self.y0), 3)


def square_area(area: Area) -> Area | None:
    """The area as an unturned rectangle when it is turned by a multiple of 90°, else None (a slanted one)."""
    quarter = area.angle / 90.0
    if abs(quarter - round(quarter)) > 1e-6:
        return None
    if round(quarter) % 2 == 0:
        return replace(area, angle=0.0)
    cx, cy, hx, hy = (area.x0 + area.x1) / 2, (area.y0 + area.y1) / 2, (area.x1 - area.x0) / 2, (area.y1 - area.y0) / 2
    return replace(area, x0=cx - hy, y0=cy - hx, x1=cx + hy, y1=cy + hx, angle=0.0)


def moved_area(area: Area, point, bounds: tuple[float, float, float, float] | None = None) -> Area | None:
    """The area under a rigid map of its face (``point``: (u, v) -> (x, y), turning and/or mirroring): centre and
    direction move with it (F02). An unturned area stays an unturned rectangle, clipped to ``bounds``; None when
    nothing of it is left. A turned one keeps its size and is never clipped."""
    if not area.angle:
        (a, b), (c, d) = point(area.x0, area.y0), point(area.x1, area.y1)
        x0, y0, x1, y1 = min(a, c), min(b, d), max(a, c), max(b, d)
        if bounds is not None:
            x0, y0, x1, y1 = max(x0, bounds[0]), max(y0, bounds[1]), min(x1, bounds[2]), min(y1, bounds[3])
        return replace(area, x0=x0, y0=y0, x1=x1, y1=y1) if x1 - x0 > 1e-6 and y1 - y0 > 1e-6 else None
    cx, cy = (area.x0 + area.x1) / 2, (area.y0 + area.y1) / 2
    a = math.radians(area.angle)
    px, py = point(cx, cy)
    qx, qy = point(cx + 1000.0 * math.cos(a), cy + 1000.0 * math.sin(a))   # far along its length: no rounding error
    angle = math.degrees(math.atan2(qy - py, qx - px))
    hx, hy = (area.x1 - area.x0) / 2, (area.y1 - area.y0) / 2
    return replace(area, x0=px - hx, y0=py - hy, x1=px + hx, y1=py + hy, angle=round(angle, 6))


@dataclass(frozen=True)
class FaceJob:
    stem: str                    # file name without the extension
    part_id: str
    title: str                   # "Left side — Right face (inner)"
    width: float
    height: float
    thickness: float             # of the panel (what a through hole goes through)
    material: str
    main: bool                   # a large face (a 3-axis router reaches it); False for an edge
    bores: tuple[Bore, ...] = ()
    areas: tuple[Area, ...] = ()
    band: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)   # band thickness on left, bottom, right, top
    fixture: bool = False        # E+: an edge in the vertical clamp (placed by the profile's edge_x/edge_y)
    outline: tuple = ()          # K+: ((u, v), …) the face's outline when it is not the width × height rectangle
    profiles: tuple = ()         # November 2026: edge profiles (``Profile``): cut with a profile cutter, not here
    designs: tuple = ()          # November 2026: a front's Formniture design (``formniture_link.DesignCut``s)
    shaped: bool = False         # November 2026: ``outline`` is a board's own shape (not a mitred worktop's)


@dataclass(frozen=True)
class Profile:
    """A chamfer, roundover or cove along an edge of the face: the strip of the face it takes, its kind and size and
    the cutter it needs (a profile cutter on the edge: the G-code and woodWOP programs only name it)."""
    kind: str                    # chamfer | roundover | cove
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    name: str = ""
    tool: str = ""

    @property
    def length(self) -> float:
        return round(max(self.x1 - self.x0, self.y1 - self.y0), 3)


def profile_warnings(job: "FaceJob") -> list[str]:
    """The edge profiles a program leaves to the profile cutter, one line each."""
    return [tr("{name} {size} mm along {length} mm: not in this program; cut it with the {tool}.", name=p.name,
               size=f"{p.size:g}", length=f"{p.length:g}", tool=p.tool[:1].lower() + p.tool[1:]) for p in job.profiles]


# ---------------------------------------------------------------------------------------------- builders
def banded_sides(part: Any, view: FaceView) -> tuple[float, float, float, float]:
    """Band thickness on the (left, bottom, right, top) sides of a large face (0 where unbanded); where the banded
    edges are is the part's rule (``CabinetPart.banded_ends``)."""
    own = getattr(part, "banded_sides", None)       # stage BP3: a bound board knows its banded faces
    if own is not None:
        return own(view)
    if not part.band_thickness or view.face[0] != part.thickness_axis:
        return (0.0, 0.0, 0.0, 0.0)
    sides = {"left": 0.0, "bottom": 0.0, "right": 0.0, "top": 0.0}
    for other, end in part.banded_ends():                   # the edge lies at the min/max of this axis
        if other == view.v_axis:
            sides["bottom" if end == "min" else "top"] = part.band_thickness
        else:
            low = "right" if view.flip_u else "left"
            high = "left" if view.flip_u else "right"
            sides[low if end == "min" else high] = part.band_thickness
    return sides["left"], sides["bottom"], sides["right"], sides["top"]


def view_job(view: FaceView, part: Any = None, stem: str = "", part_id: str = "") -> FaceJob:
    """The job of one drilled face of a cabinet panel (``part`` gives thickness, material, banding)."""
    u_index, v_index = AXIS_INDEX[view.u_axis], AXIS_INDEX[view.v_axis]
    bores = []
    for u, v, hole in view.points:
        angled = None
        if hole.angled:
            angled = (hole.direction[u_index] * (-1 if view.flip_u else 1), hole.direction[v_index])
        bores.append(Bore(u, v, hole.diameter, hole.depth, hole.through, hole.counter_diameter, hole.counter_depth,
                          angled, hole.name))
    thickness = part.size[AXIS_INDEX[part.thickness_axis]] if part is not None else 0.0
    # A slot of an interlocking joint is milled through, from the edge it opens on, no wider a cutter than its own.
    areas = tuple(Area("pocket", u0, v0, u1, v1, thickness or groove.depth, True, groove.name, tool=groove.cutter)
                  if groove.through else Area("groove", u0, v0, u1, v1, groove.depth, name=groove.name)
                  for u0, v0, u1, v1, groove in view.grooves)
    main = part is not None and view.face[0] == part.thickness_axis
    title = f"{part.display_name} — {view.name}" if part is not None else view.name
    shaped = getattr(part, "face_outline", None)        # stage BP4: a bound board cut to a shape
    outline = shaped(view) if shaped is not None else ()
    if outline and getattr(part, "shape", ()):          # November 2026: a cabinet board's own shape, at the saw size
        outline = _sawn(outline, view, banded_sides(part, view))
    profiles = tuple(Profile(item.kind, u0, v0, u1, v1, item.size, item.name, item.tool)
                     for u0, v0, u1, v1, item in getattr(view, "profiles", ()))
    job = FaceJob(stem, part_id, title, view.width, view.height, thickness, part.material if part else "", main,
                  tuple(bores), areas, banded_sides(part, view) if part is not None else (0.0, 0.0, 0.0, 0.0),
                  outline=outline, profiles=profiles, designs=tuple(getattr(view, "designs", ())),
                  shaped=bool(outline) and shaped is not None)
    if main and getattr(part, "bends", ()):
        job = _developed(job, view, part)
    return job


def _developed(job: FaceJob, view: FaceView, part: Any) -> FaceJob:
    """November 2026: a bent board's large face as its flat blank: the straight part with the arcs and their runs
    before and after it, everything on the straight part moved along, and on the inner face the kerfs across the
    whole width."""
    from dataclasses import replace as copy
    from mobilya.i18n import tr
    axis = "XYZ"[part.bends[0].a]
    low = sum(b.developed for b in part.bends if b.s2 > 0)
    high = sum(b.developed for b in part.bends if b.s2 < 0)
    along_u = view.u_axis == axis
    flip = view.flip_u if along_u else False
    straight = part.size[part.bends[0].a]
    total = straight + low + high
    shift = high if flip else low
    inner = view.face == part.bends[0].inner_face
    if along_u:
        bores = tuple(copy(b, x=b.x + shift) for b in job.bores)
        areas = [copy(a, x0=a.x0 + shift, x1=a.x1 + shift) for a in job.areas]
        width, height = total, job.height
    else:
        bores = tuple(copy(b, y=b.y + shift) for b in job.bores)
        areas = [copy(a, y0=a.y0 + shift, y1=a.y1 + shift) for a in job.areas]
        width, height = job.width, total
    if inner:
        for bend in part.bends:
            kerfs = bend.kerfs
            for centre in kerfs.centres():
                at = low - centre if bend.s2 > 0 else low + straight + centre    # along the flat blank
                at = total - at if flip else at
                start, finish = at - kerfs.width / 2, at + kerfs.width / 2
                areas.append(Area("groove", start, 0.0, finish, height, kerfs.depth, name=tr("Kerf")) if along_u
                             else Area("groove", 0.0, start, width, finish, kerfs.depth, name=tr("Kerf")))
    return copy(job, width=width, height=height, bores=bores, areas=tuple(areas))


def _sawn(outline: tuple, view: FaceView, sides: tuple[float, float, float, float]) -> tuple:
    """A board's own outline at the saw size: its corners on a banded side of the rectangle moved in by the band
    (the band is put on after the router)."""
    left, bottom, right, top = sides
    if not any(sides):
        return outline
    moved = []
    for u, v in outline:
        u += left if abs(u) < 1e-6 else -right if abs(u - view.width) < 1e-6 else 0.0
        v += bottom if abs(v) < 1e-6 else -top if abs(v - view.height) < 1e-6 else 0.0
        moved.append((round(u, 4), round(v, 4)))
    return tuple(moved)


def _bolt_positions(length: float, count: int) -> list[float]:
    inset = min(BOLT_INSET, length / 4)
    return [inset, length / 2, length - inset] if count >= 3 else [inset, length - inset]


def worktop_jobs(pieces: Iterable[Any], joints: Iterable[Any], project_code: str = "",
                 stem_of=None) -> list[FaceJob]:
    """Top face (cut-outs, through) and, when the board meets another one, bottom face (bolt pockets).

    Face coordinates: X along the board from its start, Y across it; the top face is seen from
    above, the bottom face from below (mirrored), both with (0,0) at the lower-left corner.
    """
    from mobilya.domain.production import worktop_id
    joints = list(joints)
    jobs = []
    for piece in pieces:
        if getattr(piece, "framed", False):
            jobs.extend(_framed_jobs(piece, joints, project_code, stem_of))
            continue
        length, width, thickness = piece.length, piece.width, float(piece.thickness)

        def to_face(px: float, py: float) -> tuple[float, float]:
            if piece.axis == "X":
                return px - piece.x0, py - piece.y0
            return py - piece.y0, piece.x1 - px          # seen from above, X along the run

        part_id = worktop_id(project_code, piece.role) if project_code else ""
        cutouts = []
        for cutout in piece.cutouts:
            (a, b), (c, d) = to_face(cutout.x0, cutout.y0), to_face(cutout.x1, cutout.y1)
            cutouts.append(Area("cutout", round(min(a, c), 3), round(min(b, d), 3), round(max(a, c), 3),
                                round(max(b, d), 3), thickness, True, _cutout_label(cutout),
                                shape=getattr(cutout, "shape", "rect")))
        stem = stem_of(piece, "top") if stem_of else f"{piece.role}__top"
        jobs.append(FaceJob(stem, part_id, f"{piece.label} — " + tr("top face (decor)"), length, width, thickness,
                            piece.material, True, (), tuple(cutouts)))
        pockets: list[Bore] = []
        slots: list[Area] = []
        depth = min(BOLT_POCKET_DEPTH, thickness - MIN_POCKET_FLOOR)
        for joint in joints:
            if piece.role not in (joint.first, joint.second) or depth <= 0:
                continue
            for point, inward, along in _joint_points(piece, joint):
                for offset in _bolt_positions(joint.length, joint.bolts):
                    px = point[0] + along[0] * offset
                    py = point[1] + along[1] * offset
                    cx, cy = px + inward[0] * BOLT_POCKET_CENTRE, py + inward[1] * BOLT_POCKET_CENTRE
                    u, v = to_face(cx, cy)
                    eu, ev = to_face(px, py)
                    pockets.append(Bore(round(length - u, 3), round(v, 3), BOLT_POCKET_DIAMETER, depth,
                                        name=tr("Worktop bolt pocket"), kind="pocket"))
                    half = BOLT_SLOT_WIDTH / 2
                    if abs(eu - u) > abs(ev - v):      # the slot runs along X
                        x0, x1 = sorted((length - eu, length - u))
                        slots.append(Area("pocket", round(x0, 3), round(v - half, 3), round(x1, 3), round(v + half, 3),
                                          depth, name=tr("Worktop bolt channel")))
                    else:
                        y0, y1 = sorted((ev, v))
                        slots.append(Area("pocket", round(length - u - half, 3), round(y0, 3), round(length - u + half, 3),
                                          round(y1, 3), depth, name=tr("Worktop bolt channel")))
        if pockets:
            stem = stem_of(piece, "bottom") if stem_of else f"{piece.role}__bottom"
            jobs.append(FaceJob(stem, part_id, f"{piece.label} — " + tr("bottom face (bolt pockets)"), length, width,
                                thickness, piece.material, True, tuple(pockets), tuple(slots)))
    return jobs


def _cutout_label(cutout: Any) -> str:
    """The name of a worktop cut-out on its face job: "Sink cut-out"; November 2026: "Sink cut-out (round)"."""
    from mobilya.domain.cabinet import cutout_kind_name
    return tr("{kind} cut-out", kind=cutout_kind_name(cutout.kind, getattr(cutout, "shape", "rect")))


def _framed_jobs(piece: Any, joints: list, project_code: str, stem_of) -> list[FaceJob]:
    """K+: the faces of a board with its own frame (a run at an angle, a mitred corner): the same jobs, in the
    board's frame, with its outline; bolt channels square to the joint line (turned ``Area``s)."""
    from mobilya.domain.production import worktop_id
    length, width, thickness = piece.length, piece.width, float(piece.thickness)
    outline = tuple(piece.outline)
    part_id = worktop_id(project_code, piece.role) if project_code else ""
    cutouts = tuple(Area("cutout", round(c.local[0], 3), round(c.local[2], 3), round(c.local[1], 3),
                         round(c.local[3], 3), thickness, True, _cutout_label(c), shape=getattr(c, "shape", "rect"))
                    for c in piece.cutouts)
    stem = stem_of(piece, "top") if stem_of else f"{piece.role}__top"
    jobs = [FaceJob(stem, part_id, f"{piece.label} — " + tr("top face (decor)"), length, width, thickness,
                    piece.material, True, (), cutouts, outline=outline)]
    depth = min(BOLT_POCKET_DEPTH, thickness - MIN_POCKET_FLOOR)
    pockets: list[Bore] = []
    slots: list[Area] = []
    centre = [sum(p[i] for p in piece.polygon()) / len(piece.polygon()) for i in (0, 1)]
    for joint in joints:
        if piece.role not in (joint.first, joint.second) or depth <= 0:
            continue
        angle = joint.angle if joint.angle is not None else _joint_angle(piece, joint)
        a = math.radians(angle)
        along = (math.cos(a), math.sin(a))
        inward = (-along[1], along[0])
        if (centre[0] - joint.x) * inward[0] + (centre[1] - joint.y) * inward[1] < 0:
            inward = (-inward[0], -inward[1])
        start = (joint.x - along[0] * joint.length / 2, joint.y - along[1] * joint.length / 2)
        plan_outline = piece.polygon()
        for offset in _bolt_positions(joint.length, joint.bolts):
            offset = _inside_offset(plan_outline, start, along, inward, offset, joint.length)
            if offset is None:
                continue                    # no room for this bolt at a sharp tip: the others hold the joint
            px, py = start[0] + along[0] * offset, start[1] + along[1] * offset
            cx, cy = px + inward[0] * BOLT_POCKET_CENTRE, py + inward[1] * BOLT_POCKET_CENTRE
            u, v = piece.to_board(cx, cy)
            eu, ev = piece.to_board(px, py)
            # Seen from below: mirrored along the board (the u of the top face becomes length - u).
            pockets.append(Bore(round(length - u, 3), round(v, 3), BOLT_POCKET_DIAMETER, depth,
                                name=tr("Worktop bolt pocket"), kind="pocket"))
            mu, mv = (length - u + length - eu) / 2, (v + ev) / 2
            half, run = BOLT_SLOT_WIDTH / 2, math.dist((u, v), (eu, ev)) / 2
            turn = math.degrees(math.atan2(ev - v, -(eu - u)))
            slots.append(Area("pocket", round(mu - run, 3), round(mv - half, 3), round(mu + run, 3),
                              round(mv + half, 3), depth, name=tr("Worktop bolt channel"),
                              angle=round(turn, 6) + 0.0))
    if pockets:
        mirrored = tuple((round(length - u, 3) + 0.0, v) for u, v in outline)
        stem = stem_of(piece, "bottom") if stem_of else f"{piece.role}__bottom"
        jobs.append(FaceJob(stem, part_id, f"{piece.label} — " + tr("bottom face (bolt pockets)"), length, width,
                            thickness, piece.material, True, tuple(pockets), tuple(slots),
                            outline=tuple(reversed(mirrored))))
    return jobs


def _inside_offset(outline: list, start: tuple, along: tuple, inward: tuple, offset: float, length: float
                   ) -> float | None:
    """The bolt position along a joint, moved towards the middle until its pocket lies inside the board (with
    10 mm of board round it); None when it never does."""
    radius = BOLT_POCKET_DIAMETER / 2 + 10.0
    middle = length / 2
    step = 10.0 if offset < middle else -10.0
    while (step > 0 and offset <= middle + 1e-6) or (step < 0 and offset >= middle - 1e-6):
        cx = start[0] + along[0] * offset + inward[0] * BOLT_POCKET_CENTRE
        cy = start[1] + along[1] * offset + inward[1] * BOLT_POCKET_CENTRE
        if _clear_inside(outline, (cx, cy), radius):
            return offset
        offset += step
    return None


def _clear_inside(outline: list, point: tuple, radius: float) -> bool:
    """A circle lies inside a convex outline (either orientation)."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1]))
    sign = 1.0 if area > 0 else -1.0
    for index, a in enumerate(outline):
        b = outline[(index + 1) % len(outline)]
        length = math.dist(a, b)
        if length < 1e-9:
            continue
        # Signed distance to the left of a→b (inside for an anticlockwise outline).
        distance = ((b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])) / length * sign
        if distance < radius - 1e-6:
            return False
    return True


def _joint_angle(piece: Any, joint: Any) -> float:
    """Direction of an axis-aligned joint line on a framed board's outline (0 or 90 degrees)."""
    for x_edge in (piece.x0, piece.x1):
        if abs(joint.x - x_edge) <= 0.5:
            return 90.0
    return 0.0


def _joint_points(piece: Any, joint: Any, tolerance: float = 0.5):
    """(start of the joint line on this board, inward normal, direction along the joint)."""
    half = joint.length / 2
    for x_edge, inward in ((piece.x0, (1.0, 0.0)), (piece.x1, (-1.0, 0.0))):
        if abs(joint.x - x_edge) <= tolerance and piece.y0 - tolerance <= joint.y <= piece.y1 + tolerance:
            yield (x_edge, joint.y - half), inward, (0.0, 1.0)
            return
    for y_edge, inward in ((piece.y0, (0.0, 1.0)), (piece.y1, (0.0, -1.0))):
        if abs(joint.y - y_edge) <= tolerance and piece.x0 - tolerance <= joint.x <= piece.x1 + tolerance:
            yield (joint.x - half, y_edge), inward, (1.0, 0.0)
            return


# ---------------------------------------------------------------------------------------------- profiles
ORIGINS = ("bottom_left", "top_left", "bottom_right", "top_right")
SHEET_HOLDS = ("tabs", "onion")   # E+: how parts stay in the sheet while it is cut
FLIP_AXES = ("x", "y")            # E++: the second side: turned over about machine X (front ↔ back) or Y (left ↔ right)
ROUTER_NESTING = ("saw", "free")  # E++: router sheets in guillotine (saw) cuts, or free rectangles with part-in-part
HEAD_DIRECTIONS = ("X+", "X-", "Y+", "Y-")   # E++: where a horizontal drill's tip points (moves while drilling)
DIALECTS = ("grbl", "linuxcnc", "fanuc")
CANNED_CYCLES = ("linuxcnc", "fanuc")   # E++: dialects with G81/G83 drilling cycles and T… M6 tool changes
UNITS = ("mm", "inch")
DEFAULT_LAYERS = {
    "outline": "OUTLINE", "drill": "DRILL_D{d}_Z{z}", "drill_through": "DRILL_D{d}_THROUGH",
    "counter": "COUNTERSINK_D{d}_Z{z}", "pocket_hole": "POCKET_15DEG", "groove": "GROOVE_W{w}_Z{z}",
    "cutout": "CUTOUT_THROUGH", "pocket": "POCKET_W{w}_Z{z}", "pocket_round": "POCKET_D{d}_Z{z}",
    "profile": "EDGE_{k}_{s}",      # November 2026: EDGE_CHAMFER_3, EDGE_ROUNDOVER_6, EDGE_COVE_8 (a profile cutter)
    "design": "DESIGN_{t}_Z{z}",    # November 2026: a Formniture door design: DESIGN_V90_Z5, DESIGN_FLOOR_E12_Z5
}


def layer_names() -> dict[str, str]:
    return {"outline": tr("Face outline"), "drill": tr("Blind hole"), "drill_through": tr("Through hole"),
            "counter": tr("Countersink"), "pocket_hole": tr("Pocket screw (jig)"), "groove": tr("Groove"),
            "cutout": tr("Worktop cut-out"), "pocket": tr("Rectangular pocket"), "pocket_round": tr("Round pocket"),
            "profile": tr("Edge profile (chamfer, roundover, cove)"), "design": tr("Formniture door design")}


TOOL_KINDS = ("endmill", "drill", "vbit", "ballnose", "chamfer", "roundover", "cove", "profile")
CUTTER_KINDS = ("endmill", "vbit", "ballnose", "chamfer", "roundover", "cove", "profile")   # feed and step-down
EDGE_KINDS = ("chamfer", "roundover", "cove")       # the edge cutters of Freeniture's edge profiles


@dataclass(frozen=True)
class Tool:
    """A tool of the machine's tool table, the workshop's cutter library (the Cutter Manager, November 2026).

    ``kind``: "endmill" (holes, grooves, pockets, contours; with ``radius`` a bull nose) | "drill" | "vbit" (a V cutter
    of ``angle``, ``tip`` its flat) | "ballnose" | the edge cutters "chamfer" (``angle``), "roundover" and "cove"
    (``radius``), ``tip`` their pilot or bearing | "profile" (any cutter by its drawn edge: ``profile``, e.g. from a
    DXF). ``services.cutters`` gives every kind's cutting edge, its preview and its use."""
    number: int
    kind: str
    diameter: float
    rpm: int
    feed: float              # mm/min along the path (endmill)
    plunge: float            # mm/min downwards
    stepdown: float          # mm per pass (endmill) or per peck (drill; 0 = no pecking)
    angle: float = 0.0       # the V or chamfer cutter's included angle (degrees); 0 for the others
    name: str = ""           # the workshop's own name ("Ogee 38"); a profile cutter is used by it
    radius: float = 0.0      # an end mill's corner radius; a roundover's or cove's radius
    tip: float = 0.0         # the flat at a V cutter's tip; the pilot (bearing) of an edge cutter (diameter)
    length: float = 0.0      # cutting length (0: by its kind)
    shank: float = 0.0       # shank diameter (0: by its diameter)
    stepover: float = 0.0    # % of the diameter between the rings of a pocket (0: the program's own)
    profile: tuple = ()      # "profile": the cutting edge ((r, h), …) from the tip up, mm
    notes: str = ""

    @property
    def label(self) -> str:
        if self.name:
            return f"T{self.number} {self.name}"
        if self.kind in ("vbit", "chamfer"):
            words = tr("V cutter {angle}°", angle=f"{self.angle:g}") if self.kind == "vbit" else \
                tr("chamfer cutter {angle}°", angle=f"{self.angle:g}")
            return f"T{self.number} Ø{self.diameter:g} {words}"
        if self.kind in ("roundover", "cove"):
            words = tr("roundover R{radius}", radius=f"{self.radius:g}") if self.kind == "roundover" else \
                tr("cove R{radius}", radius=f"{self.radius:g}")
            return f"T{self.number} Ø{self.diameter:g} {words}"
        kind = {"endmill": tr("endmill"), "ballnose": tr("ball nose"), "profile": tr("profile cutter")}.get(
            self.kind, tr("drill"))
        return f"T{self.number} Ø{self.diameter:g} {kind}"

    @property
    def shape(self) -> str:
        """The Formniture tool code of a cutter's shape (E12, B12, V90, V90x25); "" for a drill."""
        size = f"{self.diameter:g}"
        if self.kind == "vbit":
            return f"V{self.angle:g}" if abs(self.diameter - 32.0) < 1e-9 else f"V{self.angle:g}x{size}"
        if self.kind == "profile":
            return self.name
        if self.kind == "endmill" and self.radius > 1e-9:
            return ""                   # a bull nose: no Formniture code of its own
        return {"endmill": f"E{size}", "ballnose": f"B{size}"}.get(self.kind, "")


# Starting values for a small router spindle in chipboard/MDF; check against the tool maker's data.
# T7 and T8 are the cutters of Formniture's shipped door designs (V lines, beads); its pockets and openings use the
# largest endmill that fits.
DEFAULT_TOOLS = (
    Tool(1, "endmill", 6.0, 18000, 3000.0, 600.0, 6.0),
    Tool(2, "drill", 5.0, 6000, 0.0, 1200.0, 0.0),
    Tool(3, "drill", 8.0, 6000, 0.0, 1000.0, 0.0),
    Tool(4, "drill", 2.5, 8000, 0.0, 800.0, 10.0),
    Tool(5, "drill", 3.0, 8000, 0.0, 800.0, 10.0),
    Tool(6, "drill", 4.0, 8000, 0.0, 1000.0, 0.0),
    Tool(7, "vbit", 32.0, 18000, 4000.0, 1000.0, 6.0, 90.0),
    Tool(8, "ballnose", 12.0, 18000, 3000.0, 800.0, 4.0),
)
DEFAULT_MATERIAL_FEED = {"*": 100.0, "MDF": 110.0, "Laminat Tezgah": 80.0}


@dataclass(frozen=True)
class HorizontalDrill:
    """E++: one drill of the horizontal drilling unit (Turkish: yatay delme ünitesi).

    It lies along a machine axis at the height of the hole and drills an edge of the panel lying flat.
    ``directions`` says where its tip points, i.e. where it moves while drilling: a drill pointing
    "X+" drills the panel's edge that faces −X (the left edge on the machine). One direction is a
    drill fixed in the unit; several are an angle head that the operator turns by hand (the program
    stops with M0 and says where to turn it). ``reach`` is how far the tip stands out of the unit's
    body: holes deeper than ``reach`` − 1 mm are refused, so the body never touches the edge.
    """
    number: int
    diameter: float
    rpm: int
    feed: float                   # mm/min into the edge
    plunge: float                 # mm/min down beside the panel to the hole's height
    stepdown: float               # peck length (0: pecks of 2 × Ø in holes deeper than 3 × Ø)
    directions: tuple[str, ...]
    reach: float

    kind = "horizontal"

    @property
    def label(self) -> str:
        return f"T{self.number} Ø{self.diameter:g} {tr('horizontal drill')} {' '.join(self.directions)}"


# Starting values for a boring head with 2 × 4 horizontal drills (Ø8 dowels and minifix bolts, Ø2.5 pilots); check
# the numbers, the reach and the offsets against your own unit.
DEFAULT_HORIZONTAL = tuple(
    HorizontalDrill(number, diameter, rpm, feed, feed / 2, 0.0, (direction,), reach)
    for base, diameter, rpm, feed, reach in ((21, 8.0, 6000, 1000.0, 40.0), (25, 2.5, 8000, 800.0, 35.0))
    for number, direction in zip(range(base, base + 4), HEAD_DIRECTIONS))


@dataclass(frozen=True)
class MachineProfile:
    name: str = "Standard"
    units: str = "mm"
    origin: str = "bottom_left"
    mirror: bool = False             # True: the face mirrored left-right (seen from behind)
    long_x: bool = False             # True: turn the face so its long side runs along X
    layers: dict = field(default_factory=lambda: dict(DEFAULT_LAYERS))
    dialect: str = "grbl"
    safe_z: float = 5.0              # every rapid move at or above this height over the panel top
    z_zero: str = "top"              # "top" of the panel or "table" (spoilboard)
    overcut: float = 0.3             # through holes and cut-outs go this far below the panel
    contour: bool = False            # cut the panel out along its outline (saw size), with tabs
    tab_width: float = 8.0
    tab_height: float = 3.0
    dwell: float = 2.0               # seconds for the spindle to reach speed
    tools: tuple = DEFAULT_TOOLS
    material_feed: dict = field(default_factory=lambda: dict(DEFAULT_MATERIAL_FEED))
    # E+ sheet programs: "tabs" (small bridges, any table) or "onion" (a thin skin cut by a last pass;
    # for a vacuum table). The parts are spaced by the outline endmill's diameter + part_gap.
    sheet_hold: str = "tabs"
    skin: float = 0.3
    part_gap: float = 1.0
    # E+ edge programs: machine X/Y of the vertical clamp's end stop and fence (0: the work zero is set there).
    edge_x: float = 0.0
    edge_y: float = 0.0
    # E+ time estimate: rapid moves (mm/min) and seconds per tool change (a manual change takes longer).
    rapid_feed: float = 5000.0
    tool_change_time: float = 30.0
    # E++ horizontal drilling unit: its drills, how far outside the edge a drill starts (mm) and how far the
    # unit's body reaches below the drill axis (mm; 0 = nothing below it, e.g. the panel lies raised on pods).
    horizontal: tuple = DEFAULT_HORIZONTAL
    horizontal_clearance: float = 5.0
    horizontal_low: float = 0.0
    # E++ second side (flip) programs and router nesting.
    flip_axis: str = "x"
    router_nesting: str = "saw"
    # Stage M vendor programs (EXPERIMENTAL): the router's tool number in the machine's own tool table, written into
    # woodWOP pockets (T_) and contour routing (TNO). 101 is the number in HOMAG's MPR format examples: check yours.
    mpr_tool: int = 101

    def check(self) -> "MachineProfile":
        if self.units not in UNITS or self.origin not in ORIGINS or self.dialect not in DIALECTS \
                or self.z_zero not in ("top", "table") or self.sheet_hold not in SHEET_HOLDS \
                or self.flip_axis not in FLIP_AXES or self.router_nesting not in ROUTER_NESTING:
            raise FurnitureError(tr("The machine profile has an unknown option."))
        numbers = (self.safe_z, self.overcut, self.tab_width, self.tab_height, self.dwell)
        if any(not math.isfinite(v) or v < 0 for v in numbers) or self.safe_z < 1 or self.overcut > 3:
            raise FurnitureError(tr("Machine profile: safe Z must be at least 1 mm and the overcut 0–3 mm."))
        numbers = {tool.number for tool in self.tools} | {drill.number for drill in self.horizontal}
        if len(numbers) != len(self.tools) + len(self.horizontal) or not self.tools:
            raise FurnitureError(tr("Machine profile: every tool needs its own number."))
        for drill in self.horizontal:
            values = (drill.diameter, drill.feed, drill.plunge, drill.reach)
            if any(not math.isfinite(v) or v <= 0 for v in values) or not math.isfinite(drill.rpm + drill.stepdown) \
                    or drill.rpm <= 0 or drill.stepdown < 0 \
                    or not drill.directions or any(d not in HEAD_DIRECTIONS for d in drill.directions) \
                    or len(set(drill.directions)) != len(drill.directions):
                raise FurnitureError(tr("Machine profile: horizontal drill T{number} needs a diameter, speed, feeds, "
                                        "a reach and its directions (X+, X-, Y+, Y-).", number=drill.number))
        if not (1 <= self.horizontal_clearance <= 50 and 0 <= self.horizontal_low <= 200):
            raise FurnitureError(tr("Machine profile: the horizontal drill starts 1–50 mm outside the edge; the "
                                    "unit's body reaches 0–200 mm below the drill."))
        for tool in self.tools:
            values = (tool.diameter, tool.rpm, tool.feed, tool.plunge, tool.stepdown)
            if tool.kind not in TOOL_KINDS or not all(math.isfinite(v) for v in values) \
                    or tool.diameter <= 0 or tool.rpm <= 0 or tool.plunge <= 0 \
                    or (tool.kind in CUTTER_KINDS and (tool.feed <= 0 or tool.stepdown <= 0)) or tool.stepdown < 0 \
                    or (tool.kind in ("vbit", "chamfer") and not (10.0 <= tool.angle <= 170.0)):
                raise FurnitureError(tr("Machine profile: tool T{number} needs a diameter, speed and feeds.",
                                        number=tool.number))
            from mobilya.services.cutters import tool_problem
            problem = tool_problem(tool)
            if problem:
                raise FurnitureError(tr("Machine profile: tool T{number}: {problem}", number=tool.number,
                                        problem=problem))
        names = [t.name.casefold() for t in self.tools if t.kind == "profile"]
        if len(names) != len(set(names)):
            raise FurnitureError(tr("Machine profile: two profile cutters have the same name."))
        if not all(math.isfinite(v) and abs(v) <= 5000 for v in (self.edge_x, self.edge_y)):
            raise FurnitureError(tr("Machine profile: the edge fixture must be within ±5000 mm."))
        if not 100 <= self.rapid_feed <= 100000 or not 0 <= self.tool_change_time <= 3600:
            raise FurnitureError(tr("Machine profile: rapid speed 100–100000 mm/min, tool change 0–3600 s."))
        if not 0.1 <= self.skin <= 2 or not 0 <= self.part_gap <= 20:
            raise FurnitureError(tr("Machine profile: the onion skin must be 0.1–2 mm and the part gap 0–20 mm."))
        if not isinstance(self.mpr_tool, int) or not 1 <= self.mpr_tool <= 99999:
            raise FurnitureError(tr("Machine profile: the woodWOP router tool number must be 1–99999."))
        if any(not 1 <= value <= 300 for value in self.material_feed.values()):
            raise FurnitureError(tr("Machine profile: feed per material must be 1–300 %."))
        for key, template in self.layers.items():
            if key not in DEFAULT_LAYERS or not str(template).strip():
                raise FurnitureError(tr("Machine profile: every layer needs a name."))
        return self

    def feed_factor(self, material: str) -> float:
        for name, value in self.material_feed.items():
            if name != "*" and name.casefold() == (material or "").casefold():
                return value / 100
        return self.material_feed.get("*", 100.0) / 100

    def to_json(self) -> dict[str, Any]:
        data = asdict(self)
        data["tools"] = [{**asdict(tool), "profile": [list(point) for point in tool.profile]} for tool in self.tools]
        data["horizontal"] = [{**asdict(drill), "directions": list(drill.directions)} for drill in self.horizontal]
        return data

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "MachineProfile":
        try:
            values = {key: data[key] for key in cls.__dataclass_fields__ if key in data}
            if "tools" in values:
                values["tools"] = tuple(Tool(int(t["number"]), str(t["kind"]), float(t["diameter"]), int(t["rpm"]),
                                             float(t["feed"]), float(t["plunge"]), float(t["stepdown"]),
                                             float(t.get("angle", 0.0)), str(t.get("name", "")),
                                             float(t.get("radius", 0.0)), float(t.get("tip", 0.0)),
                                             float(t.get("length", 0.0)), float(t.get("shank", 0.0)),
                                             float(t.get("stepover", 0.0)),
                                             tuple((float(r), float(h)) for r, h in t.get("profile", ())),
                                             str(t.get("notes", "")))
                                        for t in values["tools"])
            if "layers" in values:
                values["layers"] = {**DEFAULT_LAYERS, **{str(k): str(v) for k, v in values["layers"].items()}}
            if "material_feed" in values:
                values["material_feed"] = {str(k): float(v) for k, v in values["material_feed"].items()}
            if "horizontal" in values:
                values["horizontal"] = tuple(
                    HorizontalDrill(int(d["number"]), float(d["diameter"]), int(d["rpm"]), float(d["feed"]),
                                    float(d["plunge"]), float(d["stepdown"]), tuple(str(x) for x in d["directions"]),
                                    float(d["reach"])) for d in values["horizontal"])
            else:       # a profile saved before E++: the default unit, numbered after the user's own tools
                taken = max((int(t.number) for t in values.get("tools", DEFAULT_TOOLS)), default=0)
                first = max(DEFAULT_HORIZONTAL[0].number, taken + 1)
                values["horizontal"] = tuple(replace(d, number=first + i) for i, d in enumerate(DEFAULT_HORIZONTAL))
            for key in ("safe_z", "overcut", "tab_width", "tab_height", "dwell", "skin", "part_gap", "edge_x",
                        "edge_y", "rapid_feed", "tool_change_time", "horizontal_clearance", "horizontal_low"):
                if key in values:
                    values[key] = float(values[key])
            if "mpr_tool" in values:
                values["mpr_tool"] = int(values["mpr_tool"])
            for key in ("mirror", "long_x", "contour"):
                if key in values:
                    values[key] = bool(values[key])
            return cls(**values).check()
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise FurnitureError(tr("The machine profile could not be read; the default is used.")) from exc


DEFAULT_PROFILE = MachineProfile()


# ---------------------------------------------------------------------------------------------- placement
@dataclass(frozen=True)
class Placement:
    """Face coordinates → machine coordinates (mm) for one job and profile."""
    width: float
    height: float
    mirror: bool
    rotate: bool
    origin: tuple[float, float]
    offset: tuple[float, float] = (0.0, 0.0)     # E+: where the edge fixture's zero is on the machine

    @classmethod
    def of(cls, job: FaceJob, profile: MachineProfile) -> "Placement":
        rotate = profile.long_x and job.height > job.width
        width, height = (job.height, job.width) if rotate else (job.width, job.height)
        corner = {"bottom_left": (0.0, 0.0), "top_left": (0.0, height), "bottom_right": (width, 0.0),
                  "top_right": (width, height)}[profile.origin]
        offset = (profile.edge_x, profile.edge_y) if job.fixture else (0.0, 0.0)
        return cls(job.width, job.height, profile.mirror, rotate, corner, offset)

    def point(self, u: float, v: float) -> tuple[float, float]:
        if self.mirror:
            u = self.width - u
        if self.rotate:
            u, v = v, self.width - u
        return u - self.origin[0] + self.offset[0], v - self.origin[1] + self.offset[1]

    def vector(self, du: float, dv: float) -> tuple[float, float]:
        if self.mirror:
            du = -du
        if self.rotate:
            du, dv = dv, -du
        return du, dv

    def rect(self, x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
        (a, b), (c, d) = self.point(x0, y0), self.point(x1, y1)
        return min(a, c), min(b, d), max(a, c), max(b, d)

    def sides(self, values: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        """(left, bottom, right, top) of the face → the same sides in machine coordinates."""
        left, bottom, right, top = values
        if self.mirror:
            left, right = right, left
        if self.rotate:      # turned clockwise: the face's bottom becomes the left side
            left, bottom, right, top = bottom, right, top, left
        return left, bottom, right, top

    @property
    def panel(self) -> tuple[float, float, float, float]:
        return self.rect(0.0, 0.0, self.width, self.height)


def with_overrides(profile: MachineProfile, **values: Any) -> MachineProfile:
    return replace(profile, **values).check()
