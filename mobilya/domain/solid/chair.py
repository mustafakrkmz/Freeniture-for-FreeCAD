"""Chairs: front legs, raked back legs (sırt dikmeleri), seat rails, back rails or slats, a seat.

Frame: X across the chair (``length`` = overall width with the seat), Y from the front edge of the
seat (Y=0) to the back face of the back legs at seat level (``width``), Z up. The back legs stand
upright up to the top of the seat rails and lean back by ``back_angle`` above it (their upper part
is a box tilted about X, so they are sawn from a wider board). The back rails and slats share that
tilt; their mortises are cut square to the rake. The seat is glued up from planks across the
chair (grain side to side), sits on the rails and the front legs and runs back between the back legs to the back
face of the back seat rail, notched round them. Its grain runs across the chair, so it moves front to back with the
seasons: a chair without arms is screwed in round holes at the back and in slots at the front (its front edge is free);
an arm chair is held at the front by the legs rising through it, so it is screwed in round holes at the front, in
slots at the back, and stops short of the back legs by half its movement (see ``seat_fixing``).
"""
from dataclasses import dataclass
from functools import lru_cache
import math

from mobilya.domain.checks import DesignWarning
from mobilya import i18n
from mobilya.i18n import tr
from . import exceptions as solid_exceptions
from .geometry import Box, Prism, clip, polygon_area
from .joints import MIN_WALL, Joint, RailEnd, make_joint
from .model import (
    Assembly, ExtraStock, SolidFurniture, SolidPart, _with_walls, cut_joints, exact, joint_extras, joint_lengths,
    joints_problem, leg_body, rail_part,
)

BACK_LOW = 160.0           # lowest back rail starts this far above the seat (along the rake)
BACK_TOP_MARGIN = 15.0     # the top back rail stops this far below the top of the back legs
MIN_SLAT_GAP = 10.0
MAX_RAILS = 4
CORNER_BLOCK = (90.0, 45.0, 25.0)
SEAT_SCREWS = 8
# Stage D+: arm chairs. The front legs rise through the seat into arm supports and are tenoned up into the arms; each
# arm is tenoned at its back end into the raked back leg, its end cut to the rake. The seat is notched round the front
# legs. The lowest back rail moves up to clear the arm joints in the back legs.
ARM_CLEARANCE = 15.0       # the lowest back rail stays this far above the arm where both meet a back leg
SEAT_NOTCH_PLAY = 1.0      # the seat's notches round the legs are at least this much larger on each side (fitting)
SEAT_SCREW_HOLE = 5.0      # clearance for the 4.5 mm screws through the corner blocks into the seat
SEAT_SLOT_MARGIN = 2.0     # a seat screw's slot is this much longer than the movement it takes
CHAIR_PART_NAMES = {
    "leg_fl": "Front left leg", "leg_fr": "Front right leg", "back_leg_l": "Left back leg",
    "back_leg_r": "Right back leg", "seat_rail_front": "Front seat rail", "seat_rail_back": "Back seat rail",
    "seat_rail_left": "Left seat rail", "seat_rail_right": "Right seat rail", "back_rail_top": "Top back rail",
    "back_rail_bottom": "Bottom back rail", "back_rail": "chair|Back rail {number}", "back_slat": "Back slat {number}",
    "seat": "Seat plank {number}", "stretcher_left": "Left stretcher", "stretcher_right": "Right stretcher",
    "stretcher_front": "Front stretcher", "stretcher_back": "Back stretcher", "stretcher_middle": "Middle stretcher",
    "arm_l": "Left arm", "arm_r": "Right arm",
}


def chair_keys() -> set[str]:
    return set(CHAIR_PART_NAMES.values())


@dataclass(frozen=True)
class _ChairRail:
    role: str
    name: str
    group: str
    axis: int
    lo: float
    hi: float
    across: int
    across_range: tuple[float, float]
    height: int
    height_range: tuple[float, float]
    hosts: tuple[str, str]
    far: tuple[float, float]
    flush: tuple[bool, bool]
    kind: str
    tilt: float = 0.0
    pivot: tuple[float, float] = (0.0, 0.0)

    def body(self) -> Box:
        ranges = {self.axis: (self.lo, self.hi), self.across: self.across_range, self.height: self.height_range}
        low = tuple(ranges[i][0] for i in range(3))
        return Box(low, tuple(ranges[i][1] - ranges[i][0] for i in range(3)), self.tilt, self.pivot)

    def ends(self) -> tuple[RailEnd, RailEnd]:
        common = dict(rail=self.role, axis=self.axis, across=self.across, across_range=self.across_range,
                      height=self.height, height_range=self.height_range, kind=self.kind, tilt=self.tilt,
                      pivot=self.pivot)
        return (RailEnd(host=self.hosts[0], sign=-1, shoulder=self.lo, flush_top=self.flush[0], **common),
                RailEnd(host=self.hosts[1], sign=1, shoulder=self.hi, flush_top=self.flush[1], **common))


