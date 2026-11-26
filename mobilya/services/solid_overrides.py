"""Per-part exceptions of solid-wood pieces as a service (stage D+): what a part offers, setting and resetting.

The same API as ``mobilya.services.overrides`` (cabinets, stage O1), so the command layer, the panel and a later
"click to adjust" editor treat both alike: ``editable_parts``, ``part_kind``, ``adjustable``, ``change`` (several at
once, all or nothing), ``set_value``, ``reset``, ``exceptions``, ``orphans``, ``summary``. Every function takes a
``SolidFurniture`` and returns data or a new ``SolidFurniture``; ``cad.solid.pieces.change_parts`` builds the result
in one FreeCAD transaction. Pure Python.
"""
from dataclasses import replace
import math
from typing import Any, Iterable

from mobilya.domain.overrides import APPLIED, ORPHAN, Adjustable, replaced
from mobilya.domain.solid import exceptions as ex
from mobilya.domain.solid.checks import joint_issues
from mobilya.domain.solid.model import SolidFurniture, SolidPart
from mobilya.i18n import tr
from .overrides import ExceptionRow, PartInfo

__all__ = ["adjustable", "change", "editable_parts", "exceptions", "orphans", "part_kind", "reset", "set_value",
           "summary"]
KIND_OF_GROUP = {"leg": "leg", "apron": "rail", "rail": "rail", "stretcher": "stretcher", "shelf": "slat",
                 "top": "plank", "seat": "plank"}


def _part(spec: SolidFurniture, role: str) -> SolidPart | None:
    return next((p for p in spec.parts() if p.role == role), None)


def part_kind(spec: SolidFurniture, role: str) -> str | None:
    """leg, rail (apron, seat rail), stretcher, slat (shelf or back slat, middle back rail), plank or part."""
    part = _part(spec, role)
    if part is None:
        return None
    if ex.SLAT_ROLE.fullmatch(role):
        return "slat"
    if ex.LEG_ROLE.fullmatch(role):
        return "leg"
    if ex.APRON_ROLE.fullmatch(role):
        return "rail"
    if ex.STRETCHER_ROLE.fullmatch(role):
        return "stretcher"
    return KIND_OF_GROUP.get(part.group, "part")


def editable_parts(spec: SolidFurniture) -> list[PartInfo]:
    return [PartInfo(p.role, p.name, part_kind(spec, p.role) or "part", p.group) for p in spec.parts()]


def _without_own(spec: SolidFurniture, role: str) -> SolidFurniture:
    kept = tuple(o for o in spec.overrides if o.role != role)
    return replace(spec, overrides=kept) if len(kept) != len(spec.overrides) else spec


def _values(spec: SolidFurniture, role: str) -> dict[str, Any]:
    part = _part(spec, role)
    if part is None:
        return {}
    values: dict[str, Any] = {"species": part.species or spec.species}
    keys = ex.solid_override_keys(role)
    low, _ = part.bounds()
    if "length_offset" in keys:
        values["length_offset"] = round(-low[2], 1) + 0.0
    if "height" in keys:
        values["height"] = round(part.blank[1], 1)
        values["thickness"] = round(part.blank[2], 1)
    if "elevation" in keys:
        values["elevation"] = round(part.body[0].bounds()[0][2], 1)
    if "deleted" in keys:
        values["deleted"] = False
    return values


def _rules(spec: SolidFurniture) -> dict[str, Any]:
    if spec.kind == "trestle":
        from mobilya.domain.solid.trestle import member_rules
        return member_rules(spec)
    if spec.is_chair:
        from mobilya.domain.solid.chair import _chair_rules
        return _chair_rules(spec)
    from mobilya.domain.solid.model import _rail_rules
    return _rail_rules(spec)


def _inside(low: float, high: float) -> dict[str, float]:
    return {"minimum": math.ceil(low * 10 - 1e-6) / 10, "maximum": math.floor(high * 10 + 1e-6) / 10}


