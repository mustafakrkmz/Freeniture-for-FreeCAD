"""The installation drawing (montaj resmi): what the fitter needs on site, worked out from the room and the units.

Pure Python, no Qt: the PDF (``ui.installation_pdf``) paints what this module works out.

* **Installation numbers** in the order the units go in: tall units, then base units, then wall units; within each,
  from the room corner where the runs meet outward (one arm, then the other), islands and peninsulas after the
  runs on the walls. Appliance slots are dimensioned but not numbered (nothing is fitted there but the appliance).
* **Running (chain) dimensions** of every wall from the corner the numbering starts at: each unit, its fillers or
  decor end panels and the free gaps, closed to the wall length so the fitter can check the wall before fitting.
* **Heights from the finished floor**: plinth/legs with their adjusting range, worktop top, the wall units' underside
  and top and the **hanging rail** with its plug points. The project's hardware list counts the hangers
  (``hardware.wall_hangers``) but no rail, so the rail follows the stated standard below (``HANGER_RAIL_DROP`` …).
* **Service points** (the room's markers) with their height and distance, and the conflicts worth a warning: a box
  behind a cabinet side or the worktop edge, a rail plug drilled right beside one.
* **Supplies** for the installation: legs, levelling feet, worktop joint bolts and strips from the hardware lists;
  hangers, rail and plugs from the hanging standard.
"""
from dataclasses import dataclass, field
import math
from typing import Any, Iterable

from mobilya import units as measure
from mobilya.domain.cabinet import Cabinet
from mobilya.domain.hardware import hardware
from mobilya.domain.kitchen import Attachment, attachment, free_runs, is_tall, row_of, spec_of
from mobilya.domain.room import MARKER_KINDS, MARKER_SIZE, Room
from mobilya.errors import FurnitureError
from mobilya.i18n import tr

# --- the hanging standard (the rail; Freeniture's hardware list counts only the hangers) ----------------------
# Concealed, adjustable wall-cabinet hangers (e.g. Camar 807, Häfele 290.xx) hook over a steel wall rail. The rail's
# top edge lies about this far below the cabinet's top; the hangers then adjust the cabinet about ±10 mm in height
# and in depth. Check the datasheet of the hanger actually used and correct the rail line if it differs.
HANGER_RAIL_DROP = 30.0
HANGER_ADJUST = 10.0          # ± height adjustment of such a hanger (stated on the sheet, not used in a sum)
HANGERS_PER_UNIT = 2          # one in each top back corner of a wall unit
RAIL_JOIN = 100.0             # wall units this close (a filler between them) share one rail
RAIL_END_INSET = 50.0         # the first and last plug this far inside the rail's ends
RAIL_PLUG_SPACING = 400.0     # plugs at most this far apart along the rail (and at least two per rail)
# --- levelling: how far the feet reach above their nominal height -----------------------------------------
LEG_TRAVEL = 20.0             # adjustable kitchen legs: typically nominal … nominal + 20 mm (check the catalogue)
LEVELLER_TRAVEL = 15.0        # M8 levelling feet in a threaded insert: about 15 mm of thread to screw out
# --- the site ---------------------------------------------------------------------------------------------
CORNER_NEAR = 1000.0          # a unit ending this close to a room corner stands in it (the other arm's depth + blind)
SERVICE_CLEARANCE = 100.0     # no plug this close beside a service point: cables and pipes run vertically from it
REFERENCE_LINE = 1000.0       # the level line the fitter marks above the floor's highest point
WALL_STRAIGHTNESS = 3.0       # mm of light under a 2 m straightedge before the wall needs packing
CLOSE = 0.5                   # mm: chains closing within this are closed
GROUPS = ("tall", "base", "wall")
LEVELS = ("plinth", "worktop", "wall_bottom", "rail", "wall_top", "tall_top")


def level_name(key: str) -> str:
    return {"plinth": tr("Top of plinth / legs"), "worktop": tr("Top of the worktop"),
            "wall_bottom": tr("Underside of wall units"), "rail": tr("Top edge of the hanging rail"),
            "wall_top": tr("Top of wall units"), "tall_top": tr("Top of tall units")}[key]


def needs_room() -> str:
    """The one sentence a project without a room gets instead of an installation drawing."""
    return tr("The installation drawing needs a room: draw the walls in the Room tab first, then place the units "
              "on them.")


