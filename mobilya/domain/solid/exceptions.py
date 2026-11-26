"""Per-part exceptions of solid-wood pieces (stage D+), on the generic layer of ``mobilya.domain.overrides``.

A piece is made by its rules (sizes, legs, rails, joints); an exception changes one part afterwards, keyed by the
part's stable role (``leg_fl``, ``apron_front``, ``stretcher_left``, ``top_3``, ``back_slat_2`` …):

=================  =====================  ===================================================================
Part               Key                    Value
=================  =====================  ===================================================================
every part         ``species``            another wood for this part (contrasting wedges, a walnut top plank)
legs               ``length_offset``      mm longer (+) or shorter (−) than the rule, ±30 mm: levelling a piece
                                          on an uneven floor (the foot moves, the top stays level)
aprons, seat rails ``height``             the rail's height; it stays flush with the top of the legs
                   ``thickness``          the rail's thickness; its outer face stays where it is
stretchers         ``elevation``          floor to the underside of this stretcher (stagger the mortises)
                   ``height``             its height (it grows upwards from its underside)
                   ``thickness``          its thickness (a centred stretcher stays centred on the leg)
                   ``deleted``            left out, where every leg keeps at least one stretcher
shelf and back     ``deleted``            one slat left out (non-structural)
slats, middle
back rails
=================  =====================  ===================================================================

Structural rules decide what may be left out: the aprons carry the top and keep the legs square, so they stay; the
side stretchers of an H carry the middle one; the shelf rails at the front and back carry the slats; a leg that had
stretchers keeps at least one. The builders (``model.py``, ``chair.py``) apply the exceptions while they make the
rails, before the joints are cut, so tenons, mortises, haunches, fastener recesses and every output follow. An
exception that the current rules make impossible stays at the rule and is *blocked* (kept, reported with the reason);
one whose part the rules took away is an *orphan* (kept, applies again when the part comes back). Pure Python.
"""
from dataclasses import replace
import re
from typing import Any, Callable

from mobilya.domain.overrides import APPLIED, BLOCKED, ORPHAN, KeySpec, Override, OverrideState, by_role
from mobilya.i18n import tr

LEG_ROLE = re.compile(r"leg_(?:fl|fr|bl|br)|back_leg_[lr]")
APRON_ROLE = re.compile(r"apron_(?:front|back|left|right)|seat_rail_(?:front|back|left|right)")
STRETCHER_ROLE = re.compile(r"stretcher_(?:front|back|left|right|middle)")
SLAT_ROLE = re.compile(r"shelf_\d+|back_slat_\d+|back_rail_\d+")
MAX_LENGTH_OFFSET = 30.0          # a leg made this much longer or shorter at most (levelling, not redesign)
FOOT_CLEARANCE = 20.0             # wood left below the lowest joint of a leg made shorter
RAIL_GAP = 40.0                   # a stretcher stays this far below the aprons (as the rule)

SPECIES_KEY = KeySpec("species", "text")
LEG_KEYS = {"length_offset": KeySpec("length_offset", "length", low=-MAX_LENGTH_OFFSET, high=MAX_LENGTH_OFFSET)}
RAIL_KEYS = {"height": KeySpec("height", "length", low=10, high=400),
             "thickness": KeySpec("thickness", "length", low=6, high=100)}
STRETCHER_KEYS = {**RAIL_KEYS, "elevation": KeySpec("elevation", "length", low=0, high=3000),
                  "deleted": KeySpec("deleted", "flag")}
SLAT_KEYS = {"deleted": KeySpec("deleted", "flag")}
GEOMETRY_KEYS = ("length_offset", "height", "thickness", "elevation", "deleted")


def solid_override_keys(role: str) -> dict[str, KeySpec]:
    """The exception keys a part takes, by its role (a role's pattern never changes with the rules)."""
    keys = {"species": SPECIES_KEY}
    if LEG_ROLE.fullmatch(role):
        keys.update(LEG_KEYS)
    elif APRON_ROLE.fullmatch(role):
        keys.update(RAIL_KEYS)
    elif STRETCHER_ROLE.fullmatch(role):
        keys.update(STRETCHER_KEYS)
    elif SLAT_ROLE.fullmatch(role):
        keys.update(SLAT_KEYS)
    return keys


