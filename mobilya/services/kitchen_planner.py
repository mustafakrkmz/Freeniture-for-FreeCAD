"""The smart kitchen planner (November 2026): a wall filled by the rules of a kitchen, or module by module.

Pure Python. ``plan_wall`` fills the free run of a wall: the fridge (a tall unit) at an end, the sink under the window
with the dishwasher beside it, the hob with the oven below away from the sink with worktop between them and at
least 300 mm from a tall unit or a wall, drawers beside the hob, the rest in standard widths (300–900 mm, any
remainder to the widest), wall cabinets above the base units where there is no window and a hood over the hob.
Another ``seed`` gives another sensible arrangement (the fridge at the other end, the sink and the hob swapped,
other widths and fronts). ``module_units`` adds one module (drawers, doors, sink, dishwasher, oven and hob, fridge,
pantry, wall cabinet, hood) at the next free place of a wall, with a wall cabinet above it if asked. ``triangle``
measures the work triangle fridge – sink – hob of the kitchen.

What is already in the kitchen is not added again (a second fridge), and nothing goes over a door, a column or a
unit already standing there. The units come out as ``kitchen_create`` takes them: spec, label and placement.
"""
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
import math
import random
from typing import Any, Iterable

from mobilya.domain.appliances import ApplianceType, find_type, unit_appliances, DEFAULT_APPLIANCES
from mobilya.domain.cabinet import FILLER_RANGE
from mobilya.domain.kitchen import footprint, free_offset, occupied, place_on_wall, spec_of
from mobilya.domain.room import Room
from mobilya.i18n import tr
from .kitchen import NewUnit, RunStyle, unit_for, with_cutout

WIDTHS = (300.0, 350.0, 400.0, 450.0, 500.0, 600.0, 800.0, 900.0)      # standard base and wall cabinet widths
STEP = 50.0
MIN_UNIT = 300.0
HOB_CLEARANCE = 300.0      # the hob's cabinet from a tall unit or a wall
PREP = 600.0               # worktop wanted between the sink and the hob
WANTS = ("fridge", "cooking", "sink", "wall_units")
# The work triangle (fridge, sink, hob centres): each side 1.2–2.7 m, together 4.0–7.9 m.
TRIANGLE_SIDE = (1200.0, 2700.0)
TRIANGLE_TOTAL = (4000.0, 7900.0)
APPLIANCES = {"fridge": "fridge_builtin_178", "oven": "oven_60", "hob": "hob_60", "sink": "sink_drainer",
              "dishwasher": "dishwasher_60_integrated", "hood": "hood_chimney_60"}
# What the module-by-module buttons add: module key -> its name; the wall row's modules (the others stand on the floor).
MODULES = {"drawers": "Drawer cabinet", "doors": "Door cabinet", "sink": "Sink cabinet", "dishwasher": "Dishwasher",
           "cooking": "Oven and hob", "fridge": "Fridge cabinet", "pantry": "Pantry cabinet", "wall": "Wall cabinet",
           "hood": "Hood"}
WALL_MODULES = ("wall", "hood")
MODULE_WIDTHS = {"drawers": 600.0, "doors": 600.0, "sink": 800.0, "cooking": 600.0, "pantry": 600.0, "wall": 600.0}


@dataclass(frozen=True)
class Planned:
    module: str
    offset: float              # from the start of the wall to the unit's left edge
    width: float
    row: str                   # floor | wall
    unit: NewUnit


@dataclass
class WallPlan:
    wall: int
    units: list[Planned] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def items(self, room: Room, taken: Iterable[str] = ()) -> list[dict[str, Any]]:
        """The units as kitchen_create takes them, numbered by their kind after the labels already `taken`."""
        taken = set(taken)
        counts: Counter = Counter()
        result = []
        for planned in self.units:
            label = planned.unit.label
            counts[label] += 1
            while f"{label} {counts[label]}" in taken:
                counts[label] += 1
            result.append({"spec": asdict(planned.unit.spec), "label": f"{label} {counts[label]}",
                           "placement": place_on_wall(room, planned.unit.spec, self.wall, planned.offset,
                                                      planned.unit.elevation)})
        return result

    def summary(self) -> str:
        floor = [p for p in self.units if p.row == "floor"]
        return " · ".join(f"{module_name(p.module)} {p.width:g}" for p in floor)


def module_name(key: str) -> str:
    return tr(MODULES[key])


