"""Interior fittings (October 2026): what goes inside a cabinet besides shelves and drawers.

- In a gap between the shelves (the gap map, like a drawer there; ``Cabinet.gap_fittings``):
  - **rail**: an oval hanging rail 30×15 on two end supports screwed to the uprights, its top ``RAIL_DROP`` under the
    board above (a hanger's hook needs that much), centred in the depth that is left; longer than
    ``RAIL_MIDDLE_SPAN`` it gets a middle support from the board above, as a long rail sags.
  - **basket**: a pull-out wire basket on its own runners at the bottom of the gap. Baskets are sold by the
    cabinet width they fit (30, 40, 45, 50, 60, 80, 90 cm); the largest that fits the bay is chosen, and a bay that
    leaves it loose is a warning.
  - **trouser**: a pull-out trouser rack hung from the board above; trousers folded over its bars hang about 550 mm.
- On a wall unit with one door opening upwards (a lift-up flap, ``hinge_side = "top"``): a gas strut each side
  (two on a door wider than ``LIFT_TWO_STRUTS``) sized for the door: force = weight × g × half the door height /
  (the strut's lever arm × the number of struts), rounded up to the next strut sold.
- In a corner unit (``Cabinet.corner_fitting``): a 3/4 carousel (yonca) in an L corner, its diameter by the shorter
  arm; a pull-out corner system (magic corner) behind the door of a blind corner.

Everything here is a fitting (bought, never cut from a sheet): a 3D body, its screw pilots and its hardware line.
The sizes are the common catalogue ones; a maker's own datasheet wins where it differs (the notes say so).
"""
from dataclasses import dataclass
import math

from mobilya.i18n import tr

GAP_FITTINGS = ("rail", "basket", "trouser")
CORNER_FITTINGS = ("none", "carousel", "magic")
FITTING_NAMES = {"rail": "Hanging rail", "basket": "Pull-out basket", "trouser": "Trouser rack"}
RAIL = (30.0, 15.0)                 # oval tube: height, width
RAIL_DROP = 45.0                    # the tube's top under the board above
RAIL_MIDDLE_SPAN = 900.0            # longer: a middle support from the board above
RAIL_MIN_GAP = 450.0                # a gap lower than this hangs nothing
HANGER_DEPTH = 520.0                # a coat on a hanger is this deep: less and it rubs the door or the back
SHORT_HANG, LONG_HANG = 900.0, 1400.0   # under the rail: jackets and shirts; dresses and coats
SUPPORT = (20.0, 45.0, 50.0)        # end support block: x, y, z
BASKET_HEIGHT, BASKET_MIN_GAP = 140.0, 180.0
BASKET_WIDTHS = (300, 400, 450, 500, 600, 800, 900)   # cabinet widths baskets are sold for
RUNNER_PLAY = 13.0                  # each side of a pull-out on its runners
TROUSER_WIDTHS = (600, 800, 900, 1000)
TROUSER_MIN_GAP, TROUSER_HEIGHT, TROUSER_HANG = 650.0, 80.0, 550.0
PULLOUT_LENGTHS = (300, 350, 400, 450, 500)           # runner lengths of the pull-outs
MIN_PULLOUT_DEPTH = 350.0
CARCASS_SIDES = 36.0                # a standard cabinet's two 18 mm sides: catalogue width − this = inside width
LOOSE = 25.0                        # a pull-out narrower than its bay by more than this rattles
PILOT = (3.0, 10.0)                 # a fitting screw's pilot hole
STRUT_ARM = 80.0                    # mm: a gas strut's lever arm about the flap's hinge
STRUT_FORCES = (50, 60, 80, 100, 120, 150, 200)       # N, the struts sold
LIFT_MAX_HEIGHT = 700.0             # a one-piece lift-up flap taller than this needs a bi-fold lift
LIFT_TWO_STRUTS = 600.0             # wider than this: a strut each side
BOARD_DENSITY = 0.00000068          # kg/mm³ (chipboard)
CAROUSELS = ((900.0, 800.0), (850.0, 750.0), (800.0, 700.0))   # shorter L arm at least → carousel diameter
MAGIC_DOORS = (450.0, 600.0)        # a magic corner's door width range
MAGIC_MIN_WIDTH = 1000.0


