"""Trestle tables (stage D+): two trestles joined by a middle stretcher through their posts.

Frame as the other tables: X along the length, Y from the front to the back, Z up. Each trestle is a foot on the floor
(along Y, its ends chamfered, relieved underneath so it stands on two pads), an upright post (``leg_size`` thick in X,
``post_width`` wide in Y) tenoned into the foot and into a bearer under the top (along Y, chamfered underneath). The
middle stretcher runs along X through both posts: a through tenon, a wedged through tenon or a keyed (tusk) tenon that
stands out past the post with a tapered key (knock-down: no glue, the key comes out and the table comes apart; see
``joints.py``). The top is glued up from planks along X and screwed to the bearers from below: the bearers run across
the top's grain, so only one screw near the middle of each bearer is in a round hole, the others in slots long
enough for the top's seasonal movement.

Roles: ``foot_l/r``, ``post_l/r``, ``bearer_l/r``, ``stretcher_middle``, ``top_N``, the wedges or keys of the
stretcher. Pure Python.
"""
from functools import lru_cache
import math

from mobilya import i18n
from mobilya.domain.checks import DesignWarning
from mobilya.i18n import tr
from .geometry import Box, Cylinder, OVERSHOOT, Prism
from .joints import MIN_WALL, RailEnd
from .model import (
    Assembly, SolidFurniture, SolidPart, _with_walls, cut_joints, exact, joint_extras, joint_lengths, rail_part,
)

TRESTLE_NAMES = {"foot_l": "Left foot", "foot_r": "Right foot", "post_l": "Left post", "post_r": "Right post",
                 "bearer_l": "Left bearer", "bearer_r": "Right bearer", "stretcher_middle": "Middle stretcher",
                 "top": "Top plank {number}"}
CHAMFER = 0.6              # the chamfer on the ends of a foot or bearer runs this share of its height along it
CHAMFER_DROP = 0.45        # and takes this share of its height off its end
FOOT_PAD = 100.0           # the foot stands on a pad this long at each end
FOOT_RELIEF = 3.0          # relieved this much between the pads (it rocks less on an uneven floor)
SCREW_HOLE = 6.0           # clearance for a 5 mm screw through the bearer
SCREW_INSET = 30.0         # the outer screws stay this far in from the chamfers
SLOT_MARGIN = 2.0          # a slot is this much longer than the movement it takes
MIN_POST_HEIGHT = 200.0


def trestle_keys() -> set[str]:
    return set(TRESTLE_NAMES.values())


def frame(s: SolidFurniture) -> dict[str, float]:
    a, pw = s.leg_size, s.post_width
    top = s.height - s.top_thickness
    bearer_bottom = top - s.apron_height
    middle = s.width / 2
    return {"a": a, "x0": s.end_overhang, "x1": s.length - s.end_overhang, "y0": s.overhang,
            "y1": s.width - s.overhang, "foot_top": s.foot_height, "top": top, "bearer_bottom": bearer_bottom,
            "py0": middle - pw / 2, "py1": middle + pw / 2, "middle": middle}