# ---------------------------------------------------------------------- geometry
def frame(s: SolidFurniture) -> dict[str, float]:
    a, bd = s.leg_size, s.back_leg_depth
    rail_top = s.seat_height - s.top_thickness
    y_back = s.width - bd
    tilt = math.radians(s.back_angle)
    upper = (s.height - rail_top) / math.cos(tilt)
    return {"x0": s.end_overhang, "x1": s.length - s.end_overhang, "a": a, "bd": bd, "y_front": s.overhang,
            "y_back": y_back, "rail_top": rail_top, "rail_bottom": rail_top - s.apron_height, "upper": upper}


def back_zone(s: SolidFurniture) -> tuple[float, float]:
    """Along the rake, measured from the bend: where the lowest back rail starts and the top one ends."""
    f = frame(s)
    seat = s.top_thickness / math.cos(math.radians(s.back_angle))
    low = seat + BACK_LOW
    if s.arm_height:                 # D+: above the arms' joints in the back legs
        t = math.radians(s.back_angle)
        low = max(low, (s.arm_height + ARM_CLEARANCE - f["rail_top"] + f["bd"] * math.sin(t)) / math.cos(t))
    return low, f["upper"] - BACK_TOP_MARGIN


def _back_rails_z(s: SolidFurniture) -> list[tuple[str, float, float]]:
    """(role, low, high) of every back rail along the rake (local z above the bend), top rail first."""
    low, high = back_zone(s)
    f = frame(s)
    h = s.back_rail_height
    base = f["rail_top"]
    if s.back_style == "slats":
        return [("back_rail_top", base + high - h, base + high), ("back_rail_bottom", base + low, base + low + h)]
    count = s.back_count
    if count == 1:
        return [("back_rail_top", base + high - h, base + high)]
    pitch = (high - low - h) / (count - 1)
    rails = []
    for index in range(count):
        top = high - index * pitch
        # D+: the top and the lowest rail keep their roles whatever the count; the ones between are numbered from
        # the top (2, 3), so an exception on the bottom rail stays on it when a rail is added.
        if index == 0:
            role = "back_rail_top"
        elif index == count - 1:
            role = "back_rail_bottom"
        else:
            role = f"back_rail_{index + 1}"
        rails.append((role, base + top - h, base + top))
    return rails


def _rails(s: SolidFurniture) -> list[_ChairRail]:
    return list(_adjusted(s, i18n.language())[0])


def _chair_rules(s: SolidFurniture) -> dict:
    """The limits a rail exception keeps on a chair (the same as the rules)."""
    layout = s.stretchers
    rail_top = frame(s)["rail_top"]

    def thickest(rail) -> float:
        return (min(s.leg_size, s.back_leg_depth) if rail.group == "rail" else s.leg_size) - s.apron_setback
    return {"layout": layout, "shelf": False,
            "centred": lambda rail: rail.group == "stretcher" and layout in ("sides", "h"),
            "stretcher_height": (15.0, 100.0), "apron_height": (30.0, min(150.0, rail_top - 100)),
            "bridle_limit": None, "fixing_thickness": 10.0, "max_thickness": thickest,
            "wedged": s.stretcher_tenon == "wedged",
            "leg_name": lambda role: tr(CHAIR_PART_NAMES[role])}


@lru_cache(maxsize=256)
def _adjusted(s: SolidFurniture, language: str) -> tuple[tuple, tuple, tuple]:  # noqa: ARG001 - the names
    """(rails, back slats, exceptions not applied) with the exceptions of rails, stretchers and slats."""
    rails, slats = _rule_rails(s), _rule_slats(s)
    if not s.overrides:
        return tuple(rails), tuple(slats), ()
    log = solid_exceptions.Log()
    middle = [r.role for r in rails if r.group == "back" and r.role not in ("back_rail_top", "back_rail_bottom")]
    gone = solid_exceptions.deleted_slats(s, middle, log, keep=0)
    gone |= solid_exceptions.deleted_slats(s, [r.role for r in slats], log)
    rails = [r for r in rails if r.role not in gone]
    slats = [r for r in slats if r.role not in gone]
    check = joints_problem(s)
    rails = solid_exceptions.adjusted_rails(s, rails, _chair_rules(s), log, lambda trial: check(list(trial) + slats))
    return tuple(rails), tuple(slats), log.items()


