"""Programs for a horizontal drilling unit (E++): every edge hole of a panel lying flat, in one clamping.

The machine model (generic and documented; check it against your own machine):

- The panel lies flat on the table with one large face up: the face with the most work, the same
  face that lies up on its sheet in the sheet programs (``up_face``). The machine profile places it
  exactly like that face's own program (origin corner, mirrored, turned), so X0 Y0 is the same
  panel corner and the face program and this one run one after the other without unclamping.
- Z0 is the top of the panel (or the table, as the profile says). The controlled point of every
  horizontal drill is its TIP; the drill's axis lies at the programmed Z. Each drill's X, Y and Z
  offsets belong in the controller's tool table: LinuxCNC and FANUC-style controls apply them with
  ``G43 H<n>``; GRBL has no tool table, so its program stops (M0) at every change and the operator
  sets the work offset to the drill tip.
- A drill pointing "X+" moves towards +X while it drills, so it drills the edge that faces −X;
  "X-", "Y+" and "Y-" likewise. A drill with several directions is an angle head turned by hand:
  the program stops with M0 and says where to turn it, and marks the direction with
  ``(MOBILYA HEAD X+)`` for the simulator.
- Every hole: at the travel height (safe Z + how far the unit reaches below the drill) to a point
  ``horizontal_clearance`` outside the edge, down beside the panel to the hole's height, in to the
  depth (holes deeper than 3 × Ø pecked, out of the hole after every peck), straight back out, up.

``validate_horizontal`` runs a program in the simulator and checks, independently of how it was
written: the drill (a box from its tip back by its reach, as wide as its diameter) never touches
the panel except inside a planned hole and along its axis, never deeper than the hole or than its
reach; every hole is drilled where the drilling plan says, to its depth, by a drill of its size
pointing the right way; no rapid move into material that is not drilled yet; the hole lies inside
the panel's thickness and stops short of the far side; neither the drill nor the unit's body goes
below the table; the spindle runs while drilling. Pure Python: no FreeCAD, no Qt.
"""
from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable

from mobilya.domain.drilling import AXIS_INDEX, face_name, face_view
from mobilya.i18n import tr
from mobilya.services.gcode import (
    PECK_RATIO, Check, GcodeError, Program, _Writer, _depth_steps, naive_loads, short_path, simulate,
)
from mobilya.services.machining import HEAD_DIRECTIONS, FaceJob, HorizontalDrill, MachineProfile, Placement, view_job

PECK_DIAMETERS = 2.0          # pecks of a drill without its own setting, in diameters (as the edge programs)
REACH_MARGIN = 1.0            # the unit's body stays this far from the edge at the deepest hole
DRILL_TOLERANCE = 0.05


@dataclass(frozen=True)
class EdgeBore:
    """An edge hole seen from above, on the face lying up (face coordinates, mm)."""
    x: float                  # where the hole enters the edge
    y: float
    dx: float                 # drilling direction on the face (a unit vector along u or v, into the material)
    dy: float
    below: float              # the hole's axis below the face lying up
    diameter: float
    depth: float
    through: bool = False
    name: str = ""
    edge: str = ""            # the edge's name ("Left edge")
    limit: float = 0.0        # the panel's size along the hole: a blind hole stops before it


@dataclass(frozen=True)
class HorizontalJob:
    job: FaceJob              # the face lying up: size with the bands, thickness, material (no work of its own)
    face: str                 # its name ("Top face (inner)")
    bores: tuple[EdgeBore, ...]
    face_stem: str = ""       # the program of the same face ("" when that face has no work)
    skipped: int = 0          # edge holes that are not square to the edge (never in the drilling model)
    up: str = ""              # the face lying up as a drilling-model face key ("Z+")


# ------------------------------------------------------------------------------------------ building
def _ops(view) -> int:
    return sum(1 for _, _, hole in view.points if not hole.angled) + len(view.grooves)