def validate_trestle(s: SolidFurniture) -> None:
    f = frame(s)
    if not 10 <= s.top_thickness <= 80:
        raise ValueError(tr("The top must be 10–80 mm thick."))
    if not 40 <= s.plank_width <= 400:
        raise ValueError(tr("The planks of the top must be 40–400 mm wide."))
    if s.joint != "mortise_tenon":
        raise ValueError(tr("A trestle table is joined with mortise and tenon."))
    if s.leg_shape != "square" or s.shelf_height:
        raise ValueError(tr("A trestle table has square posts and no lower shelf."))
    if not 30 <= s.leg_size <= 120:
        raise ValueError(tr("The posts must be 30–120 mm thick."))
    if not 60 <= s.post_width <= 400:
        raise ValueError(tr("The posts must be 60–400 mm wide."))
    if not 40 <= s.foot_height <= 200 or not 40 <= s.apron_height <= 200:
        raise ValueError(tr("The feet and the bearers must be 40–200 mm high."))
    if f["y1"] - f["y0"] < s.post_width + 200:
        raise ValueError(tr("The feet are too short for the posts: make the table wider or the overhang smaller."))
    if f["bearer_bottom"] - f["foot_top"] < MIN_POST_HEIGHT:
        raise ValueError(tr("The table is too low for its feet and bearers."))
    if f["x1"] - f["x0"] - 2 * s.leg_size < 300:
        raise ValueError(tr("The trestles stand too close together: at least 300 mm between the posts is needed."))
    if not 40 <= s.stretcher_height <= 200:
        raise ValueError(tr("The stretcher must be 40–200 mm high."))
    if not 20 <= s.stretcher_thickness <= s.post_width - 2 * MIN_WALL - 20:
        raise ValueError(tr("The stretcher must be 20 mm thick or more and thinner than the post."))
    low = s.stretcher_elevation
    if low < f["foot_top"] + 40 or low + s.stretcher_height > f["bearer_bottom"] - 60:
        raise ValueError(tr("The stretcher must be at least 40 mm above the feet and 60 mm below the bearers."))


def _members(s: SolidFurniture) -> list:
    """Posts and the middle stretcher, with the stretcher's exceptions (height, place, thickness)."""
    return list(_adjusted(s, i18n.language())[0])


@lru_cache(maxsize=128)
def _adjusted(s: SolidFurniture, language: str) -> tuple[tuple, tuple]:  # noqa: ARG001 - the names
    rails = _rule_members(s)
    if not s.overrides:
        return tuple(rails), ()
    from . import exceptions as solid_exceptions
    from .model import joints_problem
    rules = member_rules(s)
    log = solid_exceptions.Log()
    rails = solid_exceptions.adjusted_rails(s, rails, rules, log, joints_problem(s))
    return tuple(rails), log.items()


def member_rules(s: SolidFurniture) -> dict:
    """The limits a stretcher exception keeps on a trestle table (the rules' own)."""
    f = frame(s)
    return {"layout": "trestle", "shelf": False, "centred": lambda rail: True, "stretcher_height": (40.0, 200.0),
            "apron_height": (40.0, 200.0), "bridle_limit": None, "fixing_thickness": 20.0,
            "max_thickness": lambda rail: s.post_width - 2 * MIN_WALL - 20,
            "zone": (f["foot_top"] + 40, f["bearer_bottom"] - 60), "wedged": s.stretcher_tenon == "wedged",
            "leg_name": lambda role: tr(TRESTLE_NAMES[role])}


def _rule_members(s: SolidFurniture) -> list:
    """Posts (tenoned into the foot and the bearer) and the middle stretcher (through the posts)."""
    from .chair import _ChairRail
    f = frame(s)
    a = f["a"]
    members = []
    for side, x in (("l", f["x0"]), ("r", f["x1"] - a)):
        members.append(_ChairRail(f"post_{side}", tr(TRESTLE_NAMES[f"post_{side}"]), "leg", 2, f["foot_top"],
                                  f["bearer_bottom"], 0, (x, x + a), 1, (f["py0"], f["py1"]),
                                  (f"foot_{side}", f"bearer_{side}"), (0.0, f["top"]), (False, False),
                                  "mortise_tenon"))
    z = (s.stretcher_elevation, s.stretcher_elevation + s.stretcher_height)
    t = s.stretcher_thickness
    members.append(_ChairRail("stretcher_middle", tr(TRESTLE_NAMES["stretcher_middle"]), "stretcher", 0,
                              f["x0"] + a, f["x1"] - a, 1, (f["middle"] - t / 2, f["middle"] + t / 2), 2, z,
                              ("post_l", "post_r"), (f["x0"], f["x1"]), (False, False), "mortise_tenon"))
    return members


def trestle_ends(s: SolidFurniture) -> list[tuple[RailEnd, float]]:
    result = []
    for member in _members(s):
        low, high = member.ends()
        result += [(low, member.far[0]), (high, member.far[1])]
    return result