def _rule_rails(s: SolidFurniture) -> list[_ChairRail]:
    f = frame(s)
    a, bd, t, back = f["a"], f["bd"], s.rail_thickness, s.apron_setback
    x0, x1, yf, yb = f["x0"], f["x1"], f["y_front"], f["y_back"]
    kind = "dowel" if s.joint == "dowel" else "mortise_tenon"
    z = (f["rail_bottom"], f["rail_top"])
    rails = [
        _ChairRail("seat_rail_front", tr(CHAIR_PART_NAMES["seat_rail_front"]), "rail", 0, x0 + a, x1 - a, 1,
                   (yf + back, yf + back + t), 2, z, ("leg_fl", "leg_fr"), (x0, x1), (True, True), kind),
        _ChairRail("seat_rail_back", tr(CHAIR_PART_NAMES["seat_rail_back"]), "rail", 0, x0 + a, x1 - a, 1,
                   (s.width - back - t, s.width - back), 2, z, ("back_leg_l", "back_leg_r"), (x0, x1),
                   (False, False), kind),
    ]
    for side, x in (("left", x0 + back), ("right", x1 - back - t)):
        hosts = ("leg_fl", "back_leg_l") if side == "left" else ("leg_fr", "back_leg_r")
        rails.append(_ChairRail(f"seat_rail_{side}", tr(CHAIR_PART_NAMES[f"seat_rail_{side}"]), "rail", 1, yf + a, yb,
                                0, (x, x + t), 2, z, hosts, (yf, s.width), (True, False), kind))
    pivot = (yb, f["rail_top"])
    centre = yb + bd / 2
    across = (centre - t / 2, centre + t / 2)
    for role, low, high in _back_rails_z(s):
        if role == "back_rail_top":
            name = tr(CHAIR_PART_NAMES["back_rail_top"])
        elif role == "back_rail_bottom":
            name = tr(CHAIR_PART_NAMES["back_rail_bottom"])
        else:
            name = tr(CHAIR_PART_NAMES["back_rail"], number=role.rsplit("_", 1)[1])
        rails.append(_ChairRail(role, name, "back", 0, x0 + a, x1 - a, 1, across, 2, (low, high),
                                ("back_leg_l", "back_leg_r"), (x0, x1), (False, False), kind, s.back_angle, pivot))
    layout = s.stretchers
    if layout != "none":
        st, sh = s.stretcher_thickness, s.stretcher_height
        zs = (s.stretcher_elevation, s.stretcher_elevation + sh)
        centred = layout in ("sides", "h")
        sides = []
        for side in ("left", "right"):
            if centred:
                x = (x0 + (a - st) / 2) if side == "left" else (x1 - a + (a - st) / 2)
            else:
                x = (x0 + back) if side == "left" else (x1 - back - st)
            hosts = ("leg_fl", "back_leg_l") if side == "left" else ("leg_fr", "back_leg_r")
            rail = _ChairRail(f"stretcher_{side}", tr(CHAIR_PART_NAMES[f"stretcher_{side}"]), "stretcher", 1, yf + a,
                              yb, 0, (x, x + st), 2, zs, hosts, (yf, s.width), (False, False), kind)
            rails.append(rail)
            sides.append(rail)
        if layout == "box":
            for side, y, hosts, far in (("front", yf + back, ("leg_fl", "leg_fr"), (x0, x1)),
                                        ("back", s.width - back - st, ("back_leg_l", "back_leg_r"), (x0, x1))):
                rails.append(_ChairRail(f"stretcher_{side}", tr(CHAIR_PART_NAMES[f"stretcher_{side}"]), "stretcher",
                                        0, x0 + a, x1 - a, 1, (y, y + st), 2, zs, hosts, far, (False, False), kind))
        if layout == "h":
            left, right = sides
            middle = (yf + a + yb) / 2
            rails.append(_ChairRail("stretcher_middle", tr(CHAIR_PART_NAMES["stretcher_middle"]), "stretcher", 0,
                                    left.across_range[1], right.across_range[0], 1, (middle - st / 2, middle + st / 2),
                                    2, zs, ("stretcher_left", "stretcher_right"),
                                    (left.across_range[0], right.across_range[1]), (False, False), kind))
    return rails


def _slats(s: SolidFurniture) -> list[_ChairRail]:
    return list(_adjusted(s, i18n.language())[1])


def _rule_slats(s: SolidFurniture) -> list[_ChairRail]:
    if s.back_style != "slats":
        return []
    f = frame(s)
    rails = {role: (low, high) for role, low, high in _back_rails_z(s)}
    top_low = rails["back_rail_top"][0]
    bottom_high = rails["back_rail_bottom"][1]
    a = f["a"]
    span = (f["x1"] - a) - (f["x0"] + a)
    count, width = s.back_count, s.back_slat_width
    gap = (span - count * width) / (count + 1)
    centre = f["y_back"] + f["bd"] / 2
    across = (centre - s.back_slat_thickness / 2, centre + s.back_slat_thickness / 2)
    pivot = (f["y_back"], f["rail_top"])
    slats = []
    for index in range(count):
        x = f["x0"] + a + gap + index * (width + gap)
        slats.append(_ChairRail(f"back_slat_{index + 1}", tr(CHAIR_PART_NAMES["back_slat"], number=index + 1), "back",
                                2, bottom_high, top_low, 1, across, 0, (x, x + width),
                                ("back_rail_bottom", "back_rail_top"),
                                (rails["back_rail_bottom"][0], rails["back_rail_top"][1]), (False, False), "stub",
                                s.back_angle, pivot))
    return slats


def chair_ends(s: SolidFurniture) -> list[tuple[RailEnd, float]]:
    result = []
    for rail in _rails(s) + _slats(s):
        low, high = rail.ends()
        result += [(low, rail.far[0]), (high, rail.far[1])]
    return result + arm_ends(s)


