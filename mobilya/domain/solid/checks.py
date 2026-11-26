"""Design checks of a solid-wood piece: joints, wood movement, sag, slender legs, tipping.

``joint_issues`` tests the real geometry: every tenon sits in its mortise and nowhere else, no two
parts share wood, no two mortises meet inside a host, walls are thick enough. ``check_solid``
adds the engineering estimates; ``figures`` gives the numbers for the report even when they are
fine. The loads and limits are workshop values, listed at the top for the user to check.
"""
from dataclasses import dataclass
import itertools
import math

from mobilya.domain.checks import DesignWarning
from mobilya.i18n import tr
from .geometry import Box, Cylinder, contains, overlap
from .hull import Poly, intersection_volume, penetration
from .joints import MAX_TENON_WIDTH, MIN_TENON, MIN_WALL, MITRE_GAP
from .model import BUTTON_GAP, FIGURE8_PLAY, FIGURE8_WALL, MIN_FIGURE8_RAIL, SolidFurniture, _frame_rails, \
    fixing_name
from .species import SEASONAL_MOISTURE_CHANGE, WoodSpecies

GRAVITY = 9.81
TABLE_LOAD = 1.5e-3          # N/mm² (1.5 kN/m², people leaning and dishes) on tables and coffee tables
BENCH_LOAD = 1.6             # N/mm along a bench (two 80 kg people per metre)
SHELF_LOAD = 1.0e-3          # N/mm² on a lower shelf (books, magazines)
SAG_LIMIT = 300              # deflection at most span / 300
SLENDER_LIMIT = 90           # unbraced leg length / radius of gyration
EDGE_LOAD = 750.0            # N: a person leaning or sitting on the edge of the top
EDGE_DISTANCE = 50.0         # mm in from the edge where that load acts
SEAT_LOAD = 600.0            # N: a sitting person (chairs)
BACK_PUSH = 80.0             # N: a person leaning back against the top of a chair back
SEAT_FRONT_LOAD_DISTANCE = 60.0   # mm behind the front edge of the seat when sitting on the edge
SEAT_LOAD_FROM_BACK = 120.0  # mm in front of the back legs where a sitting person's weight acts


@dataclass(frozen=True)
class Figure:
    key: str
    label: str
    value: str
    ok: bool = True