def _type(types: Iterable[ApplianceType], kind: str) -> ApplianceType:
    key = APPLIANCES[kind]
    return find_type(list(types), key) or find_type(DEFAULT_APPLIANCES, key)


# ---------------------------------------------------------------------------------------------- one module
def module_unit(key: str, style: RunStyle, types: Iterable[ApplianceType], width: float = 0.0,
                fronts: str = "") -> NewUnit:
    """The unit of a module in the run's style: `width` 0 is the module's usual; `fronts` drawers or doors for a
    plain base cabinet."""
    types = list(types)
    width = float(width or MODULE_WIDTHS.get(key, 600.0))
    if key in ("drawers", "doors"):
        drawers = (fronts or key) == "drawers" and width >= 400
        content = dict(drawer_count=3 if width >= 450 else 2, shelf_count=0) if drawers else \
            dict(door_count=1 if width <= 500 else 2, shelf_count=1)
        return NewUnit(style.base(width=width, **content), 0.0, tr("Base cabinet"))
    if key == "sink":
        sink = _type(types, "sink")
        if width - 2 * style.fields().get("panel_thickness", 18) < sink.cutout[0]:
            sink = find_type(types, "sink_single") or find_type(DEFAULT_APPLIANCES, "sink_single")
        spec = style.base(width=width, door_count=2 if width > 500 else 1, shelf_count=0)
        return NewUnit(with_cutout(spec, sink), 0.0, tr("Sink cabinet"))
    if key == "dishwasher":
        return unit_for(_type(types, "dishwasher"), style)
    if key == "cooking":
        new = unit_for(_type(types, "oven"), style, "base")
        return NewUnit(with_cutout(new.spec, _type(types, "hob")), new.elevation, new.label)
    if key == "fridge":
        return unit_for(_type(types, "fridge"), style, "tall")
    if key == "pantry":
        return NewUnit(style.tall(width=width, door_count=1 if width <= 500 else 2, shelf_count=5), 0.0,
                       tr("Tall cabinet"))
    if key == "wall":
        return NewUnit(style.wall_unit(width=width, door_count=1 if width <= 500 else 2, shelf_count=2),
                       style.wall_elevation, tr("Wall cabinet"))
    if key == "hood":
        return unit_for(_type(types, "hood"), style)
    raise ValueError(tr("Unknown kitchen module: {key}", key=key))


def module_units(room: Room, models: list[dict[str, Any]], wall: int, key: str, style: RunStyle,
                 types: Iterable[ApplianceType], width: float = 0.0, with_wall: bool = False) -> list[dict[str, Any]]:
    """One module at the next free place of the wall (after the run there), and a wall cabinet of its width above it
    when asked and free (no window, no unit)."""
    if key not in MODULES:
        raise ValueError(tr("Unknown kitchen module: {key}", key=key))
    types = list(types)
    new = module_unit(key, style, types, width)
    offset = free_offset(room, models, new.spec, new.elevation, wall)
    span = new.spec.width + new.spec.outer_left + new.spec.outer_right
    if offset + span > room.frame(wall).length + 1.0:
        raise ValueError(tr("No room for it on wall {wall}: {width} mm are needed.", wall=wall, width=f"{span:g}"))
    plan = WallPlan(wall, [Planned(key, offset, span, "wall" if key in WALL_MODULES else "floor", new)])
    if with_wall and key not in WALL_MODULES + ("fridge", "pantry"):
        above = module_unit("hood" if key == "cooking" else "wall", style, types, span)
        if _free(room, models, wall, (above.elevation, above.elevation + above.spec.height), style.wall_depth,
                 offset, offset + span):
            plan.units.append(Planned("hood" if key == "cooking" else "wall", offset, span, "wall", above))
    return plan.items(room, (m.get("label", "") for m in models))


# ---------------------------------------------------------------------------------------------- free spans
def _free(room: Room, models: list[dict[str, Any]], wall: int, z: tuple[float, float], depth: float, start: float,
          end: float) -> bool:
    return not any(o.start < end - 1.0 and o.end > start + 1.0 for o in occupied(room, models, wall, z, depth))


