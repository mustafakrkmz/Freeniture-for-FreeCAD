"""A model brought onto the canvas (Freeniture Tuvali, "Edit in canvas"). Pure Python: no FreeCAD.

The source is a set of straight boards — the parts of a Freeniture cabinet (with their roles) or the solids of a FreeCAD
assembly (bound parts, Part boxes, an imported model) as boxes in the furniture's frame: x across the front, y from
the front to the back, z up. ``from_boards`` reads them the way the canvas is built, by guillotine cuts:

1. the **carcass** (every board that is not a front) gives the boundary; the boards on its sides are its outer panels
   (left, right, bottom, top, back); a bottom panel above the floor with the sides reaching it is a plinth;
2. inside a space, the boards running right across it are its lines: uprights first (shared panels, equal bays when
   they are equal), then the fixed levels, then the shelves (spread evenly when they are even);
3. the **fronts** go to the space behind them: one or two side by side are doors, a stack is drawers.

What the boards cannot say is asked (``questions``: equal bays or fixed widths, shelves spread evenly or fixed); a
cabinet's own parameters answer them first (``cabinet_source``). Whatever is not carried over is said with its reason
(``skipped``) — a shaped or turned solid, a board that runs across nothing, a worktop, a filler: the source keeps it.
The design is never guessed into a shape the boards do not have.
"""
from dataclasses import dataclass, field
from typing import Any

from mobilya.i18n import tr
from .design import (
    MAX_DOORS, MAX_DRAWERS, PLINTH_RANGE, SIZE_RANGE, THICKNESS_RANGE, Design, layout, set_fronts, set_function,
    split, split_equal,
)

TOL = 2.0                       # mm: two faces this close are one
EVEN = 34.0                     # mm: shelves within this of an even spread are spread evenly (a 32 mm pin grid)


@dataclass(frozen=True)
class Board:
    """A straight board of the source: ``box`` (x0, x1, y0, y1, z0, z1) in mm; ``hint`` what the source says it is
    (carcass, shelf, back, front, door, drawer_front, drawer; "" unknown); ``exact`` False for a solid that is not a
    box (shaped, turned)."""
    name: str
    box: tuple
    hint: str = ""
    exact: bool = True

    def size(self, axis: int) -> float:
        return self.box[2 * axis + 1] - self.box[2 * axis]

    @property
    def thin(self) -> int:
        """The axis of its thickness (0 x, 1 y, 2 z)."""
        sizes = [self.size(axis) for axis in range(3)]
        return sizes.index(min(sizes))

    def centre(self, axis: int) -> float:
        return (self.box[2 * axis] + self.box[2 * axis + 1]) / 2


@dataclass
class Result:
    design: Design
    origin: tuple                                   # the carcass's left, front, bottom corner in the source's frame
    converted: list = field(default_factory=list)   # what became what
    skipped: list = field(default_factory=list)     # what is not carried over, and why
    questions: list = field(default_factory=list)   # {key, text, options [(key, label)], chosen}

    def to_json(self) -> dict[str, Any]:
        return {"design": self.design.text(), "origin": list(self.origin), "converted": list(self.converted),
                "skipped": list(self.skipped),
                "questions": [{**q, "options": [list(o) for o in q["options"]]} for q in self.questions]}


def _ask(result: Result, choices: dict[str, str], key: str, text: str, options: list[tuple[str, str]],
         default: str) -> str:
    chosen = choices.get(key, default)
    if chosen not in [o for o, _ in options]:
        chosen = default
    result.questions.append({"key": key, "text": text, "options": options, "chosen": chosen})
    return chosen


def _within(board: Board, x0: float, x1: float, z0: float, z1: float) -> bool:
    b = board.box
    return b[0] >= x0 - TOL and b[1] <= x1 + TOL and b[4] >= z0 - TOL and b[5] <= z1 + TOL