def trestle_host_extent(s: SolidFurniture, end: RailEnd) -> tuple[float, float] | None:
    f = frame(s)
    if end.host.startswith(("foot", "bearer")):          # as thick as the post (X)
        x = f["x0"] if end.host.endswith("_l") else f["x1"] - f["a"]
        return x, x + f["a"]
    if end.host.startswith("post"):
        return (f["py0"], f["py1"]) if end.across == 1 else None
    return None


def _board(s: SolidFurniture, role: str, x: float, z0: float, z1: float, chamfer_below: bool) -> SolidPart:
    """A foot (chamfered on top at its ends) or a bearer (chamfered underneath), along Y."""
    f = frame(s)
    y0, y1 = f["y0"], f["y1"]
    h = z1 - z0
    run, drop = CHAMFER * h, CHAMFER_DROP * h
    if chamfer_below:
        outline = ((y0, z1), (y0, z0 + drop), (y0 + run, z0), (y1 - run, z0), (y1, z0 + drop), (y1, z1))
    else:
        outline = ((y0, z0), (y1, z0), (y1, z1 - drop), (y1 - run, z1), (y0 + run, z1), (y0, z1 - drop))
    outline = tuple(reversed(outline)) if _area(outline) < 0 else outline
    body = Prism(outline, x, x + f["a"])
    group = "bearer" if chamfer_below else "foot"
    return SolidPart(role, tr(TRESTLE_NAMES[role]), group, (y1 - y0, h, f["a"]), (body,), shape="sawn")


def _area(points) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2


def _screw_lines(s: SolidFurniture) -> tuple[float, list[float]]:
    """(the fixed screw, every screw) along Y through each bearer."""
    f = frame(s)
    h = s.apron_height
    inner = s.post_width / 2 + SCREW_INSET
    outer = (f["y1"] - f["y0"]) / 2 - CHAMFER * h - SCREW_INSET
    return f["middle"] - inner, sorted({f["middle"] - outer, f["middle"] - inner, f["middle"] + inner,
                                        f["middle"] + outer})


def _plank_travel(planks, low: float, high: float) -> float:
    """Movement across the grain between ``low`` and ``high`` of planks given as (y0, y1, coefficient per 1 %)."""
    from .species import SEASONAL_MOISTURE_CHANGE
    return sum(max(0.0, min(y1, high) - max(y0, low)) * coefficient * SEASONAL_MOISTURE_CHANGE
               for y0, y1, coefficient in planks)


def _design_planks(s: SolidFurniture) -> list[tuple[float, float, float]]:
    """(y0, y1, movement coefficient) of the top planks as the model knows them: each plank's own wood (a D+
    exception) or the piece's, from the built-in table (a wood it does not know: the most mobile it knows)."""
    from mobilya.domain.overrides import by_role
    from .species import design_movement
    table = by_role(s.overrides)
    count = s.plank_count
    plank = s.width / count
    return [(index * plank, (index + 1) * plank,
             design_movement(table.get(f"top_{index + 1}", {}).get("species") or s.species)) for index in range(count)]


def screw_points(s: SolidFurniture) -> list[tuple[float, float]]:
    """(y, slot length along Y) of the screws through each bearer; the one near the middle is fixed (0). A slot is
    as long as the top's seasonal movement between it and the fixed screw (the top planks' own woods) + SLOT_MARGIN;
    the screw sits in its middle."""
    fixed, lines = _screw_lines(s)
    planks = _design_planks(s)
    points = []
    for y in lines:
        travel = _plank_travel(planks, min(y, fixed), max(y, fixed))
        points.append((y, 0.0 if abs(y - fixed) < 1e-6 else round(travel + SLOT_MARGIN, 1)))
    return points


