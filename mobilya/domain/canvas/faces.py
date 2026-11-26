"""The canvas's faces and the parts it asks for (Freeniture Tuvali, phase 1). Pure Python.

A canvas is an object of the bound parts' scene (``Owner`` kind ``canvas``) with semantic, persistent faces — never a
FreeCAD ``FaceN``:

* ``outer``: the outer boundary, a box whose faces look into it (``-x`` its left side … ``+y`` its back);
* every space ``S<n>`` (role ``s<n>``): its clear part (inside the panels on its boundaries), faces looking into it;
  and its rectangle (``s<n>_outer``, with its own depth), where its own panels stand;
* every divider ``D<n>`` (role ``d<n>``): its line as a plane across the space it splits (``±x`` / ``±z`` on it).

Their values carry FreeCAD expressions over the canvas's properties (``<parameters>.Width``, ``<parameters>.D1``), so
the boards bound to them follow a typed or dragged divider in FreeCAD's own recompute.

``parts`` lists the boards the design asks for, keyed by what they stand for (``D1`` a shared panel, ``outer:left`` a
side, ``S4:shelves`` the shelves of a space): one key, one bound part — a panel shared by two spaces is made once.
"""
import math
from typing import Any

from mobilya.domain.bound.geometry import Frame, Lin
from mobilya.i18n import tr
from .design import (
    INDEX, OUTER_SIDES, VOID, Contour, Design, contour_of, edge_key, joined, joints, layout, rect, run_key, side_board,
    side_dividers, top_at,
)
from .fronts import BOX_BOTTOM, Cell, cells, recess

KIND = "canvas"
SIDE_FACES = {"left": "-x", "right": "+x", "bottom": "-z", "top": "+z", "back": "+y"}
OUTER_WORDS = {"left": "Left side", "right": "Right side", "bottom": "Bottom", "top": "Top", "back": "Back"}


