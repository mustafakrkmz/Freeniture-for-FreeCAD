"""Doors and drawers on the canvas (Freeniture Tuvali, phase 3). Pure Python: no FreeCAD, no Qt.

A space whose function is ``doors`` or ``drawers`` gets its fronts from the canvas's front settings (``Fronts``):

* **Where a front stands.** Over the boards round the space (``overlay``): its edges are the space's rectangle less half
  the gap — a front covers the canvas's outer panels and its own panels fully, and half of a panel shared with the
  space beside it, so two neighbouring fronts never meet; or inside the space (``inset``): its clear opening less the
  gap, the shelves and the drawer boxes behind it. Two doors share the width, drawers the height (equal fronts, the gap
  between them). Every front and drawer box is a cell of the canvas (role ``s3_f1``, ``s5_b2``) with its FreeCAD
  expressions, and its boards are bound parts on that cell — a divider typed in the property editor moves them too.
* **Under a slope.** A door reaching up to a sloped (or lower) top is cut to it: its top edge runs along the piece of
  the top contour over it (``top``: that piece's face, ``edge``: the cut edge), less the gap (and the board along the
  slope, inset). One door hangs on the taller of its sides when it is free to choose; the hinges and the handle stay
  on the door's real edges. A door under a corner of the contour, a flap hinged at a sloped top and drawers under a
  slope are refused with the reason.
* **What a door hangs on.** The board on its hinge side (the space's own panel, a shared panel, or the outer
  boundary's) — found through the design's tree, never by a face number. A door whose hinge side has no board, a
  drawer without a board on both sides, a door too short for two hinges or a space too shallow for a runner is
  refused with the reason (``check``).
* **What is drilled** (``plan``), with the cabinets' own rules and dimensions (``domain.drilling``): the hinge cups in
  the door and the mounting plate holes in the board it hangs on (positions by ``hinge_positions``, the count of a
  production rule or by the door height, moved off the shelves in their way, staggered when a door hangs on the other
  face of the same panel), the handle holes, the runner holes in the boards beside a drawer and in its box, the box
  screws and the front screws. The hinge (straight arm, half crank, inset crank) follows how far the door covers its
  board. The holes go into the bound parts' joints, so the drilling plan, the hole list, the CNC programs, the hardware
  list and the cost read them like any other joint.
"""
from collections import Counter
from dataclasses import dataclass, field
import math
from typing import Any, Callable

from mobilya.i18n import tr
from mobilya.domain.bound.geometry import Lin
from mobilya.domain.cabinet import (
    DRAWER_BOTTOM_CLEARANCE, DRAWER_REAR_CLEARANCE, DRAWER_SLIDE_CLEARANCE, DRAWER_TOP_CLEARANCE,
    STANDARD_SLIDE_LENGTHS,
)
from .design import Contour, Cover, Design, Layout, contour_of, cover_edges, rect, side_board

BOX_BOTTOM = 8.0            # mm: a drawer box's bottom, nailed under its walls (the cabinets' default)
MIN_BOX = 60.0              # mm: the lowest drawer box
MIN_FRONT = 80.0            # mm: the narrowest front
FRONT_SIDES = ("left", "right", "bottom", "top")
OPPOSITE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}
DOOR_WORDS = {"left": "on the left", "right": "on the right", "top": "at the top", "bottom": "at the bottom"}
SIDE_WORDS = {"left": "left", "right": "right", "bottom": "bottom", "top": "top"}


@dataclass(frozen=True)
class Cell:
    """A front or a drawer box: where it stands (``box``: x, y, z as (low, high) ``Lin`` pairs, canvas frame)."""
    key: str                    # its part: "S3:door1", "S5:drawer2" (the front), "S5:drawer2_side_l" …
    role: str                   # the canvas face role of its box: "s3_f1", "s5_b2"
    kind: str                   # door | drawer | box
    space: str
    number: int                 # 1 = the left door, the lowest drawer
    box: tuple
    hinge: str = ""             # a door's hinge side
    board: str = ""             # the key of the board a door hangs on
    arm: str = ""               # full | half | inset: the hinge's crank
    top: str = ""               # under a slope: the role of the contour's piece its top is cut to ("?": a corner)
    top_gap: float = 0.0        # how far under that piece (measured square to it)
    edge: tuple = ()            # under a slope: its cut top edge (x0, z0, x1, z1), canvas frame
    members: tuple = ()         # a common door: the spaces behind it (``space`` is their name, "S2+S4")
    clear: tuple = ()           # a common door: the clear opening of its spaces together (x0, x1, z0, z1)

    def size(self, axis: int) -> float:
        low, high = self.box[axis]
        return high.value - low.value

    def top_at(self, x: float) -> float:
        """The height of its top edge at ``x`` (its box's top, or along the cut edge under a slope)."""
        if not self.edge:
            return self.box[2][1].value
        x0, z0, x1, z1 = self.edge
        return z0 + (z1 - z0) * (min(max(x, x0), x1) - x0) / (x1 - x0)

    def lowest(self) -> float:
        """The height of its lower top corner."""
        return min(self.edge[1], self.edge[3]) if self.edge else self.box[2][1].value