def up_face(entry: Any, part: Any) -> str:
    """The large face lying up: the one with the most work (as on its sheet), else the + face."""
    views = entry.plan.face_views(part.role) if part.role in set(entry.plan.roles()) else []
    best, most = "", 0
    for view in views:
        if view.face[0] == part.thickness_axis and _ops(view) > most:
            best, most = view.face, _ops(view)
    return best or f"{part.thickness_axis}+"


def edge_bores(entry: Any, part: Any, face: str, view=None) -> tuple[list[EdgeBore], int]:
    """The edge holes of one panel seen from ``face`` lying up, and how many are not square to their edge.

    Stage M: shared by the horizontal programs and the woodWOP MPR files."""
    view = view or face_view(entry.cabinet, part, face, [], [])
    u_index, v_index = AXIS_INDEX[view.u_axis], AXIS_INDEX[view.v_axis]
    t_index = AXIS_INDEX[part.thickness_axis]
    bores, skipped = [], 0
    for hole in entry.plan.for_role(part.role):
        if hole.face[0] == part.thickness_axis:
            continue
        if abs(hole.direction[t_index]) > 1e-9 or hole.angled:
            skipped += 1
            continue
        u = hole.origin[u_index]
        du = hole.direction[u_index] * (-1.0 if view.flip_u else 1.0)
        below = part.size[t_index] - hole.origin[t_index] if face[1] == "+" else hole.origin[t_index]
        bores.append(EdgeBore(round(view.width - u if view.flip_u else u, 4), round(hole.origin[v_index], 4),
                              round(du, 6) + 0.0, round(hole.direction[v_index], 6) + 0.0, round(below, 4),
                              hole.diameter, hole.depth, hole.through, hole.name,
                              face_name(entry.cabinet, part, hole.face),
                              part.size[AXIS_INDEX[hole.face[0]]]))
    return bores, skipped


def horizontal_jobs(entries: Iterable[Any]) -> list[HorizontalJob]:
    """One job per drilled panel with edge holes (``entries``: ``DrilledCabinet``s), in the plan's order."""
    from mobilya.services.drilling_export import ascii_name, face_file_name
    jobs = []
    for entry in entries:
        parts = {p.role: p for p in entry.cabinet.parts()}
        for role in entry.plan.roles():
            part = parts[role]
            holes = [h for h in entry.plan.for_role(role) if h.face[0] != part.thickness_axis]
            if not holes:
                continue
            face = up_face(entry, part)
            view = face_view(entry.cabinet, part, face, [], [])
            part_id = entry.part_id(role)
            base = f"{ascii_name(entry.label)}__{ascii_name(part.display_name)}__{ascii_name(tr('Horizontal drilling'))}"
            stem = f"{part_id}__{base}" if part_id else base
            job = view_job(view, part, stem, part_id)
            bores, skipped = edge_bores(entry, part, face, view)
            has_work = any(v.face == face for v in entry.plan.face_views(role)) and _ops(
                next(v for v in entry.plan.face_views(role) if v.face == face))
            jobs.append(HorizontalJob(job, view.name, tuple(bores),
                                      face_file_name(entry, part.display_name, view, "") if has_work else "", skipped,
                                      face))
    return jobs


# ------------------------------------------------------------------------------------------ plan
@dataclass(frozen=True)
class _Hole:
    drill: HorizontalDrill
    direction: str            # HEAD_DIRECTIONS
    x: float                  # entry point, machine mm
    y: float
    z: float                  # axis height, machine Z
    depth: float
    bore: EdgeBore

    @property
    def vector(self) -> tuple[float, float]:
        return {"X+": (1.0, 0.0), "X-": (-1.0, 0.0), "Y+": (0.0, 1.0), "Y-": (0.0, -1.0)}[self.direction]


def _direction(place: Placement, bore: EdgeBore) -> str:
    mx, my = place.vector(bore.dx, bore.dy)
    if abs(mx) > 0.5:
        return "X+" if mx > 0 else "X-"
    return "Y+" if my > 0 else "Y-"


