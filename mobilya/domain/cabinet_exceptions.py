"""How a cabinet's exceptions stand (stage O1): applied, orphaned or blocked, and how to say them in words.

The cabinet applies its exceptions itself (``Cabinet.parts``, ``Cabinet.door_leaves``, the drilling plan); this module
reports on them for the lists, the notes, the checks and the editors. Pure Python, no FreeCAD, no Qt.
"""
from dataclasses import replace
from functools import lru_cache
import re

from mobilya.i18n import language, tr
from .cabinet import DOOR_KEYS, HANDLE_KEYS, LEAF_KEYS, SHELF_KEYS, SHELF_STEP, Cabinet
from .drilling import door_hinge_problems, flip_problems, handle_problems, unmatched_hole_changes
from .overrides import APPLIED, BLOCKED, ORPHAN, Override, OverrideState

ROLE_NAMES = (
    (re.compile(r"shelf_b(\d)_(\d+)"), lambda b, n: _bay(tr("Shelf {number}", number=int(n)), b)),
    (re.compile(r"shelf_(\d+)"), lambda n: tr("Shelf {number}", number=int(n))),
    (re.compile(r"door_b(\d)_(\d+)"), lambda b, n: _bay(tr("Door {number}", number=int(n)), b)),
    (re.compile(r"door_(\d+)"), lambda n: tr("Door {number}", number=int(n))),
    (re.compile(r"drawer_b(\d)_(\d+)_face"), lambda b, n: _bay(tr("Drawer {number} front", number=int(n)), b)),
    (re.compile(r"drawer_(\d+)_face"), lambda n: tr("Drawer {number} front", number=int(n))),
)


def _bay(text: str, bay: str) -> str:
    return f"{text} ({tr('Bay {number}', number=int(bay))})"


def part_title(cabinet: Cabinet, role: str) -> str:
    """The name of a part (or door) by its role, also when the rules have taken it away."""
    for leaf in cabinet.rule_leaves():
        if leaf.role == role:
            return leaf.title
    for spec in (cabinet, rule_cabinet(cabinet)):
        for part in spec.parts():
            if part.role == role:
                return part.display_name
    for pattern, name in ROLE_NAMES:
        match = pattern.fullmatch(role)
        if match:
            return name(*match.groups())
    return role


def exception_states(cabinet: Cabinet, elevation: float = 0.0) -> tuple[OverrideState, ...]:
    """Every exception of the cabinet with its state and, for orphans and blocked ones, the reason.

    `elevation` is the cabinet's bottom above the floor: the rule's door handle height depends on it. November 2026:
    worked out once per cabinet, elevation and language (a change checks the same cabinet several times)."""
    if not cabinet.overrides:
        return ()
    return _cached_states(cabinet, float(elevation), language())


@lru_cache(maxsize=512)
def _cached_states(cabinet: Cabinet, elevation: float, _language: str) -> tuple[OverrideState, ...]:
    # The language is part of the key: the reasons are translated.
    blocked = cabinet.blocked_exceptions()
    blocked.update(handle_problems(cabinet, elevation))
    blocked.update(flip_problems(cabinet))
    blocked.update(door_hinge_problems(cabinet))
    blocked.update(hole_change_problems(cabinet, elevation))
    parts = {p.role for p in cabinet.parts()}
    leaves = {leaf.role: leaf for leaf in cabinet.door_leaves()}
    rule_leaves = {leaf.role for leaf in cabinet.rule_leaves()}
    rule_parts = {p.role for p in rule_cabinet(cabinet).parts()}
    table = cabinet.overrides_by_role()
    states = []
    for override in cabinet.overrides:
        role, key = override.role, override.key
        if key == "deleted":
            present = role in rule_parts or role in rule_leaves
        elif key in LEAF_KEYS:
            present = role in leaves
        elif key in HANDLE_KEYS:
            present = role in leaves or role in parts
        elif key in SHELF_KEYS:
            present = role in parts
        else:                           # material, edge bands, grain of one board (or of a whole framed door)
            present = role in parts or (key == "material" and role in leaves and leaves[role].framed)
        if not present:
            removed = table.get(role, {}).get("deleted") is True and (role in rule_parts or role in rule_leaves)
            states.append(OverrideState(override, ORPHAN, tr("The part is left out by another exception.") if removed
                                        else tr("This part is no longer there; the exception is kept and applies "
                                                "again when the part comes back.")))
        elif (role, key) in blocked:
            states.append(OverrideState(override, BLOCKED, blocked[(role, key)]))
        else:
            states.append(OverrideState(override, APPLIED))
    return tuple(states)