def hinge_sides(design: Design, space_id: str, solved: Layout | None = None) -> list[str]:
    """The hinge side of each door of a space (left to right): two doors on their outer sides, one where the user put
    it or, by itself, on the side that has a board (the left first) — under a slope the taller side that has one."""
    space = design.space(space_id)
    if space.fronts == 2:
        return ["left", "right"]
    if space.hinge != "auto":
        return [space.hinge]
    left, right = side_board(design, space_id, "left"), side_board(design, space_id, "right")
    contour = _sloping(design, solved, space_id) if solved is not None and left and right else None
    if contour is not None:
        x0, x1 = (v.value for v in solved.regions[space_id].clear[0])
        if contour.top_at(x1) > contour.top_at(x0) + 1e-6:
            return ["right"]
    if left or not right:
        return ["left"]
    return ["right"]


def _sloping(design: Design, solved: Layout, space_id: str) -> Contour | None:
    """The contour over a space when it is more than its flat top there (a slope, or a piece lower than its top)."""
    contour = contour_of(design, solved, space_id)
    if contour is None:
        return None
    x0, x1 = (v.value for v in solved.regions[space_id].clear[0])
    top = rect(solved, contour.owner)[3]
    pieces = [i for i, (a, _, b, _) in enumerate(contour.segments()) if a < x1 - 1e-6 and x0 < b - 1e-6]
    return contour if any(contour.sloped(i) or contour.segments()[i][1] < top - 1e-6 for i in pieces) else None


def recess(design: Design) -> float:
    """How far shelves and drawer boxes stay behind the front of the space (inset fronts)."""
    return design.fronts.thickness if design.fronts.fit == "inset" else 0.0


def slide_length(design: Design, depth: float) -> float:
    """The longest standard runner a space of this clear depth takes (0: none fits)."""
    usable = depth - recess(design) - DRAWER_REAR_CLEARANCE
    fitting = [length for length in STANDARD_SLIDE_LENGTHS if length <= usable + 1e-6]
    return float(fitting[-1]) if fitting else 0.0


def _larger(a: Lin, b: Lin) -> Lin:
    return a if a.value >= b.value else b


def _smaller(a: Lin, b: Lin) -> Lin:
    return a if a.value <= b.value else b


def cells(design: Design, solved: Layout) -> list[Cell]:
    """Every front and drawer box of the design, in the canvas frame (``layout``'s values and expressions)."""
    settings = design.fronts
    gap = settings.gap
    result: list[Cell] = []
    for space in design.leaves():
        if space.function not in ("doors", "drawers"):
            continue
        region = solved.regions[space.id]
        (cx0, cx1), (cy0, cy1), (cz0, cz1) = region.clear
        (ox0, ox1), (oy0, _), (oz0, oz1) = region.outer
        if settings.fit == "overlay":
            x0, x1, z0, z1 = ox0 + gap / 2, ox1 - gap / 2, oz0 + gap / 2, oz1 - gap / 2
            y = (oy0 - settings.thickness, oy0)
        else:
            x0, x1, z0, z1 = cx0 + gap, cx1 - gap, cz0 + gap, cz1 - gap
            y = (cy0, cy0 + settings.thickness)
        low = space.id.lower()
        if space.function == "doors":
            if space.fronts == 1:
                spans = [(x0, x1)]
            else:
                width = (x1 - x0 - gap).scale(0.5)
                spans = [(x0, x0 + width), (x1 - width, x1)]
            contour = _sloping(design, solved, space.id)
            over = side_board(design, space.id, "top")
            under = gap / 2 if settings.fit == "overlay" else (over[1] if over else 0.0) + gap
            for number, ((a, b), hinge) in enumerate(zip(spans, hinge_sides(design, space.id, solved)), 1):
                top, cut = "", ()
                if contour is not None:             # under a slope: cut to the piece of the contour over it
                    index = contour.segment_over(a.value, b.value)
                    if index is None:
                        top = "?"
                    else:
                        drop = under / math.cos(math.radians(contour.angle(index)))
                        top = contour.role(index)
                        cut = (a.value, contour.top_at(a.value) - drop, b.value, contour.top_at(b.value) - drop)
                found = side_board(design, space.id, hinge)
                board, thickness = found if found else ("", 0.0)
                if settings.fit == "inset":
                    arm = "inset"
                else:               # how far the door covers its board: all of it (a straight arm) or half
                    edge = {"left": a, "right": b, "bottom": z0, "top": z1}[hinge]
                    inner = {"left": cx0, "right": cx1, "bottom": cz0, "top": cz1}[hinge]
                    arm = "full" if abs(inner.value - edge.value) >= thickness - gap / 2 - 0.5 else "half"
                result.append(Cell(f"{space.id}:door{number}", f"{low}_f{number}", "door", space.id, number,
                                   ((a, b), y, (z0, z1)), hinge, board, arm, top, under if top else 0.0, cut))
            continue
        count = space.fronts
        height = (z1 - z0 - gap * (count - 1)).scale(1.0 / count)
        clearance = DRAWER_SLIDE_CLEARANCE
        slide = slide_length(design, cy1.value - cy0.value)
        box_y = (cy0 + recess(design), cy0 + recess(design) + slide)
        for number in range(1, count + 1):
            bottom = z0 + (height + gap).scale(number - 1)
            top = bottom + height
            result.append(Cell(f"{space.id}:drawer{number}", f"{low}_f{number}", "drawer", space.id, number,
                               ((x0, x1), y, (bottom, top))))
            box_z = (_larger(cz0, bottom) + DRAWER_BOTTOM_CLEARANCE, _smaller(cz1, top) - DRAWER_TOP_CLEARANCE)
            result.append(Cell(f"{space.id}:drawer{number}_box", f"{low}_b{number}", "box", space.id, number,
                               ((cx0 + clearance, cx1 - clearance), box_y, box_z)))
    for item in design.covers:
        result.extend(_cover_cells(design, solved, item))
    return result


