"""3D fittings: handles, edge profiles, push latches, legs and levelling feet as simple solids.

Pure Python, shared with FreeCAD 3.11. The FreeCAD model builds each fitting from these boxes and
cylinders, the drawings project them and the tests check them without FreeCAD. Handles stand on
their drilled handle holes, latches on their plate holes and levelling feet on their inserts, so the
3D fitting, the drawing and the drilling plan cannot disagree. Coordinates are cabinet millimetres
(X width, Y depth with the fronts at Y<0, Z height). Sizes are common catalogue sizes, not a
standard; they are for the model and drawings, the hole positions are what the workshop drills.
"""
from dataclasses import dataclass
import hashlib
import math

from mobilya.i18n import tr
from .cabinet import (
    APPLIANCE_FRONT, EDGE_PROFILE_HEIGHT, FRAME_GROOVE, FRAME_PANEL_CLEARANCE, GLASS_THICKNESS, Cabinet, DoorLeaf,
)
from .drilling import (
    AXIS_INDEX, LATCH_LENGTH, DrillingPlan, drilling_plan, latch_positions, leg_positions, system_line,
)
from .handles import MODELS as HANDLE_MODELS, finish_of, model_name as handle_model_name, shape as handle_shape
from .legs import FINISHES

BAR_DIAMETER = 12.0
BAR_POST_DIAMETER = 10.0
BAR_PROJECTION = 32.0           # from the front face to the outside of the bar
BAR_OVERHANG = 12.0             # bar beyond each hole
KNOB_STEM = (12.0, 20.0)        # diameter, length
KNOB_HEAD = (30.0, 12.0)
PROFILE_WALL = 2.0
PROFILE_LIP = 0.55              # front lip height as a share of the profile height
LATCH_SIZE = (20.0, 16.0)       # body width (X) and height (Z)
LATCH_PLUNGER = (8.0, 8.0)      # diameter, length out of the body
DOWN = (0.0, 0.0, -1.0)
OUT = (0.0, -1.0, 0.0)          # out of the front face, towards the user