# ---------------------------------------------------------------------- arms (D+)
def _face_y(s: SolidFurniture, z: float) -> float:
    """The front face of a raked back leg at height z (its upper part leans back about the bend)."""
    f = frame(s)
    return f["y_back"] + (z - f["rail_top"]) * math.tan(math.radians(s.back_angle))


@dataclass(frozen=True)
class _Arm:
    """An arm along Y over a front leg; its back end is cut to the rake of the back leg and tenoned into it."""
    role: str
    name: str
    x: tuple[float, float]
    z: tuple[float, float]
    front: float
    leg: str
    leg_x: tuple[float, float]
    s: SolidFurniture
    group: str = "arm"
    axis: int = 1
    across: int = 0
    height: int = 2

    @property
    def lo(self) -> float:
        return self.front

    @property
    def hi(self) -> float:
        return _face_y(self.s, self.z[0])

    @property
    def across_range(self) -> tuple[float, float]:
        return self.x

    @property
    def height_range(self) -> tuple[float, float]:
        return self.z

    def body(self) -> Prism:
        z0, z1 = self.z
        outline = ((self.front, z0), (_face_y(self.s, z0), z0), (_face_y(self.s, z1), z1), (self.front, z1))
        return Prism(outline, self.x[0], self.x[1])

    def end(self) -> RailEnd:
        return RailEnd(self.role, self.leg, 1, 1, self.hi, 0, self.leg_x, 2, self.z)

    def far(self) -> float:
        t = math.radians(self.s.back_angle)
        return self.hi + self.s.back_leg_depth / math.cos(t)


def arms(s: SolidFurniture) -> list[_Arm]:
    if not s.arm_height:
        return []
    f = frame(s)
    a = f["a"]
    z = (s.arm_height - s.arm_thickness, s.arm_height)
    result = []
    for side, x in (("l", f["x0"]), ("r", f["x1"] - a)):
        centre = x + a / 2
        result.append(_Arm(f"arm_{side}", tr(CHAIR_PART_NAMES[f"arm_{side}"]),
                           (centre - s.arm_width / 2, centre + s.arm_width / 2), z, f["y_front"] - s.arm_overhang,
                           f"back_leg_{side}", (x, x + a), s))
    return result


def arm_ends(s: SolidFurniture) -> list[tuple[RailEnd, float]]:
    """The arms into the back legs and the front legs up into the arms."""
    f = frame(s)
    result = []
    for arm in arms(s):
        result.append((arm.end(), arm.far()))
        leg = "leg_fl" if arm.role == "arm_l" else "leg_fr"
        x = f["x0"] if leg == "leg_fl" else f["x1"] - f["a"]
        result.append((RailEnd(leg, arm.role, 2, 1, arm.z[0], 0, (x, x + f["a"]), 1,
                               (f["y_front"], f["y_front"] + f["a"])), arm.z[1]))
    return result


def _half_up(value: float) -> float:
    """Up to the next half millimetre."""
    return math.ceil(value * 2 - 1e-9) / 2


def seat_planks(s: SolidFurniture) -> list[tuple[float, float, str]]:
    """(y0, y1, wood) of the seat planks: equal planks from the front edge to the seat's back edge between the back
    legs, each of its own wood (a D+ exception) or the piece's."""
    from mobilya.domain.overrides import by_role
    table = by_role(s.overrides)
    count = s.plank_count
    plank = s.seat_extent / count
    return [(index * plank, (index + 1) * plank, table.get(f"seat_{index + 1}", {}).get("species") or s.species)
            for index in range(count)]


def seat_travel(planks, low: float, high: float) -> float:
    """Seasonal movement of the seat between ``low`` and ``high`` (Y), planks as (y0, y1, coefficient per 1 %)."""
    from .species import SEASONAL_MOISTURE_CHANGE
    return sum(max(0.0, min(y1, high) - max(y0, low)) * coefficient * SEASONAL_MOISTURE_CHANGE
               for y0, y1, coefficient in planks)


def seat_fixing(s: SolidFurniture) -> dict[str, float | str]:
    """How the seat is held and where it may move: ``fixed`` "back" (no arms: round holes at the back, its front edge
    free) or "front" (arms: the front legs rising through it hold it); ``fixed_y`` and ``slot_y`` the lines of the
    screws in round holes and in slots (just in front of the back legs, just behind the front legs); ``front_play``,
    ``back_play`` the room round the front legs and at the back legs' front faces: at least SEAT_NOTCH_PLAY, else half
    the movement between the fixed screws and that face (the seat is made at a middle moisture content). The model
    knows the woods by name only (``species.design_movement``); the checks compare with the catalogue's values."""
    from .species import design_movement
    f = frame(s)
    planks = [(y0, y1, design_movement(wood)) for y0, y1, wood in seat_planks(s)]
    behind_front, before_back = f["y_front"] + f["a"], f["y_back"]
    fixed = "front" if s.arm_height else "back"
    fixed_y, slot_y = (behind_front, before_back) if fixed == "front" else (before_back, behind_front)
    front_play = back_play = SEAT_NOTCH_PLAY
    if fixed == "front":
        front_play = max(SEAT_NOTCH_PLAY, _half_up(seat_travel(planks, f["y_front"], fixed_y) / 2))
        back_play = max(SEAT_NOTCH_PLAY, _half_up(seat_travel(planks, fixed_y, before_back) / 2))
    return {"fixed": fixed, "fixed_y": fixed_y, "slot_y": slot_y, "front_play": front_play, "back_play": back_play}