def _edge_lin(design: Design, solved: Layout, item: Cover, which: str, side: str) -> Lin:
    """A bound of a common door's rectangle (``which``: outer | clear), from the spaces along that side: the one
    furthest in, so the door never reaches over a neighbour's front."""
    axis, end = {"left": (0, 0), "right": (0, 1), "bottom": (2, 0), "top": (2, 1)}[side]
    values = [getattr(solved.regions[m], which)[axis][end] for m in cover_edges(design, solved, item)[side]]
    return (max if end == 0 else min)(values, key=lambda v: v.value)


def cover_board(design: Design, solved: Layout, item: Cover, side: str) -> tuple[str, float] | None:
    """(key, thickness) of the one board along a side of a common door's rectangle (None: none, or not one board)."""
    found = {side_board(design, m, side) for m in cover_edges(design, solved, item)[side]}
    return found.pop() if len(found) == 1 else None


def cover_hinges(design: Design, solved: Layout, item: Cover) -> list[str]:
    """The hinge side of each door of a common front: two on their outer sides, one where the user put it, or on the
    side with one board along it (the left first)."""
    if item.fronts == 2:
        return ["left", "right"]
    if item.hinge != "auto":
        return [item.hinge]
    return ["left"] if cover_board(design, solved, item, "left") or not cover_board(design, solved, item, "right")         else ["right"]


def _cover_cells(design: Design, solved: Layout, item: Cover) -> list[Cell]:
    """The doors of a common front: over the rectangle of its spaces (``overlay``) or inside their clear opening."""
    settings, gap = design.fronts, design.fronts.gap
    edge = {(which, side): _edge_lin(design, solved, item, which, side) for which in ("outer", "clear")
            for side in FRONT_SIDES}
    if settings.fit == "overlay":
        x0, x1 = edge["outer", "left"] + gap / 2, edge["outer", "right"] - gap / 2
        z0, z1 = edge["outer", "bottom"] + gap / 2, edge["outer", "top"] - gap / 2
        front = solved.regions[item.key].outer[1][0]
        y = (front - settings.thickness, front)
    else:
        x0, x1 = edge["clear", "left"] + gap, edge["clear", "right"] - gap
        z0, z1 = edge["clear", "bottom"] + gap, edge["clear", "top"] - gap
        front = solved.regions[item.key].clear[1][0]
        y = (front, front + settings.thickness)
    clear = tuple(edge["clear", side].value for side in ("left", "right", "bottom", "top"))
    if item.fronts == 1:
        spans = [(x0, x1)]
    else:
        width = (x1 - x0 - gap).scale(0.5)
        spans = [(x0, x0 + width), (x1 - width, x1)]
    low = item.key.lower()
    result = []
    for number, ((a, b), hinge) in enumerate(zip(spans, cover_hinges(design, solved, item)), 1):
        found = cover_board(design, solved, item, hinge)
        board, thickness = found if found else ("", 0.0)
        if settings.fit == "inset":
            arm = "inset"
        else:
            outside = {"left": a, "right": b, "bottom": z0, "top": z1}[hinge].value
            inner = {"left": clear[0], "right": clear[1], "bottom": clear[2], "top": clear[3]}[hinge]
            arm = "full" if abs(inner - outside) >= thickness - gap / 2 - 0.5 else "half"
        result.append(Cell(f"{item.key}:door{number}", f"{low}_f{number}", "door", item.name, number,
                           ((a, b), y, (z0, z1)), hinge, board, arm, members=item.spaces, clear=clear))
    return result