def free_spans(room: Room, models: list[dict[str, Any]], wall: int, z: tuple[float, float], depth: float,
               least: float = MIN_UNIT) -> list[tuple[float, float]]:
    """The stretches of the wall nothing takes up in that height and depth, at least `least` long."""
    length = room.frame(wall).length
    spans, position = [], 0.0
    for item in occupied(room, models, wall, z, depth):
        if item.start > position:
            spans.append((position, min(item.start, length)))
        position = max(position, item.end)
    if position < length:
        spans.append((position, length))
    return [(round(a, 1), round(b, 1)) for a, b in spans if b - a >= least - 1e-6]


def present_kinds(models: Iterable[dict[str, Any]]) -> set[str]:
    """The appliance kinds the kitchen already has (a fridge, a sink, a hob…)."""
    kinds = set()
    for model in models:
        spec = spec_of(model)
        kinds |= {a.kind for a in unit_appliances(spec)}
        if spec.cutout != "none":
            kinds.add(spec.cutout)
    return kinds


# ---------------------------------------------------------------------------------------------- widths
def split(length: float, rng: random.Random | None = None) -> list[float]:
    """Standard widths filling `length` (whole 50 mm; the remainder below 50 goes to the widest): mostly 600 mm
    cabinets; another seed tries other mixes."""
    if length < MIN_UNIT - 1e-6:
        return []
    whole = math.floor(length / STEP + 1e-9) * STEP
    options = []
    count = max(1, round(whole / 600))
    for pieces in sorted({count, max(1, count - 1), count + 1}):
        widths = _even(whole, pieces)
        if widths:
            options.append(widths)
    if not options:
        options = [[whole]] if whole <= WIDTHS[-1] else [_greedy(whole)]
    widths = list((rng.choice(options) if rng else options[0]))
    if rng:
        rng.shuffle(widths)
    widths[widths.index(max(widths))] += round(length - whole, 1)
    return widths


def _even(length: float, pieces: int) -> list[float] | None:
    """`pieces` standard widths, as even as can be, adding up to `length`."""
    base = math.floor(length / pieces / STEP) * STEP
    widths = [base] * pieces
    rest = length - base * pieces
    index = 0
    while rest > 1e-6 and index < pieces:
        widths[index] += STEP
        rest -= STEP
        index += 1
    if rest > 1e-6 or not all(w in WIDTHS for w in widths):
        return None
    return widths


def _greedy(length: float) -> list[float]:
    widths = []
    while length >= MIN_UNIT - 1e-6:
        width = 600.0 if length - 600.0 >= MIN_UNIT or abs(length - 600.0) < 1e-6 else min(length, WIDTHS[-1])
        width = max(w for w in WIDTHS if w <= width + 1e-6)
        widths.append(width)
        length -= width
    return widths


# ---------------------------------------------------------------------------------------------- a whole wall
def plan_wall(room: Room, models: list[dict[str, Any]], wall: int, style: RunStyle,
              types: Iterable[ApplianceType] = DEFAULT_APPLIANCES, wants: Iterable[str] = WANTS,
              seed: int = 0) -> WallPlan:
    """The free run of a wall filled by the kitchen's rules (see the module); `seed` 0 is the plain arrangement."""
    types, wants, models = list(types), set(wants), list(models)
    if not 1 <= wall <= len(room.walls):
        raise ValueError(tr("The room has no wall {wall}.", wall=wall))
    rng = random.Random(seed) if seed else None
    plan = WallPlan(wall)
    have = present_kinds(models)
    spans = free_spans(room, models, wall, (0.0, style.worktop_top), style.depth + 20.0)
    if not spans:
        plan.notes.append(tr("Wall {wall} has no free stretch for base cabinets.", wall=wall))
        return plan
    main = max(spans, key=lambda s: s[1] - s[0])
    blocks = []
    if "fridge" in wants and "fridge" not in have:
        blocks.append("fridge")
    if "cooking" in wants and "hob" not in have and "oven" not in have:
        blocks.append("cooking")
    if "sink" in wants and "sink" not in have:
        blocks.append("sink")
    blocks = _fitting(blocks, main[1] - main[0], plan)
    for span in spans:
        if span == main:
            _fill_main(room, wall, span, blocks, style, types, rng, plan)
        else:
            _fill_storage(span, style, types, rng, plan)
    _wall_row(room, models, wall, style, types, plan, "wall_units" in wants)
    plan.units.sort(key=lambda p: (p.row != "floor", p.offset))
    return plan


BLOCK_WIDTHS = {"fridge": 600.0, "cooking": 600.0 + HOB_CLEARANCE, "sink": 800.0 + 600.0}