@dataclass(frozen=True)
class Fitted:
    """One unit of the project in installation order."""
    number: int                   # installation number; 0 for an appliance slot (not fitted as a cabinet)
    name: str
    label: str
    code: str                     # production ID ("M1-D3")
    group: str                    # "tall" | "base" | "wall"
    wall: int | None              # None: island, peninsula or a unit standing free
    start: float                  # along the wall: outer left edge (fillers and decor end panels included)
    end: float
    carcass: tuple[float, float]  # along the wall: the carcass's own sides
    z: float
    height: float
    slot: bool
    model: dict = field(compare=False, repr=False, hash=False, default_factory=dict)
    spec: Cabinet | None = field(compare=False, repr=False, hash=False, default=None)

    @property
    def tag(self) -> str:
        return str(self.number) if self.number else ""


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    kind: str                     # "unit" | "filler" | "slot" | "free"
    number: int = 0

    @property
    def width(self) -> float:
        return round(self.end - self.start, 3)


@dataclass(frozen=True)
class Chain:
    """The running dimensions of one row (floor or wall units) of one wall, from ``origin`` ("start" | "end")."""
    wall: int
    row: str
    length: float
    origin: str
    segments: tuple[Segment, ...]
    overlap: float = 0.0          # mm the units overlap each other or run past the wall: the chain does not close

    @property
    def marks(self) -> list[float]:
        values = {0.0, round(self.length, 3)} | {round(v, 3) for s in self.segments for v in (s.start, s.end)}
        return sorted(values)

    def running(self, along: float) -> float:
        """Distance of a point on the wall from the corner the dimensions start at."""
        return round(along if self.origin == "start" else self.length - along, 3) + 0.0

    @property
    def total(self) -> float:
        return round(sum(s.width for s in self.segments), 3)

    @property
    def closes(self) -> bool:
        return self.overlap < CLOSE and abs(self.total - self.length) < CLOSE

    @property
    def has_units(self) -> bool:
        return any(s.kind != "free" for s in self.segments)


@dataclass(frozen=True)
class Rail:
    wall: int
    start: float
    end: float
    top: float                    # height of its top edge above the floor
    plugs: tuple[float, ...]      # along the wall
    units: tuple[int, ...]

    @property
    def length(self) -> float:
        return round(self.end - self.start, 3)


@dataclass(frozen=True)
class ServicePoint:
    name: str
    kind: str
    wall: int
    along: float
    height: float
    running: float                # from the wall's dimension origin
    behind: str = ""              # the unit it is behind ("3", or an appliance slot's name)
    problems: tuple[str, ...] = ()


@dataclass(frozen=True)
class Level:
    key: str
    value: float

    @property
    def name(self) -> str:
        return level_name(self.key)


@dataclass(frozen=True)
class Supply:
    name: str
    quantity: float
    unit: str
    note: str = ""
    source: str = "list"          # "list": the project's hardware lists; "standard": the hanging standard above


@dataclass
class WallPlan:
    wall: int
    length: float
    origin: str
    floor: Chain
    upper: Chain
    rails: list[Rail]
    services: list[ServicePoint]
    levels: list[Level]


@dataclass
class InstallPlan:
    fitted: list[Fitted]
    walls: dict[int, WallPlan]
    supplies: list[Supply]
    warnings: list[str]
    footing: list[str]
    steps: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)

    def unit(self, name: str) -> Fitted | None:
        return next((f for f in self.fitted if f.name == name), None)

    @property
    def numbered(self) -> list[Fitted]:
        return [f for f in self.fitted if f.number]


# --- the order of work --------------------------------------------------------------------------------
def _group(model: dict[str, Any], spec: Cabinet) -> str:
    if row_of(model) == "wall":
        return "wall"
    return "tall" if is_tall(model, spec) else "base"


def corner(room: Room, attached: Iterable[Attachment]) -> int | None:
    """The wall whose end is the room corner the fitting starts at: the corner with units on both arms (or one),
    the first such corner of the room; None for a single wall, a galley or units away from every corner."""
    attached = list(attached)
    count = len(room.walls)
    if room.layout != "chain" or count < 2:
        return None
    best: tuple[int, int] | None = None
    for wall in range(1, count + 1):
        if not room.joined(wall)[1]:
            continue
        following = wall % count + 1
        length = room.frame(wall).length
        score = int(any(a.wall == wall and length - a.end <= CORNER_NEAR for a in attached)) + \
            int(any(a.wall == following and a.offset <= CORNER_NEAR for a in attached))
        if score and (best is None or score > best[0]):
            best = (score, wall)
    return None if best is None else best[1]