def slot_needs(s: SolidFurniture, species, others=None) -> list[tuple[float, float, float]]:
    """(y, slot built, slot the top's real woods need) of every slotted screw: the woods of the top planks as the
    catalogue gives them (a user's own wood, a value changed on this computer)."""
    from .checks import wood_of
    fixed, _ = _screw_lines(s)
    planks = []
    for part in s.parts():
        if part.group == "top":
            (_, y0, _), (_, y1, _) = part.bounds()
            planks.append((y0, y1, wood_of(s, species, others, part).movement))
    return [(y, slot, round(_plank_travel(planks, min(y, fixed), max(y, fixed)) + SLOT_MARGIN, 1))
            for y, slot in screw_points(s) if slot]


def _screw_cuts(s: SolidFurniture, x: float) -> list:
    f = frame(s)
    cx = x + f["a"] / 2
    z0, z1 = f["bearer_bottom"] - OVERSHOOT, f["top"] + OVERSHOOT
    cuts = []
    for y, slot in screw_points(s):
        if not slot:
            cuts.append(Cylinder((cx, y, z0), (0.0, 0.0, 1.0), SCREW_HOLE / 2, z1 - z0))
        else:
            cuts.append(Box((cx - SCREW_HOLE / 2, y - (SCREW_HOLE + slot) / 2, z0),
                            (SCREW_HOLE, SCREW_HOLE + slot, z1 - z0)))
    return cuts


def build_trestle(s: SolidFurniture) -> Assembly:
    members = _members(s)
    ends = trestle_ends(s)
    lengths = joint_lengths(s, ends)
    cutting = cut_joints(s, ends, lengths, {m.role: m.group for m in members})
    joints = [_with_walls(s, joint) for joint in cutting.joints]
    f = frame(s)
    parts: list[SolidPart] = []
    for side, x in (("l", f["x0"]), ("r", f["x1"] - f["a"])):
        foot = _board(s, f"foot_{side}", x, 0.0, f["foot_top"], False)
        relief = Box((x - OVERSHOOT, f["y0"] + FOOT_PAD, -OVERSHOOT),
                     (f["a"] + 2 * OVERSHOOT, f["y1"] - f["y0"] - 2 * FOOT_PAD, FOOT_RELIEF + OVERSHOOT))
        cuts = (*cutting.host_cuts.get(foot.role, ()), relief)
        parts.append(exact(SolidPart(foot.role, foot.name, foot.group, foot.blank, foot.body, cuts,
                                     shape=foot.shape), True))
        bearer = _board(s, f"bearer_{side}", x, f["bearer_bottom"], f["top"], True)
        cuts = (*cutting.host_cuts.get(bearer.role, ()), *_screw_cuts(s, x))
        parts.append(exact(SolidPart(bearer.role, bearer.name, bearer.group, bearer.blank, bearer.body, cuts,
                                     shape=bearer.shape), True))
    for member in members:
        part = rail_part(member, joints, cutting)
        if member.group == "leg":
            part = exact(part, True)
        parts.append(part)
    count = s.plank_count
    plank = s.width / count
    for index in range(count):
        parts.append(SolidPart(f"top_{index + 1}", tr(TRESTLE_NAMES["top"], number=index + 1), "top",
                               (s.length, plank, s.top_thickness),
                               (Box((0.0, index * plank, f["top"]), (s.length, plank, s.top_thickness)),)))
    parts += joint_extras(joints, {p.role: p.name for p in parts})
    from . import exceptions as solid_exceptions
    if not s.overrides:
        return Assembly(tuple(parts), tuple(joints))
    return Assembly(tuple(solid_exceptions.with_species(s, parts)), tuple(joints),
                    blocked=_adjusted(s, i18n.language())[1])


# ---------------------------------------------------------------------------------------------- checks
def top_sag(s: SolidFurniture, species, load: float, others=None) -> tuple[float, float]:
    """(sag, allowed) of the top between the bearers: the planks alone carry it (no aprons), each with the stiffness
    of its own wood."""
    from .checks import SAG_LIMIT, wood_of
    f = frame(s)
    span = f["x1"] - f["x0"] - f["a"]           # between the bearers' centre lines
    w = load * s.width
    stiffness = sum(wood_of(s, species, others, p).modulus * (p.bounds()[1][1] - p.bounds()[0][1])
                    * s.top_thickness ** 3 / 12 for p in s.parts() if p.group == "top")
    return 5 * w * span ** 4 / (384 * stiffness), span / SAG_LIMIT