# ------------------------------------------------------------------------------------------------ applying
class Log:
    """What the builder could not apply, with the reason (kept with the assembly)."""

    def __init__(self) -> None:
        self.blocked: dict[tuple[str, str], str] = {}

    def block(self, role: str, key: str, reason: str) -> None:
        self.blocked.setdefault((role, key), reason)

    def items(self) -> tuple:
        return tuple(sorted(self.blocked.items()))


def _outer_low(rail: Any) -> bool:
    """Whether the rail's outer face is its low side across (front and left rails)."""
    return rail.role.endswith(("_front", "_left"))


def _resized(rail: Any, key: str, value: float, centred: bool) -> Any:
    if key == "thickness":
        a0, a1 = rail.across_range
        if centred:
            middle = (a0 + a1) / 2
            return replace(rail, across_range=(middle - value / 2, middle + value / 2))
        return replace(rail, across_range=(a0, a0 + value) if _outer_low(rail) else (a1 - value, a1))
    h0, h1 = rail.height_range
    if key == "height":
        if rail.group in ("apron", "rail"):
            return replace(rail, height_range=(h1 - value, h1))          # flush with the top of the legs
        return replace(rail, height_range=(h0, h0 + value))              # grows up from its underside
    return replace(rail, height_range=(value, value + (h1 - h0)))        # elevation of a stretcher


def adjusted_rails(spec: Any, rails: list, rules: dict[str, Any], log: Log,
                   builds: Callable[[list], str | None]) -> list:
    """The rails with the exceptions of rails and stretchers applied; ``rules`` holds the limits of this kind
    (see ``model._rail_rules``); ``builds(rails)`` returns why the joints cannot be made (None: they can)."""
    table = by_role(spec.overrides)
    if not any(role in table for role in (r.role for r in rails)):
        return rails
    result = list(rails)
    by_name = {r.role: r for r in result}
    layout = rules["layout"]
    for role in sorted(by_name, key=lambda r: (not APRON_ROLE.fullmatch(r), r)):   # aprons first, then stretchers
        own = table.get(role, {})
        for key in ("thickness", "height", "elevation"):
            if key not in own:
                continue
            rail = by_name[role]
            reason = _rail_reason(rail, key, own[key], rules, layout, result)
            if reason:
                log.block(role, key, reason)
                continue
            changed = _resized(rail, key, float(own[key]), rules["centred"](rail))
            trial = [changed if r.role == role else r for r in result]
            reason = _clearance(trial, rules) or builds(trial)
            if reason:
                log.block(role, key, reason)
                continue
            result = trial
            by_name[role] = changed
    for role in sorted(by_name):
        if table.get(role, {}).get("deleted") is not True:
            continue
        reason = _deletion_reason(by_name[role], rules, layout, result)
        trial = [r for r in result if r.role != role]
        if not reason:
            reason = builds(trial)
        if reason:
            log.block(role, "deleted", reason)
            continue
        result = trial
    return result


