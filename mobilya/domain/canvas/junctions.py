"""The canvas's smart junctions (Freeniture Tuvali): the handles a selection offers and what dragging one does.
Pure Python: no FreeCAD, no Qt.

A handle stands on the design, never on a screen point or a FreeCAD face: a **side** of a space on the outside of the
furniture (``grow``), the **end** of a line where it meets the outside (``end``: a shelf's end at the side, an
upright's top), the **middle** of a line (``branch``). Only the selection's handles are offered:

* a space: the sides it can grow an arm out of (left, right, up);
* a line: its ends on the outside and its middle;
* a panel: the sides of the spaces along it that are on the outside.

Dragging one is solved here into an ``Outcome``: the design as it would be (the preview), what it does in words, why
it is refused, and the command the release sends (one Undo step). Where the drag can mean two things the release asks
(``choices``): which space an end grows (above or below a shelf), lengthen an arm or grow a new section beyond it.
The same few operations make every shape: ``grow`` (an arm, L, T, C, U, steps), ``move`` (lengthen or shorten an arm),
``split`` (a branch out of a line).
"""
from dataclasses import dataclass, field
from typing import Any

from mobilya.i18n import tr
from .design import (
    GROW_SIDES, MIN_SPACE, VOID, Design, Layout, grow, layout, move, neighbours, outside, rect, resize,
    side_dividers, split, under_top,
)

SIDE_WORDS = {"left": "to the left", "right": "to the right", "top": "up", "bottom": "down"}


@dataclass(frozen=True)
class Handle:
    kind: str                   # grow | end | branch
    item: str                   # the space (grow) or the line (end, branch)
    side: str                   # grow: the side · end: "low" or "high" · branch: ""
    point: tuple                # (x, z) mm where it is drawn
    out: str = ""               # grow, end: the side it pulls out to


@dataclass
class Outcome:
    design: Design | None = None                    # the preview; None when refused
    words: str = ""
    problem: str = ""
    command: tuple | None = None                    # (name, arguments) the release sends
    choices: list = field(default_factory=list)     # [(key, text)] the release asks first
    new: set = field(default_factory=set)           # the spaces the preview adds


def _middle(box: tuple, side: str) -> tuple[float, float]:
    x0, x1, z0, z1 = box
    return {"left": (x0, (z0 + z1) / 2), "right": (x1, (z0 + z1) / 2), "top": ((x0 + x1) / 2, z1),
            "bottom": ((x0 + x1) / 2, z0)}[side]


def _end_point(design: Design, solved: Layout, divider_id: str, end: str) -> tuple[float, float]:
    """Where a line ends on the boundary of the space it splits (its outer bounds, where the panels stand)."""
    divider = design.divider(divider_id)
    at = solved.lines[divider_id].at.value
    bounds = solved.regions[divider.space].outer
    index = 0 if end == "low" else 1
    return (at, bounds[2][index].value) if divider.axis == "x" else (bounds[0][index].value, at)


def end_spaces(design: Design, solved: Layout, divider_id: str, end: str) -> tuple[str, list[str]]:
    """(the side the end pulls out to, the spaces on both sides of the line there that can grow that way)."""
    divider = design.divider(divider_id)
    at = _end_point(design, solved, divider_id, end)
    if divider.axis == "x":
        if end == "low":
            return "", []                        # nothing grows under the floor
        out = "top"
    else:
        out = "left" if end == "low" else "right"
    found = []
    for leaf in design.occupied():
        x0, x1, z0, z1 = rect(solved, leaf.id)
        touches = (abs((z1 if out == "top" else 0) - at[1]) < 1e-6 and x0 - 1e-6 <= at[0] <= x1 + 1e-6) \
            if out == "top" else (abs((x0 if out == "left" else x1) - at[0]) < 1e-6
                                  and z0 - 1e-6 <= at[1] <= z1 + 1e-6)
        if touches and outside(design, solved, leaf.id, out):
            found.append(leaf.id)
    return out, found