def slenderness(s: SolidFurniture) -> float:
    """The posts between the foot, the middle stretcher as built (an exception moves or resizes it) and the bearer."""
    f = frame(s)
    stretcher = next(m for m in _members(s) if m.role == "stretcher_middle")
    low, high = stretcher.height_range
    free = max(low - f["foot_top"], f["bearer_bottom"] - high)
    return free / (s.leg_size / math.sqrt(12))


def trestle_checks(s: SolidFurniture, species, others=None) -> list[DesignWarning]:
    from .checks import BENCH_LOAD, SLENDER_LIMIT, TABLE_LOAD, top_species
    warnings = []
    load = TABLE_LOAD if s.height > 550 else BENCH_LOAD / max(s.width, 1)
    short = [(y, slot, need) for y, slot, need in slot_needs(s, species, others) if need > slot + 1e-6]
    if short:
        y, slot, need = max(short, key=lambda item: item[2] - item[1])
        warnings.append(DesignWarning("slot_short", tr(
            "The top ({species}) moves more than the model's screw slots in the bearers take: cut the slots "
            "{length} mm long instead of {built} mm (the screw in the middle of each).",
            species=top_species(s, species), length=f"{need + SCREW_HOLE:g}", built=f"{slot + SCREW_HOLE:g}")))
    sag, allowed = top_sag(s, species, load, others)
    if sag > allowed:
        warnings.append(DesignWarning("top_sag", tr(
            "The top sags {sag} mm between the trestles under load (at most {allowed} mm); use a thicker top or move "
            "the trestles closer together.", sag=f"{sag:.1f}", allowed=f"{allowed:.1f}")))
    ratio = slenderness(s)
    if ratio > SLENDER_LIMIT:
        warnings.append(DesignWarning("leg_slender", tr(
            "The legs are slender (unbraced length {ratio} times their radius of gyration, at most {limit}); use "
            "thicker legs or stretchers.", ratio=f"{ratio:.0f}", limit=f"{SLENDER_LIMIT}")))
    out = next((j.detail("projection") for j in s.joints() if j.style == "tusk"), 0.0)
    if out and out + 20 > s.end_overhang:
        warnings.append(DesignWarning("tusk_out", tr(
            "The keyed tenons stand {out} mm past the posts, beyond the end of the top; make the top longer at the "
            "ends so nobody walks into them.", out=f"{out:g}")))
    return warnings


def trestle_figures(s: SolidFurniture, species, others=None) -> list:
    from .checks import BENCH_LOAD, SLENDER_LIMIT, TABLE_LOAD, Figure, plank_movement
    load = TABLE_LOAD if s.height > 550 else BENCH_LOAD / max(s.width, 1)
    movement = plank_movement(s, species, others, [p for p in s.parts() if p.group == "top"], -math.inf, math.inf)
    slots = max(slot for _, slot in screw_points(s))
    fits = all(need <= slot + 1e-6 for _, slot, need in slot_needs(s, species, others))
    result = [Figure("movement", tr("Seasonal movement of the top"),
                     tr("{whole} mm across; the screws through the bearers sit in slots up to {slot} mm long",
                        whole=f"{movement:.1f}", slot=f"{slots + SCREW_HOLE:g}"), fits)]
    sag, allowed = top_sag(s, species, load, others)
    result.append(Figure("sag", tr("Top sag between the legs"), tr("{sag} mm (at most {allowed} mm)",
                                                                    sag=f"{sag:.2f}", allowed=f"{allowed:.1f}"),
                         sag <= allowed))
    ratio = slenderness(s)
    result.append(Figure("slenderness", tr("Leg slenderness"), tr("{ratio} (at most {limit})", ratio=f"{ratio:.0f}",
                                                                  limit=SLENDER_LIMIT), ratio <= SLENDER_LIMIT))
    return result


__all__ = ["build_trestle", "trestle_ends", "trestle_keys", "validate_trestle"]