def _ranges(spec: SolidFurniture, role: str, key: str) -> dict[str, Any]:
    """Guidance for an editor (``change`` checks everything again)."""
    part = _part(spec, role)
    if part is None:
        return {}
    rules = _rules(spec)
    others = [p for p in spec.parts() if p.role != role]
    if key == "length_offset":
        joints = [j for j in spec.joints() if j.host == role]
        lowest = min((min(c.bounds()[0][2] for c in [j.mortise] if c is not None) for j in joints if j.mortise),
                     default=ex.MAX_LENGTH_OFFSET + ex.FOOT_CLEARANCE)
        return {**_inside(-min(ex.MAX_LENGTH_OFFSET, max(0.0, lowest - ex.FOOT_CLEARANCE)), ex.MAX_LENGTH_OFFSET),
                "step": 1.0, "note": tr("+ longer, − shorter: for a floor that is not level. The top stays level.")}
    if key == "thickness":
        low = rules["fixing_thickness"] if part.group == "apron" else 10.0
        return {**_inside(low, rules["max_thickness"](part)), "step": 1.0}
    hosts = {j.host for j in spec.joints() if j.rail == role}
    if part.group == "stretcher":
        top_rails = [p for p in others if p.group in ("apron", "rail")
                     and hosts & {j.host for j in spec.joints() if j.rail == p.role}]
        ceiling = min((p.body[0].bounds()[0][2] for p in top_rails), default=math.inf) - ex.RAIL_GAP
        if rules.get("zone"):               # a trestle's stretcher: between the feet and the bearers
            ceiling = min(ceiling, rules["zone"][1])
        bottom = part.body[0].bounds()[0][2]
        low, high = rules["stretcher_height"]
        if key == "height":
            return {**_inside(low, min(high, ceiling - bottom)), "step": 5.0}
        floor = rules["zone"][0] if rules.get("zone") else 20.0
        return {**_inside(floor, ceiling - part.blank[1]), "step": 5.0}
    low, high = rules["apron_height"]
    if rules.get("bridle_limit"):
        high = min(high, rules["bridle_limit"])
    below = [p for p in others if p.group == "stretcher" and hosts & {j.host for j in spec.joints()
                                                                       if j.rail == p.role}]
    top = part.body[0].bounds()[1][2]
    floor = max((p.body[0].bounds()[1][2] for p in below), default=-math.inf) + ex.RAIL_GAP
    return {**_inside(low, min(high, top - floor)), "step": 5.0}


def adjustable(spec: SolidFurniture, role: str) -> list[Adjustable]:
    """What one part offers, with its current and rule values and the state of its exceptions."""
    kind = part_kind(spec, role)
    if kind is None:
        return []
    current, rule = _values(spec, role), _values(_without_own(spec, role), role)
    states = {(s.override.role, s.override.key): s for s in ex.exception_states(spec)}
    own = {o.key for o in spec.overrides if o.role == role}
    keys = dict(ex.solid_override_keys(role))
    rules = _rules(spec)
    stretcher = _part(spec, role).group == "stretcher"
    if stretcher and rules["layout"] == "h":            # the H keeps its stretchers together
        keys = {k: v for k, v in keys.items() if k in ("species", "deleted")}
        if role != "stretcher_middle":
            keys.pop("deleted", None)
    if stretcher and rules.get("shelf"):                 # the shelf rails stay at the shelf height
        keys = {k: v for k, v in keys.items() if k not in ("height", "elevation")}
    items: list[Adjustable] = []

    def offer(key: str, label: str, kind_: str, **extra: Any) -> None:
        state = states.get((role, key))
        items.append(Adjustable(key, label, kind_, current=current.get(key), rule=rule.get(key), changed=key in own,
                                state=state.state if state else APPLIED, reason=state.reason if state else "",
                                **extra))
    if "deleted" in keys:
        offer("deleted", tr("Leave this part out"), "flag")
    if "length_offset" in keys:
        offer("length_offset", tr("Longer or shorter (levelling)"), "length", unit="mm",
              **_ranges(spec, role, "length_offset"))
    if "elevation" in keys:
        offer("elevation", tr("Underside above the floor"), "length", unit="mm", **_ranges(spec, role, "elevation"))
    if "height" in keys:
        offer("height", tr("Rail height"), "length", unit="mm", **_ranges(spec, role, "height"))
    if "thickness" in keys:
        offer("thickness", tr("Rail thickness"), "length", unit="mm", **_ranges(spec, role, "thickness"))
    offer("species", tr("Wood species"), "text",
          note=tr("The stock list, the weight, the colour and the cost take this wood for this part."))
    return items