def boxes(model: dict[str, Any]) -> tuple[Any, list[Any]]:
    """(owner, boxes) of an inspected canvas (``name``, ``label``, ``placement``, ``parameters``, ``design``,
    ``values``) for the scene; nothing when the design cannot be read or solved (its parts become orphans)."""
    from mobilya.domain.bound.geometry import Box, SIDES
    from mobilya.domain.bound.scene import CAVITY_WORDS, Owner, _origin
    name = model.get("name", "")
    if model.get("problem"):            # a canvas that cannot be read safely has no faces: its parts are orphans
        return None, []
    try:
        design = Design.from_json(model["design"])
        solved = layout(design, model.get("parameters", ""), model.get("values") or {})
    except (KeyError, TypeError, ValueError):
        return None, []
    frame = Frame.of_placement(model.get("placement"))
    owner = Owner(name, KIND, model.get("label", "") or tr("Canvas"), frame, _origin(name, frame),
                  f"{name}.Placement", str(model.get("unit", "")))
    origin = owner.origin
    floor = solved.regions[design.root].outer[2][0].value

    def outline(region: Any) -> tuple[list, list]:
        """A space's rectangle, down to the floor when it stands on it (its sides reach the floor, under a plinth)."""
        low, high = [lo for lo, _ in region.outer], [hi for _, hi in region.outer]
        if abs(low[2].value - floor) < 1e-6:
            low[2] = solved.outer[2][0]
        return low, high

    low, high = outline(solved.regions["S1"])   # the body's boundary (the bounding box until an arm grows)
    found = [Box(name, "outer", tr("Outer boundary"), frame, origin, tuple(low), tuple(high), "cavity", SIDES, KIND,
                 -1, dict(CAVITY_WORDS))]
    for space_id, region in solved.regions.items():
        found.append(Box(name, role(space_id), tr("Space {space}", space=space_id), frame, origin,
                         tuple(lo for lo, _ in region.clear), tuple(hi for _, hi in region.clear), "cavity", SIDES,
                         KIND, -1, dict(CAVITY_WORDS)))
        if space_id != "S1":                    # its rectangle (its own depth): where its own panels stand
            low, high = outline(region)
            found.append(Box(name, outer_role(space_id), tr("Space {space} (outline)", space=space_id), frame,
                             origin, tuple(low), tuple(high), "cavity", SIDES, KIND, -1, dict(CAVITY_WORDS)))
    for contour in solved.tops.values():         # the pieces of every top contour (sloped or lower: a slab each)
        top = rect(solved, contour.owner)[3]
        for index, (x0, z0, x1, z1) in enumerate(contour.segments()):
            if not _shaped(contour, top):
                continue
            tilt = math.degrees(math.atan2(z1 - z0, x1 - x0))
            slab = Frame(*frame.world((x0, 0.0, z0)), frame.angle - 90.0, tilt)
            length = math.hypot(x1 - x0, z1 - z0)
            found.append(Box(name, contour.role(index), tr("Top contour {number}", number=index + 1), slab,
                             _constant(slab.origin), _constant((-design.depth - 20.0, -20.0, 0.0)),
                             _constant((20.0 + design.fronts.thickness, length + 20.0, 20.0)), "solid", ("-z",), KIND,
                             -1,
                             {"-z": tr("underside")}))
    for space in design.leaves():                # under a slope: the shelves stay under its lowest point
        contour = contour_of(design, solved, space.id)
        if contour is None or space.function == VOID:
            continue
        region = solved.regions[space.id]
        low = [lo for lo, _ in region.clear]
        high = [hi for _, hi in region.clear]
        high[2] = Lin.constant(contour.lowest(low[0].value, high[0].value)
                               - _under(design, space.id, contour, low[0].value, high[0].value))
        found.append(Box(name, level_role(space.id), tr("Space {space} (under the slope)", space=space.id), frame,
                         origin, tuple(low), tuple(high), "cavity", SIDES, KIND, -1, dict(CAVITY_WORDS)))
    for cell in cells(design, solved):          # phase 3: every front and drawer box, where its boards stand
        found.append(Box(name, cell.role, _cell_word(cell), frame, origin, tuple(lo for lo, _ in cell.box),
                         tuple(hi for _, hi in cell.box), "cavity", SIDES, KIND, -1, dict(CAVITY_WORDS)))
    for line_id, line in solved.lines.items():
        axis = INDEX[line.axis]
        low = [lo for lo, _ in line.span]
        high = [hi for _, hi in line.span]
        low[axis] = high[axis] = line.at
        sides = (f"-{line.axis}", f"+{line.axis}")
        found.append(Box(name, role(line_id), tr("Divider {divider}", divider=line_id), frame, origin, tuple(low),
                         tuple(high), "solid", sides, KIND, -1, {side: tr("line") for side in sides}))
    return owner, found


def _cell_word(cell: Cell) -> str:
    if cell.kind == "door":
        return tr("Door {number} of {space}", number=cell.number, space=cell.space)
    if cell.kind == "drawer":
        return tr("Drawer {number} of {space}", number=cell.number, space=cell.space)
    return tr("Drawer box {number} of {space}", number=cell.number, space=cell.space)


def _constant(values) -> tuple:
    return tuple(Lin.constant(v) for v in values)


def top_role(index: int) -> str:
    """The role of a sloped piece of the top contour (0 gives top1)."""
    return f"top{index + 1}"


def level_role(identity: str) -> str:
    """The role of the part of a space under the lowest point of the top contour over it (S4 gives s4_level)."""
    return f"{identity.lower()}_level"


def lowest_top(design: Design, x0: float, x1: float) -> float:
    """The lowest point of the top contour over x0 to x1."""
    xs = [x0, x1] + [x for x, _ in design.top if x0 < x < x1]
    return min(top_at(design, x) for x in xs)


def _shaped(contour: Contour, top: float) -> bool:
    """Whether a contour is more than its space's flat top (a slope, or a piece lower than the top)."""
    return any(contour.sloped(i) or z0 < top - 1e-6 for i, (_, z0, _, _) in enumerate(contour.segments()))


def _over(design: Design, space: str) -> float:
    """The thickness of the outline's board along the top over a space (BP6: it follows the slope), or 0."""
    found = side_board(design, space, "top")
    return found[1] if found else 0.0