def _fitting(blocks: list[str], length: float, plan: WallPlan) -> list[str]:
    """The appliances that fit the run (the sink first, then the cooking, then the fridge)."""
    kept = [b for b in ("sink", "cooking", "fridge") if b in blocks]
    while kept and sum(BLOCK_WIDTHS[b] for b in kept) + (PREP if {"sink", "cooking"} <= set(kept) else 0) > length:
        dropped = kept.pop()
        plan.notes.append(tr("{module}: no room on this wall.", module=module_name(dropped)))
    return [b for b in blocks if b in kept]


def _sequence(blocks: list[str], mirrored: bool, swap: bool, dishwasher_first: bool) -> list[tuple[str, float]]:
    """The run left to right as (module, width); "gap:<least>" is worktop filled with cabinets, at least that long:
    [fridge][300+][hob][600+][sink][dishwasher][0+], the sink and the hob swapped, the dishwasher on the other side
    of the sink, or all of it mirrored."""
    cooking, sink = "cooking" in blocks, "sink" in blocks
    cook = [("gap:300", HOB_CLEARANCE), ("cooking", 600.0)] if cooking else []
    wash = ([("dishwasher", 600.0), ("sink", 800.0)] if dishwasher_first else [("sink", 800.0), ("dishwasher", 600.0)]
            ) if sink else []
    first, second = (wash, cook[::-1]) if swap and cooking else (cook, wash)
    sequence = ([("fridge", 600.0)] if "fridge" in blocks else []) + first
    if cooking and sink:
        sequence.append(("gap:600", PREP))
    sequence += second + [("gap:0", 0.0)]
    if mirrored:
        sequence = [("gap:0", 0.0)] + sequence[::-1][1:]
    if cooking:                         # the hob 300 mm or more from a wall or a tall unit on both sides
        index = next(i for i, (m, _) in enumerate(sequence) if m == "cooking")
        for side in (index - 1, index + 1):
            module, _ = sequence[side]
            if module.startswith("gap") and float(module.split(":")[1]) < HOB_CLEARANCE:
                sequence[side] = ("gap:300", HOB_CLEARANCE)
    return sequence


def _sizes(sequence: list[tuple[str, float]], length: float, window: float | None,
           rng: random.Random | None) -> tuple[dict[int, float] | None, bool]:
    """(the length of every gap, whether the sink stands centred under the window); None when it does not fit."""
    gaps = [i for i, (m, _) in enumerate(sequence) if m.startswith("gap")]
    sizes = {i: float(sequence[i][0].split(":")[1]) for i in gaps}
    spare = length - sum(w for m, w in sequence if not m.startswith("gap")) - sum(sizes.values())
    if spare < -1e-6:
        return None, False
    if window is not None and any(m == "sink" for m, _ in sequence):
        sink = next(i for i, (m, _) in enumerate(sequence) if m == "sink")
        before = [i for i in gaps if i < sink]
        position = sum(w for m, w in sequence[:sink] if not m.startswith("gap")) + sum(sizes[i] for i in before)
        shift = window - (position + 400.0)
        target = next((i for i in reversed(before) if sizes[i] + shift >= MIN_UNIT), None)
        if target is not None and -1e-6 <= shift <= spare + 1e-6:
            sizes[target] += shift
            after = [i for i in gaps if i > sink]
            rest = spare - shift
            if rest > 1e-6 and after:
                _spread(sizes, rest, after, rng)
            return sizes, True
    _spread(sizes, spare, gaps, rng)
    return sizes, False


def _fill_main(room: Room, wall: int, span: tuple[float, float], blocks: list[str], style: RunStyle,
               types: list[ApplianceType], rng: random.Random | None, plan: WallPlan) -> None:
    """The run with the appliances. Every arrangement is tried (see ``_sequence``); one with the sink centred under
    the window wins, the sink between the fridge and the hob next; another seed picks another good one."""
    start, end = span
    window = _window_centre(room, wall, span)
    window = None if window is None else window - start
    found = []
    for mirrored in (False, True):
        for swap in (False, True):
            for dishwasher_first in (False, True):
                sequence = _sequence(blocks, mirrored, swap, dishwasher_first)
                sizes, centred = _sizes(sequence, end - start, window, random.Random(rng.random()) if rng else None)
                if sizes is None:
                    continue
                modules = [m for m, _ in sequence if not m.startswith("gap")]
                between = not {"sink", "fridge", "cooking"} <= set(modules) or \
                    min(modules.index("fridge"), modules.index("cooking")) < modules.index("sink") < \
                    max(modules.index("fridge"), modules.index("cooking"))
                found.append((not centred, not between, sequence, sizes))
    if not found:
        plan.notes.append(tr("The appliances do not fit on wall {wall}.", wall=wall))
        _fill_storage(span, style, types, rng, plan)
        return
    found.sort(key=lambda f: f[:2])
    best = [f for f in found if f[0] == found[0][0]]       # the window first: every arrangement as good there
    _, _, sequence, sizes = rng.choice(best) if rng else best[0]
    _build(sequence, sizes, start, style, types, rng, plan)