def from_boards(boards: list[Board], choices: dict[str, str] | None = None, defaults: dict[str, Any] | None = None,
                skipped: list[str] | None = None) -> Result:
    """The canvas design of a set of boards (raises ValueError when there is no carcass to read)."""
    choices, defaults = dict(choices or {}), dict(defaults or {})
    notes = list(skipped or [])
    usable = []
    for board in boards:
        if not board.exact:
            notes.append(tr("{part}: not a straight board (a shaped or turned solid); kept in the source.",
                            part=board.name))
        elif not THICKNESS_RANGE[0] <= board.size(board.thin) <= THICKNESS_RANGE[1]:
            notes.append(tr("{part}: not a board ({size} mm thick); kept in the source.", part=board.name,
                            size=f"{board.size(board.thin):g}"))
        else:
            usable.append(board)
    boxes = [b for b in usable if b.hint == "drawer"]               # drawer boxes: the canvas makes its own
    fronts = [b for b in usable if b.hint in ("front", "door", "drawer_front")]
    carcass = [b for b in usable if b not in fronts and b not in boxes]
    if carcass:
        front_plane = min(b.box[2] for b in carcass if b.thin != 1) if any(b.thin != 1 for b in carcass) else None
        if front_plane is not None:     # a thin board in front of the carcass is a front
            loose = [b for b in carcass if not b.hint and b.thin == 1 and b.box[3] <= front_plane + TOL]
            fronts += loose
            carcass = [b for b in carcass if b not in loose]
    if not carcass:
        raise ValueError(tr("No carcass board found to make a canvas of: choose the boards of a piece of furniture."))
    X0, X1 = min(b.box[0] for b in carcass), max(b.box[1] for b in carcass)
    Y0, Y1 = min(b.box[2] for b in carcass), max(b.box[3] for b in carcass)
    Z0, Z1 = min(b.box[4] for b in carcass), max(b.box[5] for b in carcass)
    width, depth, height = X1 - X0, Y1 - Y0, Z1 - Z0
    for size in (width, depth, height):
        if not SIZE_RANGE[0] <= size <= SIZE_RANGE[1]:
            raise ValueError(tr("The furniture is {width} × {height} × {depth} mm: a canvas is {low}–{high} mm.",
                                width=f"{width:g}", height=f"{height:g}", depth=f"{depth:g}",
                                low=f"{SIZE_RANGE[0]:g}", high=f"{SIZE_RANGE[1]:g}"))
    result = Result(Design(width, height, depth), (X0, Y0, Z0), [], notes, [])
    used: set[int] = set()

    def pick(test) -> Board | None:
        found = [b for b in carcass if id(b) not in used and test(b)]
        return found[0] if found else None

    outer: dict[str, float] = {}
    sides = {
        "left": lambda b: b.thin == 0 and abs(b.box[0] - X0) <= TOL and b.size(2) >= 0.9 * height,
        "right": lambda b: b.thin == 0 and abs(b.box[1] - X1) <= TOL and b.size(2) >= 0.9 * height,
        "top": lambda b: b.thin == 2 and abs(b.box[5] - Z1) <= TOL and b.size(0) >= 0.8 * width,
        "back": lambda b: b.thin == 1 and abs(b.box[3] - Y1) <= TOL and b.size(0) >= 0.8 * width
        and b.size(2) >= 0.8 * height,
    }
    words = {"left": tr("Left side"), "right": tr("Right side"), "top": tr("Top"), "bottom": tr("Bottom"),
             "back": tr("Back")}
    for side, test in sides.items():
        board = pick(test)
        if board is not None:
            used.add(id(board))
            outer[side] = round(board.size(board.thin), 3)
            result.converted.append(tr("{part} → the boundary's {panel}", part=board.name, panel=words[side]))
    bottoms = sorted((b for b in carcass if id(b) not in used and b.thin == 2 and b.size(0) >= 0.8 * width
                      and b.box[4] <= Z0 + PLINTH_RANGE[1]), key=lambda b: b.box[4])
    plinth = 0.0
    if bottoms:
        bottom = bottoms[0]
        used.add(id(bottom))
        outer["bottom"] = round(bottom.size(2), 3)
        if bottom.box[4] > Z0 + TOL:
            plinth = round(bottom.box[4] - Z0, 3)
            result.converted.append(tr("{part} → the boundary's {panel}, over a plinth of {size} mm",
                                       part=bottom.name, panel=words["bottom"], size=f"{plinth:g}"))
        else:
            result.converted.append(tr("{part} → the boundary's {panel}", part=bottom.name, panel=words["bottom"]))
    design = Design(width, height, depth, outer=tuple(outer.items()), plinth=plinth)
    hinge = defaults.get("hinge", "auto")

    def cut(design: Design, space_id: str) -> Design:
        """The lines of a space from the boards running right across it, then the same in the spaces they make."""
        solved = layout(design)
        region = solved.regions[space_id]
        (cx0, cx1), _, (cz0, cz1) = [(lo.value, hi.value) for lo, hi in region.clear]
        (ox0, ox1), _, (oz0, oz1) = [(lo.value, hi.value) for lo, hi in region.outer]
        inside = [b for b in carcass if id(b) not in used and _within(b, ox0, ox1, oz0, oz1)]
        uprights = sorted((b for b in inside if b.thin == 0 and b.box[4] <= cz0 + TOL and b.box[5] >= cz1 - TOL
                           and cx0 + TOL < b.centre(0) < cx1 - TOL), key=lambda b: b.centre(0))
        levels = sorted((b for b in inside if b.thin == 2 and b.box[0] <= cx0 + TOL and b.box[1] >= cx1 - TOL
                         and cz0 + TOL < b.centre(2) < cz1 - TOL), key=lambda b: b.centre(2))
        if uprights:
            return _bays(design, space_id, uprights, (cx0, cx1), "x")
        fixed = [b for b in levels if b.hint != "shelf"]
        shelves = [b for b in levels if b.hint == "shelf"]
        if fixed and not any(b.hint for b in fixed):         # boards of unknown kind: even ones may be shelves
            pitch = _even(fixed, cz0, cz1)
            if pitch is not None and len({round(b.size(2), 1) for b in fixed}) == 1:
                answer = _ask(result, choices, f"shelves_{space_id}", tr(
                    "{count} boards across {space} are spaced evenly: shelves spread evenly, or fixed levels?",
                    count=len(fixed), space=space_id),
                    [("spread", tr("Shelves spread evenly")), ("fixed", tr("Fixed levels"))],
                    defaults.get("shelves", "spread"))
                if answer == "spread":
                    shelves, fixed = fixed, []
        if fixed:
            return _bays(design, space_id, fixed[:1], (cz0, cz1), "z")
        if shelves:
            if _even(shelves, cz0, cz1) is None and defaults.get("shelves") != "spread":
                return _bays(design, space_id, shelves[:1], (cz0, cz1), "z")
            for board in shelves:
                used.add(id(board))
            design = replace_shelves(design, space_id, shelves)
            result.converted.append(tr("{count} shelves → shelves of {space}, spread evenly", count=len(shelves),
                                       space=space_id))
        return design

    def _bays(design: Design, space_id: str, boards: list[Board], span: tuple[float, float], axis: str) -> Design:
        index = 0 if axis == "x" else 2
        clear, low = [], span[0]
        for board in boards:
            clear.append(board.box[2 * index] - low)
            low = board.box[2 * index + 1]
        clear.append(span[1] - low)
        thickness = {round(b.size(index), 3) for b in boards}
        equal = max(clear) - min(clear) <= 1.0 and len(thickness) == 1
        kind = "x" if axis == "x" else "z"
        if equal and len(boards) >= 1 and axis == "x":
            answer = _ask(result, choices, f"bays_{space_id}", tr(
                "The {count} bays of {space} are equal: keep them equal when the size changes, or keep their widths?",
                count=len(boards) + 1, space=space_id),
                [("equal", tr("Equal bays")), ("fixed", tr("Fixed widths"))], defaults.get("bays", "equal"))
        else:
            answer = "fixed"
        for board in boards:
            used.add(id(board))
            result.converted.append(tr("{part} → a shared panel", part=board.name))
        if answer == "equal":
            design = split_equal(design, space_id, kind, len(boards) + 1, "shared", boards[0].size(index))
            spaces = _chain(design, space_id)
        else:
            spaces, current = [], space_id
            for board, width in zip(boards, clear):
                design = split(design, current, kind, "width_low", round(width, 3), "shared",
                               round(board.size(index), 3))
                made = design.divider(f"D{design.next_divider - 1}")
                spaces.append(made.low)
                current = made.high
            spaces.append(current)
        for space in spaces:
            design = cut(design, space)
        return design

    design = cut(design, "S1")
    for board in carcass:
        if id(board) not in used:
            what = tr("{part}: does not run right across a space (or lies outside the boundary); kept in the source.",
                      part=board.name)
            result.skipped.append(what)
    design = _fronts(design, fronts, (Y0, Y1), hinge, result, defaults)
    if boxes:
        result.converted.append(tr("{count} drawer box boards → the canvas's own drawer boxes (made by its rules)",
                                   count=len(boxes)))
    result.design = design
    return result