# ------------------------------------------------------------------------------------------------ changes
def _stored(spec: SolidFurniture, overrides: tuple, role: str, key: str, value: Any) -> tuple:
    if value is None or (key == "deleted" and value is False):
        return replaced(overrides, role, key)
    candidate = replace(spec, overrides=overrides)
    rule = _values(_without_own(candidate, role), role).get(key)
    if rule is not None and (value == rule or (isinstance(value, (int, float)) and not isinstance(value, bool)
                                               and isinstance(rule, (int, float)) and abs(value - rule) < 0.05)):
        return replaced(overrides, role, key)
    if key == "species" and isinstance(value, str) and value.strip().casefold() == spec.species.strip().casefold():
        return replaced(overrides, role, key)
    return replaced(overrides, role, key, value)


def _restoring(spec: SolidFurniture, role: str) -> bool:
    return _part(replace(spec, overrides=()), role) is not None


def change(spec: SolidFurniture, changes: Iterable[tuple[str, str, Any]]) -> SolidFurniture:
    """The piece with these exceptions set (value) or reset (None), checked together.

    Refused with a translated reason when a part is not there, a key does not fit it, an exception cannot be applied
    now (structure, clearances, the joints), another exception would stop applying, or the joints get a new
    problem (a tenon outside its mortise, two parts sharing wood, mortises meeting, a wall too thin)."""
    changes = list(changes)
    overrides = tuple(spec.overrides)
    for role, key, value in changes:
        if value is not None:
            if part_kind(spec, role) is None and not _restoring(spec, role):
                raise ValueError(tr("{part} is not in the piece now.", part=ex.part_title(spec, role)))
            if key not in ex.solid_override_keys(role):
                raise ValueError(tr("{role}: {key} cannot be changed for this part.", role=role, key=key))
        overrides = _stored(spec, overrides, role, key, value)
    if overrides == spec.overrides:
        return spec
    candidate = replace(spec, overrides=overrides)          # the piece's own checks (values, keys)
    before = {(s.override.role, s.override.key): s for s in ex.exception_states(spec)}
    touched = {(role, key) for role, key, _ in changes}
    left_out = {s.override.role for s in ex.exception_states(candidate)
                if s.override.key == "deleted" and s.state == APPLIED}
    for state in ex.exception_states(candidate):
        slot = (state.override.role, state.override.key)
        if state.state == APPLIED or (state.state == ORPHAN and state.override.role in left_out):
            continue
        if slot in touched:
            raise ValueError(state.reason)
        if before.get(slot) is not None and before[slot].state == APPLIED:
            raise ValueError(tr("This would stop another exception: {item} — {reason}",
                                item=ex.describe(candidate, state.override), reason=state.reason))
    known = {(w.code, w.message) for w in joint_issues(spec)}
    for issue in joint_issues(candidate):
        if (issue.code, issue.message) not in known:
            raise ValueError(issue.message)
    return candidate


def set_value(spec: SolidFurniture, role: str, key: str, value: Any) -> SolidFurniture:
    return change(spec, [(role, key, value)])


def reset(spec: SolidFurniture, role: str, key: str | None = None) -> SolidFurniture:
    """Back to the rule: one setting of a part, or (key None) every exception of the part. Also removes orphans."""
    keys = [key] if key is not None else sorted({o.key for o in spec.overrides if o.role == role})
    overrides = tuple(spec.overrides)
    for name in keys:
        overrides = replaced(overrides, role, name)
    return replace(spec, overrides=overrides) if overrides != spec.overrides else spec


# ------------------------------------------------------------------------------------------------ the list
def exceptions(spec: SolidFurniture) -> list[ExceptionRow]:
    rows = []
    for state in ex.exception_states(spec):
        override = state.override
        rows.append(ExceptionRow(override.role, override.key, override.value, state.state,
                                 ex.part_title(spec, override.role), ex.setting_text(override),
                                 ex.describe(spec, override), state.reason))
    return rows


def orphans(spec: SolidFurniture) -> list[ExceptionRow]:
    return [row for row in exceptions(spec) if row.state == ORPHAN]


def summary(spec: SolidFurniture) -> str:
    rows = exceptions(spec)
    if not rows:
        return ""
    waiting = sum(1 for row in rows if row.state != APPLIED)
    if waiting:
        return tr("{count} part exceptions ({waiting} not applied)", count=len(rows), waiting=waiting)
    return tr("{count} part exceptions", count=len(rows))