def _under(design: Design, space: str, contour: Contour, x0: float, x1: float) -> float:
    """How much lower than the contour the inside ends over x0–x1: the board along it, measured upright."""
    board = _over(design, space)
    if not board:
        return 0.0
    angles = [abs(contour.angle(i)) for i, (a, _, b, _) in enumerate(contour.segments()) if a < x1 and x0 < b]
    return board / math.cos(math.radians(max(angles, default=0.0)))


def _top_end(design: Design, solved: Any, canvas: str, space: str, x: float, thickness: float,
             fallback: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """(the face a board standing at x ends against at its top, its corners): the piece of the top contour over a
    space that reaches up to it — under the outline's board along it, if there is one — else the face it had."""
    contour = contour_of(design, solved, space)
    if contour is None or not _shaped(contour, rect(solved, contour.owner)[3]):
        return fallback, {}
    index, square = contour.segment_at(x, thickness)
    return _face(canvas, contour.role(index), "-z", _over(design, space)), ({"a2": "square"} if square else {})


def _sloping_top(design: Design, solved: Any, space_id: str) -> bool:
    contour = contour_of(design, solved, space_id)
    return contour is not None and _shaped(contour, rect(solved, contour.owner)[3])


def _slope_boards(design: Design, solved: Any, canvas: str, space_id: str, a: tuple, b: tuple, thickness: float,
                  key: str, prefix: str) -> dict[str, dict[str, Any]]:
    """BP6: the outline's top over a sloped contour, one board along each piece of it between the boards at its ends:
    a board runs to the outer face of the next piece, the next one starts under it (no overlap at a ridge or a
    valley). The first keeps the top's key (``outer:top``), the others are numbered (``outer:top2``…)."""
    contour = contour_of(design, solved, space_id)
    x0, x1 = rect(solved, space_id)[0], rect(solved, space_id)[1]
    pieces = [i for i, (sa, _, sb, _) in enumerate(contour.segments()) if sa < x1 - 1e-6 and x0 < sb - 1e-6]
    word = tr(OUTER_WORDS["top"]) if key.startswith("outer:") else tr("{side} of {space}", side=tr(OUTER_WORDS["top"]),
                                                                       space=space_id)
    found = {}
    for number, index in enumerate(pieces, 1):
        first = _face(canvas, a[0], a[1]) if index == pieces[0] else \
            _face(canvas, contour.role(index - 1), "-z", thickness)
        second = _face(canvas, a[2], a[3]) if index == pieces[-1] else _face(canvas, contour.role(index + 1), "-z")
        found[key if number == 1 else f"{key}{number}"] = {
            "layout": {"mode": "face", "start": _face(canvas, contour.role(index), "-z")},
            "a": {"first": first, "second": second},
            "b": {"first": _face(canvas, b[0], b[1]), "second": _face(canvas, b[2], b[3])},
            "thickness": thickness, "label": prefix + (word if len(pieces) == 1 else f"{word} {number}")}
    return found


def _run_ends(design: Design, solved: Any, space_id: str, side: str) -> tuple[str, str]:
    """The spaces at the two ends of a level board of the outline (top or bottom) owned by a space: the board runs
    between the boards standing at its ends — those spaces' clear parts end there."""
    spaces = {s.id: s for s in design.spaces}

    def leaves(space_id: str) -> list[str]:
        space = spaces[space_id]
        if not space.divider:
            return [] if space.function == VOID else [space_id]
        divider = design.divider(space.divider)
        return leaves(divider.low) + leaves(divider.high)
    index = 3 if side == "top" else 2
    edge = rect(solved, space_id)[index]
    along = sorted((leaf for leaf in leaves(space_id) if abs(rect(solved, leaf)[index] - edge) < 1e-6),
                   key=lambda leaf: rect(solved, leaf)[0])
    return (along[0], along[-1]) if along else (space_id, space_id)


def outer_role(identity: str) -> str:
    """The role of a space's rectangle (``S4`` → ``s4_outer``), where its own panels stand."""
    return f"{identity.lower()}_outer"


def role(identity: str) -> str:
    """The scene role of a space or divider (``S4`` → ``s4``): roles are lower case, identities as people read them."""
    return identity.lower()


def _face(canvas: str, part: str, side: str, gap: float = 0.0) -> dict[str, Any]:
    return {"face": {"object": canvas, "role": part if part.endswith("_outer") or "_" in part else role(part),
                     "side": side}, "gap": gap}


def _cell_parts(design: Design, canvas: str, prefix: str, cell: Cell) -> dict[str, dict[str, Any]]:
    """The boards of a front (one board filling its cell) or of a drawer box (two sides, a front and a back between
    them, a bottom nailed under them)."""
    box = cell.role
    word = _cell_word(cell)
    if cell.kind in ("door", "drawer"):
        top = _face(canvas, cell.top, "-z", cell.top_gap) if cell.top else _face(canvas, box, "+z")   # under a slope
        return {cell.key: {"layout": {"mode": "face", "start": _face(canvas, box, "-y")},
                           "a": {"first": _face(canvas, box, "-x"), "second": _face(canvas, box, "+x")},
                           "b": {"first": _face(canvas, box, "-z"), "second": top},
                           "thickness": design.fronts.thickness, "label": prefix + word}}
    wall, base = design.fronts.box_thickness, BOX_BOTTOM
    key = cell.key.removesuffix("_box")
    drawer = tr("Drawer {number} of {space}", number=cell.number, space=cell.space)
    height = {"first": _face(canvas, box, "-z", base), "second": _face(canvas, box, "+z")}
    across = {"first": _face(canvas, box, "-x", wall), "second": _face(canvas, box, "+x", wall)}
    along = {"first": _face(canvas, box, "-y"), "second": _face(canvas, box, "+y")}
    names = {"side_l": "left side", "side_r": "right side", "front": "front", "back": "back", "bottom": "bottom"}
    starts = {"side_l": "-x", "side_r": "+x", "front": "-y", "back": "+y", "bottom": "-z"}
    result = {}
    for name, start in starts.items():
        if name in ("side_l", "side_r"):
            a, b = height, along
        elif name in ("front", "back"):
            a, b = across, height
        else:
            a, b = {"first": _face(canvas, box, "-x"), "second": _face(canvas, box, "+x")}, along
        result[f"{key}_{name}"] = {"layout": {"mode": "face", "start": _face(canvas, box, start)}, "a": a, "b": b,
                                   "thickness": base if name == "bottom" else wall,
                                   "label": prefix + tr("{drawer} · {part}", drawer=drawer, part=tr(names[name]))}
    return result


def _runs_past(design: Design, solved: Any, space_id: str, word: str, side: str) -> bool:
    """Whether the board under (``word`` bottom) or over (top) a space runs on past its left or right ``side``."""
    found = side_board(design, space_id, word)
    if found is None or word in dict(design.space(space_id).edges):
        return False
    x0, x1 = rect(solved, space_id)[:2]
    for owner in design.spaces:
        if word not in dict(design.edges_of(owner.id)) or edge_key(design, owner.id, word) != found[0]:
            continue
        a0, a1 = rect(solved, owner.id)[:2]
        if word not in dict(owner.edges):       # a board of the outline: the run it is part of
            first, last = _run_ends(design, solved, owner.id, word)
            a0, a1 = rect(solved, first)[0], rect(solved, last)[1]
        if (a1 > x1 + 1e-6) if side == "right" else (a0 < x0 - 1e-6):
            return True
    return False


def parts(design: Design, canvas: str, label: str = "") -> dict[str, dict[str, Any]]:
    """{key: bound part specification (JSON, without its role)} of every board the design asks for."""
    prefix = f"{label} · " if label else ""
    result: dict[str, dict[str, Any]] = {}
    solved = layout(design)
    spaces = {s.id: s for s in design.spaces}
    free = design.root != "S1" or any(s.function == VOID for s in design.spaces)   # arms, empty places
    floor = solved.regions[design.root].outer[2][0].value
    for space in design.spaces:                 # the panels on the sides of a space (S1: the outer boundary)
        outline = "outer" if space.id == "S1" else outer_role(space.id)
        region = solved.regions[space.id]
        lines = side_dividers(design, space.id) if free else {}
        for side, thickness in design.edges_of(space.id):
            outlined = free and side not in dict(space.edges)          # a board of the furniture's outline
            if side in ("left", "right"):       # full height and depth: the top and the bottom stand between them
                a, b = (outline, "-z", outline, "+z"), (outline, "-y", outline, "+y")
                if outlined:                    # against a shared panel it ends at it (the panel runs through)
                    for end, word in ((0, "bottom"), (2, "top")):
                        line = lines.get(word)
                        if line and design.divider(line).kind == "shared":
                            a = a[:end] + (space.id, "-z" if end == 0 else "+z") + a[end + 2:]
                elif free:                      # its own side over a board running on past it (an arm's side with
                    for end, word in ((0, "bottom"), (2, "top")):       # a section beyond): it stands on it
                        if _runs_past(design, solved, space.id, word, side):
                            a = a[:end] + (space.id, "-z" if end == 0 else "+z") + a[end + 2:]
            elif side in ("bottom", "top"):     # between the sides, the whole depth
                a, b = (space.id, "-x", space.id, "+x"), (outline, "-y", outline, "+y")
                if outlined:                    # between the boards at the ends of its stretch of the outline
                    first, last = _run_ends(design, solved, space.id, side)
                    a = (first, "-x", last, "+x")
            else:                               # the back between the sides, the top and the bottom
                a, b = (space.id, "-x", space.id, "+x"), (space.id, "-z", space.id, "+z")
            key = edge_key(design, space.id, side)
            name = tr(OUTER_WORDS[side]) if key.startswith("outer:") else tr(
                "{side} of {space}", side=tr(OUTER_WORDS[side]), space=space.id)
            a_end, b_end, corners = _face(canvas, a[2], a[3]), _face(canvas, b[2], b[3]), {}
            if side in ("left", "right"):       # phase 4: a side ends against the slope over it
                ox0, ox1 = (v.value for v in region.outer[0])
                x = ox0 + thickness / 2 if side == "left" else ox1 - thickness / 2
                a_end, corners = _top_end(design, solved, canvas, space.id, x, thickness, a_end)
            elif side == "back" and contour_of(design, solved, space.id) is not None:
                contour = contour_of(design, solved, space.id)
                cx0, cx1 = (v.value for v in region.clear[0])
                index = contour.segment_over(cx0, cx1)
                if index is not None and _shaped(contour, rect(solved, contour.owner)[3]):
                    b_end = _face(canvas, contour.role(index), "-z", _over(design, space.id))
            elif side == "top" and _sloping_top(design, solved, space.id):
                result.update(_slope_boards(design, solved, canvas, space.id, a, b, thickness,
                                            edge_key(design, space.id, side), prefix))
                continue
            raised = design.plinth if side == "bottom" and (space.id == "S1" or outlined) and \
                abs(region.outer[2][0].value - floor) < 1e-6 else 0.0              # over the plinth
            result[key] = {
                "layout": {"mode": "face", "start": _face(canvas, outline, SIDE_FACES[side], raised)},
                "a": {"first": _face(canvas, a[0], a[1]), "second": a_end},
                "b": {"first": _face(canvas, b[0], b[1]), "second": b_end},
                "thickness": thickness, "label": prefix + name, **({"corners": corners} if corners else {})}
    for divider in design.dividers:
        if divider.kind != "shared":
            continue
        parent = divider.space
        if divider.axis == "x":                 # upright: the clear height and depth of the space it splits
            a, b = ("-z", "+z"), ("-y", "+y")
        else:                                   # level: the clear width and depth
            a, b = ("-x", "+x"), ("-y", "+y")
        a_end, corners = _face(canvas, parent, a[1]), {}
        a_first = _face(canvas, parent, a[0])
        if free and divider.axis == "x" and side_board(design, parent, "bottom") is None and \
                abs(solved.regions[parent].outer[2][0].value - floor) < 1e-6:
            # No bottom board under it (an upright where a side was, beside an empty place): it stands on the floor.
            a_first = _face(canvas, "outer" if parent == "S1" else outer_role(parent), "-z")
        if divider.axis == "x":                 # phase 4: an upright ends against the slope over it
            a_end, corners = _top_end(design, solved, canvas, parent, solved.lines[divider.id].at.value,
                                      divider.thickness, a_end)
        result[divider.id] = {
            "layout": {"mode": "face", "start": _face(canvas, divider.id, f"+{divider.axis}"), "align": "centre"},
            **({"corners": corners} if corners else {}),
            "a": {"first": a_first, "second": a_end},
            "b": {"first": _face(canvas, parent, b[0]), "second": _face(canvas, parent, b[1])},
            "thickness": divider.thickness,
            "label": prefix + tr("Shared panel {divider} ({low} / {high})", divider=divider.id, low=divider.low,
                                 high=divider.high)}
    for space in design.leaves():
        if not space.shelves:                   # shelves, or shelves behind doors (behind an inset door's back)
            continue
        setback = recess(design) if space.function == "doors" or design.cover_of(space.id) else 0.0
        level = level_role(space.id) if contour_of(design, solved, space.id) is not None else space.id
        result[f"{space.id}:shelves"] = {
            "layout": {"mode": "spread", "start": _face(canvas, space.id, "-z"), "end": _face(canvas, level, "+z"),
                       "count": space.shelves},
            "a": {"first": _face(canvas, space.id, "-x"), "second": _face(canvas, space.id, "+x")},
            "b": {"first": _face(canvas, space.id, "-y", setback), "second": _face(canvas, space.id, "+y")},
            "thickness": design.shelf_thickness, "label": prefix + tr("Shelves of {space}", space=space.id)}
    for cell in cells(design, solved):
        result.update(_cell_parts(design, canvas, prefix, cell))
    _join_parts(design, solved, canvas, result)
    assert all(key.split(":")[0] in spaces or key.split(":")[0] in {d.id for d in design.dividers}
               or key.startswith("outer:") for key in result)
    return result


def _join_parts(design: Design, solved: Any, canvas: str, result: dict[str, dict[str, Any]]) -> None:
    """Joined boards made one part running from the first board's low end to the last one's high end (as deep as the
    shallower; the high end's corners); the panel each run goes through is cut there: the piece on its low side (under
    a level board, left of an upright) is a part of its own (``D2:D4``), the piece beyond keeps the panel's key — the
    run's key, when that panel is joined itself."""
    found = joints(design, solved)
    if not found:
        return
    runs = joined(design, solved)
    part_of: dict[str, str] = {}
    for run in runs:
        key = run_key(design, run)
        shallow = min(run, key=lambda item: item.back)
        whole = dict(result[key])
        whole["a"] = {"first": result[run[0].key]["a"]["first"], "second": result[run[-1].key]["a"]["second"]}
        whole["b"] = result[shallow.key]["b"]
        whole.pop("corners", None)
        if result[run[-1].key].get("corners"):
            whole["corners"] = result[run[-1].key]["corners"]
        whole["label"] = result[key]["label"] + " + " + ", ".join(b.key for b in run if b.key != key)
        for item in run:
            result.pop(item.key, None)
            part_of[item.ref] = key
        result[key] = whole
    cuts: dict[str, list[tuple[float, str, float, float, str, str]]] = {}
    for joint in found:
        held = joint.low if joint.low.line else joint.high
        cuts.setdefault(part_of.get(joint.crossing, joint.crossing), []).append(
            (held.centre, held.line, held.offset, held.thickness, part_of[joint.low.ref], held.axis))
    for crossing, places in cuts.items():
        base = result.pop(crossing)
        first = base["a"]["first"]
        for _, line, offset, thickness, key, axis in sorted(places):
            words = tr("under {board}", board=key) if axis == "z" else tr("left of {board}", board=key)
            piece = {**base, "a": {"first": first, "second": _face(canvas, line, f"-{axis}", thickness / 2 - offset)},
                     "label": base["label"] + " · " + words}
            piece.pop("corners", None)
            result[f"{crossing}:{key}"] = piece
            first = _face(canvas, line, f"+{axis}", thickness / 2 + offset)
        result[crossing] = {**base, "a": {"first": first, "second": base["a"]["second"]}}


__all__ = ["KIND", "OUTER_SIDES", "boxes", "outer_role", "parts", "role"]