def check(design: Design, solved: Layout) -> None:
    """Refuse (ValueError) fronts that cannot be made: a door without a board on its hinge side, a drawer without
    boards on both sides, a front or a box too small, a space too shallow for a runner."""
    from mobilya.domain.drilling import HINGE_CUP_GAP, HINGE_MIN_END
    shortest = 2 * HINGE_MIN_END + HINGE_CUP_GAP
    for space in design.leaves():
        if space.function == "drawers" and _sloping(design, solved, space.id) is not None:
            raise ValueError(tr("{space} reaches up to the slope: drawers are not cut to a slope. Give it doors (cut "
                                "to the slope), or put a horizontal line under the slope and give the space below it "
                                "the drawers.", space=space.id))
        if space.function == "drawers":
            for side in ("left", "right"):
                if side_board(design, space.id, side) is None:
                    raise ValueError(tr("{space}: a drawer runs on the boards at its sides; there is no board on its "
                                        "{side}.", space=space.id, side=tr(SIDE_WORDS[side])))
            region = solved.regions[space.id]
            depth = region.clear[1][1].value - region.clear[1][0].value
            if not slide_length(design, depth):
                raise ValueError(tr("{space} is {depth} mm deep: a drawer runner needs at least {least} mm.",
                                    space=space.id, depth=f"{depth:.0f}",
                                    least=f"{STANDARD_SLIDE_LENGTHS[0] + DRAWER_REAR_CLEARANCE + recess(design):g}"))
        if space.function == "doors":
            for hinge in hinge_sides(design, space.id):
                if side_board(design, space.id, hinge) is None:
                    raise ValueError(tr("{space}: the door is hinged {side}, but there is no board there to hang it "
                                        "on; give the space a panel there or hinge the door on the other side.",
                                        space=space.id, side=tr(DOOR_WORDS[hinge])))
    for item in design.covers:
        if any(_sloping(design, solved, m) is not None for m in item.spaces):
            raise ValueError(tr("{spaces} reach up to the slope: a common door is not cut to a slope. Give the spaces "
                                "under the slope their own doors.", spaces=item.name))
        for hinge in cover_hinges(design, solved, item):
            if cover_board(design, solved, item, hinge) is None:
                raise ValueError(tr("The common door {spaces} is hinged {side}, but there is not one board along that "
                                    "side to hang it on: hinge it on the other side.", spaces=item.name,
                                    side=tr(DOOR_WORDS[hinge])))
    for cell in cells(design, solved):
        if cell.kind == "box":
            if cell.size(2) < MIN_BOX - 1e-6:
                raise ValueError(tr("{space}: drawer {number} leaves a box of {height} mm; a drawer box needs at least "
                                    "{least} mm (fewer drawers).", space=cell.space, number=cell.number,
                                    height=f"{cell.size(2):.0f}", least=f"{MIN_BOX:g}"))
            continue
        if cell.top == "?":
            raise ValueError(tr("{space}: door {number} lies under a corner of the slope; a door is cut to one piece "
                                "of it. Split the space with a vertical line at the corner (or give it two doors that "
                                "meet there).", space=cell.space, number=cell.number))
        if cell.top and cell.hinge == "top":
            raise ValueError(tr("{space}: a flap hinged at its top hangs on a level board; under a slope hinge it at "
                                "its bottom or on a side.", space=cell.space))
        height = cell.lowest() - cell.box[2][0].value
        if min(cell.size(0), height) < MIN_FRONT - 1e-6:
            raise ValueError(tr("{space}: a front of {width} × {height} mm is too small (at least {least} mm).",
                                space=cell.space, width=f"{cell.size(0):.0f}", height=f"{height:.0f}",
                                least=f"{MIN_FRONT:g}"))
        if cell.kind == "door":
            edge = {"left": cell.box[0][0].value, "right": cell.box[0][1].value}.get(cell.hinge)
            length = cell.size(0) if edge is None else cell.top_at(edge) - cell.box[2][0].value
            if length < shortest - 1e-6:
                raise ValueError(tr("{space}: a door of {length} mm along its hinge side is too short for two hinges "
                                    "(at least {least} mm).", space=cell.space, length=f"{length:.0f}",
                                    least=f"{shortest:g}"))


def settings_cabinet(design: Any):
    """A cabinet carrying the front settings (of a canvas's design, or the settings themselves),
    for the cabinets' hinge and hardware rules (no carcass is used)."""
    from mobilya.domain.cabinet import Cabinet
    settings = getattr(design, "fronts", design)
    return Cabinet(door_count=1, door_overlay="inset" if settings.fit == "inset" else "full", front_gap=settings.gap,
                   front_thickness=settings.thickness, drawer_box_thickness=settings.box_thickness,
                   handle_type="push" if settings.handle == "push" else "bar",
                   handle_spacing=settings.handle_spacing)


# ---------------------------------------------------------------------------------------------- what is drilled
@dataclass
class Plan:
    """The fronts' holes per part key and copy role, the hardware per part key, and what could not be done."""
    holes: dict = field(default_factory=dict)       # key -> role -> [Hole]
    counts: dict = field(default_factory=dict)      # key -> Counter
    problems: dict = field(default_factory=dict)    # key -> [text]

    def add(self, key: str, hole) -> None:
        self.holes.setdefault(key, {}).setdefault(hole.role, []).append(hole)

    def count(self, key: str, what: str, quantity: int = 1) -> None:
        self.counts.setdefault(key, Counter())[what] += quantity

    def problem(self, key: str, text: str) -> None:
        if text not in self.problems.setdefault(key, []):
            self.problems[key].append(text)


def _span(part, axis: int) -> tuple[float, float]:
    return part.position[axis], part.position[axis] + part.size[axis]