def _drill_for(profile: MachineProfile, diameter: float, direction: str) -> HorizontalDrill | None:
    """A drill of the size pointing that way: a fixed one first, else an angle head that can turn there."""
    fitting = [d for d in profile.horizontal if abs(d.diameter - diameter) <= DRILL_TOLERANCE and direction in d.directions]
    return min(fitting, key=lambda d: (len(d.directions), d.number), default=None)


def travel_height(profile: MachineProfile, thickness: float) -> float:
    """Machine Z of moves over the panel: safe Z above it plus whatever of the unit hangs below the drill."""
    surface = thickness if profile.z_zero == "table" else 0.0
    radius = max((d.diameter / 2 for d in profile.horizontal), default=0.0)
    return surface + profile.safe_z + max(profile.horizontal_low, radius)


def plan_holes(hjob: HorizontalJob, profile: MachineProfile) -> tuple[list[_Hole], list[str]]:
    """The holes the unit can drill, in machine coordinates, and why the others are left out."""
    job = hjob.job
    place = Placement.of(job, profile)
    surface = job.thickness if profile.z_zero == "table" else 0.0
    holes, missing, through, deep, low = [], Counter(), 0, 0, 0
    for bore in hjob.bores:
        if bore.through:
            through += 1
            continue
        direction = _direction(place, bore)
        drill = _drill_for(profile, bore.diameter, direction)
        if drill is None:
            missing[(bore.diameter, direction)] += 1
            continue
        if bore.depth > drill.reach - REACH_MARGIN + 1e-9:
            deep += 1
            continue
        if job.thickness - bore.below < max(profile.horizontal_low, drill.diameter / 2) - 1e-9:
            low += 1
            continue
        x, y = place.point(bore.x, bore.y)
        holes.append(_Hole(drill, direction, round(x, 4), round(y, 4), round(surface - bore.below, 4), bore.depth,
                           bore))
    warnings = [tr("No horizontal drill Ø{diameter} pointing {direction}: {count} hole(s) left out.",
                   diameter=f"{diameter:g}", direction=direction, count=count)
                for (diameter, direction), count in sorted(missing.items())]
    if through:
        warnings.append(tr("{count} through holes in the edges left out: drill them by hand.", count=through))
    if deep:
        warnings.append(tr("{count} edge holes are deeper than the horizontal drill reaches; left out.", count=deep))
    if low:
        warnings.append(tr("{count} edge holes are too low: the unit would touch the table; left out.", count=low))
    if hjob.skipped:
        warnings.append(tr("{count} edge holes are not square to the edge; left out.", count=hjob.skipped))
    return holes, warnings


# ------------------------------------------------------------------------------------------ program
class _HorizontalWriter(_Writer):
    """Moves over the panel at the travel height, so the unit's body clears its top face."""

    def __init__(self, job: FaceJob, profile: MachineProfile):
        super().__init__(job, profile)
        self.travel = travel_height(profile, job.thickness)

    @property
    def safe(self) -> float:
        return self.travel

    def use(self, tool) -> None:
        if self.profile.dialect != "grbl" or self.tool == tool:
            super().use(tool)
            return
        if self.tool is not None:      # GRBL: no tool table; the operator sets the offset to the new drill's tip
            self.retract()
            self.emit("M5")
        self.comment(f"TOOL {tool.label}")
        self.comment(f"Change to {tool.label}: set the work offset X, Y and Z to the tip of this drill, "
                     "then resume")
        self.emit("M0")
        self.emit(f"M3 S{tool.rpm}")
        self.emit(f"G4 P{self.profile.dwell:g}")
        self.tool = tool
        self.loads += 1
        self.retract()


def _peck(drill: HorizontalDrill, depth: float) -> float:
    if drill.stepdown:
        return drill.stepdown
    return PECK_DIAMETERS * drill.diameter if depth > PECK_RATIO * drill.diameter else depth