def hole_change_problems(cabinet: Cabinet, elevation: float = 0.0) -> dict[tuple[str, str], str]:
    """November 2026: a part whose changed holes the rules no longer make (the cabinet changed since)."""
    return {(role, "holes"): tr("{count} changed holes are no longer made by the rules (the cabinet changed); the "
                                "others are applied. The next change of this part's holes drops them.",
                                count=len(changes)) for role, changes in unmatched_hole_changes(cabinet, elevation).items()}


def rule_cabinet(cabinet: Cabinet) -> Cabinet:
    """The same cabinet without its exceptions (what the rules alone make); November 2026: made once per cabinet."""
    return _rule_cabinet(cabinet) if cabinet.overrides else cabinet


@lru_cache(maxsize=256)
def _rule_cabinet(cabinet: Cabinet) -> Cabinet:
    return replace(cabinet, overrides=())


def setting_text(cabinet: Cabinet, override: Override) -> str:
    """What the exception changes, in words: "2 holes up (height 856 mm)", "Hinges on the right"."""
    key, value = override.key, override.value
    if key == "material":
        return tr("material {material}", material=value)
    if key == "band_long":
        return tr("edge bands on the long edges: {count}", count=value)
    if key == "band_short":
        return tr("edge bands on the short edges: {count}", count=value)
    if key == "band":
        return tr("edge band {code}", code=value)
    if key == "band_x_end":
        return tr("the single edge band on the right end") if value == "max" else             tr("the single edge band on the left end")
    if key == "band_z_end":
        return tr("the single edge band on the top edge") if value == "max" else             tr("the single edge band on the bottom edge")
    if key == "name":
        return tr("named {name}", name=value)
    if key == "band_thickness":
        return tr("edge band thickness {thickness} mm", thickness=f"{value:g}")
    if key == "thickness":                  # November 2026: a board of its own thickness
        return tr("{thickness} mm thick", thickness=f"{value:g}")
    if key == "grain":
        return {"length": tr("grain along the length"), "width": tr("grain along the width"),
                "none": tr("no grain direction")}[value]
    if key == "deleted":
        return tr("left out")
    if key == "support":
        from .cabinet import shelf_support_name
        return shelf_support_name(value)
    if key == "rows":
        if value >= 0:
            return tr("{distance} mm higher on its pin row ({count} × 32 mm)", distance=f"{value * SHELF_STEP:g}",
                      count=value)
        return tr("{distance} mm lower on its pin row ({count} × 32 mm)", distance=f"{-value * SHELF_STEP:g}",
                  count=-value)
    if key == "height":
        return tr("underside at {height} mm", height=f"{value:g}")
    if key == "hinge_side":
        return hinge_side_text(value)
    if key == "fit":
        return door_fit_text(value)
    if key == "handle":
        return {"bar": tr("Bar handle"), "knob": tr("Knob"), "none": tr("no handle")}[value]
    if key == "handle_offset":
        if value >= 0:
            return tr("handle {distance} mm higher", distance=f"{value:g}")
        return tr("handle {distance} mm lower", distance=f"{-value:g}")
    if key == "handle_align":
        return handle_position_text(value)
    if key == "handle_spacing":
        return tr("handle hole spacing {spacing} mm", spacing=f"{value:g}")
    if key == "handle_edge":
        return tr("handle {distance} mm from the opening edge", distance=f"{value:g}")
    if key == "handle_end":
        return tr("handle {distance} mm from the top or bottom edge", distance=f"{value:g}")
    if key == "style":
        return {"slab": tr("Flat (slab)"), "framed": tr("Framed (shaker)"),
                "glass": tr("Glass door (framed, with a glass pane)")}[value]
    if key == "mount":
        return top_mount_text(value)
    if key == "hinges":
        return tr("{count} hinges", count=value)
    if key == "inset":
        return tr("{distance} mm in from the front", distance=f"{value:g}")
    if key == "front":
        return gap_front_text(value)
    if key == "depth":
        return tr("{depth} mm deep (slide length)", depth=f"{value:g}")
    if key == "bottom":
        return drawer_bottom_text(value)
    if key == "shelves":
        return tr("the shelves beside it follow it") if value else tr("the shelves beside it keep their own inset")
    if key == "frame":
        return tr("{frame} mm stiles and rails", frame=f"{value:g}")
    if key == "ops":
        from .operations import describe as describe_operation, parse_operations
        names = dict(operation_names(cabinet, override.role))
        try:
            return "; ".join(describe_operation(op, names) for op in parse_operations(value))
        except ValueError:
            return str(value)
    if key == "shape":                  # November 2026: a board's own shape
        from .board_shape import describe as describe_shape, parse_shape
        names = dict(operation_names(cabinet, override.role))
        try:
            return "; ".join(describe_shape(feature, names) for feature in parse_shape(value))
        except ValueError:
            return str(value)
    if key == "joint":
        return frame_joint_text(value)
    if key == "holes":
        return hole_changes_text(value)
    if key == "design":
        from .formniture_link import design_name
        return tr("Formniture design: {name}", name=design_name(value))
    return f"{key} = {value}"