def _rail_reason(rail: Any, key: str, value: float, rules: dict[str, Any], layout: str, rails: list) -> str:
    """Why this setting cannot be made on this rail now ("" when it can)."""
    if rail.group == "stretcher":
        if rules.get("shelf") and key in ("height", "elevation"):
            return tr("The shelf rails carry the slats at the shelf height; change the shelf height instead.")
        if layout == "h" and key in ("height", "elevation", "thickness"):
            return tr("The middle stretcher of an H is tenoned into both side stretchers; they keep its height "
                      "and thickness.")
        if key == "elevation" and value < 20:
            return tr("A stretcher must be at least 20 mm above the floor.")
        zone = rules.get("zone")
        if zone and key in ("elevation", "height"):
            h0, h1 = rail.height_range
            low, high = (value, value + h1 - h0) if key == "elevation" else (h0, h0 + value)
            if low < zone[0] - 1e-9 or high > zone[1] + 1e-9:
                return tr("The stretcher must stay between {low} and {high} mm above the floor.",
                          low=f"{zone[0]:g}", high=f"{zone[1]:g}")
        low, high = rules["stretcher_height"]
        from .joints import wedged_height
        if key == "height" and rules.get("wedged") and not wedged_height(value):
            return tr("A wedged tenon needs a higher stretcher (two kerfs and three fingers of wood).")
        if key == "height" and not low <= value <= high:
            return tr("A stretcher must be {low}–{high} mm high.", low=f"{low:g}", high=f"{high:g}")
    else:
        low, high = rules["apron_height"]
        if key == "height" and not low <= value <= high:
            return tr("This rail must be {low}–{high} mm high here.", low=f"{low:g}", high=f"{high:g}")
        if key == "height" and rules.get("bridle_limit") and value > rules["bridle_limit"]:
            return tr("A bridle this tall would split the leg; use mortise and tenon.")
    if key == "thickness":
        low = rules["fixing_thickness"] if rail.group == "apron" else 10.0
        high = rules["max_thickness"](rail)
        if not low <= value <= high:
            return tr("This rail must be {low}–{high} mm thick here (it must sit within the leg).", low=f"{low:g}",
                      high=f"{high:g}")
    return ""


def _clearance(rails: list, rules: dict[str, Any]) -> str:
    """A stretcher keeps RAIL_GAP below the aprons it shares a leg with (the rule's gap)."""
    for stretcher in rails:
        if stretcher.group != "stretcher":
            continue
        for apron in rails:
            if apron.group not in ("apron", "rail") or not set(apron.hosts) & set(stretcher.hosts):
                continue
            if stretcher.height_range[1] > apron.height_range[0] - RAIL_GAP + 1e-9:
                return tr("{stretcher} must stay at least {gap} mm below {apron}.", stretcher=stretcher.name,
                          apron=apron.name, gap=f"{RAIL_GAP:g}")
    return ""


def _deletion_reason(rail: Any, rules: dict[str, Any], layout: str, rails: list) -> str:
    if rail.group != "stretcher":
        return tr("The aprons carry the top and keep the legs square; they cannot be left out.")
    if layout == "h" and rail.role != "stretcher_middle":
        return tr("The side stretchers of an H carry the middle one; leave the middle one out instead.")
    if rules.get("shelf") and rail.role in ("stretcher_front", "stretcher_back"):
        return tr("The shelf slats rest on this rail.")
    remaining = [r for r in rails if r.group == "stretcher" and r.role != rail.role]
    for leg in rail.hosts:
        if leg.startswith(("leg", "back_leg", "post")) and not any(leg in r.hosts for r in remaining):
            return tr("Every leg keeps at least one stretcher; {leg} would have none.", leg=rules["leg_name"](leg))
    return ""


def leg_offset(spec: Any, role: str, lowest_rail: float, log: Log) -> float:
    """The length change of one leg (positive: longer, the foot below the floor line); 0 when it cannot be made."""
    value = by_role(spec.overrides).get(role, {}).get("length_offset")
    if not value:
        return 0
    if lowest_rail + value < FOOT_CLEARANCE - 1e-9:
        log.block(role, "length_offset", tr("The leg would end {gap} mm below its lowest joint; at least {minimum} mm "
                                            "of wood must stay below it.", gap=f"{max(0.0, lowest_rail + value):g}",
                                            minimum=f"{FOOT_CLEARANCE:g}"))
        return 0
    return value


def deleted_slats(spec: Any, roles: list[str], log: Log, keep: int = 1) -> set[str]:
    """Slats (shelf, back) or middle back rails left out; at least ``keep`` of the family stays."""
    table = by_role(spec.overrides)
    wanted = [role for role in roles if table.get(role, {}).get("deleted") is True]
    left = len(roles)
    result = set()
    for role in wanted:
        if left - 1 < keep:
            log.block(role, "deleted", tr("At least one of them must stay."))
            continue
        result.add(role)
        left -= 1
    return result


def with_species(spec: Any, parts: list) -> list:
    """Parts with a species of their own (the stock list, the weight, the colour and the cost follow)."""
    table = by_role(spec.overrides)
    if not table:
        return parts
    return [replace(p, species=table[p.role]["species"]) if "species" in table.get(p.role, {}) else p for p in parts]