def _seat_notches(s: SolidFurniture) -> list[Box]:
    """Where the front legs rise through the seat of an arm chair (open at the seat's side edge), larger than the leg
    by the play (``seat_fixing``)."""
    if not s.arm_height:
        return []
    from .geometry import OVERSHOOT
    f = frame(s)
    a = f["a"]
    play = seat_fixing(s)["front_play"]
    z0 = f["rail_top"] - OVERSHOOT
    height = s.top_thickness + 2 * OVERSHOOT
    y0 = f["y_front"] - play
    notches = []
    for side, x in (("l", f["x0"]), ("r", f["x1"] - a)):
        low = -OVERSHOOT if side == "l" else x - SEAT_NOTCH_PLAY
        high = x + a + SEAT_NOTCH_PLAY if side == "l" else s.length + OVERSHOOT
        notches.append(Box((low, y0, z0), (high - low, a + 2 * play, height)))
    return notches


def seat_outline(s: SolidFurniture) -> tuple[float, tuple[float, float]]:
    """(where the seat stops in front of the back legs, the X range of its tongue between them): the seat runs to
    the back face of the back seat rail between the back legs and stops ``back_play`` short of their front faces
    beside them (the back corners are cut away round the legs)."""
    f = frame(s)
    return f["y_back"] - seat_fixing(s)["back_play"], (f["x0"] + f["a"] + SEAT_NOTCH_PLAY,
                                                       f["x1"] - f["a"] - SEAT_NOTCH_PLAY)


def seat_boards(s: SolidFurniture, y0: float, y1: float) -> tuple[Box, ...]:
    """The body of the seat plank between ``y0`` and ``y1``: the full width in front of the back legs, the tongue
    between them behind that (two boxes meeting on a face: one solid)."""
    f = frame(s)
    z, thickness = f["rail_top"], s.top_thickness
    stop, (t0, t1) = seat_outline(s)
    boards = []
    if y0 < stop - 1e-9:
        boards.append(Box((0.0, y0, z), (s.length, min(y1, stop) - y0, thickness)))
    if y1 > stop + 1e-9:
        start = max(y0, stop)
        boards.append(Box((t0, start, z), (t1 - t0, y1 - start, thickness)))
    return tuple(boards)


def chair_host_extent(s: SolidFurniture, end: RailEnd) -> tuple[float, float] | None:
    f = frame(s)
    if end.host in ("leg_fl", "leg_fr"):
        start = (f["x0"] if end.host == "leg_fl" else f["x1"] - f["a"], f["y_front"])[end.across]
        return start, start + f["a"]
    if end.host in ("back_leg_l", "back_leg_r"):
        if end.across == 0:
            start = f["x0"] if end.host == "back_leg_l" else f["x1"] - f["a"]
            return start, start + f["a"]
        return f["y_back"], f["y_back"] + f["bd"]
    for arm in arms(s):
        if arm.role == end.host:
            return arm.x
    for rail in _rails(s):
        if rail.role == end.host:
            if end.across == rail.across:
                return rail.across_range
            if end.across == rail.height:
                return rail.height_range
            return rail.lo, rail.hi
    return None


def _back_leg(s: SolidFurniture, role: str, offset: float = 0.0) -> SolidPart:
    f = frame(s)
    a, bd, yb, bend = f["a"], f["bd"], f["y_back"], f["rail_top"]
    x = f["x0"] if role == "back_leg_l" else f["x1"] - a
    lower = Box((x, yb, -offset if offset else 0.0), (a, bd, bend + offset))
    upper = Box((x, yb, bend), (a, bd, f["upper"]), s.back_angle, (yb, bend))
    shared = polygon_area(clip(upper.section(), lower.section())) * a
    (_, y0, _), (_, y1, z1) = upper.bounds()
    blank = (round(z1 + offset, 1), round(max(y1, yb + bd) - min(y0, yb), 1), a)
    return SolidPart(role, tr(CHAIR_PART_NAMES[role]), "leg", blank, (lower, upper), (), shared, "sawn")