def handles(design: Design, solved: Layout, selection: tuple[str, str]) -> list[Handle]:
    """The handles the selection offers (none for nothing selected: the drawing stays calm)."""
    kind, item = selection
    found: list[Handle] = []
    if kind == "space" and item in solved.regions and not design.space(item).divider \
            and design.space(item).function != VOID:
        box = rect(solved, item)
        floor = rect(solved, design.root)[2]
        for side in GROW_SIDES:
            if side == "bottom" and box[2] <= floor + 1e-6:
                continue                            # on the floor: nothing grows under it
            if side == "top" and under_top(design, item):
                continue                            # under a slope: it slopes, it does not grow up
            if outside(design, solved, item, side):
                found.append(Handle("grow", item, side, _middle(box, side), side))
    elif kind == "divider" and item in solved.lines:
        divider, line = design.divider(item), solved.lines[item]
        for end in ("low", "high"):
            out, spaces = end_spaces(design, solved, item, end)
            if spaces:
                found.append(Handle("end", item, end, _end_point(design, solved, item, end), out))
        axis = 2 if divider.axis == "x" else 0
        middle = (line.span[axis][0].value + line.span[axis][1].value) / 2
        found.append(Handle("branch", item, "", (line.at.value, middle) if divider.axis == "x"
                            else (middle, line.at.value)))
    elif kind == "panel" and ":" in item:
        owner, side = item.split(":")
        if side in GROW_SIDES:
            inside = [s.id for s in design.occupied() if (design.in_body(s.id) if owner == "outer" else s.id == owner)]
            for space in inside:
                if outside(design, solved, space, side) and _on_side(solved, space, owner, side):
                    found.append(Handle("grow", space, side, _middle(rect(solved, space), side), side))
    return found


def _on_side(solved: Layout, space: str, owner: str, side: str) -> bool:
    """Whether a space lies along the panel's side (the body's outer panel: along the body's boundary)."""
    box, whole = rect(solved, space), rect(solved, "S1" if owner == "outer" else owner)
    index = {"left": 0, "right": 1, "bottom": 2, "top": 3}[side]
    return abs(box[index] - whole[index]) < 1e-6


def _edge(solved: Layout, space: str, side: str) -> float:
    x0, x1, z0, z1 = rect(solved, space)
    return {"left": x0, "right": x1, "top": z1, "bottom": z0}[side]


def snapped(design: Design, solved: Layout, value: float, axis: int, reach: float) -> float:
    """A coordinate pulled to the nearest edge of a space within ``reach`` mm (arms ending in line)."""
    edges = set()
    for leaf in design.leaves():
        x0, x1, z0, z1 = rect(solved, leaf.id)
        edges.update((x0, x1) if axis == 0 else (z0, z1))
    near = min(edges, key=lambda e: abs(e - value), default=value)
    return near if abs(near - value) <= reach else value


def drag(design: Design, handle: Handle, x: float, z: float, choice: str = "", typed: float | None = None,
         reach: float = 0.0) -> Outcome:
    """What dragging a handle to (x, z) mm does (``typed``: a size typed while dragging; ``choice``: the answer to
    the outcome's question, given on release)."""
    solved = layout(design)
    try:
        if handle.kind == "branch":
            return _branch(design, solved, handle, x, z)
        return _grow(design, solved, handle, x, z, choice, typed, reach)
    except ValueError as exc:
        return Outcome(problem=str(exc))