def generate_horizontal(hjob: HorizontalJob, profile: MachineProfile) -> Program:
    """The program of one panel's edge holes (see the module docstring)."""
    holes, warnings = plan_holes(hjob, profile)
    if not holes:
        raise GcodeError(tr("No edge hole of {part} can be drilled with this horizontal unit.",
                            part=f"{hjob.job.part_id} {hjob.job.title}".strip()))
    job = hjob.job
    w = _HorizontalWriter(job, profile)
    clearance = profile.horizontal_clearance
    drills = {hole.drill.number: hole.drill for hole in holes}
    panel = w.place.panel
    w.start()
    w.comment(f"Freeniture horizontal drilling: {job.part_id} {job.title.split(' — ')[0]}".strip())
    w.comment(f"HORIZONTAL DRILLING UNIT: lay the panel flat, {hjob.face} UP,")
    if hjob.face_stem:
        w.comment(f"placed as for its face program {hjob.face_stem}.nc: the same corner at X0 Y0")
    w.comment(f"Panel {job.width:g} x {job.height:g} x {job.thickness:g} mm {job.material}, {len(holes)} edge holes")
    w.comment(f"Profile {profile.name}, {profile.dialect}, units {profile.units}, origin {profile.origin}"
              + (", mirrored" if profile.mirror else "") + (", turned" if w.place.rotate else ""))
    w.comment(f"Machine area X {w.plain(panel[0])}..{w.plain(panel[2])} Y {w.plain(panel[1])}..{w.plain(panel[3])}, "
              f"Z0 = {'table' if profile.z_zero == 'table' else 'panel top'}, travel Z {w.plain(w.travel)}")
    if profile.dialect == "grbl":
        w.comment("The drill TIP is the controlled point. GRBL has no tool table: at every M0 set the work "
                  "offset to the tip of the drill.")
    else:
        w.comment("The drill TIP is the controlled point: set each drill's X, Y and Z offsets in the tool table "
                  "(G43 H).")
    w.comment(f"A drill pointing X+ moves towards +X while drilling. Each hole: {clearance:g} mm outside the "
              "edge, down beside the panel, in, straight back out, up.")
    w.comment("Hold the panel by its faces (vacuum or clamps on the faces); keep every edge free.")
    w.comment("!!! DRY-RUN THIS PROGRAM ON YOUR MACHINE FIRST: in the air or with Z raised. "
              "Check the drills, their offsets and the origin before drilling. !!!")
    for number in sorted(drills):
        drill = drills[number]
        w.comment(f"{drill.label}: S{drill.rpm} feed {drill.feed:g} down {drill.plunge:g} mm/min, "
                  f"reach {drill.reach:g} mm")
    w.begin()
    natural = [hole.drill.number for hole in holes]
    for number in sorted(drills):
        drill = drills[number]
        w.use(drill)
        for direction in (d for d in HEAD_DIRECTIONS if d in drill.directions):
            group = [hole for hole in holes if hole.drill.number == number and hole.direction == direction]
            if not group:
                continue
            if len(drill.directions) > 1:      # an angle head: the operator turns it
                w.retract()
                w.comment(f"Turn the angle head so that the drill points {direction}, then resume.")
                w.emit("M0")
            w.emit(f"(MOBILYA HEAD {direction})")
            w.comment(f"MOBILYA OP HDRILL D{drill.diameter:g} {direction} {len(group)} holes")
            mx, my = group[0].vector
            points = [(hole.x - mx * clearance, hole.y - my * clearance, index) for index, hole in enumerate(group)]
            for ax, ay, index in short_path(points, w.xy):
                hole = group[index]
                w.rapid_xy(ax, ay)
                w.plunge(hole.z)
                reached = 0.0
                for target in _depth_steps(hole.depth, _peck(drill, hole.depth)):
                    if reached:
                        w.emit(f"G0 X{w.n(hole.x + mx * reached)} Y{w.n(hole.y + my * reached)}")
                    w.cut(hole.x + mx * target, hole.y + my * target)
                    w.emit(f"G0 X{w.n(ax)} Y{w.n(ay)}")         # straight back out of the hole
                    w.xy = (ax, ay)
                    reached = target
                w.retract()
    w.finish()
    w.warn(warnings)
    return Program("\n".join(w.lines) + "\n", warnings, sorted(drills), w.loads, naive_loads(natural))