def _chain(design: Design, space_id: str) -> list[str]:
    """The leaves of a chain of equal lines from a space, left to right (bottom to top)."""
    found, current = [], space_id
    while design.space(current).divider:
        divider = design.divider(design.space(current).divider)
        found.append(divider.low)
        current = divider.high
    return found + [current]


def _even(boards: list[Board], low: float, high: float) -> float | None:
    """The pitch when boards stand evenly between low and high (as shelves spread evenly), else None."""
    count = len(boards)
    thickness = boards[0].size(2)
    pitch = (high - low - count * thickness) / (count + 1)
    for k, board in enumerate(boards, 1):
        expected = low + k * pitch + (k - 1) * thickness
        if abs(board.box[4] - expected) > EVEN:
            return None
    return pitch


def replace_shelves(design: Design, space_id: str, shelves: list[Board]) -> Design:
    from dataclasses import replace
    design = set_function(design, space_id, "shelves", len(shelves))
    return replace(design, shelf_thickness=round(shelves[0].size(2), 3))


def _fronts(design: Design, fronts: list[Board], depth: tuple[float, float], hinge: str, result: Result,
            defaults: dict[str, Any]) -> Design:
    """Every front to the space behind it: one or two side by side are doors, a stack is drawers."""
    if not fronts:
        return design
    solved = layout(design)
    leaves = design.occupied()
    groups: dict[str, list[Board]] = {}
    for front in fronts:
        best, area = None, 0.0
        for leaf in leaves:
            (x0, x1), _, (z0, z1) = [(lo.value, hi.value) for lo, hi in solved.regions[leaf.id].outer]
            overlap = max(0.0, min(x1, front.box[1]) - max(x0, front.box[0])) * \
                max(0.0, min(z1, front.box[5]) - max(z0, front.box[4]))
            if overlap > area:
                best, area = leaf.id, overlap
        if best is None or area < 0.5 * front.size(0) * front.size(2):
            result.skipped.append(tr("{part}: a front over no single space; kept in the source.", part=front.name))
            continue
        groups.setdefault(best, []).append(front)
    thickness = sorted(f.size(1) for f in fronts)[len(fronts) // 2]
    inset = sum(1 for f in fronts if f.box[2] >= depth[0] - TOL) > len(fronts) / 2
    settings = {"fit": "inset" if inset else "overlay", "thickness": round(min(max(thickness, 8.0), 40.0), 3)}
    for key in ("gap", "handle", "handle_spacing", "box_thickness"):
        if key in defaults:
            settings[key] = defaults[key]
    try:
        design = set_fronts(design, **settings)
    except ValueError as exc:
        result.skipped.append(tr("Front settings: {reason}", reason=str(exc)))
    for space_id, group in groups.items():
        names = ", ".join(f.name for f in group)
        kinds = {f.hint for f in group}
        stacked = all(abs(f.size(0) - group[0].size(0)) <= 2 * TOL for f in group) and len(group) > 1 and \
            len({round(f.centre(0)) for f in group}) == 1
        drawers = "drawer_front" in kinds or (stacked and "door" not in kinds)
        space = design.space(space_id)
        try:
            if drawers and len(group) <= MAX_DRAWERS:
                design = set_function(design, space_id, "drawers", fronts=len(group))
                result.converted.append(tr("{parts} → {count} drawers of {space}", parts=names, count=len(group),
                                           space=space_id))
            elif not drawers and len(group) <= MAX_DOORS:
                one = hinge if len(group) == 1 and hinge in ("left", "right", "top", "bottom") else "auto"
                design = set_function(design, space_id, "doors", shelves=space.shelves, fronts=len(group), hinge=one)
                result.converted.append(tr("{parts} → {count} doors of {space}", parts=names, count=len(group),
                                           space=space_id))
            else:
                result.skipped.append(tr("{parts}: {count} fronts on {space} — a canvas space takes 1–2 doors or "
                                         "1–{most} drawers; kept in the source.", parts=names, count=len(group),
                                         space=space_id, most=MAX_DRAWERS))
        except ValueError as exc:
            result.skipped.append(tr("{parts}: {reason}", parts=names, reason=str(exc)))
    return design


# ---------------------------------------------------------------------------------------------- a Freeniture cabinet
FRONT_ROLE = ("door_", "drawer_")
SKIPPED_GROUPS = {"plinth": "the plinth board", "filler": "a filler strip", "end_panel": "a decor end panel"}
NOT_CARRIED = {"worktop": "the worktop (it belongs to the run)", "cutout": "the worktop cut-out",
               "niches": "the appliance niches", "gap_drawers": "the drawers between the shelves",
               "door_map": "the door map", "framed": "the framed doors (they become slab doors)",
               "exceptions": "the part exceptions", "profile": "the edge profile handles (no handle)",
               "half": "the half overlay (fronts lie over the boards)", "doors": "more than two doors in a bay",
               "suppliers": "the supplier hinges and runners",
               "joints": "the carcass joints (the canvas's own rules join its boards)"}


def cabinet_source(parameters: dict[str, Any]) -> tuple[list[Board], dict[str, Any], list[str]]:
    """(boards, the answers the cabinet's own parameters give, what is not carried over) of a Freeniture cabinet: its
    parts with their roles; its intent (equal bays, spread shelves, the hinge, the front settings) from its values."""
    from mobilya.domain.cabinet import Cabinet
    spec = Cabinet(**parameters)
    if spec.unit_type != "cabinet":
        raise ValueError(tr("An appliance gap has no carcass to bring onto a canvas."))
    if spec.corner_type != "none":
        raise ValueError(tr("A corner cabinet is two arms at an angle: the canvas does not take it yet."))
    notes = []
    tests = {"worktop": spec.worktop_thickness > 0, "cutout": spec.cutout != "none",
             "niches": bool(spec.niche_heights), "gap_drawers": bool(spec.gap_drawers or spec.space_drawers),
             "door_map": bool(spec.gap_doors or spec.space_doors), "framed": spec.door_style != "slab",
             "exceptions": bool(spec.overrides), "profile": spec.handle_type == "profile",
             "half": spec.door_overlay == "half", "doors": spec.door_count > MAX_DOORS,
             "suppliers": spec.hinge_system is not None or spec.runner_system is not None,
             "joints": spec.connector != "minifix" or spec.shelf_support != "pins"}
    notes += [tr("Not carried over: {what}.", what=tr(NOT_CARRIED[key])) for key, left in tests.items() if left]
    boards, front_boxes = [], {}
    for part in spec.parts():
        x, y, z = part.position
        sx, sy, sz = part.size
        box = (x, x + sx, y, y + sy, z, z + sz)
        name = part.display_name or part.role
        if part.group in SKIPPED_GROUPS:
            notes.append(tr("{part}: {what}; kept in the source.", part=name, what=tr(SKIPPED_GROUPS[part.group])))
        elif part.group == "front":
            key = "_".join(part.role.split("_")[:3])                  # a framed door's stiles and rails are one door
            hint = "drawer_front" if part.role.startswith("drawer_") else "door"
            front_boxes.setdefault(key, (name, hint, []))[2].append(box)
        elif part.group == "drawer":
            boards.append(Board(name, box, "drawer"))
        elif part.group == "shelf":
            boards.append(Board(name, box, "shelf"))
        elif part.group == "back":
            boards.append(Board(name, box, "back"))
        elif part.group == "carcass" and part.role.startswith(("back", "niche")):
            notes.append(tr("{part}: {what}; kept in the source.", part=name, what=tr("a rail or a niche board")))
        else:
            boards.append(Board(name, box, "carcass"))
    for name, hint, parts in front_boxes.values():
        union = (min(b[0] for b in parts), max(b[1] for b in parts), min(b[2] for b in parts),
                 max(b[3] for b in parts), min(b[4] for b in parts), max(b[5] for b in parts))
        boards.append(Board(name, union, hint))
    handle = spec.handle_type if spec.handle_type in ("bar", "knob", "push") else "none"
    spacings = (96, 128, 160, 192, 224, 256, 288, 320)
    defaults = {"bays": "fixed" if spec.bay_widths else "equal", "shelves": "spread",
                "hinge": spec.hinge_side if spec.door_count == 1 else "auto",
                "gap": min(max(spec.front_gap, 0.0), 10.0), "handle": handle,
                "handle_spacing": min(spacings, key=lambda v: abs(v - (spec.handle_spacing or 128))),
                "box_thickness": min(max(spec.drawer_box_thickness, 10.0), 25.0)}
    return boards, defaults, notes


__all__ = ["Board", "Result", "cabinet_source", "from_boards"]