def _build(sequence: list[tuple[str, float]], sizes: dict[int, float], start: float, style: RunStyle,
           types: list[ApplianceType], rng: random.Random | None, plan: WallPlan) -> None:
    """The units of the run; a gap too short for a cabinet at an end of the run becomes a filler on its neighbour."""
    position = start
    pending = 0.0                       # a short gap at the start: the next unit's filler on its left
    for index, (module, width) in enumerate(sequence):
        if module.startswith("gap"):
            gap = sizes[index]
            if gap >= MIN_UNIT - 1e-6:
                beside_hob = any(sequence[j][0] == "cooking" for j in (index - 1, index + 1) if 0 <= j < len(sequence))
                for piece in split(gap, rng):
                    fronts = "drawers" if piece >= 400 and (beside_hob or (rng and rng.random() < 0.5)) else "doors"
                    plan.units.append(Planned(fronts, round(position, 1), piece, "floor",
                                              module_unit(fronts, style, types, piece, fronts)))
                    position += piece
                continue
            if gap >= FILLER_RANGE[0]:
                if index == 0:
                    pending = gap
                elif plan.units and plan.units[-1].module in FILLED:
                    last = plan.units[-1]
                    spec = replace(last.unit.spec, filler_right=round(gap, 1))
                    plan.units[-1] = replace(last, width=last.width + gap, unit=replace(last.unit, spec=spec))
            position += gap
            continue
        unit, offset, span = module_unit(module, style, types, width), position, width
        if pending and module in FILLED:
            unit = replace(unit, spec=replace(unit.spec, filler_left=round(pending, 1)))
            offset, span = position - pending, width + pending
        pending = 0.0
        plan.units.append(Planned(module, round(offset, 1), span, "floor", unit))
        position += width


FILLED = ("drawers", "doors", "sink", "cooking", "fridge")      # units that take a filler strip at a run's end


def _spread(sizes: dict[int, float], spare: float, gaps: list[int], rng: random.Random | None) -> None:
    """The spare length to the gaps: the worktop between the sink and the hob first (up to 1200), the rest to the
    free end; a gap stays 0 or becomes a cabinet (at least 300)."""
    order = sorted(gaps, key=lambda i: -sizes[i])
    if rng:
        rng.shuffle(order)
    for index in order:
        if spare <= 1e-6:
            break
        room_for = 1200.0 - sizes[index] if sizes[index] >= PREP else spare
        add = math.floor(min(spare, max(room_for, 0.0)) / STEP) * STEP
        if sizes[index] == 0 and add < MIN_UNIT:
            continue
        sizes[index] += add
        spare -= add
    if spare > 1e-6:                    # what is left (and the remainder below 50 mm) goes to a gap that has one
        target = next((i for i in reversed(gaps) if sizes[i] >= MIN_UNIT), gaps[-1])
        sizes[target] += spare


def _window_centre(room: Room, wall: int, span: tuple[float, float]) -> float | None:
    for opening in room.openings:
        if opening.kind == "window" and opening.wall == wall:
            a, b = opening.span()
            if span[0] <= (a + b) / 2 <= span[1]:
                return (a + b) / 2
    return None


def _fill_storage(span: tuple[float, float], style: RunStyle, types: list[ApplianceType],
                  rng: random.Random | None, plan: WallPlan) -> None:
    position = span[0]
    for index, piece in enumerate(split(span[1] - span[0], rng)):
        fronts = "drawers" if piece >= 400 and (index % 2 == 0 if not rng else rng.random() < 0.5) else "doors"
        plan.units.append(Planned(fronts, round(position, 1), piece, "floor", module_unit(fronts, style, types, piece,
                                                                                         fronts)))
        position += piece