@dataclass(frozen=True)
class Solid:
    # November 2026: a cone (Ø at the start, length, Ø at the end) and a square frustum (side at the start, length,
    # side at the end) for the legs, along an axis like a cylinder.
    kind: str                                   # "box" | "cylinder" | "cone" | "frustum"
    origin: tuple[float, float, float]          # box: minimum corner; the others: centre of the start face
    size: tuple[float, float, float]            # box: (dx, dy, dz); cylinder: (diameter, length, 0)
    direction: tuple[float, float, float] = (0.0, 0.0, 1.0)   # cylinder axis

    @property
    def widest(self) -> float:
        """A cylinder's, cone's or frustum's largest width across its axis."""
        return max(self.size[0], self.size[2]) if self.kind in ("cone", "frustum") else self.size[0]

    def bounds(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        if self.kind == "box":
            return self.origin, tuple(o + s for o, s in zip(self.origin, self.size))
        radius, length = self.widest / 2, self.size[1]
        end = [o + d * length for o, d in zip(self.origin, self.direction)]
        low = [min(o, e) - (0 if abs(d) > 0.5 else radius) for o, e, d in zip(self.origin, end, self.direction)]
        high = [max(o, e) + (0 if abs(d) > 0.5 else radius) for o, e, d in zip(self.origin, end, self.direction)]
        return tuple(low), tuple(high)

    @property
    def volume(self) -> float:
        if self.kind == "box":
            return self.size[0] * self.size[1] * self.size[2]
        a, length, b = self.size
        if self.kind == "cone":
            return 3.141592653589793 * length * (a * a + a * b + b * b) / 12
        if self.kind == "frustum":
            return length * (a * a + a * b + b * b) / 3
        return 3.141592653589793 * (a / 2) ** 2 * length

    def simple(self, steps: int = 6) -> tuple["Solid", ...]:
        """The solid as boxes and cylinders (a cone or a frustum as a stack of steps), for pictures that draw only
        those."""
        if self.kind not in ("cone", "frustum"):
            return (self,)
        a, length, b = self.size
        piece = length / steps
        result = []
        for i in range(steps):
            width = a + (b - a) * (i + 0.5) / steps
            start = tuple(o + d * piece * i for o, d in zip(self.origin, self.direction))
            if self.kind == "cone":
                result.append(Solid("cylinder", start, (width, piece, 0.0), self.direction))
            else:
                end = tuple(s + d * piece for s, d in zip(start, self.direction))
                low = tuple(min(s, e) - (0 if abs(d) > 0.5 else width / 2) for s, e, d in
                            zip(start, end, self.direction))
                high = tuple(max(s, e) + (0 if abs(d) > 0.5 else width / 2) for s, e, d in
                             zip(start, end, self.direction))
                result.append(Solid("box", low, tuple(h - lo for lo, h in zip(low, high))))
        return tuple(result)


@dataclass(frozen=True)
class Fitting:
    key: str                    # stable model role, e.g. "door_1::handle", "base::leg_3"
    kind: str                   # bar | knob | profile | latch | leg | leveller
    host: str                   # role of the part it is fixed to
    group: str                  # "front": hidden with the fronts; "carcass"; "base"
    label: str
    solids: tuple[Solid, ...]
    tone: tuple = ()            # (r, g, b) 0–1 when the fitting has its own colour (an appliance of a kind)
    finish: str = ""            # November 2026: a leg's colour (``legs.FINISHES``): its tone and its render look

    def bounds(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        boxes = [s.bounds() for s in self.solids]
        return (tuple(min(b[0][i] for b in boxes) for i in range(3)),
                tuple(max(b[1][i] for b in boxes) for i in range(3)))


def _cylinder(origin, diameter: float, length: float, direction=OUT) -> Solid:
    return Solid("cylinder", tuple(float(v) for v in origin), (diameter, length, 0.0), direction)


def _box(origin, size) -> Solid:
    return Solid("box", tuple(float(v) for v in origin), tuple(float(v) for v in size))


def _front_names(cabinet: Cabinet) -> dict[str, str]:
    """Front part role -> the name of the door/drawer it belongs to."""
    names = {}
    for leaf in cabinet.door_leaves():
        for role in leaf.part_roles():
            names[role] = leaf.title
    for part in cabinet.parts():
        if part.role.endswith("_face") or part.role == APPLIANCE_FRONT:
            names[part.role] = part.display_name
    return names


def _handles(cabinet: Cabinet, plan: DrillingPlan) -> list[Fitting]:
    parts = {p.role: p for p in cabinet.parts()}
    names = _front_names(cabinet)
    groups: dict[str, list] = {}
    for hole in plan.holes:
        if hole.purpose == "handle":
            groups.setdefault(hole.role, []).append(hole)
    result = []
    for role, holes in groups.items():
        part = parts[role]
        # Handle holes are drilled from the inside; the handle stands on the opposite (visible) face.
        axis = AXIS_INDEX[holes[0].face[0]]
        inward = holes[0].face[1] == "+"
        out = tuple(0.0 if i != axis else (-1.0 if inward else 1.0) for i in range(3))
        face = part.position[axis] + (0.0 if inward else part.size[axis])
        across = 1 if axis == 0 else 0          # the horizontal axis in the face
        points = [(part.position[across] + h.origin[across], part.position[2] + h.origin[2]) for h in holes]

        def at(u: float, z: float, depth: float = 0.0) -> tuple[float, float, float]:
            point = [0.0, 0.0, z]
            point[across] = u
            point[axis] = face + out[axis] * depth
            return tuple(point)

        # November 2026: the handle's model (domain/handles.py) in its frame: a along its holes, c across, d out.
        (u1, z1), (u2, z2) = sorted(points) if len(points) == 2 else (points[0], points[0])
        horizontal = len(points) == 1 or abs(u2 - u1) > abs(z2 - z1)
        a_dir, c_dir = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
        a_dir[across if horizontal else 2] = 1.0
        c_dir[2 if horizontal else across] = 1.0
        model, finish = cabinet.handle_of(role)
        if not model:
            model = "rail" if len(points) == 2 else "round"
        spacing = math.dist((u1, z1), (u2, z2))
        origin = at(u1, min(z1, z2))
        solids = [_handle_solid(piece, origin, a_dir, c_dir, out) for piece in handle_shape(model, spacing)]
        kind = "bar" if len(points) == 2 else "knob"
        label = tr("{handle} · {front}", handle=handle_model_name(model), front=names.get(role, part.display_name))
        colour = finish_of(HANDLE_MODELS[model], finish)
        result.append(Fitting(f"{role}::handle", kind, role, "front", label, tuple(solids), FINISHES[colour].rgb,
                              colour))
    return result


def _handle_solid(piece: tuple, origin: tuple, a_dir: list, c_dir: list, out: tuple) -> Solid:
    """A solid of ``handles.shape`` (its own a/c/d frame) in cabinet millimetres."""
    kind, (a, c, d), size, axis = piece

    def point(pa: float, pc: float, pd: float) -> tuple[float, float, float]:
        return tuple(o + pa * x + pc * y + pd * z for o, x, y, z in zip(origin, a_dir, c_dir, out))

    if kind == "box":
        one, two = point(a, c, d), point(a + size[0], c + size[1], d + size[2])
        low = tuple(min(p, q) for p, q in zip(one, two))
        return _box(low, tuple(abs(p - q) for p, q in zip(one, two)))
    direction = {"a": tuple(a_dir), "c": tuple(c_dir), "d": tuple(out)}[axis]
    return Solid(kind, point(a, c, d), tuple(float(v) for v in size), direction)


def _profiles(cabinet: Cabinet) -> list[Fitting]:
    """J-shaped aluminium edge pull replacing the top EDGE_PROFILE_HEIGHT of every front."""
    if cabinet.handle_type != "profile":
        return []
    fronts = [(leaf.role if not leaf.framed else f"{leaf.role}_rail_t", leaf.title,
               leaf.position, leaf.size) for leaf in cabinet.door_leaves() if not leaf.track]
    fronts += [(p.role, p.display_name, p.position, p.size) for p in cabinet.parts()
               if (p.role.endswith("_face") and not cabinet.inner_drawer(p.role)) or p.role == APPLIANCE_FRONT]
    height, wall = EDGE_PROFILE_HEIGHT, PROFILE_WALL
    result = []
    for role, name, (x, y, z), (width, thickness, front_height) in fronts:
        top = z + front_height
        solids = (_box((x, y, top), (width, thickness, wall)),                                 # on the edge
                  _box((x, y + thickness - wall, top), (width, wall, height)),                 # back wall
                  _box((x, y, top), (width, wall, height * PROFILE_LIP)))                      # front lip
        key = role.removesuffix("_rail_t")
        result.append(Fitting(f"{key}::profile", "profile", role, "front",
                              tr("Edge profile · {front}", front=name), solids))
    return result


def _latches(cabinet: Cabinet) -> list[Fitting]:
    """Push latch under the panel above each door, its plunger touching the back of the door."""
    result = []
    back_of_door = cabinet.front_recess
    line = system_line(cabinet)
    for leaf, above, x in latch_positions(cabinet):
        top = above.position[2]
        width, height = LATCH_SIZE
        body_y = back_of_door + LATCH_PLUNGER[1]
        # The body covers both adapter plate holes (line and line + 32).
        length = max(LATCH_LENGTH, line + 32 + 8 - body_y)
        solids = (_box((x - width / 2, body_y, top - height), (width, length, height)),
                  _cylinder((x, body_y, top - height / 2), LATCH_PLUNGER[0], LATCH_PLUNGER[1]))
        result.append(Fitting(f"{leaf.role}::latch", "latch", above.role, "carcass",
                              tr("Push latch · {front}", front=leaf.title), solids))
    return result


def glass_pane(cabinet: Cabinet, leaf: DoorLeaf) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """(origin, size) of the glass pane of a glass door: where a centre panel would be, GLASS_THICKNESS thick."""
    (x, y, z), (width, thickness, height) = leaf.position, leaf.size
    frame, insert = cabinet.frame_of(leaf), FRAME_GROOVE - FRAME_PANEL_CLEARANCE
    size = (width - 2 * frame + 2 * insert, GLASS_THICKNESS, height - 2 * frame + 2 * insert)
    return (x + frame - insert, y + (thickness - GLASS_THICKNESS) / 2, z + frame - insert), size


def _glass(cabinet: Cabinet) -> list[Fitting]:
    """Stage O1: the pane of a door made a glass door by an exception. It is ordered from the glazier (hardware
    list), not cut from a sheet, so it is a fitting: in 3D, the drawings and STEP, never in the cut list."""
    result = []
    for leaf in cabinet.door_leaves():
        if leaf.glass:
            origin, size = glass_pane(cabinet, leaf)
            result.append(Fitting(f"{leaf.role}::glass", "glass", f"{leaf.role}_rail_b", "front",
                                  tr("Glass pane · {front}", front=leaf.title), (_box(origin, size),)))
    return result


def _feet(cabinet: Cabinet) -> list[Fitting]:
    """The legs of the cabinet's model (``legs.shape``) in their colour; a solid wood leg's metal tip is a fitting of
    its own (its own colour)."""
    from .legs import FINISHES, shape
    result = []
    height = cabinet.leg_length                 # a table's legs reach its top
    leveller = cabinet.leg_model == "leveller"
    kind = "leveller" if leveller else "leg"
    top, bottom = cabinet.leg_top, cabinet.leg_bottom
    for index, (x, y) in enumerate(leg_positions(cabinet), 1):
        label = tr("Levelling foot {number}", number=index) if leveller else tr("Leg {number}", number=index)
        if cabinet.leg_model == "glide":
            host = "left" if x < cabinet.panel_thickness else "right" if x > cabinet.width - cabinet.panel_thickness \
                else "bottom"
        elif not cabinet.has_bottom:
            host = "top"
        else:
            host = "bottom_b" if cabinet.corner_type == "l_shape" and not _under(cabinet, "bottom", x, y) else "bottom"
        for piece, solids in shape(cabinet.leg_model, x, y, height, top, bottom, cabinet.leg_rods):
            finish = cabinet.leg_tip_finish if piece == "tip" else cabinet.leg_finish
            key = f"base::{kind}_{index}" + ("_tip" if piece == "tip" else "")
            name = tr("{leg} · metal tip", leg=label) if piece == "tip" else label
            result.append(Fitting(key, kind, host, "base", name,
                                  tuple(Solid(k, tuple(map(float, o)), tuple(map(float, s)), tuple(map(float, d)))
                                        for k, o, s, d in solids),
                                  FINISHES[finish].rgb, finish))
    return result


def _under(cabinet: Cabinet, role: str, x: float, y: float) -> bool:
    part = next(p for p in cabinet.parts() if p.role == role)
    return part.position[0] <= x <= part.position[0] + part.size[0] and part.position[1] <= y <= part.position[1] + part.size[1]


def _sliding(cabinet: Cabinet, plan: DrillingPlan) -> list[Fitting]:
    """October 2026: a sliding cabinet's double track (aluminium, under the top and on the bottom, across the clear
    width) and the flush pulls in their holes."""
    if not cabinet.sliding:
        return []
    spec = cabinet.sliding_spec
    parts = {p.role: p for p in cabinet.parts()}
    t = float(cabinet.panel_thickness)
    length = float(cabinet.width) - 2 * t
    top_height, bottom_height = spec.track_height
    result = []
    bottom, top = parts.get("bottom"), parts.get("top")
    if bottom is not None:
        z = bottom.position[2] + bottom.size[2]
        result.append(Fitting("bottom::track", "track", "bottom", "carcass", tr("Sliding bottom track"),
                              (_box((t, 0.0, z), (length, spec.track_depth, bottom_height)),)))
    if top is not None:
        z = top.position[2] - top_height
        result.append(Fitting("top::track", "track", "top", "carcass", tr("Sliding top track"),
                              (_box((t, 0.0, z), (length, spec.track_depth, top_height)),)))
    for hole in plan.holes:
        if hole.purpose != "flush_pull":
            continue
        part = parts[hole.role]
        x, z = part.position[0] + hole.origin[0], part.position[2] + hole.origin[2]
        y = part.position[1]
        result.append(Fitting(f"{hole.role}::pull", "pull", hole.role, "front", tr("Flush pull"),
                              (_cylinder((x, y, z), hole.diameter, 1.5, (0.0, 1.0, 0.0)),        # the rim
                               _cylinder((x, y + 1.5, z), hole.diameter - 6.0, hole.depth - 2.0,   # the cup
                                         (0.0, 1.0, 0.0)))))
    return result


def _gola(cabinet: Cabinet) -> list[Fitting]:
    """October 2026: the Gola profiles in their notches: a back wall and the lips, across the cabinet."""
    from .front_designs import GOLA_C, GOLA_L, gola_profiles
    result = []
    parts = {p.role: p for p in cabinet.parts()}
    uprights = [parts[role] for role in cabinet.uprights() if role in parts]
    # Drawn between the uprights (the profile runs through their notches, which the drawings do not cut).
    spans = [(a.position[0] + a.size[0], b.position[0]) for a, b in zip(uprights, uprights[1:])]
    for k, (kind, length, low, high) in enumerate(gola_profiles(cabinet)):
        depth = GOLA_L[1] if kind == "L" else GOLA_C[1]
        wall = 1.6
        solids = []
        for x0, x1 in spans:
            solids += [_box((x0, depth - wall, low), (x1 - x0, wall, high - low)),        # the back wall
                       _box((x0, 0.0, low), (x1 - x0, depth - wall, wall))]               # the lower lip
            if kind == "C":
                solids.append(_box((x0, 0.0, high - wall), (x1 - x0, depth - wall, wall)))   # the upper lip
        label = tr("Gola L profile") if kind == "L" else tr("Gola C profile")
        result.append(Fitting(f"gola::{kind.lower()}_{k + 1}", "gola", "left", "carcass", label, tuple(solids)))
    return result


def _interior(cabinet: Cabinet) -> list[Fitting]:
    """October 2026: hanging rails, pull-out baskets and trouser racks, lift-up struts, corner fittings."""
    from .interior import bodies
    result = []
    for key, kind, host, label, solids in bodies(cabinet):
        shapes = tuple(_box(a, b) if shape == "box" else _cylinder(a, b[0], b[1], rest[0])
                       for shape, a, b, *rest in solids)
        result.append(Fitting(key, kind, host, "front" if kind == "lift" else "carcass", label, shapes))
    return result


def fittings(cabinet: Cabinet, elevation: float = 0.0, plan: DrillingPlan | None = None) -> list[Fitting]:
    """Every 3D fitting of the cabinet; `elevation` places door handles like the drilling plan."""
    plan = plan or drilling_plan(cabinet, elevation)
    items = _handles(cabinet, plan) + _profiles(cabinet) + _latches(cabinet) + _feet(cabinet) +         _sliding(cabinet, plan) + _interior(cabinet) + _gola(cabinet)
    if cabinet.overrides:
        items += _glass(cabinet)
    from .appliances import appliance_fittings    # stage K: grey stand-ins for the appliances
    return items + appliance_fittings(cabinet)


def fitting_signature(items: list[Fitting]) -> str:
    """Stable text summary used to detect fittings made stale by native edits."""
    text = "|".join(f"{f.key}:{f.kind}:" + ";".join(f"{s.kind}{s.origin}{s.size}{s.direction}" for s in f.solids)
                    for f in items)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