def hole_changes_text(value: str) -> str:
    """The changed holes of a part in words: "2 holes changed, 1 left out"."""
    from .hole_changes import parse_changes
    try:
        changes = parse_changes(value)
    except ValueError:
        return str(value)
    off = sum(1 for change in changes if change.off)
    words = []
    if len(changes) - off:
        words.append(tr("{count} rule holes changed", count=len(changes) - off))
    if off:
        words.append(tr("{count} rule holes left out", count=off))
    return ", ".join(words)


def operation_names(cabinet: Cabinet, role: str) -> tuple[tuple[str, str], ...]:
    """(code, words) of a board's faces and edges for its operations: ("A", "Left face (outer)"), ("L1", "Front
    edge"), …; the codes alone for a part that is not there."""
    from .drilling import face_name
    from .operations import EDGES, FACES, face_code
    part = next((p for p in cabinet.parts() if p.role == role), None)
    if part is None:
        return tuple((code, code) for code in FACES + EDGES)
    return tuple((code, face_name(cabinet, part, face_code(part.size, part.thickness_axis, code)))
                 for code in FACES + EDGES)


def hinge_side_text(value: str) -> str:
    return {"left": tr("Hinges on the left"), "right": tr("Hinges on the right"),
            "top": tr("Hinges at the top (flap up)"), "bottom": tr("Hinges at the bottom (flap down)")}.get(value, value)


def handle_position_text(value: str) -> str:
    return {"auto": tr("where the rule puts it"), "top": tr("handle at the top"), "centre": tr("handle in the centre"),
            "bottom": tr("handle at the bottom")}.get(value, value)


def door_fit_text(value: str) -> str:
    return tr("Inside the opening (inset)") if value == "inset" else tr("Over the carcass edges")


def frame_joint_text(value: str) -> str:
    return tr("Mitred (45°)") if value == "mitre" else tr("Butt (rails between the stiles, on dowels)")


def gap_front_text(value: str) -> str:
    return tr("Over the carcass edges") if value == "overlay" else tr("Inside the opening")


def drawer_bottom_text(value: str) -> str:
    return {"nailed": tr("Nailed under the walls"), "groove": tr("In a groove of the walls"),
            "rabbet": tr("In a rabbet of the walls")}.get(value, value)


def top_mount_text(value: str) -> str:
    return {"over": tr("Over the sides"), "over_left": tr("Over the left side only"),
            "over_right": tr("Over the right side only")}.get(value, tr("Between the sides"))


def describe(cabinet: Cabinet, override: Override) -> str:
    """One line for lists and notes: "Shelf 3 (Bay 1): left out"."""
    return f"{part_title(cabinet, override.role)}: {setting_text(cabinet, override)}"


def exception_notes(cabinet: Cabinet, elevation: float = 0.0) -> list[str]:
    """For the drilling notes and the report: what is made differently from the rule, and what is not applied."""
    states = exception_states(cabinet, elevation)
    if not states:
        return []
    notes = []
    applied = [describe(cabinet, s.override) for s in states if s.state == APPLIED]
    if applied:
        notes.append(tr("Made differently from the rule: {items}.", items="; ".join(applied)))
    for state in states:
        if state.state != APPLIED:
            notes.append("⚠ " + tr("Exception not applied: {item} — {reason}", item=describe(cabinet, state.override),
                                   reason=state.reason))
    return notes


__all__ = ["DOOR_KEYS", "describe", "door_fit_text", "drawer_bottom_text", "frame_joint_text", "handle_position_text",
           "hinge_side_text",
           "operation_names", "gap_front_text", "top_mount_text", "exception_notes", "exception_states", "part_title", "rule_cabinet",
           "setting_text"]
