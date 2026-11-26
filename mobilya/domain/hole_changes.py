"""A rule's hole changed or left out on one part (November 2026): the ``<role>/holes=<text>`` part exception.

The drilling rules make the holes (connectors, hinges, shelf pins, handles …). A click on one of them in the 3D model
lets the user change its diameter, depth or place, or leave it out, on that part only. The change is a part exception
like the others: it is stored with the cabinet, survives every rebuild, is listed and marked, and "Back to the rule"
takes it away. The drilling plan applies it before its checks, so a moved hole that meets another one is refused with
the plan's reason (``services.overrides.change``).

A change names the rule's hole by what it is, the face it is drilled into and its centre (part-local, as the rules
make it): ``shelf_pin X+ 37/50/262 off`` leaves it out, ``minifix_housing Z- 9/34/0 diameter=20 depth=12 to=9/40/0``
changes it. When the cabinet changes so much that the hole is no longer there, the change waits (it is shown as not
applied) and the next change of the part's holes drops it. The mating hole in the other board stays as the rules make
it. Pure Python.
"""
from dataclasses import dataclass, replace
import math

from mobilya.i18n import tr

MAX_CHANGES = 64
MAX_TEXT = 6000
MATCH = 0.06                    # mm: a change names the rule's hole whose centre is this close
MAX_DIAMETER = 60.0


@dataclass(frozen=True)
class HoleChange:
    purpose: str
    face: str
    origin: tuple               # the rule's centre (part-local mm)
    off: bool = False
    diameter: float = 0.0       # 0: the rule's
    depth: float = 0.0          # 0: the rule's
    to: tuple = ()              # the new centre (part-local), (): the rule's

    def text(self) -> str:
        words = [self.purpose, self.face, _point(self.origin)]
        if self.off:
            return " ".join(words + ["off"])
        if self.diameter:
            words.append(f"diameter={_number(self.diameter)}")
        if self.depth:
            words.append(f"depth={_number(self.depth)}")
        if self.to:
            words.append(f"to={_point(self.to)}")
        return " ".join(words)

    def matches(self, hole) -> bool:
        return hole.purpose == self.purpose and hole.face == self.face and \
            math.dist(hole.origin, self.origin) <= MATCH


def _number(value: float) -> str:
    value = round(float(value), 2)
    return str(int(value)) if value.is_integer() else f"{value:g}"


def _point(values) -> str:
    return "/".join(_number(v) for v in values)


def _bad(text: str) -> ValueError:
    return ValueError(tr("A hole change cannot be read: {text}", text=text[:80]))


def _read_point(text: str, whole: str) -> tuple:
    try:
        values = tuple(round(float(v.replace(",", ".")), 2) for v in text.split("/"))
    except ValueError:
        raise _bad(whole) from None
    if len(values) != 3 or not all(math.isfinite(v) and abs(v) < 100000 for v in values):
        raise _bad(whole)
    return values


def parse_one(text: str) -> HoleChange:
    words = text.split()
    if len(words) < 4 or len(words[1]) != 2 or words[1][0] not in "XYZ" or words[1][1] not in "+-":
        raise _bad(text)
    purpose, face, origin = words[0], words[1], _read_point(words[2], text)
    if words[3:] == ["off"]:
        return HoleChange(purpose, face, origin, off=True)
    values: dict = {}
    for word in words[3:]:
        name, separator, value = word.partition("=")
        if not separator or name not in ("diameter", "depth", "to") or name in values:
            raise _bad(text)
        if name == "to":
            values[name] = _read_point(value, text)
            continue
        try:
            number = round(float(value.replace(",", ".")), 2)
        except ValueError:
            raise _bad(text) from None
        if not math.isfinite(number) or number <= 0:
            raise _bad(text)
        values[name] = number
    if not values:
        raise _bad(text)
    change = HoleChange(purpose, face, origin, **values)
    if change.diameter > MAX_DIAMETER:
        raise ValueError(tr("A hole is at most {diameter} mm across.", diameter=_number(MAX_DIAMETER)))
    if change.to:
        axis = "XYZ".index(face[0])
        if abs(change.to[axis] - origin[axis]) > MATCH:
            raise ValueError(tr("A hole moves on its own face only."))
    return change


def parse_changes(text: str) -> tuple[HoleChange, ...]:
    if not isinstance(text, str):
        raise ValueError(tr("The hole changes of a part are text."))
    if len(text) > MAX_TEXT:
        raise ValueError(tr("Too many hole changes on one part."))
    items = tuple(parse_one(item.strip()) for item in text.split(";") if item.strip())
    if not items:
        raise ValueError(tr("There is no hole change in the text."))
    if len(items) > MAX_CHANGES:
        raise ValueError(tr("At most {count} hole changes on one part.", count=MAX_CHANGES))
    for k, item in enumerate(items):
        if any(other.purpose == item.purpose and other.face == item.face and
               math.dist(other.origin, item.origin) <= MATCH for other in items[:k]):
            raise ValueError(tr("One hole is changed twice."))
    return items


def changes_text(changes) -> str:
    return "; ".join(change.text() for change in changes)


def normalise_text(value) -> str:
    """The exception key's parser: the canonical text."""
    return changes_text(parse_changes(value))


def changed_hole(hole, change: HoleChange, size: tuple):
    """The rule's hole with a change (None: left out). A depth through the board makes a through hole."""
    if change.off:
        return None
    axis = "XYZ".index(hole.face[0])
    values: dict = {}
    if change.diameter:
        values["diameter"] = change.diameter
        if hole.counter_diameter and change.diameter >= hole.counter_diameter:
            values.update(counter_diameter=0.0, counter_depth=0.0)
    if change.depth:
        through = change.depth >= size[axis] - 1e-9
        values.update(depth=round(min(change.depth, size[axis]), 3), through=through)
    if change.to:
        origin = list(change.to)
        origin[axis] = hole.origin[axis]
        values["origin"] = tuple(origin)
    return replace(hole, **values)


def apply(holes, table: dict, parts: dict) -> tuple[list, dict]:
    """The holes with every part's changes (``table``: role -> changes); and role -> the changes no hole matched."""
    if not table:
        return list(holes), {}
    result, used = [], set()
    for hole in holes:
        changes = table.get(hole.role)
        found = None
        if changes and hole.purpose != "own_hole" and not hole.angled:
            found = next((change for change in changes if change.matches(hole)), None)
        if found is None:
            result.append(hole)
            continue
        used.add((hole.role, found))
        changed = changed_hole(hole, found, parts[hole.role].size) if hole.role in parts else hole
        if changed is not None:
            result.append(changed)
    unmatched = {role: [c for c in changes if (role, c) not in used] for role, changes in table.items()}
    return result, {role: changes for role, changes in unmatched.items() if changes}


def without(changes, hole) -> list[HoleChange]:
    """The changes of a part with the one of this rule hole taken out."""
    return [change for change in changes if not change.matches(hole)]


__all__ = ["HoleChange", "apply", "changed_hole", "changes_text", "normalise_text", "parse_changes", "without"]