@dataclass(frozen=True)
class GapFitting:
    bay: int
    gap: int
    kind: str
    box: tuple[tuple[float, float, float], tuple[float, float, float]]    # its body (low, high), cabinet mm
    size: float = 0.0               # the catalogue size: a basket's or a trouser rack's cabinet width; a rail's length
    runner: float = 0.0             # a pull-out's runner length


def parse(value: object) -> tuple[str, ...]:
    """``gap_fittings`` in one way: sorted ``"<bay·1000 + gap>:<kind>"`` texts, from a tuple or a ";" text."""
    items = value.split(";") if isinstance(value, str) else list(value or ())
    found = {}
    for item in items:
        text = str(item).strip()
        if not text:
            continue
        code, _, kind = text.partition(":")
        if not code.strip().isdigit() or kind.strip() not in GAP_FITTINGS:
            raise ValueError(tr("A fitting in a gap is written gap:kind, the kind one of {kinds}.",
                                kinds=", ".join(GAP_FITTINGS)))
        found[int(code)] = kind.strip()
    return tuple(f"{code}:{kind}" for code, kind in sorted(found.items()))


def slots(cabinet) -> dict[tuple[int, int], str]:
    """(bay, gap) -> kind of every fitting in a gap."""
    from .cabinet import GAP_CODE
    result = {}
    for text in cabinet.gap_fittings:
        code, _, kind = text.partition(":")
        result[(int(code) // GAP_CODE - 1, int(code) % GAP_CODE)] = kind
    return result


def _catalogue(widths: tuple, inside: float) -> int | None:
    """The largest catalogue cabinet width whose inside fits ``inside``."""
    fitting = [w for w in widths if w - CARCASS_SIDES <= inside + 1e-6]
    return fitting[-1] if fitting else None


def _runner(depth: float) -> float:
    fitting = [length for length in PULLOUT_LENGTHS if length + 10 <= depth]
    return float(fitting[-1]) if fitting else 0.0


def _front(cabinet, bay: int, gap: int) -> float:
    """Where the inside of a gap starts at the front: behind inset fronts, a sliding track, the arms of a door."""
    from .cabinet import INNER_DRAWER_SETBACK
    front = cabinet.front_recess
    if cabinet.door_over(bay, gap) and not cabinet.sliding:
        front += INNER_DRAWER_SETBACK
    return front + 5.0


def gap_fittings(cabinet) -> list[GapFitting]:
    """Every fitting in a gap, placed; a gap the cabinet no longer has is skipped (``check`` refuses it)."""
    gaps = {(bay, gap): (x0, x1, z0, z1) for bay, gap, x0, x1, z0, z1 in cabinet.gaps()}
    back = float(cabinet.interior_depth)
    result = []
    for (bay, gap), kind in slots(cabinet).items():
        if (bay, gap) not in gaps:
            continue
        x0, x1, z0, z1 = gaps[(bay, gap)]
        front = _front(cabinet, bay, gap)
        if kind == "rail":
            middle = (front + back) / 2
            top = z1 - RAIL_DROP
            box = ((x0, middle - RAIL[1] / 2, top - RAIL[0]), (x1, middle + RAIL[1] / 2, top))
            result.append(GapFitting(bay, gap, kind, box, round(x1 - x0 - 2.0, 1)))
            continue
        runner = _runner(back - front)
        if kind == "basket":
            size = _catalogue(BASKET_WIDTHS, x1 - x0) or 0
            width = size - CARCASS_SIDES - 2 * RUNNER_PLAY if size else x1 - x0 - 2 * RUNNER_PLAY
            left = (x0 + x1 - width) / 2
            box = ((left, front, z0 + 10.0), (left + width, front + runner, z0 + 10.0 + BASKET_HEIGHT))
        else:
            size = _catalogue(TROUSER_WIDTHS, x1 - x0) or 0
            width = size - CARCASS_SIDES - 2 * RUNNER_PLAY if size else x1 - x0 - 2 * RUNNER_PLAY
            left = (x0 + x1 - width) / 2
            box = ((left, front, z1 - 20.0 - TROUSER_HEIGHT), (left + width, front + runner, z1 - 20.0))
        result.append(GapFitting(bay, gap, kind, box, float(size), runner))
    return result


def check(cabinet) -> None:
    """What cannot be built is refused: a fitting in a gap that is not there or has a drawer, a gap too low or too
    shallow for it, a bay too narrow; a corner fitting on the wrong corner or too small a one."""
    gaps = {(bay, gap): (x0, x1, z0, z1) for bay, gap, x0, x1, z0, z1 in cabinet.gaps()}
    drawers = set(cabinet.gap_drawer_slots()) if cabinet.gap_drawers else set()
    back = float(cabinet.interior_depth)
    for (bay, gap), kind in slots(cabinet).items():
        name = tr(FITTING_NAMES[kind])
        if (bay, gap) not in gaps:
            raise ValueError(tr("Bay {bay} has no gap {gap} between its shelves for a {fitting}.", bay=bay + 1,
                                gap=gap, fitting=name.lower()))
        if (bay, gap) in drawers:
            raise ValueError(tr("Bay {bay}, gap {gap} has a drawer; a {fitting} goes into another gap.", bay=bay + 1,
                                gap=gap, fitting=name.lower()))
        x0, x1, z0, z1 = gaps[(bay, gap)]
        height, width, depth = z1 - z0, x1 - x0, back - _front(cabinet, bay, gap)
        low = {"rail": RAIL_MIN_GAP, "basket": BASKET_MIN_GAP, "trouser": TROUSER_MIN_GAP}[kind]
        if height < low - 1e-6:
            raise ValueError(tr("A {fitting} needs a gap at least {low} mm high; bay {bay}, gap {gap} is {height} mm.",
                                fitting=name.lower(), low=f"{low:g}", bay=bay + 1, gap=gap, height=f"{height:.0f}"))
        if kind != "rail" and depth < MIN_PULLOUT_DEPTH:
            raise ValueError(tr("A {fitting} runs on runners at least {low} mm long; the inside is {depth} mm deep.",
                                fitting=name.lower(), low=PULLOUT_LENGTHS[0], depth=f"{depth:.0f}"))
        widths = {"basket": BASKET_WIDTHS, "trouser": TROUSER_WIDTHS}.get(kind)
        if widths and _catalogue(widths, width) is None:
            raise ValueError(tr("The narrowest {fitting} is made for a {size} mm cabinet ({inside} mm inside); bay "
                                "{bay} is {width} mm.", fitting=name.lower(), size=widths[0],
                                inside=f"{widths[0] - CARCASS_SIDES:g}", bay=bay + 1, width=f"{width:.0f}"))
    fitting = cabinet.corner_fitting
    if fitting == "none":
        return
    if fitting == "carousel":
        if cabinet.corner_type != "l_shape":
            raise ValueError(tr("A corner carousel turns in an L-shaped corner unit."))
        if carousel_diameter(cabinet) is None:
            raise ValueError(tr("A corner carousel needs arms at least {low} mm long.", low=f"{CAROUSELS[-1][0]:g}"))
    else:
        if cabinet.corner_type != "blind":
            raise ValueError(tr("A pull-out corner system goes behind the door of a blind corner unit."))
        door = float(cabinet.width) - float(cabinet.blind_width)
        if float(cabinet.width) < MAGIC_MIN_WIDTH or not MAGIC_DOORS[0] <= door <= MAGIC_DOORS[1]:
            raise ValueError(tr("A pull-out corner system needs a blind corner unit at least {width} mm wide with a "
                                "door of {low}–{high} mm; this one has {door} mm.", width=f"{MAGIC_MIN_WIDTH:g}",
                                low=f"{MAGIC_DOORS[0]:g}", high=f"{MAGIC_DOORS[1]:g}", door=f"{door:g}"))
    if cabinet.has_shelves:
        raise ValueError(tr("The corner fitting brings its own trays: set the shelves to 0."))


def carousel_diameter(cabinet) -> float | None:
    arm = min(float(cabinet.width), float(cabinet.corner_width))
    return next((diameter for low, diameter in CAROUSELS if arm >= low - 1e-6), None)


def lift_strut(cabinet, leaf) -> tuple[int, int, float]:
    """(struts, force N each, the force the door asks) of a lift-up flap; force 0 when no strut sold is enough."""
    width, thickness, height = leaf.size
    weight = width * height * thickness * BOARD_DENSITY
    struts = 2 if width > LIFT_TWO_STRUTS else 1
    need = weight * 9.81 * (height / 2) / (STRUT_ARM * struts)
    force = next((f for f in STRUT_FORCES if f >= need), 0)
    return struts, force, need


def lifts(cabinet) -> list:
    """The doors opening upwards (lift-up flaps) on their own top board."""
    return [leaf for leaf in cabinet.door_leaves() if leaf.hinge_side == "top" and not leaf.track]


# ------------------------------------------------------------------------------------------------ holes and warnings
def _board_above(parts: dict, z: float, x: float):
    """The board whose underside closes a gap at the top (a shelf, the top, a fixed board), above ``x``."""
    return next((p for p in parts.values() if abs(p.position[2] - z) < 0.5 and p.thickness_axis == "Z"
                 and p.position[0] - 1e-6 <= x <= p.position[0] + p.size[0] + 1e-6 and p.group != "drawer"), None)


def plan(cabinet, parts: dict) -> tuple[list[tuple], list[tuple[str, str, str]]]:
    """(holes, issues) of the interior fittings: holes as (role, face, point, purpose, Ø, depth, joint), issues as
    (code, message, role). The screw pilots of the rails' supports, the pull-outs' runners and the lift struts."""
    from .sliding import DRAWER_PLAY, opening
    holes, issues = [], []
    gaps = {(bay, gap): (x0, x1, z0, z1) for bay, gap, x0, x1, z0, z1 in cabinet.gaps()}
    for fitting in gap_fittings(cabinet):
        bay, gap = fitting.bay, fitting.gap
        x0, x1, z0, z1 = gaps[(bay, gap)]
        left, right = cabinet.bay_uprights(bay)
        (lx, ly, lz), (hx, hy, hz) = fitting.box
        name = tr(FITTING_NAMES[fitting.kind])
        where = tr("{fitting} in bay {bay}, gap {gap}", fitting=name, bay=bay + 1, gap=gap)
        joint = f"{fitting.kind}-{bay + 1}-{gap}"
        if fitting.kind == "rail":
            middle, z = (ly + hy) / 2, hz - RAIL[0] / 2
            for role, face in ((left, "X+"), (right, "X-")):
                for k, dy in enumerate((-12.0, 12.0)):
                    holes.append((role, face, [0.0, middle + dy, z], "rail_support", PILOT[0], PILOT[1],
                                  f"{joint}-{role}-{k}"))
            if hx - lx > RAIL_MIDDLE_SPAN:
                board = _board_above(parts, z1, (lx + hx) / 2)
                if board is not None:
                    for k, dy in enumerate((-12.0, 12.0)):
                        holes.append((board.role, "Z-", [(lx + hx) / 2, middle + dy, 0.0], "rail_support",
                                      PILOT[0], PILOT[1], f"{joint}-middle-{k}"))
            depth = float(cabinet.interior_depth) - _front(cabinet, bay, gap)
            if depth < HANGER_DEPTH:
                issues.append(("rail_depth", tr("{where}: {depth} mm of depth; a coat on a hanger needs {need} mm and "
                                                "will rub the door or the back. Make the cabinet deeper or use a "
                                                "pull-out rail (front to back).", where=where, depth=f"{depth:.0f}",
                                                need=f"{HANGER_DEPTH:g}"), left))
            hang = lz - z0
            if hang < SHORT_HANG:
                issues.append(("rail_low", tr("{where}: only {hang} mm under the rail; shirts and jackets need {short} "
                                              "mm, dresses and coats {long} mm.", where=where, hang=f"{hang:.0f}",
                                              short=f"{SHORT_HANG:g}", long=f"{LONG_HANG:g}"), left))
            continue
        for role, face in ((left, "X+"), (right, "X-")):
            z = lz + 30.0 if fitting.kind == "basket" else hz - 40.0
            for k, y in enumerate((ly + 37.0, hy - 37.0)):
                holes.append((role, face, [0.0, y, z], "pullout_runner", PILOT[0], PILOT[1], f"{joint}-{role}-{k}"))
        inside = x1 - x0
        if fitting.size and inside - (fitting.size - CARCASS_SIDES) > LOOSE:
            issues.append(("fitting_loose", tr("{where}: the {size} mm one is made for {fits} mm inside; the bay is "
                                               "{inside} mm, so it is loose by {gap} mm. Make the bay {fits} mm wide "
                                               "or pack the runners out.", where=where, size=f"{fitting.size:g}",
                                               fits=f"{fitting.size - CARCASS_SIDES:g}", inside=f"{inside:.0f}",
                                               gap=f"{inside - fitting.size + CARCASS_SIDES:.0f}"), left))
        if fitting.kind == "trouser" and lz - z0 < TROUSER_HANG:
            issues.append(("trouser_low", tr("{where}: trousers hang about {need} mm under it, but the gap leaves "
                                             "{hang} mm.", where=where, need=f"{TROUSER_HANG:g}",
                                             hang=f"{lz - z0:.0f}"), left))
        door = cabinet.door_over(bay, gap)
        if door and not cabinet.sliding and cabinet.hinge_angle < 110:
            issues.append(("pullout_hinge", tr("{where}: behind a door on {angle}° hinges a pull-out hits the open "
                                               "door; choose 110° hinges and runner spacers.", where=where,
                                               angle=cabinet.hinge_angle), left))
        if cabinet.sliding:
            leaves = cabinet.door_leaves()
            clear = opening(min(leaf.size[0] for leaf in leaves), cabinet.sliding_overlap_mm)
            if hx - lx > clear - DRAWER_PLAY:
                issues.append(("sliding_drawer", tr("{where} is {width} mm wide, but an open sliding door leaves "
                                                    "{opening} mm: it cannot come out.", where=where,
                                                    width=f"{hx - lx:.0f}", opening=f"{clear:.0f}"), left))
    for leaf in lifts(cabinet):
        struts, force, need = lift_strut(cabinet, leaf)
        x0, _, z0 = leaf.position
        width, thickness, height = leaf.size
        z_side, z_door = z0 + height * 0.55, z0 + height * 0.70
        sides = (("left", "X+", x0 + 40.0), ("right", "X-", x0 + width - 40.0))[:struts]
        for role, face, door_x in sides:
            for k, dy in enumerate((-16.0, 16.0)):
                holes.append((role, face, [0.0, 80.0 + dy, z_side], "lift_strut", PILOT[0], PILOT[1],
                              f"{leaf.role}-lift-{role}-{k}"))
                holes.append((leaf.role, "Y+", [door_x, 0.0, z_door + dy], "lift_strut", PILOT[0],
                              min(PILOT[1], thickness - 6.0), f"{leaf.role}-lift-door-{role}-{k}"))
        if not force or height > LIFT_MAX_HEIGHT:
            issues.append(("lift_heavy", tr("{part} ({height} mm, about {weight} kg) asks {need} N a strut; a one-piece "
                                            "lift-up flap this tall or heavy needs a bi-fold lift system.",
                                            part=leaf.title, height=f"{height:.0f}",
                                            weight=f"{width * height * thickness * BOARD_DENSITY:.1f}",
                                            need=f"{need:.0f}"), leaf.role))
    return holes, issues


# ------------------------------------------------------------------------------------------------ 3D and the list
def bodies(cabinet) -> list[tuple[str, str, str, str, list]]:
    """(key, kind, host role, label, solids) of every interior fitting; solids as ("box", low, size) or
    ("cylinder", origin, (Ø, length), direction)."""
    result = []
    for fitting in gap_fittings(cabinet):
        (lx, ly, lz), (hx, hy, hz) = fitting.box
        left, _ = cabinet.bay_uprights(fitting.bay)
        key = f"gap_{fitting.bay + 1}_{fitting.gap}::{fitting.kind}"
        label = tr("{fitting} · bay {bay}, gap {gap}", fitting=tr(FITTING_NAMES[fitting.kind]), bay=fitting.bay + 1,
                   gap=fitting.gap)
        if fitting.kind == "rail":
            middle = (ly + hy) / 2
            solids = [("box", (lx + SUPPORT[0], ly, lz), (hx - lx - 2 * SUPPORT[0], hy - ly, hz - lz))]
            solids += [("box", (x, middle - SUPPORT[1] / 2, hz - SUPPORT[2] + 10.0), SUPPORT)
                       for x in (lx, hx - SUPPORT[0])]
            if hx - lx > RAIL_MIDDLE_SPAN:
                solids.append(("box", ((lx + hx) / 2 - 10.0, middle - 10.0, hz), (20.0, 20.0, RAIL_DROP)))
        elif fitting.kind == "basket":          # a wire basket: its bottom and its walls
            wall = 4.0
            solids = [("box", (lx, ly, lz), (hx - lx, hy - ly, wall)),
                      ("box", (lx, ly, lz), (wall, hy - ly, hz - lz)),
                      ("box", (hx - wall, ly, lz), (wall, hy - ly, hz - lz)),
                      ("box", (lx, ly, lz), (hx - lx, wall, hz - lz)),
                      ("box", (lx, hy - wall, lz), (hx - lx, wall, hz - lz))]
        else:                                   # a trouser rack: its frame and its bars
            solids = [("box", (lx, ly, hz - 20.0), (hx - lx, hy - ly, 20.0))]
            solids += [("box", (lx + 30.0, ly + 30.0 + k * 45.0, lz), (hx - lx - 60.0, 10.0, 10.0))
                       for k in range(int((hy - ly - 60.0) // 45.0) + 1)]
        result.append((key, fitting.kind, left, label, solids))
    for leaf in lifts(cabinet):
        struts, _, _ = lift_strut(cabinet, leaf)
        x0, y0, z0 = leaf.position
        width, thickness, height = leaf.size
        for side, x_side, x_door in (("left", x0 + 25.0, x0 + 40.0),
                                     ("right", x0 + width - 25.0, x0 + width - 40.0))[:struts]:
            start = (x_side, 80.0, z0 + height * 0.55)
            end = (x_door, y0 + thickness + 15.0, z0 + height * 0.70)
            vector = tuple(e - s for s, e in zip(start, end))
            length = math.sqrt(sum(v * v for v in vector))
            direction = tuple(v / length for v in vector)
            result.append((f"{leaf.role}::lift_{side}", "lift", leaf.role, tr("Lift-up strut · {front}", front=leaf.title),
                           [("cylinder", start, (16.0, length), direction)]))
    t = float(cabinet.panel_thickness)
    low, high = float(cabinet.plinth_height) + t, float(cabinet.height) - t
    if cabinet.corner_fitting == "carousel":
        diameter = carousel_diameter(cabinet)
        depth = float(cabinet.interior_depth)
        centre = (float(cabinet.width) - depth / 2 if cabinet.corner_side == "right" else depth / 2,
                  depth / 2)                    # on the corner's diagonal, where the arms meet
        solids = [("cylinder", (centre[0], centre[1], low), (25.0, high - low), (0.0, 0.0, 1.0))]
        solids += [("cylinder", (centre[0], centre[1], z), (diameter * 0.75, 30.0), (0.0, 0.0, 1.0))
                   for z in (low + 60.0, low + (high - low) / 2 + 20.0)]
        result.append(("corner::carousel", "carousel", "bottom", tr("Corner carousel"), solids))
    elif cabinet.corner_fitting == "magic":
        blind = float(cabinet.blind_width)
        door_x0 = t if cabinet.corner_side == "right" else blind
        door_width = float(cabinet.width) - blind - t
        rear_x = door_x0 + door_width if cabinet.corner_side == "right" else t + 20.0
        solids = []
        for z in (low + 80.0, low + (high - low) / 2):
            solids.append(("box", (door_x0 + 20.0, 40.0, z), (door_width - 40.0, 400.0, 120.0)))
            solids.append(("box", (rear_x, 140.0, z), (blind - 60.0, float(cabinet.interior_depth) - 180.0, 120.0)))
        result.append(("corner::magic", "magic", "bottom", tr("Pull-out corner system"), solids))
    return result


def hardware_lines(cabinet, counts) -> list[tuple[str, str, int, str, str]]:
    """(key, name, quantity, unit, note) of the interior fittings for the hardware list."""
    lines = []
    for fitting in gap_fittings(cabinet):
        if fitting.kind == "rail":
            length = fitting.size
            lines.append((f"rail_oval_{length:g}", tr("Hanging rail, oval 30×15, {length} mm", length=f"{length:g}"),
                          1, "", tr("cut to the bay")))
            lines.append(("rail_support", tr("Hanging rail end support"), 2, "", ""))
            if length > RAIL_MIDDLE_SPAN:
                lines.append(("rail_middle", tr("Hanging rail middle support"), 1, "",
                              tr("a rail over {span} mm sags without it", span=f"{RAIL_MIDDLE_SPAN:g}")))
        else:
            name = tr("Pull-out wire basket for a {size} mm cabinet", size=f"{fitting.size:g}") \
                if fitting.kind == "basket" else tr("Pull-out trouser rack for a {size} mm cabinet",
                                                    size=f"{fitting.size:g}")
            lines.append((f"{fitting.kind}_{fitting.size:g}", name, 1, "",
                          tr("on {runner} mm runners", runner=f"{fitting.runner:g}")))
            if cabinet.door_over(fitting.bay, fitting.gap) and not cabinet.sliding:
                lines.append(("runner_spacer", tr("Runner spacer (beside the hinged door)"), 2, "",
                              tr("so the pull-out clears the open door")))
    for leaf in lifts(cabinet):
        struts, force, _ = lift_strut(cabinet, leaf)
        if force:
            lines.append((f"lift_strut_{force}", tr("Lift-up gas strut {force} N", force=force), struts, "",
                          tr("{part}: check the force against the maker's table", part=leaf.title)))
    if cabinet.corner_fitting == "carousel":
        diameter = carousel_diameter(cabinet)
        lines.append((f"carousel_{diameter:g}", tr("Corner carousel 3/4, Ø{diameter} mm, 2 trays",
                                                   diameter=f"{diameter:g}"), 1, "", ""))
    elif cabinet.corner_fitting == "magic":
        door = float(cabinet.width) - float(cabinet.blind_width)
        side = tr("left") if cabinet.corner_side == "left" else tr("right")
        lines.append((f"magic_corner_{door:g}", tr("Pull-out corner system for a {door} mm door, {side} hand",
                                                   door=f"{door:g}", side=side), 1, "",
                      tr("fitted by the maker's template")))
    if counts.get("fitting_screw"):
        lines.append(("fitting_screw_3.5x16", tr("Fitting screw 3.5×16"), counts["fitting_screw"], "", ""))
    return lines


__all__ = ["CORNER_FITTINGS", "FITTING_NAMES", "GAP_FITTINGS", "GapFitting", "bodies", "carousel_diameter", "check",
           "gap_fittings", "hardware_lines", "lift_strut", "lifts", "parse", "plan", "slots"]