def validate_chair(s: SolidFurniture) -> None:
    if not 300 <= s.seat_height <= 700:
        raise ValueError(tr("A chair seat must be 300–700 mm high."))
    if not s.seat_height + 250 <= s.height <= 1400:
        raise ValueError(tr("A chair must be at least 250 mm taller than its seat and at most 1400 mm high."))
    if not 0 <= s.back_angle <= 20:
        raise ValueError(tr("The back may lean 0–20°."))
    if not 20 <= s.leg_size <= 100 or not 25 <= s.back_leg_depth <= 150:
        raise ValueError(tr("The chair legs must be 20–100 mm thick and the back legs 25–150 mm deep."))
    if not 10 <= s.top_thickness <= 60:
        raise ValueError(tr("The seat must be 10–60 mm thick."))
    if s.arm_height:
        if not s.seat_height + 150 <= s.arm_height <= min(s.seat_height + 350, s.height - 100):
            raise ValueError(tr("The arms must be 150–350 mm above the seat and at least 100 mm below the top of the "
                                "back."))
        if not s.leg_size <= s.arm_width <= 150 or not 20 <= s.arm_thickness <= 50 or s.arm_overhang > 150:
            raise ValueError(tr("The arms must be as wide as the front legs or wider (up to 150 mm), 20–50 mm thick "
                                "and reach at most 150 mm past the front legs."))
    if not 40 <= s.plank_width <= 400:
        raise ValueError(tr("The planks of the top must be 40–400 mm wide."))
    if not 10 <= s.rail_thickness <= 60 or s.apron_setback + s.rail_thickness > min(s.leg_size, s.back_leg_depth):
        raise ValueError(tr("The seat rails must fit within the legs: setback + rail thickness at most the leg size."))
    if s.shelf_height:
        raise ValueError(tr("Only coffee tables and benches have a lower shelf."))
    if s.joint == "bridle":
        raise ValueError(tr("Chairs are joined with mortise and tenon or dowels; a bridle needs the rail at the top of "
                            "the leg."))
    f = frame(s)
    if f["x1"] - f["x0"] < 2 * s.leg_size + 150 or f["y_back"] - f["y_front"] - s.leg_size < 150:
        raise ValueError(tr("The seat is too small for its legs: at least 150 mm between the legs is needed."))
    if not 30 <= s.apron_height <= 150 or f["rail_bottom"] < 100:
        raise ValueError(tr("The seat rails must be 30–150 mm high."))
    low, high = back_zone(s)
    rails = 2 if s.back_style == "slats" else s.back_count
    if not 20 <= s.back_rail_height <= 200:
        raise ValueError(tr("The back rails must be 20–200 mm high."))
    if s.back_style == "rails" and not 1 <= s.back_count <= MAX_RAILS:
        raise ValueError(tr("A chair back has 1–{count} rails.", count=MAX_RAILS))
    if high - low < rails * s.back_rail_height + (60 if s.back_style == "slats" else 10 * (rails - 1)):
        raise ValueError(tr("The back is too low for its rails: make the chair taller or the rails narrower."))
    if s.back_style == "slats":
        if not 1 <= s.back_count <= 9:
            raise ValueError(tr("A chair back has 1–9 slats."))
        if s.back_slat_thickness > s.rail_thickness - 2 * MIN_WALL:
            raise ValueError(tr("The back slats must be at least {walls} mm thinner than the rails they sit in.",
                                walls=f"{2 * MIN_WALL:g}"))
        span = (f["x1"] - s.leg_size) - (f["x0"] + s.leg_size)
        if s.back_count * s.back_slat_width + (s.back_count + 1) * MIN_SLAT_GAP > span:
            raise ValueError(tr("The back slats do not fit between the back legs."))
    if s.leg_shape == "tapered":
        if not 15 <= s.foot_size <= s.leg_size:
            raise ValueError(tr("A tapered leg ends in a foot of 15 mm up to the leg size."))
        if s.stretchers != "none":
            raise ValueError(tr("Tapered legs have no stretchers or shelf: the rails would meet the slanted faces."))
    if s.leg_shape == "turned" and not 15 <= s.foot_size <= s.leg_size - 7:
        raise ValueError(tr("A turned leg ends in a foot of 15 mm up to the leg size minus 7 mm."))
    if s.stretchers != "none":
        if not 10 <= s.stretcher_thickness <= s.leg_size - s.apron_setback or not 15 <= s.stretcher_height <= 100:
            raise ValueError(tr("The stretchers must be 10 mm thick or more and fit within the leg."))
        if s.stretcher_elevation < 20 or s.stretcher_elevation + s.stretcher_height > f["rail_bottom"] - 40:
            raise ValueError(tr("The stretchers must be at least 20 mm above the floor and 40 mm below the "
                                "aprons."))