def joint_issues(spec: SolidFurniture) -> list[DesignWarning]:
    assembly = spec.assembly()
    parts = {p.role: p for p in assembly.parts}
    issues: list[DesignWarning] = []
    seen: set[tuple[str, str]] = set()

    def add(code: str, message: str) -> None:
        if (code, message) not in seen:
            seen.add((code, message))
            issues.append(DesignWarning(code, message))

    extras = {(joint.rail, joint.host): {p.role for p in assembly.parts
                                          if p.role.startswith((f"wedge_{joint.rail}_{joint.host}",
                                                                f"key_{joint.rail}_{joint.host}"))}
              for joint in assembly.joints if joint.extras}
    for joint in assembly.joints:
        rail, host = parts[joint.rail], parts[joint.host]
        own = extras.get((joint.rail, joint.host), set())
        for tenon in joint.tenons:
            if not any(isinstance(cut, (Box, Poly)) and contains(cut, tenon) for cut in host.cuts):
                add("tenon_outside", tr("{rail}: the tenon does not fit its mortise in {host}.", rail=rail.name,
                                        host=host.name))
            for other in assembly.parts:
                if other.role in (joint.rail, joint.host) or other.role in own:
                    continue
                if any(overlap(tenon, body) for body in other.body if body not in other.tenons):
                    add("joint_collision", tr("{rail}: the tenon runs into {other}.", rail=rail.name,
                                              other=other.name))
        low_wall = min(joint.walls)
        if low_wall < MIN_WALL - 1e-6:
            add("thin_wall", tr("{host}: only {wall} mm of wood beside the joint of {rail} (at least {minimum} mm).",
                                host=host.name, rail=rail.name, wall=f"{low_wall:g}", minimum=f"{MIN_WALL:g}"))
        if joint.kind in ("mortise_tenon", "bridle") and joint.host.startswith(("leg", "back_leg")):
            if joint.length < MIN_TENON - 1e-6:
                add("short_tenon", tr("{rail}: the tenon is only {length} mm long (at least {minimum} mm holds well); "
                                      "use thicker legs or thinner rails.", rail=rail.name,
                                      length=f"{joint.length:g}", minimum=f"{MIN_TENON:g}"))
            depth = _host_depth(spec, joint)
            if depth and joint.length > 0.8 * depth and joint.style not in ("through", "wedged", "tusk"):
                add("deep_tenon", tr("{rail}: the tenon reaches {length} of {depth} mm into {host}; the leg is "
                                     "weakened.", rail=rail.name, length=f"{joint.length:g}", depth=f"{depth:g}",
                                     host=host.name))
    # A figure-8 recess may run over the inner face of its apron, never through the outer one.
    for part in assembly.parts:
        if part.group != "apron":
            continue
        low, high = part.body[0].bounds()          # D+: a splayed table's apron is a trapezoid
        size = tuple(high[i] - low[i] for i in range(3))
        across = 0 if size[0] < size[1] else 1
        b0, b1 = low[across], low[across] + size[across]
        for cut in part.cuts:
            if not isinstance(cut, Cylinder) or abs(cut.direction[2]) < 0.5:
                continue
            c0, c1 = cut.bounds()[0][across], cut.bounds()[1][across]
            wall = b1 - c1 if c0 < b0 else c0 - b0 if c1 > b1 else min(c0 - b0, b1 - c1)
            if wall < FIGURE8_WALL - 1e-6:
                add("fixing_wall", tr("{part}: the figure-8 recess leaves {wall} mm of wood at the outer face; use "
                                      "aprons at least {minimum} mm thick.", part=part.name,
                                      wall=f"{max(wall, 0.0):g}", minimum=f"{MIN_FIGURE8_RAIL:g}"))
    # D+: a wedge fills its opened kerf and sits in the flared mortise, a key passes through the hole in its tenon
    # and bears on the leg: no wood of either partner outside those holes.
    partners: dict[str, tuple[str, str]] = {}
    for (rail_role, host_role), roles in extras.items():
        for role in roles:
            partners[role] = (rail_role, host_role)
            for partner in (parts[rail_role], parts[host_role]):
                inside = sum(intersection_volume(b, p) for b in parts[role].body for p in partner.body)
                holes = sum(intersection_volume(b, c) for b in parts[role].body for c in partner.cuts
                            if not isinstance(c, Cylinder))
                if inside - holes > 1.0:
                    add("extra_fit", tr("{part} does not fit its place in {other}.", part=parts[role].name,
                                        other=partner.name))
    # D+: two mitred tenons stay MITRE_GAP apart at their tips.
    for first, second in itertools.combinations(assembly.joints, 2):
        if first.mitre_with == second.rail and second.mitre_with == first.rail and first.host == second.host:
            depth = penetration(first.tenons[0], second.tenons[0])
            if depth > -MITRE_GAP / 2 + 1e-6:
                add("mitre_gap", tr("{host}: the mitred tenons of {first} and {second} touch.",
                                    host=parts[first.host].name, first=parts[first.rail].name,
                                    second=parts[second.rail].name))
    # No two parts share wood (tenons excluded: they sit in mortises).
    for first, second in itertools.combinations(assembly.parts, 2):
        if second.role in partners.get(first.role, ()) or first.role in partners.get(second.role, ()):
            continue                    # checked above: in its holes
        bodies = [b for b in first.body if b not in first.tenons]
        others = [b for b in second.body if b not in second.tenons]
        if any(overlap(a, b) for a in bodies for b in others) and \
                _shared(bodies, others, (*first.cuts, *second.cuts)) > 1.0:
            add("part_collision", tr("{first} and {second} overlap.", first=first.name, second=second.name))
    # Mortises from different joints must not meet inside a host.
    for part in assembly.parts:
        owners = []
        for joint in assembly.joints:
            if joint.host == part.role and joint.mortise is not None:
                owners.append((joint, joint.mortise))
        for (j1, m1), (j2, m2) in itertools.combinations(owners, 2):
            if j1.mitre_with == j2.rail and j2.mitre_with == j1.rail:
                continue                # mitred tenons share one cavity by design (their tips are checked above)
            if j1.rail != j2.rail and overlap(m1, m2, tolerance=-0.5):
                add("mortise_collision", tr("{host}: the joints of {first} and {second} meet inside the wood.",
                                            host=part.name, first=parts[j1.rail].name, second=parts[j2.rail].name))
    return issues


