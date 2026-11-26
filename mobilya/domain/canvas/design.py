"""The design graph of a furniture canvas (Freeniture Tuvali). Pure Python: no FreeCAD, no Qt.

A canvas starts as one boundary — a rectangle seen from the front with a depth — that is its first **space** ``S1``.
A space is split by a **divider** (``D1``: a vertical line splitting the width, ``x``, or a horizontal one splitting
the height, ``z``) into a low and a high space (left/right, bottom/top) with new identities; merging the divider takes
them back (their identities are retired, never given again). Every identity is persistent: a part or a relation names
it, and a split or a merge says in the design's ``history`` which identities came and went — a reference to a retired
identity is an orphan, never re-bound to another space.

Where a divider stands is a **relation**, solved in one direction only (a space's bounds come from its parent's, a
divider's place from the bounds of the space it splits), so there is no cycle to resolve:

* ``from_low`` / ``from_high``: the line at a distance from the left or bottom (right or top) side of the space;
* ``width_low`` / ``width_high``: the space on its left or below it (right or above) keeps this clear width or height —
  "keep this width";
* ``ratio``: the line at a share of the space;
* ``equal``: the space is shared out equally: the space on the low side gets ``1/n`` of the clear room (panels taken
  off), ``n`` being the number of equal spaces the chain of ``equal`` dividers makes (``split_equal``).

Distances and widths are properties of the canvas in FreeCAD (``D<n>``), so they can be typed or dragged. Every space
may keep a **minimum clearance** (its clear width and height); a change that would leave a space smaller — or smaller
than ``MIN_SPACE`` — is refused with the reason, never solved into a wrong shape.

A boundary is no board by itself. A divider is a ``reference`` (a line to measure from or bind to) or a ``shared``
panel: one board standing on the line, for the spaces on both sides — made once. Every space may take **its own panels**
on its sides (left, right, bottom, top, back: ``edges``; for ``S1`` these are the outer boundary's, ``outer``) — two
spaces on both sides of a reference line can each have their own panel there. A space may be **shallower** than the
one it was split from (``depth``, from the front). A space's **function** is ``open``, ``shelves``, ``doors`` (one or
two doors, or a flap hinged at its top or bottom; shelves behind them) or ``drawers`` (a stack of equal drawers); the
canvas's front settings (overlay or inset, the gap, the thickness, the handle) are the design's (``set_fronts``) and
the fronts' geometry, hinges and runners are ``fronts``'s. The parts themselves are bound parts (``faces.parts``) bound
to the canvas's faces.

A **plinth** (``plinth``, the gap under the bottom panel) raises the outer bottom panel off the floor: the sides still
stand on the floor, every space starts above the plinth (``set_plinth``) — a meaning of its own, not a part moved.

**Arms** (``grow``): a space on the outside of the furniture grows a new section out of one of its sides — L, T, C, U,
stepped shapes are the same operation done again. ``S1`` stays the body; when an arm reaches out of the bounding box a
**wrapper** space takes the old root and a new strip (``root``), split by a **shared panel** standing exactly where
the old side was — the side becomes an upright (its board keeps its identity: ``renamed``). Every place of the
bounding box the furniture does not fill is **void** (an empty place: no panels, no parts). The arm's edges are
**aligned** with the lines round the space it grew from (``align``: a line at another line's place plus an offset), so
a moved shelf moves the arm with it. ``remove`` makes a space void again (an arm, or a hole in the body); empty strips
fold away. The occupied spaces always touch each other (one piece of furniture).

The **outer panels** follow the furniture's **contour** (``edges_of``): a side of the outer boundary (``outer``) is one
board along every stretch of the outline in line — the top of a body and of an arm level with it is one board, and the
old side under it ends below it as an upright. A side lying wholly on the outline belongs to the largest space it
bounds; one partly on it goes down to the spaces that are. Keys stay: the boards of the body and of every space round
it are ``outer:<side>``, an arm's own ``S<n>:<side>``.

Two boards are **aligned** (``align``: one's line in line with the other's, so their middles lie in one plane and stay
so) and **joined** (``join``): two level boards (a shelf, a bottom, a top) in line on both sides of a shared upright
become one board running through it, and the upright is cut there into a piece above and a piece below; two shared
uprights in line above and below a shared level board become one upright running through it, the level board cut
there (``joints``). No space changes size: only which board runs through at that crossing. ``separate`` gives the
boards back, each with the settings of the part it was made as (``origins``).
"""
from dataclasses import dataclass, field, replace
from functools import lru_cache
import json
import math
from typing import Any

from mobilya.i18n import tr
from mobilya.domain.bound.geometry import Lin

FORMAT = "mobilya-canvas"
VERSION = 7                             # 7: common doors · 6: joined boards · 5: a plinth, arms, void places, aligned lines · else 4
AXES = ("x", "z")                       # a divider splits the width (x) or the height (z)
RULES = ("from_low", "from_high", "width_low", "width_high", "ratio", "equal")
DISTANCE_RULES = ("from_low", "from_high", "width_low", "width_high")      # a property of the canvas (mm)
KINDS = ("reference", "shared")         # a line, or one panel shared by the spaces on both sides
OUTER_SIDES = ("left", "right", "bottom", "top", "back")
EDGE_SIDES = OUTER_SIDES
FUNCTIONS = ("open", "shelves", "doors", "drawers")
VOID = "void"                           # an empty place of the bounding box: outside the furniture
SPACE_FUNCTIONS = FUNCTIONS + (VOID,)
ALIGN = "align"                         # a line at another line's place plus an offset (an arm in line with a shelf)
GROW_SIDES = ("left", "right", "top", "bottom")    # down only into an empty place (never under the floor)
HINGES = ("auto", "left", "right", "top", "bottom")
FITS = ("overlay", "inset")
HANDLES = ("bar", "knob", "push", "none")
HANDLE_SPACINGS = (96, 128, 160, 192, 224, 256, 288, 320)
MAX_DOORS = 2
MAX_DRAWERS = 8
MAX_TOP_POINTS = 6
MIN_SLOPE, MAX_SLOPE = 5.0, 85.0         # degrees: a slope of a top contour (a steep one is a side at an angle)
SIZE_RANGE = (100.0, 6000.0)            # mm: width, height and depth of a canvas
MIN_SPACE = 50.0                        # mm: the smallest clear width, height or depth of a space
THICKNESS_RANGE = (3.0, 60.0)
MAX_SHELVES = 20
MAX_EQUAL = 12
PLINTH_RANGE = (0.0, 600.0)             # mm: the gap under the outer bottom panel
INDEX = {"x": 0, "y": 1, "z": 2}
SIDE_SLOT = {"left": (0, 0), "right": (0, 1), "bottom": (2, 0), "top": (2, 1), "back": (1, 1)}