def _blind(depth: float, thickness: float) -> float:
    from mobilya.domain.drilling import MIN_WALL
    return round(min(depth, thickness - MIN_WALL), 2)


def _facing(boards: list, axis: int, plane: float, low: float, high: float, other: int) -> Any:
    """The copy of a board with a face on ``plane`` (along ``axis``) that reaches over ``low``–``high`` on ``other``."""
    for part in boards:
        a, b = _span(part, axis)
        lo, hi = _span(part, other)
        if (abs(a - plane) < 0.6 or abs(b - plane) < 0.6) and lo < high - 1e-6 and hi > low + 1e-6:
            return part
    return None


def _moved_off(positions: list[float], bottom: float, length: float, blocked: list[tuple[float, float]]) -> list[float]:
    """Hinge places (from the door's end) moved just past the boards in their way (the cabinets' clearances)."""
    from mobilya.domain.drilling import HINGE_MIN_END, HINGE_MIN_SPACING, SYSTEM_PITCH

    def in_way(z: float) -> bool:
        return any(lo + 1e-6 < bottom + z < hi - 1e-6 for lo, hi in blocked)

    result = list(positions)
    for index, z in enumerate(positions):
        if not in_way(z):
            continue
        others = [o for k, o in enumerate(result) if k != index and not in_way(o)]
        edges = [round(edge - bottom, 1) for lo, hi in blocked for edge in (lo, hi)]
        options = sorted({round(e + sign * SYSTEM_PITCH / 4 * k, 1) for e in edges for k in range(0, 9)
                          for sign in (-1, 1)}, key=lambda v: (abs(v - z), v))
        for value in options:
            if HINGE_MIN_END - 1e-6 <= value <= length - HINGE_MIN_END + 1e-6 and not in_way(value) \
                    and all(abs(value - o) >= HINGE_MIN_SPACING - 1e-6 for o in others):
                result[index] = value
                break
    return sorted(result)


@dataclass
class Source:
    """What the fronts' drilling needs to know of the furniture round them (``plan_fronts``): the front settings, the
    cells, the clear opening behind a cell (x0, x1, z0, z1), the level boards a door's hinges keep off, the board on a
    side of a space ((key, thickness) or None) and whether a board is shared by two spaces (its runner holes on one
    face are moved half a pitch)."""
    settings: Any
    cells: list
    clear: Callable[[Cell], tuple]
    in_way: Callable[[dict, Cell], list]
    side_board: Callable[[str, str], Any]
    shared: Callable[[str], bool]


def canvas_source(design: Design, solved: Layout) -> Source:
    """A canvas's fronts as ``plan_fronts`` reads them."""
    def clear(cell: Cell) -> tuple:
        if cell.clear:                      # a common door: the opening of its spaces together
            return cell.clear
        (cx0, cx1), _, (cz0, cz1) = [(lo.value, hi.value) for lo, hi in solved.regions[cell.space].clear]
        return cx0, cx1, cz0, cz1
    return Source(design.fronts, cells(design, solved), clear,
                  lambda boards, cell: _in_way(design, solved, boards, cell),
                  lambda space, side: side_board(design, space, side), lambda key: key.startswith("D"))


def _in_way(design: Design, solved: Layout, boards: dict[str, list], cell: Cell) -> list:
    """The level boards behind a door that its hinges keep off: the shelves of its space — of a common door, of every
    space behind it, and the level boards between them."""
    if not cell.members:
        return boards.get(f"{cell.space}:shelves") or []
    found = [p for m in cell.members for p in boards.get(f"{m}:shelves") or []]
    x0, x1, z0, z1 = cell.clear
    for key, parts in boards.items():
        if key.endswith(":shelves") or ":door" in key or ":drawer" in key:
            continue
        for part in parts:
            (a0, a1), (b0, b1) = _span(part, 0), _span(part, 2)
            if b1 - b0 < a1 - a0 and z0 + 1 < b0 and b1 < z1 - 1 and a0 < x1 and x0 < a1:   # level, inside
                found.append(part)
    return found


def plan(design: Design, solved: Layout, boards: dict[str, list], hinge_rule: Callable | None = None) -> Plan:
    """The holes and the hardware of every front: ``boards`` are the canvas's bound parts' copies by key (``parts()``
    of the drilling model: role, position, size, thickness axis — the canvas frame); ``hinge_rule(height, width,
    thickness)`` the number of hinges a production rule asks for (None: by the door height)."""
    return plan_fronts(canvas_source(design, solved), boards, hinge_rule)