def arms(room: Room, attached: Iterable[Attachment]) -> tuple[tuple[tuple[int, ...], ...], dict[int, str], bool]:
    """(the walks outward, each a tuple of walls in walking order; every wall's dimension origin; from a corner).

    From a corner after wall k the first arm walks back along wall k, k−1 … (each from its end), the second along
    k+1, k+2 … (each from its start); a closed room shares its walls between the two. Without a corner every wall is
    a walk of its own, from the end its units come closest to (its start when even)."""
    attached = list(attached)
    count = len(room.walls)
    k = corner(room, attached)
    if k is None:
        origins = {}
        for frame in room.frames():
            own = [a for a in attached if a.wall == frame.number]
            from_start = min((a.offset for a in own), default=0.0)
            from_end = min((frame.length - a.end for a in own), default=0.0)
            origins[frame.number] = "end" if from_end < from_start - CLOSE else "start"
        return tuple((n,) for n in range(1, count + 1)), origins, False
    if room.joined(count)[1]:             # a closed room
        half = count // 2
        forward = tuple((k - 1 + j) % count + 1 for j in range(1, half + 1))
        back = tuple((k - 1 - j) % count + 1 for j in range(0, count - half))
    else:
        forward = tuple(range(k + 1, count + 1))
        back = tuple(range(k, 0, -1))
    origins = {**{w: "end" for w in back}, **{w: "start" for w in forward}}
    return (back, forward), origins, True


def _walk(room: Room, walks: tuple[tuple[int, ...], ...], origins: dict[int, str], found: Attachment
          ) -> tuple[int, float]:
    """(walk index, distance from the walk's corner) of a unit on a wall."""
    for index, walk in enumerate(walks):
        if found.wall in walk:
            before = sum(room.frame(w).length for w in walk[:walk.index(found.wall)])
            length = room.frame(found.wall).length
            near = found.offset if origins[found.wall] == "start" else length - found.end
            return index, before + near
    return len(walks), found.offset


def installation_order(room: Room, models: Iterable[dict[str, Any]], units: dict[str, str] | None = None
                       ) -> list[Fitted]:
    """Every unit of the project with its installation number (tall, base, wall units; corner first, outward)."""
    units = units or {}
    entries = []
    for model in models:
        try:
            spec = spec_of(model)
        except (KeyError, TypeError, ValueError):
            continue
        entries.append((model, spec, attachment(room, model, spec)))
    walks, origins, from_corner = arms(room, [a for _, _, a in entries if a is not None])
    runs = {}
    for index, run in enumerate(free_runs(room, [m for m, _, _ in entries])):
        for position, unit in enumerate(run.units):
            runs[unit.model.get("name", "")] = (index, position)
    keyed = []
    for model, spec, found in entries:
        group = _group(model, spec)
        name = model.get("name", "")
        if found is not None:
            walk, distance = _walk(room, walks, origins, found)
            key = (0, walk, distance)
        elif name in runs:
            key = (1, *runs[name])
        else:
            key = (2, 0, 0.0)
        keyed.append((group, key, name, model, spec, found))
    if from_corner:
        # Corner first: within each group the walk whose nearest unit is closest to the corner goes first.
        for group in GROUPS:
            nearest = {}
            for g, key, *_ in keyed:
                if g == group and key[0] == 0:
                    nearest[key[1]] = min(nearest.get(key[1], math.inf), key[2])
            rank = {walk: place for place, walk in enumerate(sorted(nearest, key=lambda w: (nearest[w], w)))}
            keyed = [(g, (k[0], rank.get(k[1], k[1]), k[2]) if g == group and k[0] == 0 else k, *rest)
                     for g, k, *rest in keyed]
    keyed.sort(key=lambda item: (GROUPS.index(item[0]), item[1], item[2]))
    result, number = [], 0
    for group, _, name, model, spec, found in keyed:
        slot = spec.is_gap
        if not slot:
            number += 1
        z = float(model.get("placement", {}).get("z", 0.0))
        if found is not None:
            start, end = found.offset, found.end
            carcass = (round(start + spec.outer_left, 3), round(end - spec.outer_right, 3))
        else:
            start = end = 0.0
            carcass = (0.0, 0.0)
        result.append(Fitted(0 if slot else number, name, model.get("label") or name, units.get(name, ""), group,
                             found.wall if found is not None else None, start, end, carcass, z, float(spec.height),
                             slot, model, spec))
    return result