def _number(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low <= value <= high:
        raise ValueError(tr("{name} must be {low}–{high}.", name=name, low=f"{low:g}", high=f"{high:g}"))
    return float(value)


def _top(points: Any, width: float, height: float) -> tuple[tuple[float, float], ...]:
    """The top contour (phase 4): straight segments from the left side (x 0) to the right one (x the width), every
    point at most the boundary's height and the highest at it — the boundary is the contour's box."""
    if not points:
        return ()
    try:
        found = tuple((float(x), float(z)) for x, z in points)
    except (TypeError, ValueError) as exc:
        raise ValueError(tr("The top contour is a list of points (x, height) from the left to the right.")) from exc
    if not 2 <= len(found) <= MAX_TOP_POINTS:
        raise ValueError(tr("The top contour has 2–{count} points.", count=MAX_TOP_POINTS))
    if abs(found[0][0]) > 1e-6 or abs(found[-1][0] - width) > 1e-6 \
            or any(b[0] - a[0] < MIN_SPACE - 1e-6 for a, b in zip(found, found[1:])):
        raise ValueError(tr("The top contour runs from the left side (x 0) to the right side (x {width}), its points "
                            "at least {gap} mm apart.", width=f"{width:g}", gap=f"{MIN_SPACE:g}"))
    if any(not MIN_SPACE <= z <= height + 1e-6 for _, z in found) or abs(max(z for _, z in found) - height) > 1e-6:
        raise ValueError(tr("Every point of the top contour is {low}–{height} mm high and the highest is the "
                            "boundary's height.", low=f"{MIN_SPACE:g}", height=f"{height:g}"))
    for (x0, z0), (x1, z1) in zip(found, found[1:]):
        if abs(z1 - z0) > 1e-6 and not MIN_SLOPE <= math.degrees(math.atan(abs(z1 - z0) / (x1 - x0))) <= MAX_SLOPE:
            raise ValueError(tr("A slope of the top contour is {low}–{high}°.", low=f"{MIN_SLOPE:g}",
                                high=f"{MAX_SLOPE:g}"))
    if all(abs(z - height) < 1e-6 for _, z in found):
        return ()                                   # flat: no contour
    return found


def _section_top(points: Any) -> tuple[tuple[float, float], ...]:
    """A section's own top contour: (share of its width, mm below its top) from 0 to 1, the highest at its top."""
    if not points:
        return ()
    try:
        found = tuple((float(u), float(d)) for u, d in points)
    except (TypeError, ValueError) as exc:
        raise ValueError(tr("The top contour is a list of points (x, height) from the left to the right.")) from exc
    if not 2 <= len(found) <= MAX_TOP_POINTS or abs(found[0][0]) > 1e-9 or abs(found[-1][0] - 1.0) > 1e-9 \
            or any(b[0] <= a[0] for a, b in zip(found, found[1:])) or any(d < -1e-9 for _, d in found) \
            or abs(min(d for _, d in found)) > 1e-6:
        raise ValueError(tr("A section's top contour runs from its left side to its right one, its highest point at "
                            "its top."))
    return () if all(abs(d) < 1e-9 for _, d in found) else found


def _edges(items: Any) -> tuple[tuple[str, float], ...]:
    items = items.items() if isinstance(items, dict) else (items or ())
    edges = tuple((str(side), _number(float(t), tr("The panel thickness"), *THICKNESS_RANGE)) for side, t in items)
    if any(side not in EDGE_SIDES for side, _ in edges) or len({s for s, _ in edges}) != len(edges):
        raise ValueError(tr("The outer boundary takes panels on its left, right, bottom, top and back."))
    return tuple(sorted(edges, key=lambda item: EDGE_SIDES.index(item[0])))


@dataclass(frozen=True)
class Divider:
    """A line splitting a space: its place (``rule``, ``value``) and what it is (a reference or a shared panel)."""
    id: str
    space: str                  # the space it splits
    axis: str                   # x: a vertical line (left / right) · z: a horizontal one (bottom / top)
    rule: str = "ratio"
    value: float = 0.5          # mm (DISTANCE_RULES), the share of the low space (ratio), equal spaces (equal)
    kind: str = "reference"
    thickness: float = 18.0     # the shared panel's
    low: str = ""               # the space on its left (x) or below it (z)
    high: str = ""              # the space on its right or above it
    ref: str = ""               # align: the line it stands in line with (``value`` is the offset from it)

    def __post_init__(self) -> None:
        if self.axis not in AXES:
            raise ValueError(tr("A divider is a vertical (x) or a horizontal (z) line."))
        if self.rule == ALIGN:
            if not self.ref:
                raise ValueError(tr("A line in line with another one names that line."))
            object.__setattr__(self, "value", _number(self.value, tr("The offset"), -SIZE_RANGE[1], SIZE_RANGE[1]))
        elif self.rule not in RULES:
            raise ValueError(tr("A divider stands at a distance from the left or bottom, from the right or top, or at "
                                "a share of the space."))
        if self.rule == "ratio":
            object.__setattr__(self, "value", _number(self.value, tr("The share"), 0.01, 0.99))
        elif self.rule == "equal":
            object.__setattr__(self, "value", float(int(_number(self.value, tr("The number of equal spaces"), 2,
                                                                 MAX_EQUAL))))
        elif self.rule != ALIGN:
            object.__setattr__(self, "value", _number(self.value, tr("The distance"), 1.0, SIZE_RANGE[1]))
        if self.rule != ALIGN:
            object.__setattr__(self, "ref", "")
        if self.kind not in KINDS:
            raise ValueError(tr("A divider is a reference line or a panel shared by the spaces on both sides."))
        object.__setattr__(self, "thickness", _number(self.thickness, tr("The panel thickness"), *THICKNESS_RANGE))

    @property
    def property(self) -> str:
        """The canvas's native property holding a distance or a width (``D1``); "" for a share or equal spaces."""
        return self.id if self.rule in DISTANCE_RULES else ""

    def panel(self) -> float:
        return self.thickness if self.kind == "shared" else 0.0

    def to_json(self) -> dict[str, Any]:
        data = dict(self.__dict__)
        if not data["ref"]:
            del data["ref"]                     # the designs of before stay the same text
        return data


@dataclass(frozen=True)
class Space:
    id: str
    parent: str = ""            # "" for the outer boundary's own space (S1)
    divider: str = ""           # "" for a space that is not split (a leaf)
    function: str = "open"
    shelves: int = 0
    depth: float = 0.0          # its own depth from the front (0: the depth of the space it was split from)
    min_width: float = 0.0      # the clear width and height it keeps at least (0: only MIN_SPACE)
    min_height: float = 0.0
    edges: tuple = ()           # (side, thickness) of its own panels (for S1 see Design.outer)
    fronts: int = 0             # doors: 1 or 2 side by side · drawers: how many, one above the other
    hinge: str = "auto"         # one door: hinged on the left, the right, or a flap at its top or bottom
    top: tuple = ()             # its own top contour: (share of its width 0…1, mm below its top) from left to right

    def __post_init__(self) -> None:
        if self.function not in SPACE_FUNCTIONS:
            raise ValueError(tr("A space is left open, takes shelves, doors or drawers."))
        if self.function == VOID and self.edges:
            raise ValueError(tr("An empty place outside the furniture takes no panels."))
        if self.function in ("shelves", "doors"):
            least = 1 if self.function == "shelves" else 0
            if isinstance(self.shelves, bool) or not isinstance(self.shelves, int) \
                    or not least <= self.shelves <= MAX_SHELVES:
                raise ValueError(tr("A space takes 1–{count} shelves.", count=MAX_SHELVES) if least else
                                 tr("A space behind doors takes 0–{count} shelves.", count=MAX_SHELVES))
        else:
            object.__setattr__(self, "shelves", 0)
        if self.function in ("doors", "drawers"):
            most = MAX_DOORS if self.function == "doors" else MAX_DRAWERS
            if isinstance(self.fronts, bool) or not isinstance(self.fronts, int) or not 1 <= self.fronts <= most:
                raise ValueError(tr("A space takes 1–{count} doors.", count=MAX_DOORS) if self.function == "doors"
                                 else tr("A space takes 1–{count} drawers.", count=MAX_DRAWERS))
        else:
            object.__setattr__(self, "fronts", 0)
        if self.hinge not in HINGES:
            raise ValueError(tr("A door is hinged on its left or right side, or at its top or bottom (a flap)."))
        if self.function != "doors":
            object.__setattr__(self, "hinge", "auto")
        elif self.fronts == 2 and self.hinge != "auto":
            raise ValueError(tr("Two doors side by side are hinged on their outer sides."))
        object.__setattr__(self, "depth", _number(self.depth, tr("The depth of a space"), 0.0, SIZE_RANGE[1]))
        for name in ("min_width", "min_height"):
            object.__setattr__(self, name, _number(getattr(self, name), tr("The minimum clearance"), 0.0,
                                                   SIZE_RANGE[1]))
        object.__setattr__(self, "edges", _edges(self.edges))
        object.__setattr__(self, "top", _section_top(self.top))

    def to_json(self) -> dict[str, Any]:
        data = {"id": self.id, "parent": self.parent, "divider": self.divider, "function": self.function,
                "shelves": self.shelves}
        for name in ("depth", "min_width", "min_height"):
            if getattr(self, name):
                data[name] = getattr(self, name)
        if self.edges:
            data["edges"] = [list(item) for item in self.edges]
        if self.fronts:
            data["fronts"] = self.fronts
        if self.hinge != "auto":
            data["hinge"] = self.hinge
        if self.top:
            data["top"] = [list(point) for point in self.top]
        return data


@dataclass(frozen=True)
class Fronts:
    """The canvas's front settings: every door and drawer front is made with them."""
    fit: str = "overlay"        # over the boards round the space (half over a panel between two spaces) | inside it
    gap: float = 3.0            # between two fronts, and round them
    thickness: float = 18.0
    handle: str = "bar"         # bar | knob | push (push to open) | none
    handle_spacing: int = 128   # the bar's hole spacing
    box_thickness: float = 16.0  # the drawer boxes' walls

    def __post_init__(self) -> None:
        if self.fit not in FITS:
            raise ValueError(tr("Fronts lie over the boards round a space or inside it."))
        object.__setattr__(self, "gap", _number(self.gap, tr("The gap round a front"), 0.0, 10.0))
        object.__setattr__(self, "thickness", _number(self.thickness, tr("The front thickness"), 8.0, 40.0))
        if self.handle not in HANDLES:
            raise ValueError(tr("A front takes a bar handle, a knob, push to open or no handle."))
        if isinstance(self.handle_spacing, bool) or self.handle_spacing not in HANDLE_SPACINGS:
            raise ValueError(tr("The handle's hole spacing is one of {values} mm.",
                                values=", ".join(str(v) for v in HANDLE_SPACINGS)))
        object.__setattr__(self, "handle_spacing", int(self.handle_spacing))
        object.__setattr__(self, "box_thickness", _number(self.box_thickness, tr("The drawer box wall"), 10.0, 25.0))

    def to_json(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass(frozen=True)
class Cover:
    """A common front over several spaces (``covers``): one door — or two sharing it — over spaces side by side or one
    above the other whose rectangles make one rectangle. The spaces behind it stay open or keep their shelves; the
    lines and the boards between them stay (behind the door). Its part is ``<first space>:door1``."""
    spaces: tuple
    fronts: int = 1
    hinge: str = "auto"

    def __post_init__(self) -> None:
        spaces = tuple(sorted({str(s) for s in self.spaces}, key=lambda s: int(s[1:]) if s[1:].isdigit() else 0))
        if len(spaces) < 2:
            raise ValueError(tr("A common door covers two spaces or more."))
        object.__setattr__(self, "spaces", spaces)
        if isinstance(self.fronts, bool) or self.fronts not in (1, 2):
            raise ValueError(tr("A common front is one door or two doors side by side."))
        if self.hinge not in HINGES:
            raise ValueError(tr("A door is hinged on its left or right side, or at its top or bottom (a flap)."))
        if self.fronts == 2 and self.hinge != "auto":
            raise ValueError(tr("Two doors side by side are hinged on their outer sides."))

    @property
    def key(self) -> str:
        return self.spaces[0]

    @property
    def name(self) -> str:
        return "+".join(self.spaces)

    def to_json(self) -> dict[str, Any]:
        return {"spaces": list(self.spaces), "fronts": self.fronts,
                **({"hinge": self.hinge} if self.hinge != "auto" else {})}


@dataclass(frozen=True)
class Design:
    width: float = 1200.0
    height: float = 720.0
    depth: float = 560.0
    spaces: tuple[Space, ...] = (Space("S1"),)
    dividers: tuple[Divider, ...] = ()
    outer: tuple[tuple[str, float], ...] = ()      # (side, panel thickness) of the outer boundary's panels
    shelf_thickness: float = 18.0
    next_space: int = 2
    next_divider: int = 1
    history: tuple[str, ...] = ()                  # "split S1 by D1: S2 | S3", "merge D1 into S1"
    fronts: Fronts = Fronts()
    top: tuple = ()                                # phase 4: the top contour, (x, z) from x 0 to the width; () flat
    plinth: float = 0.0                            # the gap under the outer bottom panel (the sides reach the floor)
    root: str = "S1"                               # the bounding box's space: S1, or the wrapper of the last arm
    renamed: tuple = ()                            # (old key, new key): a board that became another (a side an upright)
    joins: tuple = ()                              # (board, board): two boards joined through the panel between them
    origins: tuple = ()                            # (key, key): a board made again from a run takes its part's settings
    covers: tuple = ()                             # common doors over several spaces (``Cover``)

    def __post_init__(self) -> None:
        for name, value in (("width", self.width), ("height", self.height), ("depth", self.depth)):
            object.__setattr__(self, name, _number(value, tr("The size of a canvas"), *SIZE_RANGE))
        object.__setattr__(self, "spaces", tuple(s if isinstance(s, Space) else Space(**s) for s in self.spaces))
        object.__setattr__(self, "dividers", tuple(d if isinstance(d, Divider) else Divider(**d)
                                                   for d in self.dividers))
        object.__setattr__(self, "outer", _edges(self.outer))
        object.__setattr__(self, "shelf_thickness", _number(self.shelf_thickness, tr("The shelf thickness"),
                                                            *THICKNESS_RANGE))
        object.__setattr__(self, "history", tuple(self.history))
        object.__setattr__(self, "renamed", tuple(tuple(pair) for pair in self.renamed))
        object.__setattr__(self, "joins", tuple(tuple(str(ref) for ref in pair) for pair in self.joins))
        object.__setattr__(self, "origins", tuple(tuple(str(key) for key in pair) for pair in self.origins))
        if any(len(pair) != 2 or pair[0] == pair[1] for pair in self.joins):
            raise ValueError(tr("A join names two different boards."))
        if not isinstance(self.fronts, Fronts):
            object.__setattr__(self, "fronts", Fronts(**dict(self.fronts or {})))
        object.__setattr__(self, "covers", tuple(c if isinstance(c, Cover) else Cover(**c) for c in self.covers))
        object.__setattr__(self, "top", _top(self.top, self.width, self.height))
        object.__setattr__(self, "plinth", _number(self.plinth, tr("The plinth"), *PLINTH_RANGE))
        if self.plinth and "bottom" not in dict(self.outer):
            raise ValueError(tr("A plinth raises the bottom panel: give the outer boundary a bottom panel first."))
        ids = [s.id for s in self.spaces]
        if len(set(ids)) != len(ids) or "S1" not in ids or self.space("S1").edges or self.root not in ids \
                or self.space("S1").function == VOID \
                or any(bool(s.parent) == (s.id == self.root) or (s.parent and s.parent not in ids)
                       for s in self.spaces):
            raise ValueError(tr("The spaces of a canvas are not consistent."))
        spaces = {s.id: s for s in self.spaces}
        for divider in self.dividers:
            owner = spaces.get(divider.space)
            if owner is None or owner.divider != divider.id or spaces.get(divider.low, Space("?")).parent != owner.id \
                    or spaces.get(divider.high, Space("?")).parent != owner.id:
                raise ValueError(tr("The spaces of a canvas are not consistent."))
        for space in self.spaces:               # an own panel never on a shared panel's line
            shared = {side: d for side, d in side_dividers(self, space.id).items() if self.divider(d).kind == "shared"}
            clash = next((side for side, _ in space.edges if side in shared), None)
            if clash:
                raise ValueError(tr("The {side} of {space} is the shared panel {divider}; it takes no panel of its own.",
                                    side=tr(clash), space=space.id, divider=shared[clash]))
        solved = layout(self)                       # every space must come out large enough
        _connected(self, solved)                    # one piece of furniture
        joints(self, solved)                        # every join still holds
        _check_covers(self, solved)                 # every common door over spaces making one rectangle
        for space in self.spaces:                   # a section's own slope lies on the outline
            if space.top and (space.function == VOID or not outside(self, solved, space.id, "top")):
                raise ValueError(tr("The top of {space} is not on the outside of the furniture: only an outside top "
                                    "can slope.", space=space.id))
        from .fronts import check
        check(self, solved)                         # every door has a board to hang on, every drawer its runners

    # ------------------------------------------------------------------ reading
    def space(self, space_id: str) -> Space:
        found = next((s for s in self.spaces if s.id == space_id), None)
        if found is None:
            raise ValueError(tr("There is no space {space} on the canvas.", space=space_id))
        return found

    def divider(self, divider_id: str) -> Divider:
        found = next((d for d in self.dividers if d.id == divider_id), None)
        if found is None:
            raise ValueError(tr("There is no divider {divider} on the canvas.", divider=divider_id))
        return found

    def leaves(self) -> list[Space]:
        return [s for s in self.spaces if not s.divider]

    def occupied(self) -> list[Space]:
        """The leaves that are part of the furniture (not the empty places of the bounding box)."""
        return [s for s in self.leaves() if s.function != VOID]

    def in_body(self, space_id: str) -> bool:
        """Whether a space is S1 or inside it (not an arm, a strip or a wrapper)."""
        spaces = {s.id: s for s in self.spaces}
        current = spaces[space_id]
        while current.id != "S1" and current.parent:
            current = spaces[current.parent]
        return current.id == "S1"

    def outer_panel(self, side: str) -> float:
        return dict(self.outer).get(side, 0.0)

    def own_edges(self, space_id: str) -> tuple[tuple[str, float], ...]:
        """The panels set on a space (for S1: the outer boundary's sides, the furniture's own setting)."""
        return self.outer if space_id == "S1" else self.space(space_id).edges

    def edges_of(self, space_id: str, contour: bool = True) -> tuple[tuple[str, float], ...]:
        """The panels on a space's sides: its own, and the outer boundary's where the space owns a stretch of the
        furniture's outline (``contour``; False: its own only, as the outline is found)."""
        own = dict(self.space(space_id).edges)
        if contour:
            for side, thickness in _contour(self).get(space_id, {}).items():
                own.setdefault(side, thickness)
        return tuple(sorted(own.items(), key=lambda item: EDGE_SIDES.index(item[0])))

    def chain(self) -> list[str]:
        """S1 and the spaces round it up to the root: their outer boards are the furniture's (``outer:<side>``)."""
        spaces = {s.id: s for s in self.spaces}
        found, current = ["S1"], spaces["S1"]
        while current.parent:
            current = spaces[current.parent]
            found.append(current.id)
        return found

    def cover_of(self, space_id: str) -> "Cover | None":
        """The common door a space is behind (None)."""
        return next((c for c in self.covers if space_id in c.spaces), None)

    # ------------------------------------------------------------------ JSON
    def to_json(self) -> dict[str, Any]:
        newer = bool(self.plinth) or self.root != "S1" or any(s.function == VOID or s.top for s in self.spaces) \
            or any(d.rule == ALIGN for d in self.dividers)
        version = VERSION if self.covers else 6 if self.joins or self.origins else 5 if newer else 4
        return {"format": FORMAT, "width": self.width, "height": self.height, "depth": self.depth,
                "spaces": [s.to_json() for s in self.spaces], "dividers": [d.to_json() for d in self.dividers],
                "outer": [list(item) for item in self.outer], "shelf_thickness": self.shelf_thickness,
                "next_space": self.next_space, "next_divider": self.next_divider, "history": list(self.history),
                "fronts": self.fronts.to_json(), **({"top": [list(p) for p in self.top]} if self.top else {}),
                **({"plinth": self.plinth} if self.plinth else {}), **({"root": self.root} if self.root != "S1" else {}),
                **({"renamed": [list(pair) for pair in self.renamed]} if self.renamed else {}),
                **({"joins": [list(pair) for pair in self.joins]} if self.joins else {}),
                **({"origins": [list(pair) for pair in self.origins]} if self.origins else {}),
                **({"covers": [c.to_json() for c in self.covers]} if self.covers else {}),
                "version": version}

    @classmethod
    def from_json(cls, data: Any) -> "Design":
        if isinstance(data, str):
            data = json.loads(data)
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ValueError(tr("This is not a canvas design."))
        if int(data.get("version", 0)) > VERSION:
            raise ValueError(tr("The canvas was made by a newer Freeniture; update Freeniture to open it."))
        spaces = tuple(Space(**{**s, "edges": tuple(tuple(i) for i in s.get("edges", ())),
                                "top": tuple(tuple(p) for p in s.get("top", ()))}) for s in data["spaces"])
        return cls(data["width"], data["height"], data["depth"], spaces,
                   tuple(Divider(**d) for d in data["dividers"]), tuple(tuple(i) for i in data.get("outer", ())),
                   data.get("shelf_thickness", 18.0), int(data["next_space"]), int(data["next_divider"]),
                   tuple(data.get("history", ())), Fronts(**(data.get("fronts") or {})),
                   tuple(tuple(p) for p in data.get("top", ())), float(data.get("plinth", 0.0)),
                   str(data.get("root", "S1")), tuple(tuple(pair) for pair in data.get("renamed", ())),
                   tuple(tuple(pair) for pair in data.get("joins", ())),
                   tuple(tuple(pair) for pair in data.get("origins", ())),
                   tuple(Cover(**c) for c in data.get("covers", ())))

    def text(self) -> str:
        return json.dumps(self.to_json(), ensure_ascii=False, sort_keys=True)


@dataclass(frozen=True)
class Contour:
    """The top of a space as straight pieces (``points`` (x, z) from its left side to its right one): the outer
    boundary's top contour (``Design.top``, roles ``top1``…) or a section's own (``Space.top``, roles ``s7_top1``…).
    The leaves reaching up to it are cut to it; a board of the outline along it follows it (BP6)."""
    owner: str
    points: tuple
    prefix: str = "top"

    def segments(self) -> list[tuple[float, float, float, float]]:
        return [(x0, z0, x1, z1) for (x0, z0), (x1, z1) in zip(self.points, self.points[1:])]

    def top_at(self, x: float) -> float:
        for x0, z0, x1, z1 in self.segments():
            if x <= x1 + 1e-9:
                return z0 + (z1 - z0) * (max(x, x0) - x0) / (x1 - x0)
        return self.segments()[-1][3]

    def segment_over(self, x0: float, x1: float) -> int | None:
        """The index of the piece over ``x0``–``x1`` when one piece covers it, else None."""
        for index, (a, _, b, _) in enumerate(self.segments()):
            if a - 1e-6 <= x0 and x1 <= b + 1e-6:
                return index
        return None

    def segment_at(self, x: float, thickness: float = 0.0) -> tuple[int, bool]:
        """(the piece a board standing at ``x`` ends against, whether its end is square): under one piece the board is
        cut along it; a board over a corner ends square at the lowest point of the piece that is lower across its
        thickness, so it stays under both."""
        pieces = self.segments()
        low, high = x - thickness / 2, x + thickness / 2
        found = [i for i, (a, _, b, _) in enumerate(pieces) if a < high - 1e-6 and low < b - 1e-6] or \
            [i for i, (a, _, b, _) in enumerate(pieces) if a - 1e-6 <= x <= b + 1e-6]
        if len(found) == 1:
            return found[0], False

        def lowest(index: int) -> float:
            a, za, b, zb = pieces[index]
            return min(za + (zb - za) * (v - a) / (b - a) for v in (low, high))
        return min(found, key=lowest), True

    def sloped(self, index: int) -> bool:
        _, z0, _, z1 = self.segments()[index]
        return abs(z1 - z0) > 1e-6

    def lowest(self, x0: float, x1: float) -> float:
        return min(self.top_at(x) for x in [x0, x1] + [x for x, _ in self.points if x0 < x < x1])

    def role(self, index: int) -> str:
        return f"{self.prefix}{index + 1}"

    def angle(self, index: int) -> float:
        x0, z0, x1, z1 = self.segments()[index]
        return math.degrees(math.atan2(z1 - z0, x1 - x0))


def _global(design: Design) -> Contour:
    return Contour(design.root, design.top or ((0.0, design.height), (design.width, design.height)))


def segments(design: Design) -> list[tuple[float, float, float, float]]:
    """The top contour's straight pieces (x0, z0, x1, z1), left to right; one flat piece without a contour."""
    return _global(design).segments()


def top_at(design: Design, x: float) -> float:
    """The height of the top contour at ``x`` (mm from the left)."""
    return _global(design).top_at(x)


def segment_over(design: Design, x0: float, x1: float) -> int | None:
    return _global(design).segment_over(x0, x1)


def segment_at(design: Design, x: float, thickness: float = 0.0) -> tuple[int, bool]:
    return _global(design).segment_at(x, thickness)


def sloped(design: Design, index: int) -> bool:
    return _global(design).sloped(index)


def top_owner(design: Design, space_id: str) -> str | None:
    """The space whose contour a space reaches up to (itself, or one it was split from with no line above it), or
    None: under a flat top."""
    spaces = {s.id: s for s in design.spaces}
    current = spaces[space_id]
    while True:
        if current.top or (current.id == design.root and design.top):
            return current.id
        if not current.parent:
            return None
        parent = spaces[current.parent]
        divider = design.divider(parent.divider)
        if divider.axis == "z" and divider.low == current.id:
            return None
        if "top" in dict(parent.edges):
            return None
        current = parent


def under_top(design: Design, space_id: str) -> bool:
    """Whether a space reaches up to a top contour (no line above it in the spaces it was split from)."""
    return top_owner(design, space_id) is not None


def contour_of(design: Design, solved: "Layout", space_id: str) -> Contour | None:
    """The contour a space reaches up to, in the canvas's frame."""
    owner = top_owner(design, space_id)
    return solved.tops.get(owner) if owner else None


def side_dividers(design: Design, space_id: str) -> dict[str, str]:
    """{side: divider} of the sides of a space that are divider lines (the nearest line on each side)."""
    found: dict[str, str] = {}
    spaces = {s.id: s for s in design.spaces}
    child = spaces[space_id]
    while child.parent:
        parent = spaces[child.parent]
        divider = next(d for d in design.dividers if d.id == parent.divider)
        side = ("right" if divider.axis == "x" else "top") if divider.low == child.id else \
            ("left" if divider.axis == "x" else "bottom")
        found.setdefault(side, divider.id)
        child = parent
    return found


# ---------------------------------------------------------------------------------------------- operations
def _replaced(design: Design, space: Space) -> Design:
    return replace(design, spaces=tuple(space if s.id == space.id else s for s in design.spaces))


def split(design: Design, space_id: str, axis: str, rule: str = "ratio", value: float = 0.5,
          kind: str = "reference", thickness: float = 18.0) -> Design:
    """The space split in two by a new divider; the space keeps its identity as the parent of the two new ones."""
    if design.space(space_id).function == VOID:
        raise ValueError(tr("{space} is an empty place outside the furniture: grow a part into it.", space=space_id))
    return _split(design, space_id, axis, rule, value, kind, thickness)


def _split(design: Design, space_id: str, axis: str, rule: str, value: float, kind: str = "reference",
           thickness: float = 18.0, ref: str = "") -> Design:
    space = design.space(space_id)
    if space.divider:
        raise ValueError(tr("{space} is split already; split one of its spaces.", space=space_id))
    low, high = f"S{design.next_space}", f"S{design.next_space + 1}"
    divider = Divider(f"D{design.next_divider}", space_id, axis, rule, value, kind, thickness, low, high, ref)
    function = VOID if space.function == VOID else "open"        # an empty place splits into empty places
    spaces = [replace(s, divider=divider.id, function="open", shelves=0, fronts=0, hinge="auto") if s.id == space_id
              else s for s in design.spaces] + [Space(low, space_id, function=function),
                                                Space(high, space_id, function=function)]
    covers = tuple(replace(c, spaces=tuple(m for m in c.spaces if m != space_id) + (low, high))
                   if space_id in c.spaces else c for c in design.covers)      # both halves stay behind the door
    return replace(design, spaces=tuple(spaces), dividers=design.dividers + (divider,),
                   next_space=design.next_space + 2, next_divider=design.next_divider + 1, covers=covers,
                   history=design.history + (f"split {space_id} by {divider.id}: {low} | {high}",))


def split_equal(design: Design, space_id: str, axis: str, count: int, kind: str = "reference",
                thickness: float = 18.0) -> Design:
    """The space shared out into ``count`` equal spaces (equal clear widths or heights, panels taken off): a chain of
    ``equal`` dividers, each splitting the space on the high side of the one before."""
    if isinstance(count, bool) or not isinstance(count, int) or not 2 <= count <= MAX_EQUAL:
        raise ValueError(tr("A space is shared out into 2–{count} equal spaces.", count=MAX_EQUAL))
    current = space_id
    for remaining in range(count, 1, -1):
        design = split(design, current, axis, "equal", remaining, kind, thickness)
        current = design.divider(f"D{design.next_divider - 1}").high
    return design


def lone_equal(design: Design, divider_id: str) -> bool:
    """Whether a line of equal spaces is alone (two equal spaces, no chain): moved, nothing else stops being equal."""
    divider = design.divider(divider_id)
    if divider.rule != "equal" or int(divider.value) != 2:
        return False
    parent = design.space(divider.space).parent
    above = design.divider(design.space(parent).divider) if parent else None
    return not (above and above.rule == "equal" and above.high == divider.space)


def merge(design: Design, divider_id: str) -> Design:
    """The divider taken away: the two spaces on its sides become their parent again (their identities retired). Only
    a divider whose two spaces are not split themselves."""
    divider = design.divider(divider_id)
    low, high = design.space(divider.low), design.space(divider.high)
    if low.divider or high.divider:
        raise ValueError(tr("Merge the spaces inside {space} first.", space=low.id if low.divider else high.id))
    if (low.function == VOID) != (high.function == VOID):
        raise ValueError(tr("{divider} separates the furniture from the empty place round it: grow the part or remove "
                            "it instead.", divider=divider_id))
    leaning = [d.id for d in design.dividers if d.rule == ALIGN and d.ref == divider_id]
    if leaning:
        raise ValueError(tr("{lines} stand in line with {divider}: make them independent first.",
                            lines=", ".join(leaning), divider=divider_id))
    spaces = [replace(s, divider="") if s.id == divider.space else s for s in design.spaces
              if s.id not in (low.id, high.id)]
    covers = []
    for item in design.covers:
        inside = {low.id, high.id} & set(item.spaces)
        if inside == {low.id, high.id}:
            rest = tuple(m for m in item.spaces if m not in inside) + (divider.space,)
            if len(rest) > 1:
                covers.append(replace(item, spaces=rest))
            else:                               # the door over just the merged space: its own doors
                spaces = [replace(s, function="doors", fronts=item.fronts, hinge=item.hinge,
                                  shelves=0) if s.id == divider.space else s for s in spaces]
        elif not inside:
            covers.append(item)
    return replace(design, spaces=tuple(spaces), dividers=tuple(d for d in design.dividers if d.id != divider_id),
                   covers=tuple(covers), history=design.history + (f"merge {divider_id} into {divider.space}: {low.id}, {high.id} retired",))


def move(design: Design, divider_id: str, value: float, rule: str | None = None, ref: str | None = None) -> Design:
    """The divider at another distance, width or share (typed or dragged), or in line with another line (``align``,
    ``ref``: joined to it — it follows that line from now on)."""
    divider = design.divider(divider_id)
    rule = rule or divider.rule
    moved = replace(divider, value=value, rule=rule, ref=(ref if ref is not None else divider.ref) if rule == ALIGN
                    else "")
    return replace(design, dividers=tuple(moved if d.id == divider_id else d for d in design.dividers))


def set_divider(design: Design, divider_id: str, kind: str, thickness: float | None = None) -> Design:
    divider = design.divider(divider_id)
    changed = replace(divider, kind=kind, thickness=divider.thickness if thickness is None else thickness)
    return replace(design, dividers=tuple(changed if d.id == divider_id else d for d in design.dividers))


def set_outer(design: Design, side: str, thickness: float | None) -> Design:
    """A panel on a side of the outer boundary (None: no panel)."""
    return set_edge(design, "S1", side, thickness)


def set_edge(design: Design, space_id: str, side: str, thickness: float | None) -> Design:
    """A space's own panel on one of its sides (None: none); for S1 the outer boundary's."""
    if side not in EDGE_SIDES:
        raise ValueError(tr("The outer boundary takes panels on its left, right, bottom, top and back."))
    edges = dict(design.own_edges(space_id))
    if thickness is None:
        edges.pop(side, None)
    else:
        edges[side] = thickness
    if space_id == "S1":
        return replace(design, outer=tuple(edges.items()))
    return _replaced(design, replace(design.space(space_id), edges=tuple(edges.items())))


def set_function(design: Design, space_id: str, function: str, shelves: int = 0, fronts: int = 0,
                 hinge: str = "auto") -> Design:
    """What a space is for: open, shelves, doors (``fronts`` 1–2, ``hinge``; shelves behind them) or drawers
    (``fronts`` of them); no number of fronts gives one door or three drawers."""
    space = design.space(space_id)
    if space.divider:
        raise ValueError(tr("{space} is split: give a function to one of its spaces.", space=space_id))
    if space.function == VOID or function == VOID:
        raise ValueError(tr("{space} is an empty place outside the furniture: grow a part into it.", space=space_id))
    if function in ("doors", "drawers") and design.cover_of(space_id) is not None:
        raise ValueError(tr("{space} is behind the common door {door}: take the common door off first.",
                            space=space_id, door=design.cover_of(space_id).name))
    if function in ("doors", "drawers") and not fronts:
        fronts = 1 if function == "doors" else 3
    return _replaced(design, replace(space, function=function, shelves=shelves, fronts=fronts, hinge=hinge))


def cover(design: Design, spaces: Any, fronts: int = 1, hinge: str = "auto") -> Design:
    """One common door (``fronts`` 2: two side by side) over several spaces whose rectangles make one rectangle. Their
    own doors or drawers give way (shelves stay); a common door they were behind goes. A split space stands for the
    spaces inside it."""
    members: list[str] = []
    for space_id in spaces:
        stack = [space_id]
        while stack:
            current = design.space(stack.pop())
            if current.divider:
                divider = design.divider(current.divider)
                stack += [divider.low, divider.high]
            elif current.function != VOID and current.id not in members:
                members.append(current.id)
    if len(members) < 2:
        raise ValueError(tr("Select two spaces or more for a common door (Shift + click adds a space)."))
    item = Cover(tuple(members), fronts, hinge)
    changed = []
    for space in design.spaces:
        if space.id in item.spaces and space.function in ("doors", "drawers"):
            space = replace(space, function="shelves" if space.shelves else "open", fronts=0, hinge="auto")
        changed.append(space)
    kept = tuple(c for c in design.covers if not set(c.spaces) & set(item.spaces))
    return replace(design, spaces=tuple(changed), covers=kept + (item,),
                   history=design.history + (f"cover {item.name}",))


def uncover(design: Design, space_id: str) -> Design:
    """The common door a space is behind taken off (the spaces stay open or with their shelves)."""
    found = design.cover_of(space_id)
    if found is None:
        raise ValueError(tr("{space} is not behind a common door.", space=space_id))
    return replace(design, covers=tuple(c for c in design.covers if c is not found),
                   history=design.history + (f"uncover {found.name}",))


def cover_box(design: Design, solved: "Layout", item: Cover) -> tuple[float, float, float, float]:
    """(x0, x1, z0, z1) of the rectangle a common door covers (its spaces' rectangles together)."""
    boxes = [rect(solved, m) for m in item.spaces]
    return (min(b[0] for b in boxes), max(b[1] for b in boxes), min(b[2] for b in boxes), max(b[3] for b in boxes))


def board_slack(design: Design) -> float:
    """How far two spaces' edges may differ and still be one edge: an arm's board stands centred on a shared panel's
    line, so its rectangle reaches half a board further."""
    found = [t for _, t in design.outer] + [d.thickness for d in design.dividers if d.kind == "shared"] + \
        [t for s in design.spaces for _, t in s.edges]
    return max(found, default=0.0) + 0.5


def cover_edges(design: Design, solved: "Layout", item: Cover) -> dict[str, list[str]]:
    """{side: the spaces of a common door along that side of its rectangle} (within ``board_slack``)."""
    x0, x1, z0, z1 = cover_box(design, solved, item)
    slack = board_slack(design)
    found: dict[str, list[str]] = {}
    for side, index, edge in (("left", 0, x0), ("right", 1, x1), ("bottom", 2, z0), ("top", 3, z1)):
        found[side] = [m for m in item.spaces if abs(rect(solved, m)[index] - edge) <= slack]
    return found


def _check_covers(design: Design, solved: "Layout") -> None:
    seen: set[str] = set()
    for item in design.covers:
        for member in item.spaces:
            space = design.space(member)
            if space.divider or space.function == VOID:
                raise ValueError(tr("{space} is not a space of the furniture that a door can cover.", space=member))
            if space.function in ("doors", "drawers"):
                raise ValueError(tr("{space} has fronts of its own: it cannot also be behind the common door {door}.",
                                    space=member, door=item.name))
            if member in seen:
                raise ValueError(tr("{space} is behind two common doors.", space=member))
            seen.add(member)
        if not _one_rectangle([rect(solved, m) for m in item.spaces], board_slack(design)):
            raise ValueError(tr("{spaces} do not make one rectangle together: a common door covers spaces side by side "
                                "or one above the other that fill a rectangle.", spaces=", ".join(item.spaces)))


def _one_rectangle(boxes: list, slack: float) -> bool:
    """Whether rectangles (x0, x1, z0, z1) fill one rectangle, their edges taken as one within ``slack``."""
    def snapped(values: list[float]) -> list[float]:
        found: list[float] = []
        for value in sorted(values):
            if not found or value - found[-1] > slack:
                found.append(value)
        return found

    xs = snapped([b[i] for b in boxes for i in (0, 1)])
    zs = snapped([b[i] for b in boxes for i in (2, 3)])

    def at(values: list[float], value: float) -> float:
        return min(values, key=lambda v: abs(v - value))

    cells = [(at(xs, b[0]), at(xs, b[1]), at(zs, b[2]), at(zs, b[3])) for b in boxes]
    for a, b in zip(xs, xs[1:]):
        for c, d in zip(zs, zs[1:]):
            x, z = (a + b) / 2, (c + d) / 2
            if sum(1 for x0, x1, z0, z1 in cells if x0 <= x <= x1 and z0 <= z <= z1) != 1:
                return False
    return True


def set_fronts(design: Design, **settings: Any) -> Design:
    """The canvas's front settings (``Fronts``: fit, gap, thickness, handle, handle_spacing, box_thickness)."""
    unknown = set(settings) - set(Fronts.__dataclass_fields__)
    if unknown:
        raise ValueError(tr("Unknown front setting: {name}", name=", ".join(sorted(unknown))))
    changed = {k: v for k, v in settings.items() if v is not None}
    return replace(design, fronts=replace(design.fronts, **changed))


def set_space(design: Design, space_id: str, depth: float | None = None, min_width: float | None = None,
              min_height: float | None = None) -> Design:
    """A space's own depth (0: its parent's) and the clearance it keeps at least (None: unchanged)."""
    space = design.space(space_id)
    return _replaced(design, replace(space, depth=space.depth if depth is None else depth,
                                     min_width=space.min_width if min_width is None else min_width,
                                     min_height=space.min_height if min_height is None else min_height))


def resize(design: Design, width: float | None = None, height: float | None = None,
           depth: float | None = None) -> Design:
    """Another size; a top contour keeps its points, the last at the new width and the highest at the new height."""
    width = design.width if width is None else width
    height = design.height if height is None else height
    top = design.top
    if top:
        points = [list(p) for p in top]
        points[-1][0] = width
        rise = height - design.height
        points = [(x, z + rise if abs(z - design.height) < 1e-6 else z) for x, z in points]
        top = tuple(points)
    return replace(design, width=width, height=height, depth=design.depth if depth is None else depth, top=top)


PUSH_SIDES = ("left", "right", "top")


def push_line(design: Design, item: str) -> str:
    """The line a push of ``item`` moves: a line in line with another moves that one (they move together)."""
    if item in PUSH_SIDES:
        return ""
    divider, seen = design.divider(item), set()
    while divider.rule == ALIGN and divider.id not in seen:
        seen.add(divider.id)
        divider = design.divider(divider.ref)
    return divider.id


def push(design: Design, item: str, by: float, rule: str | None = None) -> Design:
    """Push / pull: a line (``D3``) or a side of the furniture (``left``, ``right``, ``top``) moved by
    ``by`` mm (+ to the right / up). Every other line stays where it is in the room — only the spaces on both sides of
    what moved change size; each line keeps its kind of relation (its value is found again), equal spaces stay equal
    and a line in line with another follows it. The pushed line keeps a distance (a share or equal spaces become the
    clear width before it, or ``rule``). Pulled on the left, the furniture grows to the left: its origin moves by
    ``by`` (``services.canvas.placed``). Refused (ValueError, with the reason) where a space would get too small."""
    if item not in PUSH_SIDES:
        item = push_line(design, item)
    if not math.isfinite(by) or abs(by) < 1e-9:
        return design
    solved = layout(design)
    places = {d.id: solved.lines[d.id].at.value for d in design.dividers}
    width, height, top = design.width, design.height, design.top
    shift = 0.0
    if item == "right":
        width += by
    elif item == "left":
        width, shift = width - by, -by
    elif item == "top":
        height += by
    else:
        places[item] += by
    if top and item in ("right", "top"):        # as ``resize``: the last point at the width, the highest ones rise
        top = tuple((width if i == len(top) - 1 else x, z + by if item == "top" and abs(z - design.height) < 1e-6
                     else z) for i, (x, z) in enumerate(top))
    elif top:                                   # pulled on the left: the contour moves with the furniture
        top = ((0.0, top[0][1]),) + tuple((x + shift, z) for x, z in top[1:])
    for divider in design.dividers:
        if divider.axis == "x":
            places[divider.id] += shift
    spaces = {s.id: s for s in design.spaces}
    pads = {sid: [(r.clear[k][0].value - r.outer[k][0].value, r.clear[k][1].value - r.outer[k][1].value)
                  for k in (0, 2)] for sid, r in solved.regions.items()}
    bounds = {design.root: [[0.0, width], [design.plinth, height]]}
    found: dict[str, float] = {}
    changed: dict[str, Divider] = {}
    pending, waiting = [design.root], 0
    while pending:
        space = spaces[pending.pop(0)]
        if not space.divider:
            continue
        divider = design.divider(space.divider)
        if divider.rule == ALIGN and divider.ref not in found:
            waiting += 1
            if waiting > len(pending) + 1:
                raise ValueError(tr("{divider} stands in line with {ref}, which stands in line with it.",
                                    divider=divider.id, ref=divider.ref))
            pending.append(space.id)
            continue
        waiting = 0
        k = 0 if divider.axis == "x" else 1
        low, high = bounds[space.id][k]
        clear_low, clear_high = low + pads[space.id][k][0], high + pads[space.id][k][1]
        half = divider.panel() / 2
        kind = divider.rule
        if divider.id == item and kind not in DISTANCE_RULES:
            kind = rule or "width_low"
        if kind == "equal":
            n = int(divider.value)
            at = clear_low + (clear_high - clear_low - (n - 1) * divider.panel()) / n + half
            value = divider.value
        elif kind == ALIGN:
            at, value = found[divider.ref] + divider.value, divider.value
        else:
            at = places[divider.id]
            if kind == "from_low":
                value = at - low
            elif kind == "from_high":
                value = high - at
            elif kind == "width_low":
                value = at - clear_low - half - dict(spaces[divider.low].edges).get(
                    "right" if divider.axis == "x" else "top", 0.0)
            elif kind == "width_high":
                value = clear_high - at - half - dict(spaces[divider.high].edges).get(
                    "left" if divider.axis == "x" else "bottom", 0.0)
            elif kind == "ratio":
                value = (at - low) / (high - low) if high - low > 1e-9 else -1.0
            else:
                raise ValueError(tr("A divider stands at a distance from the left or bottom, from the right or top, or "
                                    "at a share of the space."))
            value = round(value, 6)
        if not low + 1e-6 < at < high - 1e-6:
            raise ValueError(tr("{divider} would stand outside {space}.", divider=divider.id, space=space.id))
        found[divider.id] = at
        if (kind, value) != (divider.rule, divider.value):
            changed[divider.id] = replace(divider, rule=kind, value=value)
        for child, end in ((divider.low, 1), (divider.high, 0)):
            pair = [list(p) for p in bounds[space.id]]
            pair[k][end] = at
            bounds[child] = pair
            pending.append(child)
    return replace(design, width=width, height=height, top=top,
                   dividers=tuple(changed.get(d.id, d) for d in design.dividers))


SIZE_SIDES = ("auto", "high", "low", "both")     # which side of a space moves when its size is typed


def size_sides(design: Design, space_id: str, axis: str) -> tuple[str, str]:
    """(low, high): what moves the left / bottom and the right / top side of a space — the nearest line there, or a
    side of the furniture ("left", "right", "top"; "" for the floor, which does not move)."""
    found = side_dividers(design, space_id)
    if axis == "x":
        return found.get("left", "left"), found.get("right", "right")
    return found.get("bottom", ""), found.get("top", "top")


def size_side(design: Design, space_id: str, axis: str, side: str = "auto") -> str:
    """The side ``auto`` means: a line on the right / top, else a line on the left / bottom (the furniture keeps its
    size), else the furniture's own right side / top."""
    if side not in SIZE_SIDES:
        raise ValueError(tr("The side that moves is auto, high (right / top), low (left / bottom) or both."))
    if side != "auto":
        return side
    low, high = size_sides(design, space_id, axis)
    lines = {d.id for d in design.dividers}
    return "high" if high in lines else "low" if low in lines else "high"


def clear_size(design: Design, space_id: str, axis: str, solved: "Layout | None" = None) -> float:
    low, high = (solved or layout(design)).regions[space_id].clear[INDEX[axis]]
    return high.value - low.value


def size_space(design: Design, space_id: str, width: float | None = None, height: float | None = None,
               width_side: str = "auto", height_side: str = "auto") -> tuple[Design, float]:
    """(design, origin shift): a space given another clear width and / or height, typed. One of its sides moves
    (``size_sides``: the line there or a side of the furniture; ``both``: each half), pushed as by the mouse
    (``push``): the space beside it gives or takes the difference, every other line stays where it is. A line of equal
    spaces moved keeps the clear width before it; where the others then share out again, it moves on until the size
    is right. The shift (mm along x) is how far the furniture's origin moves when its left side does. Refused with the
    reason where a space would get too small, or the bottom on the floor would have to move."""
    space = design.space(space_id)
    if space.function == VOID:
        raise ValueError(tr("{space} is an empty place outside the furniture: grow a part into it.", space=space_id))
    shift = 0.0
    for axis, size, side in (("x", width, width_side), ("z", height, height_side)):
        if size is None:
            continue
        size = _number(size, tr("The clear size of a space"), 1.0, SIZE_RANGE[1])
        try:
            design, moved = _size_axis(design, space_id, axis, size, side)
        except ValueError as exc:
            raise ValueError(_size_limit(design, space_id, axis, size, side, str(exc))) from exc
        shift += moved
    return design, shift


def _size_axis(design: Design, space_id: str, axis: str, size: float, side: str) -> tuple[Design, float]:
    side = size_side(design, space_id, axis, side)
    low, high = size_sides(design, space_id, axis)
    moves = {"high": ((high, 1.0),), "low": ((low, -1.0),), "both": ((low, -0.5), (high, 0.5))}[side]
    if not all(item for item, _ in moves):
        raise ValueError(tr("The bottom of {space} stands on the floor: give it its height from the top (or raise "
                            "the bottom panel over a plinth).", space=space_id))
    shift, gain = 0.0, 1.0                  # gain: how much of a push the size takes (less where equal spaces share)
    for _ in range(6):
        gap = size - clear_size(design, space_id, axis)
        if abs(gap) < 0.05:
            break
        before = clear_size(design, space_id, axis)
        for item, share in moves:
            by = round(gap * share / gain, 3)
            design = push(design, item, by)
            if item == "left":
                shift += by
        taken = clear_size(design, space_id, axis) - before
        if abs(taken) < 1e-6:
            raise ValueError(tr("{space} cannot take another size this way: move the other side.", space=space_id))
        gain *= taken / gap
    return design, shift


def _size_limit(design: Design, space_id: str, axis: str, size: float, side: str, reason: str) -> str:
    """Why a typed size does not fit, with the largest (smallest) size that does this way (to 0.5 mm)."""
    good = clear_size(design, space_id, axis)
    bad = size
    try:
        _size_axis(design, space_id, axis, good + (0.5 if size > good else -0.5), side)
    except ValueError:
        return reason                           # it cannot move this way at all
    while abs(bad - good) > 0.5:
        middle = round((good + bad) / 2 * 2) / 2
        if middle in (good, bad):
            break
        try:
            _size_axis(design, space_id, axis, middle, side)
            good = middle
        except ValueError:
            bad = middle
    word = tr("wide") if axis == "x" else tr("high")
    limit = tr("at most {size} mm {word}", size=f"{good:g}", word=word) if size > good else \
        tr("at least {size} mm {word}", size=f"{good:g}", word=word)
    return tr("{space} can be {limit} this way: {reason}", space=space_id, limit=limit, reason=reason)


def side_board(design: Design, space_id: str, side: str) -> tuple[str, float] | None:
    """(key, thickness) of the board on one side of a space's clear part — its own panel, an outer panel, a shared
    panel — or None where the side is a reference line (or the outer boundary) without a board."""
    current = space_id
    while True:
        edges = dict(design.edges_of(current))
        if side in edges:
            return edge_key(design, current, side), edges[side]
        space = design.space(current)
        if not space.parent:
            return None
        parent = design.space(space.parent)
        divider = design.divider(parent.divider)
        axis = "x" if side in ("left", "right") else "z"
        if divider.axis == axis and ((side in ("right", "top") and divider.low == current)
                                     or (side in ("left", "bottom") and divider.high == current)):
            return (divider.id, divider.thickness) if divider.kind == "shared" else None
        current = parent.id


def edge_key(design: Design, space_id: str, side: str) -> str:
    """The key of the board on a side of a space: ``outer:<side>`` for the body and the spaces round it (the outer
    boards keep their keys when an arm grows), ``S<n>:<side>`` for the others."""
    return f"outer:{side}" if space_id in design.chain() else f"{space_id}:{side}"


def rect(solved: "Layout", space_id: str) -> tuple[float, float, float, float]:
    """(x0, x1, z0, z1) of a space's rectangle (its outer bounds, mm)."""
    pairs = solved.regions[space_id].outer
    return pairs[0][0].value, pairs[0][1].value, pairs[2][0].value, pairs[2][1].value


def neighbours(design: Design, solved: "Layout", space_id: str, side: str) -> list[str]:
    """The leaves across one side of a space, touching it along more than a point."""
    x0, x1, z0, z1 = rect(solved, space_id)
    found = []
    for leaf in design.leaves():
        if leaf.id == space_id:
            continue
        a0, a1, b0, b1 = rect(solved, leaf.id)
        if side in ("left", "right"):
            touch = abs((a1 if side == "left" else a0) - (x0 if side == "left" else x1)) < 1e-6 \
                and min(z1, b1) - max(z0, b0) > 1e-6
        else:
            touch = abs((b1 if side == "bottom" else b0) - (z0 if side == "bottom" else z1)) < 1e-6 \
                and min(x1, a1) - max(x0, a0) > 1e-6
        if touch:
            found.append(leaf.id)
    return found


BAND = THICKNESS_RANGE[1] / 2           # mm: a neighbour touching no more than this is only its board's edge


def outside(design: Design, solved: "Layout", space_id: str, side: str) -> bool:
    """Whether a side of a space is on the furniture's contour: only the bounding box or empty places across it (an
    arm's board lying over the end of the side, in line with a shared panel, does not count)."""
    x0, x1, z0, z1 = rect(solved, space_id)
    for other in neighbours(design, solved, space_id, side):
        if design.space(other).function == VOID:
            continue
        a0, a1, b0, b1 = rect(solved, other)
        touch = min(z1, b1) - max(z0, b0) if side in ("left", "right") else min(x1, a1) - max(x0, a0)
        if touch > BAND:
            return False
    return True


def _sloping_above(spaces: dict, leaf: str, owner: str) -> bool:
    """Whether a space between a leaf and an owner (not the owner) has a top contour of its own: the owner's top
    board then stops at it — the section's own top follows its slope."""
    current = spaces[leaf]
    while current.parent and current.parent != owner:
        current = spaces[current.parent]
        if current.top:
            return True
    return False


def _contour(design: Design) -> dict[str, dict[str, float]]:
    """{space: {side: thickness}} of the outer boards along the furniture's outline. Without empty places the root
    has them all (the boundary as ever); else a side lying wholly on the outline belongs to the largest space it bounds,
    a side partly on it goes down to the spaces that are (a leaf partly on it still gets the whole board: a step); a
    shared panel already on the line is the board there."""
    return _contour_of(design)


@lru_cache(maxsize=128)
def _contour_of(design: Design) -> dict[str, dict[str, float]]:
    outer = dict(design.outer)
    if not outer:
        return {}
    if all(s.function != VOID for s in design.leaves()):
        return {design.root: outer}
    solved = layout(design, contour=False)
    spaces = {s.id: s for s in design.spaces}
    owners: dict[str, dict[str, float]] = {}
    index = {"left": 0, "right": 1, "bottom": 2, "top": 3}

    def leaves(space_id: str) -> list[str]:
        space = spaces[space_id]
        if not space.divider:
            return [space_id]
        divider = design.divider(space.divider)
        return leaves(divider.low) + leaves(divider.high)

    def touching(space_id: str, side: str) -> list[str]:
        edge = rect(solved, space_id)[index[side]]
        return [leaf for leaf in leaves(space_id) if abs(rect(solved, leaf)[index[side]] - edge) < 1e-6]

    def exposed(leaf: str, side: str) -> float:
        """How much of a leaf's side lies on the outline (not against an occupied space)."""
        x0, x1, z0, z1 = rect(solved, leaf)
        length = (z1 - z0) if side in ("left", "right") else (x1 - x0)
        for other in neighbours(design, solved, leaf, side):
            if spaces[other].function == VOID:
                continue
            a0, a1, b0, b1 = rect(solved, other)
            touch = min(z1, b1) - max(z0, b0) if side in ("left", "right") else min(x1, a1) - max(x0, a0)
            if touch > BAND:
                length -= touch
        return length

    def assign(space_id: str, side: str) -> None:
        space = spaces[space_id]
        if space.function == VOID and not space.divider:
            return
        if side in dict(space.edges):
            return
        if side == "back":
            if all(spaces[leaf].function != VOID for leaf in leaves(space_id)):
                owners.setdefault(space_id, {})[side] = outer[side]
                return
        else:
            line = side_dividers(design, space_id).get(side)
            if line and design.divider(line).kind == "shared":
                return
            along = touching(space_id, side)
            sloping = side == "top" and any(spaces[leaf].top or _sloping_above(spaces, leaf, space_id)
                                            for leaf in along if leaf != space_id)
            whole = 0.0 if sloping else sum((rect(solved, leaf)[1] - rect(solved, leaf)[0]) if side in ("top", "bottom")
                        else (rect(solved, leaf)[3] - rect(solved, leaf)[2]) for leaf in along)
            box = rect(solved, space_id)
            full = (box[1] - box[0]) if side in ("top", "bottom") else (box[3] - box[2])
            if all(spaces[leaf].function != VOID for leaf in along) and abs(whole - full) < 1e-6 and \
                    all(exposed(leaf, side) >= (rect(solved, leaf)[1] - rect(solved, leaf)[0]
                                                 if side in ("top", "bottom") else
                                                 rect(solved, leaf)[3] - rect(solved, leaf)[2]) - BAND
                        for leaf in along):
                owners.setdefault(space_id, {})[side] = outer[side]
                return
        if space.divider:
            divider = design.divider(space.divider)
            for child in (divider.low, divider.high):
                if side == "back" or abs(rect(solved, child)[index[side]] - rect(solved, space_id)[index[side]]) \
                        < 1e-6:
                    assign(child, side)
        elif side != "back" and exposed(space_id, side) > BAND:
            owners.setdefault(space_id, {})[side] = outer[side]

    for side in outer:
        assign(design.root, side)
    for space in design.spaces:             # and where a space meets an empty place inside (an arm over a gap)
        if space.divider:
            divider = design.divider(space.divider)
            faces = ("right", "left") if divider.axis == "x" else ("top", "bottom")
            for child, side in zip((divider.low, divider.high), faces):
                if side in outer:
                    assign(child, side)
    return owners


def _connected(design: Design, solved: "Layout") -> None:
    """The occupied spaces make one piece: every one touches another (no arm floating in the bounding box)."""
    occupied = [s.id for s in design.occupied()]
    if len(occupied) <= 1 or len(occupied) == len(design.leaves()):
        return
    seen, todo = {occupied[0]}, [occupied[0]]
    while todo:
        current = todo.pop()
        for side in ("left", "right", "bottom", "top"):
            for other in neighbours(design, solved, current, side):
                if other not in seen and design.space(other).function != VOID:
                    seen.add(other)
                    todo.append(other)
    if len(seen) != len(occupied):
        raise ValueError(tr("The furniture would fall apart into pieces: {spaces} would touch nothing.",
                            spaces=", ".join(s for s in occupied if s not in seen)))


def _wrap(design: Design, side: str, need: float) -> Design:
    """The bounding box ``need`` mm larger on one side: a wrapper space (the new root) split into the old root and an
    empty strip by a line standing where the old root's side was. Its board there becomes that line's shared panel —
    an upright (a level for an arm up) — keeping its key's part (``renamed``); the old root keeps its inside size."""
    wrapper, strip = f"S{design.next_space}", f"S{design.next_space + 1}"
    line = f"D{design.next_divider}"
    axis = "z" if side == "top" else "x"
    size = design.height if axis == "z" else design.width
    board = dict(design.edges_of(design.root)).get(side)
    half = board / 2 if board else 0.0
    at = half if side == "left" else size - half          # the middle of the old side board, before the strip
    low, high = (strip, design.root) if side == "left" else (design.root, strip)
    kept: dict[str, float] = {}                 # the outline's board there carried by some spaces only (an arm's side):
    if not board:                               # theirs from now on, so it stays between them and what grows beyond
        solved = layout(design)
        edge = {"left": 0.0, "right": design.width, "top": design.height}[side]
        kept = {sid: sides[side] for sid, sides in _contour(design).items() if side in sides and
                abs(rect(solved, sid)[{"left": 0, "right": 1, "top": 3}[side]] - edge) < 1e-6}
    spaces = [replace(s, parent=wrapper) if s.id == design.root else
              replace(s, edges=tuple(dict(s.edges, **{side: kept[s.id]}).items())) if s.id in kept else s
              for s in design.spaces]
    spaces += [Space(wrapper, "", line), Space(strip, wrapper, function=VOID)]
    width = design.width + (need if axis == "x" else 0.0)
    height = design.height + (need if axis == "z" else 0.0)
    position = need + at if side == "left" else at
    rule = "from_high" if side == "left" else "from_low"
    value = (width if axis == "x" else height) - position if side == "left" else position
    renamed = design.renamed + ((edge_key(design, design.root, side), line),) if board else design.renamed
    top = design.top
    if top and axis == "x":                    # the top contour reaches over the strip, level with its end
        points = [(x + (need if side == "left" else 0.0), z) for x, z in top]
        top = tuple([(0.0, points[0][1])] + points if side == "left" else points + [(width, points[-1][1])])
    wrapped = replace(design, width=width, height=height, root=wrapper, spaces=tuple(spaces), renamed=renamed, top=top,
                      dividers=design.dividers + (Divider(line, wrapper, axis, rule, value,
                                                          "shared" if board else "reference", board or 18.0, low,
                                                          high),),
                      next_space=design.next_space + 2, next_divider=design.next_divider + 1,
                      history=design.history + (f"wrap {low} | {high} in {wrapper} by {line}",))
    # The old root keeps its inside: the line's rule the clear size of the old root (it follows when typed).
    solved = layout(wrapped)
    clear = solved.regions[design.root].clear[0 if axis == "x" else 2]
    keep = round(clear[1].value - clear[0].value, 6)
    turned = Divider(line, wrapper, axis, "width_high" if side == "left" else "width_low", keep,
                     "shared" if board else "reference", board or 18.0, low, high)
    return replace(wrapped, dividers=wrapped.dividers[:-1] + (turned,))


def _void_round(design: Design, solved: "Layout", box: tuple[float, float, float, float], along: int,
                slack: tuple[float, float]) -> tuple[str, float, float] | None:
    """(the empty place, the low and high end along the arm's edge) holding a rectangle; its two ends may stop up to
    ``slack`` short, where a neighbour's board already lies (two arms one above the other share it)."""
    x0, x1, z0, z1 = box
    c0, c1 = (z0, z1) if along == 2 else (x0, x1)
    for leaf in design.leaves():
        if leaf.function != VOID:
            continue
        a0, a1, b0, b1 = rect(solved, leaf.id)
        across = (a0 - 1e-6 <= x0 and x1 <= a1 + 1e-6) if along == 2 else (b0 - 1e-6 <= z0 and z1 <= b1 + 1e-6)
        v0, v1 = (b0, b1) if along == 2 else (a0, a1)
        low, high = max(v0, c0), min(v1, c1)
        if across and low - c0 <= slack[0] + 1e-6 and c1 - high <= slack[1] + 1e-6 and high - low > MIN_SPACE:
            return leaf.id, low, high
    return None


def _board_to_line(design: Design, space_id: str, side: str, line: str, thickness: float) -> Design:
    """The outline board on a side of a space made the shared panel of the line there, in the same place (the line
    moves half the board into the space, to the board's middle); the board's part goes with it (``renamed``)."""
    divider = design.divider(line)
    inward = 1 if side in ("left", "bottom") else -1          # the space is on the line's high side when it is left
    shift = inward * thickness / 2
    if divider.rule == ALIGN or divider.rule == "from_low":
        value = divider.value + shift
    elif divider.rule == "from_high":
        value = divider.value - shift
    else:
        return design                                       # a share or equal spaces: left as they are
    moved = replace(divider, kind="shared", thickness=thickness, value=value)
    return replace(design, dividers=tuple(moved if d.id == line else d for d in design.dividers),
                   renamed=design.renamed + ((edge_key(design, space_id, side), line),))


def grow(design: Design, space_id: str, side: str, size: float) -> Design:
    """An arm out of one side of a space on the furniture's contour: a new space beside it, as high (as wide) as the
    space, ``size`` mm out. Its own panels stand in line with the boards round the space (a shared panel continues as
    the arm's board, centred the same), its edges aligned with the lines there, its far side and its back as the
    space's. The bounding box grows when the arm reaches out of it; the rest of the new strip stays empty."""
    space = design.space(space_id)
    if space.divider or space.function == VOID:
        raise ValueError(tr("An arm grows out of a space that is not split (and not an empty place)."))
    if side not in GROW_SIDES:
        raise ValueError(tr("An arm grows to the left, to the right, up or down."))
    if side == "top" and under_top(design, space_id):
        raise ValueError(tr("The top is sloped: an arm grows up only from a flat top. Grow it to a side."))
    size = _number(size, tr("The length of an arm"), MIN_SPACE, SIZE_RANGE[1])
    first = design.next_space
    solved = layout(design)
    if not outside(design, solved, space_id, side):
        raise ValueError(tr("The {side} of {space} is not on the outside of the furniture: grow from a side that is.",
                            side=tr(side), space=space_id))
    axis = 0 if side in ("left", "right") else 2
    along = 2 if axis == 0 else 0
    sides = ("bottom", "top") if along == 2 else ("left", "right")
    x0, x1, z0, z1 = rect(solved, space_id)
    span = (z0, z1) if along == 2 else (x0, x1)
    lines = side_dividers(design, space_id)
    outer = dict(design.outer)
    ends = []                   # (coordinate, the line it stands in line with, offset, the board there)
    for end, end_side in enumerate(sides):
        board = side_board(design, space_id, end_side)
        line = lines.get(end_side, "")
        offset = 0.0
        if board and line and board[0] == line:             # a shared panel: the arm's board centred on its line
            offset = (-1 if end == 0 else 1) * outer.get(end_side, 0.0) / 2
        ends.append((span[end] + offset, line, offset, max(board[1] if board else 0.0, outer.get(end_side, 0.0))))
    near = {"right": x1, "left": x0, "top": z1, "bottom": z0}[side]
    inward = -1 if side in ("left", "bottom") else 1
    line = lines.get(side)
    if line and design.divider(line).kind == "shared":     # measured from the outer face of the upright there
        near += inward * design.divider(line).thickness / 2
    far = near + inward * size
    limit = design.height if axis == 2 else design.width
    floor = solved.regions[design.root].outer[2][0].value
    need = {"left": 0.0 - far, "bottom": floor - far}.get(side, far - limit)
    if side == "bottom" and need > 1e-6:
        raise ValueError(tr("The arm would reach under the floor: make it shorter."))
    shift = 0.0
    if need > 1e-6:
        design = _wrap(design, side, need)
        shift = need if side == "left" else 0.0
    elif line and design.divider(line).kind != "shared" and side in outer and \
            side in dict(design.edges_of(space_id)):
        # Into an empty place inside: the board on that side stays, as the shared panel of the line it stood on.
        design = _board_to_line(design, space_id, side, line, outer[side])
    if shift:                   # a strip on the left moves everything right in the canvas's frame
        far = far + shift
        if along == 0:
            ends = [(c + shift, line, offset, board) for c, line, offset, board in ends]
    solved = layout(design)
    x0, x1, z0, z1 = rect(solved, space_id)
    near = {"right": x1, "left": x0, "top": z1, "bottom": z0}[side]       # the old side is an upright now
    low, high = sorted((near, far))
    box = (low, high, ends[0][0], ends[1][0]) if axis == 0 else (ends[0][0], ends[1][0], low, high)
    found = _void_round(design, solved, box, along, tuple(end[3] or 0.0 for end in ends))
    if found is None:
        raise ValueError(tr("The arm would run into another part of the furniture: make it shorter or grow it from "
                            "another side."))
    current = found[0]
    for end in (0, 1):          # an end that stops at a neighbour's board: no board of its own, no line there
        if abs(found[1 + end] - ends[end][0]) > 1e-6:
            ends[end] = (found[1 + end], "", 0.0, None)
    axis_name = "x" if along == 0 else "z"
    for end in (0, 1):          # cut the empty place along the arm's two edges, in line with the space's
        coordinate, line, offset, _ = ends[end]
        a0, a1, b0, b1 = rect(solved, current)
        v0, v1 = (b0, b1) if along == 2 else (a0, a1)
        if v0 + 1e-6 < coordinate < v1 - 1e-6:
            rule, value = (ALIGN, offset) if line else ("from_low", coordinate - v0)
            design = _split(design, current, axis_name, rule, value, "reference", 18.0, line)
            cut = design.divider(f"D{design.next_divider - 1}")
            current = cut.high if end == 0 else cut.low
            solved = layout(design)
    a0, a1, b0, b1 = rect(solved, current)
    c0, c1 = (a0, a1) if axis == 0 else (b0, b1)
    if abs((c1 if side in ("left", "bottom") else c0) - near) > 1e-6:
        raise ValueError(tr("The arm would run into another part of the furniture: make it shorter or grow it from "
                            "another side."))
    if c0 + 1e-6 < far < c1 - 1e-6:           # its far end: a distance from the space it grew from
        across = "x" if axis == 0 else "z"
        if side in ("left", "bottom"):
            design = _split(design, current, across, "from_high", c1 - far)
            current = design.divider(f"D{design.next_divider - 1}").high
        else:
            design = _split(design, current, across, "from_low", far - c0)
            current = design.divider(f"D{design.next_divider - 1}").low
    depth_pair = solved.regions[space_id].outer[1] if space_id in solved.regions else None
    depth = depth_pair[1].value - depth_pair[0].value if depth_pair else 0.0
    arm = replace(design.space(current), function="open", depth=depth if depth < design.depth - 1e-6 else 0.0)
    design = _replaced(design, arm)
    design = replace(design, history=design.history + (f"grow {current} out of {space_id} to the {side}",))
    return _renumbered(design, first, current)


def _renumbered(design: Design, first: int, arm: str) -> Design:
    """The spaces an operation made (from ``S<first>``) numbered again so the one the user sees (``arm``) comes first:
    after S2 and S3 an arm is S4, the wrapper, the strip and the empty places round it take the numbers after it."""
    import re
    made = sorted((s.id for s in design.spaces if int(s.id[1:]) >= first), key=lambda i: (i != arm, int(i[1:])))
    names = {old: f"S{first + n}" for n, old in enumerate(made)}
    if all(old == new for old, new in names.items()):
        return design

    def name(text: str) -> str:
        return re.sub(r"\bS(\d+)\b", lambda m: names.get(m.group(0), m.group(0)), text)

    spaces = tuple(replace(s, id=name(s.id), parent=name(s.parent)) for s in design.spaces)
    dividers = tuple(replace(d, space=name(d.space), low=name(d.low), high=name(d.high)) for d in design.dividers)
    return replace(design, spaces=spaces, dividers=dividers, root=name(design.root),
                   history=tuple(name(h) for h in design.history),
                   renamed=tuple(tuple(name(k) for k in pair) for pair in design.renamed),
                   joins=tuple(tuple(name(k) for k in pair) for pair in design.joins),
                   origins=tuple(tuple(name(k) for k in pair) for pair in design.origins),
                   covers=tuple(replace(c, spaces=tuple(name(m) for m in c.spaces)) for c in design.covers))


def remove(design: Design, space_id: str) -> Design:
    """A space taken out of the furniture — an arm, a part of one, a hole through the body: it becomes an empty place
    and the outline's boards go round it; empty places side by side fold into one and an empty strip at the edge of
    the bounding box goes. S1 itself and the spaces inside a space with panels of its own stay."""
    space = design.space(space_id)
    if space_id == "S1":
        raise ValueError(tr("The body S1 itself cannot be removed: remove its parts or the arms."))
    if space.divider or space.function == VOID:
        raise ValueError(tr("Remove a space that is not split."))
    current = space
    while current.parent:
        current = design.space(current.parent)
        if current.edges:
            raise ValueError(tr("{space} is part of {owner}, whose panels would stand in the air: merge or split it "
                                "instead.", space=space_id, owner=current.id))
    if design.cover_of(space_id) is not None:   # the common door it was behind goes with it
        design = replace(design, covers=tuple(c for c in design.covers if space_id not in c.spaces))
    design = _replaced(design, replace(space, function=VOID, shelves=0, fronts=0, hinge="auto", edges=(), depth=0.0,
                                       min_width=0.0, min_height=0.0))
    design = replace(design, history=design.history + (f"remove {space_id}",))
    return _collapse(design)


def _collapse(design: Design) -> Design:
    """Empty places side by side folded into one; a space split into something and an empty strip running the whole
    height (width) of the bounding box at its edge gives the strip back (the bounding box gets smaller)."""
    folded = True
    while folded:
        folded = False
        for divider in design.dividers:
            low, high = design.space(divider.low), design.space(divider.high)
            if low.function == high.function == VOID and not low.divider and not high.divider:
                design = merge(design, divider.id)
                design = _replaced(design, replace(design.space(divider.space), function=VOID))
                folded = True
                break
        if folded:
            continue
        solved = layout(design)
        box = rect(solved, design.root)
        for wrapper in design.spaces:
            if not wrapper.divider or wrapper.id == "S1" or wrapper.edges:
                continue
            divider = design.divider(wrapper.divider)
            low, high = design.space(divider.low), design.space(divider.high)
            empty = [s for s in (low, high) if s.function == VOID and not s.divider]
            if len(empty) != 1:
                continue
            strip, keep = empty[0], (high if empty[0] is low else low)
            x0, x1, z0, z1 = rect(solved, strip.id)
            if divider.axis == "x":
                whole = abs(z0 - box[2]) < 1e-6 and abs(z1 - box[3]) < 1e-6 and \
                    (abs(x1 - box[1]) < 1e-6 or abs(x0 - box[0]) < 1e-6)
                removed = x1 - x0 - divider.panel() / 2      # the upright's half on the strip side: the side again
            else:
                whole = abs(x0 - box[0]) < 1e-6 and abs(x1 - box[1]) < 1e-6 and abs(z1 - box[3]) < 1e-6
                removed = z1 - z0 - divider.panel() / 2
            if not whole:
                continue
            spaces = tuple(replace(s, parent=wrapper.parent) if s.id == keep.id else s for s in design.spaces
                           if s.id not in (wrapper.id, strip.id))
            dividers = []
            for line in design.dividers:
                if line.id == divider.id:
                    continue
                if wrapper.id in (line.low, line.high):        # the wrapper's place in its parent: the kept space's
                    measured = (line.rule in ("from_low", "width_low") and line.low == wrapper.id) or \
                        (line.rule in ("from_high", "width_high") and line.high == wrapper.id)
                    line = replace(line, low=keep.id if line.low == wrapper.id else line.low,
                                   high=keep.id if line.high == wrapper.id else line.high,
                                   value=line.value - removed if measured else line.value)
                dividers.append(line)
            back = [(new, old) for old, new in design.renamed if new == divider.id]     # the upright a side again
            top = design.top
            if top and divider.axis == "x":           # the contour gives the strip back too
                left = abs(x0 - box[0]) < 1e-6
                points = [(x - removed, z) if left else (x, z) for x, z in top
                          if (x >= removed - 1e-6 if left else x <= design.width - removed + 1e-6)]
                top = tuple(points)
            design = replace(design, spaces=spaces, dividers=tuple(dividers), renamed=design.renamed + tuple(back),
                             root=keep.id if design.root == wrapper.id else design.root, top=top,
                             width=design.width - (removed if divider.axis == "x" else 0.0),
                             height=design.height - (removed if divider.axis == "z" else 0.0),
                             history=design.history + (f"fold {strip.id} out of {wrapper.id}",))
            folded = True
            break
    return design


def body_left(design: Design) -> float:
    """Where the body S1 starts from the left of the bounding box (an arm on the left moves it right)."""
    return rect(layout(design), "S1")[0]


def set_plinth(design: Design, plinth: float) -> Design:
    """The gap under the outer bottom panel (0: on the floor). The sides keep reaching the floor; every space starts
    above it, so the shelves, the doors and the drawers keep their own rules over the raised bottom."""
    return replace(design, plinth=plinth)


def set_section_top(design: Design, space_id: str, points: Any) -> Design:
    """A section's own top contour (an arm's slope, a side at an angle) from points (x, height) in the canvas's frame
    over the section, from its left side to its right one; () or every point at its top: flat. It follows the section
    when the section moves or grows (kept as shares of its width and drops below its top)."""
    if space_id == design.root:
        return set_top(design, points)
    space = design.space(space_id)
    x0, x1, _, z1 = rect(layout(design), space_id)
    found = tuple((float(x), float(z)) for x, z in (points or ()))
    if found and (abs(found[0][0] - x0) > 0.5 or abs(found[-1][0] - x1) > 0.5):
        raise ValueError(tr("A section's top contour runs from its left side to its right one, its highest point at "
                            "its top."))
    top = tuple((round((x - x0) / (x1 - x0), 9), round(z1 - z, 6)) for x, z in found)
    return _replaced(design, replace(space, top=top))


def set_top(design: Design, points: Any) -> Design:
    """The top contour (phase 4): points (x, height) from the left side to the right one — a slope under a roof, a
    knee wall and a slope, a ridge; () or every point at the height: flat. The boundary takes the highest point's
    height. The sides and the dividers end against it (cut to the slope), the shelves stay under its lowest point."""
    points = tuple(tuple(p) for p in (points or ()))
    height = max((float(z) for _, z in points), default=design.height)
    return replace(design, height=height, top=points)


# ---------------------------------------------------------------------------------------------- aligned, joined boards
@dataclass(frozen=True)
class Board:
    """A board seen from the front that can be aligned and joined: ``ref`` (``D4`` a shared panel, ``S7:bottom`` a
    space's board) and ``key`` (its part's); ``axis`` across its thickness (``z`` a level board, ``x`` an upright), its
    middle and thickness, its ends along its length (``low``, ``high``: x for a level board, z for an upright), its front
    and back, and the line it stands on (``line``, "" on the floor or the boundary) with its middle ``offset`` from it."""
    ref: str
    key: str
    centre: float
    thickness: float
    low: float
    high: float
    front: float
    back: float
    line: str
    offset: float
    axis: str = "z"


@dataclass(frozen=True)
class Joint:
    """Two boards in line joined through the shared panel between them (``low`` on its left or below it, ``high`` on
    its right or above it): a level board through an upright, an upright through a level board."""
    low: Board
    high: Board
    crossing: str


SIDE_WORDS = {"z": ("left", "right"), "x": ("below", "above")}


def ref_of(design: Design, key: str) -> str:
    """The board a key stands for, as a join names it: ``D4``, ``S7:bottom`` (``outer:<side>``: the space of the body's
    chain that has that board)."""
    if ":" not in key:
        design.divider(key)
        return key
    owner, side = key.split(":", 1)
    if owner == "outer":
        found = next((s for s in design.chain() if side in dict(design.edges_of(s))), None)
        if found is None:
            raise ValueError(tr("The furniture has no {side} panel.", side=tr(side)))
        return f"{found}:{side}"
    return key


def key_of(design: Design, ref: str) -> str:
    if ":" not in ref:
        return ref
    space, side = ref.split(":", 1)
    return edge_key(design, space, side)


def _free(design: Design) -> bool:
    return design.root != "S1" or any(s.function == VOID for s in design.spaces)


def board(design: Design, solved: "Layout", key: str) -> Board:
    """A board by its key (or its ref): a shared panel (level, or an upright), or the bottom or the flat top of a
    space."""
    ref = ref_of(design, key)
    if ":" not in ref:
        divider = design.divider(ref)
        if divider.kind != "shared":
            raise ValueError(tr("{divider} is a reference line, no board: make it a shared panel first.",
                                divider=ref))
        clear = solved.regions[divider.space].clear
        low, high = upright_span(design, solved, ref) if divider.axis == "x" else \
            (clear[0][0].value, clear[0][1].value)
        return Board(ref, ref, solved.lines[ref].at.value, divider.thickness, low, high, clear[1][0].value,
                     clear[1][1].value, ref, 0.0, divider.axis)
    space_id, side = ref.split(":", 1)
    if side not in ("bottom", "top"):
        raise ValueError(tr("A side of a space is not joined: an upright that runs through a shelf is a shared panel "
                            "(a line made a panel)."))
    thickness = dict(design.edges_of(space_id)).get(side)
    if thickness is None:
        raise ValueError(tr("{space} has no {side} panel.", space=space_id, side=tr(side)))
    if side == "top" and top_owner(design, space_id) is not None:
        raise ValueError(tr("A board along a sloped top is not aligned or joined."))
    x0, x1, z0, z1 = rect(solved, space_id)
    centre = z0 + thickness / 2 if side == "bottom" else z1 - thickness / 2
    region = solved.regions[space_id]
    low, high = region.clear[0][0].value, region.clear[0][1].value
    if _free(design) and side not in dict(design.space(space_id).edges):     # an outline board: its run's ends
        from .faces import _run_ends
        first, last = _run_ends(design, solved, space_id, side)
        low, high = solved.regions[first].clear[0][0].value, solved.regions[last].clear[0][1].value
    line = side_dividers(design, space_id).get(side, "")
    return Board(ref, edge_key(design, space_id, side), centre, thickness, low, high, region.outer[1][0].value,
                 region.outer[1][1].value, line, centre - solved.lines[line].at.value if line else 0.0)


def board_list(design: Design, solved: "Layout") -> list[Board]:
    """Every board of the design that can be aligned and joined (shared panels, the bottoms and flat tops of the
    spaces)."""
    found = []
    refs = [d.id for d in design.dividers if d.kind == "shared"]
    refs += [f"{s.id}:{side}" for s in design.spaces if s.function != VOID
             for side, _ in design.edges_of(s.id) if side in ("bottom", "top")]
    for ref in refs:
        try:
            found.append(board(design, solved, ref))
        except ValueError:
            continue
    return found


def upright_span(design: Design, solved: "Layout", divider_id: str) -> tuple[float, float]:
    """(bottom, top) of a shared upright: the clear height of the space it splits, from the floor when it stands on it
    (no board under it beside an empty place), up to the top contour over it."""
    divider = design.divider(divider_id)
    region = solved.regions[divider.space]
    low, high = region.clear[2][0].value, region.clear[2][1].value
    floor = solved.regions[design.root].outer[2][0].value
    if _free(design) and side_board(design, divider.space, "bottom") is None and \
            abs(region.outer[2][0].value - floor) < 1e-6:
        low = solved.outer[2][0].value
    reach = contour_of(design, solved, divider.space)
    if reach is not None:
        high = min(high, reach.top_at(solved.lines[divider_id].at.value))
    return low, high


def _crossing(design: Design, solved: "Layout", low: Board, high: Board) -> str | None:
    """The shared panel two boards in line end against from both sides, running past them on both sides."""
    across = "x" if low.axis == "z" else "z"
    for divider in design.dividers:
        if divider.axis != across or divider.kind != "shared":
            continue
        at, half = solved.lines[divider.id].at.value, divider.thickness / 2
        if abs(at - half - low.high) > 1e-6 or abs(at + half - high.low) > 1e-6:
            continue
        if across == "x":
            start, end = upright_span(design, solved, divider.id)
        else:
            clear = solved.regions[divider.space].clear[0]
            start, end = clear[0].value, clear[1].value
        if start + 1.0 < low.centre - low.thickness / 2 and low.centre + low.thickness / 2 < end - 1.0:
            return divider.id
    return None


def joints(design: Design, solved: "Layout | None" = None) -> list[Joint]:
    """Every join of the design, checked: two boards in line (one middle, one thickness, one front) on both sides of a
    shared panel across them that runs past them; a join that no longer holds is refused with the reason."""
    if not design.joins:
        return []
    solved = solved or layout(design)
    found = []
    for first, second in design.joins:
        try:
            a, b = board(design, solved, first), board(design, solved, second)
        except ValueError as exc:
            raise ValueError(tr("{a} and {b} are joined: {reason} Separate them first.", a=first, b=second,
                                reason=str(exc))) from exc
        low, high = sorted((a, b), key=lambda item: item.low)
        if a.axis != b.axis or abs(a.centre - b.centre) > 1e-6 or abs(a.thickness - b.thickness) > 1e-6:
            raise ValueError(tr("{a} and {b} are joined but no longer in line (one plane, one thickness): align them or "
                                "separate them.", a=a.key, b=b.key))
        if abs(a.front - b.front) > 1e-6 or abs(a.back - b.back) > THICKNESS_RANGE[1] + 1e-6:
            raise ValueError(tr("{a} and {b} are not as deep: a board running through is one depth.", a=a.key,
                                b=b.key))
        crossing = _crossing(design, solved, low, high) if low.line or high.line else None
        if crossing is None:
            raise ValueError(tr("{a} and {b} do not meet at a shared panel between them that runs past them: two "
                                "boards are joined only through one.", a=low.key, b=high.key))
        found.append(Joint(low, high, crossing))
    for ends in ([j.low.ref for j in found], [j.high.ref for j in found]):
        if len(set(ends)) != len(ends):
            raise ValueError(tr("A board is joined once on each of its ends."))
    for joint in found:                         # a panel runs through at a crossing, or is cut there: not both
        if any(joint.crossing in (j.low.ref, j.high.ref) and {joint.low.ref, joint.high.ref} & {j.crossing}
               for j in found):
            raise ValueError(tr("Two joins cross at one place: one board runs through there, the other is cut."))
    return found


def joined(design: Design, solved: "Layout | None" = None) -> list[list[Board]]:
    """The boards made one, each run from its low end to its high end (the first join's first board names the part)."""
    found = joints(design, solved)
    runs: list[list[Board]] = []
    for joint in found:
        left = next((run for run in runs if run[-1].ref == joint.low.ref), None)
        right = next((run for run in runs if run[0].ref == joint.high.ref), None)
        if left and right:
            left.extend(right)
            runs.remove(right)
        elif left:
            left.append(joint.high)
        elif right:
            right.insert(0, joint.low)
        else:
            runs.append([joint.low, joint.high])
    return runs


def run_key(design: Design, run: list[Board]) -> str:
    """The key of the part a run of joined boards is: the board named first in the design's joins."""
    refs = {b.ref for b in run}
    first = next(ref for pair in design.joins for ref in pair if ref in refs)
    return key_of(design, first)


def joined_key(design: Design, key: str) -> str:
    """The part a board's key is made as: its own, or the key of the run it is joined into."""
    try:
        ref = ref_of(design, key)
        for run in joined(design):
            if any(b.ref == ref for b in run):
                return run_key(design, run)
    except (ValueError, KeyError):
        pass
    return key


def _linked(design: Design, a: Board, b: Board) -> bool:
    """Whether the lines of two boards keep them in line (one line, or one in line with the other)."""
    if not a.line or not b.line:
        return False
    if a.line == b.line:
        return True
    return any(design.divider(x).rule == ALIGN and design.divider(x).ref == y for x, y in ((a.line, b.line),
                                                                                           (b.line, a.line)))


def align(design: Design, key: str, to: str) -> Design:
    """A board moved in line with another (their middles in one plane): the line it stands on follows the other's from
    now on (``align``); a board on the floor or on the boundary cannot move by itself."""
    solved = layout(design)
    moving, target = board(design, solved, key), board(design, solved, to)
    if moving.ref == target.ref:
        raise ValueError(tr("A board is in line with itself."))
    if moving.axis != target.axis:
        raise ValueError(tr("A level board is aligned with a level board, an upright with an upright."))
    if not moving.line:
        raise ValueError(tr("{key} stands on the floor or on the boundary and cannot move by itself: align {to} to it "
                            "instead.", key=moving.key, to=target.key))
    if moving.line == target.line:
        if abs(moving.centre - target.centre) < 1e-6:
            return design
        raise ValueError(tr("{key} and {to} stand on the same line.", key=moving.key, to=target.key))
    if target.line:
        return move(design, moving.line, round(target.offset - moving.offset, 6), ALIGN, target.line)
    divider = design.divider(moving.line)
    low = solved.regions[divider.space].outer[INDEX[divider.axis]][0].value
    return move(design, moving.line, round(target.centre - moving.offset - low, 6), "from_low")


def join(design: Design, key: str, other: str) -> Design:
    """Two boards made one running through the shared panel between them (a level board through an upright, an upright
    through a level board); the other comes in line with the first (or the first with the other, when the other
    cannot move). The panel across is cut there; no space changes."""
    solved = layout(design)
    a, b = board(design, solved, key), board(design, solved, other)
    if a.ref == b.ref:
        raise ValueError(tr("A board is in line with itself."))
    if a.axis != b.axis:
        raise ValueError(tr("A level board is aligned with a level board, an upright with an upright."))
    if any({a.ref, b.ref} == set(pair) for pair in design.joins):
        return design
    if not _linked(design, a, b):
        try:
            design = align(design, b.ref, a.ref)
        except ValueError as first:
            try:
                design = align(design, a.ref, b.ref)
            except ValueError:
                if abs(a.centre - b.centre) > 1e-6:
                    raise first
    return replace(design, joins=design.joins + ((a.ref, b.ref),),
                   history=design.history + (f"join {a.ref} and {b.ref}",))


def separate(design: Design, key: str) -> Design:
    """A board taken out of the runs it is joined into: the boards are separate again (they stay in line). A board
    whose part went into the run comes back with that part's settings (``origins``)."""
    ref = ref_of(design, key)
    kept = tuple(pair for pair in design.joins if ref not in pair)
    if len(kept) == len(design.joins):
        raise ValueError(tr("{key} is not joined to another board.", key=key))
    runs = joined(design)
    origins = dict(design.origins)
    for run in runs:
        if any(b.ref == ref for b in run):
            whole = run_key(design, run)
            for item in run:
                if item.key != whole:
                    origins[item.key] = whole
    return replace(design, joins=kept, origins=tuple(sorted(origins.items())),
                   history=design.history + (f"separate {ref}",))


def partners(design: Design, key: str) -> list[tuple[str, str, float]]:
    """[(key, "left" / "right" / "below" / "above", mm it moves)] of the boards a board can be joined to: across the
    shared panel at either of its ends, the nearest first."""
    solved = layout(design)
    try:
        own = board(design, solved, key)
    except (ValueError, KeyError):
        return []
    words = SIDE_WORDS[own.axis]
    found = []
    for other in board_list(design, solved):
        if other.ref == own.ref or other.axis != own.axis or \
                any({own.ref, other.ref} == set(pair) for pair in design.joins):
            continue
        side = words[1] if other.low > own.high else words[0] if other.high < own.low else ""
        if not side:
            continue
        try:
            join(design, own.ref, other.ref)
        except ValueError:
            continue
        found.append((other.key, side, round(other.centre - own.centre, 1)))
    return sorted(found, key=lambda item: abs(item[2]))


# ---------------------------------------------------------------------------------------------- solving
@dataclass(frozen=True)
class Region:
    """A space's bounds in the canvas's frame (x across, y into the depth, z up): ``outer`` its rectangle (its own
    depth), ``clear`` what is left inside the panels on its boundaries; each a (low, high) pair of ``Lin`` per axis."""
    id: str
    outer: tuple[tuple[Lin, Lin], ...]
    clear: tuple[tuple[Lin, Lin], ...]


@dataclass(frozen=True)
class Line:
    """A divider's place: the plane ``axis = at`` across the clear part of the space it splits."""
    id: str
    axis: str
    at: Lin
    span: tuple[tuple[Lin, Lin], ...]       # the clear bounds of the space it splits (its own axis unused)


@dataclass
class Layout:
    regions: dict[str, Region] = field(default_factory=dict)
    lines: dict[str, Line] = field(default_factory=dict)
    outer: tuple[tuple[Lin, Lin], ...] = ()
    tops: dict[str, Contour] = field(default_factory=dict)     # the contours, by the space they belong to


def _section_contour(space: Space, outer: tuple) -> Contour:
    """A section's own contour in the canvas's frame, checked: points 50 mm apart, above its bottom, slopes 5–85°."""
    (x0, x1), _, (z0, z1) = [(lo.value, hi.value) for lo, hi in outer]
    points = tuple((round(x0 + u * (x1 - x0), 6), round(z1 - d, 6)) for u, d in space.top)
    for (a, za), (b, zb) in zip(points, points[1:]):
        if b - a < MIN_SPACE - 1e-6:
            raise ValueError(tr("The top contour of {space}: its points at least {gap} mm apart.", space=space.id,
                                gap=f"{MIN_SPACE:g}"))
        if abs(zb - za) > 1e-6 and not MIN_SLOPE <= math.degrees(math.atan(abs(zb - za) / (b - a))) <= MAX_SLOPE:
            raise ValueError(tr("A slope of the top contour is {low}–{high}°.", low=f"{MIN_SLOPE:g}",
                                high=f"{MAX_SLOPE:g}"))
    if any(z < z0 + MIN_SPACE - 1e-6 for _, z in points):
        raise ValueError(tr("The top contour of {space} would come down within {gap} mm of its bottom.",
                            space=space.id, gap=f"{MIN_SPACE:g}"))
    return Contour(space.id, points, f"{space.id.lower()}_top")


def native_values(design: Design) -> dict[str, float]:
    """The canvas's native properties and their values: Width, Height, Depth and a length per distance divider."""
    values = {"Width": design.width, "Height": design.height, "Depth": design.depth}
    values.update({d.property: d.value for d in design.dividers if d.property})
    return values


def _own_edges(space_id: str, edges: tuple, outer: list, clear: list) -> list:
    """The clear bounds after the space's own panels (they stand inside its rectangle, at its sides)."""
    clear = [list(pair) for pair in clear]
    for side, thickness in edges:
        axis, end = SIDE_SLOT[side]
        edge = outer[axis][end]
        clear[axis][end] = edge + thickness if end == 0 else edge - thickness
    return clear


def layout(design: Design, path: str = "", values: dict[str, float] | None = None, contour: bool = True) -> Layout:
    """Every space's bounds and every divider's place, each value with its FreeCAD expression over the canvas's
    properties (``path``: the parameter object's name; "" gives constants). Refused when a space comes out smaller than
    its minimum clearance or ``MIN_SPACE``, or a divider leaves its space."""
    values = {**native_values(design), **(values or {})}

    def prop(name: str) -> Lin:
        return Lin.native(f"{path}.{name}", values[name]) if path else Lin.constant(values[name])

    zero = Lin.constant(0.0)
    outer = ((zero, prop("Width")), (zero, prop("Depth")), (zero, prop("Height")))
    result = Layout(outer=outer)
    spaces = {s.id: s for s in design.spaces}
    dividers = {d.id: d for d in design.dividers}
    root = (outer[0], outer[1], (Lin.constant(design.plinth), outer[2][1]))      # above the plinth
    root_clear = _own_edges(design.root, design.edges_of(design.root, contour), [list(p) for p in root],
                            [list(p) for p in root])
    result.regions[design.root] = Region(design.root, root, tuple(tuple(pair) for pair in root_clear))
    if design.top:
        result.tops[design.root] = _global(design)
    elif spaces[design.root].top:
        result.tops[design.root] = _section_contour(spaces[design.root], root)
    pending = [design.root]
    waiting = 0
    while pending:
        region = result.regions[pending.pop(0)]
        space = spaces[region.id]
        if space.divider and dividers[space.divider].rule == ALIGN:     # after the line it stands in line with
            divider = dividers[space.divider]
            ref = dividers.get(divider.ref)
            if ref is None or ref.axis != divider.axis:
                raise ValueError(tr("{divider} stands in line with {ref}, which is no such line any more.",
                                    divider=divider.id, ref=divider.ref))
            if ref.id not in result.lines:
                waiting += 1
                if waiting > len(pending) + 1:
                    raise ValueError(tr("{divider} stands in line with {ref}, which stands in line with it.",
                                        divider=divider.id, ref=divider.ref))
                pending.append(region.id)
                continue
        waiting = 0
        _check(region, space, design, contour, result.tops)
        if not space.divider:
            continue
        divider = dividers[space.divider]
        axis = INDEX[divider.axis]
        low, high = region.outer[axis]
        clear_low, clear_high = region.clear[axis]
        half = divider.panel() / 2
        if divider.rule == "from_low":
            at = low + prop(divider.property)
        elif divider.rule == "from_high":
            at = high - prop(divider.property)
        elif divider.rule == "width_low":        # the clear size inside the low space's own panel there too
            own = dict(spaces[divider.low].edges).get("right" if divider.axis == "x" else "top", 0.0)
            at = clear_low + prop(divider.property) + half + own
        elif divider.rule == "width_high":
            own = dict(spaces[divider.high].edges).get("left" if divider.axis == "x" else "bottom", 0.0)
            at = clear_high - prop(divider.property) - half - own
        elif divider.rule == "equal":
            n = int(divider.value)
            at = clear_low + (clear_high - clear_low - (n - 1) * divider.panel()).scale(1.0 / n) + half
        elif divider.rule == ALIGN:
            at = result.lines[divider.ref].at + divider.value
        else:
            at = low + (high - low).scale(divider.value)
        if not low.value + 1e-6 < at.value < high.value - 1e-6:
            raise ValueError(tr("{divider} would stand outside {space}.", divider=divider.id, space=space.id))
        result.lines[divider.id] = Line(divider.id, divider.axis, at, region.clear)
        for child_id, below in ((divider.low, True), (divider.high, False)):
            child = spaces[child_id]
            outer_pair = [list(pair) for pair in region.outer]
            clear_pair = [list(pair) for pair in region.clear]
            if below:
                outer_pair[axis] = [low, at]
                clear_pair[axis] = [clear_low, at - half]
            else:
                outer_pair[axis] = [at, high]
                clear_pair[axis] = [at + half, clear_high]
            if child.depth:                     # shallower than its parent: from the front to its own depth
                front = outer_pair[1][0]
                if child.depth > outer_pair[1][1].value - front.value + 1e-6:
                    raise ValueError(tr("{space} cannot be deeper than the space it was split from.", space=child.id))
                outer_pair[1][1] = front + child.depth
                clear_pair[1][1] = outer_pair[1][1] if outer_pair[1][1].value < clear_pair[1][1].value \
                    else clear_pair[1][1]
            clear_pair = _own_edges(child_id, design.edges_of(child_id, contour), outer_pair, clear_pair)
            result.regions[child_id] = Region(child_id, tuple(tuple(p) for p in outer_pair),
                                              tuple(tuple(p) for p in clear_pair))
            if child.top:
                result.tops[child_id] = _section_contour(child, result.regions[child_id].outer)
            pending.append(child_id)
    return result


def _check(region: Region, space: Space, design: Design | None = None, contour: bool = True,
           tops: dict | None = None) -> None:
    words = (tr("wide"), tr("deep"), tr("high"))
    minimum = (max(MIN_SPACE, space.min_width), MIN_SPACE, max(MIN_SPACE, space.min_height))
    clear = [(low.value, high.value) for low, high in region.clear]
    owner = top_owner(design, space.id) if design is not None else None
    reach = (tops or {}).get(owner) if owner else None
    if reach is not None:
        (x0, x1), (z0, _) = clear[0], clear[2]
        if "back" in dict(design.edges_of(space.id, contour)) and reach.segment_over(x0, x1) is None:
            raise ValueError(tr("The back panel of {space} would lie under two pieces of the top contour: split the "
                                "space with a vertical line at the corner, and give each part its own back.",
                                space=space.id))
        lowest = min(reach.top_at(x0), reach.top_at(x1)) - z0
        if not space.divider and lowest < minimum[2] - 1e-6:
            raise ValueError(tr("{space} would be {size} mm {word} under the top contour: a space must be at least "
                                "{minimum} mm.", space=space.id, size=f"{round(lowest, 1):g}", word=tr("high"),
                                minimum=f"{minimum[2]:g}"))
        index = reach.segment_over(x0, x1)
        if "top" in dict(space.edges) and (index is None or reach.sloped(index)):
            raise ValueError(tr("A board does not lie along a sloped top: take the top panel off (the sides and the "
                                "dividers are cut to the slope)."))
    for (low, high), word, least in zip(region.clear, words, minimum):
        if high.value - low.value < least - 1e-6:
            raise ValueError(tr("{space} would be {size} mm {word}: a space must be at least {minimum} mm.",
                                space=region.id, size=f"{round(high.value - low.value, 1):g}", word=word,
                                minimum=f"{least:g}"))