# ------------------------------------------------------------------------------------------ checks
def _box(point, direction: str, drill: HorizontalDrill) -> list[tuple[float, float]]:
    """The drill as an axis-aligned box: from the tip back by its reach, as wide and high as its diameter."""
    axis = 0 if direction[0] == "X" else 1
    sign = 1.0 if direction[1] == "+" else -1.0
    r = drill.diameter / 2
    box = [(point[0] - r, point[0] + r), (point[1] - r, point[1] + r), (point[2] - r, point[2] + r)]
    tip = point[axis]
    box[axis] = tuple(sorted((tip, tip - sign * drill.reach)))
    return box


def validate_horizontal(hjob: HorizontalJob, profile: MachineProfile, text: str) -> Check:
    """Check a horizontal drilling program against its panel (see the module docstring)."""
    moves = simulate(text)
    check = Check(moves=moves)
    job = hjob.job
    place = Placement.of(job, profile)
    x0, y0, x1, y1 = place.panel
    surface = job.thickness if profile.z_zero == "table" else 0.0
    table = surface - job.thickness
    eps = 0.003 if profile.units == "inch" else 0.0011      # the program rounds to 0.0001 in / 0.001 mm
    drills = {d.number: d for d in profile.horizontal}
    vertical = {t.number for t in profile.tools}
    holes, _ = plan_holes(hjob, profile)
    drilled = [0.0] * len(holes)
    panel = ((x0, x1), (y0, y1), (table, surface))

    def touches(box) -> bool:
        return all(min(a[1], b[1]) - max(a[0], b[0]) > eps for a, b in zip(box, panel))

    for move in moves:
        (sx, sy, sz), (ex, ey, ez) = move.start, move.end
        if move.tool not in drills:
            if move.tool and move.tool not in vertical:
                check.problems.append(tr("unknown tool T{tool}", tool=move.tool))
            elif ez < surface + profile.safe_z - eps:
                check.problems.append(tr("a tool that is not a horizontal drill goes below the safe height at X{x} "
                                         "Y{y}", x=f"{ex:.2f}", y=f"{ey:.2f}"))
            continue
        drill = drills[move.tool]
        direction = move.head
        low = min(sz, ez) - max(profile.horizontal_low, drill.diameter / 2)
        if low < table - eps:
            check.problems.append(tr("the horizontal unit would touch the table at X{x} Y{y} Z{z}", x=f"{ex:.2f}",
                                     y=f"{ey:.2f}", z=f"{min(sz, ez):.3f}"))
        if not direction:
            if min(sz, ez) < surface + drill.diameter / 2 + profile.safe_z - eps and (sx, sy) != (ex, ey):
                check.problems.append(tr("the horizontal drill moves low without a direction at X{x} Y{y}",
                                         x=f"{ex:.2f}", y=f"{ey:.2f}"))
            continue
        if direction not in drill.directions:
            check.problems.append(tr("T{tool} cannot point {direction}", tool=move.tool, direction=direction))
            continue
        start, end = _box(move.start, direction, drill), _box(move.end, direction, drill)
        hull = [(min(a[0], b[0]), max(a[1], b[1])) for a, b in zip(start, end)]
        if not touches(hull):
            continue
        axis = 0 if direction[0] == "X" else 1
        cross = 1 - axis
        found = None
        for index, hole in enumerate(holes):
            if hole.drill.number != move.tool or hole.direction != direction:
                continue
            entry = (hole.x, hole.y)
            if all(abs(p[cross] - entry[cross]) <= eps and abs(p[2] - hole.z) <= eps for p in (move.start, move.end)):
                found = index
                break
        if found is None:
            check.problems.append(tr("the horizontal drill touches the panel off a hole at X{x} Y{y} Z{z}",
                                     x=f"{ex:.2f}", y=f"{ey:.2f}", z=f"{ez:.3f}"))
            continue
        hole = holes[found]
        sign = 1.0 if direction[1] == "+" else -1.0
        entry = (hole.x, hole.y)[axis]
        depth_start = (move.start[axis] - entry) * sign
        depth_end = (move.end[axis] - entry) * sign
        if max(depth_start, depth_end) > hole.depth + eps:
            check.problems.append(tr("too deep: {depth} mm at X{x} Y{y} ({op})", depth=f"{max(depth_start, depth_end):.3f}",
                                     x=f"{ex:.2f}", y=f"{ey:.2f}", op=move.op))
        if max(depth_start, depth_end) > drill.reach - REACH_MARGIN + eps:
            check.problems.append(tr("the unit's body would touch the edge at X{x} Y{y}", x=f"{ex:.2f}", y=f"{ey:.2f}"))
        if depth_end > depth_start + eps:                  # going in
            if move.kind == "rapid" and depth_end > drilled[found] + eps:
                check.problems.append(tr("rapid move into the panel at X{x} Y{y} Z{z}", x=f"{ex:.2f}", y=f"{ey:.2f}",
                                         z=f"{ez:.3f}"))
            elif move.kind != "rapid" and not move.spindle:
                check.problems.append(tr("cutting without the spindle at X{x} Y{y}", x=f"{ex:.2f}", y=f"{ey:.2f}"))
            drilled[found] = max(drilled[found], depth_end)
    for index, hole in enumerate(holes):
        if drilled[index] < hole.depth - eps:
            check.problems.append(tr("the hole at X{x} Y{y} is not drilled to its depth ({depth} of {needed} mm)",
                                     x=f"{hole.x:.2f}", y=f"{hole.y:.2f}", depth=f"{drilled[index]:.2f}",
                                     needed=f"{hole.depth:g}"))
        r = hole.bore.diameter / 2
        if hole.z - r < table - eps or hole.z + r > surface + eps:
            check.problems.append(tr("the hole at X{x} Y{y} breaks out of the panel's faces", x=f"{hole.x:.2f}",
                                     y=f"{hole.y:.2f}"))
        if hole.depth >= hole.bore.limit - eps:
            check.problems.append(tr("hole at X{x} is deeper than the part", x=f"{hole.x:g}"))
    check.deepest = max(drilled, default=0.0)
    check.problems = list(dict.fromkeys(check.problems))
    return check


