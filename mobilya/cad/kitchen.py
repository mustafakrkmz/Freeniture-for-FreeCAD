"""Kitchen changes that touch the room and several units at once, each one FreeCAD transaction.

A kitchen template creates the room and every unit; changing the room moves the units standing
against its walls with it; fitting a run to its wall changes fillers or widths of several units.
Each is one Undo step, named in the interface language. The cabinet code itself is reused
(``cabinets._create`` / ``cabinets._resize``), and the worktops are rebuilt once at the end.
"""
from typing import Any

from mobilya.domain.cabinet import Cabinet
from mobilya.domain.room import Room
from mobilya.i18n import tr
from . import cabinets, room as room_model, worktops
from .document_ops import document, transaction

TRANSACTIONS = ("Create kitchen", "Fit run to wall", "Change kitchen units", "Add island", "Add peninsula",
                "Fill a wall", "Add a kitchen module")


def _moves(doc: Any, units: list[dict[str, Any]]) -> None:
    """Apply (name, spec, placement, label) changes to existing units, the worktops once at the end."""
    for unit in units:
        root = cabinets._root(doc, unit["name"])
        spec = Cabinet(**unit["spec"]) if unit.get("spec") is not None else cabinets._spec(root)
        cabinets._resize(doc, root, spec, unit.get("label"), unit.get("placement"), worktops_too=False)


def _finish(doc: Any) -> None:
    worktops.sync(doc)
    worktops.verify(doc)


def create_kitchen(document_name: str, room: dict[str, Any] | None, units: list[dict[str, Any]],
                   title: str = "Create kitchen") -> dict[str, Any]:
    """A room (if given) and new units in one transaction (K+: also an island or a peninsula added to a
    kitchen, named after it); returns the names of the units, in order."""
    if title not in TRANSACTIONS:
        raise ValueError(tr("Unknown panel operation."))
    doc = document(document_name)
    names = []
    cabinets.numbering.freeze(doc)   # E+: older files keep their numbers before new ones are given
    with transaction(doc, title):
        if room is not None:
            room_model._create(doc, Room.from_json(room))
        for unit in units:
            root = cabinets._create(doc, Cabinet(**unit["spec"]), unit.get("label"), unit.get("placement"),
                                    worktops_too=False)
            names.append(root.Name)
        _finish(doc)
    cabinets._fit(doc)
    return {"document": doc.Name, "names": names}


def update_room(document_name: str, room: dict[str, Any], moves: list[dict[str, Any]] = ()) -> dict[str, str]:
    """Change the room and move the units standing against its walls with it."""
    doc = document(document_name)
    with transaction(doc, "Change room"):
        root = room_model._update(doc, Room.from_json(room))
        _moves(doc, list(moves))
        if moves:
            _finish(doc)
    return {"document": doc.Name, "name": root.Name}


def change_units(document_name: str, units: list[dict[str, Any]], title: str = "Fit run to wall") -> list[str]:
    """Several units changed at once (fit to wall, moving a run)."""
    if title not in TRANSACTIONS and title not in cabinets.TRANSACTIONS:
        raise ValueError(tr("Unknown panel operation."))
    doc = document(document_name)
    cabinets.numbering.freeze(doc)
    with transaction(doc, title):
        _moves(doc, list(units))
        _finish(doc)
    return [unit["name"] for unit in units]