def plan_fronts(source: Source, boards: dict[str, list], hinge_rule: Callable | None = None) -> Plan:
    """``plan`` for any furniture whose fronts ``source`` describes (a canvas)."""
    from mobilya.domain.bound.joints import _hole
    from mobilya.domain.drilling import (
        HANDLE_CLEARANCE, HANDLE_EDGE, HANDLE_END, HANDLE_HOLE, HINGE_BOARD_CLEARANCE, HINGE_CUP_GAP,
        HINGE_MIN_END, BOX_PILOT, BOX_SCREW, FACE_PILOT, SLIDE_AXIS, SLIDE_PILOT, hinge_geometry, hinge_positions,
        _shifted_slide_pattern, _slide_pattern,
    )
    result = Plan()
    settings = source.settings
    geometry = hinge_geometry(settings_cabinet(settings))
    plated: set[tuple[str, str, str]] = set()
    spacing = settings.handle_spacing

    def first(key: str):
        found = boards.get(key) or []
        return found[0] if found else None

    def handle(key: str, part, centre: tuple[float, float], vertical: bool, box_front=None) -> None:
        """Bar or knob holes through a front from its back (and through the box front behind a drawer front)."""
        if settings.handle in ("push", "none"):
            return
        u, v = centre
        offsets = (-spacing / 2, spacing / 2) if settings.handle == "bar" else (0.0,)
        points = [(u, v + d) if vertical else (u + d, v) for d in offsets]
        low, size = list(part.position), list(part.size)
        for number, (x, z) in enumerate(points):
            joint = f"{key}-handle-{number}"
            result.add(key, _hole(part.role, low, size, "Y+", [x, low[1] + size[1], z], "handle", HANDLE_HOLE,
                                  size[1], joint, through=True))
            if box_front is not None:
                result.add(f"{key}_front", _hole(box_front.role, list(box_front.position), list(box_front.size), "Y+",
                                                 [x, box_front.position[1] + box_front.size[1], z],
                                                 "handle_clearance", HANDLE_CLEARANCE, box_front.size[1], joint,
                                                 through=True))
        result.count(key, "handle_bar" if settings.handle == "bar" else "handle_knob")
        if box_front is not None:
            result.count(key, "handle_screw_long", len(points))

    for cell in source.cells:
        if cell.kind == "door":
            door = first(cell.key)
            if door is None:
                continue
            x0, x1 = _span(door, 0)
            z0, z1 = _span(door, 2)
            flap = cell.hinge in ("top", "bottom")
            if not flap and cell.edge:          # under a slope: the hinge side's own length (the cup's reach in)
                side = x0 if cell.hinge == "left" else x1
                inward = (1 if cell.hinge == "left" else -1) * (geometry.edge + geometry.cup / 2)
                z1 = min(z1, cell.top_at(side), cell.top_at(side + inward))
            length = (x1 - x0) if flap else (z1 - z0)
            wanted = hinge_rule(z1 - z0, x1 - x0, door.size[1]) if hinge_rule else None
            if wanted and (length - 2 * HINGE_MIN_END) / max(wanted - 1, 1) < HINGE_CUP_GAP - 1e-9:
                result.problem(cell.key, tr("{space}: door {number} is too short for {count} hinges (the production "
                                            "rule); it gets the hinges its length takes.", space=cell.space,
                                            number=cell.number, count=wanted))
                wanted = None
            cx0, cx1, cz0, cz1 = source.clear(cell)
            board_parts = boards.get(cell.board) or []
            if flap:
                axis, plane = 2, (cz1 if cell.hinge == "top" else cz0)
                host = _facing(board_parts, 2, plane, cx0, cx1, 0)
                face = "Z-" if cell.hinge == "top" else "Z+"
            else:
                axis, plane = 0, (cx0 if cell.hinge == "left" else cx1)
                host = _facing(board_parts, 0, plane, cz0, cz1, 2)
                face = "X+" if cell.hinge == "left" else "X-"
            staggered = False
            if host is not None:
                other = face[0] + ("-" if face[1] == "+" else "+")
                staggered = (cell.board, host.role, other) in plated
                plated.add((cell.board, host.role, face))
            positions = hinge_positions(length, staggered, wanted)
            if not flap:            # off the shelves of the space and the boards on the hinge side
                blocked = [(_span(p, 2)[0] - HINGE_BOARD_CLEARANCE, _span(p, 2)[1] + HINGE_BOARD_CLEARANCE)
                           for p in source.in_way(boards, cell)]
                positions = _moved_off(positions, z0, length, blocked)
            low, size = list(door.position), list(door.size)
            back = low[1] + size[1]
            for number, along in enumerate(positions, 1):
                joint = f"{cell.key}-hinge-{number}"
                if flap:
                    cup = [x0 + along, back, (z1 - geometry.edge) if cell.hinge == "top" else (z0 + geometry.edge)]
                else:
                    cup = [(x0 + geometry.edge) if cell.hinge == "left" else (x1 - geometry.edge), back, z0 + along]
                result.add(cell.key, _hole(door.role, low, size, "Y+", cup, "hinge_cup", geometry.cup,
                                           _blind(geometry.cup_depth, size[1]), joint))
                result.count(cell.key, "hinge")
                result.count(cell.key, f"hinge_{cell.arm}")
                if host is None:
                    continue
                for line, offset in geometry.plate:
                    point = [0.0, host.position[1] + line, 0.0]
                    if flap:
                        point[0] = x0 + along + offset
                        point[2] = host.position[2] + (0.0 if face == "Z-" else host.size[2])
                    else:
                        point[0] = host.position[0] + (host.size[0] if face == "X+" else 0.0)
                        point[2] = z0 + along + offset
                    result.add(cell.board, _hole(host.role, list(host.position), list(host.size), face, point,
                                                 "hinge_plate", geometry.plate_hole[0],
                                                 _blind(geometry.plate_hole[1], host.size[axis]), joint))
            if host is None:
                result.problem(cell.key, tr("{space}: door {number} has no board on its hinge side to take the "
                                            "mounting plates (not drilled).", space=cell.space, number=cell.number))
            # The handle on the opening edge (a flap: along its free edge, centred).
            if flap:
                z = (z0 + HANDLE_EDGE) if cell.hinge == "top" else (z1 - HANDLE_EDGE)
                handle(cell.key, door, ((x0 + x1) / 2, z), False)
            else:
                x = (x1 - HANDLE_EDGE) if cell.hinge == "left" else (x0 + HANDLE_EDGE)
                height = (min(cell.top_at(x), _span(door, 2)[1]) if cell.edge else _span(door, 2)[1]) - z0
                centre = height / 2 if height <= 1000 else min(max(1000.0 - z0, HANDLE_END + spacing / 2),
                                                               height - HANDLE_END - spacing / 2)
                handle(cell.key, door, (x, z0 + centre), True)
            result.count(cell.key, "latch" if settings.handle == "push" else "bumper")
            result.count(cell.key, "door")
        elif cell.kind == "box":
            face = first(f"{cell.space}:drawer{cell.number}")
            prefix = f"{cell.space}:drawer{cell.number}"
            parts = {name: first(f"{prefix}_{name}") for name in ("side_l", "side_r", "front", "back", "bottom")}
            if face is None or any(p is None for p in parts.values()):
                continue
            side_l, side_r, front, back, bottom = (parts[n] for n in ("side_l", "side_r", "front", "back", "bottom"))
            slide = round(side_l.size[1], 3)
            pattern = _slide_pattern(int(slide) if float(slide).is_integer() else slide)
            box_front = side_l.position[1]
            box_height = side_l.size[2] + bottom.size[2]
            axis_z = bottom.position[2] + min(SLIDE_AXIS, box_height / 2)
            cx0, cx1, cz0, cz1 = source.clear(cell)
            z_low, z_high = _span(side_l, 2)
            for side, face_name, box_side, outer, plane in (("left", "X+", side_l, "X-", cx0),
                                                             ("right", "X-", side_r, "X+", cx1)):
                found = source.side_board(cell.space, side)
                host = _facing(boards.get(found[0]) or [], 0, plane, z_low, z_high, 2) if found else None
                shifted = found is not None and source.shared(found[0]) and face_name == "X+"
                carcass = _shifted_slide_pattern(pattern) if shifted else pattern
                for n, y in enumerate(pattern):
                    result.count(prefix, "slide_screw", 2)
                    if host is not None:
                        point = [host.position[0] + (host.size[0] if face_name == "X+" else 0.0),
                                 box_front + carcass[n], axis_z]
                        result.add(found[0], _hole(host.role, list(host.position), list(host.size), face_name, point,
                                                   "slide_carcass", SLIDE_PILOT[0],
                                                   _blind(SLIDE_PILOT[1], host.size[0]), ""))
                    point = [box_side.position[0] + (0.0 if outer == "X-" else box_side.size[0]), box_front + y,
                             axis_z]
                    result.add(f"{prefix}_side_{side[0]}", _hole(box_side.role, list(box_side.position),
                                                                 list(box_side.size), outer, point, "slide_drawer",
                                                                 SLIDE_PILOT[0], _blind(SLIDE_PILOT[1],
                                                                                        box_side.size[0]), ""))
                if host is None:
                    result.problem(prefix, tr("{space}: drawer {number} has no board on its {side} for the runner "
                                              "(not drilled).", space=cell.space, number=cell.number,
                                              side=tr(SIDE_WORDS[side])))
            result.count(prefix, f"slide_{slide:g}")
            wall = side_l.size[2]
            heights = [wall / 2] if wall < 80 else [wall * 0.25, wall * 0.75]
            for box_side, outer, end in ((side_l, "X-", "-"), (side_r, "X+", "+")):
                for panel_name, panel in (("front", front), ("back", back)):
                    for k, dz in enumerate(heights):
                        joint = f"{prefix}-{panel_name}-{end}-{k}"
                        x = box_side.position[0] + (0.0 if end == "-" else box_side.size[0])
                        point = [x, panel.position[1] + panel.size[1] / 2, box_side.position[2] + dz]
                        result.add(f"{prefix}_side_{'l' if end == '-' else 'r'}",
                                   _hole(box_side.role, list(box_side.position), list(box_side.size), outer, point,
                                         "box_screw", BOX_SCREW[0], box_side.size[0], joint, through=True,
                                         counter=BOX_SCREW[1]))
                        edge = list(point)
                        edge[0] = panel.position[0] + (0.0 if end == "-" else panel.size[0])
                        result.add(f"{prefix}_{panel_name}",
                                   _hole(panel.role, list(panel.position), list(panel.size), f"X{end}", edge,
                                         "box_pilot", BOX_PILOT[0], min(BOX_PILOT[1], panel.size[0] / 2), joint))
                        result.count(prefix, "box_screw")
            fx0, fx1 = _span(face, 0)
            fz0, fz1 = _span(face, 2)
            centre = ((fx0 + fx1) / 2, (fz0 + fz1) / 2)
            handle(prefix, face, centre, False, front)
            handles = [] if settings.handle in ("push", "none") else \
                [(centre[0] + d, centre[1]) for d in ((-spacing / 2, spacing / 2) if settings.handle == "bar"
                                                      else (0.0,))]
            inner = front.size[0]
            for k, (fx, fz) in enumerate((fx, fz) for fx in (0.2, 0.8) for fz in (0.3, 0.7)):
                joint = f"{prefix}-face-{k}"
                x = front.position[0] + inner * fx
                z = front.position[2] + wall * fz
                if any(abs(x - hx) < 20 and abs(z - hz) < 20 for hx, hz in handles):
                    x += 25 if fx < 0.5 else -25
                point = [x, front.position[1] + front.size[1], z]
                result.add(f"{prefix}_front", _hole(front.role, list(front.position), list(front.size), "Y+", point,
                                                    "face_screw", BOX_SCREW[0], front.size[1], joint, through=True,
                                                    counter=BOX_SCREW[1]))
                pilot = [x, face.position[1] + face.size[1], z]
                result.add(prefix, _hole(face.role, list(face.position), list(face.size), "Y+", pilot, "face_pilot",
                                         FACE_PILOT[0], _blind(FACE_PILOT[1], face.size[1]), joint))
                result.count(prefix, "face_screw")
            result.count(prefix, "push_drawer" if settings.handle == "push" else "bumper")
            result.count(prefix, "drawer")
    return result