def build_chair(s: SolidFurniture) -> Assembly:
    rails = _rails(s)
    slats = _slats(s)
    ends = chair_ends(s)
    lengths = joint_lengths(s, ends)
    cutting = cut_joints(s, ends, lengths, {r.role: r.group for r in rails + slats})
    joints: list[Joint] = [_with_walls(s, joint) for joint in cutting.joints]
    host_cuts = cutting.host_cuts
    f = frame(s)
    parts: list[SolidPart] = []
    log = solid_exceptions.Log()

    def offset(role: str) -> float:
        if not s.overrides:
            return 0
        lowest = min(r.height_range[0] for r in rails if role in r.hosts)
        return solid_exceptions.leg_offset(s, role, lowest, log)
    top = s.arm_height - s.arm_thickness if s.arm_height else f["rail_top"]
    for role in ("leg_fl", "leg_fr"):
        x = f["x0"] if role == "leg_fl" else f["x1"] - f["a"]
        inner = (1 if role == "leg_fl" else -1, 1)
        rails_z = [r.height_range for r in rails if role in r.hosts]
        if s.arm_height:            # D+: square where the leg enters the arm and where the seat is notched round it
            rails_z += [(top - 1.0, top), (f["rail_top"], f["rail_top"] + s.top_thickness)]
        extra = offset(role)
        body, overlap, shape = leg_body(s, x, f["y_front"], inner, rails_z, top, -extra if extra else 0.0)
        up = cutting.tenons.get(role, [])           # D+: the tenon up into the arm
        part = SolidPart(role, tr(CHAIR_PART_NAMES[role]), "leg",
                         (top + extra + sum(j.length for j in joints if j.rail == role), f["a"], f["a"]),
                         (*body, *up), tuple(host_cuts.get(role, ())) + tuple(cutting.rail_cuts.get(role, ())),
                         overlap + sum(box.volume() / box.size[2] for box in up), shape, tenons=tuple(up))
        parts.append(exact(part, role in cutting.mitred))
    for role in ("back_leg_l", "back_leg_r"):
        leg = _back_leg(s, role, offset(role))
        parts.append(exact(SolidPart(leg.role, leg.name, leg.group, leg.blank, leg.body,
                                     tuple(host_cuts.get(role, ())), leg.overlap, leg.shape),
                           role in cutting.mitred or bool(s.arm_height)))
    for rail in rails + slats:
        parts.append(rail_part(rail, joints, cutting))
    for arm in arms(s):
        parts.append(exact(rail_part(arm, joints, cutting), True))
    notches = _seat_notches(s)
    for index, (y0, y1, _) in enumerate(seat_planks(s)):
        cuts = tuple(n for n in notches if n.low[1] < y1 and n.high[1] > y0)
        seat = SolidPart(f"seat_{index + 1}", tr(CHAIR_PART_NAMES["seat"], number=index + 1), "seat",
                         (s.length, y1 - y0, s.top_thickness), seat_boards(s, y0, y1), cuts)
        parts.append(exact(seat, True) if cuts else seat)
    parts += joint_extras(joints, {p.role: p.name for p in parts})
    extras = (ExtraStock("corner_block", tr("Corner block"), 4, CORNER_BLOCK),)
    if not s.overrides:
        return Assembly(tuple(parts), tuple(joints), extras)
    blocked = tuple(sorted(dict(_adjusted(s, i18n.language())[2] + log.items()).items()))
    return Assembly(tuple(solid_exceptions.with_species(s, parts)), tuple(joints), extras, blocked=blocked)


# ---------------------------------------------------------------------- checks
def _centre_of_mass(s: SolidFurniture) -> tuple[float, float, float]:
    total, moments = 0.0, [0.0, 0.0, 0.0]
    for part in s.parts():
        volume = part.volume()
        low, high = part.bounds()
        total += volume
        for i in range(3):
            moments[i] += volume * (low[i] + high[i]) / 2
    return tuple(m / total for m in moments)


def chair_stability(s: SolidFurniture, species, others=None) -> list[tuple[str, float]]:
    """(direction, safety factor) backwards (leaning back), forwards (sitting on the front edge), sideways."""
    from .checks import BACK_PUSH, GRAVITY, SEAT_FRONT_LOAD_DISTANCE, SEAT_LOAD, SEAT_LOAD_FROM_BACK, weight
    f = frame(s)
    g = weight(s, species, others) * GRAVITY
    _, cog_y, _ = _centre_of_mass(s)
    inset = (f["a"] - s.foot_size) / 2 if s.leg_shape == "turned" else 0.0
    rear, front = s.width, f["y_front"] + inset
    person = f["y_back"] - SEAT_LOAD_FROM_BACK
    backwards = (SEAT_LOAD * (rear - person) + g * (rear - cog_y)) / (BACK_PUSH * s.height)
    arm = front - SEAT_FRONT_LOAD_DISTANCE
    forwards = math.inf if arm <= 0 else g * (cog_y - front) / (SEAT_LOAD * arm)
    side_arm = f["x0"] + inset - SEAT_FRONT_LOAD_DISTANCE
    sideways = math.inf if side_arm <= 0 else g * ((f["x1"] - f["x0"]) / 2 - inset) / (SEAT_LOAD * side_arm)
    return [("back", backwards), ("front", forwards), ("side", sideways)]


def chair_slenderness(s: SolidFurniture) -> float:
    """The longest unbraced length of a leg below the seat rails (and of an arm support) over its radius of gyration,
    from the rails as built (a stretcher moved, made higher or left out, a leg made longer)."""
    from .checks import unbraced_length
    f = frame(s)
    below = [r for r in _rails(s) if r.group in ("rail", "stretcher")]
    free = unbraced_length(s, below, ("leg_fl", "leg_fr", "back_leg_l", "back_leg_r"))
    if s.arm_height:            # D+: the arm support between the seat rails and the arm
        free = max(free, s.arm_height - s.arm_thickness - f["rail_top"])
    a = s.leg_size
    if s.leg_shape == "tapered":
        radius = (a + s.foot_size) / 2 / math.sqrt(12)
    elif s.leg_shape == "turned":
        radius = ((a - 9 + s.foot_size + 4) / 2) / 4
    else:
        radius = a / math.sqrt(12)
    return free / radius