# --- running dimensions -------------------------------------------------------------------------------
def wall_chain(fitted: Iterable[Fitted], wall: int, row: str, length: float, origin: str) -> Chain:
    """The chain of one row of a wall: free gaps, fillers (decor end panels) and units, from 0 to the wall length."""
    own = sorted((f for f in fitted if f.wall == wall and (f.group == "wall") == (row == "wall")),
                 key=lambda f: (f.start, f.end))
    segments: list[Segment] = []
    position, overlap = 0.0, 0.0

    def add(start: float, end: float, kind: str, number: int = 0) -> None:
        if end - start > CLOSE:
            segments.append(Segment(round(start, 3), round(end, 3), kind, number))

    for unit in own:
        if unit.start > position + CLOSE:
            add(position, unit.start, "free")
        elif unit.start < position - CLOSE:
            overlap += position - unit.start
        left = max(unit.start, position)
        add(left, max(unit.carcass[0], left), "filler")
        add(max(unit.carcass[0], left), unit.carcass[1], "slot" if unit.slot else "unit", unit.number)
        add(max(unit.carcass[1], left), unit.end, "filler")
        position = max(position, unit.end)
    if position < length - CLOSE:
        add(position, length, "free")
    elif position > length + CLOSE:
        overlap += position - length
    return Chain(wall, row, length, origin, tuple(segments), round(overlap, 3))


# --- hanging rails --------------------------------------------------------------------------------------
def plug_points(start: float, end: float, spacing: float = RAIL_PLUG_SPACING, inset: float = RAIL_END_INSET
                ) -> tuple[float, ...]:
    """Plug positions along a rail: one ``inset`` inside each end and evenly between, at most ``spacing`` apart."""
    a, b = start + inset, end - inset
    if b - a < 1.0:
        return (float(round((start + end) / 2)),)
    steps = max(1, math.ceil((b - a) / spacing - 1e-9))
    return tuple(float(round(a + (b - a) * i / steps)) for i in range(steps + 1))


def wall_rails(fitted: Iterable[Fitted], wall: int) -> list[Rail]:
    """One rail under every row of wall units hanging side by side at the same top height."""
    own = sorted((f for f in fitted if f.wall == wall and f.group == "wall" and not f.slot),
                 key=lambda f: f.carcass[0])
    groups: list[list[Fitted]] = []
    for unit in own:
        last = groups[-1][-1] if groups else None
        if last is not None and unit.carcass[0] - last.carcass[1] <= RAIL_JOIN and \
                abs((unit.z + unit.height) - (last.z + last.height)) < 1.0:
            groups[-1].append(unit)
        else:
            groups.append([unit])
    rails = []
    for group in groups:
        start, end = group[0].carcass[0], max(u.carcass[1] for u in group)
        top = round(group[0].z + group[0].height - HANGER_RAIL_DROP, 1)
        rails.append(Rail(wall, start, end, top, plug_points(start, end), tuple(u.number for u in group)))
    return rails