def items(design: Any, counts: Counter) -> list:
    """The hardware lines of one front's counts (the cabinets' keys and names, so their prices apply); ``design``: a
    canvas's design or the front settings themselves."""
    from mobilya.domain.drilling import hinge_edge
    from mobilya.domain.hardware import HardwareItem, hinge_description, hinge_key
    settings = getattr(design, "fronts", design)
    cabinet = settings_cabinet(settings)
    pieces = tr("pcs")
    found = []

    def add(key: str, name: str, quantity: int, unit: str = "", note: str = "") -> None:
        if quantity:
            found.append(HardwareItem(key, name, int(quantity), unit or pieces, note))
    for arm in ("full", "half", "inset"):
        name = tr("Hinge Ø35 cup, {type} (with mounting plate)", type=hinge_description(cabinet, arm))
        if settings.handle == "push":
            name += " · " + tr("without spring, for push to open")
        add(hinge_key(cabinet, arm), name, counts[f"hinge_{arm}"],
            note=tr("cup {edge} mm from the door edge", edge=f"{hinge_edge(cabinet.hinge_angle):g}"))
    add("hinge_screw_3.5x16", tr("Hinge screw 3.5×16"), counts["hinge"] * 4, note=tr("4 per hinge"))
    add(f"handle_{settings.handle_spacing:g}", tr("Handle, hole spacing {spacing} mm",
                                                         spacing=f"{settings.handle_spacing:g}"),
        counts["handle_bar"])
    add("knob", tr("Knob"), counts["handle_knob"])
    long_screws = counts["handle_screw_long"]
    add("handle_screw_m4", tr("Handle screw M4"), counts["handle_bar"] * 2 + counts["handle_knob"] - long_screws)
    add("handle_screw_m4_long", tr("Handle screw M4, long (drawers)"), long_screws,
        note=tr("through the drawer front and the drawer box front: {thickness} mm of board",
                thickness=f"{settings.thickness + settings.box_thickness:g}"))
    add("push_latch", tr("Push-to-open latch with adapter plate"), counts["latch"],
        note=tr("under the panel above the door"))
    add("push_drawer", tr("Push-to-open unit for drawer slides"), counts["push_drawer"])
    add("door_bumper", tr("Door bumper (silicone)"), counts["bumper"] * 2, note=tr("2 per door/drawer front"))
    for key in sorted(k for k in counts if k.startswith("slide_") and k != "slide_screw"):
        length = float(key.removeprefix("slide_"))
        add(f"slide_{length:g}", tr("Ball-bearing drawer slide {length} mm", length=f"{length:g}"), counts[key],
            tr("pairs"), note=tr("12.5 mm side clearance per side"))
    add("slide_screw_3.5x16", tr("Slide screw 3.5×16"), counts["slide_screw"])
    add("box_screw_4x35", tr("Drawer box screw 4×35"), counts["box_screw"])
    add("front_screw_4x25", tr("Drawer front screw 4×25"), counts["face_screw"])
    add("bottom_nail", tr("Bottom nail/staple"), counts["drawer"] * 16, note=tr("about 16 per box"))
    return found


__all__ = ["BOX_BOTTOM", "Cell", "Plan", "cells", "check", "hinge_sides", "items", "plan", "recess", "side_board",
           "slide_length"]