def drilled_holes(moves, panel: tuple[float, float, float, float]) -> dict[tuple, float]:
    """``{(direction, entry x, entry y, axis z): depth}`` of what the simulated moves drill into the panel's
    outline, from the moves alone (the tests compare it with the drilling plan)."""
    x0, y0, x1, y1 = panel
    found: dict[tuple, float] = {}
    for move in moves:
        if move.kind != "feed" or not move.head or abs(move.start[2] - move.end[2]) > 1e-9:
            continue
        axis = 0 if move.head[0] == "X" else 1
        sign = 1.0 if move.head[1] == "+" else -1.0
        if (move.end[axis] - move.start[axis]) * sign <= 1e-9 or abs(move.start[1 - axis] - move.end[1 - axis]) > 1e-9:
            continue
        edge = {"X+": x0, "X-": x1, "Y+": y0, "Y-": y1}[move.head]
        depth = (move.end[axis] - edge) * sign
        if depth <= 0:
            continue
        entry = [0.0, 0.0]
        entry[axis], entry[1 - axis] = edge, move.end[1 - axis]
        key = (move.head, round(entry[0], 2), round(entry[1], 2), round(move.end[2], 2))
        found[key] = max(found.get(key, 0.0), round(depth, 3))
    return found


def horizontal_svg(hjob: HorizontalJob, profile: MachineProfile, moves=None) -> str:
    """The panel from above as the machine sees it, every edge hole from above (its diameter wide and its depth
    long, entering from the edge) and the tool paths of the simulated program."""
    from html import escape
    from mobilya.services.svg_preview import COLORS, MARGIN, _n
    job = hjob.job
    place = Placement.of(job, profile)
    x0, y0, x1, y1 = place.panel
    reach = max((d.reach for d in profile.horizontal), default=0.0) + profile.horizontal_clearance if moves else 0.0
    left, bottom = x0 - MARGIN - reach, y0 - MARGIN - reach
    width, height = x1 - x0 + 2 * (MARGIN + reach), y1 - y0 + 2 * (MARGIN + reach) + 14
    stroke = max(width, height) / 900
    title = f"{job.part_id}  {job.title.split(' — ')[0]} — {hjob.face}".strip()
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(width)}mm" height="{_n(height)}mm" '
             f'viewBox="{_n(left)} {_n(-(bottom + height))} {_n(width)} {_n(height)}">',
             f"<title>{escape(title)}</title>",
             f'<rect x="{_n(left)}" y="{_n(-(bottom + height))}" width="{_n(width)}" height="{_n(height)}" fill="white"/>',
             f'<text x="{_n(x0)}" y="{_n(-(y1 + MARGIN * 0.4 + reach))}" font-family="Segoe UI, Arial, sans-serif" '
             f'font-size="{_n(min(12.0, width / 40))}" fill="#263445">{escape(title)}</text>',
             '<g transform="scale(1,-1)">',
             f'<rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(x1 - x0)}" height="{_n(y1 - y0)}" fill="{COLORS["panel"]}" '
             f'stroke="{COLORS["outline"]}" stroke-width="{_n(stroke * 2)}"/>']
    holes, _ = plan_holes(hjob, profile)
    for hole in holes:
        mx, my = hole.vector
        r = hole.bore.diameter / 2
        if mx:
            (rx0, rx1), (ry0, ry1) = sorted((hole.x, hole.x + mx * hole.depth)), (hole.y - r, hole.y + r)
        else:
            (rx0, rx1), (ry0, ry1) = (hole.x - r, hole.x + r), sorted((hole.y, hole.y + my * hole.depth))
        parts.append(f'<rect x="{_n(rx0)}" y="{_n(ry0)}" width="{_n(rx1 - rx0)}" height="{_n(ry1 - ry0)}" '
                     f'fill="{COLORS["blind"]}" fill-opacity="0.55" stroke="{COLORS["blind"]}" '
                     f'stroke-width="{_n(stroke)}"/>')
    for move in moves or ():
        points = move.points()
        if len(points) < 2 or all(abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9 for a, b in zip(points, points[1:])):
            continue
        kind = "rapid" if move.kind == "rapid" else "feed"
        dash = f' stroke-dasharray="{_n(stroke * 4)}"' if kind == "rapid" else ""
        path = " ".join(f"{_n(px)},{_n(py)}" for px, py, _ in points)
        parts.append(f'<polyline points="{path}" fill="none" stroke="{COLORS[kind]}" stroke-width="{_n(stroke * 0.8)}"'
                     f'{dash} stroke-opacity="0.8"/>')
    size = min(30.0, (x1 - x0) / 6, (y1 - y0) / 3)
    parts.append(f'<path d="M0,0 L{_n(size)},0 M0,0 L0,{_n(size)}" stroke="#c0392b" stroke-width="{_n(stroke * 2.5)}"/>')
    parts.append(f'<circle cx="0" cy="0" r="{_n(size / 8)}" fill="#c0392b"/>')
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"