def _wall_row(room: Room, models: list[dict[str, Any]], wall: int, style: RunStyle, types: list[ApplianceType],
              plan: WallPlan, cabinets: bool = True) -> None:
    """Wall cabinets over the base cabinets (when asked), as wide as they are, where the wall is free (no window, no
    tall unit); a hood over the hob in any case."""
    z = (style.wall_elevation, style.tall_height)
    for planned in [p for p in plan.units if p.row == "floor"]:
        if planned.module in ("fridge", "pantry") or (not cabinets and planned.module != "cooking"):
            continue
        a, b = planned.offset, planned.offset + planned.width
        key = "hood" if planned.module == "cooking" else "wall"
        unit = module_unit(key, style, types, planned.width)
        top = (unit.elevation, unit.elevation + unit.spec.height) if key == "hood" else z
        if _free(room, models, wall, top, style.wall_depth, a, b) and not any(
                p.row == "wall" and p.offset < b - 1 and p.offset + p.width > a + 1 for p in plan.units) and \
                not _under_window(room, wall, a, b):
            plan.units.append(Planned(key, a, planned.width, "wall", unit))


def _under_window(room: Room, wall: int, start: float, end: float) -> bool:
    return any(o.kind == "window" and o.wall == wall and o.span()[0] < end and o.span()[1] > start
               for o in room.openings)


# ---------------------------------------------------------------------------------------------- the triangle
@dataclass(frozen=True)
class Triangle:
    sides: tuple[float, float, float]        # fridge–sink, sink–hob, hob–fridge (mm)
    good: bool
    in_line: bool = False                    # all three in one run (a one-wall kitchen)

    @property
    def total(self) -> float:
        return sum(self.sides)

    def text(self) -> str:
        sides = " + ".join(f"{s / 1000:.1f}" for s in self.sides)
        if self.in_line:
            verdict = tr("good") if self.good else tr("better with the sink between the fridge and the hob, 600 mm or "
                                                       "more from each")
            return tr("One run: fridge – sink {a} m, sink – hob {b} m ({verdict}).",
                      a=f"{self.sides[0] / 1000:.1f}", b=f"{self.sides[1] / 1000:.1f}", verdict=verdict)
        verdict = tr("good") if self.good else tr("check it: each side 1.2–2.7 m, together 4.0–7.9 m")
        return tr("Work triangle fridge – sink – hob: {sides} = {total} m ({verdict}).", sides=sides,
                  total=f"{self.total / 1000:.1f}", verdict=verdict)


def _centre(model: dict[str, Any]) -> tuple[float, float]:
    points = [p for polygon in footprint(model)[:1] for p in polygon]
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


def triangle(models: Iterable[dict[str, Any]]) -> Triangle | None:
    """The work triangle of the kitchen (None until it has a fridge, a sink and a hob)."""
    found: dict[str, tuple[float, float]] = {}
    for model in models:
        spec = spec_of(model)
        kinds = {a.kind for a in unit_appliances(spec)} | ({spec.cutout} if spec.cutout != "none" else set())
        for kind in ("fridge", "sink", "hob"):
            if kind in kinds and kind not in found:
                found[kind] = _centre(model)
    if len(found) < 3:
        return None
    f, s, h = found["fridge"], found["sink"], found["hob"]
    sides = (math.dist(f, s), math.dist(s, h), math.dist(h, f))
    area = abs((s[0] - f[0]) * (h[1] - f[1]) - (s[1] - f[1]) * (h[0] - f[0])) / 2
    if area < 0.025 * max(sides) ** 2:              # all three in one run: no triangle, the sink between the two
        between = abs(sides[0] + sides[1] - sides[2]) < 1.0
        return Triangle(tuple(round(side) for side in sides), between and min(sides[:2]) >= PREP, True)
    good = all(TRIANGLE_SIDE[0] <= side <= TRIANGLE_SIDE[1] for side in sides) and \
        TRIANGLE_TOTAL[0] <= sum(sides) <= TRIANGLE_TOTAL[1]
    return Triangle(tuple(round(side) for side in sides), good)


def planned_models(room: Room, plan: WallPlan, models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The kitchen with the plan's units added (for the triangle and the checks before building)."""
    added = [{"name": f"__plan{i}", "label": u["label"], "parameters": u["spec"], "placement": u["placement"]}
             for i, u in enumerate(plan.items(room))]
    return list(models) + added