# --- service points ------------------------------------------------------------------------------------
def _overlaps(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return min(a[1], b[1]) - max(a[0], b[0]) > 0.0


def service_points(room: Room, fitted: Iterable[Fitted], wall: int, chain: Chain, rails: Iterable[Rail]
                   ) -> list[ServicePoint]:
    """The markers on a wall with their distance from the dimension origin, and what is wrong where they are."""
    fitted = [f for f in fitted if f.wall == wall]
    rails = list(rails)
    points = []
    for opening in room.on_wall(wall, MARKER_KINDS):
        across = (opening.position - MARKER_SIZE / 2, opening.position + MARKER_SIZE / 2)
        up = (opening.elevation - MARKER_SIZE / 2, opening.elevation + MARKER_SIZE / 2)
        behind = ""
        problems = []
        for unit in fitted:
            top = unit.z + unit.height + (unit.spec.worktop_thickness if unit.group != "wall" else 0.0)
            if unit.start <= opening.position <= unit.end and unit.z <= opening.elevation <= top:
                behind = unit.tag or unit.label
            if unit.slot:
                continue
            for part in unit.spec.parts():
                if part.role not in ("left", "right"):
                    continue
                x0 = unit.carcass[0] + part.position[0]
                z0 = unit.z + part.position[2]
                if _overlaps(across, (x0, x0 + part.size[0])) and _overlaps(up, (z0, z0 + part.size[2])):
                    problems.append(tr("{point} is behind the side of unit {number}: move the box sideways before "
                                       "the unit goes in.", point=opening.name, number=unit.number))
                    break
            if unit.group != "wall" and unit.spec.worktop_thickness:
                band = (unit.z + unit.height, unit.z + unit.height + unit.spec.worktop_thickness)
                if _overlaps(across, (unit.start, unit.end)) and _overlaps(up, band):
                    problems.append(tr("{point} is behind the worktop edge over unit {number} ({low}–{high} mm): "
                                       "move it above or below the worktop.", point=opening.name, number=unit.number,
                                       low=measure.size(round(band[0], 1)), high=measure.size(round(band[1], 1))))
        for rail in rails:
            for plug in rail.plugs:
                if abs(plug - opening.position) <= SERVICE_CLEARANCE:
                    problems.append(tr("A rail plug at {position} mm is only {distance} mm beside {point}: cables or "
                                       "pipes may run there; check with a detector or move the plug.",
                                       position=measure.size(chain.running(plug)),
                                       distance=measure.size(round(abs(plug - opening.position))), point=opening.name))
        points.append(ServicePoint(opening.name, opening.kind, wall, opening.position, opening.elevation,
                                   chain.running(opening.position), behind, tuple(dict.fromkeys(problems))))
    return sorted(points, key=lambda p: p.running)


# --- heights -------------------------------------------------------------------------------------------
def wall_levels(fitted: Iterable[Fitted], rails: Iterable[Rail]) -> list[Level]:
    found: dict[tuple[str, float], None] = {}
    for unit in fitted:
        if unit.group == "wall":
            if not unit.slot:
                found[("wall_bottom", round(unit.z, 1))] = None
                found[("wall_top", round(unit.z + unit.height, 1))] = None
            continue
        if unit.spec.plinth_height and not unit.slot:
            found[("plinth", round(unit.z + unit.spec.plinth_height, 1))] = None
        if unit.spec.worktop_thickness and not unit.slot:
            found[("worktop", round(unit.z + unit.height + unit.spec.worktop_thickness, 1))] = None
        if unit.group == "tall":
            found[("tall_top", round(unit.z + unit.height, 1))] = None
    for rail in rails:
        found[("rail", rail.top)] = None
    levels = [Level(key, value) for key, value in found]
    # One line per height: the top of a tall unit at the wall units' top is said once.
    unique: dict[float, Level] = {}
    for level in sorted(levels, key=lambda l: (l.value, LEVELS.index(l.key))):
        unique.setdefault(level.value, level)
    return sorted(unique.values(), key=lambda l: l.value)


def footing_text(spec: Any) -> str:
    """How a cabinet is levelled on site: by its legs (November 2026: by the legs' model) or under its plinth."""
    height = spec.plinth_height
    if spec.on_feet and spec.leg_model == "leveller":
        return tr("Levelling feet: {low} to {high} mm under the carcass", low=measure.size(height),
                  high=measure.size(height + LEVELLER_TRAVEL))
    if spec.on_feet and spec.leg_model == "adjustable":
        return tr("Adjustable legs {height} mm: set from {low} to {high} mm", height=measure.size(height),
                  low=measure.size(height), high=measure.size(height + LEG_TRAVEL))
    if spec.on_feet:
        from mobilya.domain.legs import model_name
        if spec.leg.adjustable:
            return tr("{legs} {height} mm: their levelling feet turn a few millimetres", legs=model_name(spec.leg_model),
                      height=measure.size(height))
        return tr("{legs} {height} mm: no adjustment; level with packers under the legs",
                  legs=model_name(spec.leg_model), height=measure.size(height))
    return tr("Plinth {height} mm: level with packers under the plinth (it has no adjustment)",
              height=measure.size(height))


# --- supplies ------------------------------------------------------------------------------------------
INSTALL_KEYS = ("leg_", "leveller_", "insert_m8")


def supplies(fitted: list[Fitted], rails: list[Rail], models: list[dict[str, Any]]) -> tuple[list[Supply], int, list]:
    """(what the fitter takes to the site, worktop joints, the worktop pieces): legs, levelling feet and worktop
    items from the hardware lists; hangers, rails and plugs from the hanging standard."""
    merged: dict[str, Supply] = {}
    for unit in fitted:
        for item in hardware(unit.spec):
            if item.key.startswith(INSTALL_KEYS):
                known = merged.get(item.key)
                merged[item.key] = Supply(item.name, item.quantity + (known.quantity if known else 0), item.unit,
                                          item.note)
    result = list(merged.values())
    pieces, joints = [], []
    try:
        from mobilya.domain.layout import worktop_joints, worktop_pieces
        from mobilya.services.project import worktop_hardware
        pieces = worktop_pieces(models)
        joints = worktop_joints(pieces)
        if joints:
            result.append(Supply(tr("Worktop joints"), len(joints), tr("pcs"), "; ".join(
                f"{_worktop(j.first)} / {_worktop(j.second)}" for j in joints)))
        result += [Supply(item.name, item.quantity, item.unit, item.note) for item in worktop_hardware(pieces, models)]
    except (ValueError, KeyError):
        pass
    hanging = [u for u in fitted if u.group == "wall" and not u.slot]
    if hanging:
        result.append(Supply(tr("Wall-cabinet hanger, concealed and adjustable"), HANGERS_PER_UNIT * len(hanging),
                             tr("pcs"), tr("{count} per wall unit, in its top back corners", count=HANGERS_PER_UNIT),
                             "standard"))
    if rails:
        result.append(Supply(tr("Hanging rail (steel)"), round(sum(r.length for r in rails) / 1000, 2), "m",
                             tr("{count} pieces: {lengths} mm", count=len(rails),
                                lengths=", ".join(measure.size(round(r.length)) for r in rails)), "standard"))
        plugs = sum(len(r.plugs) for r in rails)
        result.append(Supply(tr("Wall plug Ø8 with screw 5×60 for the rail"), plugs, tr("pcs"),
                             tr("brick or concrete; plasterboard needs cavity anchors"), "standard"))
    return result, len(joints), pieces


def _worktop(role: str) -> str:
    try:
        return tr("Worktop {number}", number=int(role.rsplit("_", 1)[1]))
    except (IndexError, ValueError):
        return role


# --- the whole plan ------------------------------------------------------------------------------------
def numbers_text(numbers: Iterable[int]) -> str:
    """``1–3, 5``: installation numbers with runs shortened."""
    values = sorted(set(n for n in numbers if n))
    parts, index = [], 0
    while index < len(values):
        last = index
        while last + 1 < len(values) and values[last + 1] == values[last] + 1:
            last += 1
        parts.append(str(values[index]) if last == index else
                     f"{values[index]}, {values[last]}" if last == index + 1 else f"{values[index]}–{values[last]}")
        index = last + 1
    return ", ".join(parts)


def install_plan(room: Room | None, models: Iterable[dict[str, Any]], units: dict[str, str] | None = None
                 ) -> InstallPlan:
    """Everything the installation drawing shows; refuses a project without a room in one sentence."""
    if room is None:
        raise FurnitureError(needs_room())
    models = list(models)
    fitted = installation_order(room, models, units)
    if not any(f.wall is not None or f.number for f in fitted):
        raise FurnitureError(tr("There is no unit in the room to install yet."))
    _, origins, _ = arms(room, [attachment(room, f.model, f.spec) for f in fitted if f.wall is not None])
    walls: dict[int, WallPlan] = {}
    warnings: list[str] = []
    all_rails: list[Rail] = []
    for frame in room.frames():
        own = [f for f in fitted if f.wall == frame.number]
        if not own:
            continue
        origin = origins.get(frame.number, "start")
        floor = wall_chain(fitted, frame.number, "floor", frame.length, origin)
        upper = wall_chain(fitted, frame.number, "wall", frame.length, origin)
        rails = wall_rails(fitted, frame.number)
        all_rails += rails
        services = service_points(room, fitted, frame.number, floor, rails)
        walls[frame.number] = WallPlan(frame.number, frame.length, origin, floor, upper, rails, services,
                                       wall_levels(own, rails))
        for chain in (floor, upper):
            if chain.has_units and not chain.closes:
                warnings.append(tr("Wall {wall}: the units overlap or run past the wall by {overlap} mm; check the "
                                   "plan before fitting.", wall=frame.number, overlap=measure.size(chain.overlap)))
        warnings += [problem for point in services for problem in point.problems]
    found, joints, pieces = supplies(fitted, all_rails, models)
    try:
        from mobilya.domain.layout import worktop_issues
        warnings += [message for _, _, message in worktop_issues(pieces)]
    except (ValueError, KeyError):
        pass
    footing = list(dict.fromkeys(footing_text(f.spec) for f in fitted
                                 if f.group != "wall" and not f.slot and f.spec.plinth_height))
    plan = InstallPlan(fitted, walls, found, list(dict.fromkeys(warnings)), footing)
    plan.steps = work_steps(plan, room, joints, all_rails)
    plan.checks = site_checks(plan, room)
    return plan


def work_steps(plan: InstallPlan, room: Room, joints: int, rails: list[Rail]) -> list[str]:
    numbered = plan.numbered
    steps = [tr("Mark a level line {line} mm above the highest point of the finished floor on every wall (laser or "
                "water level); measure every height of this drawing from the floor at that point.",
                line=measure.size(REFERENCE_LINE)),
             tr("Check every wall against its running dimensions (they close to the wall length) and mark the unit "
                "edges on the wall.")]
    if any(w.services for w in plan.walls.values()):
        steps.append(tr("Check the service points (sockets, water, waste, gas) against the drawing; cut the back "
                        "panel open where a point falls behind a unit before that unit goes in."))
    if rails:
        tops = ", ".join(measure.size(t) for t in sorted({r.top for r in rails}))
        steps.append(tr("Fix the hanging rails level, top edge at {height} mm; plugs at the marked points, at most "
                        "{spacing} mm apart.", height=tops, spacing=measure.size(RAIL_PLUG_SPACING)))
    tall = [f.number for f in numbered if f.group == "tall"]
    if tall:
        steps.append(tr("Set the tall units first ({numbers}): plumb both ways, then fix them to the wall at the top "
                        "so they cannot tip.", numbers=numbers_text(tall)))
    base = [f for f in numbered if f.group == "base"]
    if base:
        worktops = sorted({round(f.z + f.height + f.spec.worktop_thickness, 1) for f in base
                           if f.spec.worktop_thickness})
        steps.append(tr("Set the base units from the corner outward ({numbers}), level on their feet to the worktop "
                        "height {height} mm; screw neighbours together through the sides.",
                        numbers=numbers_text(f.number for f in base),
                        height=", ".join(measure.size(v) for v in worktops) or "–"))
    if joints:
        steps.append(tr("Lay the worktops: {joints} joints with the joint bolts; seal every cut edge and cut-out; "
                        "silicone against the walls and the tall units.", joints=joints))
    elif any(f.spec.worktop_thickness for f in base):
        steps.append(tr("Lay the worktops; seal every cut edge and cut-out; silicone against the walls and the tall "
                        "units."))
    hanging = [f.number for f in numbered if f.group == "wall"]
    if hanging:
        steps.append(tr("Hang the wall units on the rail ({numbers}); line up their tops and fronts with the hangers "
                        "(±{adjust} mm), then screw neighbours together.", numbers=numbers_text(hanging),
                        adjust=measure.size(HANGER_ADJUST)))
    gaps = sorted({float(f.spec.front_gap) for f in numbered})
    steps.append(tr("Fit the plinths, appliances and accessories; adjust the doors and drawer fronts to an even front "
                    "gap of {gap} mm.", gap=", ".join(measure.size(g) for g in gaps) or "–"))
    return steps


def site_checks(plan: InstallPlan, room: Room) -> list[str]:
    checks = [tr("Floor: find its highest point along every run; the feet or packers make up the rest."),
              tr("Walls: plumb and straight under a 2 m straightedge; more than {gap} mm of light needs packing behind "
                 "the rail and the units.", gap=measure.size(WALL_STRAIGHTNESS))]
    if room.layout == "chain" and len(room.walls) > 1:
        angles = ", ".join(f"{w.angle:g}°" for w in room.walls[1:])
        checks.append(tr("Corners: measure the angles; the drawing has {angles}.", angles=angles))
    checks.append(tr("Every unit level front to back and side to side; the fronts in one line across the corners."))
    return checks + plan.footing


__all__ = ["Chain", "Fitted", "InstallPlan", "Level", "Rail", "Segment", "ServicePoint", "Supply", "WallPlan",
           "HANGER_RAIL_DROP", "RAIL_PLUG_SPACING", "arms", "corner", "install_plan", "installation_order",
           "needs_room", "numbers_text", "plug_points", "service_points", "wall_chain", "wall_levels", "wall_rails"]