def _grow(design: Design, solved: Layout, handle: Handle, x: float, z: float, choice: str, typed: float | None,
          reach: float) -> Outcome:
    out = handle.out
    spaces = [handle.item] if handle.kind == "grow" else end_spaces(design, solved, handle.item, handle.side)[1]
    if not spaces:
        return Outcome(problem=tr("Nothing here can grow out of the furniture."))
    choices: list[tuple[str, str]] = []
    space = choice if choice in spaces else spaces[0]
    if len(spaces) > 1 and choice not in spaces:
        choices = [(s, tr("Grow {space} {way}", space=s, way=tr(SIDE_WORDS[out]))) for s in spaces]
    back = out in ("left", "bottom")             # it pulls towards smaller coordinates
    line = side_dividers(design, space).get(out, "")
    edge = _edge(solved, space, out)
    if line and design.divider(line).kind == "shared":     # measured from the outer face of the panel there
        edge += (-1 if back else 1) * design.divider(line).thickness / 2
    axis = 0 if out in ("left", "right") else 2
    at = snapped(design, solved, x if axis == 0 else z, axis, reach)
    size = float(round(typed)) if typed is not None else float(round(edge - at if back else at - edge))
    arm = not design.in_body(space)
    beyond = [n for n in neighbours(design, solved, space, out)]
    lengthen = arm and (not line or all(design.space(n).function == VOID for n in beyond)) and \
        (bool(line) or not back)
    if arm and lengthen and not choices and choice not in ("new", "lengthen"):
        choices = [("lengthen", tr("Lengthen {space}", space=space)),
                   ("new", tr("A new section beyond {space}", space=space))]
    if size < 0:                                # inward: only an arm gets shorter
        if not (arm and lengthen):
            return Outcome(problem=tr("Shorten an arm from its end; stretch the boundary with Shift."))
        return _lengthen(design, solved, space, out, line, size)
    if size < MIN_SPACE:
        return Outcome(words=tr("Pull further out: an arm is at least {size} mm.", size=f"{MIN_SPACE:g}"))
    if arm and lengthen and choice != "new":
        outcome = _lengthen(design, solved, space, out, line, size)
        outcome.choices = choices if choice != "lengthen" else []
        return outcome
    grown = grow(design, space, out, size)
    new = {s.id for s in grown.occupied()} - {s.id for s in design.occupied()}
    return Outcome(grown, tr("New section {way}: {size} mm", way=tr(SIDE_WORDS[out]), size=f"{size:g}"), "",
                   ("canvas_grow", {"space": space, "side": out, "size": size}),
                   choices if choice not in [c for c, _ in choices] else [], new)


def _lengthen(design: Design, solved: Layout, space: str, out: str, line: str, size: float) -> Outcome:
    """An arm longer (or shorter, ``size`` < 0): its far line moves, or the bounding box grows at its edge."""
    words = tr("{space} {size} mm longer", space=space, size=f"{size:g}") if size >= 0 else \
        tr("{space} {size} mm shorter", space=space, size=f"{-size:g}")
    if line:
        divider = design.divider(line)
        region = solved.regions[divider.space]
        axis = 0 if divider.axis == "x" else 2
        low, high = (v.value for v in region.outer[axis])
        at = solved.lines[line].at.value + (-size if out in ("left", "bottom") else size)
        rule, value = ("from_high", high - at) if divider.rule == "from_high" else ("from_low", at - low)
        changed = move(design, line, round(value, 3), rule)
        return Outcome(changed, words, "", ("canvas_move", {"divider": line, "value": round(value, 3), "rule": rule}))
    width = design.width + (size if out == "right" else 0.0)
    height = design.height + (size if out == "top" else 0.0)
    changed = resize(design, width, height)
    return Outcome(changed, words, "", ("canvas_resize", {"size": {"width": width, "height": height}}))


def _branch(design: Design, solved: Layout, handle: Handle, x: float, z: float) -> Outcome:
    """A new panel out of a line's middle into the space beside it, where the mouse is (a shelf out of an upright,
    an upright out of a shelf)."""
    divider = design.divider(handle.item)
    at = solved.lines[handle.item].at.value
    across = "z" if divider.axis == "x" else "x"
    mouse_side = x if divider.axis == "x" else z
    for leaf in design.occupied():
        x0, x1, z0, z1 = rect(solved, leaf.id)
        if not (x0 <= x <= x1 and z0 <= z <= z1):
            continue
        near = (x1 if mouse_side < at else x0) if divider.axis == "x" else (z1 if mouse_side < at else z0)
        if abs(near - at) > 1e-6:
            continue
        low = z0 if across == "z" else x0
        value = float(round((z if across == "z" else x) - low))
        changed = split(design, leaf.id, across, "from_low", value, "shared", divider.thickness)
        new = {s.id for s in changed.occupied()} - {s.id for s in design.occupied()}
        return Outcome(changed, tr("A panel out of {divider} into {space}, {value} mm from its {side}",
                                   divider=handle.item, space=leaf.id, value=f"{value:g}",
                                   side=tr("bottom") if across == "z" else tr("left")), "",
                       ("canvas_split", {"space": leaf.id, "axis": across, "rule": "from_low", "value": value,
                                         "kind": "shared", "thickness": divider.thickness}), [], new)
    return Outcome(problem=tr("Drag into a space beside the line to branch a panel out of it."))


__all__ = ["Handle", "Outcome", "drag", "end_spaces", "handles", "snapped"]