def _shared(bodies: list, others: list, cuts: tuple) -> float:
    """Wood two parts share that their cuts do not take away (D+: a seat notched round a leg rising through it)."""
    from .hull import faces_volume, hulls, intersect
    total = 0.0
    for a in bodies:
        for b in others:
            for x in hulls(a):
                for y in hulls(b):
                    common = intersect(x, y)
                    if not common:
                        continue
                    total += faces_volume(common)
                    for cut in cuts:
                        if isinstance(cut, Cylinder):
                            continue
                        for z in hulls(cut):
                            inside = intersect(common, z)
                            if inside:
                                total -= faces_volume(inside)
    return total


def _host_depth(spec: SolidFurniture, joint) -> float:
    end = joint.end
    if end is None:
        return 0.0
    if spec.splayed and joint.host.startswith("leg"):
        return spec.leg_size            # D+: a splayed leg is as deep as it is thick, at every height
    host = spec.assembly().part(joint.host)
    (low, high) = host.bounds()
    return high[end.axis] - low[end.axis] if not end.tilt else 0.0


def weight(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> float:
    """Finished weight in kg, the small pieces cut from the offcuts (wooden buttons, corner blocks) included as in the
    stock list; ``others`` holds the woods of parts with a species of their own (D+ exceptions)."""
    extras = sum(extra.quantity * math.prod(extra.blank) for extra in spec.assembly().extras) / 1e9 * species.density
    if not any(p.species for p in spec.parts()):
        return sum(p.volume() for p in spec.parts()) / 1e9 * species.density + extras
    table = species_map(spec, species, others)
    return sum(p.volume() / 1e9 * table[p.species or species.name].density for p in spec.parts()) + extras


def species_map(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> dict:
    """Every wood of the piece by name: the piece's own and those of parts with a species of their own."""
    from .species import DEFAULT_SPECIES, find_species
    table = {species.name: species}
    for part in spec.parts():
        if part.species and part.species not in table:
            table[part.species] = (others or {}).get(part.species) or find_species(DEFAULT_SPECIES, part.species)
    return table


def wood_of(spec: SolidFurniture, species: WoodSpecies, others: dict | None, part) -> WoodSpecies:
    """The wood of one part: its own (a D+ exception, from ``others`` or the built-in table) or the piece's."""
    if not part.species or part.species == species.name:
        return species
    return (others or {}).get(part.species) or species_map(spec, species, others)[part.species]


def plank_movement(spec: SolidFurniture, species: WoodSpecies, others: dict | None, planks, low: float,
                   high: float) -> float:
    """Seasonal movement across the grain of the planks of a glued-up top or seat between ``low`` and ``high``
    (Y): each plank moves by its own wood's coefficient."""
    total = 0.0
    for part in planks:
        (_, y0, _), (_, y1, _) = part.bounds()
        width = min(y1, high) - max(y0, low)
        if width > 0:
            total += wood_of(spec, species, others, part).seasonal_movement(width)
    return total


def top_species(spec: SolidFurniture, species: WoodSpecies, group: str = "top") -> str:
    """The name(s) of the wood of the top (or seat) planks, for the messages."""
    names = dict.fromkeys(p.species or species.name for p in spec.parts() if p.group == group)
    return ", ".join(names) or species.name


def top_movement(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> tuple[float, float]:
    """(seasonal movement of the whole top across the grain, movement each long apron must allow), from the planks
    and the long aprons as built (an apron made thicker, a plank of another wood); a chair: its seat, 0."""
    if spec.is_chair:
        planks = [p for p in spec.parts() if p.group == "seat"]
        return plank_movement(spec, species, others, planks, -math.inf, math.inf), 0.0
    planks = [p for p in spec.parts() if p.group == "top"]
    whole = plank_movement(spec, species, others, planks, -math.inf, math.inf)
    rails = {r.role: r for r in _frame_rails(spec)}
    front, back = (sum(rails[role].across_range) / 2 for role in ("apron_front", "apron_back"))
    return whole, plank_movement(spec, species, others, planks, front, back) / 2


def fixing_capacity(spec: SolidFurniture) -> float:
    return FIGURE8_PLAY if spec.top_fixing == "figure8" else BUTTON_GAP


def top_sag(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> tuple[float, float]:
    """(sag in mm, allowed sag) of a long apron with its half of the top between the legs: each long apron as built
    (its height and thickness, exceptions included) and the planks over it, each part with its own wood's stiffness;
    the worse of the two."""
    a = spec.leg_size
    span = spec.leg_span[0] - 2 * a
    if spec.kind == "bench":
        load = BENCH_LOAD / 2
    else:
        load = TABLE_LOAD * spec.width / 2
    parts = {p.role: p for p in spec.parts()}
    planks = [p for p in parts.values() if p.group == "top"]
    worst = 0.0
    for rail in _frame_rails(spec):
        if rail.role not in ("apron_front", "apron_back"):
            continue
        height = rail.height_range[1] - rail.height_range[0]
        thickness = rail.across_range[1] - rail.across_range[0]
        stiffness = wood_of(spec, species, others, parts[rail.role]).modulus * thickness * height ** 3 / 12
        half = (0.0, spec.width / 2) if rail.role == "apron_front" else (spec.width / 2, spec.width)
        for plank in planks:
            (_, y0, _), (_, y1, _) = plank.bounds()
            width = min(y1, half[1]) - max(y0, half[0])
            if width > 0:
                stiffness += wood_of(spec, species, others, plank).modulus * width * spec.top_thickness ** 3 / 12
        worst = max(worst, 5 * load * span ** 4 / (384 * stiffness))
    return worst, span / SAG_LIMIT


def shelf_sag(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> tuple[float, float]:
    x0, y0, x1, y1 = spec.leg_box
    span = (y1 - y0) - 2 * spec.apron_setback - spec.stretcher_thickness
    slats = [p for p in spec.parts() if p.group == "shelf"]
    pitch = (spec.leg_span[0] - 2 * spec.leg_size) / max(1, len(slats))
    load = SHELF_LOAD * pitch
    inertia = spec.slat_width * spec.slat_thickness ** 3 / 12
    modulus = min((wood_of(spec, species, others, p).modulus for p in slats), default=species.modulus)
    return 5 * load * span ** 4 / (384 * modulus * inertia), span / SAG_LIMIT


def unbraced_length(spec: SolidFurniture, rails, legs) -> float:
    """The longest length of a leg without a rail, from its foot to the lowest rail and between its rails, over
    the legs and rails as built (a stretcher moved, made higher or left out, a leg made longer)."""
    parts = {p.role: p for p in spec.parts()}
    free = 0.0
    for leg in legs:
        ranges = sorted(r.height_range for r in rails if leg in r.hosts)
        if not ranges or leg not in parts:
            continue
        previous = parts[leg].bounds()[0][2]                # the foot (below 0 for a leg made longer)
        for low, high in ranges:
            free = max(free, low - previous)
            previous = max(previous, high)
    return free


def leg_slenderness(spec: SolidFurniture) -> float:
    """Longest unbraced length of a leg over its radius of gyration."""
    if spec.is_chair:
        from .chair import chair_slenderness
        return chair_slenderness(spec)
    if spec.kind == "trestle":
        from .trestle import slenderness
        return slenderness(spec)
    free = unbraced_length(spec, _frame_rails(spec), ("leg_fl", "leg_fr", "leg_bl", "leg_br"))
    a = spec.leg_size
    if spec.leg_shape == "tapered":
        radius = (a + spec.foot_size) / 2 / math.sqrt(12)
    elif spec.leg_shape == "turned":
        body = a - 2 * 1.5 - 6
        radius = ((body + spec.foot_size + 4) / 2) / 4
    else:
        radius = a / math.sqrt(12)
    return free / radius


def _feet(spec: SolidFurniture) -> tuple[float, float, float, float]:
    """Contact lines of the feet in plan (x0, y0, x1, y1): where the piece tips."""
    x0, y0, x1, y1 = spec.leg_box
    if spec.leg_shape == "turned":
        inset = (spec.leg_size - spec.foot_size) / 2
        return x0 + inset, y0 + inset, x1 - inset, y1 - inset
    if getattr(spec, "splayed", False):      # D+: the feet stand out by the splay
        dx, dy = spec.lean(0.0)
        return x0 - dx, y0 - dy, x1 + dx, y1 + dy
    return x0, y0, x1, y1


def tipping(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> list[tuple[str, float]]:
    """(direction, safety factor) for a person leaning on an end or a side of the top; ≥ 1 is stable."""
    g = weight(spec, species, others) * GRAVITY
    fx0, fy0, fx1, fy1 = _feet(spec)
    result = []
    for direction, overhang, half in (("end", fx0, (fx1 - fx0) / 2), ("side", fy0, (fy1 - fy0) / 2)):
        arm = overhang - EDGE_DISTANCE
        result.append((direction, math.inf if arm <= 0 else g * half / (EDGE_LOAD * arm)))
    return result


def wide_tenons(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> list[DesignWarning]:
    """A single tenon wider than MAX_TENON_WIDTH: across its rail's grain it shrinks and swells against the mortise,
    whose length runs along its host's grain and stays, and the glue line breaks; the workshop rule is to divide it
    into twin tenons (or make the rail narrower)."""
    parts = {p.role: p for p in spec.parts()}
    wide: dict[tuple[float, str], list[str]] = {}
    for joint in spec.joints():
        if joint.kind != "mortise_tenon" or joint.width <= MAX_TENON_WIDTH + 1e-6:
            continue
        rail = parts[joint.rail]
        move = f"{wood_of(spec, species, others, rail).seasonal_movement(joint.width):.1f}"
        names = wide.setdefault((joint.width, move), [])
        if rail.name not in names:
            names.append(rail.name)
    warnings = []
    for (width, move), names in wide.items():
        warnings.append(DesignWarning("wide_tenon", tr(
            "{rails}: a single tenon {width} mm wide shrinks and swells about {move} mm across its grain over a year "
            "against a mortise that does not, and the glue line breaks. Above {limit} mm make twin tenons (two "
            "tenons with a short shoulder between them) or make the part narrower.", rails=", ".join(names),
            width=f"{width:g}", move=move, limit=f"{MAX_TENON_WIDTH:g}")))
    return warnings


def check_solid(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> list[DesignWarning]:
    warnings = joint_issues(spec) + wide_tenons(spec, species, others)
    if spec.is_chair:
        from .chair import chair_checks
        return warnings + chair_checks(spec, species, others)
    if spec.kind == "trestle":
        from .trestle import trestle_checks
        warnings += trestle_checks(spec, species, others)
        return warnings + _tipping_warnings(spec, species, others)
    if spec.splayed:            # D+: feet standing out past the top are trodden on
        (fx0, fy0, _), (fx1, fy1, _) = spec.outer_bounds()
        out = max(-fx0, -fy0, fx1 - spec.length, fy1 - spec.width)
        if out > 1:
            warnings.append(DesignWarning("splay_feet", tr(
                "The splayed feet stand {out} mm outside the top; people will trip on them. Reduce the splay or make "
                "the overhang larger.", out=f"{out:.0f}")))
    whole, per_apron = top_movement(spec, species, others)
    capacity = fixing_capacity(spec)
    if per_apron > capacity:
        warnings.append(DesignWarning("wood_movement", tr(
            "The top moves about {move} mm at each long apron over a year ({species}, {width} mm wide); the {fixing} "
            "take up only {capacity} mm. Use wooden buttons with a bigger gap or fix the top only at the middle.",
            move=f"{per_apron:.1f}", species=top_species(spec, species), width=f"{spec.width:g}",
            fixing=fixing_name(spec.top_fixing), capacity=f"{capacity:g}")))
    sag, allowed = top_sag(spec, species, others)
    if sag > allowed:
        warnings.append(DesignWarning("top_sag", tr(
            "The top sags {sag} mm between the legs under load (at most {allowed} mm); use a higher apron, a thicker "
            "top or a middle leg.", sag=f"{sag:.1f}", allowed=f"{allowed:.1f}")))
    if spec.has_shelf:
        sag, allowed = shelf_sag(spec, species, others)
        if sag > allowed:
            warnings.append(DesignWarning("shelf_sag", tr(
                "The shelf slats sag {sag} mm (at most {allowed} mm); make them thicker.", sag=f"{sag:.1f}",
                allowed=f"{allowed:.1f}")))
    slender = leg_slenderness(spec)
    if slender > SLENDER_LIMIT:
        warnings.append(DesignWarning("leg_slender", tr(
            "The legs are slender (unbraced length {ratio} times their radius of gyration, at most {limit}); use "
            "thicker legs or stretchers.", ratio=f"{slender:.0f}", limit=f"{SLENDER_LIMIT}")))
    return warnings + _tipping_warnings(spec, species, others)


def _tipping_warnings(spec: SolidFurniture, species: WoodSpecies, others: dict | None) -> list[DesignWarning]:
    warnings = []
    for direction, factor in tipping(spec, species, others):
        if factor < 1:
            warnings.append(DesignWarning("tipping", tr(
                "The piece tips over when someone leans on its {where} ({load} N at {distance} mm from the edge); "
                "reduce the overhang.", where=tr("end") if direction == "end" else tr("side"),
                load=f"{EDGE_LOAD:g}", distance=f"{EDGE_DISTANCE:g}")))
    return warnings


def figures(spec: SolidFurniture, species: WoodSpecies, others: dict | None = None) -> list[Figure]:
    """Key engineering numbers of the piece, also when they are fine."""
    result = [Figure("weight", tr("Weight"), tr("{weight} kg", weight=f"{weight(spec, species, others):.1f}"))]
    if spec.is_chair:
        from .chair import chair_figures
        return result + chair_figures(spec, species, others)
    if spec.kind == "trestle":
        from .trestle import trestle_figures
        result += trestle_figures(spec, species, others)
        worst = min(factor for _, factor in tipping(spec, species, others))
        result.append(Figure("tipping", tr("Stability when leaning on the edge"),
                             tr("safety factor {factor}", factor="∞" if math.isinf(worst) else f"{worst:.1f}"),
                             worst >= 1))
        return result
    whole, per_apron = top_movement(spec, species, others)
    capacity = fixing_capacity(spec)
    result.append(Figure("movement", tr("Seasonal movement of the top"),
                         tr("{whole} mm across ({change} % moisture), {apron} mm at each long apron",
                            whole=f"{whole:.1f}", change=f"{SEASONAL_MOISTURE_CHANGE:g}", apron=f"{per_apron:.1f}"),
                         per_apron <= capacity))
    sag, allowed = top_sag(spec, species, others)
    result.append(Figure("sag", tr("Top sag between the legs"), tr("{sag} mm (at most {allowed} mm)",
                                                                    sag=f"{sag:.2f}", allowed=f"{allowed:.1f}"),
                         sag <= allowed))
    if spec.has_shelf:
        sag, allowed = shelf_sag(spec, species, others)
        result.append(Figure("shelf_sag", tr("Shelf slat sag"), tr("{sag} mm (at most {allowed} mm)",
                                                                   sag=f"{sag:.2f}", allowed=f"{allowed:.1f}"),
                             sag <= allowed))
    slender = leg_slenderness(spec)
    result.append(Figure("slenderness", tr("Leg slenderness"), tr("{ratio} (at most {limit})", ratio=f"{slender:.0f}",
                                                                  limit=SLENDER_LIMIT), slender <= SLENDER_LIMIT))
    worst = min(factor for _, factor in tipping(spec, species, others))
    result.append(Figure("tipping", tr("Stability when leaning on the edge"),
                         tr("safety factor {factor}", factor="∞" if math.isinf(worst) else f"{worst:.1f}"), worst >= 1))
    return result