# ------------------------------------------------------------------------------------------------ reporting
COUNTED_NAMES = (
    (re.compile(r"top_(\d+)"), "Top plank {number}"), (re.compile(r"seat_(\d+)"), "Seat plank {number}"),
    (re.compile(r"shelf_(\d+)"), "Shelf slat {number}"), (re.compile(r"back_slat_(\d+)"), "Back slat {number}"),
    (re.compile(r"back_rail_(\d+)"), "chair|Back rail {number}"),
)


def part_title(spec: Any, role: str) -> str:
    """The name of a part by its role, also when the rules have taken it away."""
    for candidate in (spec, replace(spec, overrides=())):
        for part in candidate.parts():
            if part.role == role:
                return part.name
    for pattern, text in COUNTED_NAMES:
        match = pattern.fullmatch(role)
        if match:
            return tr(text, number=int(match.group(1)))
    from .chair import CHAIR_PART_NAMES
    from .model import APRON_NAMES, LEG_NAMES, STRETCHER_PART_NAMES
    names = {**LEG_NAMES, **{f"apron_{k}": v for k, v in APRON_NAMES.items()},
             **{f"stretcher_{k}": v for k, v in STRETCHER_PART_NAMES.items()},
             **{k: v for k, v in CHAIR_PART_NAMES.items() if "{" not in v}}
    return tr(names[role]) if role in names else role


def exception_states(spec: Any) -> tuple[OverrideState, ...]:
    if not spec.overrides:
        return ()
    assembly = spec.assembly()
    blocked = dict(assembly.blocked)
    parts = {p.role for p in assembly.parts}
    rule_parts = {p.role for p in replace(spec, overrides=()).parts()}
    table = by_role(spec.overrides)
    states = []
    for override in spec.overrides:
        role, key = override.role, override.key
        present = role in rule_parts if key == "deleted" else role in parts
        if not present:
            removed = table.get(role, {}).get("deleted") is True and role in rule_parts
            states.append(OverrideState(override, ORPHAN, tr("The part is left out by another exception.") if removed
                                        else tr("This part is no longer there; the exception is kept and applies "
                                                "again when the part comes back.")))
        elif (role, key) in blocked:
            states.append(OverrideState(override, BLOCKED, blocked[(role, key)]))
        else:
            states.append(OverrideState(override, APPLIED))
    return tuple(states)


def setting_text(override: Override) -> str:
    key, value = override.key, override.value
    if key == "species":
        return tr("in {species}", species=value)
    if key == "deleted":
        return tr("left out")
    if key == "length_offset":
        if value >= 0:
            return tr("{distance} mm longer (levelling)", distance=f"{value:g}")
        return tr("{distance} mm shorter (levelling)", distance=f"{-value:g}")
    if key == "height":
        return tr("{height} mm high", height=f"{value:g}")
    if key == "thickness":
        return tr("{thickness} mm thick", thickness=f"{value:g}")
    if key == "elevation":
        return tr("underside {height} mm above the floor", height=f"{value:g}")
    return f"{key} = {value}"


def describe(spec: Any, override: Override) -> str:
    return f"{part_title(spec, override.role)}: {setting_text(override)}"


def exception_notes(spec: Any) -> list[str]:
    """For the drawing sheet and the report: what is made differently from the rule, and what is not applied."""
    states = exception_states(spec)
    if not states:
        return []
    notes = []
    applied = [describe(spec, s.override) for s in states if s.state == APPLIED]
    if applied:
        notes.append(tr("Made differently from the rule: {items}.", items="; ".join(applied)))
    for state in states:
        if state.state != APPLIED:
            notes.append("⚠ " + tr("Exception not applied: {item} — {reason}", item=describe(spec, state.override),
                                   reason=state.reason))
    return notes


__all__ = ["APPLIED", "BLOCKED", "ORPHAN", "Log", "adjusted_rails", "describe", "exception_notes",
           "exception_states", "leg_offset", "part_title", "setting_text", "solid_override_keys", "with_species"]