def _seat_woods(s: SolidFurniture, species, others=None) -> list[tuple[float, float, float]]:
    """(y0, y1, movement coefficient) of the seat planks as built, with the catalogue's values of their woods."""
    from .checks import wood_of
    planks = []
    for part in s.parts():
        if part.group == "seat":
            (_, y0, _), (_, y1, _) = part.bounds()
            planks.append((y0, y1, wood_of(s, species, others, part).movement))
    return planks


def seat_clearances(s: SolidFurniture, species, others=None) -> list[tuple[str, float, float]]:
    """(where, room the model leaves, room the seat's real woods need) round the legs that the seat moves against:
    half the movement between the fixed screws and that face (the catalogue's values of the seat planks' woods)."""
    if not s.arm_height:
        return []           # fixed at the back: the front edge is free, nothing moves against the back legs
    f = frame(s)
    fixing = seat_fixing(s)
    planks = _seat_woods(s, species, others)
    fixed_y = fixing["fixed_y"]
    return [("front", fixing["front_play"], round(seat_travel(planks, f["y_front"], fixed_y) / 2, 1)),
            ("back", fixing["back_play"], round(seat_travel(planks, fixed_y, f["y_back"]) / 2, 1))]


def seat_slot(s: SolidFurniture, species, others=None) -> float:
    """The length of the slots of the seat screws: the seat's movement between the two screw lines + the margin."""
    fixing = seat_fixing(s)
    low, high = sorted((fixing["fixed_y"], fixing["slot_y"]))
    planks = _seat_woods(s, species, others)
    return round(seat_travel(planks, low, high) + SEAT_SLOT_MARGIN + SEAT_SCREW_HOLE, 1)


def chair_checks(s: SolidFurniture, species, others=None) -> list[DesignWarning]:
    from .checks import SLENDER_LIMIT, top_species
    warnings = []
    for where, room, need in seat_clearances(s, species, others):
        if need > room + 1e-6:
            text = tr("round the front legs") if where == "front" else tr("at the back legs")
            warnings.append(DesignWarning("seat_movement", tr(
                "The seat ({species}) moves {move} mm {where} over a year; the model leaves {room} mm there. Leave "
                "{move} mm when you fit it.", species=top_species(s, species, "seat"), move=f"{need:g}", where=text,
                room=f"{room:g}")))
    names = {"back": tr("backwards when leaning back"), "front": tr("forwards when sitting on the front edge"),
             "side": tr("sideways when sitting on the side")}
    for direction, factor in chair_stability(s, species, others):
        if factor < 1:
            warnings.append(DesignWarning("tipping", tr("The chair tips over {how}; move the legs out or reduce the "
                                                        "overhang and the back angle.", how=names[direction])))
    slender = chair_slenderness(s)
    if slender > SLENDER_LIMIT:
        warnings.append(DesignWarning("leg_slender", tr(
            "The legs are slender (unbraced length {ratio} times their radius of gyration, at most {limit}); use "
            "thicker legs or stretchers.", ratio=f"{slender:.0f}", limit=f"{SLENDER_LIMIT}")))
    return warnings


def chair_figures(s: SolidFurniture, species, others=None) -> list:
    from .checks import SLENDER_LIMIT, Figure, top_movement
    movement, _ = top_movement(s, species, others)
    slot = seat_slot(s, species, others)
    fits = all(need <= room + 1e-6 for _, room, need in seat_clearances(s, species, others))
    if s.arm_height:
        text = tr("{whole} mm front to back; held by the front legs: screw it in round holes at the front and in "
                  "slots {slot} mm long at the back; {gap} mm left at the back legs", whole=f"{movement:.1f}",
                  slot=f"{slot:g}", gap=f"{seat_fixing(s)['back_play']:g}")
    else:
        text = tr("{whole} mm front to back; screw it in round holes at the back and in slots {slot} mm long at the "
                  "front (its front edge moves)", whole=f"{movement:.1f}", slot=f"{slot:g}")
    result = [Figure("movement", tr("Seasonal movement of the seat"), text, fits)]
    slender = chair_slenderness(s)
    result.append(Figure("slenderness", tr("Leg slenderness"), tr("{ratio} (at most {limit})",
                                                                  ratio=f"{slender:.0f}", limit=SLENDER_LIMIT),
                         slender <= SLENDER_LIMIT))
    for direction, factor in chair_stability(s, species, others):
        label = {"back": tr("Stability leaning back"), "front": tr("Stability on the front edge"),
                 "side": tr("Stability sideways")}[direction]
        result.append(Figure(f"tipping_{direction}", label,
                             tr("safety factor {factor}", factor="∞" if math.isinf(factor) else f"{factor:.1f}"),
                             factor >= 1))
    return result


__all__ = ["build_chair", "chair_ends", "chair_keys", "validate_chair"]
