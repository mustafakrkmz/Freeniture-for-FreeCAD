"""Persistent unit numbers of the production IDs (E+): ``D<n>`` cabinets, ``S<n>`` solid pieces, ``B<n>`` bound
parts (stage BP1: the number is also the bound part's stable role ``bound_<n>``).

Every cabinet and solid-wood piece keeps its number in ``ProductionNumber`` (App::PropertyInteger,
group Furniture). New ones take the document's counter, stored in ``Document.Meta`` (saved in the
FCStd, never undone by FreeCAD's Undo) and never lowered, so a deleted cabinet's number is not
given again even though FreeCAD reuses its internal name. Older files are upgraded by ``freeze``:
their objects get the numbers they already had (see ``domain.production.assign_numbers``).

``freeze`` writes outside any transaction on purpose: an Undo of the next model change must not
take the frozen numbers away again (the change itself stays one Undo step).
"""
from typing import Any

from mobilya.domain.production import BOUND_UNIT, CABINET_UNIT, SOLID_UNIT, assign_numbers
from mobilya.i18n import tr

PROPERTY = "ProductionNumber"
DESCRIPTION = "Unit number of the production IDs (D<n>/S<n>/B<n>); given once, never reused"
# unit letter → (FurnitureKind of the root, FreeCAD base name, Document.Meta key of the counter)
UNITS = {
    CABINET_UNIT: ("cabinet", "Cabinet", "MobilyaNextCabinetNumber"),
    SOLID_UNIT: ("solid_furniture", "SolidPiece", "MobilyaNextPieceNumber"),
    BOUND_UNIT: ("bound_part", "BoundPart", "MobilyaNextBoundNumber"),     # stage BP1: bound parts
}


def unit_of(root: Any) -> str | None:
    kind = getattr(root, "FurnitureKind", "")
    return next((letter for letter, (root_kind, _, _) in UNITS.items() if root_kind == kind), None)


def roots(doc: Any, letter: str) -> list[Any]:
    kind = UNITS[letter][0]
    return [obj for obj in doc.Objects if obj.isDerivedFrom("App::Part") and getattr(obj, "FurnitureKind", "") == kind]


def stored(root: Any) -> int:
    return int(getattr(root, PROPERTY, 0) or 0)


def counter(doc: Any, letter: str) -> int | None:
    value = (getattr(doc, "Meta", None) or {}).get(UNITS[letter][2], "")
    try:
        return int(value) if value else None
    except ValueError:
        return None


def plan(doc: Any, letter: str) -> tuple[dict[str, int], int]:
    """``({root name: number}, next number)`` without changing anything."""
    found = roots(doc, letter)
    return assign_numbers([r.Name for r in found], UNITS[letter][1], {r.Name: stored(r) for r in found},
                          counter(doc, letter))


def numbers(doc: Any, letter: str) -> dict[str, int]:
    return plan(doc, letter)[0]


def next_numbers(doc: Any) -> dict[str, int]:
    """The number the next new cabinet (``D``) and piece (``S``) will get; ``B`` (bound parts, BP1) only in a
    document that has or had some."""
    return {letter: plan(doc, letter)[1] for letter in UNITS
            if letter != BOUND_UNIT or roots(doc, letter) or counter(doc, letter) is not None}


def _write(root: Any, number: int) -> None:
    if PROPERTY not in root.PropertiesList:
        root.addProperty("App::PropertyInteger", PROPERTY, "Furniture", DESCRIPTION)
        root.setEditorMode(PROPERTY, 1)
    if stored(root) != number:
        setattr(root, PROPERTY, int(number))


def _set_counter(doc: Any, letter: str, value: int) -> None:
    key = UNITS[letter][2]
    meta = dict(getattr(doc, "Meta", None) or {})
    if meta.get(key) != str(value):
        meta[key] = str(int(value))
        doc.Meta = meta


def freeze(doc: Any) -> bool:
    """Write every object's number and the counters; True when something changed (idempotent)."""
    changed = False
    for letter in UNITS:
        found = roots(doc, letter)
        if not found and counter(doc, letter) is None:
            continue   # nothing to number yet: leave a fresh or unrelated document untouched
        assigned, following = plan(doc, letter)
        for root in found:
            if PROPERTY not in root.PropertiesList or stored(root) != assigned[root.Name]:
                _write(root, assigned[root.Name])
                changed = True
        if counter(doc, letter) != following:
            _set_counter(doc, letter, max(following, counter(doc, letter) or 0))
            changed = True
    from . import worktops
    changed = worktops.freeze(doc) or changed       # the worktop boards keep their WT numbers too
    return changed


def give(doc: Any, root: Any) -> int:
    """A new object's number (inside its creation transaction, after ``freeze``): the counter.

    The counter moves on at once and is not undone, so Undo + a new cabinet gives a new number.
    """
    letter = unit_of(root)
    others = [r for r in roots(doc, letter) if r.Name != root.Name]
    _, number = assign_numbers([r.Name for r in others], UNITS[letter][1], {r.Name: stored(r) for r in others},
                               counter(doc, letter))
    _write(root, number)
    _set_counter(doc, letter, number + 1)
    return number


def set_number(doc: Any, root: Any, number: int) -> int:
    """A number chosen from outside (JSON import); refused when another object has it."""
    letter = unit_of(root)
    if number < 1:
        raise ValueError(tr("A production number must be 1 or more."))
    taken = {name: value for name, value in numbers(doc, letter).items() if name != root.Name}
    if number in taken.values():
        raise ValueError(tr("This production number is already used in the project."))
    _write(root, number)
    _set_counter(doc, letter, max(number + 1, plan(doc, letter)[1]))
    return number
