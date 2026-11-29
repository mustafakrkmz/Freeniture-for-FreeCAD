"""What a drawing draws of a unit (November 2026): a cabinet with the bound boards placed in it, or bound boards alone.

The drawings (the live drawing, the drawing sheets' views, sections and details, the drawing PDF) were made for a
cabinet: its ``parts()`` and its drilling plan. A bound board placed in a cabinet (a shelf, a partition added between
its faces) is a part of it on the cut list but was left out of every picture, and so were the halves of its joints
(the Minifix, the dowels) in it; a piece of furniture built of bound parts alone (a carcass in a reference volume,
shelves in a niche) had no picture at all.

``Assembly`` reads like a cabinet where the drawings read one: ``parts()`` are the cabinet's parts and the bound
boards (group "bound", in the cabinet's frame), ``plan()`` the cabinet's drilling plan with the holes and grooves of
the bound parts' joints in both (in the cabinet's boards and in the bound boards), ``fittings()`` the cabinet's legs
and handles; every other value is the cabinet's. Without a cabinet it is the bound boards alone (no worktop, no
fitting). Pure Python.
"""
from dataclasses import dataclass, replace
from typing import Any


@dataclass(frozen=True)
class Assembly:
    name: str
    label: str
    cabinet: Any = None                 # the Cabinet, or None for bound boards alone
    boards: tuple = ()                  # the bound boards as CabinetParts (group "bound"), in the cabinet's frame
    holes: tuple = ()                   # the holes of the bound parts' joints in those boards (part-local)
    grooves: tuple = ()                 # … and their grooves
    extra: tuple = ()                   # the holes and grooves those joints make in the cabinet's boards
    elevation: float = 0.0              # the cabinet's bottom above the floor

    def __getattr__(self, name: str) -> Any:
        # Only called for what an Assembly has not got itself: the cabinet's own values (its height, worktop …).
        cabinet = self.__dict__.get("cabinet")
        if cabinet is None or name.startswith("__"):
            raise AttributeError(name)
        return getattr(cabinet, name)

    def parts(self) -> list:
        return (list(self.cabinet.parts()) if self.cabinet is not None else []) + list(self.boards)

    def mitre_offcuts(self) -> dict:
        return self.cabinet.mitre_offcuts() if self.cabinet is not None else {}

    def own_plan(self) -> Any:
        """The cabinet's drilling plan with the holes the joints make in it (what its fittings are placed by)."""
        from mobilya.domain.drilling import drilling_plan
        return drilling_plan(self.cabinet, self.elevation, self.extra) if self.cabinet is not None else None

    def plan(self) -> Any:
        """The drilling plan of everything drawn: the cabinet's and the bound boards' holes and grooves."""
        from mobilya.domain.drilling import checked_plan
        from mobilya.domain.bound.joints import Boards
        own = self.own_plan()
        if own is None:
            return checked_plan(Boards(self.boards), list(self.holes), list(self.grooves))
        if not self.boards:
            return own
        return replace(own, holes=list(own.holes) + list(self.holes), grooves=list(own.grooves) + list(self.grooves))

    def fittings(self) -> list:
        if self.cabinet is None:
            return []
        from mobilya.domain.fittings import fittings
        return fittings(self.cabinet, self.elevation, self.own_plan())

    def worktops(self) -> list:
        """The worktop outline of the cabinet (none for bound boards alone)."""
        if self.cabinet is None:
            return []
        from mobilya.domain.layout import worktop_outline
        return list(worktop_outline(self.cabinet))


def is_assembly(unit: Any) -> bool:
    return isinstance(unit, Assembly)


__all__ = ["Assembly", "is_assembly"]
